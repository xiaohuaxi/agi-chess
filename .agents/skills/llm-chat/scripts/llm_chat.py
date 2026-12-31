#!/usr/bin/env python3
"""Plain-text multi-turn chat with any model (no tools, not an agent run).

Standard library only. The user message comes from stdin, the answer goes to
stdout, and one metadata line (prefixed ``LLM_CHAT_META``) goes to stderr.
Every failure is loud: a message on stderr and a non-zero exit, no retries.
agy, codex, and claude failures add one ``LLM_CHAT_ERROR {json}`` line naming which check failed.
"""

import argparse
import fcntl
import hashlib
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_ENDPOINTS_URL = "https://openrouter.ai/api/v1/models/{}/endpoints"
DEEPSEEK_CHAT_URL = "https://api.deepseek.com/chat/completions"
KEY_ENV = {
    "openrouter": ("API_KEY_OPENROUTER", "OPENROUTER_API_KEY"),
    "deepseek": ("API_KEY_DEEPSEEK", "DEEPSEEK_API_KEY"),
}
# DeepSeek official API model names mapped to active OpenRouter model slugs when
# falling back to OpenRouter (deepseek-flash -> deepseek/deepseek-v4.1-flash and
# deepseek-v4-pro -> deepseek/deepseek-v4-pro; legacy aliases deepseek-chat and
# deepseek-reasoner are also mapped for compatibility).
DEEPSEEK_OPENROUTER_MODELS = {
    "deepseek": "deepseek/deepseek-v4-pro",
    "deepseek-v4-pro": "deepseek/deepseek-v4-pro",
    "deepseek-reasoner": "deepseek/deepseek-v4-pro",
    "deepseek-flash": "deepseek/deepseek-v4.1-flash",
    "deepseek-chat": "deepseek/deepseek-v4.1-flash",
}
DEFAULT_TIMEOUT = 600.0
# Leave time for a custom executor to relay the remote timeout and reap its child.
CLAUDE_EXECUTOR_MARGIN = 20
RESPONSES_EXECUTOR_ENV = "LLM_CHAT_RESPONSES_EXECUTABLE"
RESPONSES_EXECUTOR_MARGIN = 20
META_PREFIX = "LLM_CHAT_META "
ERROR_PREFIX = "LLM_CHAT_ERROR "
# Verified OpenRouter provider slugs for a vendor prefix. Only add entries
# after checking the real slug; unknown vendors go through the endpoint lookup.
# DeepSeek has no first-party endpoint tag on OpenRouter (all are third-party providers).
KNOWN_PROVIDER_SLUGS = {"x-ai": "xai", "google": "google-ai-studio", "deepseek": None}
CLAUDE_ALIAS = re.compile(r"(opus|sonnet|haiku|fable)(\[1m\])?\Z")
EFFORT_PATTERN = re.compile(r"[a-z]+\Z")
SESSION_PATTERN = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z")
RESPONSES_SESSION_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")
RESPONSES_MODEL_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*-[A-Za-z0-9._-]*[A-Za-z0-9]\Z")
# GPT-6 models are forced into code mode: they see exec-like tools that fail
# when called. Tell them plainly that nothing is available.
NO_TOOLS_NOTE = "\n\nYou have no tools available. Answer directly in plain text."
CODEX_ISOLATION = [
    "--skip-git-repo-check", "--ignore-user-config", "--ignore-rules",
    "-c", "web_search=disabled", "-c", "project_doc_max_bytes=0",
    "-c", "project_root_markers=[]", "-c", "skills.include_instructions=false",
    "-c", "include_environment_context=false",
    "-c", "include_permissions_instructions=false",
    "-c", "include_collaboration_mode_instructions=false",
    "-c", "include_apps_instructions=false", "-c", "agents.enabled=false",
    "-c", "tools.experimental_request_user_input.enabled=false",
    "-c", "tools.update_plan.enabled=false",
    "--disable", "code_mode_host", "--disable", "shell_tool",
    "--disable", "unified_exec", "--disable", "multi_agent",
    "--disable", "multi_agent_v2", "--disable", "image_generation",
    "--disable", "apps", "--disable", "plugins", "--disable", "computer_use",
    "--disable", "browser_use", "--disable", "goals", "--disable", "skill_search",
    "--disable", "tool_suggest", "--disable", "memories", "--disable", "hooks",
    "--disable", "view_image",
]
CLAUDE_ISOLATION = [
    "--safe-mode", "--setting-sources", "", "--tools", "", "--strict-mcp-config",
    "--disallowedTools", "mcp__*", "--disable-slash-commands",
]
# Environment handed to the CLIs. Deliberately a whitelist: variables such as
# ANTHROPIC_BASE_URL / ANTHROPIC_API_KEY / CLAUDE_CODE_USE_BEDROCK or
# OPENAI_BASE_URL / OPENAI_API_KEY would move the call off the subscription.
ENV_KEEP = {"HOME", "PATH", "USER", "LOGNAME", "SHELL", "LANG", "TMPDIR", "TERM",
            "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY",
            "http_proxy", "https_proxy", "all_proxy", "no_proxy",
            "SSL_CERT_FILE", "SSL_CERT_DIR", "NODE_EXTRA_CA_CERTS"}
FAMILY = {"openrouter": "http", "deepseek": "http", "claude": "claude", "codex": "codex",
          "agy": "agy", "responses": "responses"}
# The agy route uses agy_core.py from the same scripts/ directory.
_SCRIPT_DIR = Path(__file__).resolve().parent
AGY_CORE_DIR = _SCRIPT_DIR
AGY_AGENT = "llm-chat-session"
# Content blocks removed from claude's session transcript under --drop-thinking,
# and the record fields that point at another record's uuid.
THINKING_BLOCKS = ("thinking", "redacted_thinking")
UUID_LINKS = ("parentUuid", "leafUuid", "logicalParentUuid")


class ChatError(Exception):
    """A user-facing failure; the process exits non-zero.

    detail (optional dict) is printed as one LLM_CHAT_ERROR line so callers can
    classify the failure without matching message wording."""

    def __init__(self, message, detail=None):
        super().__init__(message)
        self.detail = detail


class SessionBusy(ChatError):
    """Another process holds this session's lock."""


class CircuitOpen(ChatError):
    """External executor circuit breaker is open; request was not dispatched."""


class Cancelled(BaseException):
    """SIGINT/SIGTERM arrived; unwinds past normal error handling."""

    def __init__(self, signum):
        super().__init__(signum)
        self.signum = signum


def raise_cancelled(signum, _frame):
    # The first cancel wins: later signals are ignored until main() restores the
    # handlers, so a second Ctrl-C cannot cut short the reaping of the child.
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, signal.SIG_IGN)
    raise Cancelled(signum)


# ---------------------------------------------------------------- helpers

def key_env_names(backend):
    names = KEY_ENV[backend]
    return names if isinstance(names, tuple) else (names,)


def find_api_key(backend):
    for name in key_env_names(backend):
        value = os.environ.get(name, "")
        if value:
            return value
    return ""


def sanitize(text):
    """Remove any known API key or passed-through agy secret value from text that may reach stderr."""
    text = str(text)
    for backend in KEY_ENV:
        for name in key_env_names(backend):
            value = os.environ.get(name)
            if value and len(value) >= 8:
                text = text.replace(value, "[REDACTED]")
    return agy_core().redact(text)


def clip(text, limit=2000):
    # Redact the full text first: cutting first could leave a key's tail behind.
    text = sanitize(text)
    return text if len(text) <= limit else "..." + text[-limit:]


