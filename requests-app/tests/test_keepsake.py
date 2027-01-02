"""Run with python -m unittest discover -s tests -p test_keepsake.py."""
import io
from pathlib import Path
import re
import sys
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from keepsake import email_content, render_pdf

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None


def wedding():
    return {
        "names": "Maya & Leo",
        "date": "2027-12-31",
        "expires": "2028-02-29",
        "email": "never-printed@example.com",
        "songs": [
            {"title": "September", "artist": "Earth, Wind & Fire", "played": True,
             "entries": [{"who": "Jess", "why": "Our first dance!"},
                         {"who": "Léa", "why": "One for the cousins."},
                         {"who": "Poison", "why": "Not for public view", "hidden": True}]},
            {"title": "Unplayed favourite", "artist": "Our band", "played": False,
             "entries": [{"who": "", "why": ""}]},
            {"title": "Hidden favourite", "artist": "Our band", "played": False,
             "entries": [{"who": "Poison", "why": "Private", "hidden": True}]}
        ]
    }


def streams(data):
    """Verify every compressed stream is independent and has an accurate byte count."""
    for match in re.finditer(rb"/Length (\d+) >>\nstream\n", data):
        stop = match.end()+int(match[1])
        assert data[stop:].startswith(b"\nendstream")
        yield zlib.decompress(data[match.end():stop])


def visible_latin(data):
    return " ".join(bytes.fromhex(run.decode()).decode("cp1252", "replace")
                    for page in streams(data) for run in re.findall(rb"<([a-f0-9]+)> Tj", page))


class TestKeepsake(unittest.TestCase):
    def test_visible_requests_only(self):
        data = render_pdf(wedding())
        self.assertTrue(data.startswith(b"%PDF-"))
        self.assertTrue(data.endswith(b"%%EOF\n"))
        body = visible_latin(data)
        for text in ("The Soundtrack of Our Wedding", "Maya & Leo", "December 31, 2027",
                     "Earth, Wind & Fire", "Jess", "Our first dance!", "Léa", "One for the cousins.",
                     "Unplayed favourite", "Anonymous guest"):
            self.assertIn(text, body)
        for secret in ("Poison", "Hidden favourite", "never-printed", "Not for public view"):
            self.assertNotIn(secret, body)
        self.assertEqual(body.count("September"), 1)

    def test_empty_keepsake_and_message(self):
        page = wedding()
        page["songs"] = []
        self.assertIn("A few songs to remember", visible_latin(render_pdf(page)))
        subject, plain, html = email_content("keepsake", page)
        self.assertIn("space to write", plain)
        self.assertIn("space to write", html)

    def test_pdf_text_treated_as_data(self):
        page = wedding()
        page["songs"][0]["entries"][0]["why"] = r") Tj ET /JS (doSomething) \ /OpenAction"
        data = render_pdf(page)
        self.assertTrue(all(b"/OpenAction" not in s and b"/JS" not in s for s in streams(data)))
        self.assertIn("/OpenAction", visible_latin(data))

    def test_multiple_pages_long_strings_and_duplicate_requests(self):
        page = wedding()
        page["names"] = "W"*52
        song = dict(title="W"*100, artist="W"*80,
                    entries=[{"who": f"Guest{i:03}", "why": "W"*280} for i in range(47)])
        page["songs"] = [song]
        data = render_pdf(page)
        start = int(data.split(b"startxref\n")[1].splitlines()[0])
        self.assertEqual(data[start:start+4], b"xref")
        pages = list(streams(data))
        self.assertGreater(len(pages), 10)
        self.assertEqual(len(pages), data.count(b"/Type /Page "))
        text = visible_latin(data)
        for i in range(47):
            self.assertEqual(text.count(f"Guest{i:03}"), 1)

    @unittest.skipUnless(PdfReader is not None, "Optional pypdf cross-reader test")
    def test_unicode_round_trip(self):
        page = wedding()
        page["songs"][0]["entries"] = [dict(who="愛婷", why="我希望你能记住这首歌。"),
                                        dict(who="친구", why="사랑해요."),
                                        dict(who="家族", why="とても良い歌です。")]
        pdf = PdfReader(io.BytesIO(render_pdf(page)), strict=True)
        text = "\n".join(p.extract_text() for p in pdf.pages)
        for word in ["愛婷", "记住", "친구", "사랑해요", "家族", "良い歌"]:
            self.assertIn(word, text)

    def test_links_and_trust_boundary(self):
        page = wedding()
        page["names"] = "UNVERIFIED NAME"
        link = "https://requests.weddingbeats.ca/#token=example&event=1"
        for kind in ("create", "host", "dj"):
            subject, plain, html = email_content(kind, page=page, link=link)
            self.assertIn(link, plain)
            self.assertIn('href="https://requests.weddingbeats.ca/#token=example&amp;event=1"', html)
            self.assertNotIn("UNVERIFIED NAME", subject+plain+html)
            self.assertNotIn("never-printed", subject+plain+html)
            self.assertIn("15 minutes", plain)
            self.assertIn("once", plain)
            self.assertRaises(ValueError, email_content, kind, page, "javascript:alert(1)")
            self.assertRaises(ValueError, email_content, kind, page, None)

    def test_keepsake_mail_includes_exact_deletion_day(self):
        subject, plain, html = email_content("keepsake", wedding(), "https://example.weddingbeats.ca/")
        self.assertIn("Maya &amp; Leo", html)
        for body in (plain, html):
            for text in ("February 29, 2028", "Vancouver time", "two months", "thank you", "amazing wedding day", "PDF"):
                self.assertIn(text, body)

    def test_email_preserves_original_script_when_pdf_font_support_varies(self):
        page = wedding()
        note = "شكراً ❤️ <b>🎶</b>"
        page["songs"][0]["entries"][0]["why"] = note
        page["songs"][0]["entries"][2]["why"] = "Private 🥰"
        _, plain, html = email_content("keepsake", page)
        self.assertIn(note, plain)
        self.assertIn("شكراً ❤️ &lt;b&gt;🎶&lt;/b&gt;", html)
        self.assertNotIn("Private", plain+html)
        self.assertNotIn("One for the cousins.", plain)
        self.assertTrue(render_pdf(page).startswith(b"%PDF"))

    def test_daily_escapes_only_new_items(self):
        page = wedding()
        item = dict(title="<script>", artist="A&B", who="Anonymous", why="</div><img src=x>")
        subject, plain, html = email_content("daily", page, entries=[item])
        self.assertIn("1 new song request", subject)
        self.assertIn("<script>", plain)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("A&amp;B", html)
        self.assertNotIn("<img", html)
        self.assertNotIn("September", plain+html)
        self.assertRaises(ValueError, email_content, "daily", page, entries=[])
        self.assertRaises(ValueError, email_content, "daily", page, entries=[dict(item, hidden=True)])


if __name__ == "__main__":
    unittest.main()
