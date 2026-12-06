---
name: humanizer
description: >-
  Chunks any prose or markdown file and iteratively loops with /goal until all
  13,203 documented AI writing markers (87 humzakt/ai-writing-markers from
  Hugging Face + all 13,116 Graphite AI Tells n-grams and frames) are scanned,
  fixed without synonym-swapping, and verified clean across every chunk. Use
  when asked to humanize a document, strip AI writing tells, or run an
  end-to-end /goal cleanup loop on drafts, essays, docs, or posts.
version: 1.0.0
author: Rishab Manocha
tags: [writing, editing, humanizer, ai-tells, huggingface, prose]
---

# Humanizer

Audits and rewrites a prose or Markdown document chunk by chunk in an iterative
`/goal` loop until every chunk clears the **complete 13,203-marker catalog**:

1. **All 87 curated markers** from [`humzakt/ai-writing-markers`](https://huggingface.co/datasets/humzakt/ai-writing-markers) (Hugging Face Dataset & Space — vocabulary, formulaic transitions, stock phrases, structural tells, punctuation/formatting, and sentence-length burstiness).
2. **All 13,116 unique AI tells** (`ratio >= 2.0`: 10,526 n-grams + 2,590 masked `_` frames across 10 frontier models) from [Graphite's *AI Tells* (2026) + Opus 5.5 Update](https://graphite.io/research/ai-tells) (CC BY 4.0).
3. **Optional Hugging Face neural detector scoring** (`--hf-model`, e.g. `desklib/ai-text-detector-v1.01`) when `transformers`+`torch` or `HF_TOKEN` is configured.

For research details, Hugging Face ecosystem breakdown, and catalog attribution, see [sources-and-catalog.md](./references/sources-and-catalog.md).

---

## When to Activate

- **Activate when**:
  - The user asks to humanize a file, remove AI writing tells/markers, or run a `/goal` loop until an entire document is clean.
  - A draft needs surface, lexical, phrasal, frame, and burstiness cleanup across many paragraphs or sections.
- **Do NOT activate when**:
  - The target is source code, config, or raw data with no prose.
  - Only macro fiction/narrative structure (plot, interiority, morality) is in scope — use `storyscope-check` for discourse-level narrative structure, or run `storyscope-check` first and `humanizer` second.
  - The goal is accusing someone of AI misconduct or marketing "undetectable AI" — markers are weak statistical signals, not authorship proof.

---

## The `/goal` Cleanup Loop

Run inside `/goal` (or iteratively in the current session) and **do not stop until `scan <file> --verify` exits `0`** (every chunk `CLEAN`).

### Step 1 — Baseline Chunking & Full-Catalog Scan

```bash
python3 ./scripts/humanizer.py status "<target-file>"
python3 ./scripts/humanizer.py scan "<target-file>" --include-mild
```

Optional flags:
- `--hf-sync`: pull the latest `humzakt/ai-writing-markers` `markers.json` directly from Hugging Face before scanning.
- `--hf-model desklib/ai-text-detector-v1.01`: add per-chunk neural AI-probability scoring (requires local `transformers`+`torch` or `HF_TOKEN`).
- `--min-ratio <float>`: adjust Graphite blocking ratio threshold (default `10.0`; all `>= 2.0` tells are always scanned and tracked as advisory).
- `--target-words <int>`: adjust chunk size (default `550` words; use `300–450` for dense essays).

### Step 2 — Fix One Flagged Chunk at a Time

Pick the first `FLAGGED` chunk `Ck` from `status`:

1. **Inspect exact hits and line numbers** for `Ck`:
   ```bash
   python3 ./scripts/humanizer.py scan "<target-file>" --chunk Ck
   ```
2. **Read lines `start_line..end_line`** of `<target-file>`.
3. **Rewrite only the prose lines in `Ck`** to eliminate every `[BLOCK]` marker and improve burstiness (`>= 0.45`, ideally `>= 0.60`):
   - **Cut stock shells & importance framing**: delete `"this matters because"`, `"it is important to note that"`, `"stands as a testament to"`, `"in today's fast-paced world"`. State the concrete claim directly.
   - **Break corrective / negative-parallelism frames**: rewrite `"not simply X, it's Y"`, `"less like A and more like B"`, `"does not establish"`, and `"rather than"` loops into plain positive statements.
   - **Replace vague attributions & hedges with facts already in the text** (or concrete phrasing without inventing sources).
   - **Vary sentence length deliberately**: mix crisp 4–8 word sentences with longer 18–28 word sentences across the chunk.
   - **Break Rule-of-Three lists and bold inline-header lists** (`- **Item**: ...`) into varied prose or unbolded items where appropriate.
   - **Normalize formatting tells**: replace spaced em dashes (` — `) or dense em dashes, leftover chatbot citations (`oaicite`, `contentReference`, `turn0search0`), and mechanical over-bolding.
4. **Re-scan `Ck` immediately**:
   ```bash
   python3 ./scripts/humanizer.py scan "<target-file>" --chunk Ck
   ```
   If `Ck` is still `FLAGGED` (or if the rewrite introduced a new marker), repeat Step 2 on `Ck` until `Ck` reports `CLEAN`.

### Step 3 — Loop Until Entire Document Is Clean

Re-run `status` after each chunk or batch to ensure edits did not shift chunk boundaries or introduce new tells:

```bash
python3 ./scripts/humanizer.py status "<target-file>"
```

Continue Step 2 on the next `FLAGGED` chunk until `clean_chunks == total_chunks`.

### Step 4 — Final End-to-End Verification

Run the strict full-document verification gate:

```bash
python3 ./scripts/humanizer.py scan "<target-file>" --verify
```

Expected exit code: `0` (`DOCUMENT CLEAN: 0 blocking markers remain.`).

If the user also wants to refresh the upstream catalogs from Hugging Face and Graphite:

```bash
python3 ./scripts/sync_catalog.py
```

---

## Hard Rules & Anti-Patterns

- **Never synonym-swap**: swapping `"delve"` for `"explore"` or `"crucial"` for `"essential"` keeps the same high-probability AI cadence and triggers another marker. Rewrite the sentence structure instead.
- **Never alter facts or protected blocks**: preserve every number, unit, date, name, quote, URL, Markdown table, YAML frontmatter, and code block verbatim.
- **Never invent citations, metrics, or events** when removing vague attributions (`"studies show"`).
- **Never claim the output "defeats AI detectors"**: this skill removes documented stylistic tells for readability and voice clarity.

❌ **Bad — synonym-swapping keeps the AI shell intact:**
```text
Moreover, it is crucial to explore the intricate landscape of modern tooling,
as it is not simply about speed, rather than empowering teams.
```

✅ **Good — direct claim, varied sentence length, zero stock shells:**
```text
Tooling choice changes how fast teams ship. A cleaner CLI cuts three manual
steps from every release, though setup still takes an afternoon.
```

---

## Verification

Before concluding any `/goal` or editing session:
1. Run `python3 ./scripts/humanizer.py scan "<target-file>" --verify` and confirm exit code `0` (`0` blocking hits across all chunks).
2. Confirm `git diff` (if in a git repository) touched only prose in `<target-file>` and left frontmatter, code blocks, links, tables, and factual numbers intact.
