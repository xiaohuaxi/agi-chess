"""命令行：模型对模型、模型对引擎 / 随机走子，下中国象棋或国际象棋。

    python3 -m agi_chess play --game xiangqi --tag x1 --black random --max-plies 6
    python3 -m agi_chess play --game chess --tag c1 --black engine:maia-1100 --memory notes
    python3 -m agi_chess play --game chess --tag c2 --b effort=high --b memory=session   # 两方分设
    python3 -m agi_chess play --game xiangqi --tag x2 --dry-run                          # 只打印提示，不调模型
    python3 -m agi_chess play --game chess --tag c3 --black engine:maia-1500 --opening random:8 --opening-seed 1
    python3 -m agi_chess resume runs/x1                                                  # 暂停后接着下
    python3 -m agi_chess export runs/x1                                                  # 已结束的盘重新导出棋谱
    python3 -m agi_chess.analyze runs/<tag>                                              # 引擎事后逐手复盘与恶手分析
    python3 -m agi_chess.batch {run,summary}                                             # 多盘批次运行与汇总
    python3 -m agi_chess.quiz {run,judge,report}                                         # 局面题测试、判卷与汇总表输出
    python3 analysis/rating/rate.py report [--boot 10]                                   # 复算等级分与 95% 置信区间

协议 --protocol（默认 real）：real 是「模型就是真实棋手」（design.md 第九节）——每方一段连续会话（memory 默认 session），
  只给局面、轮到谁、对方上一步，不报将军、不给合法着法；默认请棋手在着法之前写出理由（reason=off 关掉）；
  非法着法只告诉它不合法、让它重选（每步最多 retries+1 次，用完判负；real 默认 3 次）；模型调用走 llm-chat（chat.py）。legacy 是改协议之前的提示和调用（claude -p 直调，memory 默认 stateless），
  用来续跑、复现旧实验；旧记录的 config 里没有 protocol，resume 自动按旧的走。
棋手：claude:<模型>（默认 claude:opus）/ codex:<GPT 模型，如 sol 或 gpt-6-sol> / deepseek:<模型，默认 deepseek-v4-pro>
  / agy:<agy models 中的完整 slug> / openrouter:<vendor/model-id> / responses:<完整模型名>（后五种只在 real 下）/ engine:<引擎>[:参数] / random。
  例如 agy:gemini-3.8-flash --effort medium；若 slug 已带思考档位，必须与最终 --effort 或 --w / --b effort 一致。
  OpenRouter 是显式 API 渠道（另行付费），Claude / Codex 的默认写法仍走本机 CLI。
  国际象棋引擎 maia-1100 … maia-1900（lc0，go nodes 1）、stockfish[:elo=N|nodes=N|depth=N|movetime=毫秒]；
  中国象棋引擎 fsf[:nodes=N|depth=N|movetime=毫秒]（Fairy-Stockfish，默认 nodes=1000）。
模型相关变量（公共值用 --变量，一方单设用 --w / --b 变量=值，w 是先走的红方 / 白方）：
  effort medium|high|xhigh|max、memory stateless|notes|session、show、view（逗号分隔）、history（-1 全部 / 0 / N）、
  legal none|list、selfcheck on|off、recite on|off（只有中国象棋）、notes_keep N、session_view full|move、
  lang en|zh（只在 real 下：默认 en 英文提示，zh 保留旧中文提示）、
  reason plain|brief|detailed|off（只在 real 下：着法之前写出说明，en 下默认客观第三人称局面短评以避开安全误拦，
  zh 下保留原中文「用你自己的话写出理由」，导出棋谱时进该步评注；off 只需给出着法）、
  drop_thinking on|off（只在 real、memory=session 下，本地 Claude 与 responses 棋手能开，默认 off：续接时不带此前几轮的思考，
  llm-chat --drop-thinking）。reason 不给时一律 plain（不修饰，2026-09-30 定；之前的默认 brief 可选，和 plain 差别很小、
  数据合并）；detailed 已弃用（2026-09-30：opus 去掉思考 + 详细理由频繁被安全防护拦下），只为复现保留。
  例：--w drop_thinking=on 让白方去掉思考，双方都照默认写理由。
局面怎么呈现：show all|board|pieces|fen|boardpieces（boardpieces 只有中国象棋），和局面题的 --set show 同一套（棋种模块的
  SHOWS）。不给时用棋种默认给法：中国象棋 pieces（只给子力清单）、国际象棋 all（FEN + 字母棋盘），第 4P2 批定的；
  --show all 回到改默认之前的提示（中国象棋棋盘 + 清单 + FEN）。view 是自定义组合，和 show 二选一：同一层（公共 / 一方单设）
  两个都给报错，一方单设的覆盖公共的那个。每方实际用的 show 记在 config 的 sides 里（自定义 view 记 null）。
随机开局 --opening random:N：前 N 个半回合由程序替双方走（引擎浅搜 MultiPV 3、分差 ≤50 厘兵的着法按 --opening-seed 抽），
  开局写进 config、续跑照记录重放；模型只在着法历史里看到这几步。--dry-run 打印的是开局走完后模型方第一步的提示。
记录在 runs/<tag>/（原始 game.jsonl 等默认不入库）：game.jsonl、record.txt、game.pgn（中国象棋是 xqbase PGN）。棋谱里每步带评注
  {[%emt 用时] [%think 思考 token] [%out 输出 token] …}（design.md 第四节）。
暂停（--on-limit pause 时撞额度、连续调不通、--stop-after、停止信号）退出码 3。
--timeout：单次 claude -p 调用的超时秒数（默认 3600），记进 config，resume 沿用（resume --timeout 只改这次续跑）；
  超时 / 调不通各记一条 call_fail。
agy 棋手调用失败：结果里已有本轮答复就直接采用（标 recovered，不重发）；传输类失败按 --agy-retries（默认 2）有上限地
  自动重发；其余（工具、拒答、空正文、包装层错误）以及进程中途被杀都停下，resume --retry-uncertain 显式授权才重发。
codex 棋手整盘调用同样走 fail_closed（0 次自动重发、不走限额等待）：启动前失败或未检出 <turn_aborted> 污染的中断可按
  resume --retry-uncertain 显式授权；若底层 rollout 已写入 <turn_aborted>、外层等待超时、或本半回合合法着法尚未落盘则拒绝解锁。
外部 Claude 执行器（LLM_CHAT_CLAUDE_EXECUTABLE）仅支持仓内 llm-chat 的 real 整盘。结果未决时立即停盘，
  不允许 --retry-uncertain 重发；仅当仓内 llm-chat 确认原始响应为零产出结构化 rate_limit 时，记 call_limit
  核销当次调用并走 --on-limit（wait 等解除重发本次原提示，或 pause 退出码 3 供普通 resume）。续跑需使用原执行器。
--budget-usd N：本次运行新增已知费用软上限（美元，按各后端上报的单轮费用累计；Claude 为订阅标价估算、OpenRouter 为真实计费，
  未报价格的后端按 0 计）。在两步之间检查，已开始的半回合会走完，达到后优雅暂停退出码 3；不写入 config，续跑可自由调整。
--on-limit wait|pause：撞额度时在程序里等到解除接着下（默认，起止各记一条 limit_wait），或按旧行为暂停退出（退出码 3）。
  等待中 Ctrl-C / SIGTERM 马上写 pause 退出（退出码 3），resume 接着下；再按一次强退。
"""
import argparse, importlib, json, math, os, pathlib, random, shutil, subprocess, sys, tempfile, uuid

