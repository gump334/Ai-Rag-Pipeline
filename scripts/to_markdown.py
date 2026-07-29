#!/usr/bin/env python3
"""Convert documents to Markdown for the S3 knowledge base.

Handles the formats the ingestion pipeline can't (or handles badly):

  - Confluence "Export to Word" .doc files (really MIME-wrapped HTML)
  - .html / .htm pages
  - .docx (via macOS textutil)

PDFs are left alone — the pipeline ingests them natively. Uses only the
Python standard library (plus textutil, present on every Mac).

Usage:
    python3 scripts/to_markdown.py file1.doc file2.docx ...
    python3 scripts/to_markdown.py ~/Downloads/*.doc -o ./md-out

Then review the output and upload:
    aws s3 cp md-out/ s3://<bucket>/docs/ --recursive --exclude "*" --include "*.md"
"""

import argparse
import email
import email.policy
import html.parser
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


class HTMLToMarkdown(html.parser.HTMLParser):
    """Minimal HTML → GFM converter: headings, lists, tables, inline marks."""

    BLOCK_SKIP = {"script", "style", "head", "title", "nav", "footer"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.skip_depth = 0
        self.list_stack = []          # "ul" | "ol" entries, for nesting
        self.ol_counters = []
        self.in_pre = False
        self.in_heading = False
        self.in_table = False
        self.table_rows = []
        self.current_row = None
        self.current_cell = None
        self.href = None

    # -- helpers ----------------------------------------------------------
    def emit(self, text):
        if self.current_cell is not None:
            self.current_cell.append(text)
        else:
            self.out.append(text)

    def newline(self, n=2):
        self.emit("\n" * n)

    # -- tag handling ------------------------------------------------------
    def handle_starttag(self, tag, attrs):
        if tag in self.BLOCK_SKIP:
            self.skip_depth += 1
            return
        if self.skip_depth:
            return
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.in_heading = True
            self.newline()
            self.emit("#" * int(tag[1]) + " ")
        elif tag == "p":
            self.newline()
        elif tag == "br":
            # Confluence drops stray <br> inside headings; a newline there
            # would orphan the heading text
            if not self.in_heading:
                self.emit("\n")
        elif tag in ("strong", "b"):
            self.emit("**")
        elif tag in ("em", "i"):
            self.emit("*")
        elif tag == "code" and not self.in_pre:
            self.emit("`")
        elif tag == "pre":
            self.in_pre = True
            self.newline()
            self.emit("```\n")
        elif tag in ("ul", "ol"):
            self.list_stack.append(tag)
            if tag == "ol":
                self.ol_counters.append(0)
        elif tag == "li":
            self.emit("\n" + "  " * (len(self.list_stack) - 1))
            if self.list_stack and self.list_stack[-1] == "ol":
                self.ol_counters[-1] += 1
                self.emit(f"{self.ol_counters[-1]}. ")
            else:
                self.emit("- ")
        elif tag == "a":
            self.href = dict(attrs).get("href")
            self.emit("[")
        elif tag == "table":
            self.in_table = True
            self.table_rows = []
        elif tag == "tr":
            self.current_row = []
        elif tag in ("td", "th"):
            self.current_cell = []
        elif tag == "hr":
            self.newline()
            self.emit("---")
            self.newline()

    def handle_endtag(self, tag):
        if tag in self.BLOCK_SKIP:
            self.skip_depth = max(0, self.skip_depth - 1)
            return
        if self.skip_depth:
            return
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6", "p"):
            self.in_heading = False
            self.newline()
        elif tag in ("strong", "b"):
            self.emit("**")
        elif tag in ("em", "i"):
            self.emit("*")
        elif tag == "code" and not self.in_pre:
            self.emit("`")
        elif tag == "pre":
            self.in_pre = False
            self.emit("\n```")
            self.newline()
        elif tag in ("ul", "ol"):
            if self.list_stack:
                popped = self.list_stack.pop()
                if popped == "ol" and self.ol_counters:
                    self.ol_counters.pop()
            if not self.list_stack:
                self.newline()
        elif tag == "a":
            if self.href and not self.href.startswith(("#", "file:")):
                self.emit(f"]({self.href})")
            else:
                self.emit("]")
            self.href = None
        elif tag in ("td", "th"):
            if self.current_row is not None and self.current_cell is not None:
                cell = "".join(self.current_cell)
                cell = re.sub(r"\s+", " ", cell).strip()
                self.current_row.append(cell)
            self.current_cell = None
        elif tag == "tr":
            if self.current_row:
                self.table_rows.append(self.current_row)
            self.current_row = None
        elif tag == "table":
            self.in_table = False
            self.emit(self._render_table())
            self.newline()

    def handle_data(self, data):
        if self.skip_depth:
            return
        if self.in_pre:
            self.emit(data)
        else:
            # newlines inside HTML text are ordinary whitespace
            self.emit(re.sub(r"\s+", " ", data.replace("\xa0", " ")))

    # -- output ------------------------------------------------------------
    def _render_table(self):
        rows = [r for r in self.table_rows if any(c for c in r)]
        if not rows:
            return ""
        width = max(len(r) for r in rows)
        rows = [r + [""] * (width - len(r)) for r in rows]
        lines = ["\n| " + " | ".join(rows[0]) + " |",
                 "| " + " | ".join(["---"] * width) + " |"]
        lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
        return "\n".join(lines) + "\n"

    def markdown(self):
        text = "".join(self.out)
        text = re.sub(r"[ \t]+\n", "\n", text)      # trailing spaces
        text = re.sub(r"\n{3,}", "\n\n", text)      # collapse blank runs
        text = re.sub(r"(?m)^(#{1,6}) +", r"\1 ", text)
        text = re.sub(r"(?m)^(\s*(?:-|\d+\.)) +", r"\1 ", text)
        return text.strip() + "\n"


def html_to_markdown(html_text: str) -> str:
    parser = HTMLToMarkdown()
    parser.feed(html_text)
    return parser.markdown()


def extract_confluence_html(data: bytes):
    """Return the HTML part of a Confluence 'Export to Word' MIME file."""
    msg = email.message_from_bytes(data, policy=email.policy.default)
    if not msg.is_multipart() and msg.get_content_type() != "text/html":
        return None
    for part in msg.walk():
        if part.get_content_type() == "text/html":
            return part.get_content()
    return None


def docx_to_html(path: Path) -> str:
    if not shutil.which("textutil"):
        sys.exit(f"{path.name}: .docx conversion needs macOS textutil "
                 "(or convert to HTML yourself and rerun)")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "out.html"
        subprocess.run(["textutil", "-convert", "html", str(path),
                        "-output", str(out)], check=True)
        return out.read_text()


def convert(path: Path) -> str:
    data = path.read_bytes()
    suffix = path.suffix.lower()
    head = data[:2048].lstrip()

    if suffix == ".pdf" or data[:4] == b"%PDF":
        sys.exit(f"{path.name}: PDFs don't need conversion — "
                 "upload them to S3 as-is")
    if suffix == ".docx" or data[:2] == b"PK":
        return html_to_markdown(docx_to_html(path))
    if head.startswith((b"<!DOCTYPE", b"<html", b"<HTML")):
        return html_to_markdown(data.decode("utf-8", errors="replace"))

    # Confluence "Export to Word": MIME message with an HTML body part
    confluence_html = extract_confluence_html(data)
    if confluence_html:
        return html_to_markdown(confluence_html)

    if suffix in (".md", ".txt"):
        sys.exit(f"{path.name}: already plain text — upload as-is")
    sys.exit(f"{path.name}: unrecognized format")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("-o", "--out-dir", type=Path, default=Path("md-out"))
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    for src in args.files:
        dest = args.out_dir / (src.stem + ".md")
        dest.write_text(convert(src))
        print(f"{src.name}  ->  {dest}")

    print(f"\nReview the output, then upload:\n"
          f"  aws s3 cp {args.out_dir}/ s3://<bucket>/docs/ --recursive"
          f" --exclude '*' --include '*.md'")


if __name__ == "__main__":
    main()
