# Research Sources, Hugging Face Resources, and Full Marker Catalog

## 1. Research Clarification: Graphite vs. Google

The widely reported study identifying **nearly 13,000 linguistic "tells"** was published by **Graphite** (`graphite.io`), not Google:

- **Primary Study:** Graphite — [*AI Tells*](https://graphite.io/research/ai-tells) (September 16, 2026), by Gregory Druck, PhD, José Luis Paredes, PhD, and Ethan Smith.
  - **Corpus:** 10,000 pre-ChatGPT human web articles vs. 90,000 AI-generated articles across 9 models (9,984 matched topics).
  - **Opus 5.5 Update:** [AI Tells: Opus 5.5 Update](https://graphite.io/research/ai-tells-opus-5-5-update) expands the published dataset to **10 models across 9,974 topics** (`GPT-4.1`, `GPT-5`, `GPT-5.6 Sol`, `GPT-6 Astra`, `Claude Opus 4`, `Claude Opus 4.6`, `Claude Opus 5`, `Claude Opus 5.5`, `Gemini 2.5 Pro`, `Gemini 3.1 Pro`).
  - **Gemini 4 Argon Update:** [AI Tells: Gemini 4 Argon Update](https://graphite.io/research/ai-tells-gemini-4-argon-update) adds Gemini 4 Argon across 9,973 topics (3,248 Argon tells vs. 3,677 Astra and 2,551 Opus 5.5).
  - **Published Data (CC BY 4.0):** Graphite released the full statistical tables (`ai_tells_tells_vs_human.csv.gz` and `ai_tells_features.csv.gz`) on Google Drive. Across the 74,581 rows of the Opus 5.5 update CSV, there are **13,116 unique AI-elevated tells with `ratio >= 2.0`** (**10,526 n-grams** and **2,590 masked `_` frames** where `_` spans 1–3 words).
- **Google DeepMind Paper (Discourse Level):** Google DeepMind + UMD published **StoryScope** (`arXiv:2604.03136`), which identifies 30 core discourse-level narrative markers (implemented separately in `skills/storyscope-check`).

---

## 2. Hugging Face Datasets, Spaces, and Models

| Resource | Type | What It Provides | Role in `humanizer` |
| :--- | :--- | :--- | :--- |
| [`humzakt/ai-writing-markers`](https://huggingface.co/datasets/humzakt/ai-writing-markers) | HF Dataset + Static Space | **87 curated markers** (`markers.json` / `markers.jsonl`) across 6 categories + `check.py` | Bundled in `resources/humzakt_markers.json`; refreshable via `--hf-sync` |
| [`alexreversegpt/ai-writing-tells`](https://huggingface.co/datasets/alexreversegpt/ai-writing-tells) | HF Dataset | 100 AI-to-human rewrite pairs labeled by tell | Reference examples of structural rewrites without synonym-swapping |
| [`jialinyyzz/humanizer`](https://huggingface.co/jialinyyzz/humanizer) | HF Model (`gemma-4-12B` fine-tune) | Local 12B rewriting model + `hz` CLI (`humanizer-local-model`) | Optional external local rewriter |
| [`desklib/ai-text-detector-v1.01`](https://huggingface.co/desklib/ai-text-detector-v1.01) (and `Oxidane/tmr-ai-text-detector`, `rasbt/ai-text-detector-modernbert`) | HF Classification Models | Neural chunk-level AI-probability scoring | Optional secondary check via `--hf-model` (`transformers` or `HF_TOKEN`) |

> **Important:** Neither Graphite nor Hugging Face hosts a single pre-packaged neural classifier that labels all 13,116 Graphite n-grams and frames individually. `humanizer` bridges that gap by compiling **100% of Graphite's 13,116 tells** together with **100% of `humzakt/ai-writing-markers` (87 markers)** into `resources/graphite_tells.json.gz` and `resources/humzakt_markers.json`, while optionally integrating HF detector models via `--hf-model`.

---

## 3. Catalog Breakdown & Severity Tiers

All **13,203 markers** (`87` `humzakt` + `13,116` Graphite `>= 2.0x`) are scanned on every pass:

| Tier | Criteria | Count in Catalog | Blocking by Default? |
| :--- | :--- | :--- | :--- |
| **`humzakt` Curated** | Vocabulary (38), Transitions (10), Phrases (24), Structural (7), Punctuation/Format (6), Statistical (`low_burstiness`, `low_perplexity`) | 87 | Yes (except dense-only thresholds on em-dash/bold/title-case) |
| **Graphite Critical** | `max_ratio >= 20.0x` (includes `inf` tells unseen in human baseline) | 2,827 | Yes |
| **Graphite High** | `10.0x <= max_ratio < 20.0x` | 2,228 | Yes |
| **Graphite Moderate** | `5.0x <= max_ratio < 10.0x` | 3,372 | Advisory (enable blocking with `--min-ratio 5.0`) |
| **Graphite Mild** | `2.0x <= max_ratio < 5.0x` (includes common function words like `also`, `can`, `their`) | 4,689 | Advisory (reported with `--include-mild` or `--json`) |

---

## 4. Attribution & Licensing

- **Graphite measurements** (`resources/graphite_tells.json.gz`): CC BY 4.0 — *Graphite, "AI Tells" (2026)*. `https://graphite.io/research/ai-tells`
- **`humzakt/ai-writing-markers`** (`resources/humzakt_markers.json`): Data CC0-1.0, code MIT — `https://huggingface.co/datasets/humzakt/ai-writing-markers`
