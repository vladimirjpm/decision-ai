"""Extracts per-page text from a PDF (ADR-017 step 1).

Thin wrapper over pypdf. Returns plain text per page, 1-indexed to match how
a user talks about "page 3" — nothing else. Structure beyond page boundaries
(sections, entities, tags) is a Phase 5 extension, not this module's job.

Multi-column academic PDFs are pypdf's known weak point. Two extraction modes
exist: "plain" (raw stream order) and "layout" (reconstructs position from
glyph x/y coordinates, padding with spaces to preserve horizontal position).
"layout" is the documented fix for column interleaving in theory, but tested
against a real densely-justified two-column paper (COVID long-symptom
literature, the actual corpus this ships for) it was worse: the space-padding
bloats output 3-4x and fragments sentences on whitespace runs, while "plain"
produced clean, correctly-ordered continuous prose for the same pages. Default
to "plain" on that empirical basis, not a theoretical one — re-verify if the
corpus shifts to a PDF type where "plain" visibly interleaves columns.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pypdf import PdfReader


def extract_pages(
    path: str | Path,
    extraction_mode: Literal["plain", "layout"] = "plain",
) -> list[str]:
    """Return one text string per page, in page order (index 0 = page 1)."""
    reader = PdfReader(str(path))
    return [
        page.extract_text(extraction_mode=extraction_mode) or ""
        for page in reader.pages
    ]
