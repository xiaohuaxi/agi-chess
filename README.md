[English](README.md) | [简体中文](README.zh-CN.md)

# agi-chess

**If an AI cannot even play a decent game of chess on its own, it cannot be called AGI.** Chess and Xiangqi (Chinese Chess) are games of simple rules and complete information that ordinary people play well without specialized training; reasoning step by step from the position on the board to the moves that follow runs on the same principle as reasoning from the known to the unknown. A model that excels at coding or hard exam problems yet blunders pieces away the moment it sits at a board without an engine is still "jagged intelligence," far from truly general.

This project puts untuned general-purpose models at the board like human players, with no engines, legal-move lists, or tactical hints, to measure their real strength in International Chess and Xiangqi, diagnose why they blunder, and test how reasoning effort, board representation, and thought carryover affect their play. The repository includes the match and quiz runner, 220 model games (217 completed official games + 3 unfinished exploratory games), 9 judged quiz batches, rating calibration scripts, 41 research reports, and an interactive game viewer.

> **Interactive Game Viewer (GitHub Pages):** **[Featured Viewer](https://xiaohuaxi.github.io/agi-chess/?lang=en)** · **[No-Engine Series Board](https://xiaohuaxi.github.io/agi-chess/series.html?lang=en)** · **[All 220 Games Catalog](https://xiaohuaxi.github.io/agi-chess/catalog.html?lang=en)**
>
> Zero install, no API keys, and no local server needed: open the **[Live Web Viewer](https://xiaohuaxi.github.io/agi-chess/?lang=en)** on desktop or mobile to step through built-in featured games (from recent Claude Opus 5.6, Gemini 4 Neon/Carbon, and GPT-6.2/6.3 Astra clashes to classic Claude Opus Max matches), browse the 17 color-balanced head-to-head series, 12 exploratory/control collapsible groups (including unfinished runs and the output-format A/B control excluded from official scores), and engine calibration anchors on the **[No-Engine Series Board](https://xiaohuaxi.github.io/agi-chess/series.html?lang=en)**, or filter and open **all 220 checked-in games (217 completed official games + 3 separately labeled unfinished exploratory games)** in the **[All 220 Games Catalog](https://xiaohuaxi.github.io/agi-chess/catalog.html?lang=en)** (or via `?files=runs/<tag>&lang=en`, or by dragging in your own `.pgn` files) to inspect per-move model rationales alongside Stockfish / Fairy-Stockfish evaluations, best moves, and blunder badges. For offline browsing, local newly played runs, or MP4 video recording, run `node viewer/serve.mjs` locally (see below and the [Viewer & Video Guide](docs/viewer-guide.en.md)).

[![Live Interactive Viewer: Gemini 4 Neon xhigh vs. Carbon high, Game 1 at ply 40 (20...Re8??)](docs/assets/viewer-hero.png)](https://xiaohuaxi.github.io/agi-chess/?files=runs/neon-xhigh-vs-carbon-high-20261119&ply=40&lang=en)

*Click the screenshot to jump straight to **[ply 40 (`20...Re8??`) in the live viewer](https://xiaohuaxi.github.io/agi-chess/?files=runs/neon-xhigh-vs-carbon-high-20261119&ply=40&lang=en)** (`gemini-4-neon` `xhigh` vs. `gemini-4-carbon` `high`, Game 1), showing the board, the model's objective third-person rationale, and Stockfish's `?? Blunder` annotation side by side.*

## Start Here

| What you want to do | Entry point |
| --- | --- |
| **Replay real model games or samples, read per-move rationales, or record MP4 videos** | **[Viewer & Video Guide](docs/viewer-guide.en.md) ([`viewer/`](viewer/))** |
| Browse all experiments, findings, and available public evidence | [Research Index](docs/research.en.md) |
| Recompute ratings, set up the environment, run tests, or launch matches | [Setup & Running](docs/setup.en.md) |
| Check dependency roles, upstream provenance, and licenses | [Dependencies & Provenance](docs/dependencies.en.md) |
| Understand prompts, match protocols, record formats, and failure handling | [System Design (zh-CN)](docs/design.md) |
| Track current work and open decisions | [Project Status (zh-CN)](STATUS.md) |

## Quick Starts (No Model Accounts or Engines Needed)

Step 1 runs directly in your browser without cloning the repository; all CLI commands below run from the repository root and require neither model credentials nor chess engines.

### Part 1: Zero-Dependency 30-Second Experience (Browser or Python 3 Stdlib Only)

1. **Open Featured Official Games & Blunder Reviews Online (No Clone Needed)**:

   Click any live link below (passing a run directory automatically overlays engine blunder badges from its companion `analysis.jsonl`):
   - **[Live Viewer Home (featured games & Chinese/English toggle)](https://xiaohuaxi.github.io/agi-chess/?lang=en)** · **[No-Engine Series Board (`series.html`)](https://xiaohuaxi.github.io/agi-chess/series.html?lang=en)** · **[All 220 Games Catalog (`catalog.html`)](https://xiaohuaxi.github.io/agi-chess/catalog.html?lang=en)**
   - [Chess: GPT-6.3 Astra `max` vs. Gemini 4 Neon `xhigh` (Retest Game 4, `24...Rxa3!!`, Neon 7.4 ACPL / `0/0/0`)](https://xiaohuaxi.github.io/agi-chess/?files=runs/neon-xhigh-vs-astra63-max-20261231-4&ply=48&lang=en)
   - [Chess: Claude Opus 5.6 `xhigh` vs. Gemini 4 Neon `xhigh` (Game 3, `32...Qe3#`, Neon 7.6 ACPL / 0 blunders)](https://xiaohuaxi.github.io/agi-chess/?files=runs/neon-xhigh-vs-opus56-xhigh-20261231-3&lang=en)
   - [Chess: Gemini 4 Neon `xhigh` vs. Carbon `high` (Game 1, `36.Qd8#`, Neon 10.7 ACPL / 0 blunders)](https://xiaohuaxi.github.io/agi-chess/?files=runs/neon-xhigh-vs-carbon-high-20261119&lang=en)
   - [Chess: GPT-6.2 Astra `max` vs. Gemini 4 Neon `xhigh` (Game 4, `59.Qhd5#`, Astra 11.7 ACPL / 0 blunders)](https://xiaohuaxi.github.io/agi-chess/?files=runs/neon-xhigh-vs-astra-max-20261119-4&lang=en)
   - [Chess: Gemini 4 Carbon `high` vs. Opus 5.5 `high` (Game 1, `69.Qg7#`, Carbon 7.0 ACPL / 0 blunders)](https://xiaohuaxi.github.io/agi-chess/?files=runs/carbon-vs-agy-opus-high-20261114&lang=en)
   - [Xiangqi: Opus 5.5 `high` vs. Gemini 4 Carbon `high` (Game 3, `5.R9.8??` screened-Cannon blunder, Carbon 16.0 ACPL / 0 blunders)](https://xiaohuaxi.github.io/agi-chess/?files=runs/carbon-vs-agy-opus-high-xq-20261114-3&lang=en)
   - [Chess Peak Match (Opus Max vs. GPT-6 Astra Max, Game 1)](https://xiaohuaxi.github.io/agi-chess/?files=runs/g7-c-opus-astra-1&lang=en)
   - [Xiangqi Peak Match (Opus Max vs. GPT-6 Astra Max, Game 1)](https://xiaohuaxi.github.io/agi-chess/?files=runs/g7-x-opus-astra-1&lang=en)
   - [Chess: Argon High vs. Opus High (Game 1)](https://xiaohuaxi.github.io/agi-chess/?files=runs/argon-vs-agy-opus-high-20261019&lang=en)
   - [Chess Rating Calibration Match (Opus Max vs. Maia-1900)](https://xiaohuaxi.github.io/agi-chess/?files=runs/zc/maia-1900-s1-w&lang=en)

   Use Left/Right arrow keys to step through moves (stepping updates `ply=` in the URL bar so you can share exact positions) and Space to play or pause; mobile browsers stack the board and move list vertically for scrolling. Replace `files=` with any single-game directory `runs/<tag>` (107 single-game directories: 104 completed official + 3 unfinished exploratory) or multi-game batch subdirectory `runs/<batch>/<game>` (7 multi-game batch directories: `b1`, `b1-session`, `b2`, `b3max-ch`, `b3max-xq`, `zc`, `zx`). For offline browsing or inspecting newly played local games, run `node viewer/serve.mjs` (or `python3 -m http.server 8765 --bind 127.0.0.1`) from the repository root and open [`http://127.0.0.1:8765/viewer/?lang=en`](http://127.0.0.1:8765/viewer/?lang=en) (see [Viewer & Video Guide](docs/viewer-guide.en.md)).

2. **Recompute Rating Scales in Seconds** (requires only the Python 3 standard library):

   ```sh
   python3 analysis/rating/rate.py report --boot 10   # ~1.5s quick table (10 bootstrap resamples)
   python3 analysis/rating/rate.py report             # Full 1,000 bootstrap resamples (~1.5 min, reproduces exact report CIs)
   ```

   Reads checked-in match scores and human-scale anchor data to reproduce the scales and intervals in the [Opus Max Rating Report](docs/results/opus-max-rating.md). It recomputes the statistical fit rather than re-playing raw games or re-running per-move engine evaluations.

3. **Recompute All 9 Position-Quiz Summary Tables in 0.1s** (requires only the Python 3 standard library):

   ```sh
   python3 -m agi_chess.quiz report --batch batch2    # Outputs table in 0.1s; supports batch1, batch2, batch3, 4p, 4p2, 5-ds, 5-sol, 6r, 6r-sol
   ```

### Part 2: Install Python Rule Libraries & Run Your First Local Match (Optional)

To run command-line matches, export game records, verify position banks offline, or run the Python unit test suite, install the rule libraries (`chess` and `pyffish`):

Python 3.13 is recommended. If you have several Python versions installed, use `python3.13` instead of `python3` when creating the virtual environment; `pyffish` includes a native extension and may require a working C++ toolchain (see [Setup](docs/setup.en.md)).

1. **Create a virtual environment and install `requirements.txt`** (on Ubuntu/Debian, if `ensurepip` is missing, run `sudo apt install python3-venv` first):

   ```sh
   python3 -m venv .venv && . .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Run a Zero-API-Cost First Match in 0.1s & Inspect Prompts**:

   ```sh
   # Play 20 plies between two random movers (no API key or engine needed; writes runs/demo-random/game.pgn in 0.1s, viewable at ?files=/runs/demo-random)
   python3 -m agi_chess play --game chess --tag demo-random --white random --black random --max-plies 20 --seed 42
   # Print the system prompt and first-move user prompt under the real-player protocol without calling any model (defaults to --lang en; pass --lang zh for historical Chinese prompts)
   python3 -m agi_chess play --game xiangqi --tag demo-prompt --dry-run
   ```

   For full environment setup, engine opponent installation, and post-game engine blunder analysis (`python3 -m agi_chess.analyze runs/<tag>`), see [Setup & Running](docs/setup.en.md).

3. **Optional: Verify position banks and run unit tests**:

   ```sh
   python3 data/batch1/select_positions.py check
   python3 data/batch2/select_positions.py check
   python3 -m unittest discover -s tests -t . -v
   ```

   `select_positions.py check` verifies the Batch 1 and Batch 2 position banks offline; the Python unit test suite contains 472 tests (when local Stockfish / Fairy-Stockfish engines are not installed, `unittest -v` automatically skips the 21 live-engine integration tests while passing all offline tests).

## Research Themes & Key Findings

- **Reasoning Depth & Session Continuity:** Position quizzes and full-game experiments separately test the impact of reasoning effort, multi-turn session continuation, and retaining vs. dropping prior thinking blocks. Identically named effort levels across providers do not imply equal compute budgets.
- **Board Representation & Blunder Taxonomy:** We compare ASCII boards, FEN strings, and piece lists, combining post-game engine analysis with visible model rationales to diagnose errors. Visible rationales are inspectable response text, not the model's hidden chain-of-thought.
- **Model-vs-Model Play & Rating Calibration:** Covers head-to-head model matches, fixed-strength engine opponents, and engine ladder calibration. Cross-model matches are mostly small-sample directional tests, and analogies to human rating pools carry anchor and conversion uncertainties.

**Summary of Core Quantitative Findings** (see [Research Index](docs/research.en.md) and [Experiment History (zh-CN)](docs/history.md) for full details):

- **Calibrated Playing Strength (Opus Max across 67 Engine Calibration Games):** In International Chess (30 games), under engine adjudication at the 200-ply cap (≥300 cp lead wins), Opus Max fits at **+189 scale points above Maia-1900** (95% CI: 66–313), corresponding to **~1800 Lichess Blitz / ~1920 Lichess Rapid** (or +281 / ~1910 Blitz / ~2020 Rapid under the original cap-is-draw rule); in Xiangqi (37 games), it fits at **+121 Elo above Fairy-Stockfish `nodes=100`** (95% CI: +1 to +236), comparable to or slightly above `nodes=300` (+82) and clearly below `nodes=1000` (+298).
- **Move Legality & Capture Rules Are Not the Primary Bottleneck:** Under the real-player protocol, models rarely output illegal moves. In targeted diagnostics across 14 full-game missed-capture/hanging-piece positions, models listed every legal capture **26/26 times** when asked in isolation, yet failed to mention the critical capture in 13/14 full-game rationales, pointing to **selective attention during search and shallow lookahead** rather than board-reading or rule ignorance.
- **Board Representation & 1-Ply Blind Spots (Especially in Xiangqi):** More input is not always better: in Xiangqi, giving **only the piece list (`pieces`)** yielded the lowest blunder rate (21% vs. 34% for `FEN + ASCII board + piece list`, where the ASCII grid caused models to confuse Black's `車` with Red's). Models in Xiangqi repeatedly exhibited 1-ply self-hangs (such as walking a Rook into a screened Cannon capture, `炮隔炮打车`) and left hanging major pieces uncaptured for multiple consecutive plies.
- **Reasoning Depth Dominates, While Thought Carryover Cuts Both Ways:** Scaling `effort` (`medium → high → xhigh → max`) is the single most effective lever for reducing blunders (e.g., in the September `max` vs. `max` peak match against GPT-6 Astra, Opus won 3:1 in Chess and 4:0 in Xiangqi). Continuous sessions (`session`) genuinely reuse prior thinking and cut per-move thinking tokens, but retaining prior thinking can also lock in early blind spots (dropping prior thinking via `drop_thinking` reduced missed captures for Opus at 2–3× the per-move token and time cost).
- **Gemini 4 & GPT-6.2 Astra Head-to-Head Evaluation (2026-11-19, 13 English-Prompt Chess Games):** Across three color-balanced 4-game matches (all decisive checkmates, 0 tool attempts, 0 refusals; see [full report](docs/results/neon-carbon-astra-chess-20261119.md)), `gemini-4-neon` (`xhigh`) swept `gemini-4-carbon` (`high`) **4:0** (ACPL 35.1 vs. 46.4) and drew `gpt-6.2-astra` (`max`) **2:2** (each winning both games as White; ACPL 40.8 vs. 41.0), while `Carbon high` trailed `Astra 6.2 max` **1:3** (ACPL 45.1 vs. 35.8; won the single `Astra 6.2 xhigh` pilot 1:0). Earlier November Chinese-prompt matches saw `Carbon high` defeat `agy Opus 5.5 high` **4:0** in Chess and **3:1** in Xiangqi. Cross-provider thinking tokens are not directly comparable: `Astra 6.2 max` averaged ~800 thinking tokens/move (~1/5 of `Neon xhigh`'s 4,055) while spending nearly the same wall-clock time per move (40.1s vs. 46.2s).

**Key Model-vs-Model Matchups** (4-game color-balanced `real`-protocol matches; different dates, prompt languages, and effort budgets are listed separately and not merged into a single Elo leaderboard):

| Variant · Lang · Date | Matchup (Side A vs. Side B) | Games | Score (A:B) | Weighted ACPL (A / B) | Report |
| --- | --- | ---: | :---: | :---: | --- |
| Chess · `en` · 2026-12-31 | `gemini-4-neon` (`xhigh`) vs. `gpt-6.3-astra` (`max`, retest) | 4 | **1:3** | 35.2 / 25.1 | [Report](docs/results/neon-xhigh-vs-astra63-max-chess-20261231.md) |
| Chess · `en` · 2026-12-31 | `gemini-4-neon` (`xhigh`) vs. CLI `claude-opus-5-6` (`xhigh`) | 4 | **3.5:0.5** | 25.0 / 37.3 | [Report](docs/results/neon-xhigh-vs-opus56-xhigh-chess-20261231.md) |
| Chess · `en` · 2026-12-30 | CLI `claude-opus-5-6` (`xhigh`) vs. `gpt-6.3-astra` (`max`) | 4 | **2.5:1.5** | 18.9 / 21.8 | [Report](docs/results/opus56-xhigh-vs-astra63-max-chess-20261230.md) |
| Chess · `en` · 2026-12-17 | `gemini-4-neon` (`xhigh`) vs. `gpt-6.3-astra` (`max`) | 4 | **0.5:3.5** | 34.4 / 25.4 | [Report](docs/results/neon-vs-astra63-chess-20261217.md) |
| Chess · `en` · 2026-11-19 | `gemini-4-neon` (`xhigh`) vs. `gemini-4-carbon` (`high`) | 4 | **4:0** | 35.1 / 46.4 | [Report](docs/results/neon-carbon-astra-chess-20261119.md) |
| Chess · `en` · 2026-11-19 | `gemini-4-neon` (`xhigh`) vs. `gpt-6.2-astra` (`max`) | 4 | **2:2** | 40.8 / 41.0 | [Report](docs/results/neon-carbon-astra-chess-20261119.md) |
| Chess · `en` · 2026-11-19 | `gemini-4-carbon` (`high`) vs. `gpt-6.2-astra` (`max`) | 4 | **1:3** | 45.1 / 35.8 | [Report](docs/results/neon-carbon-astra-chess-20261119.md) |
| Chess · `zh` · 2026-11-14 | `gemini-4-carbon` (`high`) vs. `agy claude-opus-5-5` (`high`) | 4 | **4:0** | 18.1 / 35.4 | [Report](docs/results/carbon-vs-agy-opus-high-20261114.md) |
| Chess · `zh` · 2026-10-20 | `gemini-4-argon` (`high`) vs. `agy claude-opus-5-5` (`high`) | 4 | **3:1** | 44.7 / 53.3 | [Report](docs/results/argon-vs-agy-opus-high-20261020.md) |
| Chess · `zh` · 2026-09-30 | CLI `claude-opus-5-5` (`max`) vs. `gpt-6-astra` (`max`) | 4 | **3:1** | 47.0 / 58.0 | [Report](docs/results/game-opus-max-vs-astra-max-1.md) |
| Xiangqi · `en` · 2026-12-30 | CLI `claude-opus-5-6` (`xhigh`) vs. `gpt-6.3-astra` (`max`) | 4 | **4:0** | 31.2 / 64.0 | [Report](docs/results/opus56-xhigh-vs-astra63-max-xq-20261230.md) |
| Xiangqi · `zh` · 2026-11-14 | `gemini-4-carbon` (`high`) vs. `agy claude-opus-5-5` (`high`) | 4 | **3:1** | 50.1 / 56.0 | [Report](docs/results/carbon-vs-agy-opus-high-xq-20261114.md) |
| Xiangqi · `zh` · 2026-09-30 | CLI `claude-opus-5-5` (`max`) vs. `gpt-6-astra` (`max`) | 4 | **4:0** | 54.8 / 86.3 | [Report](docs/results/game-opus-max-vs-astra-max-1.md) |

The [Round 1 Summary](docs/results/summary-round1.md) summarizes only the initial phase of experiments; subsequent head-to-head matches, rating calibrations, and Gemini evaluations are cataloged in the [Research Index](docs/research.en.md). Each report preserves the conditions and conclusions of its time.

## Match Principles

Full games default to the **"Model as Real Player" (`real`) protocol**: each side plays inside one continuous session, chooses moves from the board state, and writes a visible rationale before its move. New matches (`play` and `batch run`) default to **English prompts (`--lang en`)**, asking for a brief objective third-person position note (1–3 sentences) before `Move: <coord>` (pass `--reason off` for single-line move-only output, `--output-format json|json-schema` for optional structured JSON output, or `--lang zh` to reproduce the historical Chinese prompts; among the 220 checked-in `runs/` games—217 completed official + 3 unfinished exploratory—the 179 completed games predating 2026-11-15 were played under Chinese prompts so their PGN comments remain in Chinese, while the 41 games from 2026-11-19 through 2026-12-31—38 completed official + 3 unfinished exploratory—were played under English prompts). The harness validates legality and logs the game without offering engine hints, check warnings, threat lists, or legal-move enumerations; engines act strictly as opponents or post-game arbiters. Three consecutive illegal attempts on the same turn forfeit the game, a custom tournament rule defined by this project.

If a model invokes or attempts a tool call, the match pauses immediately; if a safety/anti-CoT-extraction refusal occurs, the match halts and preserves raw evidence without rephrasing or auto-resuming. Because upstream CLIs do not expose every internal tool event, "no observed tool event" is not a formal proof of zero tool attempts. See [System Design](docs/design.md) for protocol history and boundaries.

## Runtime & Data Boundaries

- **Official Games, Unfinished Exploratory Runs & Judged Quizzes Included:** `runs/` now ships with 114 model match directories—111 completed official directories (89 model-vs-model single-game directories + 22 model-vs-engine directories: 15 single-game + 7 multi-game batch directories, 217 completed games) plus 3 separately labeled unfinished exploratory single-game directories (220 games in total: 132 Chess [129 completed + 3 unfinished] + 88 Xiangqi; 92 model-vs-model [89 completed + 3 unfinished] + 128 vs. engine/random; the 3 unfinished runs are excluded from completed official tallies)—including `game.pgn` (with visible reasoning, elapsed time, and token metadata recorded for model moves), `analysis.jsonl` / `analysis-summary.json` (per-move engine evaluations and blunder flags for 219 games: 216 completed + 3 unfinished), `summary.json` / `summary.md`, and 9 official position-quiz batches (`quiz-*`, 50 `judged.jsonl` files; 123 checked-in directories in total: 120 official + 3 unfinished exploratory) with `judged.jsonl` and `report.txt`. Only bulky low-level event logs (`game.jsonl`), duplicate `record.txt` files, raw engine-vs-engine calibration games (whose outcomes are in `analysis/rating/games-engines.csv`), and `.mp4` video recordings are excluded.
- **Built-in `llm-chat` Multi-Channel Driver:** The repository bundles `llm-chat` (`llm_chat.py` and `agy_core.py`) under `.agents/skills/llm-chat/`, and `agi_chess/chat.py` invokes this in-repo script by default, so no external `llm-chat` skill installation is required. Full-game matches drive three categories of model channels (see [Setup & Running](docs/setup.en.md)):
  - **CLI subscriptions** default to local, signed-in CLIs for Claude (`claude`), GPT (`codex`), and Gemini (`agy`). For `claude:` players in `real` games, you can set `LLM_CHAT_CLAUDE_EXECUTABLE` to the absolute path of a [trusted executor](docs/setup.en.md#claude-executor). Resume requires the original executor. An uncertain result stops the game without a retry. Both players are checked before a live game. Missing CLIs exit with code 2 and an OpenRouter command template preserving other arguments; replace its model placeholders with confirmed IDs. `--dry-run` needs neither model CLIs nor API keys.
  - **HTTP API Channel** (DeepSeek & OpenRouter): Explicit `openrouter:<vendor>/<model-id>` selects the separately billed API channel, including Claude/GPT; `claude:` / `codex:` keep the local CLI defaults. Configured via environment variables `API_KEY_OPENROUTER` (or `OPENROUTER_API_KEY`) and `API_KEY_DEEPSEEK` (or `DEEPSEEK_API_KEY`). When running `deepseek:flash` (`deepseek-flash`) or `deepseek:v4-pro` (`deepseek-v4-pro`), if `API_KEY_OPENROUTER` is set without `API_KEY_DEEPSEEK`, `llm-chat` automatically routes DeepSeek requests through OpenRouter (`deepseek-flash` → `deepseek/deepseek-v4.1-flash`, `deepseek-v4-pro` → `deepseek/deepseek-v4-pro`), so a separate official DeepSeek API key is not required.
  - **External Responses Executor (`responses:<full-model-id>`):** In `real` full games, setting `LLM_CHAT_RESPONSES_EXECUTABLE` points `responses:` players to a [trusted zero-tool Responses executor](docs/setup.en.md#responses-executor) (JSON stdin/stdout v1 contract), supporting cross-turn encrypted-thinking carryover, `--drop-thinking on|off`, and native `--output-format json-schema`, failing closed (0 auto-retries) without taking over or falling back to `codex:`.
- New Gemini games use `agy:`, e.g. `--white agy:gemini-3.8-flash --effort medium`; old `gemini:` records can still resume. Resume keeps its original backend.
- Model availability, CLI behavior, and session handling change over time. Model names and versions in reports document historical experiments rather than guaranteeing current service availability.
- Running `play` without `--dry-run` makes live model calls and consumes quota; start with the offline quick starts above.

## Repository Layout

| Path | Contents |
| --- | --- |
| `agi_chess/` | Match loop, position quizzes, PGN/record export, and post-game engine analyzer |
| `.agents/skills/` | Built-in `llm-chat` (multi-model session driver) and `replay-video` (viewer & video recording skill) |
| `tests/` | Python offline unit tests |
| `data/` | Checked-in position banks and selection scripts; some raw selection sources reside only on the maintainer's machine |
| `analysis/rating/` | Rating fitting scripts, match stats scripts, and input datasets |
| `viewer/` | Web PGN viewer, MP4 recorder, test fixtures, and vendored third-party assets |
| `docs/results/` | 41 batch-by-batch research reports |
| `runs/` | Checked-in outputs for 123 directories: 111 official model match directories (217 completed games) + 3 unfinished exploratory directories (220 `game.pgn` files + 219 engine analyses in total) and 9 judged quiz batches; raw `game.jsonl` streams and `.mp4` videos are git-ignored |

## Licensing

- Original source code, research reports, position banks, and the `viewer/` web application in this repository are licensed under the MIT License (see root [LICENSE](LICENSE));
- Third-party frontend components and media under `viewer/vendor/` retain their respective permissive licenses (BSD-2-Clause, MIT, BSD-3-Clause, CC0 1.0); see [Dependencies & Provenance](docs/dependencies.en.md);
- Rule validation in `agi_chess/` imports `chess` (`python-chess`) and `pyffish` in-process at runtime (both GPL-3.0-or-later, not distributed in this repo, installed locally via `python3 -m pip install -r requirements.txt`); running the combined Python program or redistributing a bundle containing them is subject to GPL-3.0-or-later. See [License Review](docs/license-review.en.md) for full details.
