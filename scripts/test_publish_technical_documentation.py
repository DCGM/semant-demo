"""Offline checks for the formal document generator."""

import tempfile
import unittest
from pathlib import Path

from docx import Document

from publish_technical_documentation import COVER, SOURCE, build_document


class TechnicalDocumentationTest(unittest.TestCase):
    def test_build_current_document(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "document.docx"
            build_document(SOURCE, COVER, output)
            document = Document(output)
            cover = Document(COVER)
            self.assertEqual(len(document.inline_shapes), len(cover.inline_shapes) + 6)
            self.assertGreater(len(document.tables), len(cover.tables))
            self.assertEqual(
                [p.text for p in document.paragraphs[:len(cover.paragraphs)]],
                [p.text for p in cover.paragraphs],
            )
            captions = [p.text for p in document.paragraphs if p.text.startswith("Figure ")]
            self.assertEqual(len(captions), 6)
            for i, caption in enumerate(captions, 1):
                self.assertTrue(caption.startswith(f"Figure {i}."))
            headings = [p.text for p in document.paragraphs if p.style.name.startswith("Heading")]
            self.assertEqual(headings[0], "Usage overview")
            self.assertEqual(headings[-1], "References")

    def test_missing_image_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.md"
            source.write_text("# Title\n\n![missing](missing.png)\n\nFigure 1. Missing.\n")
            output = root / "output.docx"
            with self.assertRaises((ValueError, FileNotFoundError)):
                build_document(source, COVER, output)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
