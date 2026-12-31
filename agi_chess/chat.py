"""整盘棋手的模型调用走仓内 skill llm-chat 的脚本（Claude / GPT / DeepSeek / Gemini / agy 一个入口，会话能续接）。

脚本默认在仓内 .agents/skills/llm-chat/scripts/llm_chat.py（不存在则回退 ~/.claude/skills/llm-chat/scripts/llm_chat.py），
环境变量 AGI_CHESS_LLM_CHAT（兼容 AGICHESS_LLM_CHAT / LLMCHESS_LLM_CHAT）可以改。这里只调用、
不改：用户提示走 stdin，回答在 stdout，stderr 最后一行是 `LLM_CHAT_META {json}`；失败时 stderr 写 `llm-chat: error: …`、
退出码 1（信号取消 130）。第一次调用给 --system，之后 --session <id> 续接同一段对话（Claude 是 claude -p --resume，
GPT 是 codex exec resume，DeepSeek 是脚本自己回放历史正文，Gemini / agy 是 agy 续接）。隔离与跨轮思考的实测见 docs/results/llm-chat-isolation.md。

这里做的只是把一次调用包成 claude_cli.call 认得的样子，好沿用那一套调不通重试、撞额度等解除、停止信号：
  - 成功：{'result': 回答, 'meta': META, 'is_error': False}
  - 安全分类器拦下（各服务商明确拒答标记）：{'result': 报错, 'stop_reason': 'refusal', 'is_error': True}，
    交给对局循环记 flag 并立即中止，不算非法、不重问。
  - 回答为空（报错文字带 empty answer）：非 fail_closed 后端折成 {'result': '', 'empty_error': 报错}，对局循环照旧记「空回复」；
    agy / codex / 外部 Claude 执行器作为 fail_closed 后端不折叠，按结果不确定停下。
  - agy 后端失败（含空正文、缺失/无效 META）结果不确定，默认停止；只有 transport_failure 认定的传输类失败可按
    对局 config 的 agy_retries 有上限地重发（design.md「agy 会话失败不能重发」一节）。
  - codex 和外部 Claude 执行器失败同样走 fail_closed（0 次自动重发）。外部 Claude 不支持授权重发；
    仅当仓内 llm-chat 对外部 Claude 原始响应确认零产出的结构化 rate_limit 时，先核销本次调用记录再走 --on-limit。
  - 其余后端沿用原重试行为。
  - 会话记录（llm-chat 的 sessions/）新盘放在对局目录里（--sessions-dir，见 runner.sessions_dir），重启或换机后仍能续接。
"""
import hashlib, importlib.util, json, math, os, pathlib, re, shlex, shutil, subprocess, sys, tempfile
from functools import lru_cache

from . import claude_cli, memory

_REPO_SCRIPT = pathlib.Path(__file__).resolve().parents[1] / '.agents' / 'skills' / 'llm-chat' / 'scripts' / 'llm_chat.py'
_USER_SCRIPT = pathlib.Path.home() / '.claude' / 'skills' / 'llm-chat' / 'scripts' / 'llm_chat.py'


def _default_script():
    env = (os.environ.get('AGI_CHESS_LLM_CHAT')
           or os.environ.get('AGICHESS_LLM_CHAT')
           or os.environ.get('LLMCHESS_LLM_CHAT'))
    return env or str(_REPO_SCRIPT if _REPO_SCRIPT.is_file() else _USER_SCRIPT)


SCRIPT = _default_script()
META = 'LLM_CHAT_META '
ERROR_META = 'LLM_CHAT_ERROR '
# llm-chat LLM_CHAT_ERROR 的 source：这些是「没拿到答复」的传输 / 服务端类失败，可以有上限地重发。
# 工具、拒答、过滤、空正文、会话号不符、复读上一轮（stale）等一律不在其中，仍然锁住。
TRANSPORT_SOURCES = ('hard_timeout', 'print_timeout', 'exit', 'no_result', 'status')
# 旧记录 / 旧脚本没有 LLM_CHAT_ERROR 时的兜底：按大类匹配，不追具体版本的措辞。
_TRANSPORT_TEXT = re.compile(r'stream|timed? ?out|timeout|deadline|connection|network|interrupted|unavailable'
                             r'|\b5\d\d\b|reset by peer|\beof\b|capacity|overloaded', re.I)
