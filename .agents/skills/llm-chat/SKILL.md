---
name: llm-chat
description: Plain-text, multi-turn chat with another model (DeepSeek, Grok, Gemini, Claude, GPT, any OpenRouter id) through one script, with no tools; Gemini via agy also takes attached audio, video, image and PDF files. Use when you need another model to generate or discuss text or to describe media; not for handing off an agent task that requires tools or for built-in subagents.
---

# LLM Chat

`scripts/llm_chat.py` sends one user message to a model and prints the answer. It is plain text generation: the model gets no tools, no files, and no project rules, and nothing runs as an agent. The one exception is `--attach` on agy models: the model may open exactly the attached files. Sessions let you continue the same conversation over several calls.

Use this when a task needs another model's words: a second opinion, a draft, a translation, a persona reply. When the other model must inspect files on its own, run commands, or edit code, use the host environment's own subagent or CLI agent task mechanism instead; this skill is strictly for tool-free plain-text Q&A.

## Invoke

The user message is read from stdin, so it never shows in process arguments. The first turn needs a system message.

```bash
printf '%s' "$question" | python3 <this-skill>/scripts/llm_chat.py -m x-ai/grok-4.7 --system "You are a careful reviewer."
printf '%s' "$follow_up" | python3 <this-skill>/scripts/llm_chat.py -m x-ai/grok-4.7 --session <session-id>
```

Options:

- `-m, --model <id>`: required on every call; see routing below.
- `--system <text>` or `--system-file <path>`: required on the first turn, pick one. Nothing else is added: no AGENTS.md or other rules are read.
- `--session <id>`: continue an existing session (the id printed by the first turn).
- `-e, --effort <level>`: reasoning effort, passed through as-is (e.g. `low`, `medium`, `high`; DeepSeek accepts `low`/`high`/`max`).
- `--max-tokens <n>`: output cap. Reasoning tokens count toward it on the HTTP routes, so a small cap can leave the answer empty, which is an error. Claude gets it via `CLAUDE_CODE_MAX_OUTPUT_TOKENS`; GPT and agy do not support it and the call fails if it is set.
- `--timeout <seconds>`: default 600 (xAI is sometimes slow).
- `--attach <path>`: agy models only, repeatable. A file for the model to read: audio (wav, mp3, m4a, flac, ogg, ...), video (mp4, mov, ...), images, PDF, text. Passing `--attach` on turn 1 (or `--allow-attach` when turn 1 has no file yet) enables `read_file` for that session; plain sessions start with `tools: []` and reject `--attach` on later turns. See "No tools, no web" below.
- `--allow-attach`: agy models only. Reserve `read_file` support on turn 1 when attachments will only arrive on later turns.
- `--drop-thinking`: later turns resend the earlier user messages and visible answers but not the model's thinking from those turns. Each turn still thinks as usual. Set it on the first turn; see "Dropping earlier thinking" below.
- `--sessions-dir <dir>`: store session records, locks, and GPT instructions files in `<dir>` instead of `<state>/sessions` (pass the same directory on every turn); see "State" below.
- `--accept-recovered`: agy models only; accept a complete answer returned alongside a recoverable non-`end_turn` status (marked `recovered` in metadata); see "Errors" below.

## Output

On success (exit 0):

- stdout: the answer text only, ending with a newline.
- stderr: the last line is `LLM_CHAT_META ` followed by one JSON object:

| key | meaning |
| --- | --- |
| `session` | session id to pass as `--session` next time |
| `model` | concrete model that answered (locked for later turns) |
| `provider` | who served it: OpenRouter's provider display name, `DeepSeek`, `anthropic (claude subscription)`, `openai (codex subscription)`, `google (agy)` (agy's own settings decide whether that is the subscription login or an API key) |
| `cache_read`, `cache_write` | prompt tokens read from / written to cache; `null` when the backend does not report it (DeepSeek writes, or omitted fields) |
| `cost_usd`, `cost_basis` | this turn's cost. OpenRouter: real charge (`billed`). Claude: list-price estimate, not charged on a subscription (claude reports a running session total; the script subtracts the previous turn's total). DeepSeek, GPT and agy: `null` |
| `input_tokens`, `output_tokens`, `reasoning_tokens` | this turn's usage (includes cached input reads on OpenRouter, DeepSeek, GPT, and agy ACP; Claude's `input_tokens` is uncached only) |
| `attachments` | agy only: number of files attached on this turn (`int`) |
| `thinking_dropped` | Claude with `--drop-thinking` only: thinking blocks removed from earlier turns just before this turn (0 on the first turn; usually 1 after a turn that thought) |

