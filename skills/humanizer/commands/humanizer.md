---
description: Run an iterative /goal humanizer loop over a file until all 13,203 AI writing markers are removed across every chunk
agent: build
---

Use the `humanizer` skill and run in `/goal` loop mode. Target: $ARGUMENTS

Follow the skill workflow strictly:
1. Run `python3 ./scripts/humanizer.py status "$ARGUMENTS"` and `scan` to inspect all chunks against all 87 `humzakt/ai-writing-markers` and all 13,116 Graphite AI tells.
2. Iterate chunk by chunk (`C1..Cn`) over every `FLAGGED` chunk: rewrite flagged prose directly without synonym-swapping while preserving facts, numbers, dates, names, quotes, code blocks, links, tables, and frontmatter.
3. Re-scan each edited chunk immediately after editing, then re-run `status` and `scan --verify` on the full document.
4. Do not stop until `python3 ./scripts/humanizer.py scan "$ARGUMENTS" --verify` exits `0` (`DOCUMENT CLEAN: 0 blocking markers remain.`).
