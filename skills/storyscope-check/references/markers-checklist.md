# StoryScope Marker Checklist

Derived from "StoryScope: Investigating idiosyncrasies in AI fiction" —
Russell, Rajendhran, Pham, Iyyer (UMD), Wieting (Google DeepMind),
arXiv:2604.03136 (v6, 2026). CC0. Code/data: github.com/jenna-russell/storyscope.

## Where these markers sit in the paper's funnel

The pipeline induces **408 candidate features → 304 deduplicated features**
across 10 NarraBench dimensions (Agent, Social Network, Event, Plot,
Structure, Setting, Time, Revelation, Perspective, Situatedness). XGBoost +
bootstrap-SHAP role assignment then splits them into:

- **30 core features** — stable, important, consistent human-vs-AI separators
  (20 AI-elevated + 13 human-elevated rows; 3 features appear at both poles,
  hence 33 enumerations). *All 30 are in this checklist, 1:1.*
- **75 fingerprint features** — source-specific attribution cues (90
  source-feature incidences: Human 32, Claude 26, GPT 11, Gemini 11,
  DeepSeek 7, Kimi 3). Summarized qualitatively in §Fingerprints.
- **~199 unassigned features** — neither stable nor source-specific enough
  to qualify; the paper itself excludes these from role-based analysis.

The Style dimension (39 features) is deliberately excluded here — lexical
tells are the `humanizer` skill's layer; the paper shows the two are
separable (narrative-only detection keeps 97% of combined performance).

**Direction convention: every `Y` is an AI-lean construction.** For
human-elevated features, `Y` means the human behavior is *absent*. Means are
from Table 16 (H = human, A = AI; scale means on 1–5, `→` = categorical
option prevalence). Scope `C` = evaluate per chunk; `F` = evaluate once over
the whole file.

## Group 1 — Thematic over-determination

| ID | Core feature (paper name) | H vs A | Scope | Scan question |
| :-- | :--- | :--- | :-: | :--- |
| M1 | Thematic Explicitness & Moralizing | 3.28 / 3.94 | C | How explicitly does the chunk articulate its theme or moral? |
| M2 | Moral / Philosophical Weighting | 3.26 / 3.68 | C | How heavily are moral or philosophical questions foregrounded over events? |
| M3 | Thematic Unity | 4.41 / 4.74 | C | Do subplots and flourishes all serve one central thematic concern? |
| M4 | Narratorial Thematic Commentary → yes | 52% / 77% | C | Does the narrator comment on themes beyond what characters express? |
| M5 | Dialogue Function → philosophical debate | 34% / 59% | C | Is dialogue a philosophical thesis-defense rather than want-driven exchange? |
| M6 | Reference Explicitness (dual pole) | echoes 50/72 · balanced 37/16 | F | Are intertextual gestures diffuse implicit echoes (AI pole) instead of a balanced explicit/implicit mix (human pole)? |

## Group 2 — Sensory & embodied performativity

| ID | Core feature | H vs A | Scope | Scan question |
| :-- | :--- | :--- | :-: | :--- |
| M7 | Dominant Emotional Expression (dual pole) | embodied 38/81 · labels 29/8 | C | How is emotion predominantly conveyed? Embodied metaphors = AI pole; explicit labels = human pole. |
| M8 | Setting as Psychological Mirror | 3.58 / 4.07 | C | Does the environment persistently mirror characters' inner states? |
| M9 | Environmental & Ecological Emphasis | 2.83 / 3.21 | C | Is the natural environment/ecology given decorative prominence beyond plot function? |
| M10 | Sensory Modalities → olfactory | 57% / 82% | C | Is smell used to anchor the scene? |
| M11 | Sensory Density | 3.66 / 3.93 | C | How dense is sensory description — multiple senses per beat? |
| M12 | Depth of Interior Access | 3.67 / 3.93 | C | Does narration dive deep into inner life instead of staying at observable behavior? |

## Group 3 — Structural streamlining

