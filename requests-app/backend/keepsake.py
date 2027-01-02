"""Wedding Beats correspondence and print-ready US Letter keepsakes.

No filesystem, network or account access. The caller supplies a public, filtered
snapshot and a trusted HTTPS link, and attaches render_pdf(page) for 'keepsake'.
"""
from datetime import date
from html import escape
from itertools import groupby
import unicodedata
from urllib.parse import urlsplit
import zlib


def _date(iso):
    day = date.fromisoformat(iso)
    return f"{day:%B} {day.day}, {day.year}"


def _clean(value):
    text = unicodedata.normalize("NFC", " ".join(str(value or "").split()))
    return "".join(c for c in text if unicodedata.category(c) not in {"Cc", "Cs"})


def _count(n, noun):
    return f"{n} {noun}" + ("" if n == 1 else "s")


_ACCESS = {
    "create": ("Confirm your Wedding Beats request page", "One last step.",
               "Confirm your email to create your song request page. You’ll get a link and a printable QR code to share with guests.",
               "Confirm my page"),
    "host": ("Your Wedding Beats editing link", "Your request page.",
             "Use this private link to edit your wedding details, manage guest requests and change your email settings.",
             "Manage my requests"),
    "dj": ("Your Wedding Beats DJ link", "Behind the decks.",
           "Open the DJ dashboard to choose a wedding, check incoming requests and arrange the song queue.",
           "Open DJ dashboard"),
}


def email_content(kind, page=None, link=None, entries=None):
    """Return one subject and matching plain-text and HTML bodies, never a recipient."""
    if link:
        parsed = urlsplit(link)
        if parsed.scheme != "https" or not parsed.hostname or any(ord(c) < 33 for c in link):
            raise ValueError("An absolute HTTPS link is required")
    items = []
    if kind in _ACCESS:
        if not link:
            raise ValueError("A private access link is required")
        subject, title, intro, action = _ACCESS[kind]
        paragraphs = [intro, "This link works once and expires in 15 minutes."]
        footer = "Please keep this link private. If you didn’t request it, you can ignore this email."
    elif kind == "daily":
        items = [entry for entry in (entries or []) if not entry.get("hidden")]
        if not items:
            raise ValueError("Do not send a daily email without new requests")
        subject = _count(len(items), "new song request") + " | Wedding Beats"
        title = "New song requests."
        paragraphs = [f"Your guests added {_count(len(items), 'new request')} for {_clean(page['names'])}."]
        action = "Manage requests"
        footer = "You’ll only receive a daily summary when guests add requests. You can turn these emails off in your page settings."
    elif kind == "keepsake":
        subject = "Your wedding soundtrack is here | Wedding Beats"
        title = "Congratulations!"
        intro = f"{_clean(page['names'])}, thank you for using Wedding Beats. We hope you had an amazing wedding day!"
        songs = _songs(page)
        if songs:
            gift = ("We’ve attached The Soundtrack of Our Wedding, a PDF of the songs your guests requested "
                    "and the stories they shared. We hope it brings you right back to the dance floor.")
        else:
            gift = ("We’ve attached The Soundtrack of Our Wedding, a printable keepsake with space to write "
                    "down the songs you’ll always remember from your day.")
        expiry = ("We’ll automatically delete your page and all its requests two months after your wedding, "
                  f"at the start of {_date(page['expires'])} (Vancouver time). Save the attached PDF to keep it for good.")
        paragraphs = [intro, gift, expiry]
        # Some PDF readers lack fallback fonts for certain scripts or emoji.
        # Preserve every affected entry in the email itself, including the original spelling.
        items = [
            {"title": song["title"], "artist": song["artist"], **entry}
            for song, group in songs for entry in group
            if _needs_copy(song["title"], song["artist"], entry.get("who"), entry.get("why"))
        ]
        if items:
            paragraphs.append("Some PDF readers may display a few characters differently. Here’s the original text of those requests.")
        action = "Manage your request page" if link and link.endswith("#manage") else "Visit your request page"
        footer = "Wishing you a lifetime of favourite songs and kitchen dances together."
    else:
        raise ValueError("Unknown email kind")

    plain = [title, *paragraphs]
    body = ''.join(f'<p style="margin:0 0 18px">{escape(p)}</p>' for p in paragraphs)
    for entry in items:
        title_artist = f"{_clean(entry['title'])} by {_clean(entry['artist'])}"
        name = _clean(entry.get("who")) or "Anonymous guest"
        note = _clean(entry.get("why"))
        plain.append(f"{title_artist}\nRequested by {name}" + (f"\n“{note}”" if note else ""))
        body += ('<div style="border-top:1px solid #dcd3ca;padding:15px 0;overflow-wrap:anywhere">'
                 f'<strong>{escape(title_artist)}</strong><br>Requested by {escape(name)}'
                 + (f'<br><em>“{escape(note)}”</em>' if note else '') + '</div>')
    if link:
        plain.append(f"{action}\n{link}")
        body += (f'<p style="margin:25px 0"><a href="{escape(link, quote=True)}" '
                 'style="display:inline-block;background:#b71929;color:white;font-weight:bold;'
                 f'text-decoration:none;padding:12px 23px;border-radius:26px">{escape(action)}</a></p>')
    plain.extend([footer, "Wedding Beats"])
    html = f"""<!doctype html><html lang="en-CA"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(subject)}</title></head>
<body style="margin:0;background:#f0ebe6;padding:15px 0">
<div style="max-width:570px;margin:0 auto;background:#fffaf6;color:#161312;font:16px/1.55 Arial,sans-serif">
<div style="background:#171413;color:white;padding:21px 30px;font:italic 28px Georgia,serif">Wedding Beats</div>
<div style="padding:28px 30px;overflow-wrap:anywhere">
<h1 style="font:normal 36px/1.15 Georgia,serif;color:#181514;margin:0 0 21px">{escape(title)}</h1>
{body}<p style="border-top:1px solid #dcd3ca;margin:24px 0 0;padding-top:19px;color:#5a5350;font-size:15px">{escape(footer)}</p>
</div></div></body></html>"""
    return subject, "\n\n".join(plain), html


