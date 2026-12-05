---
name: storyscope-check
description: >-
  Audits prose and fiction against the StoryScope discourse-level AI narrative
  markers (UMD / Google DeepMind, arXiv:2604.03136) as a per-chunk checklist,
  reports which chunks hit which markers, and applies structural fixes that
  preserve plot and meaning. Use when asked to check, audit, or humanize the
  narrative structure of a story, chapter, essay, or other long prose file.
version: 1.0.0
author: Rishab Manocha
tags: [writing, fiction, editing, ai-detection, prose]
---

# StoryScope Narrative Check

Audits a prose file chunk by chunk against all 30 core narrative features
from the StoryScope study — the paper's complete Appendix I enumeration,
consolidated 1:1 (15 chunk-level + 15 file-level) — reports a
marker-by-chunk matrix of hits, then fixes flagged chunks structurally —
without changing what happens.

## When to Activate

- **Activate when**:
  - The user asks to check, audit, or "de-AI" the narrative structure of a story, chapter, script, or long prose file.
  - A generated draft reads structurally AI even after word-level cleanup (see `humanizer`-style skills for the lexical layer).
- **Do NOT activate when**:
  - Only word-level tells are in scope (clichés, em-dashes, stock phrases) — that is surface editing, not this skill.
  - The target is code, config, or documentation with no narrative content.
  - The goal is defeating AI detectors — never claim or pursue that.

## Premise

StoryScope showed narrative structure alone detects AI fiction at 93.2%
macro-F1 and retains that signal after surface rewriting. The markers are
choices — stated morals, single-track plots, body-metaphor emotion — not word
choices. Full checklist with rates, detection guidance, and fix strategies:
[markers-checklist.md](./references/markers-checklist.md).

## Workflow

### Step 1 — Load and chunk
1. Read the entire target file. Record its event list (who does what, in order) before any edit.
2. Split into chunks at scene or section boundaries; target 500–1000 words per chunk. Label them `C1…Cn` with their line ranges.

### Step 2 — Scan every chunk against the checklist
1. Iterate over every chunk. For each chunk, evaluate all 15 chunk-level markers (M1–M5, M7–M14, M16, M20) from [markers-checklist.md](./references/markers-checklist.md).
2. Evaluate the 15 file-level markers (M6, M15, M17–M19, M21–M30) once over the whole file — run M24–M27 as a single temporal pass.
3. For each item, record `Y` (hit), `N` (clear), or `N/A` (item cannot apply — e.g. M16 in a chunk that introduces no one, M7 in a chunk with no depicted emotion).
4. Every `Y` needs evidence: a short quoted phrase plus its line number. Every `Y` is AI-lean by convention; an `N` on a human-elevated file-level marker is human-leaning, not a defect.

### Step 3 — Report the matrix
Output one Markdown table: rows = chunk-level markers, columns = chunks
(C1…Cn), cells = Y/N/N/A. Below it, a second table for the 15 file-level
markers. Below those, one bullet per hit with the evidence quote and the
planned fix. Deliver this report before editing unless the user explicitly
said "just fix it".

### Step 4 — Fix flagged chunks
1. Work chunk by chunk. Apply the per-marker fix strategy from [markers-checklist.md](./references/markers-checklist.md) §Fixes.
2. Fixes are structural: cut stated morals, reorder time, convert labeled or
   body-metaphor emotion into action and consequence, ground allusions in
   existing specifics, open up tidy endings.
3. If a fix requires new plot material (a subplot, a real reference, a new
   scene), do not invent it silently — propose it in the report and apply only
   on approval.

### Step 5 — Re-verify
1. Re-scan the file and produce the after matrix next to the before matrix.
2. Recompute the event list; it must match the original exactly except for ordering.
3. All remaining hits are user-approved exceptions.

## Hard Rules & Anti-Patterns

- Never change plot events, character facts, names, setting, POV, tense, or meaning. Structure and emphasis only.
- Never invent scenes, subplots, or references silently — propose first (Step 4.3).
- Never touch frontmatter, code blocks, links, or quoted material.
- Never claim the output defeats AI detectors.

❌ Bad — theme stated, then dramatized again:
```text
"It was a story about how grief isolates people," the narrator explains,
as Mara closes the door on the last of the mourners.
```
✅ Good — same events, meaning shown once, trust shifted to the reader:
```text
Mara shut the door on the last of the mourners and stood in the hallway.
```

## Verification

- After matrix shows every item `N` or user-approved.
- Event lists match before/after (Step 5.2).
- `git diff --stat` (if in a repo) shows only the target file changed.

## Slash command

`commands/storyscope-check.md` wires this skill to `/storyscope-check <file-or-instructions>`
in OpenCode. Link it once:

```bash
ln -sf "$(pwd)/skills/storyscope-check/commands/storyscope-check.md" \
  ~/.config/opencode/command/storyscope-check.md
```