from . import chat, claude_cli, memory, opening, records, runner

ROOT = pathlib.Path(__file__).resolve().parent.parent
RUNS = ROOT / 'runs'
GAMES = {'xiangqi': 'agi_chess.xiangqi', 'chess': 'agi_chess.chess_'}
EFFORTS = ('low', 'medium', 'high', 'xhigh', 'max')
SIDE_KEYS = {'effort': str, 'memory': str, 'show': str, 'view': str, 'history': int, 'legal': str, 'selfcheck': str,
             'recite': str, 'notes_keep': int, 'session_view': str, 'reason': str, 'drop_thinking': str, 'lang': str,
             'output_format': str}


def game_module(name):
    return importlib.import_module(GAMES[name])


def side_cfg(a, G, overrides, max_plies):
    sc = {k: getattr(a, k) for k in SIDE_KEYS}
    if sc['memory'] is None:
        sc['memory'] = 'session' if a.protocol == 'real' else 'stateless'
    if sc['show'] and sc['view']:
        raise SystemExit('--show 和 --view 二选一')
    own = set()
    for item in overrides or []:
        k, sep, v = item.partition('=')
        if not sep or k not in SIDE_KEYS:
            raise SystemExit('一方单设写成 变量=值，变量是 %s 之一：%r' % ('/'.join(SIDE_KEYS), item))
        sc[k] = SIDE_KEYS[k](v)
        own.add(k)
        if k in ('show', 'view'):                  # 一方单设的呈现方式覆盖公共的那个
            sc['view' if k == 'show' else 'show'] = None
    if {'show', 'view'} <= own:
        raise SystemExit('一方单设里 show 和 view 二选一')
    if not sc['view']:
        sc['show'] = sc['show'] or G.DEFAULT_SHOW
        if sc['show'] not in G.SHOWS:
            raise SystemExit('show 只能是 %s，收到 %r' % ('/'.join(G.SHOWS), sc['show']))
        sc['view'] = G.SHOWS[sc['show']]
    sc['view'] = sc['view'].split(',') if isinstance(sc['view'], str) else sc['view']
    for v in sc['view']:
        if v not in G.VIEWS:
            raise SystemExit('不认识的 view：%s（可选 %s）' % (v, ','.join(G.VIEWS)))
    checks = {'effort': EFFORTS, 'memory': memory.MODES, 'legal': ('none', 'list'), 'selfcheck': ('on', 'off'),
              'recite': ('on', 'off'), 'session_view': ('full', 'move')}
    for k, allowed in checks.items():
        if sc[k] not in allowed:
            raise SystemExit('%s 只能是 %s，收到 %r' % (k, '/'.join(allowed), sc[k]))
    if sc['recite'] == 'on' and not G.RECITE:
        raise SystemExit('这种棋还没有复述打分，recite 只能 off')
    sc['max_plies'] = max_plies
    if a.protocol == 'real':
        # 旧协议的 config 里没有这两项，保持逐字不变
        if sc['legal'] != 'none' or sc['session_view'] != 'full':
            raise SystemExit('real 协议下不给合法着法（legal=none）、每步都给完整局面（session_view=full）；要用请 --protocol legacy')
        sc['protocol'] = 'real'
        sc['retries'] = a.retries
        # 续接时去掉此前几轮的思考（llm-chat --drop-thinking），默认关；只有 Claude 棋手能开，在 build_cfg 里按棋手查
        sc['drop_thinking'] = sc['drop_thinking'] or 'off'
        if sc['drop_thinking'] not in ('on', 'off'):
            raise SystemExit('drop_thinking 只能是 on/off，收到 %r' % sc['drop_thinking'])
        if sc['drop_thinking'] == 'on' and sc['memory'] != 'session':
            raise SystemExit('drop_thinking=on 只对连续会话（memory=session）有意义，收到 memory=%s' % sc['memory'])
        # 着法之前写理由（用户 2026-09-29 定要写）；不给时一律「不修饰」plain（用户 2026-09-30 定，之前的默认 brief「简短」
        # 保留可选、两者不当变量）。detailed「详细」已弃用：opus 去掉此前思考 + 详细时频繁被安全防护拦下，
        # 用户定不改措辞绕，只为复现保留，显式给了照给的
        if sc['reason'] is None:
            sc['reason'] = 'plain'
        if sc['reason'] == 'on':
            raise SystemExit('reason 现在分 plain（不修饰）/ brief（简短）/ detailed（详细，已弃用）/ off，不再收 on；不给时 plain')
        if sc['reason'] not in memory.REASONS:
            raise SystemExit('reason 只能是 %s，收到 %r' % ('/'.join(memory.REASONS), sc['reason']))
        sc['lang'] = sc['lang'] or 'en'
        if sc['lang'] not in memory.LANGS:
            raise SystemExit('lang 只能是 %s，收到 %r' % ('/'.join(memory.LANGS), sc['lang']))
        if sc['output_format'] is None:
            sc['output_format'] = 'text'
        if sc['output_format'] not in memory.OUTPUT_FORMATS:
            raise SystemExit('output_format 只能是 %s，收到 %r' % ('/'.join(memory.OUTPUT_FORMATS), sc['output_format']))
        if sc['recite'] == 'on' and sc['lang'] == 'en':
            raise SystemExit('recite=on 仅在中文提示（--lang zh）下可用')
        if sc['recite'] == 'on' and memory.is_json(sc):
            raise SystemExit('recite=on 仅在 text 输出格式下可用')
    else:
        for k in ('reason', 'drop_thinking', 'lang', 'output_format'):     # 旧协议的 config 里没有这四项，保持逐字不变
            if sc.pop(k) is not None:
                raise SystemExit('%s 只在 real 协议下可用' % k)
    return sc


