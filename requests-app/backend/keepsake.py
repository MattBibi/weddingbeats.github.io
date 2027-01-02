"""Wedding Beats correspondence and print-ready US Letter keepsakes.

Only bundled print assets are read. No network or account access. The caller supplies a public, filtered
snapshot and a trusted HTTPS link, and attaches render_pdf(page) for 'keepsake'.
"""
from datetime import date
from html import escape
from itertools import groupby
import json
from pathlib import Path
from functools import lru_cache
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


# Keep the actual invitation fonts inside the PDF. The Lambda only needs the
# built-in library. font_metrics.py prepares widths at design time.
_PRINT = Path(__file__).with_name('print')
_FONTS = json.loads((_PRINT/'metrics.json').read_text())
_WIDTHS = {key:record['widths'] for key,record in _FONTS.items()}
_LATIN = {chr(i) for i in range(32, 127)} | set(bytes(range(128, 256)).decode("cp1252", "ignore"))
_METRICS = {
    font: {c: widths[c.encode('cp1252')[0]-32] for c in _LATIN}
    for font, widths in _WIDTHS.items()
}
_INK = "0.105 0.086 0.082"
_PAPER = "1 0.989 0.969"
_RED = "0.64 0.055 0.105"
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


_LEFT, _RIGHT = 42, 570
_SONG_X, _NOTES_X = 77, 293
_LIMIT = 733
_FIRST, _NEXT = 350, 161
_WEB = "weddingbeats.ca"


def _right(out, edge, y, text, size, font='H', colour=_INK):
    _text(out, edge-_width(text, font, size), y, text, size, font, colour)


def _label(out, x, y, text, colour=_GREY):
    out.append('q BT 1.35 Tc ET')
    _text(out, x, y, text, 8.5, 'H', colour)
    out.append('Q')


def _fit(text, family, width, initial, minimum, max_lines=1):
    size = initial
    while True:
        lines = _wrap(text, family, size, width)
        if len(lines)<=max_lines or size<=minimum:
            return lines, size
        size -= 1


def _nameplate(out, page, first):
    name = _clean(page['names'])
    date_line = _date(page['date'])
    if first:
        # The left side of the cover is unlit to frame the couple's name.
        out.append('q 612 0 0 245 0 490 cm /Cover Do Q')
        lines, size = _fit(name, 'R', 256, 46, 19)
        if size < 23:
            lines, size = _fit(name, 'R', 256, 32, 19, 2)
        leading = size*1.18
        top = 178 - (len(lines)-1)*leading/2 + size*.24
        _rule(out, _LEFT, top-size*.96-8, _LEFT+22, "0.95 0.10 0.16", 2)
        _text(out, _LEFT+32, top-size*.96-4, date_line, 11, 'H', _PAPER)
        for i, line in enumerate(lines):
            _text(out, _LEFT-1, top+i*leading, line, size, 'R', _PAPER)
        _text(out, _LEFT, top+(len(lines)-1)*leading+33,
              "The Soundtrack of Our Wedding", 16, 'I', _PAPER)
    else:
        _rule(out, _LEFT, 58, _RIGHT)
        lines, size = _fit(name, 'I', 390, 30, 14)
        for i, line in enumerate(lines):
            _text(out, _LEFT, 96+(i-(len(lines)-1)/2)*(size+2), line, size, 'I')
        _right(out, _RIGHT, 95, date_line, 11.5)


def _stationery(page, number, total, empty=False):
    first = number==1
    out = [f"{_PAPER} rg 0 0 612 792 re f"]
    _text(out, _LEFT, 36, "Wedding Beats", 20, 'I')
    _right(out, _RIGHT, 35, _WEB, 11)
    _rule(out, _RIGHT-_width(_WEB, 'H', 11), 39.7, _RIGHT, _RED, .7)
    _nameplate(out, page, first)
    y = _FIRST if first else _NEXT
    if not empty:
        _label(out, _LEFT, y-13, "NO.", _RED)
        _label(out, _SONG_X, y-13, "SONG")
        _label(out, _NOTES_X, y-13, "NOTES FROM OUR GUESTS")
        _rule(out, _LEFT, y, _RIGHT, _INK, .8)
    _rule(out, _LEFT, _LIMIT, _RIGHT, _INK, .7)
    _text(out, _LEFT, 762, "The Soundtrack of Our Wedding", 11.5, 'I', _GREY)
    _right(out, _RIGHT, 761, f"{number:02d}  /  {total:02d}", 10.5, 'H', _GREY)
    # A small waveform at the centre of the binding line.
    out.append('q 1 J 1.2 w '+_RED+' RG')
    for i, height in enumerate((2,5,8,4,11,17,9,4,7,10,6,3,8,13,7,4,2)):
        x = 306+(i-8)*2.6
        out.append(f"{x:.1f} {34-height/2} m {x:.1f} {34+height/2} l S")
    out.append('Q')
    return out