KINDS = ('claude', 'codex', 'deepseek', 'gemini', 'agy', 'openrouter', 'responses')
AGY_KINDS = ('gemini', 'agy')
FAIL_CLOSED_KINDS = AGY_KINDS + ('codex', 'responses')
RESPONSES_EXECUTOR_ENV = 'LLM_CHAT_RESPONSES_EXECUTABLE'
DEEPSEEK_DEFAULT = 'deepseek-v4-pro'
DEEPSEEK_EFFORTS = ('low', 'high', 'max')       # DeepSeek 没有 medium / xhigh（batch5-isolation.md）
MARGIN = 60                                     # 外层超时比脚本自己的 --timeout 多等这么久，让脚本先收掉它的子进程
_EMPTY = re.compile(r'empty answer', re.I)


def state_dir():
    """llm-chat 的状态目录（规则照它的 SKILL.md：${XDG_STATE_HOME:-~/.local/state}/llm-chat）。只读，用来找 Claude 会话记录。"""
    base = os.environ.get('XDG_STATE_HOME', '')
    root = pathlib.Path(base) if base and os.path.isabs(base) else pathlib.Path.home() / '.local' / 'state'
    return root / 'llm-chat'


def sessions_root(sessions_dir=None):
    """会话记录目录：新盘是对局目录里的 --sessions-dir；旧盘（config 里没有）照旧在状态目录的 sessions/。"""
    return pathlib.Path(sessions_dir) if sessions_dir else state_dir() / 'sessions'