def check_player(G, spec, protocol='legacy'):
    kind = runner.player_kind(spec)
    if kind == 'gemini':
        raise chat.ConfigError('新对局不再接受 gemini: 前缀，请改为 agy:' + spec.partition(':')[2])
    if kind == 'claude' and ':' in spec and spec.split(':', 1)[1]:
        return
    if kind in ('codex', 'deepseek') and protocol == 'real':
        return
    if kind in ('agy', 'openrouter', 'responses') and protocol == 'real' and ':' in spec:
        chat.model_id(kind, spec.split(':', 1)[1])
        return
    if kind == 'random' and spec == 'random':
        return
    if kind == 'engine' and ':' in spec:
        try:
            G.engine_spec(spec.split(':', 1)[1])    # 参数不对在这里报错
        except ValueError as e:
            raise SystemExit(str(e))
        return
    raise SystemExit('棋手写成 claude:<模型> / codex:<模型> / deepseek[:<模型>] / agy:<完整 slug> / openrouter:<vendor/model-id> / responses:<完整模型名>'
                     '（后五种只在 real 协议下）/ '
                     'engine:<引擎>[:参数] / random，收到 %r' % spec)


def commit():
    try:
        out = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True)
        dirty = subprocess.run(['git', '-C', str(ROOT), 'status', '--porcelain', '--', 'agi_chess'],
                               capture_output=True, text=True).stdout.strip()
        return out.stdout.strip() + ('-dirty' if dirty else '')
    except Exception as e:                       # 只是记进 config
        return '? (%s)' % e


def default_retries(protocol):
    """一步里能重选几次（不含第一次）。real 下一手棋最多 3 次、第 3 次仍非法判负（用户 2026-09-29 定，本项目自定的赛制，
    不是任何正式规则）；legacy 保持改之前的 4 次，旧实验照旧复现。已开局的记录续跑按 config 里记的值，不受影响。"""
    return 2 if protocol == 'real' else 3


def cap_margin(a, players):
    """满半回合上限怎么算（--cap-rule）：返回判胜的厘兵领先门槛，判和返回 None。auto（默认）：real 协议下有引擎一方的对局
    按引擎评分判（用户 2026-10-04 定：对引擎的棋力评测里到上限判和的盘太多、结论只能给范围），模型对模型、随机走子、
    legacy 照旧判和。eval 只在 real、且有引擎一方时可用；draw 回到以前的判和（复现旧批次）。"""
    rule = getattr(a, 'cap_rule', 'auto') or 'auto'
    has_engine = any(runner.player_kind(p) == 'engine' for p in players.values())
    if rule == 'draw':
        return None
    if rule == 'eval' and not (a.protocol == 'real' and has_engine):
        raise SystemExit('--cap-rule eval 只用于 real 协议下有引擎一方的对局')
    return runner.CAP_MARGIN if a.protocol == 'real' and has_engine else None