def _track(song, number, repeat):
    out = []
    _text(out, _LEFT, 15, f"{number:02d}", 15, 'I', _RED)
    if repeat:
        _text(out, _LEFT, 29, "cont.", 8, 'H', _GREY)
    lines, size = _fit(_clean(song['title']), 'R', 193, 18, 15, 3)
    y = 15
    for line in lines:
        _text(out, _SONG_X, y, line, size, 'R')
        y += size + 4
    y += 16-size
    for line in _wrap(_clean(song['artist']), 'H', 11, 193):
        _text(out, _SONG_X, y, line, 11, 'H', _GREY)
        y += 14
    return out, y-10


def _note(entry):
    out = []
    name = _clean(entry.get('who')) or 'Anonymous guest'
    why = _clean(entry.get('why'))
    y = 13
    if why:
        for line in _wrap(f"“{why}”", 'Q', 12.5, _RIGHT-_NOTES_X-1):
            _text(out, _NOTES_X, y, line, 12.5, 'Q')
            y += 17
        y += 1
    _rule(out, _NOTES_X+1, y-3.5, _NOTES_X+14, _RED, 1.1)
    for line in _wrap(name, 'H', 10.5, _RIGHT-_NOTES_X-21):
        _text(out, _NOTES_X+20, y, line, 10.5, 'H', _RED)
        y += 14
    return out, y-10


def _rows(songs):
    """Keep one song together when possible. Split large groups at a note boundary."""
    for number, (song, entries) in enumerate(songs, 1):
        notes, note_height, repeat = [], 0, False
        for entry in entries:
            note = _note(entry)
            extra = note[1]+(14 if notes else 0)
            capacity = _LIMIT-(_FIRST if number==1 and not repeat else _NEXT)-35
            if notes and note_height+extra > capacity:
                head = _track(song, number, repeat)
                yield head, notes, max(head[1], note_height)
                notes, note_height, repeat = [], 0, True
            note_height += note[1]+(14 if notes else 0)
            notes.append(note)
        head = _track(song, number, repeat)
        yield head, notes, max(head[1], note_height)


def _paginate(songs):
    # Prefer 16 points above and below a row. Only tighten to 12 points if
    # that saves a whole sheet, e.g. four short requests on a single page.
    rows = list(_rows(songs))

    def arrange(gap):
        sheets = [[]]
        remaining = _LIMIT-_FIRST
        for row in rows:
            room = row[2]+gap
            if room > remaining and sheets[-1]:
                sheets.append([])
                remaining = _LIMIT-_NEXT
            sheets[-1].append(row)
            remaining -= room
        return sheets

    sheets = min((arrange(32), arrange(24)), key=len)
    # Move a row to a short final page if there's room for both dedications.
    if len(sheets)>1:
        prev, last = sheets[-2:]
        if len(last)==1 and len(prev)>2 and last[0][2]+prev[-1][2]+64 <= _LIMIT-_NEXT:
            last.insert(0,prev.pop())
    return sheets


def _paint_rows(out, rows, first):
    y = _FIRST if first else _NEXT
    space = (_LIMIT-y-sum(r[2] for r in rows))/len(rows)
    space = min(space, 66)
    for i, (head, notes, height) in enumerate(rows):
        if i:
            _rule(out, _LEFT, y, _RIGHT)
        top = y+space/2
        out.append(f'q 1 0 0 1 0 {-top:.2f} cm')
        out.extend(head[0])
        for content, size in notes:
            out.extend(content)
            out.append(f'1 0 0 1 0 {-size-14:.2f} cm')
        out.append('Q')
        y += height+space