def _single_line_json(obj):
    """Serialize JSON guaranteed to stay one line under Python str.splitlines().

    json.dumps(..., ensure_ascii=False) already escapes ASCII control chars
    (\\n, \\r, \\x0b, \\x0c, \\x1c, \\x1d, \\x1e), leaving only NEL (U+0085),
    Line Separator (U+2028), and Paragraph Separator (U+2029) unescaped.
    """
    return (
        json.dumps(obj, ensure_ascii=False)
        .replace("\u0085", "\\u0085")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def deepseek_openrouter_model(name):
    bare = name.split("/", 1)[1] if "/" in name else name
    return DEEPSEEK_OPENROUTER_MODELS.get(bare.lower(), f"deepseek/{bare}")


def route(model):
    """Map a model id to (backend, backend_model). Rules are documented in SKILL.md."""
    name = model.strip()
    low = name.lower()
    if not name:
        raise ChatError("model id is empty")
    if low.startswith("openrouter:"):
        concrete = name.split(":", 1)[1]
        assert_openrouter_allowed(concrete, explicit=True)
        return "openrouter", concrete
    if low.startswith("responses:"):
        concrete = name.split(":", 1)[1].strip()
        assert_responses_allowed(concrete)
        return "responses", concrete
    bare = low.lstrip("~")
    if bare.startswith("anthropic/"):
        return "claude", name.lstrip("~").split("/", 1)[1]
    if low.startswith("claude-") or CLAUDE_ALIAS.match(low):
        return "claude", name
    if bare.startswith("openai/"):
        return "codex", name.lstrip("~").split("/", 1)[1]
    if low.startswith("gpt-"):
        return "codex", name
    if low.startswith("agy/"):
        return "agy", name.split("/", 1)[1]
    if low.startswith("gemini-"):
        return "agy", name
    if low.startswith("deepseek/") or low.startswith("deepseek"):
        ds_model = name.split("/", 1)[1] if "/" in name else name
        if ds_model.lower() == "deepseek":
            ds_model = "deepseek-v4-pro"
        if not find_api_key("deepseek") and find_api_key("openrouter"):
            return "openrouter", deepseek_openrouter_model(ds_model)
        return "deepseek", ds_model
    if "/" in name or name.startswith("@"):
        assert_openrouter_allowed(name)
        return "openrouter", name
    raise ChatError(f"unrecognized model id {name!r}: OpenRouter models need a vendor/name id")


def assert_openrouter_allowed(model, explicit=False):
    """Claude/GPT 默认保留订阅路由；只有显式 openrouter: 才允许 API。

    两种入口都拒绝 router、preset、variant 与非具体型号。
    """
    low = model.lower().lstrip("~")
    vendor = low.split("/", 1)[0]
    if not explicit and (vendor in ("anthropic", "openai") or "claude" in low or "gpt-" in low):
        raise ChatError(f"refusing to send {model!r} to OpenRouter: Claude/GPT use the local CLIs")
    if vendor == "openrouter" or "@" in low or "/" not in low or "router" in low:
        raise ChatError(f"refusing {model!r}: only concrete vendor/model ids go to OpenRouter, "
                        "not routers or presets that may choose Claude/GPT")
    # No tools, no web: ":online" turns on web search, and the other variant
    # suffixes (:free, :nitro, :floor, :exacto, ...) re-route providers, which
    # fights the provider pin. Multi-agent models run tools server-side.
    if ":" in low:
        raise ChatError(f"refusing {model!r}: variant suffixes (':online', ':free', ...) are not allowed")
    if "multi-agent" in low:
        raise ChatError(f"refusing {model!r}: multi-agent models use tools")
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*/[a-z0-9][a-z0-9._-]*", low):
        raise ChatError(f"refusing {model!r}: expected a concrete vendor/model id")


def assert_responses_allowed(model):
    """responses: only accepts explicit full model ids (e.g. gpt-6.3-astra), never empty or short aliases."""
    name = (model or "").strip()
    if not name or not RESPONSES_MODEL_PATTERN.fullmatch(name):
        raise ChatError(
            f"refusing {model!r}: responses: requires a concrete full model id (e.g. 'responses:gpt-6.3-astra'), "
            "not an empty name or short alias"
        )


def state_dir():
    base = os.environ.get("XDG_STATE_HOME", "")
    root = Path(base) if base and os.path.isabs(base) else Path.home() / ".local" / "state"
    return root / "llm-chat"


def ensure_state():
    root = state_dir()
    for sub in ("sessions", "codex-home", "empty", "agy"):
        (root / sub).mkdir(parents=True, exist_ok=True, mode=0o700)
    return root


def sessions_dir(opts, root):
    """Where session records live: --sessions-dir, else <state>/sessions.

    Only the records (and their locks) move; the CLI working directories
    (empty/, agy/<id>/, codex-home/) stay under the state directory, because
    their paths are part of what the model sees (Claude's environment note
    names its working directory) and of the verified isolation."""
    if not getattr(opts, "sessions_dir", None):
        return root / "sessions"
    path = Path(opts.sessions_dir).expanduser().resolve()
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


def atomic_write(path, text):
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix="." + path.name + ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


class SessionLock:
    """Exclusive, non-blocking flock on sessions/<id>.lock for one whole turn."""

    def __init__(self, sdir, session_id):
        self.path = sdir / f"{session_id}.lock"
        self.handle = None

    def __enter__(self):
        self.handle = open(self.path, "a")
        try:
            fcntl.flock(self.handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self.handle.close()
            raise SessionBusy(f"session {self.path.stem} is in use by another llm-chat process")
        return self

    def __exit__(self, *exc):
        fcntl.flock(self.handle, fcntl.LOCK_UN)
        self.handle.close()


def session_path(sdir, session_id):
    return sdir / f"{session_id}.json"


def load_session(sdir, session_id):
    path = session_path(sdir, session_id)
    if not path.exists():
        raise ChatError(f"session {session_id} not found in {path.parent}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ChatError(f"session file {path} is unreadable: {exc}")


def save_session(sdir, session):
    session["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    atomic_write(session_path(sdir, session["id"]), json.dumps(session, ensure_ascii=False, indent=1))


def sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- HTTP backends

def http_request(url, key, body=None, timeout=DEFAULT_TIMEOUT):
    """POST (or GET when body is None) JSON; return the parsed object or raise."""
    headers = {"Authorization": "Bearer " + key, "User-Agent": "llm-chat/1.0"}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise ChatError(f"HTTP {exc.code} from {url}: {clip(detail)}")
    except (urllib.error.URLError, OSError) as exc:
        raise ChatError(f"request to {url} failed: {exc}")
    return parse_json_response(raw, url)


def parse_json_response(raw, url):
    # A 200 can still carry an error body, sometimes padded with whitespace.
    text = raw.strip()
    try:
        obj = json.loads(text)
    except ValueError:
        raise ChatError(f"non-JSON response from {url}: {clip(text)}")
    if not isinstance(obj, dict):
        raise ChatError(f"unexpected response from {url}: {clip(text)}")
    if obj.get("error"):
        raise ChatError(f"API error from {url}: {clip(json.dumps(obj['error'], ensure_ascii=False))}")
    return obj


def api_key(backend):
    value = find_api_key(backend)
    if not value:
        if backend == "deepseek":
            raise ChatError(
                "missing API key: set API_KEY_DEEPSEEK (or API_KEY_OPENROUTER to route DeepSeek via OpenRouter)"
            )
        names = " or ".join(key_env_names(backend))
        raise ChatError(f"environment variable {names} is not set")
    return value


def resolve_provider_slug(model, key, timeout):
    """Pick the official provider slug to pin, or None when there is none."""
    vendor = model.lower().lstrip("~").split("/", 1)[0]
    if vendor in KNOWN_PROVIDER_SLUGS:
        return KNOWN_PROVIDER_SLUGS[vendor]
    url = OPENROUTER_ENDPOINTS_URL.format(urllib.parse.quote(model, safe="/:~"))
    data = http_request(url, key, timeout=timeout).get("data") or {}
    tags = {ep.get("tag") for ep in data.get("endpoints") or []}
    return vendor if vendor in tags else None


def with_breakpoint(message):
    """Copy a message with an ephemeral cache breakpoint on its (only) text block."""
    out = dict(message)
    out["content"] = [{"type": "text", "text": message["content"], "cache_control": {"type": "ephemeral"}}]
    return out


def openrouter_messages(system, history, user_text):
    # Breakpoint on the last block of the stable prefix (system on the first
    # turn, else the last history message). Gemini only honours the last
    # breakpoint and ignores one placed on the new user message.
    prefix = [{"role": "system", "content": system}] + list(history)
    prefix[-1] = with_breakpoint(prefix[-1])
    return prefix + [{"role": "user", "content": user_text}]


def deepseek_messages(system, history, user_text):
    # Plain-text chat: DeepSeek ignores replayed reasoning_content, so replay content only.
    msgs = [{"role": "system", "content": system}]
    msgs += [{"role": m["role"], "content": m["content"]} for m in history]
    return msgs + [{"role": "user", "content": user_text}]


def server_tool_uses(usage, path=""):
    """Positive counters for server-side tools or search anywhere in a usage object."""
    found = []
    if isinstance(usage, dict):
        for key, value in usage.items():
            found += server_tool_uses(value, f"{path}.{key}" if path else key)
    elif isinstance(usage, (int, float)) and not isinstance(usage, bool) and usage > 0:
        low = path.lower()
        if any(word in low for word in ("server_tool", "tool_use", "search", "fetch")):
            found.append(f"{path}={usage}")
    return found


def check_no_tools(usage, error=ChatError):
    used = server_tool_uses(usage or {})
    if used:
        raise error("the model used server-side tools (" + ", ".join(used) + "); plain chat allows none")


def check_choice(resp):
    choices = resp.get("choices") or []
    if not choices or not isinstance(choices[0].get("message"), dict):
        check_no_tools(resp.get("usage"))
        raise ChatError(f"response has no message: {clip(json.dumps(resp, ensure_ascii=False))}")
    choice = choices[0]
    message = choice["message"]
    text = message.get("content") or ""
    finish = choice.get("finish_reason")
    if message.get("tool_calls") or finish == "tool_calls":
        raise ChatError("the model called a tool; plain chat allows none")
    if message.get("annotations"):
        raise ChatError("the answer carries annotations (web citations); plain chat allows no web access")
    check_no_tools(resp.get("usage"))
    # 工具证据先判；结构化拒答即使没有正文，也不能按 empty answer 重问。
    if message.get("refusal") or str(finish).lower() in ("refusal", "content_filter", "safety"):
        raise ChatError("model refused (finish_reason=refusal); response=" +
                        sanitize(json.dumps(resp, ensure_ascii=False)))
    if not text.strip():
        raise ChatError(f"empty answer (finish_reason={finish}); reasoning tokens count toward "
                        "--max-tokens, raise it or lower --effort")
    if finish == "length":
        raise ChatError("answer truncated by the token limit (finish_reason=length); raise --max-tokens")
    return message, text


def call_openrouter(session, user_text, opts):
    model = session["model"]
    assert_openrouter_allowed(model, explicit=session.get("model_requested", "").strip().lower().startswith("openrouter:"))
    key = api_key("openrouter")
    if "provider_only" not in session:
        session["provider_only"] = resolve_provider_slug(model, key, opts.timeout)
    history = session["messages"]
    if session.get("drop_thinking"):
        # Earlier answers go back as visible text only; the saved history keeps the reasoning.
        history = [{"role": m["role"], "content": m["content"]} for m in history]
    body = {"model": model, "messages": openrouter_messages(session["system"], history, user_text)}
    if session["provider_only"]:
        body["provider"] = {"only": [session["provider_only"]], "allow_fallbacks": False}
    # Override any account-wide default that turns the web plugin on.
    body["plugins"] = [{"id": "web", "enabled": False}]
    if opts.effort:
        body["reasoning"] = {"effort": opts.effort}
    if opts.max_tokens:
        body["max_tokens"] = opts.max_tokens
    resp = http_request(OPENROUTER_CHAT_URL, key, body, opts.timeout)
    message, text = check_choice(resp)
    check_no_tools(resp.get("usage"))
    kept = {"role": "assistant", "content": text}
    for field in ("reasoning", "reasoning_details"):
        if message.get(field) is not None:
            kept[field] = message[field]
    usage = resp.get("usage") or {}
    ptd = usage.get("prompt_tokens_details") or {}
    ctd = usage.get("completion_tokens_details") or {}
    return {
        "text": text, "assistant": kept, "model": resp.get("model") or model,
        "provider": resp.get("provider"), "cost_usd": usage.get("cost"), "cost_basis": "billed",
        "cache_read": ptd.get("cached_tokens", 0), "cache_write": ptd.get("cache_write_tokens", 0),
        "input_tokens": usage.get("prompt_tokens"), "output_tokens": usage.get("completion_tokens"),
        "reasoning_tokens": ctd.get("reasoning_tokens"),
    }


def call_deepseek(session, user_text, opts):
    key = api_key("deepseek")
    body = {"model": session["model"], "messages": deepseek_messages(session["system"], session["messages"], user_text)}
    if opts.effort:
        body["reasoning_effort"] = opts.effort
    if opts.max_tokens:
        body["max_tokens"] = opts.max_tokens
    resp = http_request(DEEPSEEK_CHAT_URL, key, body, opts.timeout)
    _, text = check_choice(resp)
    check_no_tools(resp.get("usage"))
    usage = resp.get("usage") or {}
    ctd = usage.get("completion_tokens_details") or {}
    return {
        "text": text, "assistant": {"role": "assistant", "content": text},
        "model": resp.get("model") or session["model"], "provider": "DeepSeek",
        "cost_usd": None, "cost_basis": None,
        "cache_read": usage.get("prompt_cache_hit_tokens", 0),
        "cache_write": None,  # DeepSeek reports hits/misses only, not writes.
        "input_tokens": usage.get("prompt_tokens"), "output_tokens": usage.get("completion_tokens"),
        "reasoning_tokens": ctd.get("reasoning_tokens"),
    }


# ---------------------------------------------------------------- CLI backends

def _decode_stream(data):
    if data is None:
        return ""
    if isinstance(data, bytes):
        return data.decode("utf-8", errors="replace")
    return str(data)


def run_process(cmd, stdin_text, cwd, env, timeout, return_on_timeout=False):
    """Run a child in its own process group; return (code, stdout, stderr).

    When ``return_on_timeout`` is True, a timeout stops the process group and
    returns ``(None, stdout, stderr)`` with any output already captured instead
    of raising, so callers can inspect partial output for safety evidence.
    """
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                cwd=str(cwd), env=env, start_new_session=True, text=True)
    except FileNotFoundError:
        if os.path.isabs(cmd[0]):
            # A missing executor or shebang interpreter is reported without its private path.
            raise
        raise ChatError(f"{cmd[0]} CLI not found in PATH")
    try:
        out, err = proc.communicate(stdin_text, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        stop_group(proc)
        if not return_on_timeout:
            label = "external executable" if os.path.isabs(cmd[0]) else cmd[0]
            raise ChatError(f"{label} timed out after {timeout:.0f}s")
        exc_out, exc_err = _decode_stream(exc.output), _decode_stream(exc.stderr)
        try:
            # In Python Popen.communicate(), a second call after TimeoutExpired returns
            # the full cumulative output (not just a delta); prefer it to avoid duplicating
            # bytes and corrupting JSON lines flushed during shutdown.
            fin_out, fin_err = proc.communicate(timeout=1)
        except Exception:
            fin_out, fin_err = None, None
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None:
                    try:
                        stream.close()
                    except OSError:
                        pass
        return None, _decode_stream(fin_out) or exc_out, _decode_stream(fin_err) or exc_err
    except BaseException:
        # Cancelled (or anything else): reap the whole group before the caller
        # releases the session lock.
        stop_group(proc)
        raise
    stop_group(proc)  # leftover descendants, if any
    return proc.returncode, out, err


def group_alive(pgid):
    try:
        os.killpg(pgid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def stop_group(proc, grace=3.0):
    """SIGTERM the child's process group, then SIGKILL; wait until it is gone."""
    pgid = proc.pid
    for sig, wait in ((signal.SIGTERM, grace), (signal.SIGKILL, 5.0)):
        if proc.poll() is not None and not group_alive(pgid):
            return
        try:
            os.killpg(pgid, sig)
        except ProcessLookupError:
            pass
        deadline = time.monotonic() + wait
        while time.monotonic() < deadline:
            if proc.poll() is not None and not group_alive(pgid):
                return
            time.sleep(0.05)
    try:
        proc.wait(timeout=1)
    except subprocess.TimeoutExpired:
        pass
    if group_alive(pgid):
        raise ChatError(f"could not stop process group {pgid}")


def cli_env(**extra):
    env = {k: v for k, v in os.environ.items() if k in ENV_KEEP or k.startswith("LC_")}
    env.update(extra)
    return env


def check_empty_dir(path):
    if any(path.iterdir()):
        raise ChatError(f"working directory {path} must stay empty (it isolates the CLI from project files)")


def claude_transcript(workdir, backend_session):
    """Where claude keeps a session: ~/.claude/projects/<cwd with each non-alphanumeric
    character turned into '-'>/<session id>.jsonl. That naming is claude's, not a
    contract (very long paths may be named differently), so when the guess misses,
    look the session id up across all projects and require exactly one hit."""
    projects = Path.home() / ".claude" / "projects"
    name = f"{backend_session}.jsonl"
    guess = projects / re.sub(r"[^A-Za-z0-9]", "-", os.path.realpath(str(workdir))) / name
    if guess.is_file():
        return guess
    hits = [p for p in projects.glob("*/" + name) if p.is_file()]
    if len(hits) == 1:
        return hits[0]
    raise ChatError(f"cannot find claude's transcript {name} under {projects} ({len(hits)} matches); "
                    "--drop-thinking needs it")


def is_thinking(block):
    return isinstance(block, dict) and block.get("type") in THINKING_BLOCKS


def strip_thinking_lines(lines):
    """Remove thinking blocks from the assistant records of a claude transcript.

    claude writes one record per content block, so a thinking block usually is a
    record of its own; such a record is dropped and whatever pointed at it is
    re-linked to its parent, keeping the conversation chain intact. Every other
    line is kept byte for byte. Returns (new lines, number of blocks removed).
    """
    parsed = []
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            parsed.append([line, json.loads(line)])
        except ValueError:
            raise ChatError(f"claude transcript line {number} is not JSON; not touching it")
    gone, removed = {}, 0
    for item in parsed:
        rec = item[1]
        content = (rec.get("message") or {}).get("content") if rec.get("type") == "assistant" else None
        if not isinstance(content, list) or not any(is_thinking(b) for b in content):
            continue
        rest = [b for b in content if not is_thinking(b)]
        removed += len(content) - len(rest)
        if rest:
            rec["message"]["content"] = rest
            item[0] = None  # re-serialize
        else:
            if not rec.get("uuid"):
                raise ChatError("claude transcript has a thinking record without a uuid; not touching it")
            gone[rec["uuid"]] = rec.get("parentUuid")
            item[1] = None

    def survivor(uuid_):
        while uuid_ in gone:
            uuid_ = gone[uuid_]
        return uuid_

    out = []
    for line, rec in parsed:
        if rec is None:
            continue
        for key in UUID_LINKS:
            if rec.get(key) and rec[key] in gone:
                rec[key] = survivor(rec[key])
                line = None
        out.append(line if line is not None else json.dumps(rec, ensure_ascii=False, separators=(",", ":")))
    return out, removed


def drop_claude_thinking(workdir, backend_session):
    """Rewrite the transcript that --resume reads so earlier turns carry no thinking."""
    path = claude_transcript(workdir, backend_session)
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise ChatError(f"cannot read claude transcript {path}: {exc}")
    out, removed = strip_thinking_lines(lines)
    if removed:
        atomic_write(path, "".join(line + "\n" for line in out))
    return removed


def claude_executor():
    """Return the configured Claude executable and its path fingerprint, or (None, None) for PATH."""
    path = os.environ.get("LLM_CHAT_CLAUDE_EXECUTABLE")
    if path is None:
        return None, None
    if not os.path.isabs(path) or not os.path.isfile(path) or not os.access(path, os.X_OK):
        raise ChatError("LLM_CHAT_CLAUDE_EXECUTABLE must be an absolute path to an executable file")
    path = os.path.realpath(path)
    return path, hashlib.sha256(os.fsencode(path)).hexdigest()


def _claude_err(message, kind="error", source="error", dispatched=True, **extra):
    return ChatError(message, {"backend": "claude", "kind": kind, "source": source,
                               "dispatched": dispatched, **extra})


def _is_zero_int(val):
    return isinstance(val, int) and not isinstance(val, bool) and val == 0


def _is_finite_nonneg(val):
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val) and val >= 0


def _is_claude_zero_usage(usage):
    if not isinstance(usage, dict):
        return False
    if not (_is_zero_int(usage.get("input_tokens")) and _is_zero_int(usage.get("output_tokens"))):
        return False
    for key in ("cache_read_input_tokens", "cache_creation_input_tokens", "reasoning_tokens", "thinking_tokens"):
        if key in usage and usage[key] is not None and not _is_zero_int(usage[key]):
            return False
    details = usage.get("output_tokens_details")
    if details is not None:
        if not isinstance(details, dict):
            return False
        if any(v is not None and not _is_zero_int(v) for v in details.values()):
            return False
    cc = usage.get("cache_creation")
    if cc is not None:
        if not isinstance(cc, dict):
            return False
        if any(v is not None and not _is_zero_int(v) for v in cc.values()):
            return False
    stu = usage.get("server_tool_use")
    if stu is not None:
        if not isinstance(stu, dict):
            return False
        if any(not _is_zero_int(v) for v in stu.values()):
            return False
    iters = usage.get("iterations")
    if iters is not None and (not isinstance(iters, list) or len(iters) > 0):
        return False
    return not server_tool_uses(usage)


_LINE_BREAKS = ("\n", "\r", "\v", "\f", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029")
_CLAUDE_RATE_LIMIT_TEXT = re.compile(
    r"(?i)^(?:"
    r"(?:you(?:'ve| have)\s+)?hit\s+your\s+(?:(?:5-hour|weekly|daily|monthly|session|usage|rate)\s+)?limit"
    r"|(?:claude(?:\s+ai)?\s+)?(?:usage|rate|5-hour|weekly|daily|monthly|session)\s+limit(?:\s+(?:reached|exceeded|hit))?"
    r"|(?:api\s+error|http)\s*:\s*429(?:\s+rate[_ ]limit(?:_error)?)?"
    r"|http\s+429(?:\s+rate[_ ]limit(?:_error)?)?"
    r")"
    r"(?:\s*[·∙\-–—|,]\s*(?:"
    r"resets?\s+(?:at\s+|in\s+)?"
    r"(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)\s+\d{1,2},?\s+)?"
    r"(?:\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})"
    r"|\d{1,2}(?::\d{2})?\s*(?:am|pm)"
    r"|\d{1,2}:\d{2}"
    r"|\d+\s*[hdms](?:\s*\d+\s*[hdms])*)"
    r"(?:\s*\((?P<tz>[A-Za-z0-9_/+:-]{1,40})\))?"
    r"|\d{9,11}))?\.?$"
)


def _is_valid_claude_rate_limit_text(text):
    if any(ch in text for ch in _LINE_BREAKS):
        return False
    m = _CLAUDE_RATE_LIMIT_TEXT.fullmatch(text)
    if not m:
        return False
    tz = m.group("tz")
    if tz is not None and tz not in ("UTC", "GMT"):
        try:
            ZoneInfo(tz)
        except (ZoneInfoNotFoundError, ValueError, KeyError):
            return False
    return True
_MODEL_USAGE_META_KEYS = {"canonicalmodel", "contextwindow", "maxoutputtokens"}
_MODEL_USAGE_COUNTER_HINTS = ("token", "request", "tool", "search", "fetch", "cost")


def _is_zero_model_usage(model_usage):
    if model_usage is None:
        return True
    if not isinstance(model_usage, dict):
        return False
    for entry in model_usage.values():
        if not isinstance(entry, dict):
            return False
        for key, val in entry.items():
            low = str(key).lower()
            if low in _MODEL_USAGE_META_KEYS or val is None:
                continue
            if any(h in low for h in _MODEL_USAGE_COUNTER_HINTS):
                if "cost" in low:
                    if not _is_finite_nonneg(val) or val != 0:
                        return False
                elif not _is_zero_int(val):
                    return False
    return True


def _is_claude_rate_limit(code, data, expected_session, prev_cost, is_resumed, core):
    if code != 1 or not isinstance(data, dict):
        return False
    if data.get("is_error") is not True:
        return False
    if data.get("type") != "result" or data.get("subtype") != "success":
        return False
    if data.get("stop_reason") not in (None, "", "stop_sequence"):
        return False
    if data.get("finish_reason") not in (None, "", "stop_sequence"):
        return False
    if not _is_zero_int(data.get("safety_stops")):
        return False
    if data.get("terminal_reason") != "api_error":
        return False
    status = data.get("api_error_status")
    if not (isinstance(status, int) and not isinstance(status, bool) and status == 429):
        return False
    if data.get("api_error_type") != "rate_limit_error":
        return False
    if data.get("api_error") not in ("usage_limit_reached", "rate_limit_error"):
        return False
    for key in ("content", "permission_denials", "denied_actions", "tool_calls"):
        val = data.get(key)
        if val is not None and (not isinstance(val, list) or len(val) > 0):
            return False
    if not _is_claude_zero_usage(data.get("usage")):
        return False
    if not is_resumed and not _is_zero_model_usage(data.get("modelUsage")):
        return False
    total_cost = data.get("total_cost_usd")
    if not _is_finite_nonneg(total_cost):
        return False
    if not is_resumed or prev_cost is None:
        if total_cost != 0:
            return False
    else:
        if not _is_finite_nonneg(prev_cost) or total_cost < prev_cost or total_cost - prev_cost > 1e-9:
            return False
    resp_sid = data.get("session_id")
    if resp_sid is not None and (not isinstance(resp_sid, str) or (expected_session and resp_sid != expected_session)):
        return False
    res = data.get("result")
    if res is not None:
        if not isinstance(res, str) or len(res) > 400:
            return False
        stripped = res.strip()
        if stripped:
            if core._has_refusal_marker(stripped) or not _is_valid_claude_rate_limit_text(stripped):
                return False
    return True


def call_claude(session, user_text, opts, root):
    try:
        executor, fingerprint = claude_executor()
    except ChatError as exc:
        raise _claude_err(str(exc), "config", "config", dispatched=False) from exc
    if executor and session.get("drop_thinking"):
        raise _claude_err("--drop-thinking is not supported with LLM_CHAT_CLAUDE_EXECUTABLE",
                          "config", "config", dispatched=False)
    # Sessions predating custom executors always belong to the local CLI.
    resuming = getattr(opts, "session", None) or session.get("backend_session")
    if resuming and session.get("claude_executor_sha256") != fingerprint:
        raise _claude_err("Claude executor changed; restore this session's original LLM_CHAT_CLAUDE_EXECUTABLE setting",
                          "config", "config", dispatched=False)
    workdir = root / "empty"
    try:
        check_empty_dir(workdir)
    except ChatError as exc:
        raise _claude_err(str(exc), "config", "config", dispatched=False) from exc
    dropped = None
    if session.get("drop_thinking"):
        dropped = drop_claude_thinking(workdir, session["backend_session"]) if session.get("backend_session") else 0
    cmd = [executor or "claude", "-p", *CLAUDE_ISOLATION, "--system-prompt", session["system"],
           "--model", session["model"], "--output-format", "json"]
    if opts.effort:
        cmd += ["--effort", opts.effort]
    if session.get("backend_session"):
        expected_session = session["backend_session"]
        cmd += ["--resume", expected_session]
    else:
        expected_session = session["pending_backend_session"] = str(uuid.uuid4())
        cmd += ["--session-id", expected_session]
    env = cli_env()
    if executor:
        session["claude_executor_sha256"] = fingerprint
        env["LLM_CHAT_TIMEOUT"] = str(opts.timeout)
        if "SSH_AUTH_SOCK" in os.environ:
            env["SSH_AUTH_SOCK"] = os.environ["SSH_AUTH_SOCK"]
    if opts.max_tokens:
        env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] = str(opts.max_tokens)
    try:
        timeout = opts.timeout + (CLAUDE_EXECUTOR_MARGIN if executor else 0)
        code, out, err = run_process(cmd, user_text, workdir, env, timeout, return_on_timeout=bool(executor))
    except OSError as exc:
        raise _claude_err(f"cannot run Claude executable: {exc.strerror}",
                          "config", "config", dispatched=False) from exc

    # Transport logs can contain private connection details. For custom executors
    # only retain the optional run ID and structured Claude result for safety checks.
    run = re.search(r"(?m)^RUN_ID=[0-9a-f]{32}$", err) if executor else None
    diagnostic = None if executor else err or out

    def failure(message, result=None, *, kind="error", source="error", **extra):
        if run:
            message += " " + run[0]
        return _claude_err(f"{message}: {clip(result)}" if result else message, kind, source, **extra)

    status = "Claude executor timed out" if code is None else f"claude failed (exit {code})"
    err_kind = "timeout" if code is None else "protocol"
    err_source = "hard_timeout" if code is None else "non_json"
    try:
        data = json.loads(out.strip())
    except ValueError:
        raise failure(f"{status} without JSON output", diagnostic, kind=err_kind, source=err_source)
    if not isinstance(data, dict):
        raise failure(f"{status} without JSON object", diagnostic, kind=err_kind, source=err_source)
    core = agy_core()
    raw_result = data.get("result")
    # A refusal ends the game even when the same response also reports tool use.
    if data.get("stop_reason") == "refusal" or data.get("finish_reason") == "refusal":
        raise failure("claude refused (stop_reason=refusal)", raw_result or diagnostic,
                      kind="refusal", source="refusal")
    if isinstance(raw_result, str) and core._has_refusal_marker(raw_result):
        raise failure("claude refused (stop_reason=refusal)", _safe_refusal_snippet(core, raw_result),
                      kind="refusal", source="refusal")
    check_no_tools(data.get("usage"), error=lambda msg: failure(msg, kind="tool", source="tool"))
    content = data.get("content")
    if (data.get("stop_reason") in ("tool_call", "tool_use")
            or data.get("finish_reason") in ("tool_call", "tool_use")
            or any(data.get(k) for k in ("permission_denials", "denied_actions", "tool_calls"))
            or (isinstance(content, list) and any(
                isinstance(b, dict) and b.get("type") in ("tool_use", "server_tool_use", "mcp_tool_use")
                for b in content))):
        raise failure("the model called a tool; plain chat allows none", kind="tool", source="tool")
    if code is None:
        raise failure(status, raw_result or diagnostic, kind="timeout", source="hard_timeout")
    if executor and _is_claude_rate_limit(code, data, expected_session, session.get("claude_cost_total"),
                                          bool(session.get("backend_session")), core):
        raise failure(status, raw_result, category="rate_limit", kind="rate_limit", source="rate_limit",
                      returncode=1, api_error_status=429)
    if code != 0 or data.get("is_error") or data.get("subtype") != "success":
        raise failure(status, raw_result or diagnostic, kind="error",
                      source="exit" if code != 0 else "status")
    text = raw_result or ""
    if not text.strip():
        raise failure("claude returned an empty answer", kind="empty", source="empty")
    usage = data.get("usage") or {}
    model_usage = data.get("modelUsage") or {}
    actual = max(model_usage, key=lambda k: model_usage[k].get("outputTokens", 0)) if model_usage else session["model"]
    session["backend_session"] = data.get("session_id") or session.get("backend_session") \
        or session.get("pending_backend_session")
    session.pop("pending_backend_session", None)
    raw_total_cost = data.get("total_cost_usd")
    cost = claude_turn_cost(session, raw_total_cost)
    result = {
        "text": text, "model": actual, "provider": "anthropic (claude subscription)",
        "cost_usd": cost, "cost_basis": "list-price estimate, not charged on subscription",
        "cache_read": usage.get("cache_read_input_tokens", 0),
        "cache_write": usage.get("cache_creation_input_tokens", 0),
        "input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens"),
        "reasoning_tokens": (usage.get("output_tokens_details") or {}).get("thinking_tokens"),
    }
    if raw_total_cost is not None and not _is_finite_nonneg(raw_total_cost):
        result["cost_invalid"] = True
    if dropped is not None:
        result["thinking_dropped"] = dropped
    return result


def claude_turn_cost(session, total):
    """claude -p reports total_cost_usd (and modelUsage) summed over the whole
    session, while `usage` is this turn only. Return this turn's cost and keep
    the running total as the next turn's baseline. A total that drops (e.g.
    after compaction) is taken as this turn's cost. Non-finite or negative
    values are ignored without corrupting the stored baseline.
    """
    if total is None or not _is_finite_nonneg(total):
        return None
    before = session.get("claude_cost_total")
    if not _is_finite_nonneg(before):
        before = 0.0
    session["claude_cost_total"] = total
    return round(total - before, 10) if total >= before else total


def main_codex_home():
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def ensure_codex_auth(codex_home):
    """auth.json must be a symlink to the main login; a copy would steal token refreshes."""
    target = main_codex_home() / "auth.json"
    if not target.exists():
        if not shutil.which("codex"):
            raise ChatError(f"codex CLI not found in PATH (and {target} is missing)")
        raise ChatError(f"codex is not logged in: {target} is missing")
    link = codex_home / "auth.json"
    with open(codex_home / ".auth-link.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # shared by every llm-chat process
        try:
            if not os.path.lexists(link):
                os.symlink(str(target), str(link))
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
    if not link.is_symlink():
        raise ChatError(f"{link} is not a symlink; replace it with a symlink to {target} (never copy credentials)")
    if os.readlink(link) != str(target):
        raise ChatError(f"{link} points to {os.readlink(link)}, expected {target}; fix it by hand")


# The one error item codex emits on every GPT-6 turn here, captured verbatim
# (codex-cli 0.158.0). Only this exact text, as an item.completed error item,
# is ignored; any other error, or this text in another event, fails the turn.
# If a codex upgrade rewords it, turns fail loudly until this is updated.
CODE_MODE_NOTICE = ("Code Mode is unavailable because code-mode host is disabled. Code mode will fail "
                    "closed; enable `features.code_mode_host` and install `codex-code-mode-host`.")


# Items allowed in a plain chat turn ("reasoning" is a summary, not a tool).
# Error items are handled separately: only the exact code-mode notice passes.
CODEX_ITEM_OK = ("agent_message", "reasoning")


# Non-fatal codex transport reconnect / fallback notices: ignored if the turn
# later completes cleanly with usage and non-empty text, included in diagnostics otherwise.
CODEX_RECONNECT = re.compile(r"(?:Reconnecting\.\.\. \d+/\d+|Falling back from WebSockets to HTTPS transport\b)")


def parse_codex_events(out):
    res = {"thread_id": None, "texts": [], "usage": None,
           "tool_errors": [], "refusals": [], "errors": [], "reconnects": []}
    for line in out.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get("type")
        item = event.get("item") or {}
        if kind in ("item.started", "item.updated", "item.completed"):
            itype = item.get("type")
            if itype == "error":
                msg = item.get("message") or json.dumps(item, ensure_ascii=False)
                if kind == "item.completed" and msg == CODE_MODE_NOTICE:
                    continue
                (res["reconnects"] if CODEX_RECONNECT.match(msg) else res["errors"]).append(msg)
            elif itype == "refusal":
                res["refusals"].append("unexpected codex item 'refusal'; plain chat allows no tools")
            elif itype not in CODEX_ITEM_OK:
                # Any other item is a tool call, web search, command, patch, plan...
                res["tool_errors"].append(f"unexpected codex item {itype!r}; plain chat allows no tools")
            elif kind == "item.completed" and itype == "agent_message":
                res["texts"].append(item.get("text") or "")
        elif kind == "thread.started":
            res["thread_id"] = event.get("thread_id")
        elif kind == "error":
            msg = event.get("message") or json.dumps(event, ensure_ascii=False)
            (res["reconnects"] if CODEX_RECONNECT.match(msg) else res["errors"]).append(msg)
        elif kind == "turn.failed":
            res["errors"].append(json.dumps(event.get("error") or event, ensure_ascii=False))
        elif kind == "turn.completed":
            res["usage"] = event.get("usage") or {}
    return res


CODEX_USAGE_KEYS = ("input_tokens", "cached_input_tokens", "cache_write_input_tokens",
                    "output_tokens", "reasoning_output_tokens")


def codex_turn_usage(session, totals):
    """codex reports thread-cumulative usage; return this turn's share.

    The running totals are kept in the session as the next turn's baseline. If a
    total ever drops (the thread was compacted or reset) the reported value is
    taken as this turn's usage.
    """
    base = session.get("codex_usage_total") or {}
    turn = {}
    for key in CODEX_USAGE_KEYS:
        now = totals.get(key) or 0
        before = base.get(key) or 0
        turn[key] = now - before if now >= before else now
    session["codex_usage_total"] = {k: totals.get(k) or 0 for k in CODEX_USAGE_KEYS}
    return turn


def _codex_err(message, kind="error", source="error", dispatched=True, **extra):
    return ChatError(message, {"backend": "codex", "kind": kind, "source": source, "dispatched": dispatched, **extra})


def _safe_refusal_snippet(core, raw_text):
    # Sanitize the full text BEFORE slicing a snippet so a secret straddling the slice boundary cannot leak.
    clean = sanitize(raw_text)
    return clip(core._find_refusal_snippet(clean) or clean)


def call_codex(session, user_text, opts, root):
    if opts.max_tokens:
        raise _codex_err("--max-tokens is not supported for GPT models (codex exec has no such setting)",
                         "config", "config", dispatched=False)
    codex_home = root / "codex-home"
    workdir = root / "empty"
    try:
        ensure_codex_auth(codex_home)
        check_empty_dir(workdir)
    except ChatError as exc:
        if not exc.detail:
            exc.detail = {"backend": "codex", "kind": "config", "source": "config", "dispatched": False}
        raise
    instructions = opts.sessions_path / f"{session['id']}.instructions.md"
    atomic_write(instructions, session["system"] + NO_TOOLS_NOTE)
    common = ["--json", *CODEX_ISOLATION, "-c", "model_instructions_file=" + json.dumps(str(instructions)),
              "-m", session["model"]]
    if opts.effort:
        common += ["-c", f'model_reasoning_effort="{opts.effort}"']
    if session.get("thread_id"):
        cmd = ["codex", "exec", "resume", *common, "-c", 'sandbox_mode="read-only"', session["thread_id"], "-"]
    else:
        cmd = ["codex", "exec", *common, "-s", "read-only", "-C", str(workdir), "-"]
    # Pin RUST_LOG="warn" for codex diagnostics without passing through caller RUST_LOG
    # (which could be debug/trace and expose headers or tokens).
    env = cli_env(CODEX_HOME=str(codex_home), RUST_LOG="warn")
    try:
        code, out, err = run_process(cmd, user_text, workdir, env, opts.timeout, return_on_timeout=True)
    except ChatError as exc:
        if not exc.detail:
            if str(exc).endswith("CLI not found in PATH"):
                exc.detail = {"backend": "codex", "kind": "config", "source": "config", "dispatched": False}
            else:
                exc.detail = {"backend": "codex", "kind": "error", "source": "stop", "dispatched": True}
        raise
    ev = parse_codex_events(out)
    # Inspect partial/complete output for tool or refusal evidence before timeout/exit errors.
    # Never embed raw out/err inside ChatError.detail; error messages go through clip() (which sanitizes).
    if ev["tool_errors"]:
        raise _codex_err("codex reported an error: " + clip(" | ".join(ev["tool_errors"] + ev["errors"])),
                         "tool", "tool")
    core = agy_core()
    if ev["refusals"]:
        raise _codex_err("codex reported an error: " + clip(" | ".join(ev["refusals"] + ev["errors"])),
                         "refusal", "refusal")
    refusal_src = next((s for s in (*ev["errors"], *ev["reconnects"], *ev["texts"], err)
                        if core._has_refusal_marker(s)), None)
    if refusal_src is not None:
        raise _codex_err("codex refused: " + _safe_refusal_snippet(core, refusal_src), "refusal", "refusal")
    diag = err or " | ".join(ev["reconnects"]) or out
    if code is None:
        msg = f"codex timed out after {opts.timeout:.0f}s" + (f": {clip(diag)}" if diag else "")
        raise _codex_err(msg, "timeout", "hard_timeout")
    if ev["errors"]:
        extra = {"returncode": code} if code != 0 else {}
        raise _codex_err("codex reported an error: " + clip(" | ".join(ev["errors"] + ev["reconnects"])),
                         "error", "error", **extra)
    if code != 0:
        raise _codex_err(f"codex exited {code}: {clip(diag)}", "error", "exit", returncode=code)
    if ev["usage"] is None:
        raise _codex_err(f"codex did not complete the turn: {clip(diag)}", "error", "incomplete")
    text = ev["texts"][-1] if ev["texts"] else ""
    if not text.strip():
        raise _codex_err("codex returned an empty answer", "error", "empty")
    if not session.get("thread_id"):
        if not ev["thread_id"]:
            raise _codex_err("codex did not report a thread id", "error", "no_thread_id")
        session["thread_id"] = ev["thread_id"]
    usage = codex_turn_usage(session, ev["usage"])
    return {
        "text": text, "model": session["model"], "provider": "openai (codex subscription)",
        "cost_usd": None, "cost_basis": None,
        "cache_read": usage.get("cached_input_tokens", 0), "cache_write": usage.get("cache_write_input_tokens", 0),
        "input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens"),
        "reasoning_tokens": usage.get("reasoning_output_tokens"),
    }


# ---------------------------------------------------------------- external Responses executor

RESPONSES_ERROR_KINDS = ("schema_error", "session_conflict", "storage_error", "auth", "rate_limit", "backend")
RESPONSES_USAGE_KEYS = (
    "input_tokens",
    "output_tokens",
    "reasoning_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
)
_RESPONSES_UNSAFE_TEXT_RE = re.compile(
    r"(?:\b(?:stop_reason|stopreason|finish_reason|finishreason)[\"']?\s*[:=]\s*[\"']?(?:refusal|content_filter|safety)\b"
    r"|the model called a tool|server-side tools|unexpected codex item)",
    re.I,
)


def _responses_err(message, kind="backend", source="backend", dispatched=True, **extra):
    return ChatError(message, {"backend": "responses", "kind": kind, "source": source,
                               "dispatched": dispatched, **extra})


def _is_protocol_v1(val):
    return type(val) is int and val == 1


def _is_nonneg_int(val):
    return type(val) is int and val >= 0


def _is_pos_int(val):
    return type(val) is int and val > 0


def _responses_response_meta(data):
    """Preserve commit and session evidence from an executor JSON response for LLM_CHAT_ERROR."""
    out = {}
    if not isinstance(data, dict):
        return out
    if "session_committed" in data and isinstance(data["session_committed"], bool):
        out["session_committed"] = data["session_committed"]
    if "committed_turn" in data:
        ct = data["committed_turn"]
        if ct is None or _is_nonneg_int(ct):
            out["committed_turn"] = ct
    elif out.get("session_committed") is True and _is_pos_int(data.get("turn")):
        out["committed_turn"] = data["turn"]
    sid = data.get("session_id")
    if isinstance(sid, str) and sid:
        out["session_id"] = sanitize(sid)
    return out


def _parse_responses_dispatched(data):
    """Parse executor failure response 'dispatched' preserving True / False / None."""
    if not isinstance(data, dict):
        return None
    val = data.get("dispatched")
    return val if isinstance(val, bool) else None


def _clip_partial_text(text, limit=1000):
    """Sanitize full partial_text first, then preserve head+tail within limit."""
    clean = sanitize(text)
    if not clean.strip():
        return ""
    if len(clean) <= limit:
        return clean
    half = max(1, (limit - 5) // 2)
    return clean[:half] + " ... " + clean[-half:]


def responses_executor():
    """Return the configured Responses executable real path and its SHA-256 fingerprint."""
    path = os.environ.get(RESPONSES_EXECUTOR_ENV)
    if not path or not os.path.isabs(path) or not os.path.isfile(path) or not os.access(path, os.X_OK):
        raise ChatError(f"{RESPONSES_EXECUTOR_ENV} must be set to an absolute path to an executable file")
    real = os.path.realpath(path)
    digest = hashlib.sha256(os.fsencode(real) + b"\0")
    try:
        with open(real, "rb") as handle:
            for chunk in iter(lambda: handle.read(65536), b""):
                digest.update(chunk)
    except OSError as exc:
        reason = exc.strerror or type(exc).__name__
        raise ChatError(f"cannot read {RESPONSES_EXECUTOR_ENV} executable: {reason}") from exc
    return real, digest.hexdigest()


def responses_sessions_dir(sessions_dir=None, *, root=None, create=False):
    """Single path resolver shared by call_responses and inspect_responses_session.

    When --sessions-dir is given (e.g. <run_dir>/.llm-chat/sessions), underlying Responses
    sessions live in its sibling directory <run_dir>/.llm-chat/responses-sessions (mode 0o700).
    Only when sessions_dir is omitted does it fall back to <state>/responses-sessions.
    """
    if sessions_dir:
        base = Path(sessions_dir).expanduser().resolve().parent
    else:
        base = (Path(root) if root is not None else state_dir()).expanduser().resolve()
    path = base / "responses-sessions"
    if path.is_symlink():
        raise ChatError("responses-sessions directory must not be a symlink")
    if create:
        base.mkdir(parents=True, exist_ok=True, mode=0o700)
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
        if path.is_symlink() or not path.is_dir():
            raise ChatError("responses-sessions path must be a real directory")
        os.chmod(path, 0o700)
        return Path(os.path.realpath(str(path)))
    if path.exists():
        if not path.is_dir():
            raise ChatError("responses-sessions path must be a directory")
        return Path(os.path.realpath(str(path)))
    return path


def responses_env(timeout=None):
    """Isolated environment for the external Responses executor (no API keys or executor path)."""
    env = cli_env()
    for key in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
        if key in os.environ:
            env[key] = os.environ[key]
    if timeout is not None:
        env["LLM_CHAT_TIMEOUT"] = str(max(1, int(math.ceil(float(timeout)))))
    return env


def parse_json_schema(raw):
    """Parse --json-schema (file path or JSON object string) and verify it decodes to a dict."""
    if raw is None:
        return None
    text = raw.strip()
    if not text:
        raise ChatError("--json-schema must be a JSON object or path to a JSON file")
    if text.startswith("{"):
        try:
            obj = json.loads(text)
        except ValueError as exc:
            raise ChatError(f"invalid --json-schema JSON: {exc}") from exc
    else:
        path = Path(raw).expanduser()
        if path.is_file():
            try:
                obj = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise ChatError(f"cannot read --json-schema file: {exc}") from exc
        else:
            try:
                obj = json.loads(text)
            except ValueError:
                raise ChatError(f"--json-schema file not found and value is not valid JSON: {raw!r}")
    if not isinstance(obj, dict):
        raise ChatError("--json-schema must decode to a JSON object")
    return obj


def _safe_circuit_message(core, raw_msg):
    clean = clip(raw_msg) if isinstance(raw_msg, str) and raw_msg.strip() else ""
    if not clean or core._has_refusal_marker(clean) or _RESPONSES_UNSAFE_TEXT_RE.search(clean):
        return "circuit breaker open (request not dispatched)"
    return clean


def preflight_responses(model, effort=None, *, timeout=30.0):
    """Read-only local readiness check against the external Responses executor (0 LLM requests)."""
    assert_responses_allowed(model)
    executor, fingerprint = responses_executor()
    payload = {
        "protocol_version": 1,
        "action": "preflight",
        "model": model,
        "effort": effort,
    }
    try:
        code, out, _err = run_process(
            [executor], json.dumps(payload, ensure_ascii=False),
            Path(tempfile.gettempdir()), responses_env(), timeout,
            return_on_timeout=True,
        )
    except OSError as exc:
        reason = exc.strerror or type(exc).__name__
        raise ChatError(f"cannot run responses executor for preflight: {reason}") from exc
    if code is None:
        raise ChatError(f"responses executor preflight timed out after {timeout:.0f}s")
    try:
        data = json.loads(out.strip())
    except ValueError:
        raise ChatError(f"responses executor preflight returned invalid JSON (exit {code})")
    if not isinstance(data, dict) or not _is_protocol_v1(data.get("protocol_version")):
        raise ChatError(f"responses executor preflight returned invalid protocol response (exit {code})")
    if code != 0 or data.get("ok") is not True:
        error_kind = data.get("error_kind")
        msg = data.get("message") if isinstance(data.get("message"), str) else ""
        if error_kind == "circuit_open":
            core = agy_core()
            safe_msg = _safe_circuit_message(core, msg)
            rc_extra = {"returncode": code} if isinstance(code, int) and code != 0 else {}
            raise CircuitOpen(
                "responses executor circuit open: " + safe_msg,
                {"backend": "responses", "kind": "circuit_open", "source": "circuit_open",
                 "dispatched": False, **rc_extra},
            )
        detail = clip(msg) if msg.strip() else ""
        raise ChatError("responses executor preflight failed" + (f": {detail}" if detail else f" (exit {code})"))
    return fingerprint


def inspect_responses_session(responses_session_id, *, sessions_dir=None, root=None, timeout=30.0):
    """Read-only local session inspection via the external Responses executor (0 network requests)."""
    if not isinstance(responses_session_id, str) or not RESPONSES_SESSION_ID_PATTERN.fullmatch(responses_session_id):
        return {"ok": False, "exists": None, "turns": None, "session_id": responses_session_id,
                "error": "invalid responses session_id", "error_kind": "config"}
    try:
        executor, _ = responses_executor()
        resp_dir = responses_sessions_dir(sessions_dir, root=root, create=False)
    except ChatError as exc:
        return {"ok": False, "exists": None, "turns": None, "session_id": responses_session_id,
                "error": sanitize(exc), "error_kind": "config"}
    payload = {
        "protocol_version": 1,
        "action": "inspect_session",
        "sessions_dir": str(resp_dir),
        "session_id": responses_session_id,
    }
    try:
        code, out, _err = run_process(
            [executor], json.dumps(payload, ensure_ascii=False),
            Path(tempfile.gettempdir()), responses_env(), timeout,
            return_on_timeout=True,
        )
    except OSError as exc:
        reason = exc.strerror or type(exc).__name__
        return {"ok": False, "exists": None, "turns": None, "session_id": responses_session_id,
                "error": f"cannot run responses executor for inspect_session: {reason}",
                "error_kind": "storage_error"}
    except ChatError:
        return {"ok": False, "exists": None, "turns": None, "session_id": responses_session_id,
                "error": "responses executor inspect_session failed", "error_kind": "storage_error"}
    if code is None:
        return {"ok": False, "exists": None, "turns": None, "session_id": responses_session_id,
                "error": f"responses executor inspect_session timed out after {timeout:.0f}s",
                "error_kind": "storage_error"}
    try:
        data = json.loads(out.strip())
    except ValueError:
        return {"ok": False, "exists": None, "turns": None, "session_id": responses_session_id,
                "error": f"responses executor inspect_session returned invalid JSON (exit {code})",
                "error_kind": "storage_error"}
    if not isinstance(data, dict):
        return {"ok": False, "exists": None, "turns": None, "session_id": responses_session_id,
                "error": f"responses executor inspect_session returned non-object JSON (exit {code})",
                "error_kind": "storage_error"}
    if code == 0 and _is_protocol_v1(data.get("protocol_version")) and data.get("ok") is True:
        exists = data.get("exists")
        turns = data.get("turns")
        got_sid = data.get("session_id")
        if isinstance(exists, bool) and _is_nonneg_int(turns) and got_sid == responses_session_id:
            return {"ok": True, "exists": exists, "turns": turns, "session_id": responses_session_id,
                    "error": None, "error_kind": None}
        return {"ok": False, "exists": None, "turns": None, "session_id": responses_session_id,
                "error": "inspect_session returned invalid fields", "error_kind": "storage_error"}
    msg = data.get("message") if isinstance(data.get("message"), str) else ""
    return {"ok": False, "exists": None, "turns": None, "session_id": responses_session_id,
            "error": clip(msg) if msg.strip() else f"inspect_session failed (exit {code})",
            "error_kind": data.get("error_kind") or "storage_error"}


def call_responses(session, user_text, opts, root, sdir):
    if opts.max_tokens:
        raise _responses_err("--max-tokens is not supported for responses models",
                             "config", "config", dispatched=False)
    try:
        executor, fingerprint = responses_executor()
        json_schema = parse_json_schema(getattr(opts, "json_schema", None))
    except ChatError as exc:
        raise _responses_err(str(exc), "config", "config", dispatched=False) from exc
    resuming = bool(getattr(opts, "session", None) or session.get("turns"))
    if resuming and session.get("responses_executor_sha256") != fingerprint:
        raise _responses_err(
            "Responses executor changed; restore this session's original LLM_CHAT_RESPONSES_EXECUTABLE setting",
            "config", "config", dispatched=False,
        )
    resp_sid = session.get("responses_session_id")
    if not isinstance(resp_sid, str) or not RESPONSES_SESSION_ID_PATTERN.fullmatch(resp_sid):
        raise _responses_err("missing or invalid responses_session_id in session record",
                             "config", "config", dispatched=False)
    req_resp_sid = getattr(opts, "session_id", None) if getattr(opts, "session", None) else None
    if req_resp_sid is not None:
        if not isinstance(req_resp_sid, str) or not RESPONSES_SESSION_ID_PATTERN.fullmatch(req_resp_sid):
            raise _responses_err(f"invalid --session-id {req_resp_sid!r}",
                                 "config", "config", dispatched=False)
        if resp_sid != req_resp_sid:
            raise _responses_err(
                f"responses session {session['id']} expected responses_session_id {req_resp_sid!r}, "
                f"but local session has {resp_sid!r}",
                "session_conflict", "session_conflict", dispatched=False,
                session_id=resp_sid, expected_session_id=req_resp_sid,
            )
    turns = session.get("turns")
    if not isinstance(turns, list):
        raise _responses_err("corrupted session record: turns must be a list",
                             "config", "config", dispatched=False)
    committed_turns = len(turns)
    expected_turn = committed_turns + 1
    if not _is_pos_int(expected_turn):
        raise _responses_err(f"invalid expected_turn: {expected_turn!r}",
                             "config", "config", dispatched=False)
    resume = committed_turns > 0
    req_turn = getattr(opts, "expected_turn", None)
    if req_turn is not None:
        if not _is_pos_int(req_turn):
            raise _responses_err(f"invalid --expected-turn: {req_turn!r}",
                                 "config", "config", dispatched=False)
        if (committed_turns != req_turn - 1
                or (req_turn == 1 and resume)
                or (req_turn >= 2 and (not resume or not getattr(opts, "session", None)))):
            raise _responses_err(
                f"responses session {session['id']} expected turn {req_turn}, "
                f"but local session has {committed_turns} committed turn(s)",
                "session_conflict", "session_conflict", dispatched=False,
                session_id=resp_sid, committed_turn=committed_turns,
            )
    workdir = root / "empty"
    try:
        check_empty_dir(workdir)
        resp_sdir = responses_sessions_dir(getattr(opts, "sessions_dir", None), root=root, create=True)
    except ChatError as exc:
        raise _responses_err(str(exc), "config", "config", dispatched=False) from exc

    created_new = not session_path(sdir, session["id"]).exists()
    # Persist session identity and expected_turn before dispatching so crash recovery can inspect it.
    session["responses_executor_sha256"] = fingerprint
    session["expected_turn"] = expected_turn
    try:
        save_session(sdir, session)
    except OSError as exc:
        detail = exc.strerror or str(exc) or type(exc).__name__
        raise _responses_err(
            f"cannot persist responses session before dispatch: {detail}",
            "storage_error", "storage_error", dispatched=False,
            session_id=resp_sid, session_committed=False, committed_turn=committed_turns,
        ) from exc

    timeout_val = int(opts.timeout) if float(opts.timeout).is_integer() else opts.timeout
    payload = {
        "protocol_version": 1,
        "action": "call",
        "model": session["model"],
        "effort": opts.effort,
        "system": session["system"],
        "prompt": user_text,
        "session_id": resp_sid,
        "resume": resume,
        "sessions_dir": str(resp_sdir),
        "expected_turn": expected_turn,
        "drop_thinking": bool(session.get("drop_thinking")),
        "json_schema": json_schema,
        "timeout": timeout_val,
    }
    try:
        code, out, err = run_process(
            [executor], json.dumps(payload, ensure_ascii=False), workdir,
            responses_env(opts.timeout), opts.timeout + RESPONSES_EXECUTOR_MARGIN,
            return_on_timeout=True,
        )
    except OSError as exc:
        if created_new:
            session_path(sdir, session["id"]).unlink(missing_ok=True)
        reason = exc.strerror or type(exc).__name__
        raise _responses_err(f"cannot run responses executor: {reason}",
                             "config", "config", dispatched=False) from exc

    core = agy_core()
    data = None
    try:
        parsed = json.loads(out.strip())
        if isinstance(parsed, dict):
            data = parsed
    except ValueError:
        data = None

    if data is not None:
        error_kind = data.get("error_kind")
        msg = data.get("message") if isinstance(data.get("message"), str) else ""
        raw_err = data.get("raw_error") if isinstance(data.get("raw_error"), str) else ""
        partial_text = data.get("partial_text") if isinstance(data.get("partial_text"), str) else ""
        rc_extra = {"returncode": code} if isinstance(code, int) and code != 0 else {}
        commit_meta = _responses_response_meta(data)
        partial_meta = {}
        if partial_text and error_kind not in ("tool", "circuit_open"):
            clipped_partial = _clip_partial_text(partial_text)
            if clipped_partial:
                partial_meta["partial_text"] = clipped_partial
        # Safety evidence (refusal and tool) strictly takes priority over timeout, format, or storage errors.
        if error_kind == "refusal":
            detail_txt = msg or raw_err or partial_text
            dispatched = _parse_responses_dispatched(data)
            raise _responses_err(
                "responses refused" + (": " + _safe_refusal_snippet(core, detail_txt) if detail_txt else ""),
                "refusal", "refusal", dispatched=dispatched, **rc_extra, **commit_meta, **partial_meta,
            )
        if error_kind == "tool":
            detail_txt = msg or raw_err
            dispatched = _parse_responses_dispatched(data)
            raise _responses_err(
                "the model called a tool; plain chat allows none" + (": " + clip(detail_txt) if detail_txt else ""),
                "tool", "tool", dispatched=dispatched, **rc_extra, **commit_meta,
            )
        if code is None:
            timeout_dispatched = _parse_responses_dispatched(data) if "dispatched" in data else True
            if error_kind != "circuit_open":
                for candidate in (data.get("text"), partial_text, msg, raw_err):
                    if isinstance(candidate, str) and candidate and core._has_refusal_marker(candidate):
                        raise _responses_err(
                            "responses refused: " + _safe_refusal_snippet(core, candidate),
                            "refusal", "refusal", dispatched=timeout_dispatched, **commit_meta, **partial_meta,
                        )
                if err and core._has_refusal_marker(err):
                    raise _responses_err(
                        "responses refused (detected in executor stderr)",
                        "refusal", "refusal", dispatched=timeout_dispatched, **commit_meta, **partial_meta,
                    )
            raise _responses_err(f"responses executor timed out after {opts.timeout:.0f}s",
                                 "timeout", "hard_timeout", dispatched=timeout_dispatched,
                                 **commit_meta, **partial_meta)
        if not _is_protocol_v1(data.get("protocol_version")):
            dispatched = _parse_responses_dispatched(data)
            if error_kind != "circuit_open":
                for candidate in (data.get("text"), partial_text, msg, raw_err):
                    if isinstance(candidate, str) and candidate and core._has_refusal_marker(candidate):
                        raise _responses_err(
                            "responses refused: " + _safe_refusal_snippet(core, candidate),
                            "refusal", "refusal", dispatched=dispatched, **rc_extra, **commit_meta, **partial_meta,
                        )
            raise _responses_err(
                f"unsupported responses protocol_version: {data.get('protocol_version')!r}",
                "protocol", "protocol", dispatched=dispatched, **rc_extra, **commit_meta, **partial_meta,
            )
        if data.get("ok") is not True or code != 0:
            dispatched = _parse_responses_dispatched(data)
            if error_kind == "circuit_open":
                raise _responses_err(
                    "responses executor circuit open: " + _safe_circuit_message(core, msg),
                    "circuit_open", "circuit_open", dispatched=dispatched, **rc_extra, **commit_meta,
                )
            for candidate in (partial_text, msg, raw_err):
                if candidate and core._has_refusal_marker(candidate):
                    raise _responses_err(
                        "responses refused: " + _safe_refusal_snippet(core, candidate),
                        "refusal", "refusal", dispatched=dispatched, **rc_extra, **commit_meta, **partial_meta,
                    )
            check_no_tools(
                data.get("usage"),
                error=lambda m: _responses_err(m, "tool", "tool", dispatched=dispatched, **rc_extra, **commit_meta),
            )
            if error_kind == "timeout":
                raise _responses_err(
                    "responses executor timed out" + (": " + clip(msg) if msg else ""),
                    "timeout", "timeout", dispatched=dispatched, **rc_extra, **commit_meta, **partial_meta,
                )
            if error_kind in RESPONSES_ERROR_KINDS:
                raise _responses_err(
                    f"responses executor error ({error_kind})" + (": " + clip(msg) if msg else ""),
                    error_kind, error_kind, dispatched=dispatched, **rc_extra, **commit_meta, **partial_meta,
                )
            raise _responses_err(
                f"responses executor failed (exit {code})" + (": " + clip(msg) if msg else ""),
                "backend", "exit" if code != 0 else "status", dispatched=dispatched,
                **rc_extra, **commit_meta, **partial_meta,
            )
        text = data.get("text")
        if isinstance(text, str) and core._has_refusal_marker(text):
            raise _responses_err("responses refused: " + _safe_refusal_snippet(core, text),
                                 "refusal", "refusal", dispatched=True, **commit_meta)
        if partial_text and core._has_refusal_marker(partial_text):
            raise _responses_err("responses refused: " + _safe_refusal_snippet(core, partial_text),
                                 "refusal", "refusal", dispatched=True, **commit_meta, **partial_meta)
        # Tool evidence strictly takes priority over protocol, empty, and storage errors.
        check_no_tools(
            data.get("usage"),
            error=lambda m: _responses_err(m, "tool", "tool", dispatched=True, **commit_meta),
        )
        if not isinstance(text, str):
            raise _responses_err(f"responses returned invalid text field: {type(text).__name__}",
                                 "protocol", "protocol", dispatched=True, **commit_meta)
        if not text.strip():
            raise _responses_err("responses returned an empty answer", "empty", "empty",
                                 dispatched=True, **commit_meta)
        resp_model = data.get("model")
        if not isinstance(resp_model, str) or not resp_model.strip():
            raise _responses_err(f"responses returned invalid model field: {resp_model!r}",
                                 "protocol", "protocol", dispatched=True, **commit_meta)
        response_id = data.get("response_id")
        if response_id is not None and not isinstance(response_id, str):
            raise _responses_err(f"responses returned invalid response_id field: {type(response_id).__name__}",
                                 "protocol", "protocol", dispatched=True, **commit_meta)
        policy_warning = data.get("policy_warning")
        if policy_warning is not None and not isinstance(policy_warning, str):
            raise _responses_err(f"responses returned invalid policy_warning field: {type(policy_warning).__name__}",
                                 "protocol", "protocol", dispatched=True, **commit_meta)
        if data.get("session_committed") is not True:
            raise _responses_err("responses session did not commit turn",
                                 "storage_error", "storage_error", dispatched=True, **commit_meta)
        got_turn = data.get("turn")
        if not (type(got_turn) is int and got_turn == expected_turn):
            raise _responses_err(f"responses turn mismatch: expected {expected_turn}, got {got_turn!r}",
                                 "storage_error", "storage_error", dispatched=True, **commit_meta)
        got_sid = data.get("session_id")
        if got_sid != resp_sid:
            raise _responses_err(f"responses session_id mismatch: expected {resp_sid!r}, got {got_sid!r}",
                                 "storage_error", "storage_error", dispatched=True, **commit_meta)
        raw_usage = data.get("usage")
        if raw_usage is not None and not isinstance(raw_usage, dict):
            raise _responses_err(f"responses returned invalid usage field: {type(raw_usage).__name__}",
                                 "protocol", "protocol", dispatched=True, **commit_meta)
        usage = raw_usage or {}
        for ukey in RESPONSES_USAGE_KEYS:
            uval = usage.get(ukey)
            if uval is not None and not _is_nonneg_int(uval):
                raise _responses_err(
                    f"responses returned invalid usage.{ukey}: {uval!r}",
                    "protocol", "protocol", dispatched=True, **commit_meta,
                )
        return {
            "text": text,
            "model": resp_model,
            "provider": "responses (external executor)",
            "cost_usd": None,
            "cost_basis": None,
            "cache_read": usage.get("cache_read_tokens"),
            "cache_write": usage.get("cache_write_tokens"),
            "input_tokens": usage.get("input_tokens"),
            "output_tokens": usage.get("output_tokens"),
            "reasoning_tokens": usage.get("reasoning_tokens"),
            "response_id": response_id,
            "responses_session_id": resp_sid,
            "turn": expected_turn,
            "policy_warning": policy_warning,
        }

    if out and core._has_refusal_marker(out):
        raise _responses_err("responses refused (non-JSON executor output)",
                             "refusal", "refusal", dispatched=True)
    if err and core._has_refusal_marker(err):
        raise _responses_err("responses refused (detected in executor stderr)",
                             "refusal", "refusal", dispatched=True)
    if code is None:
        raise _responses_err(f"responses executor timed out after {opts.timeout:.0f}s",
                             "timeout", "hard_timeout", dispatched=True)
    raise _responses_err(
        f"responses executor returned invalid JSON (exit {code})",
        "protocol", "non_json", dispatched=True, returncode=code,
    )


# ---------------------------------------------------------------- agy (Gemini via Antigravity CLI)

def agy_core():
    if str(AGY_CORE_DIR) not in sys.path:
        sys.path.insert(0, str(AGY_CORE_DIR))
    import agy_core
    return agy_core


def agy_workspace(root, session, core, tools):
    """Per-session agy workspace: the session agent (system message as its prompt) and attachments.

    Plain chat defaults to ``tools: []`` (zero tools). Attachment-enabled sessions
    (started with ``--attach`` or ``--allow-attach``) receive ``tools: [read_file]`` only.
    The agent inherits no rules, skills or MCP servers, and cannot be called as a subagent.
    """
    workdir = root / "agy" / session["id"]
    agent_file = workdir / ".agents" / "agents" / f"{AGY_AGENT}.md"
    desired = core.agent_markdown(AGY_AGENT, "llm-chat session agent", tools, False, session["system"])
    agent_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        current = agent_file.read_text(encoding="utf-8") if agent_file.exists() else None
    except OSError:
        current = None
    if current != desired:
        atomic_write(agent_file, desired)
    return workdir


def agy_allow_attach(session, opts):
    want = bool(opts.attach or getattr(opts, "allow_attach", False))
    if "allow_attach" in session:
        allowed = bool(session["allow_attach"])
        if not allowed and want:
            raise ChatError(
                "this agy session was started without attachment support (tools: []); "
                "start a new session with --attach or --allow-attach",
                {"backend": "agy", "kind": "config", "source": "config"},
            )
        return allowed
    # Legacy session records without allow_attach tighten to tools: [] unless --attach is passed.
    return want


def stage_attachments(workdir, turn_index, paths, core):
    """Hard-link (or copy) each attachment into the workspace; return the staged paths."""
    staged = []
    target_dir = workdir / "files" / f"turn-{turn_index}"
    try:
        for number, raw in enumerate(paths, 1):
            src = Path(raw).expanduser()
            if not src.is_file():
                raise ChatError(f"attachment is not a readable file: {raw}")
            dst = target_dir / f"{number}-{src.name}"
            if dst.exists():
                dst.unlink()
            core.link_or_copy(src, dst)
            staged.append(dst)
    except BaseException:
        for path in staged:
            path.unlink(missing_ok=True)
        raise
    return staged


def call_agy(session, user_text, opts, root):
    if opts.max_tokens:
        raise ChatError("--max-tokens is not supported for agy models (agy has no such setting)")
    allow_attach = agy_allow_attach(session, opts)
    core = agy_core()
    if allow_attach:
        grants = core.file_grants()
        if grants:
            raise ChatError(
                "refusing agy attachment session because user permission settings widen file access: "
                + "; ".join(grants),
                {"backend": "agy", "kind": "config", "source": "config"},
            )
        agent_tools = ["read_file"]
        allowed_tools = ("view_file", "read_file")
    else:
        agent_tools = []
        allowed_tools = ()
    workdir = agy_workspace(root, session, core, agent_tools)
    staged = []
    try:
        staged = stage_attachments(workdir, len(session["turns"]) + 1, opts.attach or [], core)
        prompt = user_text
        if staged:
            prompt += "\n\nAttached files (open each one with read_file before answering):\n" + \
                "".join(f"- {p}\n" for p in staged)
        _, req_backend_model = route(session.get("model_requested") or session["model"])
        effective_effort = opts.effort or agy_implied_effort(session["model"]) or agy_implied_effort(req_backend_model)
        try:
            result = core.turn(AGY_AGENT, prompt, workdir, allowed_tools=allowed_tools, model=session["model"],
                               effort=effective_effort, conversation=session.get("conversation_id"),
                               timeout=opts.timeout, accept_recovered=opts.accept_recovered)
        except core.AgyError as exc:
            raise ChatError(str(exc), {"backend": "agy", "kind": exc.kind,
                                       "source": getattr(exc, "source", None)})
        digest = sha256(result["response"])
        if result.get("recovered") and session["turns"] and session["turns"][-1].get("response_sha256") == digest:
            # A recovered answer identical to the previous turn's is most likely that turn replayed.
            raise ChatError("agy status %s: recovered answer repeats the previous turn; not accepted"
                            % result["recovered"]["status"], {"backend": "agy", "kind": "error", "source": "stale"})
        # Only files attached on a saved turn or on this one may be opened.
        allowed = {os.path.realpath(p) for p in session.get("agy_files", [])} | \
            {os.path.realpath(str(p)) for p in staged}

        def _is_allowed_attachment(resolved_path):
            if not resolved_path:
                return False
            if resolved_path in allowed:
                return True
            if not os.path.exists(resolved_path):
                return False
            for a in allowed:
                try:
                    if os.path.exists(a) and os.path.samefile(resolved_path, a):
                        return True
                except OSError:
                    continue
            return False

        stray = []
        for call in result["tool_calls"]:
            if call.get("name") in ("view_file", "read_file"):
                raw_target = core.tool_path(call)
                resolved = (
                    os.path.realpath(raw_target if os.path.isabs(raw_target) else os.path.join(str(workdir), raw_target))
                    if raw_target else ""
                )
                if not raw_target or not _is_allowed_attachment(resolved):
                    stray.append(raw_target or core.tool_target(call) or "<missing path>")
        if stray:
            raise ChatError(
                "agy called tools besides attached view_file: " + "; ".join(stray),
                {"backend": "agy", "kind": "tool", "source": "tool"},
            )
    except BaseException:
        for path in staged:  # a failed turn leaves no attachment behind
            path.unlink(missing_ok=True)
        raise
    session["allow_attach"] = allow_attach
    session["conversation_id"] = result["conversation_id"]
    session["agy_files"] = session.get("agy_files", []) + [str(p) for p in staged]
    usage = result["turn_usage"]
    return {
        "text": result["response"], "model": result["model"] or session["model"],
        "provider": "google (agy)", "cost_usd": None, "cost_basis": None,
        "cache_read": usage.get("cache_read_tokens"), "cache_write": usage.get("cache_write_tokens"),
        "input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens"),
        "reasoning_tokens": usage.get("thinking_tokens"), "attachments": len(staged),
        "response_sha256": digest,
        **({"recovered": result["recovered"]} if result.get("recovered") else {}),
    }


# ---------------------------------------------------------------- main flow

def build_parser():
    parser = argparse.ArgumentParser(prog="llm_chat.py", description=__doc__.splitlines()[0])
    parser.add_argument("--model", "-m", required=True, help="model id; routing rules in SKILL.md")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--system", help="system message text (required on the first turn)")
    group.add_argument("--system-file", help="file holding the system message (UTF-8)")
    parser.add_argument("--session", help="session id to continue")
    parser.add_argument("--session-id", dest="session_id",
                        help="pre-assigned UUID for a new session (or expected responses_session_id "
                             "when continuing a responses: session with --session)")
    parser.add_argument("--effort", "-e", help="reasoning effort, e.g. low / medium / high")
    parser.add_argument("--max-tokens", type=int, help="output token cap (reasoning counts toward it)")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="seconds, default 600")
    parser.add_argument("--drop-thinking", action="store_true",
                        help="resend earlier turns without their thinking (fixed on the first turn)")
    parser.add_argument("--json-schema", dest="json_schema", metavar="PATH_OR_JSON",
                        help="JSON Schema file path or JSON object string (responses backend only)")
    parser.add_argument("--expected-turn", dest="expected_turn", type=int,
                        help="expected 1-based turn number (responses backend only)")
    parser.add_argument("--sessions-dir", metavar="DIR",
                        help="directory for session records (default <state>/sessions); pass the same one on every turn")
    parser.add_argument("--accept-recovered", action="store_true",
                        help="agy only: accept a complete answer returned with a recoverable non-end_turn status "
                             "(marked 'recovered')")
    parser.add_argument("--attach", action="append", metavar="PATH",
                        help="file for the model to read (audio, video, image, PDF, text); agy models only, repeatable")
    parser.add_argument("--allow-attach", action="store_true",
                        help="agy only: allow --attach on later turns of a session started without attachments")
    return parser


def read_system(opts):
    if opts.system_file:
        try:
            return Path(opts.system_file).read_text(encoding="utf-8")
        except OSError as exc:
            raise ChatError(f"cannot read --system-file: {exc}")
    return opts.system


def new_session(opts, backend, backend_model, system):
    if not system or not system.strip():
        raise ChatError("a new session needs a non-empty --system or --system-file")
    sid = getattr(opts, "session_id", None) or str(uuid.uuid4())
    sess = {"version": 1, "id": sid, "backend": backend,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "system": system,
            "system_sha256": sha256(system), "model_requested": opts.model, "model": backend_model,
            "drop_thinking": bool(opts.drop_thinking), "messages": [], "turns": []}
    if backend == "agy":
        sess["allow_attach"] = bool(opts.attach or getattr(opts, "allow_attach", False))
    elif backend == "responses":
        sess["responses_session_id"] = sid.replace("-", "")
        sess["expected_turn"] = 1
    return sess


def continue_session(session, opts, backend, backend_model, system):
    if system is not None and sha256(system) != session["system_sha256"]:
        raise ChatError("system message differs from the one fixed on this session's first turn; "
                        "omit it or pass the identical text")
    if opts.drop_thinking and not session.get("drop_thinking"):
        # Fixed on the first turn: once earlier thinking has been resent, it
        # cannot be taken back, and switching mid-way would mix two conditions.
        raise ChatError("--drop-thinking is fixed on a session's first turn; this session was started without it")
    if backend != session["backend"]:
        raise ChatError(f"session {session['id']} runs on {session['backend']}; "
                        f"model {opts.model!r} routes to {backend}")
    if session["backend"] == "responses" and backend_model != session["model"]:
        raise ChatError(f"responses session {session['id']} is pinned to model {session['model']!r}; "
                        f"cannot switch to {backend_model!r}")
    if opts.model != session["model_requested"] or backend != session["backend"]:
        # Model changes may refresh provider selection, but never switch backend.
        session.update(backend=backend, model_requested=opts.model, model=backend_model)
        session.pop("provider_only", None)


def agy_implied_effort(model):
    base, sep, suffix = (model or "").rpartition("-")
    if sep and base and suffix.lower() in ("low", "medium", "high", "xhigh", "extra", "max"):
        return suffix.lower()
    return None


def check_agy_effort(model, effort):
    suffix = agy_implied_effort(model)
    if effort and suffix:
        norm_s = "xhigh" if suffix == "extra" else suffix
        norm_e = "xhigh" if effort.lower() == "extra" else effort.lower()
        if norm_s != norm_e:
            raise ChatError(f"agy model {model!r} has effort {suffix}, conflicting with --effort {effort}; "
                            f"use --effort {suffix} or explicitly choose a matching model")


def run_turn(opts, user_text, root):
    backend, backend_model = route(opts.model)
    if backend == "agy":
        check_agy_effort(backend_model, opts.effort)
    system = read_system(opts)
    if opts.effort and not EFFORT_PATTERN.match(opts.effort):
        raise ChatError(f"invalid --effort {opts.effort!r}")
    if opts.max_tokens is not None and opts.max_tokens <= 0:
        raise ChatError("--max-tokens must be positive")
    if opts.drop_thinking and FAMILY[backend] == "codex":
        raise ChatError("--drop-thinking is not supported for GPT models: codex keeps each thread's "
                        "reasoning in its own state and offers no way to leave it out")
    if opts.drop_thinking and FAMILY[backend] == "agy":
        raise ChatError("--drop-thinking is not supported for agy models: agy keeps the conversation "
                        "in its own state and offers no way to leave thinking out")
    if opts.attach and FAMILY[backend] != "agy":
        raise ChatError("--attach is supported only on agy models (gemini-* or agy/<slug>)")
    if getattr(opts, "allow_attach", False) and FAMILY[backend] != "agy":
        raise ChatError("--allow-attach is supported only on agy models (gemini-* or agy/<slug>)")
    if getattr(opts, "accept_recovered", False) and FAMILY[backend] != "agy":
        raise ChatError("--accept-recovered is supported only on agy models (gemini-* or agy/<slug>)")
    if getattr(opts, "json_schema", None) is not None and FAMILY[backend] != "responses":
        raise ChatError("--json-schema is supported only on responses: models")
    if getattr(opts, "expected_turn", None) is not None:
        if FAMILY[backend] != "responses":
            raise ChatError("--expected-turn is supported only on responses: models")
        if not _is_pos_int(opts.expected_turn):
            raise _responses_err("--expected-turn must be a positive integer",
                                 "config", "config", dispatched=False)
    sdir = opts.sessions_path = sessions_dir(opts, root)
    req_sid = getattr(opts, "session_id", None)
    if opts.session and req_sid is not None:
        if FAMILY[backend] != "responses":
            raise ChatError("--session and --session-id cannot be used together")
        if not RESPONSES_SESSION_ID_PATTERN.fullmatch(req_sid):
            raise _responses_err(f"invalid --session-id {req_sid!r}",
                                 "config", "config", dispatched=False)
    if opts.session:
        if not SESSION_PATTERN.match(opts.session):
            raise ChatError(f"invalid session id {opts.session!r}")
        sid = opts.session
        if not session_path(sdir, sid).exists():
            raise ChatError(f"session {sid} not found in {sdir}")
    else:
        if req_sid is not None and not SESSION_PATTERN.match(req_sid):
            if FAMILY[backend] == "responses":
                raise _responses_err(f"invalid --session-id {req_sid!r}",
                                     "config", "config", dispatched=False)
            raise ChatError(f"invalid --session-id {req_sid!r}")
        session = new_session(opts, backend, backend_model, system)
        sid = session["id"]
    with SessionLock(sdir, sid):
        if opts.session:
            session = load_session(sdir, sid)
            continue_session(session, opts, backend, backend_model, system)
        elif req_sid and session_path(sdir, sid).exists():
            if backend == "responses":
                expected_resp_sid = sid.replace("-", "")
                extra = {"session_id": expected_resp_sid}
                try:
                    existing = load_session(sdir, sid)
                    if (isinstance(existing, dict) and existing.get("backend") == "responses"
                            and existing.get("responses_session_id") == expected_resp_sid
                            and isinstance(existing.get("turns"), list)):
                        extra["committed_turn"] = len(existing["turns"])
                except ChatError:
                    pass
                raise _responses_err(
                    f"session {sid} already exists in {sdir}",
                    "session_conflict", "session_conflict", dispatched=False, **extra,
                )
            raise ChatError(f"session {sid} already exists in {sdir}")
        backend = session["backend"]
        if backend == "openrouter":
            result = call_openrouter(session, user_text, opts)
        elif backend == "deepseek":
            result = call_deepseek(session, user_text, opts)
        elif backend == "claude":
            result = call_claude(session, user_text, opts, root)
        elif backend == "agy":
            check_agy_effort(session["model"], opts.effort)
            result = call_agy(session, user_text, opts, root)
        elif backend == "responses":
            result = call_responses(session, user_text, opts, root, sdir)
        else:
            result = call_codex(session, user_text, opts, root)
        assistant = result.pop("assistant", None)
        if FAMILY[backend] == "http":
            session["messages"] += [{"role": "user", "content": user_text}, assistant]
        if backend != "responses":
            # Lock the concrete id the backend answered with (aliases change over time).
            session["model"] = result["model"]
        meta = {"session": sid, **{k: v for k, v in result.items() if k != "text"}}
        session["turns"].append({"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **meta})
        try:
            save_session(sdir, session)
        except OSError as exc:
            if backend == "responses":
                detail = exc.strerror or str(exc) or type(exc).__name__
                raise _responses_err(
                    f"failed to save local responses session after commit: {detail}",
                    "storage_error", "storage_error", dispatched=True,
                    session_committed=True, committed_turn=result["turn"],
                    session_id=result["responses_session_id"],
                ) from exc
            raise
    return result["text"], meta


def main(argv=None, stdin=None, stdout=None, stderr=None):
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    stderr = stderr or sys.stderr
    opts = build_parser().parse_args(argv)
    previous = {sig: signal.signal(sig, raise_cancelled) for sig in (signal.SIGINT, signal.SIGTERM)}
    try:
        if stdin.isatty():
            raise ChatError("pipe the user message through stdin")
        user_text = stdin.read()
        if not user_text.strip():
            raise ChatError("user message on stdin is empty")
        root = ensure_state()
        text, meta = run_turn(opts, user_text, root)
    except ChatError as exc:
        print("llm-chat: error: " + sanitize(exc), file=stderr)
        if exc.detail:
            print(ERROR_PREFIX + _single_line_json(exc.detail), file=stderr)
        return 1
    except Cancelled as exc:
        # Note: llm-chat writes no session turn on signal cancel, but an underlying
        # CLI backend (e.g. codex rollout) may already have recorded <turn_aborted>.
        print(f"llm-chat: error: cancelled by signal {exc.signum}; nothing saved for this turn", file=stderr)
        return 130
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
    stdout.write(text if text.endswith("\n") else text + "\n")
    stdout.flush()
    print(META_PREFIX + _single_line_json(meta), file=stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