def build_cfg(a):
    G = game_module(a.game)
    if a.retries is None:
        a.retries = default_retries(a.protocol)
    players = {'w': a.red or a.white or 'claude:opus', 'b': a.black or 'claude:opus'}
    for s in 'wb':
        if players[s] == 'deepseek':
            players[s] = 'deepseek:' + chat.DEEPSEEK_DEFAULT
        check_player(G, players[s], a.protocol)
    sides = {'w': side_cfg(a, G, a.w, a.max_plies), 'b': side_cfg(a, G, a.b, a.max_plies)}
    for side, spec in players.items():
        kind, _, name = spec.partition(':')
        chat.check_effort(kind, name, sides[side]['effort'], side)
    if a.dry_run:
        for s in 'wb':
            kind = runner.player_kind(players[s])
            if memory.is_json_schema(sides[s]) and kind in runner.MODEL_KINDS and kind != 'responses':
                raise chat.ConfigError('output_format=json-schema 仅支持 responses: 棋手，不支持 %s（%s）' % (
                    kind, players[s]))
        executors = {}
    else:
        executors = chat.preflight(players, via_chat=a.protocol == 'real', sides=sides) or {}
    margin = cap_margin(a, players)
    if margin:
        for s in 'wb':
            sides[s]['cap_margin'] = margin        # 系统提示里的规则跟着写（棋手事先知道赛制）
    for s in 'wb':
        kind = runner.player_kind(players[s])
        # 去掉此前思考仅本地 Claude 与 responses 棋手支持（codex 不支持，DeepSeek 本来就不回传思考）；引擎、随机不看这一项
        if sides[s].get('drop_thinking') == 'on' and kind in runner.MODEL_KINDS and kind not in ('claude', 'responses'):
            raise SystemExit('%s（%s）不能开 drop_thinking：只有本地 Claude 与 responses 棋手支持去掉此前思考；只给一方开用 --w / --b '
                             'drop_thinking=on' % (G.SIDES[s], players[s]))
    cfg = {'game': a.game, 'tag': a.tag, 'players': players, 'sides': sides, 'retries': a.retries,
           'max_plies': a.max_plies, 'seed': a.seed if a.seed is not None else random.randrange(10 ** 9),
           'forfeit': runner.FORFEIT_NOTE, 'timeout': a.timeout}
    if margin:
        cfg['adjudicate'] = {'margin': margin}
    if isinstance(executors, dict):
        cfg.update(executors)
    elif executors:
        cfg['claude_executor_sha256'] = executors
    cfg['system'] = {s: G.system_prompt(s, sides[s], memory.system_text(sides[s])) for s in 'wb'}
    models = [s for s in 'wb' if runner.player_kind(players[s]) in runner.MODEL_KINDS]
    if a.protocol == 'real':
        cfg['protocol'] = 'real'
        cfg['backend'] = 'llm-chat'
        cfg['models'] = {}
        for s in models:
            kind, name = players[s].split(':', 1)
            if kind == 'deepseek' and sides[s]['effort'] not in chat.DEEPSEEK_EFFORTS:
                raise SystemExit('DeepSeek 只有 %s 三档思考，收到 %r' % ('/'.join(chat.DEEPSEEK_EFFORTS), sides[s]['effort']))
            cfg['models'][s] = (name if a.dry_run and kind == 'codex' and not name.startswith('gpt-')
                                else chat.model_id(kind, name))
        cfg['llm_chat'] = chat.script_info()
        # 会话记录随对局目录走（重启、换机后仍能续接）；路径相对对局目录，.gitignore 忽略 .llm-chat/
        cfg['llm_chat_sessions'] = runner.SESSIONS_SUBDIR
        if any(runner.player_kind(players[s]) in chat.AGY_KINDS for s in models):
            # agy 传输类失败：先取回已生成的答复（不重发），否则每方每半回合最多自动重发 agy_retries 次（design.md）
            if a.agy_retries < 0:
                raise SystemExit('--agy-retries 不能是负数')
            cfg['agy_retries'] = a.agy_retries
            cfg['agy_recover'] = True
        cfg['commands'] = {s: chat.shown(cfg['models'][s], sides[s]['effort'], sides[s]['drop_thinking'] == 'on',
                                         json_schema=memory.is_json_schema(sides[s]))
                           for s in models}
    else:
        cfg['commands'] = {s: claude_cli.shown(claude_cli.command(players[s].split(':', 1)[1], sides[s]['effort'], '-'))
                           for s in models}
    cfg['engines'] = {s: G.engine_spec(players[s].split(':', 1)[1])
                      for s in 'wb' if runner.player_kind(players[s]) == 'engine'}
    return G, cfg


def _is_budget_flag(opt):
    return opt.startswith('--bu') and '--budget-usd'.startswith(opt)


def _strip_budget_argv(argv):
    """记录 config.argv 时剥离单次运行预算参数（含 argparse 允许的 --bu... 缩写及 = 写法），保留独立 --b。"""
    out, i = [], 0
    while i < len(argv):
        tok = argv[i]
        if tok == '--':
            out.extend(argv[i:])
            break
        if _is_budget_flag(tok):
            i += 2
            continue
        opt, eq, _ = tok.partition('=')
        if eq and _is_budget_flag(opt):
            i += 1
            continue
        out.append(tok)
        i += 1
    return out


def parse_budget_usd(value, flag='--budget-usd'):
    if value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise SystemExit('%s 必须是有限正数（美元），收到 %r' % (flag, value))
    if not math.isfinite(v) or v <= 0:
        raise SystemExit('%s 必须是有限正数（美元），收到 %r' % (flag, value))
    return v


def play_stoppable(ctx, a, budget_usd=None):
    """下一盘：按 --on-limit 设撞额度的行为，装停止信号处理（等额度时 Ctrl-C / SIGTERM 能马上停下写 pause）。"""
    claude_cli.LIMIT_MODE = a.on_limit
    restore = claude_cli.install_stop_handlers()
    try:
        args = (ctx, a.stop_after, a.stop_file) if budget_usd is None else (ctx, a.stop_after, a.stop_file, budget_usd)
        return 0 if runner.play(*args) else 3
    finally:
        restore()


def add_opening(a, G, cfg):
    """--opening random:N：生成开局写进 config（生成一次，续跑不重抽）。"""
    try:
        n = opening.parse_mode(a.opening)
    except ValueError as e:
        raise SystemExit(str(e))
    if not n:
        return
    if n >= a.max_plies:
        raise SystemExit('开局半回合数 %d 要小于 --max-plies %d' % (n, a.max_plies))
    seed = a.opening_seed if a.opening_seed is not None else random.randrange(10 ** 9)
    cfg['opening'] = opening.generate(G, a.game, n, seed)


def dry_run_position(G, cfg, tmp):
    """--dry-run：走完随机开局；轮到的若不是模型、另一方是模型，就让这一方（引擎 / 随机）真走一步，
    好打印模型方真正的第一步提示。记录写在临时目录里，用完就删。返回 (要打印提示的那一方, ctx)。"""
    ctx = runner.new_ctx(G, cfg, tmp)
    st = ctx['st']
    for mv in opening.moves_of(cfg):
        G.push(st, mv)
    side = G.turn(st)
    kind = runner.player_kind(cfg['players'][side])
    if kind not in runner.MODEL_KINDS and runner.player_kind(cfg['players'][runner.other(side)]) in runner.MODEL_KINDS \
            and G.ending(st) is None:
        if kind == 'engine':
            ctx['engines'][side] = runner.Engine(G.engine_spec(cfg['players'][side].split(':', 1)[1])).start()
        try:
            moves = G.legal(st)
            mv = runner.TURNS[kind](ctx, side, moves, G.banned(st, moves))[0]
        finally:
            for eng in ctx['engines'].values():
                eng.close()
        G.push(st, mv)
        side = runner.other(side)
    return side, ctx


def _circuit_open_pause(err):
    print('外部 Responses 执行器通道熔断已开启（预检未派发请求，不计拒答或判负），已安全暂停：%s' % err)
    return 3