def _songs(page):
    songs = []
    for song in page.get("songs", []):
        if song.get("hidden"):
            continue
        entries = [entry for entry in song["entries"] if not entry.get("hidden")]
        if entries:
            songs.append((song, entries))
    return songs


# PDF standard font widths in thousandths of an em, WinAnsi 32..255.
_WIDTHS = {
    'R': (250,333,408,500,500,833,778,180,333,333,500,564,250,333,250,278,
          500,500,500,500,500,500,500,500,500,500,278,278,564,564,564,444,
          921,722,667,667,722,611,556,722,722,333,389,722,611,889,722,722,
          556,722,667,556,611,722,722,944,722,722,611,333,278,333,469,500,
          333,444,500,444,500,444,333,500,500,278,278,500,278,778,500,500,
          500,500,333,389,278,500,500,722,500,500,444,480,200,480,541,
          761,500,761,333,500,444,1000,500,500,333,1000,556,333,889,761,611,
          761,761,333,333,444,444,350,500,1000,333,980,389,333,722,761,444,
          722,250,333,500,500,500,500,200,500,333,760,276,500,564,333,760,
          333,400,564,300,300,333,500,453,250,333,300,310,500,750,750,750,
          444,722,722,722,722,722,722,889,667,611,611,611,611,333,333,333,
          333,722,722,722,722,722,722,722,564,722,722,722,722,722,722,556,
          500,444,444,444,444,444,444,667,444,444,444,444,444,278,278,278,
          278,500,500,500,500,500,500,500,564,500,500,500,500,500,500,500,
          500),
    'I': (250,333,420,500,500,833,778,214,333,333,500,675,250,333,250,278,
          500,500,500,500,500,500,500,500,500,500,333,333,675,675,675,500,
          920,611,611,667,722,611,611,722,722,333,444,667,556,833,667,722,
          611,722,611,500,556,722,611,833,611,556,556,389,278,389,422,500,
          333,500,500,444,500,444,278,500,500,278,278,444,278,722,500,500,
          500,500,389,389,278,500,444,667,444,444,389,400,275,400,541,
          761,500,761,333,500,556,889,500,500,333,1000,500,333,944,761,556,
          761,761,333,333,556,556,350,500,889,333,980,389,333,667,761,389,
          556,250,389,500,500,500,500,275,500,333,760,276,500,675,333,760,
          333,400,675,300,300,333,500,523,250,333,300,310,500,750,750,750,
          500,611,611,611,611,611,611,889,667,611,611,611,611,333,333,333,
          333,722,667,722,722,722,722,722,675,722,722,722,722,722,556,611,
          500,500,500,500,500,500,500,667,444,444,444,444,444,278,278,278,
          278,500,500,500,500,500,500,500,675,500,500,500,500,500,444,500,
          444),
    'H': (278,278,355,556,556,889,667,191,333,333,389,584,278,333,278,278,
          556,556,556,556,556,556,556,556,556,556,278,278,584,584,584,556,
          1015,667,667,722,722,667,611,778,722,278,500,667,556,833,722,778,
          667,778,722,667,611,722,667,944,667,667,611,278,278,278,469,556,
          333,556,556,500,556,556,278,556,556,222,222,500,222,833,556,556,
          556,556,333,500,278,556,500,722,500,500,500,334,260,334,584,
          761,556,761,222,556,333,1000,556,556,333,1000,667,333,1000,761,611,
          761,761,222,222,333,333,350,556,1000,333,1000,500,333,944,761,500,
          667,278,333,556,556,556,556,260,556,333,737,370,556,584,333,737,
          333,400,584,333,333,333,556,537,278,333,333,365,556,834,834,834,
          611,667,667,667,667,667,667,1000,722,667,667,667,667,278,278,278,
          278,722,722,778,778,778,778,778,584,778,722,722,722,722,667,667,
          611,556,556,556,556,556,556,889,500,556,556,556,556,278,278,278,
          278,556,556,556,556,556,556,556,584,611,556,556,556,556,500,556,
          500),
}
_LATIN = {chr(i) for i in range(32, 127)} | set(bytes(range(128, 256)).decode("cp1252", "ignore"))
_METRICS = {
    font: {c: widths[c.encode('cp1252')[0]-32] for c in _LATIN}
    for font, widths in _WIDTHS.items()
}
_INK = "0.08 0.07 0.07"
_PAPER = "1 0.98 0.96"
_RED = "0.74 0.08 0.13"
_GREY = "0.36 0.33 0.32"
_RULE = "0.83 0.79 0.76"
_CID = {
    'C': ('STSong-Light', 'GB1', 'UniGB-UCS2-H', 4),
    'J': ('HeiseiMin-W3', 'Japan1', 'UniJIS-UCS2-H', 4),
    'K': ('HYSMyeongJo-Medium', 'Korea1', 'UniKS-UCS2-H', 2)
}


