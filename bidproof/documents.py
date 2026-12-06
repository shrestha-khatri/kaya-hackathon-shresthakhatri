"""Load PDF / DOCX / XLSX / CSV / TXT / MD into addressable segments.

Each segment carries a locator ("p.3", "Sheet1!R14", "¶21-40", "L1-40") so every
claim an agent makes can point at an exact place in the source and be checked.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Segment:
    locator: str
    text: str


@dataclass
class Document:
    doc_id: str
    path: str
    kind: str  # spec | bid | datasheet
    segments: list[Segment] = field(default_factory=list)

    def render(self) -> str:
        """Text shown to the model, with a [locator] tag before every block."""
        out = [f"===== DOCUMENT doc_id={self.doc_id} kind={self.kind} ====="]
        for s in self.segments:
            out.append(f"[{s.locator}]\n{s.text}")
        return "\n".join(out)

    @property
    def text(self) -> str:
        return "\n".join(s.text for s in self.segments)

    def segment(self, locator: str) -> Segment | None:
        loc = (locator or "").strip().strip("[]").lower()
        for s in self.segments:
            if s.locator.lower() == loc:
                return s
        return None


def infer_kind(path: str | Path) -> str:
    n = Path(path).name.lower()
    if "spec" in n:
        return "spec"
    if any(k in n for k in ("datasheet", "data_sheet", "data-sheet", "cutsheet", "cut_sheet", "catalog")):
        return "datasheet"
    return "bid"


def _chunk_lines(lines: list[str], size: int, prefix: str) -> list[Segment]:
    segs = []
    for i in range(0, len(lines), size):
        block = [l for l in lines[i : i + size]]
        if any(l.strip() for l in block):
            segs.append(Segment(f"{prefix}{i + 1}-{min(i + size, len(lines))}", "\n".join(block)))
    return segs


def load_document(path: str | Path, kind: str | None = None, doc_id: str | None = None) -> Document:
    p = Path(path)
    kind = kind or infer_kind(p)
    doc = Document(doc_id=doc_id or p.name, path=str(p), kind=kind)
    ext = p.suffix.lower()

    if ext == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(p))
        for i, page in enumerate(reader.pages, 1):
            txt = (page.extract_text() or "").strip()
            if txt:
                doc.segments.append(Segment(f"p.{i}", txt))
        if not doc.segments:
            raise ValueError(f"{p.name}: no extractable text (scanned PDF? run OCR first)")
    elif ext == ".docx":
        import docx

        d = docx.Document(str(p))
        paras = [para.text for para in d.paragraphs]
        for t in d.tables:
            for row in t.rows:
                paras.append(" | ".join(c.text.strip() for c in row.cells))
        doc.segments = _chunk_lines(paras, 25, "¶")
    elif ext in (".xlsx", ".xlsm"):
        import openpyxl

        wb = openpyxl.load_workbook(str(p), data_only=True, read_only=True)
        for ws in wb.worksheets:
            for r_idx, row in enumerate(ws.iter_rows(values_only=True), 1):
                cells = [str(c).strip() for c in row if c is not None and str(c).strip()]
                if cells:
                    doc.segments.append(Segment(f"{ws.title}!R{r_idx}", " | ".join(cells)))
    elif ext == ".csv":
        with open(p, newline="", encoding="utf-8-sig") as f:
            for r_idx, row in enumerate(csv.reader(f), 1):
                cells = [c.strip() for c in row if c.strip()]
                if cells:
                    doc.segments.append(Segment(f"R{r_idx}", " | ".join(cells)))
    else:  # .txt, .md, anything text-like
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        doc.segments = _chunk_lines(lines, 40, "L")

    if not doc.segments:
        raise ValueError(f"{p.name}: document is empty")
    return doc
