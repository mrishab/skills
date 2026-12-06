#!/usr/bin/env python3
"""
Humanizer chunker and full-catalog AI writing marker scanner.

Combines:
1. humzakt/ai-writing-markers (Hugging Face Dataset, 87 curated markers)
2. Graphite "AI Tells" (2026 + Opus 5.5 Update, 13,116 unique tells >= 2x)
3. Optional Hugging Face sequence-classification detector model (--hf-model)

Designed for iterative /goal loops: chunk a document, scan per chunk,
fix flagged prose, and re-verify until 0 blocking markers remain.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from dataclasses import dataclass
from statistics import mean, pstdev
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
RESOURCES_DIR = HERE.parent / "resources"
DEFAULT_HUMZAKT = RESOURCES_DIR / "humzakt_markers.json"
DEFAULT_GRAPHITE = RESOURCES_DIR / "graphite_tells.json.gz"
HUMZAKT_HF_RAW = (
    "https://huggingface.co/datasets/humzakt/ai-writing-markers/raw/main/markers.json"
)

STOP_HEADINGS = {
    "a", "an", "and", "as", "at", "but", "by", "for", "from", "in",
    "into", "nor", "of", "on", "or", "over", "per", "the", "to", "vs", "with",
}

UNDUE_SIGNIFICANCE_RX = re.compile(
    r"\b(?:reflects\s+(?:a\s+)?broader|marking\s+a\s+(?:pivotal\s+)?shift|"
    r"broader\s+implications|pivotal\s+moment|watershed\s+moment|"
    r"stands\s+as\s+a|serves\s+as\s+a|left\s+an\s+indelible\s+mark|"
    r"enduring\s+legacy|shaping\s+the\s+future\s+of)\b",
    re.IGNORECASE,
)

OUTLINE_CONCLUSION_RX = re.compile(
    r"\b(?:challenges\s+and\s+future\s+prospects|looking\s+ahead|"
    r"the\s+road\s+ahead|as\s+we\s+move\s+forward|"
    r"in\s+conclusion|to\s+summarize)\b",
    re.IGNORECASE,
)

INLINE_HEADER_LIST_RX = re.compile(
    r"^\s*(?:[-*+]|\d+[.)])\s+\*\*[^*]{2,80}\*\*\s*:", re.MULTILINE
)

RULE_OF_THREE_RX = re.compile(
    r"\b[\w-]+,\s+[\w-]+,?\s+(?:and|or)\s+[\w-]+\b", re.IGNORECASE
)

WORD_RX = re.compile(r"\b[\w'-]+\b")
TOKEN_RX = re.compile(r"[a-zA-Z0-9]+(?:'[a-zA-Z0-9]+)?")


@dataclass
class Chunk:
    id: str
    start_line: int
    end_line: int
    heading: str
    raw_lines: list[tuple[int, str]]
    prose_lines: list[tuple[int, str]]
    word_count: int


def strip_inline_protected(line: str) -> str:
    """Mask inline code and link URLs so code/URLs never trigger prose markers."""
    line = re.sub(r"`[^`]+`", " ", line)
    line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
    line = re.sub(r"https?://\S+", " ", line)
    return line


def extract_prose_lines(lines: list[str]) -> list[tuple[int, str, bool]]:
    """
    Return list of (1-based line_no, text, is_editable_prose).
    Protects YAML frontmatter, fenced code blocks, tables, and blockquotes.
    """
    result: list[tuple[int, str, bool]] = []
    in_frontmatter = False
    in_fence = False
    fence_marker = ""

    for idx, raw in enumerate(lines, start=1):
        stripped = raw.strip()

        if idx == 1 and stripped == "---":
            in_frontmatter = True
            result.append((idx, raw, False))
            continue
        if in_frontmatter:
            result.append((idx, raw, False))
            if stripped == "---":
                in_frontmatter = False
            continue

        fence_match = re.match(r"^(`{3,}|~{3,})", stripped)
        if fence_match:
            marker = fence_match.group(1)[0]
            if not in_fence:
                in_fence = True
                fence_marker = marker
            elif marker == fence_marker:
                in_fence = False
                fence_marker = ""
            result.append((idx, raw, False))
            continue
        if in_fence:
            result.append((idx, raw, False))
            continue

        # Protect blockquotes and markdown tables
        if stripped.startswith(">") or (
            stripped.startswith("|") and stripped.endswith("|")
        ):
            result.append((idx, raw, False))
            continue

        result.append((idx, raw, True))

    return result


def chunk_document(text: str, target_words: int = 550) -> list[Chunk]:
    """Split document into ~target_words chunks at heading/paragraph boundaries."""
    lines = text.splitlines()
    annotated = extract_prose_lines(lines)

    # Group into atomic blocks separated by blank lines or headings
    blocks: list[list[tuple[int, str, bool]]] = []
    current: list[tuple[int, str, bool]] = []
    for item in annotated:
        _, raw, is_prose = item
        is_heading = is_prose and bool(re.match(r"^\s{0,3}#{1,6}\s+\S", raw))
        if is_heading and current:
            blocks.append(current)
            current = [item]
        elif not raw.strip() and current:
            current.append(item)
            blocks.append(current)
            current = []
        else:
            current.append(item)
    if current:
        blocks.append(current)

    chunks: list[Chunk] = []
    buf: list[tuple[int, str, bool]] = []
    buf_words = 0
    active_heading = "(top)"

    def flush_buf() -> None:
        nonlocal buf, buf_words
        if not buf:
            return
        prose_only = [
            (ln, strip_inline_protected(txt))
            for ln, txt, is_p in buf
            if is_p and txt.strip()
        ]
        if prose_only:
            cid = f"C{len(chunks) + 1}"
            chunks.append(
                Chunk(
                    id=cid,
                    start_line=buf[0][0],
                    end_line=buf[-1][0],
                    heading=active_heading,
                    raw_lines=[(ln, txt) for ln, txt, _ in buf],
                    prose_lines=prose_only,
                    word_count=buf_words,
                )
            )
        buf = []
        buf_words = 0

    for blk in blocks:
        blk_heading = None
        for _, txt, is_p in blk:
            if is_p and re.match(r"^\s{0,3}#{1,6}\s+\S", txt):
                blk_heading = txt.strip()
                break
        blk_words = sum(
            len(WORD_RX.findall(strip_inline_protected(txt)))
            for _, txt, is_p in blk
            if is_p
        )
        # Flush on new top-level/sub-heading if current chunk already substantial
        if blk_heading and buf and buf_words >= int(target_words * 0.45):
            flush_buf()
        if blk_heading:
            active_heading = blk_heading

        if buf and buf_words + blk_words > target_words and buf_words >= int(target_words * 0.6):
            flush_buf()

        buf.extend(blk)
        buf_words += blk_words

    flush_buf()
    return chunks


class MarkerCatalog:
    """Loaded catalog of humzakt (87) + Graphite (13,116) AI writing markers."""

    def __init__(self, humzakt_data: dict, graphite_data: dict):
        self.humzakt = humzakt_data
        self.graphite = graphite_data
        self.ngram_index: dict[tuple[str, ...], dict[str, Any]] = {}
        self.max_ngram = 1
        self.frame_index: dict[str, list[tuple[list[str], dict[str, Any]]]] = defaultdict(list)

        for entry in graphite_data.get("tells", []):
            toks = [t.lower() for t in entry["term"].split()]
            if not toks:
                continue
            if entry["kind"] == "ngram":
                key = tuple(toks)
                self.ngram_index[key] = entry
                if len(toks) > self.max_ngram:
                    self.max_ngram = len(toks)
            elif entry["kind"] == "frame":
                self.frame_index[toks[0]].append((toks, entry))


def load_catalog(
    humzakt_path: pathlib.Path = DEFAULT_HUMZAKT,
    graphite_path: pathlib.Path = DEFAULT_GRAPHITE,
    hf_sync: bool = False,
) -> MarkerCatalog:
    if hf_sync:
        req = urllib.request.Request(
            HUMZAKT_HF_RAW, headers={"User-Agent": "humanizer-skill/1.0"}
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            humzakt_data = json.loads(resp.read().decode("utf-8"))
        humzakt_path.write_text(json.dumps(humzakt_data, indent=2) + "\n", encoding="utf-8")
    else:
        humzakt_data = json.loads(humzakt_path.read_text(encoding="utf-8"))

    with gzip.open(graphite_path, "rt", encoding="utf-8") as fh:
        graphite_data = json.load(fh)

    return MarkerCatalog(humzakt_data, graphite_data)


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p for p in parts if p.strip()]


def find_humzakt_hits(chunk: Chunk, humzakt_data: dict) -> tuple[list[dict], dict]:
    """Run all 87 humzakt/ai-writing-markers checks on a chunk."""
    prose_text = "\n".join(txt for _, txt in chunk.prose_lines)
    hits: list[dict] = []

    def line_matches(pattern: str, flags: int = re.IGNORECASE | re.MULTILINE) -> list[tuple[int, str]]:
        rx = re.compile(pattern, flags)
        found = []
        for ln, txt in chunk.prose_lines:
            for m in rx.finditer(txt):
                found.append((ln, m.group(0)))
        return found

    for cat in humzakt_data.get("categories", []):
        cid = cat["id"]
        if cid in ("vocabulary", "transitions", "phrases"):
            for m in cat["markers"]:
                term = m["term"]
                escaped = re.escape(term).replace(r"\ ", r"\s+")
                if m.get("position") == "sentence_start":
                    pat = r"(?:(?<=^)|(?<=[.!?]\s))" + escaped + r"\b"
                elif re.match(r"\w", term):
                    pat = r"\b" + escaped + r"\b"
                else:
                    pat = escaped
                matches = line_matches(pat)
                if matches:
                    hits.append(
                        {
                            "source": "humzakt",
                            "category": cid,
                            "term": term,
                            "count": len(matches),
                            "lines": sorted(set(ln for ln, _ in matches)),
                            "blocking": True,
                            "note": m.get("note", ""),
                        }
                    )
        elif cid == "structural":
            for m in cat["markers"]:
                term = m["term"]
                matches: list[tuple[int, str]] = []
                if term == "rule_of_three":
                    for ln, txt in chunk.prose_lines:
                        for rm in RULE_OF_THREE_RX.finditer(txt):
                            matches.append((ln, rm.group(0)))
                elif term == "undue_emphasis_on_significance":
                    for ln, txt in chunk.prose_lines:
                        for rm in UNDUE_SIGNIFICANCE_RX.finditer(txt):
                            matches.append((ln, rm.group(0)))
                elif term == "outline_like_conclusion":
                    for ln, txt in chunk.prose_lines:
                        for rm in OUTLINE_CONCLUSION_RX.finditer(txt):
                            matches.append((ln, rm.group(0)))
                elif term == "inline_header_list":
                    for ln, txt in chunk.prose_lines:
                        if INLINE_HEADER_LIST_RX.match(txt):
                            matches.append((ln, txt.strip()[:60]))
                elif m.get("regex"):
                    matches = line_matches(m["regex"])
                if matches:
                    hits.append(
                        {
                            "source": "humzakt",
                            "category": cid,
                            "term": term,
                            "count": len(matches),
                            "lines": sorted(set(ln for ln, _ in matches)),
                            "blocking": True,
                            "note": m.get("note", ""),
                        }
                    )
        elif cid == "punctuation_format":
            for m in cat["markers"]:
                term = m["term"]
                if term == "title_case_headings":
                    tc_lines = []
                    for ln, txt in chunk.prose_lines:
                        hm = re.match(r"^\s{0,3}#{1,6}\s+(.+)$", txt)
                        if hm:
                            words = [w for w in re.findall(r"[A-Za-z]+", hm.group(1))]
                            if len(words) >= 3 and all(
                                w[0].isupper() or w.lower() in STOP_HEADINGS
                                for w in words
                            ):
                                tc_lines.append(ln)
                    if tc_lines:
                        hits.append(
                            {
                                "source": "humzakt",
                                "category": cid,
                                "term": term,
                                "count": len(tc_lines),
                                "lines": tc_lines,
                                "blocking": False,
                                "note": m.get("note", ""),
                            }
                        )
                    continue
                if not m.get("regex"):
                    continue
                rx = re.compile(m["regex"], re.IGNORECASE | re.MULTILINE)
                matches = []
                for ln, txt in chunk.prose_lines:
                    # Use raw prose lines for bold/markup detection
                    for rm in rx.finditer(txt):
                        matches.append((ln, rm.group(0)))
                if matches:
                    # Em-dash and boldface are only blocking when overused in a chunk
                    blocking = True
                    if term == "em_dash":
                        blocking = len(matches) >= 3 or any(" \u2014 " in s for _, s in matches)
                    elif term == "overuse_of_boldface":
                        blocking = len(matches) >= 4
                    elif term == "curly_quotes":
                        blocking = len(matches) >= 4
                    hits.append(
                        {
                            "source": "humzakt",
                            "category": cid,
                            "term": term,
                            "count": len(matches),
                            "lines": sorted(set(ln for ln, _ in matches)),
                            "blocking": blocking,
                            "note": m.get("note", ""),
                        }
                    )

    # Statistical signals (burstiness & TTR)
    plain = re.sub(r"^\s{0,3}#{1,6}\s+.*$", "", prose_text, flags=re.MULTILINE)
    plain = re.sub(r"[*_~]", "", plain)
    sentences = split_sentences(plain)
    lengths = [len(WORD_RX.findall(s)) for s in sentences] or [0]
    m_len = mean(lengths)
    burstiness = round(pstdev(lengths) / m_len, 3) if m_len else 0.0
    tokens = [t.lower() for t in WORD_RX.findall(plain)]
    ttr = round(len(set(tokens)) / max(len(tokens), 1), 3)

    if len(sentences) >= 4 and burstiness < 0.45:
        hits.append(
            {
                "source": "humzakt",
                "category": "statistical",
                "term": "low_burstiness",
                "count": 1,
                "lines": [chunk.start_line],
                "blocking": True,
                "note": f"Burstiness {burstiness} < 0.45 across {len(sentences)} sentences; vary sentence lengths.",
            }
        )

    stats = {
        "words": len(tokens),
        "sentences": len(sentences),
        "mean_sentence_length": round(m_len, 1),
        "burstiness": burstiness,
        "type_token_ratio": ttr,
    }
    return hits, stats


def _match_frame_at(
    tokens: list[tuple[str, int]],
    pos: int,
    pattern_tokens: list[str],
    pat_idx: int,
    max_gap: int = 3,
) -> int | None:
    """Recursively match a Graphite frame with `_` matching 1..3 tokens."""
    if pat_idx == len(pattern_tokens):
        return pos
    if pos >= len(tokens):
        return None
    expected = pattern_tokens[pat_idx]
    if expected != "_":
        if tokens[pos][0] != expected:
            return None
        return _match_frame_at(tokens, pos + 1, pattern_tokens, pat_idx + 1, max_gap)
    # Gap `_` consumes 1..max_gap tokens
    for gap in range(1, max_gap + 1):
        if pos + gap <= len(tokens):
            end_pos = _match_frame_at(
                tokens, pos + gap, pattern_tokens, pat_idx + 1, max_gap
            )
            if end_pos is not None:
                return end_pos
    return None


def fmt_ratio(r: Any) -> str:
    return "inf" if r == "inf" else f"{r}x"


def find_graphite_hits(
    chunk: Chunk, catalog: MarkerCatalog, min_ratio: float
) -> list[dict]:
    """Scan a chunk against all 13,116 Graphite AI tells (n-grams + frames)."""
    found: dict[tuple[str, str], dict[str, Any]] = {}

    def record(entry: dict[str, Any], line_no: int) -> None:
        key = (entry["kind"], entry["term"])
        mr = 999999.0 if entry["max_ratio"] == "inf" else float(entry["max_ratio"])
        if key not in found:
            top_models = sorted(
                entry["models"].items(),
                key=lambda kv: -(999999.0 if kv[1] == "inf" else float(kv[1])),
            )[:3]
            found[key] = {
                "source": "graphite",
                "kind": entry["kind"],
                "term": entry["term"],
                "max_ratio": entry["max_ratio"],
                "tier": entry["tier"],
                "top_models": [f"{m} ({fmt_ratio(r)})" for m, r in top_models],
                "count": 0,
                "lines": set(),
                "blocking": mr >= min_ratio,
            }
        found[key]["count"] += 1
        found[key]["lines"].add(line_no)

    # Split prose lines into sentence segments so n-grams/frames stay within sentence bounds
    for ln, txt in chunk.prose_lines:
        norm = txt.replace("\u2019", "'").replace("\u2018", "'").replace("-", " ")
        # Split on sentence-ending punctuation
        for seg in re.split(r"[.!?]+", norm):
            toks = [(m.group(0).lower(), ln) for m in TOKEN_RX.finditer(seg)]
            n = len(toks)
            if not n:
                continue
            for i in range(n):
                # 1. N-grams (1..max_ngram)
                max_k = min(catalog.max_ngram, n - i)
                for k in range(1, max_k + 1):
                    gram = tuple(toks[j][0] for j in range(i, i + k))
                    entry = catalog.ngram_index.get(gram)
                    if entry is not None:
                        record(entry, ln)
                # 2. Frames starting at toks[i]
                candidates = catalog.frame_index.get(toks[i][0])
                if candidates:
                    for pat_tokens, entry in candidates:
                        if _match_frame_at(toks, i, pat_tokens, 0) is not None:
                            record(entry, ln)

    results = []
    for item in found.values():
        item["lines"] = sorted(item["lines"])
        results.append(item)

    results.sort(
        key=lambda x: (
            0 if x["blocking"] else 1,
            0 if x["max_ratio"] == "inf" else -float(x["max_ratio"]),
            -x["count"],
            x["term"],
        )
    )
    return results


def score_chunk_hf(text: str, model_id: str) -> dict[str, Any]:
    """Optionally score a chunk with a Hugging Face sequence-classification model."""
    truncated = " ".join(text.split()[:400])
    if not truncated:
        return {"model": model_id, "status": "skipped_empty"}

    # 1. Try local transformers
    try:
        from transformers import pipeline  # type: ignore

        clf = pipeline("text-classification", model=model_id, truncation=True, max_length=512)
        out = clf(truncated)
        return {"model": model_id, "backend": "local_transformers", "result": out}
    except ImportError:
        pass
    except Exception as exc:
        return {"model": model_id, "backend": "local_transformers", "error": str(exc)}

    # 2. Try Hugging Face Inference Router if HF_TOKEN is configured
    token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGINGFACE_HUB_TOKEN")
    if not token:
        return {
            "model": model_id,
            "backend": "unavailable",
            "note": "Install transformers+torch or set HF_TOKEN to run neural HF detector scoring.",
        }

    url = f"https://router.huggingface.co/hf-inference/models/{model_id}"
    req = urllib.request.Request(
        url,
        data=json.dumps({"inputs": truncated}).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return {
                "model": model_id,
                "backend": "hf_inference_api",
                "result": json.loads(resp.read().decode("utf-8")),
            }
    except urllib.error.HTTPError as exc:
        return {
            "model": model_id,
            "backend": "hf_inference_api",
            "error": f"HTTP {exc.code}: {exc.read().decode('utf-8', 'ignore')[:200]}",
        }
    except Exception as exc:
        return {"model": model_id, "backend": "hf_inference_api", "error": str(exc)}


def scan_file(
    file_path: pathlib.Path,
    catalog: MarkerCatalog,
    target_words: int = 550,
    min_ratio: float = 10.0,
    chunk_filter: str | None = None,
    hf_model: str | None = None,
) -> dict[str, Any]:
    text = file_path.read_text(encoding="utf-8")
    chunks = chunk_document(text, target_words=target_words)
    if chunk_filter:
        chunks = [c for c in chunks if c.id.lower() == chunk_filter.lower()]

    chunk_reports = []
    total_blocking = 0
    total_advisory = 0

    for ch in chunks:
        hz_hits, stats = find_humzakt_hits(ch, catalog.humzakt)
        gr_hits = find_graphite_hits(ch, catalog, min_ratio=min_ratio)

        blocking_hz = [h for h in hz_hits if h["blocking"]]
        advisory_hz = [h for h in hz_hits if not h["blocking"]]
        blocking_gr = [h for h in gr_hits if h["blocking"]]
        advisory_gr = [h for h in gr_hits if not h["blocking"]]

        b_count = sum(h["count"] for h in blocking_hz) + sum(h["count"] for h in blocking_gr)
        a_count = sum(h["count"] for h in advisory_hz) + sum(h["count"] for h in advisory_gr)
        total_blocking += b_count
        total_advisory += a_count

        hf_score = None
        if hf_model:
            prose = "\n".join(txt for _, txt in ch.prose_lines)
            hf_score = score_chunk_hf(prose, hf_model)

        chunk_reports.append(
            {
                "id": ch.id,
                "start_line": ch.start_line,
                "end_line": ch.end_line,
                "heading": ch.heading,
                "stats": stats,
                "status": "CLEAN" if b_count == 0 else "FLAGGED",
                "blocking_hit_count": b_count,
                "advisory_hit_count": a_count,
                "humzakt_hits": hz_hits,
                "graphite_blocking": blocking_gr,
                "graphite_advisory": advisory_gr,
                "hf_score": hf_score,
            }
        )

    return {
        "file": str(file_path),
        "catalog": {
            "humzakt_markers": sum(
                len(c.get("markers", [])) for c in catalog.humzakt.get("categories", [])
            ),
            "graphite_tells": catalog.graphite.get("total_unique_tells", 0),
            "min_blocking_ratio": min_ratio,
        },
        "summary": {
            "total_chunks": len(chunk_reports),
            "flagged_chunks": sum(1 for c in chunk_reports if c["status"] == "FLAGGED"),
            "clean_chunks": sum(1 for c in chunk_reports if c["status"] == "CLEAN"),
            "total_blocking_hits": total_blocking,
            "total_advisory_hits": total_advisory,
            "document_clean": total_blocking == 0,
        },
        "chunks": chunk_reports,
    }


def print_human_report(report: dict[str, Any], include_mild: bool = False) -> None:
    cat = report["catalog"]
    s = report["summary"]
    print("=" * 72)
    print(f"HUMANIZER SCAN: {report['file']}")
    print(
        f"Catalog: {cat['humzakt_markers']} humzakt markers + "
        f"{cat['graphite_tells']} Graphite tells (blocking >= {cat['min_blocking_ratio']}x)"
    )
    print(
        f"Chunks: {s['clean_chunks']}/{s['total_chunks']} CLEAN | "
        f"Blocking hits: {s['total_blocking_hits']} | "
        f"Advisory (2x..<{cat['min_blocking_ratio']}x): {s['total_advisory_hits']}"
    )
    print("=" * 72)

    for ch in report["chunks"]:
        st = ch["stats"]
        print(
            f"\n[{ch['status']}] {ch['id']} (L{ch['start_line']}-L{ch['end_line']}) "
            f"| {ch['heading']} | {st['words']}w, burstiness={st['burstiness']}, "
            f"blocking={ch['blocking_hit_count']}, advisory={ch['advisory_hit_count']}"
        )
        if ch.get("hf_score"):
            print(f"  HF detector: {json.dumps(ch['hf_score'])}")

        for h in ch["humzakt_hits"]:
            tag = "BLOCK" if h["blocking"] else "INFO "
            lines_str = ",".join(str(x) for x in h["lines"][:6])
            print(
                f"  [{tag}] humzakt/{h['category']}: {h['term']} "
                f"(x{h['count']} @ L{lines_str})"
            )

        for g in ch["graphite_blocking"]:
            lines_str = ",".join(str(x) for x in g["lines"][:6])
            models_str = ", ".join(g["top_models"])
            print(
                f"  [BLOCK] graphite/{g['kind']} ({g['tier']}, {fmt_ratio(g['max_ratio'])}): "
                f"\"{g['term']}\" (x{g['count']} @ L{lines_str}) [{models_str}]"
            )

        if include_mild and ch["graphite_advisory"]:
            for g in ch["graphite_advisory"][:25]:
                lines_str = ",".join(str(x) for x in g["lines"][:4])
                print(
                    f"  [MILD ] graphite/{g['kind']} ({fmt_ratio(g['max_ratio'])}): "
                    f"\"{g['term']}\" (x{g['count']} @ L{lines_str})"
                )
            if len(ch["graphite_advisory"]) > 25:
                print(f"  ... +{len(ch['graphite_advisory']) - 25} more mild hits (use --json for full list)")

    print("\n" + ("DOCUMENT CLEAN: 0 blocking markers remain." if s["document_clean"] else "NEXT: Fix FLAGGED chunks and re-run scan."))


def print_status_table(report: dict[str, Any]) -> None:
    s = report["summary"]
    print(f"File: {report['file']} | Clean: {s['clean_chunks']}/{s['total_chunks']} | Blocking: {s['total_blocking_hits']}")
    print("Chunk | Lines     | Words | Burst | Humzakt | Graphite>=min | Mild(2x+) | Status")
    print("------+-----------+-------+-------+---------+---------------+-----------+--------")
    for ch in report["chunks"]:
        hz_b = sum(h["count"] for h in ch["humzakt_hits"] if h["blocking"])
        gr_b = sum(g["count"] for g in ch["graphite_blocking"])
        gr_m = sum(g["count"] for g in ch["graphite_advisory"])
        lines = f"L{ch['start_line']}-{ch['end_line']}"
        print(
            f"{ch['id']:5s} | {lines:9s} | {ch['stats']['words']:5d} | "
            f"{ch['stats']['burstiness']:5.2f} | {hz_b:7d} | {gr_b:13d} | "
            f"{gr_m:9d} | {ch['status']}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Chunk documents and scan for all 13,203 AI writing markers."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    for name in ("chunk", "scan", "status"):
        sp = sub.add_parser(name)
        sp.add_argument("file", type=pathlib.Path, help="Target text or markdown file")
        sp.add_argument("--target-words", type=int, default=550, help="Target words per chunk")
        sp.add_argument("--json", action="store_true", help="Emit JSON output")
        if name in ("scan", "status"):
            sp.add_argument("--min-ratio", type=float, default=10.0, help="Graphite blocking ratio threshold (default 10.0; >=2.0 always reported)")
            sp.add_argument("--hf-sync", action="store_true", help="Refresh humzakt markers.json from Hugging Face")
        if name == "scan":
            sp.add_argument("--chunk", help="Scan only one chunk ID (e.g. C1)")
            sp.add_argument("--include-mild", action="store_true", help="Print mild 2x..<min-ratio Graphite hits")
            sp.add_argument("--hf-model", help="Optional HF text-classification model ID for neural scoring")
            sp.add_argument("--verify", action="store_true", help="Exit 1 if any blocking markers remain")

    args = parser.parse_args()
    if not args.file.is_file():
        print(f"Error: file not found: {args.file}", file=sys.stderr)
        return 2

    if args.cmd == "chunk":
        chunks = chunk_document(args.file.read_text(encoding="utf-8"), target_words=args.target_words)
        out = [
            {
                "id": c.id,
                "start_line": c.start_line,
                "end_line": c.end_line,
                "heading": c.heading,
                "word_count": c.word_count,
            }
            for c in chunks
        ]
        if args.json:
            print(json.dumps(out, indent=2))
        else:
            for c in out:
                print(f"{c['id']}: L{c['start_line']}-L{c['end_line']} ({c['word_count']}w) {c['heading']}")
        return 0

    catalog = load_catalog(hf_sync=args.hf_sync)
    report = scan_file(
        args.file,
        catalog,
        target_words=args.target_words,
        min_ratio=args.min_ratio,
        chunk_filter=getattr(args, "chunk", None),
        hf_model=getattr(args, "hf_model", None),
    )

    if args.json:
        print(json.dumps(report, indent=2))
    elif args.cmd == "status":
        print_status_table(report)
    else:
        print_human_report(report, include_mild=args.include_mild)

    if args.cmd == "scan" and args.verify and not report["summary"]["document_clean"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
