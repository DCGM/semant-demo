"""Check that relative links in the project's Markdown resolve (#687, #957).

Stdlib only, no network; run from anywhere:

    python scripts/check_doc_links.py                 # every tracked *.md (CI, make check-docs)
    python scripts/check_doc_links.py --untracked     # also new, not yet added files
    python scripts/check_doc_links.py docs/A.md B.md  # only these files (tracked or not)

A link is broken when its path does not exist, or when its fragment names no heading or
explicit anchor of a Markdown target: ``#section`` in the same file, ``docs/A.md#section``
in another. Headings get GitHub's ids: the rendered heading text lowercased, characters other
than letters, digits, marks, spaces, ``-`` and ``_`` removed, spaces turned into ``-``, and
``-1``, ``-2``... appended to repeated ones. Explicit anchors are HTML ``id``/``name``
attributes. Fragments are compared case-insensitively after URL decoding; ``#top`` and an
empty fragment are always valid. Not checked: external URLs, fragments of non-Markdown
targets (``script.py#L10``), and setext (underlined) headings, which the project does not use.
Links and headings inside fenced code blocks and inline code are ignored. Exits 1 listing
each broken link.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import unicodedata
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
EXCLUDED = ("semant_demo_frontend/src/generated/",)
FENCE = re.compile(r"^(```|~~~).*?^\1", re.S | re.M)
INLINE_CODE = re.compile(r"`[^`\n]*`")
# [text](target) and ![alt](target "title"); reference definitions "[id]: target".
LINK = re.compile(r"\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)|^\s*\[[^\]]+\]:\s*(\S+)", re.M)
ATX_HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$", re.M)
HTML_ANCHOR = re.compile(r"<[a-zA-Z][^>]*?\s(?:id|name)\s*=\s*[\"']([^\"']+)[\"']", re.I)
FRONT_MATTER = re.compile(r"\A---\n.*?\n---\n", re.S)
ALWAYS_VALID = {"", "top"}


def _git_files(*args: str) -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z", *args, "*.md"], cwd=ROOT, check=True,
                         capture_output=True, text=True).stdout
    return [f for f in out.split("\0") if f and not f.startswith(EXCLUDED)]


def markdown_files(untracked: bool = False) -> list[str]:
    """Tracked Markdown files, and with ``untracked`` also new files git does not ignore."""
    files = set(_git_files())
    if untracked:
        files.update(_git_files("--others", "--exclude-standard"))
    return sorted(files)


def _without_code(text: str) -> str:
    return INLINE_CODE.sub("", FENCE.sub("", text))


def heading_text(raw: str) -> str:
    """A heading's text as GitHub renders it: code spans, links, images, emphasis and HTML
    reduced to their visible text."""
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", raw)          # images
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)     # inline links
    text = re.sub(r"\[([^\]]*)\]\[[^\]]*\]", r"\1", text)    # reference links
    text = re.sub(r"<[^>]+>", "", text)                       # HTML tags
    text = text.replace("`", "")
    text = re.sub(r"(\*{1,3})(\S.*?\S|\S)\1", r"\2", text)   # *emphasis*, **strong**
    return text.strip()


def slug(text: str) -> str:
    """GitHub's id for a heading text (github-slugger), without the duplicate suffix."""
    kept = (ch for ch in text.lower()
            if ch in " -_" or unicodedata.category(ch)[0] in "LNM")
    return "".join(kept).replace(" ", "-")


@lru_cache(maxsize=None)
def anchors(path: Path) -> frozenset[str]:
    """Lowercased ids a Markdown file defines: its headings' and its explicit HTML anchors."""
    text = FRONT_MATTER.sub("", path.read_text(encoding="utf-8"))
    code_free = FENCE.sub("", text)
    ids: set[str] = set()
    seen: dict[str, int] = {}
    for match in ATX_HEADING.finditer(code_free):
        base = slug(heading_text(match.group(1)))
        count = seen.get(base, 0)
        seen[base] = count + 1
        ids.add(base if count == 0 else f"{base}-{count}")
    ids.update(a.lower() for a in HTML_ANCHOR.findall(code_free))
    return frozenset(ids)


def _fragment_ok(target: Path, fragment: str) -> bool:
    if target.suffix.lower() != ".md" or not target.is_file():
        return True
    name = unquote(fragment).lower()
    return name in ALWAYS_VALID or name in anchors(target)


def broken_links(relative: str) -> list[str]:
    path = ROOT / relative
    text = _without_code(FRONT_MATTER.sub("", path.read_text(encoding="utf-8")))
    broken = []
    for match in LINK.finditer(text):
        target = match.group(1) or match.group(2)
        if re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:", target):
            continue
        file_part, _, fragment = target.partition("#")
        file_part = file_part.split("?", 1)[0]
        if not file_part:
            resolved = path
        elif file_part.startswith("/"):
            resolved = ROOT / file_part.lstrip("/")
        else:
            resolved = path.parent / file_part
        if not resolved.exists() or (fragment and not _fragment_ok(resolved, fragment)):
            broken.append(target)
    return broken


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("files", nargs="*", help="Markdown files to check (default: all tracked)")
    parser.add_argument("--untracked", action="store_true",
                        help="also check new Markdown files git does not ignore")
    args = parser.parse_args(argv)
    if args.files:
        files = sorted({str(Path(f).resolve().relative_to(ROOT)) for f in args.files})
    else:
        files = markdown_files(untracked=args.untracked)
    failures = [(f, target) for f in files for target in broken_links(f)]
    for f, target in failures:
        print(f"{f}: broken link {target}")
    print(f"Checked relative links in {len(files)} Markdown files: {len(failures)} broken.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