def _width(text, font, size):
    # Reserve a full em for CID characters and other non-Latin content.
    metrics = _METRICS[font]
    return size * sum(metrics.get(c, 1000) for c in text) / 1000


def _wrap(text, font, size, limit):
    """Break overlong tokens and CJK runs as well as prose, preserving every character."""
    result, start, used, space = [], 0, 0, 0
    for i, char in enumerate(text):
        if char == ' ':
            space = i
        used += _width(char, font, size)
        if used > limit:
            stop = space if space > start else i
            result.append(text[start:stop])
            start = stop + (stop == space)
            used = _width(text[start:i+1], font, size)
    if start < len(text):
        result.append(text[start:])
    return result


def _face(c):
    if c in _LATIN:
        return 'latin'
    n = ord(c)
    if 0x3040 <= n <= 0x30ff or 0xff61 <= n <= 0xff9f:
        return 'J'
    if 0xac00 <= n <= 0xd7a3 or 0x3130 <= n <= 0x318f:
        return 'K'
    if (0x3400 <= n <= 0x9fff or 0x3000 <= n <= 0x303f or 0xff01 <= n <= 0xff60
            or 0x410 <= n <= 0x44f or 0x391 <= n <= 0x3c9 or c in 'Ёё'):
        return 'C'
    return 'other'


def _needs_copy(*fields):
    return any(c not in _LATIN for field in fields for c in field or "")


def _text(out, x, y, text, size, font='H', colour=_INK):
    """Coordinates down from the top. Hex strings keep guest input out of PDF operators."""
    for face, chars in groupby(text, _face):
        run = ''.join(chars)
        family, ink = font, colour
        if face in _CID:
            family = face
            encoded = run.encode("utf-16-be")
        elif face == 'latin':
            encoded = run.encode("cp1252")
        else:
            # Preserve the exact copyable text even where a viewer lacks the glyph.
            out.append(f"/Span << /ActualText <FEFF{run.encode('utf-16-be').hex()}> >> BDC")
            plain = unicodedata.normalize("NFD", run).translate(str.maketrans("ŁłĐđı","LlDdi"))
            plain = ''.join(c for c in plain if not unicodedata.combining(c) and c not in '\ufe0f\u200d')
            if plain and all(c in '❤♥♡🩷💗💛💙💚💜🤍🖤' for c in plain):
                family, encoded, ink = 'Z', b'\xa4' * len(plain), _RED
            else:
                encoded = plain.encode("cp1252", "replace")
        if encoded:
            out.append(f"BT {ink} rg /{family} {size} Tf {x:.2f} {792-y:.2f} Td <{encoded.hex()}> Tj ET")
        if face == 'other':
            out.append("EMC")
        x += _width(run, font, size)


