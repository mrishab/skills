# StoryScope Marker Checklist

Derived from "StoryScope: Investigating idiosyncrasies in AI fiction" —
Russell, Rajendhran, Pham, Iyyer (UMD), Wieting (Google DeepMind),
arXiv:2604.03136 (v6, 2026). CC0. Code/data: github.com/jenna-russell/storyscope.

The pipeline induces 304 features across 10 NarraBench dimensions (Agent,
Social Network, Event, Plot, Structure, Setting, Time, Revelation,
Perspective, Situatedness); 30 are *core* human-vs-AI markers and 75 are
per-source *fingerprints*. This checklist covers every marker family the
paper reports in §4–§5, mapped to 20 questions: 16 chunk-level (M1–M16) and
4 file-level (M17–M20). All 10 dimensions are represented; the Style
dimension is deliberately excluded (lexical tells are the `humanizer` skill's
layer — the paper shows style and structure are separable and this skill
targets structure).

**Direction convention: every `Y` is an AI-lean construction.** Rates below
are "AI % vs human %" from the 10,272-prompt parallel corpus (§4.1) —
calibration evidence, not thresholds. Judge each chunk on its own
construction; a `Y` requires the construction, not a single word.

## Cluster A — Over-explained meaning (Situatedness)

| ID | Marker | AI vs human | Question |
| :-- | :--- | :--- | :--- |
| M1 | Stated theme / moral | 77 vs 52 | Does the narrator state the theme, moral, or lesson outright — commentary beyond what characters express? |
| M2 | Debate dialogue | 59 vs 34 | Is dialogue a philosophical thesis-defense rather than a want-driven exchange with stakes? |
| M3 | Vague allusion over named reference | vague 72 vs 50 | Are other works, myths, or events alluded to fuzzily instead of named? |

The pattern the paper names: *over-determination* — spelling out meaning
instead of trusting the reader.

## Cluster B — Flat vs subverted linearity (Plot, Time, Revelation)

| ID | Marker | AI vs human | Question |
| :-- | :--- | :--- | :--- |
| M4 | Single-track plot | no subplots: 79 vs 57 | Does everything advance one linear thread with no secondary material or off-theme beat? |
| M5 | Protagonist-choice resolution | 69 vs 46 | Is the outcome driven wholly by the protagonist's choices rather than external events or mixed forces? |
| M6 | Tidy acceptance ending | 47 vs 27 | Does the conflict resolve into internal understanding/acceptance, cleanly and completely? |
| M7 | Flat chronology | humans ≈ 2× discontinuity | Is the chunk strictly chronological — no time jumps, flashbacks, flash-forwards, or delayed revelation? |
| M8 | Tight causal chain | qualitative | Does the chunk run first-clue → grand-reveal, with every event caused by the last and nothing disjointed? |
| M9 | No recontextualizing revelation | human core feature | If the chunk contains a twist, does it recontextualize earlier scenes — force re-reading? (N/A if no revelation present.) |

## Cluster C — Over-written body and senses (Event, Setting)

| ID | Marker | AI vs human | Question |
| :-- | :--- | :--- | :--- |
| M10 | Body-metaphor emotion | 81 vs 38 | Are emotions rendered as body sensations (tightening chest, cold sweat, catching breath) rather than events and consequences? |
| M11 | Scent grounding | 82 vs 57 | Is smell used to anchor the scene? |
| M12 | Setting as emotional mirror | qualitative | Does the environment persistently reflect characters' inner states (dimming lamplight for dread), beyond once-for-effect? |
| M13 | Zero plain emotion labels | humans 29 vs AI 8 | If the chunk depicts emotion, is feeling *never* plainly named — only shown through body and environment? (N/A if no emotion depicted.) The missing label is the tell. |

## Cluster D — Closed world (Situatedness)

| ID | Marker | AI vs human | Question |
| :-- | :--- | :--- | :--- |
| M14 | Narration-heavy | qualitative | Is the chunk narration-dominated, carrying little dialogue relative to events? |

## Cluster E — Narrow narrative repertoire (Agent, Plot, Social Network)

| ID | Marker | AI vs human | Question |
| :-- | :--- | :--- | :--- |
| M15 | Moral uniformity | ambivalent protagonists: humans 59 vs 38 | Are choices framed as clearly right, with no ambivalence or unresolved cost? |
| M16 | Over-unity | subplot-theme integration: humans 42 vs 21 | Does every detail service one single theme — nothing allowed to just be scene? |

## File-level markers (evaluate once over the whole file)

| ID | Marker | AI vs human | Question |
| :-- | :--- | :--- | :--- |
| M17 | Narrow setting span | qualitative | Does the story stay in one or two locations where its material could move? |
| M18 | Fourth wall intact throughout | humans 67 vs 39 | Does no narrator ever break the fourth wall, even where the voice invites it? |
| M19 | Reader never addressed | humans 28 vs 7 | Is the reader never directly acknowledged ("you, dear reader") anywhere? |
| M20 | No named real-world specifics | named refs: humans 47 vs 24; balanced mix 37 vs 16 | Does the story avoid naming any real work, author, brand, or place — all gesture, no citation? |

