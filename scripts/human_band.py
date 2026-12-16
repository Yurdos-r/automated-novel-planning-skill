#!/usr/bin/env python3
"""Build a human-band JSON for chapter_lint.py from a corpus of human-written fiction.

Inputs can be whole-book .txt files (split on 第N章 headings, then sampled evenly),
single-chapter .md/.txt files, or directories of either. The script only reads the
inputs and writes the one output file.

    python human_band.py <out.json> <input>... --label "辰东六部 2005-2016" [--per-book 60]

The band is the P5-P95 range of each narration metric in `chapter_lint.prose_metrics`.
chapter_lint reports values outside it as review hints. It describes how far a
chapter sits from this corpus; it is not a writing target, and a corpus from another
genre or era carries its own style, so record the corpus in the label.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chapter_lint import BAND_METRICS, body_lines, count_cjk, prose_metrics  # noqa: E402

CHAPTER_HEAD_RE = re.compile(
    r"^\s*(?:第[一二三四五六七八九十百千零两\d]+卷[^\n]{0,20}?\s)?第[零一二三四五六七八九十百千两\d]+章[^\n]{0,30}$",
    re.M,
)


def decode(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"cannot decode {path}")


def split_book(text: str, per_book: int, min_cjk: int, max_cjk: int) -> list[str]:
    heads = list(CHAPTER_HEAD_RE.finditer(text))
    chapters = []
    for i, head in enumerate(heads):
        body = text[head.end(): heads[i + 1].start() if i + 1 < len(heads) else len(text)]
        if min_cjk <= count_cjk(body) <= max_cjk:
            chapters.append(body)
    if not chapters:
        return []
    step = max(1, len(chapters) // per_book)
    return chapters[::step][:per_book]


def collect(inputs: list[Path], per_book: int, min_cjk: int, max_cjk: int) -> tuple[list[str], list[str]]:
    texts: list[str] = []
    notes: list[str] = []
    files: list[Path] = []
    for item in inputs:
        if item.is_dir():
            files.extend(sorted(p for p in item.rglob("*") if p.suffix.lower() in {".txt", ".md"}))
        else:
            files.append(item)
    for path in files:
        text = decode(path)
        heads = len(CHAPTER_HEAD_RE.findall(text))
        if heads >= 3:
            picked = split_book(text, per_book, min_cjk, max_cjk)
            texts.extend(picked)
            notes.append(f"{path.name}: {heads} chapter headings, {len(picked)} sampled")
        elif min_cjk <= count_cjk(text) <= max_cjk:
            texts.append(text)
    return texts, notes


def band(values: list[float]) -> dict[str, float]:
    p = statistics.quantiles(values, n=20, method="inclusive")
    q = statistics.quantiles(values, n=4, method="inclusive")
    return {"n": len(values), "p5": round(p[0], 3), "p25": round(q[0], 3), "p50": round(statistics.median(values), 3),
            "p75": round(q[2], 3), "p95": round(p[-1], 3)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build a human-band JSON for chapter_lint.py.")
    parser.add_argument("out", type=Path)
    parser.add_argument("inputs", type=Path, nargs="+")
    parser.add_argument("--label", required=True, help="Corpus description: authors, years, genre")
    parser.add_argument("--per-book", type=int, default=60, help="Chapters sampled evenly per whole-book file")
    parser.add_argument("--min-cjk", type=int, default=1500)
    parser.add_argument("--max-cjk", type=int, default=8000)
    args = parser.parse_args(argv)

    texts, notes = collect(args.inputs, args.per_book, args.min_cjk, args.max_cjk)
    if len(texts) < 20:
        print(f"only {len(texts)} chapters found; need at least 20", file=sys.stderr)
        return 2
    rows = [prose_metrics(body_lines(text)) for text in texts]
    metrics = {}
    for key in BAND_METRICS:
        values = [row[key] for row in rows if row.get(key) is not None]
        if len(values) >= 20:
            metrics[key] = band(values)
    result = {
        "label": args.label,
        "built": dt.date.today().isoformat(),
        "chapters": len(texts),
        "sources": notes,
        "note": "P5-P95 of narration metrics (outside quotes) per chapter. A reference range for review hints, not a writing target.",
        "metrics": metrics,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for key, ref in metrics.items():
        print(f"{BAND_METRICS[key]:14s} P5 {ref['p5']:7.2f}  P50 {ref['p50']:7.2f}  P95 {ref['p95']:7.2f}")
    print(f"{len(texts)} chapters -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