def _rule(out, x, y, end, colour=_RULE, weight=.65):
    out.append(f"{colour} RG {weight} w {x} {792-y} m {end} {792-y} l S")


def _vinyl(out):
    """A hand-drawn record and tonearm, clipped to the edge of the cover."""
    def ring(r, colour, fill=False):
        k = round(r*.552285, 3)
        out.append(f"{colour} {'rg' if fill else 'RG'} {r} 0 m "
                   f"{r} {k} {k} {r} 0 {r} c {-k} {r} {-r} {k} {-r} 0 c "
                   f"{-r} {-k} {-k} {-r} 0 {-r} c {k} {-r} {r} {-k} {r} 0 c "
                   + ("f" if fill else "S"))
    out.append("q 1 0 0 1 536 681 cm 0.5 w")
    ring(145, "0.02 0.02 0.02", True)
    for radius in range(47, 145, 3):
        ring(radius, "0.35 0.32 0.31" if radius % 15 == 2 else "0.19 0.18 0.18")
    ring(39, _RED, True)
    ring(33, "0.99 0.42 0.45")
    ring(6, _PAPER, True)
    out.append("1 0.14 0.2 RG 1.5 w 68 128 m -78 -18 l -81 -43 l S Q")


def _page(page, first):
    out = [f"{_PAPER} rg 0 0 612 792 re f"]
    if first:
        names = _clean(page["names"])
        size = 25
        while size > 15 and _width(names, 'I', size) > 487:
            size -= 1
        lines = _wrap(names, 'I', size, 487)
        bottom = 193
        names_height = (len(lines)-1) * (size+4)
        out.append(f"q 0 {792-bottom} 612 {bottom} re W n {_INK} rg 0 0 612 792 re f")
        _vinyl(out)
        _text(out, 45, 43, "Wedding Beats", 19, 'I', _PAPER)
        _rule(out, 45, 62, 84, "1 0.14 0.2", 2)
        _text(out, 44, 113, "The Soundtrack", 47, 'R', _PAPER)
        _text(out, 44, 162, "of Our Wedding", 47, 'I', _PAPER)
        out.append("Q")
        for i, name in enumerate(lines):
            _text(out, 45, bottom+40 + i*(size+4), name, size, 'I')
        _text(out, 46, bottom+63+names_height, _date(page['date']), 11, 'H', _GREY)
        _rule(out, 45, bottom+84+names_height, 567)
        return out, bottom+84+names_height

    _text(out, 45, 53, "The Soundtrack of Our Wedding", 20, 'I')
    _text(out, 435, 53, _date(page['date']), 11, 'H', _GREY)
    _rule(out, 45, 74, 567)
    return out, 74


def _track(song, index, repeat=False):
    title = _wrap(_clean(song['title']), 'R', 21, 448)
    artist = _wrap(_clean(song['artist']), 'H', 11.5, 448)
    commands = []
    _text(commands, 46, 32, f"{index:02d}", 18, 'I', _RED)
    if repeat:
        _text(commands, 46, 48, "cont.", 10, 'I', _GREY)
    y = 32
    for line in title:
        _text(commands, 111, y, line, 21, 'R')
        y += 24
    y -= 6
    for line in artist:
        _text(commands, 112, y, line, 11.5, 'H', _GREY)
        y += 15
    return commands, y+1


def _note(entry):
    name = _clean(entry.get('who')) or "Anonymous guest"
    why = _clean(entry.get('why'))
    commands = []
    y = 0
    if why:
        for line in _wrap(f"“{why}”", 'I', 15, 445):
            y += 19
            _text(commands, 111, y, line, 15, 'I')
        y += 5
    _rule(commands, 113, y+9, 127, _RED, 1.2)
    for line in _wrap(name if why else "Requested by " + name, 'H', 10.5, 427):
        y += 13
        _text(commands, 136, y, line, 10.5, 'H', _GREY)
    return commands, y+12