Other stderr lines may appear before it; parse only the `LLM_CHAT_META ` line.

## Waiting for long requests

One request can run for a long time: deep reasoning can take around ten minutes. The script enforces its own `--timeout` (default 600s), and when cancelled it stops its local child processes and saves nothing. The caller's shell tool has its own wait limit, though (Claude Code's foreground Bash: 2 minutes by default, 10 at most), and can kill the script before the script's timeout fires.

A custom Claude executor gets the requested timeout for execution. The local script allows an extra 20 seconds to collect the result. A disconnect can leave remote work running. If the executor writes a line of the form `RUN_ID=<32 lowercase hex digits>` to stderr, check that ID after a timeout or transport failure before considering a retry.

So run any request that may not be quick through the host's managed background execution: in Claude Code, Bash with `run_in_background` (you are notified when it finishes); in Codex, let the managed shell yield and wait on it with a long window. Do not append `&` or otherwise detach the script, which loses the wait and cancel handle. Use the foreground only for requests that are clearly short.

## Routing

Decided from the model id, in this order (a leading `~` is ignored when reading the vendor):

1. Explicit OpenRouter: `openrouter:<vendor>/<model-id>` selects the separately billed API route, including Claude/GPT. Give a confirmed concrete ID; do not infer an API model from a CLI alias. Requires `API_KEY_OPENROUTER` (or `OPENROUTER_API_KEY`).
2. Claude: `anthropic/<name>` (the prefix is stripped), `claude-*`, or the aliases `opus`, `sonnet`, `haiku`, `fable` (optionally `[1m]`). Defaults to the local `claude -p` with the subscription login.
3. GPT: `openai/<name>` (prefix stripped) or `gpt-*`. Runs the local `codex exec` with the subscription login. Use full names such as `gpt-6-luna`.
4. agy: `gemini-*` or `agy/<slug>` (prefix stripped). Runs the local `agy acp` (Antigravity CLI ACP stdio protocol) with whatever sign-in agy itself is configured for (subscription login by default; see the environment note below). Model and thinking effort are selected via ACP `configOptions` (`model` and `thought_level`). Slugs come from `agy` and change with the sign-in, so look them up instead of guessing (e.g. `agy/gemini-3.8-flash` with `--effort medium`). Full slugs with an effort suffix (such as `gemini-4-argon-high` or `claude-opus-5-5-high`) and fixed-effort slugs without a separate `thought_level` option (such as `gpt-oss-120b-medium` with `--effort medium`) also work; conflicting effort values are rejected before sending. These names do not imply equal compute across providers.
5. DeepSeek: `deepseek/<name>` (prefix stripped) or `deepseek*`. Calls `https://api.deepseek.com` directly when `API_KEY_DEEPSEEK` (or `DEEPSEEK_API_KEY`) is set. Current ids: `deepseek-flash`, `deepseek-v4-pro` (bare `deepseek` defaults to `deepseek-v4-pro`). When no DeepSeek key is set in the environment and `API_KEY_OPENROUTER` (or `OPENROUTER_API_KEY`) is set, automatically falls back to OpenRouter (`deepseek-flash` → `deepseek/deepseek-v4.1-flash`, `deepseek` / `deepseek-v4-pro` → `deepseek/deepseek-v4-pro`; legacy aliases `deepseek-chat` and `deepseek-reasoner` map to the same models).
6. Any other `vendor/name` id: OpenRouter with `API_KEY_OPENROUTER` (or `OPENROUTER_API_KEY`). A bare id without `/` that matches none of the above is an error.

For Gemini, use the agy slugs by default: the subscription already pays for them, and only agy takes attachments. `google/gemini-*` still goes to OpenRouter and is billed per token there; use it when the agy weekly quota is out (`agy -p /usage` shows it without spending any) or when a model is not on agy.

Claude and GPT use the CLI routes unless the model starts with explicit `openrouter:`. The implicit OpenRouter path still refuses Claude/GPT IDs. Both OpenRouter paths require a concrete `vendor/model` and reject `openrouter/*`, IDs containing `router` or `@`, variant suffixes and `multi-agent` models; the explicit prefix does not bypass these checks.

