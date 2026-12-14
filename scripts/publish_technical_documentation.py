"""Build the formal Quezio document from its Markdown and cover template."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.image.image import Image
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Inches, Pt, RGBColor
from markdown_it import MarkdownIt
from markdown_it.tree import SyntaxTreeNode

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/TECHNICAL_DOCUMENTATION.md"
COVER = ROOT / "docs/assets/technical_documentation/cover-template.docx"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
GDOC = "application/vnd.google-apps.document"


def inline(p, node, *, bold=False, italic=False, link=None):
    """Render supported Markdown inline nodes; never silently drop unknown content."""
    kind = node.type
    if kind in {"inline", "strong", "em", "link"}:
        if kind == "link":
            target = node.attrs["href"]
            if not target.startswith(("https://", "http://")):
                raise ValueError(f"Unsupported hyperlink: {target}")
            link = OxmlElement("w:hyperlink")
            link.set(qn("r:id"), p.part.relate_to(target, RT.HYPERLINK, is_external=True))
            p._p.append(link)
        for child in node.children:
            inline(p, child, bold=bold or kind == "strong", italic=italic or kind == "em", link=link)
        return
    if kind not in {"text", "code_inline", "softbreak", "hardbreak"}:
        raise ValueError(f"Unsupported inline Markdown: {kind}")
    text = {"softbreak": " ", "hardbreak": "\n"}.get(kind, node.content)
    run = p.add_run(text)
    if bold:
        run.bold = True
    if italic:
        run.italic = True
    if kind == "code_inline":
        run.font.name = "Courier New"
    if link is not None:
        run.font.color.rgb = RGBColor.from_string("0563C1")
        run.underline = True
        link.append(run._r)


def list_numbering(document, ordered, start):
    numbering = document.part.numbering_part.element
    fmt = "decimal" if ordered else "bullet"
    for abstract in numbering.findall(qn("w:abstractNum")):
        level = abstract.find(qn("w:lvl"))
        if level is not None and level.find(qn("w:numFmt")).get(qn("w:val")) == fmt:
            num = numbering.add_num(int(abstract.get(qn("w:abstractNumId"))))
            num.add_lvlOverride(0).add_startOverride(start)
            return num.numId
    raise ValueError(f"Cover template lacks {fmt} numbering")


def build_document(source: Path, cover: Path, output: Path):
    document = Document(cover)
    root = SyntaxTreeNode(MarkdownIt("commonmark").enable("table").parse(source.read_text(encoding="utf-8")))
    if not root.children or root.children[0].type != "heading":
        raise ValueError("The body must start with a heading")
    # Google Docs exports some integral twip values as decimal strings.
    for margins in document.element.xpath(".//w:pgMar"):
        for attribute, value in list(margins.attrib.items()):
            margins.set(attribute, str(round(float(value))))
    section = document.sections[-1]
    width = section.page_width - section.left_margin - section.right_margin
    pending_caption = False
    for index, block in enumerate(root.children):
        kind = block.type
        if pending_caption and not (kind == "paragraph" and re.match(r"^Figure \d+\.", block.children[0].children[0].content)):
            raise ValueError("Every figure must be followed by a Figure N. caption")
        if kind == "heading":
            p = document.add_paragraph(style=f"Heading {block.tag[1:]}")
            p.paragraph_format.page_break_before = index == 0
            inline(p, block.children[0])
        elif kind == "paragraph":
            content = block.children[0]
            if len(content.children) == 1 and content.children[0].type == "image":
                image = content.children[0]
                path = (source.parent / image.attrs["src"]).resolve()
                if not path.is_relative_to(source.parent.resolve()) or path.suffix.lower() != ".png":
                    raise ValueError(f"Expected a local PNG under the Markdown directory: {path}")
                bitmap = Image.from_file(str(path))
                p = document.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.keep_with_next = True
                shape = p.add_run().add_picture(str(path), width=min(width, int(Inches(4.5) * bitmap.px_width / bitmap.px_height)))
                shape._inline.docPr.set("descr", image.content)
                pending_caption = True
            else:
                p = document.add_paragraph()
                inline(p, content, italic=pending_caption)
                if pending_caption:
                    p.paragraph_format.keep_together = True
                    for run in p.runs:
                        run.font.size = Pt(10)
                pending_caption = False
        elif kind in {"bullet_list", "ordered_list"}:
            num_id = list_numbering(document, kind == "ordered_list", int(block.attrs.get("start", 1)))
            for item in block.children:
                if len(item.children) != 1 or item.children[0].type != "paragraph":
                    raise ValueError("Only single-paragraph, unnested list items are supported")
                p = document.add_paragraph()
                num = p._p.get_or_add_pPr().get_or_add_numPr()
                num.get_or_add_ilvl().val = 0
                num.get_or_add_numId().val = num_id
                inline(p, item.children[0].children[0])
        elif kind == "table":
            rows = [row for group in block.children for row in group.children]
            columns = len(rows[0].children)
            table = document.add_table(rows=len(rows), cols=columns)
            table.autofit = False
            widths = [int(width * 0.35), int(width * 0.65)] if columns == 2 else [width // columns] * columns
            for col, w in zip(table.columns, widths, strict=True):
                col.width = w
            borders = OxmlElement("w:tblBorders")
            for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
                border = OxmlElement(f"w:{edge}")
                border.set(qn("w:val"), "single")
                border.set(qn("w:sz"), "4")
                border.set(qn("w:color"), "CCCCCC")
                borders.append(border)
            table._tbl.tblPr.append(borders)
            for row_index, row in enumerate(rows):
                for col_index, cell in enumerate(row.children):
                    target = table.cell(row_index, col_index)
                    target.width = widths[col_index]
                    inline(target.paragraphs[0], cell.children[0], bold=row_index == 0)
            table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
        elif kind == "fence":
            p = document.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.keep_together = True
            run = p.add_run(block.content.rstrip("\n"))
            run.font.name = "Courier New"
            run.font.size = Pt(9)
        else:
            raise ValueError(f"Unsupported block Markdown: {kind}")
    if pending_caption:
        raise ValueError("Missing final figure caption")
    document.save(output)


def publish(output: Path, oauth_client: Path, title: str, folder_id: str | None, replace_id: str | None):
    """Explicit publication only. Replacing a native Doc replaces its whole content."""
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    scope = "drive" if folder_id or replace_id else "drive.file"
    credentials = InstalledAppFlow.from_client_secrets_file(
        str(oauth_client), [f"https://www.googleapis.com/auth/{scope}"]
    ).run_local_server(port=0)
    files = build("drive", "v3", credentials=credentials).files()
    media = MediaFileUpload(str(output), mimetype=DOCX, resumable=False)
    fields = "id,mimeType,webViewLink"
    if replace_id:
        target = files.get(fileId=replace_id, fields="mimeType,capabilities(canEdit)", supportsAllDrives=True).execute()
        if target["mimeType"] != GDOC or not target["capabilities"]["canEdit"]:
            raise ValueError("Replacement target must be an editable native Google Doc")
        result = files.update(fileId=replace_id, media_body=media, fields=fields, supportsAllDrives=True).execute()
    else:
        metadata = {"name": title, "mimeType": GDOC}
        if folder_id:
            metadata["parents"] = [folder_id]
        result = files.create(body=metadata, media_body=media, fields=fields, supportsAllDrives=True).execute()
    if result["mimeType"] != GDOC:
        raise RuntimeError("Google did not return a native Google Doc")
    print(result.get("webViewLink") or f"https://docs.google.com/document/d/{result['id']}/edit")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--cover", type=Path, default=COVER)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--oauth-client", type=Path, help="Publish using a Google desktop OAuth client JSON")
    parser.add_argument("--title", default="semANT 2026 - Technick\u00e1 Dokumentace k Software Quezio")
    destination = parser.add_mutually_exclusive_group()
    destination.add_argument("--folder-id", help="Create a new document in an existing Drive folder")
    destination.add_argument("--replace-id", help="Replace the entire content of this native Google Doc")
    parser.add_argument("--confirm-replace", action="store_true", help="Confirm destructive full-content replacement")
    args = parser.parse_args()
    if (args.folder_id or args.replace_id) and not args.oauth_client:
        parser.error("Publishing requires --oauth-client")
    if bool(args.replace_id) != args.confirm_replace:
        parser.error("--replace-id requires --confirm-replace, and vice versa")
    if args.output.suffix.lower() != ".docx":
        parser.error("Output must be a DOCX file")
    if args.output.resolve() in {args.cover.resolve(), args.source.resolve()}:
        parser.error("Output must not overwrite an authoritative source")
    build_document(args.source, args.cover, args.output)
    print(f"Built {args.output}")
    if args.oauth_client:
        publish(args.output, args.oauth_client, args.title, args.folder_id, args.replace_id)


if __name__ == "__main__":
    main()