def _place(out, y, block):
    commands, height = block
    out.extend([f"q 1 0 0 1 0 {-y} cm", *commands, "Q"])
    return y+height


def render_pdf(page):
    """Flow guest stories without orphaning a track on the preceding page."""
    out, y = _page(page, True)
    pages = [out]
    songs = _songs(page)
    if not songs:
        _text(out, 45, y+44, "A few songs to remember", 24, 'I')
        for prompt in ("The song that made us smile", "The song we danced to", "The song we’ll play on our anniversary"):
            y += 110
            _text(out, 46, y, prompt, 12, 'H', _GREY)
            _rule(out, 45, y+48, 567)
    for index, (song, entries) in enumerate(songs, 1):
        head = _track(song, index)
        for j, entry in enumerate(entries):
            note = _note(entry)
            if y + (0 if j else head[1]) + note[1] > 727:
                out, y = _page(page, False)
                pages.append(out)
                y = _place(out, y, _track(song, index, repeat=bool(j)))
            elif not j:
                if index > 1:
                    _rule(out, 45, y, 567)
                y = _place(out, y, head)
            y = _place(out, y, note)
        y += 9

    for n, out in enumerate(pages, 1):
        _rule(out, 45, 737, 567)
        _text(out, 45, 761, "Wedding Beats", 14, 'I', _GREY)
        _text(out, 506, 760, f"{n:02d}    /    {len(pages):02d}", 10, 'H', _GREY)
    return _document(pages)


def _document(pages):
    """Serialize fixed page/font objects and compressed content into PDF 1.5."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b'']

    def obj(value):
        objects.append(value.encode("ascii") if isinstance(value, str) else value)
        return f"{len(objects)} 0 R"

    info = obj('<< /Title (The Soundtrack of Our Wedding) /Author (Wedding Beats) >>')
    fonts = []
    for key, face in [('R','Times-Roman'), ('I','Times-Italic'), ('H','Helvetica'), ('Z','ZapfDingbats')]:
        encoding = '' if key == 'Z' else '/Encoding /WinAnsiEncoding'
        ref = obj(f"<< /Type /Font /Subtype /Type1 /BaseFont /{face} {encoding} >>")
        fonts.append(f"/{key} {ref}")
    for key, (face, ordering, encoding, supplement) in _CID.items():
        if not any(f"/{key} " in command for page in pages for command in page):
            continue
        descriptor = obj(f"<< /Type /FontDescriptor /FontName /{face} /Flags 6 /FontBBox [-200 -250 1200 1000] "
                         "/ItalicAngle 0 /Ascent 880 /Descent -120 /CapHeight 700 /StemV 80 >>")
        descendant = obj(f"<< /Type /Font /Subtype /CIDFontType0 /BaseFont /{face} /FontDescriptor {descriptor} "
                         f"/CIDSystemInfo << /Registry (Adobe) /Ordering ({ordering}) /Supplement {supplement} >> /DW 1000 >>")
        ref = obj(f"<< /Type /Font /Subtype /Type0 /BaseFont /{face} /Encoding /{encoding} /DescendantFonts [{descendant}] >>")
        fonts.append(f"/{key} {ref}")
    resources = obj("<< /Font << " + ' '.join(fonts) + " >> >>")
    kids = []
    for commands in pages:
        data = zlib.compress('\n'.join(commands).encode('ascii'))
        stream = obj(f"<< /Filter /FlateDecode /Length {len(data)} >>\nstream\n".encode() + data + b"\nendstream")
        kids.append(obj(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources {resources} /Contents {stream} >>"))
    objects[1] = f"<< /Type /Pages /Count {len(kids)} /Kids [{' '.join(kids)}] >>".encode()
    result = bytearray(b"%PDF-1.5\n%\xe2\xe3\xcf\xd3\n")
    table = [b"0000000000 65535 f \n"]
    for number, content in enumerate(objects, 1):
        table.append(f"{len(result):010d} 00000 n \n".encode())
        result += f"{number} 0 obj\n".encode() + content + b"\nendobj\n"
    start = len(result)
    result += f"xref\n0 {len(table)}\n".encode() + b''.join(table)
    result += f"trailer\n<< /Size {len(table)} /Root 1 0 R /Info {info} >>\nstartxref\n{start}\n%%EOF\n".encode()
    return bytes(result)
