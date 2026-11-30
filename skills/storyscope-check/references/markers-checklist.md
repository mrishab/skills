# StoryScope Marker Checklist

Derived from "StoryScope: Investigating idiosyncrasies in AI fiction" —
Russell, Rajendhran, Pham, Iyyer (UMD), Wieting (Google DeepMind),
arXiv:2604.03136 (v6, 2026). CC0. Code/data: github.com/jenna-russell/storyscope.

Percentages are the share of AI-authored vs human-authored stories in the
10,272-prompt parallel corpus exhibiting the marker (StoryScope §4). They are
calibration evidence, not thresholds: judge each chunk on its own construction.

## The 12-item checklist

| ID | Marker | AI vs human | Chunk-level question |
| :-- | :--- | :--- | :--- |
| M1 | Stated theme | 77% vs 52% | Does the narrator state the theme, moral, or lesson outright instead of dramatizing it? |
| M2 | Tidy acceptance resolution | 47% vs 27% (protagonist-driven: 69% vs 46%) | Does the conflict resolve through the protagonist's understanding or acceptance, cleanly and completely? |
| M3 | Single-track plot | no subplots: 79% vs 57% | Does everything advance one linear thread with no secondary material, texture, or off-theme beat? |
| M4 | Flat chronology | humans ≈ 2× temporal complexity | Is the chunk purely chronological — no flashback, time jump, in-medias-res, or reorderable time? |
| M5 | Body-metaphor emotion | 81% vs 38% | Are emotions rendered as body sensations (tightening chest, cold sweat, catching breath) rather than events and consequences? |
| M6 | Scent grounding | 82% vs 57% | Is smell used to anchor the scene? |
| M7 | Explicit emotion labels | 29% vs 8% | Are emotions named ("she felt afraid", "guilt washed over him")? |
| M8 | Vague allusion / no real specifics | vague 72% vs 50%; real refs 47% vs 24% | Are works, places, brands, or events alluded to without any real name — or is the world free of real references? |
| M9 | Reader address | 4th wall: 67% vs 39%; direct: 28% vs 7% | Does the narrator address the reader or comment on the tale from outside it? |
| M10 | Debate dialogue | 59% vs 34% | Is dialogue a philosophical thesis-defense rather than a want-driven exchange between characters with stakes? |
| M11 | Moral uniformity | ambivalent protagonists: 59% vs 38% | Are choices framed as clearly right, with no ambivalence or cost left standing? |
| M12 | Over-unity | 42% vs 21% | Does every detail service one single theme — nothing allowed to just be scene? |

Mark `Y` only when the construction, not a single word, earns the hit. Mark
`N/A` when the item cannot apply to the chunk (no dialogue → M10).

## Per-model fingerprints (diagnostic, not checklist rows)

If the whole file shows one of these shapes, name the likely provenance in the
report: flat event escalation (Claude), dream-sequence reliance (GPT),
defaulting to external character description (Gemini).

## Fixes

Structural and meaning-preserving. Order of operations: cut, then reorder,
then re-render from existing material.

- **M1** — Delete the stated theme. If the events don't carry it without the statement, that is an M12 problem; fix both, don't restate.
- **M2** — Stop the resolution one step earlier: end on action or unanswered consequence instead of acceptance. Leave one outcome open.
- **M3** — Only from existing material: surface a background thread already present in the draft (a side character, a running practical problem). Never invent a new subplot silently — propose it (SKILL.md Step 4.3).
- **M4** — Reorder existing events: open in-scene, fold exposition into a later flashback. Rearrangement only; the event list must not change (SKILL.md Step 5.2).
- **M5** — Replace the body sensation with what the character does next, what it costs, or what they say. Use material already in the scene.
- **M6** — Swap scent grounding for a concrete visual or tactile detail already present.
- **M7** — Cut the label; let the surrounding action carry the emotion. If both label and action exist, the label goes.
- **M8** — If the author's world contains a real name for the allusion, use it. If naming requires new facts, flag in the report instead of inventing.
- **M9** — Cut the address; keep the narration diegetic. Genre-sanctioned narrators (unreliable first-person tellers) are an approved exception — record it as such.
- **M10** — Reframe exchanges around what each speaker wants in the scene; delete thesis statements that no character would say for a reason.
- **M11** — Do not flip choices. Let existing costs and contradictions stand without editorial smoothing — remove the smoothing, not the morality.
- **M12** — Let one beat per chunk be texture: a detail that does not service the theme. Demote, don't delete, if the detail is load-bearing elsewhere.

## After fixing

Re-scan with the same checklist. A fixed marker should read as a construction
choice a human made, not as an inverted tell (e.g. M1 fixed by deleting the
moral should not leave the scene under-motivated). Remaining hits are recorded
as user-approved exceptions in the final report.

## Citation

Use "UMD / Google DeepMind study (2026)" when justifying structural edits.
Companion lexical layer: Wikipedia's "Signs of AI writing" (see the
`humanizer` skill); this skill covers the structural layer the study showed
survives surface editing.
