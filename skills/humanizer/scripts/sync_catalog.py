#!/usr/bin/env python3
"""
Syncs and compiles the complete AI writing markers catalog:
1. humzakt/ai-writing-markers (Hugging Face Dataset, 87 curated markers)
2. Graphite "AI Tells" (2026 + Opus 5.5 update, 13,116 unique tells >= 2x human rate)

Outputs compressed, zero-dependency local resources under ../resources/:
- humzakt_markers.json
- graphite_tells.json.gz

Usage:
    python3 sync_catalog.py
    python3 sync_catalog.py --graphite-csv /path/to/ai_tells_tells_vs_human.csv.gz
"""

import argparse
import csv
import gzip
import json
import pathlib
import subprocess
import sys
import urllib.request
from collections import defaultdict

HUMZAKT_URL = "https://huggingface.co/datasets/humzakt/ai-writing-markers/raw/main/markers.json"
GRAPHITE_V2_FILE_ID = "1fpzM9md9Z7tl8lMMMZQ9MXGTa75oGcHs"
GRAPHITE_V2_URL = f"https://drive.google.com/uc?export=download&id={GRAPHITE_V2_FILE_ID}"

RESOURCES_DIR = pathlib.Path(__file__).resolve().parent.parent / "resources"


def fetch_bytes(url: str) -> bytes:
    """Fetch bytes via urllib with curl fallback."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "humanizer-skill/1.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.read()
    except Exception:
        return subprocess.check_output(["curl", "-sL", url])


def tier_for_ratio(ratio: float) -> str:
    if ratio >= 20.0:
        return "critical"
    if ratio >= 10.0:
        return "high"
    if ratio >= 5.0:
        return "moderate"
    return "mild"


def compile_graphite(csv_gz_bytes: bytes) -> dict:
    """Compile all unique AI-elevated tells (ratio >= 2.0) from Graphite CSV.gz."""
    raw_csv = gzip.decompress(csv_gz_bytes).decode("utf-8")
    reader = csv.DictReader(raw_csv.splitlines())

    aggregated = defaultdict(
        lambda: {
            "kind": "",
            "term": "",
            "n_tokens": 0,
            "max_ratio": 0.0,
            "max_articles": 0,
            "models": {},
        }
    )

    total_rows = 0
    for row in reader:
        total_rows += 1
        if row["used_more_by"] == "human":
            continue
        ratio = 999999.0 if row["ratio"] == "inf" else float(row["ratio"])
        if ratio < 2.0:
            continue

        key = (row["kind"], row["term"])
        entry = aggregated[key]
        entry["kind"] = row["kind"]
        entry["term"] = row["term"]
        entry["n_tokens"] = int(row["n_tokens"])
        entry["models"][row["model"]] = (
            "inf" if row["ratio"] == "inf" else round(ratio, 2)
        )
        if ratio > entry["max_ratio"]:
            entry["max_ratio"] = ratio
        entry["max_articles"] = max(entry["max_articles"], int(row["model_articles"]))

    tells = []
    for entry in aggregated.values():
        mr = entry["max_ratio"]
        tells.append(
            {
                "kind": entry["kind"],
                "term": entry["term"],
                "n_tokens": entry["n_tokens"],
                "max_ratio": "inf" if mr >= 999999.0 else round(mr, 2),
                "tier": tier_for_ratio(mr),
                "max_articles": entry["max_articles"],
                "models": entry["models"],
            }
        )

    tells.sort(
        key=lambda t: (
            0 if t["max_ratio"] == "inf" else -float(t["max_ratio"]),
            -t["max_articles"],
            t["term"],
        )
    )

    return {
        "source": 'Graphite, "AI Tells" (2026) + Opus 5.5 Update (CC BY 4.0)',
        "source_url": "https://graphite.io/research/ai-tells",
        "license": "CC BY 4.0",
        "total_source_rows": total_rows,
        "total_unique_tells": len(tells),
        "ngram_count": sum(1 for t in tells if t["kind"] == "ngram"),
        "frame_count": sum(1 for t in tells if t["kind"] == "frame"),
        "tells": tells,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync AI marker catalogs to resources/.")
    parser.add_argument("--humzakt-json", help="Optional local path to humzakt markers.json")
    parser.add_argument("--graphite-csv", help="Optional local path to ai_tells_tells_vs_human.csv.gz")
    args = parser.parse_args()

    RESOURCES_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Sync humzakt/ai-writing-markers
    if args.humzakt_json:
        humzakt_bytes = pathlib.Path(args.humzakt_json).read_bytes()
    else:
        print(f"Fetching humzakt/ai-writing-markers from {HUMZAKT_URL} ...", file=sys.stderr)
        humzakt_bytes = fetch_bytes(HUMZAKT_URL)
    humzakt_data = json.loads(humzakt_bytes.decode("utf-8"))
    humzakt_out = RESOURCES_DIR / "humzakt_markers.json"
    humzakt_out.write_text(json.dumps(humzakt_data, indent=2) + "\n", encoding="utf-8")
    humzakt_count = sum(len(c.get("markers", [])) for c in humzakt_data.get("categories", []))
    print(f"Wrote {humzakt_out} ({humzakt_count} markers)", file=sys.stderr)

    # 2. Sync Graphite AI Tells
    if args.graphite_csv:
        graphite_bytes = pathlib.Path(args.graphite_csv).read_bytes()
    else:
        print(f"Fetching Graphite AI Tells V2 from {GRAPHITE_V2_URL} ...", file=sys.stderr)
        graphite_bytes = fetch_bytes(GRAPHITE_V2_URL)
    compiled = compile_graphite(graphite_bytes)
    graphite_out = RESOURCES_DIR / "graphite_tells.json.gz"
    with gzip.open(graphite_out, "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(compiled, fh, separators=(",", ":"))
    size_kb = graphite_out.stat().st_size / 1024
    print(
        f"Wrote {graphite_out} ({compiled['total_unique_tells']} unique tells: "
        f"{compiled['ngram_count']} ngrams, {compiled['frame_count']} frames; {size_kb:.1f} KB)",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