| ID | Core feature | H vs A | Scope | Scan question |
| :-- | :--- | :--- | :-: | :--- |
| M13 | Continuity of Main Causal Chain | 3.92 / 4.20 | C | Does one unbroken causal chain run event-to-event with nothing disjointed? |
| M14 | Spatial Granularity Level | 2.27 / 2.53 | C | Is physical space depicted at fine-grained, almost stage-direction detail? |
| M15 | Agency in Resolution → protagonist choice | 46% / 69% | F | Is the outcome driven wholly by the protagonist's choices rather than external events or mixed forces? |
| M16 | Character Introduction → external description | 30% / 52% | C | Is the central character introduced by an external portrait instead of in action or dialogue? |
| M17 | Subplot Integration (dual pole) | none 57/79 · parallel 42/21 | F | Are there no subplots (AI pole), or subplots that merely echo the theme without contrast (AI side of the human pole)? |
| M18 | Mode of Resolution → internal understanding | 27% / 47% | F | Does the main chain resolve into internal acceptance/understanding rather than external action or unresolved tension? |
| M19 | Opening Spatial Grounding | 2.12 / 2.33 | F | Does the opening firmly ground the reader in physical setting before anything moves? |
| M20 | Pre-Threat Character Investment | 2.76 / 2.99 | C | Does the chunk over-build investment/safety before major jeopardy (foreboding scaffolding)? |

## Group 4 — Intertextual richness (human-elevated)

| ID | Core feature | H vs A | Scope | Scan question |
| :-- | :--- | :--- | :-: | :--- |
| M21 | Intertextual Strategy → explicit named reference | 47% / 24% | F | Does the story never name real texts, authors, myths, or works it engages with? |

## Group 5 — Reader engagement (human-elevated)

| ID | Core feature | H vs A | Scope | Scan question |
| :-- | :--- | :--- | :-: | :--- |
| M22 | Fourth-Wall Permeability | 0.67 / 0.39 | F | Does no narrator ever break the fourth wall, even where the voice invites it? |
| M23 | Frequency of Direct Reader Address | 0.28 / 0.07 | F | Is the reader never directly acknowledged ("you, dear reader")? |

## Group 6 — Temporal complexity (human-elevated)

| ID | Core feature | H vs A | Scope | Scan question |
| :-- | :--- | :--- | :-: | :--- |
| M24 | Depth of Recontextualization After Surprise | 3.28 / 2.95 | F | Do revelations never force reinterpretation of earlier scenes? |
| M25 | Degree of Chronological Discontinuity | 2.40 / 2.12 | F | Does the story run strictly chronologically, never jumping across time? |
| M26 | Nonlinear Framing for Delayed Disclosure | 1.96 / 1.68 | F | Are revelations staged in order instead of via time jumps? |
| M27 | Anachrony Intensity | 2.58 / 2.31 | F | No flashbacks or flash-forwards anywhere? |

Evaluate M24–M27 together as one temporal pass over the whole file.

## Group 7 — Narrative diversity (human-elevated)

| ID | Core feature | H vs A | Scope | Scan question |
| :-- | :--- | :--- | :-: | :--- |
| M28 | Location Variety Scope | 1.34 / 1.08 | F | Does the story stay in one or two locales where its material could move? |
| M29 | Dialogue-to-Narration Proportion | 2.95 / 2.70 | F | Is the story narration-dominated, carrying little dialogue? |
| M30 | Moral Polarity Toward Protagonist → ambivalent | 59% / 38% | F | Is the protagonist's moral standing framed as clear rather than ambivalent? |

Mark `Y` for human-elevated markers (M21–M30) only when the absence holds at
file scope and the mode/genre makes the behavior plausible. An `N` there is
human-leaning, not a defect to fix.

## Per-model fingerprints (diagnostic, not checklist rows)

The paper finds 75 fingerprint features (Human 32, Claude 26, GPT 11,
Gemini 11, DeepSeek 7, Kimi 3 incidences). Headline shapes to name in the
report: **Claude** — flat event escalation, uniform narrative voice, reverent
continuation of literary tradition (62% vs 39–56%), epilogues, no dream
sequences, quiet endings. **GPT** — gossip/rumor as plot mechanism (64% vs
44–55%), stories framed as reflections on events from decades ago,
ensemble-heavy social networks, more expectation-subversion (41% vs 27–36%),
ambiguous reconciliations, dream sequences. **Gemini** — tidiest endings,
extended denouements, bleak oppressive settings (88%), external character
description. **DeepSeek** — crucial context front-loaded. **Kimi** — generic
center of the AI cluster, fewest distinctive choices.

