"""Check visible, clickable Wedding Beats credit in the download and email PDF."""
from email import policy
from email.parser import BytesParser
from io import BytesIO
from pathlib import Path
import re
import sys
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import app
from keepsake import render_pdf

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

DOMAIN = "weddingbeats.ca"
HOME = "https://weddingbeats.ca/"
HEADER_HEIGHT = 65


def wedding(count):
    return {
        "slug": "alexandrene", "names": "Alex & René",
        "date": "2027-08-28", "expires": "2027-10-28",
        "songs": [
            {"title": f"Song {i:03}", "artist": "Our band", "played": i % 2 == 0,
             "entries": [
                 {"who": f"Guest{i:03}", "why": "We always danced to this together."},
                 {"who": "HiddenGuest", "why": "HiddenStory", "hidden": True},
             ]}
            for i in range(count)
        ]
    }


def page_runs(pdf):
    """Read the writer's flate-compressed, hex-encoded text without any PDF package."""
    for stream in re.finditer(rb"/Length (\d+) >>\nstream\n", pdf):
        start = stream.end()
        content = zlib.decompress(pdf[start:start+int(stream[1])])
        runs = re.findall(rb"([\d.]+) ([\d.]+) Td <([\da-fA-F]+)> Tj", content)
        if runs:
            yield [(float(x), float(y), bytes.fromhex(value.decode()).decode("cp1252"))
                   for x, y, value in runs]


class TestKeepsakeBranding(unittest.TestCase):
    def check_document(self, pdf, count):
        pages = list(page_runs(pdf))
        self.assertEqual(len(pages), len(re.findall(rb"/Type\s*/Page\b", pdf)))
        if count > 1:
            self.assertGreater(len(pages), 1)
        else:
            self.assertEqual(len(pages), 1)

        self.assertIsNotNone(re.search(rb"/Subtype\s*/Link\b", pdf))
        self.assertIsNotNone(re.search(rb"/S\s*/URI\b", pdf))
        uri = rb"/URI\s*(?:\(" + re.escape(HOME.encode()) + rb"\)|<" + HOME.encode().hex().encode() + rb">)"
        self.assertIsNotNone(re.search(uri, pdf), "PDF lacks the Wedding Beats homepage URL")
        for i, runs in enumerate(pages, 1):
            with self.subTest(page=i):
                header = [text for x, y, text in runs if 0 <= x < 612 and 0 < 792-y <= HEADER_HEIGHT]
                self.assertIn(DOMAIN, header, f"Missing printed domain in page {i} header")

        text = " ".join(value for runs in pages for _, _, value in runs)
        self.assertNotIn("HiddenGuest", text)
        self.assertNotIn("HiddenStory", text)
        for i in range(count):
            self.assertIn(f"Guest{i:03}", text)

    def test_empty_brief_and_paginated(self):
        for count in (0, 1, 21):
            with self.subTest(count=count):
                self.check_document(render_pdf(wedding(count)), count)

    @unittest.skipUnless(PdfReader, "Optional independent PDF annotation check")
    def test_homepage_link_overlaps_printed_domain_on_every_page(self):
        for count in (0, 1, 21):
            reader = PdfReader(BytesIO(render_pdf(wedding(count))), strict=True)
            for i, page in enumerate(reader.pages, 1):
                with self.subTest(count=count, page=i):
                    top = float(page.mediabox.top)
                    printed = []

                    def visit(text, cm, tm, font, size):
                        if text.strip() == DOMAIN:
                            x = tm[4]*cm[0] + tm[5]*cm[2] + cm[4]
                            y = tm[4]*cm[1] + tm[5]*cm[3] + cm[5]
                            if 0 < top-y <= HEADER_HEIGHT:
                                printed.append((x + size/3, y + size/3))

                    page.extract_text(visitor_text=visit)
                    self.assertTrue(printed, "The reader found no lowercase header domain")
                    hits = []
                    for ref in page.get("/Annots", []):
                        annot = ref.get_object()
                        if annot.get("/Subtype") != "/Link" or "/A" not in annot:
                            continue
                        action = annot["/A"]
                        if action.get("/S") != "/URI" or action.get("/URI") != HOME:
                            continue
                        left, bottom, right, high = map(float, annot["/Rect"])
                        if top-HEADER_HEIGHT <= bottom < high <= top:
                            hits.extend((x, y) for x, y in printed if left <= x <= right and bottom <= y <= high)
                    self.assertTrue(hits, "No clickable homepage link at the visible header domain")

    def test_emailed_attachment_matches_download(self):
        page = wedding(21)
        raw = app.compose("keepsake", "couple@example.com", page,
                          link="https://alexandrene.weddingbeats.ca/")
        mail = BytesParser(policy=policy.default).parsebytes(raw)
        attachments = list(mail.iter_attachments())
        self.assertEqual(len(attachments), 1)
        self.assertEqual(attachments[0].get_content_type(), "application/pdf")
        attached = attachments[0].get_payload(decode=True)
        self.assertTrue(attached == render_pdf(page), "The emailed PDF differs from the download")
        self.check_document(attached, 21)


if __name__ == "__main__":
    unittest.main()