def render_pdf(page):
    """Use the same print master for the host download and next-day attachment."""
    songs = _songs(page)
    sheets = _paginate(songs)
    pages = []
    for number, rows in enumerate(sheets, 1):
        out = _stationery(page, number, len(sheets), empty=not rows)
        if rows:
            _paint_rows(out, rows, number==1)
        else:
            _text(out, _LEFT, 361, "A few songs to remember", 25, 'I')
            for i, prompt in enumerate(("The song that made us smile", "The song we danced to",
                                        "The song we’ll play on our anniversary")):
                y = 416+i*111
                _text(out, _LEFT, y, f"{i+1:02d}", 15, 'I', _RED)
                _text(out, _SONG_X, y, prompt, 14, 'Q')
                _rule(out, _SONG_X, y+47, _RIGHT)
        pages.append(out)
    return _document(pages)


@lru_cache(maxsize=5)
def _asset(filename):
    data = (_PRINT/filename).read_bytes()
    return (len(data), zlib.compress(data) if filename.endswith('.ttf') else data)


def _font_object(obj, spec):
    """Embed the licensed typeface once per document for dependable email previews."""
    name = spec['name']
    raw_size, compressed = _asset(name+'.ttf')
    program = obj(f"<< /Length {len(compressed)} /Length1 {raw_size} /Filter /FlateDecode >>\nstream\n".encode()
                  + compressed + b"\nendstream")
    flags = 32 | (64 if spec['angle'] else 0) | (2 if not name.startswith('DMSans') else 0)
    box = ' '.join(str(n) for n in spec['box'])
    descriptor = obj(f"<< /Type /FontDescriptor /FontName /{name} /Flags {flags} "
                     f"/FontBBox [{box}] /ItalicAngle {spec['angle']} /Ascent {spec['ascent']} "
                     f"/Descent {spec['descent']} /CapHeight {spec['cap']} /StemV 80 /FontFile2 {program} >>")
    widths = ' '.join(str(n) for n in spec['widths'])
    return obj(f"<< /Type /Font /Subtype /TrueType /BaseFont /{name} /Encoding /WinAnsiEncoding "
               f"/FirstChar 32 /LastChar 255 /Widths [{widths}] /FontDescriptor {descriptor} >>")


def _document(pages):
    """Serialize fixed page/font objects and compressed content into PDF 1.5."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b'']

    def obj(value):
        objects.append(value.encode("ascii") if isinstance(value, str) else value)
        return f"{len(objects)} 0 R"

    info = obj('<< /Title (The Soundtrack of Our Wedding) /Author (Wedding Beats) >>')
    fonts = [f"/{key} {_font_object(obj,spec)}" for key,spec in _FONTS.items()]
    heart = obj("<< /Type /Font /Subtype /Type1 /BaseFont /ZapfDingbats >>")
    fonts.append(f"/Z {heart}")
    length, jpeg = _asset("cover.jpg")
    cover = obj(f"<< /Type /XObject /Subtype /Image /Width 1983 /Height 793 /ColorSpace /DeviceRGB "
                f"/BitsPerComponent 8 /Length {length} /Filter /DCTDecode >>\nstream\n".encode()
                + jpeg + b"\nendstream")
    for key, (face, ordering, encoding, supplement) in _CID.items():
        if not any(f"/{key} " in command for page in pages for command in page):
            continue
        descriptor = obj(f"<< /Type /FontDescriptor /FontName /{face} /Flags 6 /FontBBox [-200 -250 1200 1000] "
                         "/ItalicAngle 0 /Ascent 880 /Descent -120 /CapHeight 700 /StemV 80 >>")
        descendant = obj(f"<< /Type /Font /Subtype /CIDFontType0 /BaseFont /{face} /FontDescriptor {descriptor} "
                         f"/CIDSystemInfo << /Registry (Adobe) /Ordering ({ordering}) /Supplement {supplement} >> /DW 1000 >>")
        ref = obj(f"<< /Type /Font /Subtype /Type0 /BaseFont /{face} /Encoding /{encoding} /DescendantFonts [{descendant}] >>")
        fonts.append(f"/{key} {ref}")
    resources = obj("<< /Font << " + ' '.join(fonts) + f" >> /XObject << /Cover {cover} >> >>")
    kids = []
    for commands in pages:
        data = zlib.compress('\n'.join(commands).encode('ascii'))
        stream = obj(f"<< /Filter /FlateDecode /Length {len(data)} >>\nstream\n".encode() + data + b"\nendstream")
        url = obj("<< /Type /Annot /Subtype /Link /Border [0 0 0] /Rect [473 748 574 775] "
                  "/A << /S /URI /URI (https://weddingbeats.ca/) >> >>")
        kids.append(obj(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources {resources} /Contents {stream} /Annots [{url}] >>"))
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
