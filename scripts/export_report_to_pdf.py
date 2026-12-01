#!/usr/bin/env python3
"""Build CROWDGUARD_PROJECT_REPORT.pdf from the Markdown report (requires weasyprint)."""
from pathlib import Path

import markdown
from weasyprint import HTML

ROOT = Path(__file__).resolve().parents[1]
MD = ROOT / "CROWDGUARD_PROJECT_REPORT.md"
PDF = ROOT / "CROWDGUARD_PROJECT_REPORT.pdf"

CSS = """
  @page { size: A4; margin: 1.8cm; }
  body { font-family: "DejaVu Serif", Georgia, serif; font-size: 10.5pt; line-height: 1.35; color: #111; }
  h1 { font-size: 16pt; page-break-after: avoid; }
  h2 { font-size: 13pt; margin-top: 1.2em; border-bottom: 1px solid #ccc; page-break-after: avoid; }
  h3 { font-size: 11pt; page-break-after: avoid; }
  code { font-family: "DejaVu Sans Mono", monospace; font-size: 9pt; background: #f5f5f5; padding: 0 2px; }
  pre { font-family: "DejaVu Sans Mono", monospace; font-size: 8.5pt; background: #f8f8f8; padding: 8px;
        white-space: pre-wrap; word-wrap: break-word; }
  pre code { background: none; padding: 0; }
  table { border-collapse: collapse; width: 100%; font-size: 9.5pt; margin: 0.8em 0; }
  th, td { border: 1px solid #ccc; padding: 4px 6px; text-align: left; vertical-align: top; }
  th { background: #eee; }
  hr { border: none; border-top: 1px solid #ccc; margin: 1.5em 0; }
  blockquote { margin-left: 0; padding-left: 1em; border-left: 3px solid #ddd; color: #444; }
"""


def main() -> None:
    body = markdown.markdown(
        MD.read_text(encoding="utf-8"),
        extensions=["tables", "fenced_code", "nl2br"],
    )
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>CrowdGuard Project Report</title>
<style>{CSS}</style>
</head>
<body>{body}</body>
</html>"""
    HTML(string=html, base_url=str(ROOT)).write_pdf(PDF)
    print(f"Wrote {PDF} ({PDF.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
