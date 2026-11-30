---
description: Audit a prose file against the StoryScope narrative-marker checklist, report per-chunk hits, and fix them
agent: build
---

Use the storyscope-check skill. Target: $ARGUMENTS

Follow the skill workflow exactly: chunk the file, scan every chunk against
all 20 checklist markers (16 chunk-level, 4 file-level), deliver the
marker-by-chunk matrix with evidence, then fix flagged chunks structurally
and re-verify.