Mark `Y` for M17–M20 only when the absence holds across the file and the
mode/genre makes engagement plausible. An `N` on a file-level marker is
human-leaning, not a defect to fix.

## Per-model fingerprints (diagnostic, not checklist rows)

If the whole file shows one of these shapes, name the likely provenance in
the report: **Claude** — flat event escalation, uniform narrative voice,
reverent continuation of literary tradition (62% vs 39–56%), epilogues, no
dream sequences, quiet endings over "avalanche" endings. **GPT** — gossip
and rumor as plot mechanism (64% vs 44–55%), stories framed as reflections
on events from years/decades ago, ensemble-heavy social networks, more
expectation-subversion than other AI (41% vs 27–36%), ambiguous
reconciliations, dream sequences. **Gemini** — tidiest endings, extended
denouements, bleak oppressive settings (88%), default to external character
description. **DeepSeek** — crucial context front-loaded. **Kimi** — few
distinctive choices; generic center of the AI cluster.

## Whole-file diversity note

AI stories cluster in a shared region of narrative space; humans disperse
(mean rarity percentile 0.71 vs 0.49; 24.7% of human stories fall in the
corpus-wide top 10% rarest vs 7.1% of AI). A file that hits many markers at
once is the expected AI profile; a file hitting few but strongly is worth a
closer look at the strong hits.

## Fixes

Structural and meaning-preserving. Order of operations: cut, then reorder,
then re-render from existing material.

- **M1** — Delete the stated theme. If the events don't carry it without the statement, that is an M16 problem; fix both, don't restate.
- **M2** — Reframe exchanges around what each speaker wants in the scene; delete thesis statements no character would say for a reason.
- **M3** — If the author's world contains the real name for the allusion, use it. If naming requires new facts, flag in the report instead of inventing.
- **M4** — Only from existing material: surface a background thread already present in the draft (a side character, a running practical problem). Never invent a new subplot silently — propose it (SKILL.md Step 4.3).
- **M5 / M6** — Stop the resolution one step earlier: end on action or an unanswered consequence instead of acceptance. Let external forces or mixed motives stand where they already exist; leave one outcome open.
- **M7** — Reorder existing events: open in-scene, fold exposition into a later flashback. Rearrangement only; the event list must not change (SKILL.md Step 5.2).
- **M8** — Sever one over-explicit causal link ("because of that…" chains) and let the reader bridge the gap. Remove connective certainty, not events.
- **M9** — If existing material contains a fact that recontextualizes earlier scenes, restructure the revelation order so it lands late and recasts what came before. Never invent the fact.
- **M10** — Replace the body sensation with what the character does next, what it costs, or what they say — from material already in the scene.
- **M11** — Swap scent grounding for a concrete visual or tactile detail already present.
- **M12** — Keep at most one deliberate mirror per scene; make the rest of the setting neutral using existing details.
- **M13** — Where body metaphors cluster, one plain statement of feeling ("she was afraid") is the human move. Do the *inverse* of M10 here: name what the prose refuses to name.
- **M14** — Convert exposition-heavy narration into an exchange between existing characters about existing beats. Rearrangement, not new events.
- **M15** — Do not flip choices. Let existing costs and contradictions stand without editorial smoothing — remove the smoothing, not the morality.
- **M16** — Let one beat per chunk be texture: a detail that does not service the theme. Demote, don't delete, if the detail is load-bearing elsewhere.
- **M17** — Only if existing material supports relocation of a scene, propose the move; otherwise record as a known limitation.
- **M18 / M19** — If the voice plausibly supports it, add at most one aside or direct address at a hinge moment; genre forbidding it is an approved exception — record it as such.
- **M20** — Same rule as M3: name what the author's world already contains, propose rather than invent.

## After fixing

Re-scan with the same checklist. A fixed marker should read as a construction
choice a human made, not as an inverted tell (e.g. M1 fixed by deleting the
moral should not leave the scene under-motivated; M13's plain label should
not sit next to three new body metaphors). Remaining hits are recorded as
user-approved exceptions in the final report.

## Citation

Use "UMD / Google DeepMind study (2026)" when justifying structural edits.
Key numbers for justification: narrative features alone detect AI fiction at
93.2% macro-F1 (97% of the narrative+style model); 30 core features alone
reach 84.8%, core+fingerprint 91.1%; after LAMP span-level removal of
surface artifacts, detection drops only 1.6 points (95.5% → 93.9%) — the
construction survives the copyedit. Companion lexical layer: Wikipedia's
"Signs of AI writing" (the `humanizer` skill).