def read_session(session, sessions_dir=None):
    if isinstance(sessions_dir, dict):
        sessions_dir = sessions_dir.get(session)
    try:
        return json.loads((sessions_root(sessions_dir) / ('%s.json' % session)).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def script_info():
    """记进 config：脚本路径和内容摘要（llm-chat 改了版，记录里看得出来）。"""
    try:
        digest = hashlib.sha256(pathlib.Path(SCRIPT).read_bytes()).hexdigest()[:16]
    except OSError as e:
        digest = '? (%s)' % e
    return {'script': SCRIPT, 'sha256': digest}


def _latest(slugs, short):
    """codex 模型目录里以 -<short> 结尾的条目取版本号最大的（gpt-6-sol 胜过 gpt-5.6-sol）。"""
    def ver(s):
        return [int(x) if x.isdigit() else 0 for x in re.findall(r'\d+', s)]
    hit = sorted((s for s in slugs if s.endswith('-' + short)), key=ver)
    return hit[-1] if hit else None


def model_id(kind, model, slugs=None):
    """棋手串里的模型名 → 传给 llm-chat 的 -m。claude 原样（opus 之类的别名由 claude 自己解析，实际模型记在 meta 里）；
    codex 写全名（gpt-…）原样，写短名（sol）按 `codex debug models` 的目录取最新一代；deepseek 空着取 deepseek-v4-pro；
    Gemini 必须给完整 gemini-* slug；agy 给 `agy models` 中的完整 slug，固定补 agy/，不猜别名。"""
    if kind == 'openrouter':
        try:
            backend_module().assert_openrouter_allowed(model, explicit=True)
        except backend_module().ChatError as e:
            raise ConfigError(str(e)) from e
        return 'openrouter:' + model
    if kind == 'responses':
        try:
            backend, concrete = backend_module().route('responses:' + model)
        except backend_module().ChatError as e:
            raise ConfigError(str(e)) from e
        if backend != 'responses':
            raise ConfigError('responses: 棋手不能使用路由到 %s 的模型 %r' % (backend, model))
        return 'responses:' + concrete
    if kind == 'claude':
        try:
            backend, _ = backend_module().route(model)
        except backend_module().ChatError as e:
            raise ConfigError(str(e)) from e
        if backend != 'claude':
            raise ConfigError('claude: 棋手不能使用路由到 %s 的模型 %r' % (backend, model))
        return model
    if kind == 'deepseek':
        if not model or model == 'deepseek':
            return DEEPSEEK_DEFAULT
        return model if model.startswith(('deepseek-', 'deepseek/')) else 'deepseek-' + model
    if kind == 'gemini':
        if not re.fullmatch(r'gemini-[A-Za-z0-9][A-Za-z0-9._-]*', model):
            raise SystemExit('Gemini 要写 agy models 中的完整 gemini-* slug，收到 %r' % model)
        return model
    if kind == 'agy':
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', model):
            raise SystemExit('agy 要写 agy models 中的完整 slug（不含 agy/），收到 %r' % model)
        return 'agy/' + model
    if model.startswith('gpt-'):
        return model
    if slugs is None:
        try:
            p = subprocess.run(['codex', 'debug', 'models'], capture_output=True, text=True, timeout=120)
        except FileNotFoundError:
            raise SystemExit('codex CLI not found in PATH（请先安装并登录 Codex CLI，或写完整模型名如 codex:gpt-6-sol）')
        if p.returncode != 0:
            raise SystemExit('codex debug models 失败（exit %d）：%s' % (p.returncode, (p.stderr or p.stdout).strip()))
        try:
            slugs = [m['slug'] for m in json.loads(p.stdout)['models']]
        except (ValueError, KeyError, TypeError) as e:
            raise SystemExit('codex debug models 输出解析失败：%s' % e)
    full = _latest(slugs, model)
    if not full:
        raise SystemExit('codex 模型目录里找不到 %r（有：%s）' % (model, ', '.join(slugs)))
    return full


def command(model, effort, system=None, session=None, timeout=claude_cli.TIMEOUT, drop_thinking=False,
            sessions_dir=None, accept_recovered=False, session_id=None, expected_turn=None, json_schema=None):
    """一次调用的命令。第一次调用给 system（新会话），续接给 session；两个都不给不行。
    drop_thinking：续接时不带此前几轮的思考。llm-chat 在会话首轮定下、存进会话，之后省略即沿用（中途加上会报错），
    所以只在新会话那次传；续接轮不传。
    sessions_dir：会话记录放哪（llm-chat --sessions-dir）；None 用 llm-chat 默认位置（旧盘）。
    accept_recovered：agy 报非 SUCCESS 但结果里已有本轮答复时接受并标 recovered（llm-chat --accept-recovered，只限 agy）。
    session_id：新会话预分配的 UUID，或 responses 续接时锁内校验的底层 responses_session_id（llm-chat --session-id）。
    expected_turn：预期 1-based 轮次（llm-chat --expected-turn，只限 responses），锁内强校验防迟到进程错位。
    json_schema：严格 JSON Schema（dict 或 JSON 串；llm-chat --json-schema，只限 responses，每轮显式传）。"""
    is_responses = model.strip().lower().startswith('responses:')
    cmd = [sys.executable, SCRIPT, '-m', model, '--effort', effort, '--timeout', str(timeout)]
    if sessions_dir:
        cmd += ['--sessions-dir', str(sessions_dir)]
    if accept_recovered and model.startswith(('gemini-', 'agy/')):
        cmd += ['--accept-recovered']
    if expected_turn is not None and is_responses:
        cmd += ['--expected-turn', str(expected_turn)]
    if json_schema is not None:
        schema_arg = (json.dumps(json_schema, ensure_ascii=False, separators=(',', ':'))
                      if isinstance(json_schema, dict) else str(json_schema))
        cmd += ['--json-schema', schema_arg]
    if session:
        cmd += ['--session', session]
        if session_id and is_responses:
            cmd += ['--session-id', session_id]
        return cmd
    assert system is not None, '新会话要系统提示'
    if session_id:
        cmd += ['--session-id', session_id]
    return cmd + (['--drop-thinking'] if drop_thinking else []) + ['--system', system]


def shown(model, effort, drop_thinking=False, json_schema=False):
    return 'python3 %s -m %s --effort %s %s[%s--system <系统提示> | --session <会话>] < <用户提示>' % (
        SCRIPT, model, effort, '--json-schema <schema> ' if json_schema else '',
        '--drop-thinking ' if drop_thinking else '')


def run(cmd, prompt, cwd, env, timeout):
    """claude_cli.call 的 run 钩子：用户提示走 stdin，把脚本的输出折成一个 JSON 串交回（见模块说明）。"""
    try:
        p = subprocess.run(cmd, input=prompt, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout + MARGIN)
    except FileNotFoundError as e:
        return '', 'llm-chat: error: %s\n' % e, 1
    out, err, rc = p.stdout, p.stderr, p.returncode
    if claude_cli.refusal_text(err) or claude_cli.refusal_text(out):
        return json.dumps({'result': out or err, 'stop_reason': 'refusal', 'is_error': True,
                           'refusal_evidence': {'stdout': out, 'stderr': err, 'rc': rc}},
                          ensure_ascii=False), err, 0
    if rc == 0:
        meta = None
        for line in reversed(err.splitlines()):
            if line.startswith(META):
                try:
                    meta = json.loads(line[len(META):])
                except ValueError:
                    return out, err + '\n（LLM_CHAT_META 格式无效）', 1
                break
        if not isinstance(meta, dict) or not isinstance(meta.get('session'), str) or not meta['session']:
            return out, err + '\n（缺少有效 LLM_CHAT_META/session）', 1
        text = out[:-1] if out.endswith('\n') else out
        if not text.strip() and fail_closed_command(cmd, env):
            who = ('agy' if agy_command(cmd) else 'codex' if codex_command(cmd)
                   else 'responses' if responses_command(cmd) else 'Claude')
            return out, err + '\n（%s 返回空正文，无法确认本次会话结果）' % who, 1
        return json.dumps({'result': text, 'meta': meta, 'is_error': False}, ensure_ascii=False), err, 0
    if rc == 1 and not fail_closed_command(cmd, env) and _EMPTY.search(err) and 'llm-chat: error:' in err:
        return json.dumps({'result': '', 'empty_error': err.strip()[-500:], 'is_error': False}), err, 0
    return out, err, rc


def error_meta(err):
    """llm-chat 失败时 stderr 里的 LLM_CHAT_ERROR {json}（agy / codex / claude 失败携带）；没有或格式不对返回 None。"""
    for line in reversed((err or '').splitlines()):
        if line.startswith(ERROR_META):
            try:
                d = json.loads(line[len(ERROR_META):])
            except ValueError:
                return None
            return d if isinstance(d, dict) else None
    return None


def strict_error_meta(err):
    """严格提取唯一权威 LLM_CHAT_ERROR：必须是 stderr 最后一行非空输出，且全文只出现一次（防重复/伪造）。"""
    lines = [line for line in (err or '').splitlines() if line.strip()]
    if not lines or not lines[-1].startswith(ERROR_META):
        return None
    if sum(1 for line in lines if line.startswith(ERROR_META)) != 1:
        return None
    try:
        d = json.loads(lines[-1][len(ERROR_META):])
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


def is_claude_rate_limit_meta(meta):
    return (isinstance(meta, dict)
            and meta.get('backend') == 'claude'
            and meta.get('category') == 'rate_limit'
            and meta.get('kind') == 'rate_limit'
            and meta.get('source') == 'rate_limit'
            and meta.get('dispatched') is True
            and meta.get('returncode') == 1
            and not isinstance(meta.get('returncode'), bool)
            and meta.get('api_error_status') == 429
            and not isinstance(meta.get('api_error_status'), bool))


def claude_rate_limit(out, err, rc=1, timed_out=False):
    """外部 Claude 执行器是否命中了仓内 llm-chat 确认零产出的确定性限流（可安全核销并走 --on-limit）。"""
    if timed_out or rc != 1 or (out or '').strip():
        return False
    raw = err or ''
    if any(line.startswith(META) for line in raw.splitlines()):
        return False
    if claude_cli.tool_error_text(raw) or claude_cli.refusal_text(raw):
        return False
    return is_claude_rate_limit_meta(strict_error_meta(raw))


def transport_failure(out, err, rc=1, timed_out=False):
    """这次 agy 调用失败是不是「传输 / 服务端类、没拿到答复」，可以有上限地重发。

    优先看 llm-chat 的结构化 LLM_CHAT_ERROR（source 属于 TRANSPORT_SOURCES）；旧脚本 / 旧记录没有它时，
    才对 llm-chat 报错做大类文字匹配（不追具体 agy 版本措辞）。下面这些一律不算：外层超时（llm-chat 自己被杀，
    agy 子进程组可能还在跑，重发会与它并发写同一会话）、信号取消（130）、包装层错误（META 缺失 / 无效、OSError）、
    工具事件、明确拒答。rc=None 表示旧记录没存退出码。"""
    if timed_out or rc not in (1, None):
        return False
    text = '%s\n%s' % (out or '', err or '')
    if claude_cli.tool_error_text(text) or claude_cli.refusal_text(text):
        return False
    meta = error_meta(err)
    if meta is not None:
        return meta.get('backend') == 'agy' and meta.get('source') in TRANSPORT_SOURCES
    if 'LLM_CHAT_META' in (err or '') or '（缺少有效 LLM_CHAT_META' in (err or ''):
        return False
    lines = [x for x in (err or '').splitlines() if x.startswith('llm-chat: error:')]
    if not lines and rc is None:             # 旧记录可能只存了报错正文
        lines = [err or '']
    return bool(lines) and bool(_TRANSPORT_TEXT.search(lines[-1])) and not _EMPTY.search(lines[-1])


def agy_command(cmd):
    """llm-chat 的 agy 路由：保留旧 gemini-*，也覆盖 agy/claude-* 等完整型号。"""
    return '-m' in cmd and cmd[cmd.index('-m') + 1].startswith(('gemini-', 'agy/'))


def codex_command(cmd):
    """llm-chat 的 codex 路由：gpt-*、openai/*、~openai/*（绝不匹配显式 openrouter: 或 responses:）。"""
    if '-m' not in cmd:
        return False
    low = cmd[cmd.index('-m') + 1].strip().lower()
    if low.startswith(('openrouter:', 'responses:')):
        return False
    return low.startswith('gpt-') or low.lstrip('~').startswith('openai/')


def responses_command(cmd):
    """llm-chat 的外部 Responses 执行器路由：显式 responses:<full-model>。"""
    return '-m' in cmd and cmd[cmd.index('-m') + 1].strip().lower().startswith('responses:')


def external_claude_command(cmd, env=None):
    if claude_cli.EXECUTOR_ENV not in (os.environ if env is None else env) or '-m' not in cmd:
        return False
    return backend_module().route(cmd[cmd.index('-m') + 1])[0] == 'claude'


def fail_closed_command(cmd, env=None):
    if agy_command(cmd) or codex_command(cmd) or responses_command(cmd):
        return True
    return external_claude_command(cmd, env)


def _uses_repo_script(cmd):
    return len(cmd) >= 2 and pathlib.Path(cmd[1]).resolve() == _REPO_SCRIPT.resolve()


def call(cmd, prompt, retry_wait=None, on_retry=None, on_rate_limit=None, **kw):
    """返回 (dict, 用时)。agy / codex 后端失败默认即停（fail_closed）；agy 在给出 retry_wait() 时，
    只对 transport_failure 认定的传输类失败有上限地重发，重发前先调 on_retry(info) 落审计记录；
    codex 永不自动重发也不走限额等待；外部 Claude 默认 fail_closed，仅在仓内 llm-chat 确认零产出
    结构化 rate_limit 且提供 on_rate_limit 时核销后走 --on-limit。其他后端带重试/等额度。kw 透传给 claude_cli.call。"""
    cwd = tempfile.gettempdir()                 # 脚本自己在它的空目录里起 CLI，这里的运行目录无所谓
    timeout = int(cmd[cmd.index('--timeout') + 1])
    if agy_command(cmd):
        kw['fail_closed'] = True
        if retry_wait:
            kw.update(transient=transport_failure, retry_wait=retry_wait, on_retry=on_retry)
    elif fail_closed_command(cmd):
        kw['fail_closed'] = True
        if external_claude_command(cmd) and _uses_repo_script(cmd) and on_rate_limit:
            kw.update(rate_limit=claude_rate_limit, on_rate_limit=on_rate_limit)
    return claude_cli.call(cmd, prompt, cwd, timeout=timeout, run=run, **kw)


def usage(d, kind):
    """换成 claude_cli.usage 的口径：in 是没走缓存的输入，out 含思考，think 单列。
    llm-chat 的 input_tokens：Claude 是没走缓存的那部分；GPT（codex）、DeepSeek 和 agy 后端含缓存命中，要减掉。
    cost 是这一轮自己的（Claude 按标价估；GPT、DeepSeek、agy 没有，记 0）。"""
    m = d.get('meta') or {}
    inp = m.get('input_tokens') or 0
    cached = m.get('cache_read') or 0
    out = m.get('output_tokens') or 0
    think = m.get('reasoning_tokens') or 0
    raw_cost = m.get('cost_usd')
    cost_invalid = True if m.get('cost_invalid') else None
    if cost_invalid is not None:
        cost = 0
    elif raw_cost is None:
        cost = 0
    elif (isinstance(raw_cost, (int, float)) and not isinstance(raw_cost, bool)
          and math.isfinite(raw_cost) and raw_cost >= 0):
        cost = raw_cost
    else:
        cost = 0
        cost_invalid = raw_cost
    out_d = {'in': inp if kind == 'claude' else max(0, inp - cached), 'cache_read': cached,
             'cache_write': m.get('cache_write') or 0, 'out': out, 'think': think, 'text_out': out - think,
             'cost': cost, 'duration_ms': None, 'ttft_ms': None, 'session_id': m.get('session'),
             'model': m.get('model') or '', 'provider': m.get('provider'),
             'stop_reason': 'refusal' if d.get('stop_reason') == 'refusal' else 'end_turn', 'api_error_status': None}
    if cost_invalid is not None:
        out_d['cost_invalid'] = cost_invalid
    return out_d


def claude_transcript(session, sessions_dir=None):
    """Claude 会话在 claude 那边的记录文件路径（查安全分类器自动插的那条消息用）；拿不到返回 None。
    会话 id 对应的 claude 会话记在 llm-chat 的会话文件里（backend_session），运行目录是它的 empty/
    （运行目录始终在状态目录下，--sessions-dir 只挪会话记录）。"""
    if not session:
        return None
    s = read_session(session, sessions_dir)
    if s is None:
        return None
    backend = s.get('backend_session')
    return claude_cli.transcript_path(str(state_dir() / 'empty'), backend) if backend else None


TOOL_ITEMS = ('function_call', 'custom_tool_call', 'local_shell_call', 'web_search_call', 'tool_search_call',
              'mcp_tool_call')


def _codex_rollout(session, sessions_dir=None):
    """只读定位 llm-chat 对应的 codex rollout JSONL 文件；找不到返回 None。"""
    if not session:
        return None
    s = read_session(session, sessions_dir)
    if s is None:
        return None
    thread = s.get('thread_id')
    if not thread:
        return None
    hits = sorted((state_dir() / 'codex-home' / 'sessions').glob('*/*/*/rollout-*%s.jsonl' % thread))
    return hits[0] if hits else None


def codex_rollout_audit(session, sessions_dir=None):
    """单次只读扫描 codex rollout JSONL，返回 {'path', 'tool_calls', 'aborted', 'error'}；找不到 rollout 返回 None。
    rollout 存在但读取失败时返回 error（绝不静默当 0 放行）。"""
    path = _codex_rollout(session, sessions_dir)
    if path is None:
        return None
    try:
        text = path.read_text(encoding='utf-8', errors='replace')
    except OSError as e:
        return {'path': str(path), 'tool_calls': None, 'aborted': None, 'error': str(e)}
    tools = aborted = 0
    for line in text.splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get('type') != 'response_item':
            continue
        payload = r.get('payload')
        if not isinstance(payload, dict):
            continue
        ptype = payload.get('type')
        if ptype in TOOL_ITEMS:
            tools += 1
        elif ptype == 'message' and payload.get('role') == 'user':
            content = payload.get('content')
            if isinstance(content, list) and any(
                isinstance(c, dict) and c.get('type') == 'input_text'
                and isinstance(c.get('text'), str) and c['text'].lstrip().startswith('<turn_aborted>')
                for c in content
            ):
                aborted += 1
    return {'path': str(path), 'tool_calls': tools, 'aborted': aborted, 'error': None}


def codex_tool_calls(session, sessions_dir=None):
    """GPT 会话里的工具调用条数（读 llm-chat 的 codex 会话记录，只读）；找不到记录返回 None，读失败抛出 OSError。"""
    audit = codex_rollout_audit(session, sessions_dir)
    if audit is None:
        return None
    if audit['error']:
        raise OSError(audit['error'])
    return audit['tool_calls']


def codex_aborted_turns(session, sessions_dir=None):
    """只读统计 codex rollout 里结构化记录的 <turn_aborted> 用户消息条数；找不到 rollout 或读取失败返回 None。"""
    audit = codex_rollout_audit(session, sessions_dir)
    return None if audit is None or audit['error'] else audit['aborted']


def inspect_responses_session(responses_session_id, sessions_dir=None, session=None):
    """只读调用外部 Responses 执行器的 inspect_session 动作（0 网络请求）。

    sessions_dir 与对局调用保持 100% 同源：传入棋局的 .llm-chat/sessions 目录，由 llm_chat
    统一解析其同级兄弟目录 .llm-chat/responses-sessions。
    """
    if isinstance(sessions_dir, dict):
        sessions_dir = sessions_dir.get(session) if session else None
    return backend_module().inspect_responses_session(responses_session_id, sessions_dir=sessions_dir)


class ConfigError(ValueError):
    """调用前即可确定的配置错误；CLI 统一返回 2。"""


class CircuitOpenError(claude_cli.Paused):
    """外部 Responses 执行器预检报通道熔断已开启（未派发请求）；属于暂停（退出码 3），不计配置错误也不计拒答。"""


@lru_cache(maxsize=1)
def backend_module():
    # 路由规则以仓内脚本为唯一来源；导入不启动资源，也不读取凭据内容。
    spec = importlib.util.spec_from_file_location('agi_chess_llm_chat', _REPO_SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check_effort(kind, model, effort, side):
    if kind in AGY_KINDS:
        try:
            backend_module().check_agy_effort(model, effort)
        except backend_module().ChatError as e:
            raise ConfigError(str(e) + '；整盘用 --%s effort=%s，或显式选择一致型号' %
                              (side, model.rsplit('-', 1)[-1])) from e


_KIND_BACKENDS = {
    'claude': ('claude',), 'codex': ('codex',), 'gemini': ('agy',), 'agy': ('agy',),
    'openrouter': ('openrouter',), 'deepseek': ('deepseek', 'openrouter'),
    'responses': ('responses',),
}


def preflight(players, models=None, sessions=None, via_chat=True, sessions_dir=None, *, sides=None, previous_cfg=None):
    """只读校验路由和本机依赖，不调用模型或切换渠道。返回外部执行器 SHA-256 字典（可能为空）。

    自定义脚本拥有自己的后端契约，因此只检查脚本可读；不假设它使用本仓的 CLI/key 或支持外部执行器。
    """
    if not any(spec.partition(':')[0] in KINDS for spec in players.values()):
        return {}
    custom = via_chat and pathlib.Path(SCRIPT).resolve() != _REPO_SCRIPT.resolve()
    has_responses = any(spec.startswith('responses:') for spec in players.values())
    digest = None
    responses_digest = None
    first_fatal = None
    if has_responses:
        if not via_chat or custom:
            raise ConfigError('responses: 仅支持仓内 llm-chat 的 real 整盘，不支持旧直调或自定义脚本')
        mod = backend_module()
        try:
            _, responses_digest = mod.responses_executor()
        except mod.ChatError as e:
            raise ConfigError(str(e)) from e
        if previous_cfg is not None and previous_cfg.get('responses_executor_sha256') != responses_digest:
            raise ConfigError('Responses 执行器已变更，续跑请恢复原来的 %s 设置' % RESPONSES_EXECUTOR_ENV)
    for side, spec in players.items():
        kind = spec.partition(':')[0]
        if kind in KINDS and kind != 'responses' and memory.is_json_schema((sides or {}).get(side)):
            err = ConfigError('output_format=json-schema 仅支持 responses: 棋手，不支持 %s（%s）' % (kind, spec))
            if not has_responses:
                raise err
            if first_fatal is None:
                first_fatal = err
    if any(spec.startswith('claude:') for spec in players.values()):
        try:
            if claude_cli.EXECUTOR_ENV in os.environ:
                if not via_chat or custom:
                    raise ConfigError('%s 仅支持仓内 llm-chat 的 real 整盘，不支持旧直调或自定义脚本' % claude_cli.EXECUTOR_ENV)
                mod = backend_module()
                try:
                    _, digest = mod.claude_executor()
                except mod.ChatError as e:
                    raise ConfigError(str(e)) from e
            # 尚未轮到 Claude 或每步新开会话时也必须固定执行器。旧盘无摘要，按本地处理。
            if previous_cfg is not None and previous_cfg.get('claude_executor_sha256') != digest:
                raise ConfigError('Claude 执行器已变更，续跑请恢复原来的 %s 设置' % claude_cli.EXECUTOR_ENV)
        except ConfigError as e:
            if not has_responses:
                raise
            if first_fatal is None:
                first_fatal = e
    if custom:
        if not pathlib.Path(SCRIPT).is_file():
            raise ConfigError('自定义 AGI_CHESS_LLM_CHAT 脚本不存在：%s' % SCRIPT)
        return {}
    mod = backend_module()
    errors, missing = [], {}
    circuit_open_err = None
    for side, spec in players.items():
        kind, _, name = spec.partition(':')
        if kind not in KINDS:
            continue
        backend = None
        concrete = None
        side_fatal = None
        session_hash_mismatch = False
        try:
            if kind == 'claude' and digest and (sides or {}).get(side, {}).get('drop_thinking') == 'on':
                raise ConfigError('外部 Claude 执行器不支持 drop_thinking=on')
            model = (models or {}).get(side)
            if not via_chat:
                backend = 'codex' if kind == 'deepseek' else kind
                if kind == 'deepseek':
                    # 旧 DeepSeek 实际走 Codex profile，不应用整盘 HTTP 的 key/回退规则。
                    from . import codex_cli
                    try:
                        table = codex_cli.profile()['provider_table']
                    except (OSError, ValueError, KeyError):
                        raise ConfigError('旧 DeepSeek 的 Codex profile 缺失或无效；请恢复原配置') from None
                    key_name = table.get('env_key')
                    if key_name and not os.environ.get(key_name):
                        errors.append('旧 DeepSeek profile 缺少 API Key：' + key_name)
            elif model is None and kind == 'codex' and not name.startswith('gpt-'):
                backend = 'codex'  # 别名解析之前先检查 CLI，dry-run 则完全不解析。
            else:
                model = model or model_id(kind, name)
                try:
                    backend, concrete = mod.route(model)
                except mod.ChatError as e:
                    raise ConfigError(str(e)) from e
                if backend not in _KIND_BACKENDS[kind]:
                    raise ConfigError('%s: 棋手不能使用路由到 %s 的模型 %r' % (kind, backend, model))
            sid = (sessions or {}).get(side)
            if via_chat and sid:
                sdir = sessions_dir.get(sid) if isinstance(sessions_dir, dict) else sessions_dir
                try:
                    saved = json.loads((sessions_root(sdir) / (sid + '.json')).read_text())
                except (OSError, ValueError) as e:
                    raise ConfigError('无法检查 llm-chat 会话 %s：%s' % (sid, e)) from e
                if not isinstance(saved, dict) or saved.get('backend') != backend:
                    raise ConfigError('会话 %s 固定渠道 %s，当前配置路由到 %s；请恢复原渠道配置，不能切换续跑' %
                                      (sid, saved.get('backend') if isinstance(saved, dict) else None, backend))
                if backend == 'claude' and saved.get('claude_executor_sha256') != digest:
                    raise ConfigError('会话 %s 的 Claude 执行器不匹配，不能切换续跑' % sid)
                if backend == 'responses' and saved.get('responses_executor_sha256') != responses_digest:
                    session_hash_mismatch = True
                    raise ConfigError('会话 %s 的 Responses 执行器不匹配，不能切换续跑' % sid)
        except (ConfigError, SystemExit) as e:
            if not has_responses:
                raise
            if first_fatal is None:
                first_fatal = e
            side_fatal = e
        if kind == 'responses':
            # 只要外部执行器存在、可执行且（续跑有保存哈希时）执行器 SHA-256 身份匹配，
            # 即使该棋手另有会话缺失/渠道不符等普通配置错误，仍先执行熔断预检。
            pf_model = concrete if (backend == 'responses' and concrete) else None
            if pf_model is None:
                try:
                    _, pf_model = mod.route('responses:' + name)
                except mod.ChatError:
                    pf_model = None
            can_preflight = bool(pf_model) and not (previous_cfg is None and session_hash_mismatch)
            if can_preflight and circuit_open_err is None:
                side_effort = ((sides or {}).get(side) or {}).get('effort')
                try:
                    mod.preflight_responses(pf_model, effort=side_effort)
                except mod.CircuitOpen as e:
                    circuit_open_err = e
                except mod.ChatError as e:
                    if isinstance(e.detail, dict) and e.detail.get('kind') == 'circuit_open':
                        circuit_open_err = e
                    else:
                        errors.append(str(e))
            continue
        if side_fatal is not None:
            continue
        if backend == 'claude' and digest:
            continue
        if backend in ('claude', 'codex', 'agy'):
            if not shutil.which(backend):
                errors.append('%s CLI not found in PATH（%s）' % (backend, spec))
                vendor = {'claude': 'anthropic', 'codex': 'openai', 'deepseek': 'deepseek',
                          'gemini': 'google'}.get(kind, '<vendor>')
                if kind == 'agy':
                    vendor = ('google' if name.startswith('gemini-') else
                              'anthropic' if name.startswith('claude-') else '<vendor>')
                missing[spec] = 'openrouter:%s/<model-id>' % vendor
        elif not mod.find_api_key(backend):
            keys = ' / '.join(mod.key_env_names(backend))
            if backend == 'deepseek':
                keys += '（或 API_KEY_OPENROUTER / OPENROUTER_API_KEY）'
            errors.append('缺少 API Key：' + keys)
    if circuit_open_err is not None:
        raise CircuitOpenError(str(circuit_open_err)) from circuit_open_err
    if first_fatal is not None:
        raise first_fatal
    if errors:
        error = ConfigError('；'.join(errors))
        error.missing = missing
        raise error
    out = {}
    if digest:
        out['claude_executor_sha256'] = digest
    if responses_digest:
        out['responses_executor_sha256'] = responses_digest
    return out


def config_error_message(error, argv, module):
    message = str(error)
    missing = getattr(error, 'missing', {})
    if not missing:
        return message
    # 保留全部原参数与重复 side overrides；仅替换缺失棋手。未知映射不猜型号。
    args = list(argv)
    flags = ('--white', '--red', '--black', '--player', '--opp')
    for i, arg in enumerate(args):
        if arg in flags and i + 1 < len(args) and args[i + 1] in missing:
            args[i + 1] = missing[args[i + 1]]
        elif '=' in arg:
            flag, value = arg.split('=', 1)
            if flag in flags and value in missing:
                args[i] = flag + '=' + missing[value]
    if module == 'agi_chess' and args and args[0] == 'play':
        for flag in ('--white', '--black'):
            if not any(x == flag or x.startswith(flag + '=') for x in args) and not (
                    flag == '--white' and any(x == '--red' or x.startswith('--red=') for x in args)):
                if 'claude:opus' in missing:
                    args += [flag, missing['claude:opus']]
    elif module == 'agi_chess.batch' and not any(x == '--player' or x.startswith('--player=') for x in args):
        if 'claude:opus' in missing:
            args += ['--player', missing['claude:opus']]
    legacy = '--protocol=legacy' in args or any(
        arg == '--protocol' and i + 1 < len(args) and args[i + 1] == 'legacy'
        for i, arg in enumerate(args))
    if legacy:
        message += '\nlegacy 协议不能使用 OpenRouter；请恢复原 CLI，或另开 real 协议的新对局。'
    if args and args[0] != 'resume' and not legacy:
        message += ('\n可选 OpenRouter 命令模板（须先把占位项（如 <model-id>）替换成已确认的具体型号；不可原样执行）：\n' +
                    shlex.join(['python3', '-m', module, *args]))
    message += '\nOpenRouter API 另行付费，需配置 API_KEY_OPENROUTER（或 OPENROUTER_API_KEY）；不会自动安装、登录或换渠道。'
    return message