def cmd_play(a):
    budget_usd = parse_budget_usd(getattr(a, 'budget_usd', None))
    try:
        G, cfg = build_cfg(a)
    except chat.CircuitOpenError as e:
        return _circuit_open_pause(e)
    add_opening(a, G, cfg)
    if a.dry_run:
        for s in 'wb':
            print('== 系统提示（%s，%s）==\n%s\n' % (G.SIDES[s], cfg['players'][s], cfg['system'][s]))
        with tempfile.TemporaryDirectory() as tmp:
            side, ctx = dry_run_position(G, cfg, tmp)
        sc = cfg['sides'][side]
        what = '随机开局 %d 个半回合之后' % len(cfg['opening']['moves']) if cfg.get('opening') else '开局'
        print('== %s，%s第一步的用户提示（%s）==\n%s' % (what, G.SIDES[side], cfg['players'][side],
                                               G.render(ctx['st'], sc) + '\n\n' + memory.ask(sc)))
        if cfg['sides']['w'] != cfg['sides']['b']:
            other_side = runner.other(side)
            other_sc = cfg['sides'][other_side]
            print('\n== %s，%s用户提示格式预览（同当前%s局面，%s）==\n%s' % (
                what, G.SIDES[other_side], G.SIDES[side], cfg['players'][other_side],
                G.render(ctx['st'], other_sc) + '\n\n' + memory.ask(other_sc)))
        return 0
    if not a.tag:
        raise SystemExit('要 --tag')
    run_dir = (pathlib.Path(a.out) if a.out else RUNS) / a.tag
    if (run_dir / 'game.jsonl').exists():
        raise SystemExit('%s 已有记录，换个 --tag 或用 resume' % run_dir)
    if run_dir.exists() and any((run_dir / f).exists() for f in (
            'game.pgn', 'analysis.jsonl', 'analysis-summary.json', 'summary.json', 'summary.md', 'judged.jsonl', 'report.txt')):
        raise SystemExit('%s 已有已入库或已导出的记录，请换个 --tag' % run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    try:
        with runner.game_lock(str(run_dir)):
            if (run_dir / 'game.jsonl').exists():
                raise SystemExit('%s 已有记录，换个 --tag 或用 resume' % run_dir)
            cfg['claude_version'] = claude_cli.version()
            cfg['commit'] = commit()
            cfg['argv'] = _strip_budget_argv(sys.argv)
            cfg['claude_cwd'] = os.path.join(os.path.realpath(tempfile.gettempdir()), 'agi-chess-cwd',
                                             '%s-%s' % (a.tag, uuid.uuid4().hex[:8]))
            ctx = runner.new_ctx(G, cfg, str(run_dir))
            ctx['_locked'] = True
            runner.log(ctx, {'type': 'config', 'cfg': cfg})
            return play_stoppable(ctx, a, budget_usd=budget_usd)
    except runner.GameLocked as e:
        print(e)
        return 3


def resolve_session_sources(ctx):
    """只读解析本盘各 llm-chat 会话 JSON 所在目录（sid -> Path），不建目录不写盘。
    已记 llm_chat_sessions 的盘固定用该目录；未记的旧盘逐个 sid 优先取对局目录已有文件，否则取全局状态目录。"""
    cfg = ctx['cfg']
    sids = sorted(set(ctx['sessions'].values()))
    if cfg.get('backend') != 'llm-chat' or not sids:
        return {}
    explicit = ctx.get('chat_sessions')
    if explicit:
        root = chat.sessions_root(explicit)
        return {sid: root for sid in sids}
    src = chat.sessions_root(None)
    dst = pathlib.Path(runner.sessions_dir(ctx['dir'], runner.SESSIONS_SUBDIR))
    return {sid: (dst if (dst / ('%s.json' % sid)).is_file() else src) for sid in sids}


def migrate_sessions(ctx):
    """旧盘的 llm-chat 会话记录在状态目录（~/.local/state/llm-chat/sessions）；续跑时若本盘当前会话的记录都在，
    复制进对局目录并记一条 llm_chat_sessions，之后以对局目录为准。只复制会话记录 JSON：CLI 运行目录不动，
    Claude 会话记录路径、agy / codex 后端会话都不受影响。原文件保留不删；目标文件已存在时不倒退覆盖；缺任何一份就不迁移（preflight 照旧报缺）。"""
    cfg = ctx['cfg']
    if cfg.get('backend') != 'llm-chat' or ctx.get('chat_sessions') or not ctx['sessions']:
        return
    sources = resolve_session_sources(ctx)
    sids = sorted(sources)
    if not all((sources[sid] / ('%s.json' % sid)).is_file() for sid in sids):
        return
    dst = pathlib.Path(runner.sessions_dir(ctx['dir'], runner.SESSIONS_SUBDIR))
    dst.mkdir(parents=True, exist_ok=True, mode=0o700)
    copied = 0
    for sid in sids:
        target = dst / ('%s.json' % sid)
        if sources[sid] == dst or target.is_file():
            continue
        tmp = dst / ('.%s.%d.%s.json.tmp' % (sid, os.getpid(), uuid.uuid4().hex[:8]))
        try:
            shutil.copy2(sources[sid] / ('%s.json' % sid), tmp)
            os.replace(tmp, target)
            copied += 1
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    runner.log(ctx, {'type': 'llm_chat_sessions', 'dir': runner.SESSIONS_SUBDIR, 'migrated': sids})
    ctx['chat_sessions'] = str(dst)
    if copied:
        print('已把 %d 份 llm-chat 会话记录复制进 %s（之后以这里为准）' % (copied, dst))


_CODEX_DENY_HINTS = {
    'uncommitted_legal': '本半回合已收到合法着法但尚未完成落盘，禁止 --retry-uncertain 重发；请核查原始记录并人工处理。',
    'tool_call': '该 codex 会话底层 rollout 检出工具调用记录，已按工具尝试锁盘，禁止 --retry-uncertain 续跑。',
    'codex_aborted': '该 codex 会话底层已写入 <turn_aborted>，上下文已被中断记录污染，禁止 --retry-uncertain 续跑；请保留原始记录并另开新盘。',
    'outer_timeout': '外层等待超时，无法确认子进程状态，禁止 --retry-uncertain。',
    'rollout_unreadable': '本地 codex rollout 存在但读取失败，无法核验工具与中断状态，禁止 --retry-uncertain。',
}

_RESPONSES_DENY_HINTS = {
    'uncommitted_legal': '本半回合已收到合法着法但尚未完成落盘，禁止 --retry-uncertain 重发；请核查原始记录并人工处理。',
    'tool_call': '本次调用记录包含工具尝试证据，已锁盘，禁止 --retry-uncertain 续跑。',
    'refusal': '本次调用记录包含拒答证据，已锁盘，禁止 --retry-uncertain 续跑。',
    'outer_timeout': '外层等待超时，无法确认子进程状态，禁止 --retry-uncertain。',
    'committed_desync': '底层 Responses 会话已提交本轮（或 call_fail 已含提交证据），存在两阶段失步，禁止 --retry-uncertain 重发；请核查原始记录。',
    'session_desync': '底层 Responses 会话状态或历史轮次不匹配（首轮要求 exists=False 且 turns=0，续接要求 exists=True 且 turns == expected_turn - 1），禁止 --retry-uncertain；请核查原始记录。',
    'inspect_failed': '无法通过 inspect_session 只读核查底层 Responses 会话状态（文件损坏或执行器不可查），禁止 --retry-uncertain。',
    'missing_metadata': '缺少预知的 responses_session_id 或 expected_turn 元数据，无法核查提交状态，禁止 --retry-uncertain。',
}


def _print_uncertain_hint(event, info, run_dir, retry_requested):
    if info.get('provider') == 'responses':
        deny = info.get('deny')
        if deny in _RESPONSES_DENY_HINTS:
            print(_RESPONSES_DENY_HINTS[deny])
        elif not retry_requested and event:
            if event.get('reason') == 'circuit_open' and event.get('dispatched') is False:
                print('外部 Responses 执行器熔断器已打开（未派发请求），请先排查并解除熔断后，再用 '
                      'python3 -m agi_chess resume %s --retry-uncertain 继续。' % run_dir)
            elif event.get('reason') == 'circuit_open':
                print('外部 Responses 执行器熔断器已打开（派发状态待核验，inspect_session 证实本轮尚未提交）；请先排查并解除熔断后，'
                      '再用 python3 -m agi_chess resume %s --retry-uncertain 继续。' % run_dir)
            elif event.get('dispatched') is False:
                print('调用在派发前失败（未触碰底层会话），排查环境后可用 '
                      'python3 -m agi_chess resume %s --retry-uncertain 继续。' % run_dir)
            else:
                print('Responses 会话调用结果待核验（inspect_session 证实本轮尚未提交）；确认当前无残留活跃执行器进程并排查原因后，'
                      '可用 python3 -m agi_chess resume %s --retry-uncertain 显式授权重发。' % run_dir)
        elif retry_requested:
            print('当前 Responses 锁不满足 --retry-uncertain 解锁条件，禁止续跑；请核查原始记录。')
        return
    if info.get('provider') == 'codex':
        deny = info.get('deny')
        if deny in _CODEX_DENY_HINTS:
            print(_CODEX_DENY_HINTS[deny])
        elif not retry_requested and event:
            if event.get('dispatched') is False:
                print('调用在启动 codex 前失败（未触碰会话），排查环境后可用 '
                      'python3 -m agi_chess resume %s --retry-uncertain 继续。' % run_dir)
            else:
                note = '（未找到本地 codex rollout，无法确认底层是否写入 <turn_aborted>）' if info.get('rollout_missing') else ''
                print('codex 会话调用结果不确定，默认禁止续跑%s；确认接受可能重复提交或残留思考的风险后，'
                      '可用 python3 -m agi_chess resume %s --retry-uncertain 显式授权（正式实验建议作废重开）。'
                      % (note, run_dir))
        elif retry_requested:
            print('当前 codex 锁不满足 --retry-uncertain 解锁条件，禁止续跑；请核查原始记录。')
        return
    if not retry_requested and event:
        print('这次是%s，可以显式授权重发：python3 -m agi_chess resume %s --retry-uncertain'
              '（上次请求可能已在后端执行，会话里可能多一条重复提示）' % (
                  '传输类失败' if event['reason'] == 'transport' else '调用中途进程中断', run_dir))


def preflight_resume(ctx, resolved):
    cfg = ctx['cfg']
    for side, spec in cfg['players'].items():
        kind, _, name = spec.partition(':')
        chat.check_effort(kind, cfg.get('models', {}).get(side, name), cfg['sides'][side]['effort'], side)
    chat.preflight(cfg['players'], cfg.get('models'), ctx['sessions'], cfg.get('backend') == 'llm-chat',
                   sessions_dir=resolved, sides=cfg['sides'], previous_cfg=cfg)


def cmd_resume(a):
    budget_usd = parse_budget_usd(getattr(a, 'budget_usd', None))
    run_dir = pathlib.Path(a.dir)
    log_path = run_dir / 'game.jsonl'
    if not log_path.exists():
        if (run_dir / 'game.pgn').exists():
            raise SystemExit('%s 下没有原始对局记录 game.jsonl（公开仓仅入库导出的 game.pgn），无法续跑' % run_dir)
        raise SystemExit('%s 下没有对局记录 game.jsonl' % run_dir)
    try:
        with runner.game_lock(str(run_dir)):
            cfg = records.read(log_path)[0]['cfg']
            G = game_module(cfg['game'])
            ctx = runner.load(G, str(run_dir))
            ctx['_locked'] = True
            if ctx['end']:
                raise SystemExit('这盘已经结束：%s' % json.dumps(ctx['end'], ensure_ascii=False))
            if ctx.get('refusal'):
                print('这盘已有拒答拦截记录，已终止；禁止自动续跑，请向用户回报。')
                return 3
            if ctx.get('tool_call'):
                print(runner.TOOL_MESSAGE)
                return 3
            resolved = ctx.get('chat_sessions') or resolve_session_sources(ctx)
            if ctx.get('uncertain') and not a.retry_uncertain:
                event, info = runner.retry_decision(ctx, sessions_dir=resolved)
                print(runner.UNCERTAIN_MESSAGE)
                _print_uncertain_hint(event, info, run_dir, False)
                return 3
            if not ctx.get('uncertain') and a.retry_uncertain:
                print('没有可明确关联的未完成或失败调用，不能授权重试。')
                return 3
            if a.agy_retries is not None:
                if a.agy_retries < 0:
                    raise SystemExit('--agy-retries 不能是负数')
                ctx['agy_retries'] = a.agy_retries
            preflight_resume(ctx, resolved)
            if ctx.get('uncertain'):
                event, info = runner.retry_decision(ctx, sessions_dir=resolved)
                if event:
                    migrate_sessions(ctx)
                    event, info = runner.retry_decision(ctx)
                if not event:
                    print(runner.UNCERTAIN_MESSAGE)
                    _print_uncertain_hint(event, info, run_dir, True)
                    return 3
                runner.log(ctx, event)
                ctx['uncertain'] = None
                if event.get('provider') == 'responses':
                    ctx['responses_retry'] = runner.responses_retry_target(event)
            else:
                migrate_sessions(ctx)
            rec = {'type': 'resume', 'ply': len(ctx['st']['moves']), 'commit': commit()}
            if a.agy_retries is not None:                # 只管这次续跑
                rec['agy_retries'] = a.agy_retries
            if a.timeout is not None:                    # 只管这次续跑；下次不给就又沿用 config 里的值
                ctx['cfg']['timeout'] = rec['timeout'] = a.timeout
            if budget_usd is not None:
                rec['budget_usd'] = budget_usd
            runner.log(ctx, rec)
            print('接着下 %s：已走 %d 个半回合' % (cfg['tag'], len(ctx['st']['moves'])))
            return play_stoppable(ctx, a, budget_usd=budget_usd)
    except chat.CircuitOpenError as e:
        return _circuit_open_pause(e)
    except runner.GameLocked as e:
        print(e)
        return 3


def _validate_unfinished_reason(reason):
    if '\r' in reason or '\n' in reason:
        raise SystemExit('--unfinished-reason 不能包含换行符')
    if any(ch in reason for ch in '()（）'):
        raise SystemExit('--unfinished-reason 不能包含中英文括号（阅读器会剥除括号内文字）')
    cleaned = reason.strip()
    if not cleaned:
        raise SystemExit('--unfinished-reason 不能为空')
    return cleaned


def cmd_export(a):
    """按记录重新导出棋谱（带每步元信息），不调模型、不写 game.jsonl。
    默认只允许已结束的盘；传 --unfinished-reason 时显式授权导出未完局。"""
    unfinished_reason = getattr(a, 'unfinished_reason', None)
    if unfinished_reason is not None:
        unfinished_reason = _validate_unfinished_reason(unfinished_reason)
    run_dir = pathlib.Path(a.dir)
    log_path = run_dir / 'game.jsonl'
    if not log_path.exists():
        if (run_dir / 'game.pgn').exists():
            raise SystemExit('%s 已有导出的公开棋谱 game.pgn，底层原始记录 game.jsonl 未随仓入库，无需重新 export' % run_dir)
        raise SystemExit('%s 下没有对局记录 game.jsonl' % run_dir)

    def _do_export():
        cfg = records.read(log_path)[0]['cfg']
        ctx = runner.load(game_module(cfg['game']), str(run_dir))
        if unfinished_reason is not None:
            if ctx['end'] is not None:
                raise SystemExit('%s 已经结束（%s），不能用 --unfinished-reason 覆盖真实结果' % (run_dir, ctx['end']['reason']))
            return runner.write_exports(ctx, unfinished_reason=unfinished_reason)
        if ctx['end'] is None:
            raise SystemExit('%s 还没下完（已走 %d 个半回合），下完再导出（如确需导出未完局，请传 --unfinished-reason）' % (
                run_dir, len(ctx['st']['moves'])))
        return runner.write_exports(ctx)

    if unfinished_reason is not None:
        try:
            with runner.game_lock(str(run_dir)):
                files = _do_export()
        except runner.GameLocked as e:
            raise SystemExit(str(e))
    else:
        files = _do_export()
    print('已重新导出 %s：%s' % (run_dir, '、'.join(sorted(files))))
    return 0


LIMIT_HELP = ('撞额度时：wait（默认）在程序里等到解除再接着下，每次等待的起止记 limit_wait；'
              'pause 是旧行为，写 pause 后退出码 3')
BUDGET_HELP = ('本次运行新增已知费用软上限（美元，有限正数；按后端上报单轮费用累计，未报价格的后端按 0 计）。'
               '两步之间检查，已开始的半回合会走完，达到后优雅暂停退出码 3；不写入 config')


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python3 -m agi_chess', description=__doc__.split('\n')[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('play', help='开一盘')
    p.add_argument('--game', required=True, choices=sorted(GAMES))
    p.add_argument('--tag', help='这盘的名字，记录放在 runs/<tag>/')
    p.add_argument('--out', help='记录的上级目录，默认仓库里的 runs/')
    p.add_argument('--red', help='中国象棋红方（同 --white）')
    p.add_argument('--white', help='国际象棋白方（同 --red）')
    p.add_argument('--black')
    p.add_argument('--protocol', choices=('real', 'legacy'), default='real',
                   help='real（默认）：模型就是真实棋手、走 llm-chat；legacy：改协议之前的提示和 claude -p 直调')
    p.add_argument('--effort', default='medium')
    p.add_argument('--memory', default=None, help='stateless / notes / session；默认 real 下 session、legacy 下 stateless')
    p.add_argument('--show', default=None, help='局面怎么呈现，默认：中国象棋 pieces；国际象棋 all（fen,ascii）；和 --view 二选一')
    p.add_argument('--view', default=None, help='自定义呈现组合（逗号分隔），和 --show 二选一')
    p.add_argument('--history', type=int, default=-1)
    p.add_argument('--legal', default='none')
    p.add_argument('--selfcheck', default='off')
    p.add_argument('--recite', default='off')
    p.add_argument('--notes-keep', dest='notes_keep', type=int, default=1)
    p.add_argument('--session-view', dest='session_view', default='full')
    p.add_argument('--lang', default=None, help='提示词语言（只在 real 下）：en（默认，英文提示）或 zh（保留旧中文提示）')
    p.add_argument('--output-format', dest='output_format', choices=memory.OUTPUT_FORMATS, default=None,
                   help='回复输出格式（只在 real 下）：text（默认）/ json（Prompt 级严格 JSON）/ '
                        'json-schema（原生严格 JSON Schema，仅支持 responses: 棋手）；单方覆盖用 --w / --b output_format=...')
    p.add_argument('--reason', default=None, help='plain（默认）：着法之前写出说明（en 为客观第三人称局面短评，zh 为原中文写理由）；'
                   'brief：同上但更简短；off：只需给出着法；detailed：写详细说明，已弃用（易被安全防护拦下），只为复现保留')
    p.add_argument('--drop-thinking', dest='drop_thinking', default=None,
                   help='on：续接时不带此前几轮的思考（llm-chat --drop-thinking，仅限本地 Claude 与 responses）；默认 off')
    p.add_argument('--w', action='append', metavar='变量=值', help='只改先走一方（红 / 白），可重复')
    p.add_argument('--b', action='append', metavar='变量=值', help='只改黑方，可重复')
    p.add_argument('--retries', type=int, default=None,
                   help='一步里还能重选几次（一步最多 retries+1 次，用完判负）；默认 real 2（一步最多 3 次）、legacy 3')
    p.add_argument('--max-plies', dest='max_plies', type=int, default=200)
    p.add_argument('--cap-rule', dest='cap_rule', choices=('auto', 'draw', 'eval'), default='auto',
                   help='满 --max-plies 时怎么判。auto（默认）：real 下有引擎一方的对局按引擎评分判（一方领先 ≥%d 厘兵判胜，'
                   '否则和），其余判和；draw：一律判和（复现旧批次）；eval：同 auto，但不是 real 下有引擎一方的对局就报错' % runner.CAP_MARGIN)
    p.add_argument('--seed', type=int, help='随机走子的种子，默认随机取一个并记进 config')
    p.add_argument('--opening', help='random:N：前 N 个半回合由程序替双方走（随机开局），默认不用')
    p.add_argument('--opening-seed', dest='opening_seed', type=int, help='随机开局的种子，默认随机取一个并记进 config')
    p.add_argument('--stop-after', dest='stop_after', type=int, help='本次最多走几个半回合就暂停（测续跑用）')
    p.add_argument('--budget-usd', dest='budget_usd', type=str, default=None, help=BUDGET_HELP)
    p.add_argument('--timeout', type=int, default=claude_cli.TIMEOUT, help='单次 claude -p 调用的超时秒数，默认 3600')
    p.add_argument('--on-limit', dest='on_limit', choices=('wait', 'pause'), default='wait', help=LIMIT_HELP)
    p.add_argument('--agy-retries', dest='agy_retries', type=int, default=runner.AGY_RETRIES,
                   help='agy 棋手传输类失败（网络中断、超时、服务端错误，且结果里没有可取回的答复）时，每方每个半回合最多'
                   '自动重发几次，默认 %d；0 = 一律停下等人处理。工具、拒答、空正文等永远不重发' % runner.AGY_RETRIES)
    p.add_argument('--dry-run', action='store_true', help='只打印系统提示和第一步提示，不调模型')
    stop_help = '每步之前看这个文件在不在，在就暂停（批量驱动用）'
    p.add_argument('--stop-file', dest='stop_file', help=stop_help)
    r = sub.add_parser('resume', help='按记录接着下')
    r.add_argument('dir')
    r.add_argument('--stop-after', dest='stop_after', type=int)
    r.add_argument('--budget-usd', dest='budget_usd', type=str, default=None, help=BUDGET_HELP)
    r.add_argument('--stop-file', dest='stop_file', help=stop_help)
    r.add_argument('--on-limit', dest='on_limit', choices=('wait', 'pause'), default='wait', help=LIMIT_HELP)
    r.add_argument('--timeout', type=int, help='这次续跑改用的 claude -p 超时秒数（记进 resume 记录），默认沿用 config')
    r.add_argument('--retry-uncertain', '--retry-idle-timeout', dest='retry_uncertain', action='store_true',
                   help='显式授权重发当前半回合唯一未完成的受保护调用（agy 传输类失败/中断，或未污染的 codex 失败/中断）；'
                   '原始记录保留，工具、拒答、外层超时、已写入 <turn_aborted> 的 codex 会话及未落盘合法着法均不解除'
                   '（--retry-idle-timeout 是旧名）')
    r.add_argument('--agy-retries', dest='agy_retries', type=int,
                   help='这次续跑改用的 agy 传输类失败自动重发上限（每方每半回合），默认沿用 config（旧盘 0）')
    e = sub.add_parser('export', help='按记录重新导出棋谱（record.txt / game.pgn，带每步元信息；未完局需传 --unfinished-reason）')
    e.add_argument('dir')
    e.add_argument('--unfinished-reason', dest='unfinished_reason', default=None,
                   help='显式授权导出尚未结束的对局，并提供公开停盘原因（写入 PGN Termination 与 record.txt；不能含换行符或中英文括号）')
    a = ap.parse_args(argv)
    try:
        return {'play': cmd_play, 'resume': cmd_resume, 'export': cmd_export}[a.cmd](a)
    except chat.CircuitOpenError as e:
        return _circuit_open_pause(e)
    except chat.ConfigError as e:
        print(chat.config_error_message(e, sys.argv[1:] if argv is None else argv, 'agi_chess'), file=sys.stderr)
        return 2