## Whole-file diversity note

AI stories cluster in a shared region of narrative space; humans disperse
(mean rarity percentile 0.71 vs 0.49; 24.7% of human stories fall in the
corpus-wide top 10% rarest vs 7.1% of AI). A file hitting many markers at
once is the expected AI profile; a file hitting few but strongly deserves a
closer look at the strong hits.

## Fixes

Structural and meaning-preserving. Order of operations: cut, then reorder,
then re-render from existing material.

- **M1 / M2 / M4** — Delete the stated theme and the narrator's moral commentary; let events carry the weight. If they don't without the statement, that is an M3 problem; fix both, don't restate.
- **M3** — Let one subplot or flourish stand independent of the theme (demote, don't delete, if load-bearing elsewhere).
- **M5** — Reframe exchanges around what each speaker wants in the scene; delete thesis statements no character would say for a reason.
- **M6 / M21** — If the author's world contains the real name for the allusion, use it and balance explicit with implicit references. If naming requires new facts, flag in the report instead of inventing.
- **M7** — Where body metaphors cluster, one plain statement of feeling ("she was afraid") is the human move; where labels are missing entirely, name what the prose refuses to name. Never convert *all* emotion to embodiment.
- **M8** — Keep at most one deliberate mirror per scene; make the rest of the setting neutral using existing details.
- **M9** — Trim nature-as-mood passages to what is plot-functional; keep one if the scene needs weather, not a lens.
- **M10** — Swap scent grounding for a concrete visual or tactile detail already present.
- **M11** — Thin one sensory layer per dense paragraph cluster; leave a single strong image to carry the beat.
- **M12** — Convert summarized inner-monologue into observable behavior, dialogue, or a specific want. Depth of access at key turning points is fine; uniform depth is the tell.
- **M13** — Sever one over-explicit causal link ("because of that…" chains) and let the reader bridge the gap. Remove connective certainty, not events.
- **M14** — Zoom out: cut coordinate-level spatial detail to gesture; keep detail only where a character would notice it.
- **M15 / M18** — Stop the resolution one step earlier: end on action or an unanswered consequence instead of acceptance. Let external forces or mixed motives stand where they already exist; leave one outcome open.
- **M16** — Introduce the character in action or dialogue; scatter the portrait's details into the scene instead of front-loading them.
- **M17** — Only from existing material: surface a background thread already present in the draft (a side character, a running practical problem). Never invent a new subplot silently — propose it (SKILL.md Step 4.3).
- **M19** — Open in-scene and mid-motion; ground the setting in pieces as the scene needs them.
- **M20** — Cut one foreboding/investment beat before the jeopardy; let the threat arrive with less runway.
- **M22 / M23** — If the voice plausibly supports it, add at most one aside or direct address at a hinge moment; genre forbidding it is an approved exception — record it as such.
- **M24–M27** — Reorder existing events: open in-scene or late, fold exposition into a flashback, stage one revelation so it recasts earlier scenes. Rearrangement only; the event list must not change (SKILL.md Step 5.2). Never invent the recontextualizing fact.
- **M28** — Only if existing material supports relocating a scene, propose the move; otherwise record as a known limitation.
- **M29** — Convert exposition-heavy narration into an exchange between existing characters about existing beats. Rearrangement, not new events.
- **M30** — Do not flip choices. Let existing costs and contradictions stand without editorial smoothing — remove the smoothing, not the morality.

## After fixing

Re-scan with the same checklist. A fixed marker should read as a construction
choice a human made, not an inverted tell (e.g. M1 fixed by deleting the
moral should not leave the scene under-motivated; M7's plain label should not
sit next to three new body metaphors). Remaining hits are recorded as
user-approved exceptions in the final report.

## Citation

Use "UMD / Google DeepMind study (2026)" when justifying structural edits.
Key numbers: narrative features alone detect AI fiction at 93.2% macro-F1
(97% of the narrative+style model's 96.0%); the 30 core features alone reach
84.8%, core+fingerprint 91.1%; six-way attribution 68.4% narrative-only;
after LAMP span-level removal of surface artifacts, detection drops only 1.6
points (95.5% → 93.9%) — the construction survives the copyedit. Companion
lexical layer: Wikipedia's "Signs of AI writing" (the `humanizer` skill).