For the Claude CLI route only, `LLM_CHAT_CLAUDE_EXECUTABLE` selects a trusted executable by absolute path. An empty or invalid setting fails without fallback.

- The executor gets Claude's `-p` arguments, stdin, normal CLI environment and optional output cap, plus `LLM_CHAT_TIMEOUT` as floating-point seconds (e.g. `600.0`) and `SSH_AUTH_SOCK` if present. Preserve the subscription, empty workspace, tool isolation and session IDs. Enforce the timeout on any remote process.
- Check the transcript even when the final answer looks valid. Report an explicit `message.stop_reason` of `refusal` or a `type: "user"` record whose `message.content` contains `safeguard` or `flagged` (case-insensitive) as `is_error: true`, `stop_reason: "refusal"`. Report tool calls or attempts as `is_error: true`, `stop_reason: "tool_use"`. Fail if the transcript cannot be verified.
- Return Claude's JSON on stdout. Any nonzero exit fails the turn. Put safe error details in the JSON `result`. The script discards non-JSON stdout and all executor stderr except the optional `RUN_ID` line on failure.

Environment isolation and authentication for the three local CLIs:

- Base whitelist: all three CLIs receive only whitelisted environment variables (home, path, user, shell, locale, temp dir, proxy, and CA-certificate variables).
- Claude and Codex subscription lock: variables such as `ANTHROPIC_BASE_URL`, `ANTHROPIC_API_KEY`, `CLAUDE_CODE_USE_BEDROCK`, `OPENAI_BASE_URL`, and `OPENAI_API_KEY` are never passed, so calls cannot leave the subscription login.
- agy configuration pass-through: agy additionally receives its own configuration variables (`GEMINI_API_KEY`, `GOOGLE_GEMINI_BASE_URL`, `GOOGLE_APPLICATION_CREDENTIALS`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`, `CLOUDSDK_CONFIG`, `AGY_*`, `ANTIGRAVITY_*`). Authentication is governed by agy's own `settings.json` (e.g. `modelProvider: "gemini"` plus `GEMINI_API_KEY`, or `AGY_ADC_AUTH`), which this script neither reads nor modifies. Models known to agy only via custom-model entries (such as Gemini 4 Carbon under an API key) belong in agy's `~/.gemini/antigravity-cli/settings.json` (`customModelsConfig`), not here. Under an API key, Google bills agy calls per token while `cost_usd` stays `null` because agy reports no price.
- Secret redaction: secrets stay in the environment only and never appear on the command line, in session records, or in error text (values of passed variables whose names contain `KEY`, `TOKEN`, `SECRET`, `PASSWORD`, or `CREDENTIAL` are replaced with `[REDACTED]`).

OpenRouter pins one provider with no fallback: `x-ai` → `xai`, `google` → `google-ai-studio`. For other vendors the script checks the model's endpoints and pins the endpoint whose slug equals the vendor name; if there is none, nothing is pinned and each turn records the provider that served it. The pin is chosen on the first turn and kept.

## Sessions

- The first turn fixes the system message. On later turns omit it, or pass the identical text; different text is an error and nothing is sent.
- Claude sessions also pin the executor. A custom path is recorded as the SHA-256 of its resolved path, so keep that path and its destination stable. Older sessions require the default local CLI.
- The first turn's concrete model id is locked, so an alias cannot change model mid-conversation. Passing a different model id on a later turn switches model, allowed only within the same exact backend. OpenRouter and direct DeepSeek cannot switch either; changing keys so a DeepSeek ID resolves to a different backend fails before sending. Restore the original route configuration to resume.
- A failed turn is not saved. Claude, GPT and agy keep their own history, though, so a failed turn there may still have reached their thread.
- Two calls on the same session at once: the second fails immediately with "in use". Run turns of one session one after another.

## Dropping earlier thinking

By default each route resends whatever its backend keeps, and for recent Claude and GPT models that includes every earlier turn's thinking. `--drop-thinking` leaves it out, keeping the visible conversation intact. It is fixed on the first turn: later turns may omit the flag or repeat it, but passing it to a session started without it is an error. Turning it on or off mid-way would mix two conditions, and thinking that was already dropped cannot come back.

- Claude (default local CLI only, custom executors reject `--drop-thinking`):
  - Transcript rewrite: before each resumed turn, the script removes thinking blocks from the Claude transcript read by `--resume` (under `~/.claude/projects/`, see State) and re-links each following record to the record before the removed block. The transcript keeps thinking only for its latest turn (on current Opus, an opaque signature). If the transcript cannot be found or parsed, the turn fails before anything is sent.
  - Cache impact: caching covers one exchange less than usual because the cache entry written at the end of each request stops matching once that turn's thinking is removed. Turn 2 reads nothing from cache; from turn 3 onward, `cache_read` covers everything up to the answer before the latest question, while the latest question and answer are written again (measured on Opus: `cache_read` 0, 550, 651, 761 on turns 2 to 5 of a small session, versus roughly the whole previous prompt without the flag).
- OpenRouter: earlier answers are sent without their `reasoning` / `reasoning_details`; the session file still stores them.
- DeepSeek: no change, since earlier reasoning is never resent there anyway.
- agy: not supported (exit 1, nothing sent); agy keeps the conversation in its own state.
- GPT: not supported. codex keeps a thread's reasoning in its own state with no option to leave it out, so the flag is an error (exit 1, nothing sent).

## State

Everything lives under `${XDG_STATE_HOME:-~/.local/state}/llm-chat/`, created on first use:

- `sessions/`: one JSON file per session (system message, model, history for HTTP routes, per-turn usage), a lock file, and for GPT the instructions file. API keys are never written here.
- `codex-home/`: isolated Codex home. Its `auth.json` is a symlink to the main Codex login (`$CODEX_HOME` or `~/.codex`), created once under a lock. If it is a regular file or points somewhere else, the script stops and asks for a manual fix instead of changing it. Never replace it with a copy: a copy that refreshes its token would log the main one out.
- `agy/<session>/`: the agy workspace for that session: `.agents/agents/llm-chat-session.md` (the session agent; its prompt is the system message) and `files/turn-<n>/` with the attachments, hard-linked when possible, else copied. Kept with the session.
- `empty/`: empty working directory for the claude and codex CLIs. It must stay empty; the script refuses to run otherwise.

Local Claude runs also leave transcripts under `~/.claude/projects/` for that directory. With a custom executable, the executor manages transcripts where Claude runs.

`--sessions-dir DIR` moves only `sessions/` (records, locks, GPT instructions files) to `DIR`, e.g. a run directory that must survive a reboot or a machine move; pass the same `DIR` on every turn of that session. The CLI working directories above stay under the state directory on purpose: Claude's environment note shows its working directory to the model, and the isolation was verified with these paths. Backend conversations themselves stay in each CLI's own store (`~/.claude/projects/`, agy's conversation store, `codex-home/sessions/`).

## No tools, no web

The model should answer from its own knowledge. Each route is locked down as below; anything detected afterwards fails the turn (exit 1, nothing saved). Detection is after the fact: whatever the tool did has already happened.

- OpenRouter: ids with a variant suffix (`:online` turns on web search; `:free`, `:nitro` and the rest change provider routing) and ids containing `multi-agent` are refused before sending. Every request sends `"plugins": [{"id": "web", "enabled": false}]` to override an account-wide web default. A response with `annotations` (web citations), `tool_calls`, or any server-tool or search counter above 0 in `usage` is an error.
- DeepSeek: no built-in search; the same response checks apply.
- Claude: the tool list is empty; any `usage.server_tool_use` counter above 0 is an error.
- agy: runs `agy acp --agent llm-chat-session` over stdio JSON-RPC 2.0 without `--dangerously-skip-permissions` or `--sandbox`, passing `mcpServers: []` on `session/new` and `session/resume`. The session agent inherits no rules, skills, or MCP servers and is not callable as a subagent. Isolation combines three layers: (1) agent tool definition — plain sessions write `tools: []` (zero tools; legacy session records without `allow_attach` also rewrite the local agent file to `tools: []` when resumed without `--attach`), while sessions started with `--attach` or `--allow-attach` write `tools: [read_file]` and refuse to start if user permission files widen `read_file`/`view_file`/`write_file` access; (2) pre-execution permission rejection — any `session/request_permission` prompt is answered synchronously by matching an explicit rejection `kind` (`reject_once` or `reject_always`, falling back to `cancelled` plus immediate child-group termination when `kind` is missing, unknown, or allow-only) and fails the turn (`kind: "permission"`, `source: "denied"`); (3) stream-event audit — apart from harmless internal lifecycle updates (`manage_task`, `finish`), any tool event outside the session preset, or any `read_file`/`view_file` whose `Path` is missing or fails `realpath` / `samefile` verification against the session's attached files, fails the turn and removes that turn's staged files. Explicit refusals (`stopReason: "refusal"`, CoT-leakage refusals, or inline content-safety filter notices) and Gemini safety-filter notices fail the turn immediately as well.
- GPT: web search is off. GPT-6 models still get a few built-in local tools (exec, wait, and similar) that cannot actually run here and have no network access. Any event other than the answer, a reasoning summary, or the exact code-mode-unavailable notice codex prints each turn is an error (a tool call, web search, command, file change, any other error).

Limits of this guarantee:

- OpenRouter orchestration models may delegate internally. IDs containing `router` are rejected, but names alone cannot identify all orchestration (e.g. `sakana/fugu-max`); choose concrete models yourself.
- Zero web access assumes the OpenRouter account does not force the web plugin on. If it is on by default with "Prevent overrides", the per-request disable is ignored and the search runs before the script can refuse the answer.
- codex's `clock.sleep` may run without showing up in the event stream. It only waits; it touches no network or files.

## Errors

Any failure prints `llm-chat: error: <reason>` on stderr, prints nothing on stdout, and exits 1 (bad arguments exit 2). agy, codex, and claude turn execution failures (after session loading; pre-dispatch session validation or generic CLI errors may print only `llm-chat: error:`) also print one `LLM_CHAT_ERROR {"backend": ..., "kind": ..., "source": ...}` line, where `source` names the failed check (for agy: `hard_timeout`, `print_timeout`, `exit`, `no_result`, `status`, `denied`, `tool`, `filtered`, `refusal`, `empty`, `conversation`, `config`, `max_tokens`, `max_turn_requests`, `cancelled`, `protocol`, `stale`, `missing_cli`, `stop`; for claude: `config`, `refusal`, `tool`, `hard_timeout`, `non_json`, `rate_limit`, `empty`, `exit`, `status`), so a caller can classify the failure without matching CLI wording, which changes between versions. When `LLM_CHAT_CLAUDE_EXECUTABLE` is set, Claude emits `category/kind/source: "rate_limit"` (`dispatched: true`, `returncode: 1`, `api_error_status: 429`) only on exit 1 with a complete JSON `result`/`success` object showing `is_error: true`, `terminal_reason: "api_error"`, `api_error_status: 429`, `api_error_type: "rate_limit_error"`, `safety_stops: 0`, zero per-turn `usage` (and zero `modelUsage` on turn 1), no refusal/tool/content conflict, empty or pure single-line rate-limit diagnostic `result`, and no new billed cost.

- `--accept-recovered` (agy only): if agy ends a turn with a recoverable non-`end_turn` status (excluding `cancelled`, `max_tokens`, `max_turn_requests`, and `refusal`) and includes a non-empty complete `response` in the result payload, this flag accepts the answer when that complete `response` matches any text streamed in the same run (partial stream chunks without a complete result `response`, or `end_turn` runs where streamed text disagrees with a final `response`, are rejected), is not identical to the previous turn's answer, and passes every tool, denial, filter, and refusal check; the META line then carries `"recovered": {"status", "error"}`. Without the flag, it fails as an error.
- Cancellation and no-retry policy: `SIGINT` or `SIGTERM` cancels the turn, stopping and waiting for the CLI child and its process group before releasing the session lock; nothing is saved and the exit code is 130. Failure handling covers HTTP errors, error bodies inside HTTP 200 responses, empty or truncated answers, CLI failures, missing keys, and session errors. The script performs no retries or fallbacks, and reports backend context-overflow errors as-is.

## Notes

- Caching needs a long enough prompt (Gemini about 4K tokens). On OpenRouter, the script marks the end of the stable prefix before the new user message as a `cache_control` breakpoint so the second turn hits the cache; on `agy`, prompt caching is managed automatically within the `agy` conversation session.
- A very long first message can drown the system message on some models (seen with Gemini Flash); put key instructions in the user message too if that matters.
