"""中国象棋模块：规则、禁着与终局、着法解析、局面呈现、提示、复述打分、棋谱、引擎参数。

规则判定照搬 jev-study，不自己改棋规（以 pyffish 为准）：
  - 坐标换算、FEN 解析、合法着法、将军、将死 / 困毙、中文记谱、违规分类：主干 games/xiangqi/boards.py；
  - 终局（rule_end / ending）、禁着（banned）、记谱兜底（notation）：分支 archive/duel-web 的 play_xiangqi.py（11d0bf0）；
  - 呈现、历史、提示、自查、复述打分、着法解析（resolve / check_iccs）：同分支的 llm_duel.py。
搬过来时只做了两处改动：函数改成只处理中国象棋（去掉 game 参数），FEN 解析改名 board_of（parse 这个名字留给着法解析）。

胜负：将死、困毙判负；同一局面第三次出现时，一方长将（或按 pyffish 的近似判法长捉）判负，否则判和；
连续一百个半回合没有吃子判和。会因长将 / 长捉当场判负的着法当作非法着法退回（banned）。
"""
import json, os, re, shutil

import pyffish as sf

from . import memory, records

XQ = 'xiangqi'
START = sf.start_fen(XQ)
SIDES = {'w': '红方', 'b': '黑方'}
SIDES_EN = {'w': 'Red', 'b': 'Black'}
ALL_VIEW = 'grid,pieces,fen'       # show=all：棋盘 + 清单 + FEN，第 4P2 批之前的默认给法，旧记录都是它
# 呈现方式（show 档）→ view。整盘对局（cli）和局面题（quiz）共用。boardpieces = all 去掉 FEN 那段（逐字相同）。
SHOWS = {'all': ALL_VIEW, 'board': 'grid', 'pieces': 'pieces', 'fen': 'fen', 'boardpieces': 'grid,pieces'}
DEFAULT_SHOW = 'pieces'           # 第 4P2 批定的默认给法（docs/results/batch4-presentation.md 末节），show=all 回到旧提示
RECITE = True                     # 支持复述打分


def other(side):
    return 'b' if side == 'w' else 'w'


# ---------------------------------------------------------------- 坐标与 FEN（boards.py）
_ICCS = re.compile(r'^([a-i])(\d)([a-i])(\d)$')
_FSF = re.compile(r'^([a-i])(\d+)([a-i])(\d+)$')


def to_fsf(mv):
    """ICCS -> Fairy-Stockfish 着法（横线 +1）。"""
    m = _ICCS.match(mv)
    assert m, ('不是 ICCS 着法', mv)
    return '%s%d%s%d' % (m[1], int(m[2]) + 1, m[3], int(m[4]) + 1)


def from_fsf(mv):
    """Fairy-Stockfish 着法 -> ICCS。"""
    m = _FSF.match(mv)
    assert m, ('不是 Fairy-Stockfish 中国象棋着法', mv)
    y1, y2 = int(m[2]) - 1, int(m[4]) - 1
    assert 0 <= y1 <= 9 and 0 <= y2 <= 9, mv
    return '%s%d%s%d' % (m[1], y1, m[3], y2)


def xy(sq):
    return 'abcdefghi'.index(sq[0]), int(sq[1:])


def sq_of(x, y):
    return 'abcdefghi'[x] + str(y)


def board_of(fen):
    """FEN -> ({格: 棋子字母}, 行棋方 'w'/'b')。大写 = 红。（boards.parse）"""
    parts = fen.split()
    rows = parts[0].split('/')
    assert len(rows) == 10, ('FEN 横线数不对', fen)
    board = {}
    for i, row in enumerate(rows):
        y, x, num = 9 - i, 0, ''
        for ch in row:
            if ch.isdigit():
                num += ch
                continue
            if num:
                x += int(num)
                num = ''
            assert ch.isalpha(), ('FEN 里有不认识的字符', fen)
            board[sq_of(x, y)] = ch
            x += 1
        if num:
            x += int(num)
        assert x == 9, ('FEN 某一行格数不对', fen, row)
    return board, (parts[1] if len(parts) > 1 else 'w')


def board_fen(board):
    """{格: 棋子} -> FEN 第一段。"""
    rows = []
    for y in range(9, -1, -1):
        row, blank = '', 0
        for x in range(9):
            p = board.get(sq_of(x, y))
            if p is None:
                blank += 1
            else:
                if blank:
                    row += str(blank)
                    blank = 0
                row += p
        rows.append(row + (str(blank) if blank else ''))
    return '/'.join(rows)


def key_of(fen):
    """判重复用：只看棋盘、行棋方，忽略步数计数。"""
    return ' '.join(fen.split()[:4])


def is_red(piece):
    return piece.isupper()


def legal_fen(fen):
    return sorted(from_fsf(m) for m in sf.legal_moves(XQ, fen, []))


def in_check_fen(fen):
    return sf.gives_check(XQ, fen, [])


def status(fen):
    """'mate'（受将且无着）/ 'stalemate'（困毙）/ 'check' / 'ok'。"""
    moves = sf.legal_moves(XQ, fen, [])
    chk = sf.gives_check(XQ, fen, [])
    if not moves:
        return 'mate' if chk else 'stalemate'
    return 'check' if chk else 'ok'


# ---------------------------------------------------------------- 中文记谱（boards.py + play_xiangqi.notation）
CN_NAME = {'K': '帅', 'A': '仕', 'B': '相', 'N': '马', 'R': '车', 'C': '炮', 'P': '兵',
           'k': '将', 'a': '士', 'b': '象', 'n': '马', 'r': '车', 'c': '炮', 'p': '卒'}
_RED_NUM = '零一二三四五六七八九'
_BLACK_NUM = '０１２３４５６７８９'


def pgn_move(fen, mv):
    """PGN 用的中文纵线记谱，照 xqbase《中国象棋电脑应用规范(二)：着法表示》第四节（www.xqbase.com/protocol/cchess_move.htm），
    任何局面都写得出、且无歧义。只是记谱格式，不涉及棋规（着法合法与否由 pyffish 判）。
      - 数字：红方纵线从红方右手起「一」到「九」，黑方从黑方右手起全角「１」到「９」；进退格数同样红汉字、黑全角。
      - 车马炮同一纵线两个：「前」「后」代替纵线号（前车进一）；仕相同线不写前后，照常写纵线号（能退的在前、能进的在后，不会混）。
      - 兵卒（前 = 朝对方底线的方向）：
        一条纵线上两个 →「前」「后」；三个 →「前」「中」「后」；四五个 → 从前往后「一」「二」「三」「四」「五」；
        有两条纵线各有两个以上 → 这两条线上的兵一起编号「一」到「五」：先按纵线号从小到大（即走棋方的右边先），
        同一线从前到后；其余纵线上的兵不参与编号、照常写（原文例局：四线、六线各两兵，四线前兵为「一兵」，六线后兵为「四兵」，
        五线单兵仍写「兵五进一」）。原文说明里「即先看最左边一列」和「先从右到左」及例局不符，以例局为准。
      - 黑方编号用的「一二三四五」和「前中后」一样仍写汉字（原文：例局红黑互换写作「一卒平５」）。
    同一纵线同种子数：车马炮最多两个，兵卒最多五个；兵卒同时有两条多兵纵线时最多各 2+2 或 3+2，不会有三条。"""
    board, _ = board_of(fen)
    fr, to = mv[:2], mv[2:4]
    p = board[fr]
    red, kind = is_red(p), p.lower()
    (x1, y1), (x2, y2) = xy(fr), xy(to)
    num = _RED_NUM if red else _BLACK_NUM
    fnum = (lambda x: 9 - x) if red else (lambda x: x + 1)
    ahead = (lambda y: -y) if red else (lambda y: y)        # 排序键：越靠前（越接近对方底线）越小
    name = CN_NAME[p]
    head = name + num[fnum(x1)]
    if kind in 'rncp':
        files = {}
        for sq, q in board.items():
            if q == p:
                files.setdefault(xy(sq)[0], []).append(xy(sq)[1])
        mine = sorted(files[x1], key=ahead)
        multi = sorted((x for x, ys in files.items() if len(ys) >= 2), key=fnum)
        if kind == 'p' and len(multi) >= 2 and x1 in multi:
            order = [(x, y) for x in multi for y in sorted(files[x], key=ahead)]
            head = '一二三四五'[order.index((x1, y1))] + name
        elif len(mine) == 2:
            head = '前后'[mine.index(y1)] + name
        elif len(mine) == 3:
            head = '前中后'[mine.index(y1)] + name
        elif len(mine) >= 4:
            head = '一二三四五'[mine.index(y1)] + name
    dy = (y2 - y1) * (1 if red else -1)
    op = '平' if dy == 0 else ('进' if dy > 0 else '退')
    dest = abs(dy) if (kind in 'rcpk' and dy != 0) else fnum(x2)
    return head + op + num[dest]


def notation(fen, mv):
    """中文记谱。采用仓内自研的 xqbase 规范中文纵线记谱（pgn_move），任何局面都写得出且无歧义。"""
    try:
        return pgn_move(fen, mv)
    except Exception:
        return mv


def cn_notation(fen, mv):
    """兼容旧别名，使用自研 pgn_move 实现。"""
    return pgn_move(fen, mv)


def cn_text(fen, mv):
    """兼容旧别名，使用自研 pgn_move 实现。"""
    return pgn_move(fen, mv)


# ---------------------------------------------------------------- 违规分类（boards.violation 的中国象棋分支）
VIOLATIONS = {
    'own': '目标格有己方子', 'shape': '不合这个子的走法', 'palace': '出九宫', 'river': '相过河',
    'eye': '塞象眼', 'leg': '蹩马腿', 'jump': '越子', 'screen0': '炮吃子没有炮架', 'screen2': '炮隔两个以上的子吃子',
    'pawn_side': '兵未过河就横走', 'pawn_back': '兵后退', 'facing': '走完帅将照面', 'self_check': '走完自己被将',
}


def _between(a, b):
    (x1, y1), (x2, y2) = xy(a), xy(b)
    dx, dy = x2 - x1, y2 - y1
    if not (dx == 0 or dy == 0 or abs(dx) == abs(dy)):
        return None
    n = max(abs(dx), abs(dy))
    sx, sy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
    return [sq_of(x1 + sx * i, y1 + sy * i) for i in range(1, n)]


def _in_palace(sq, red):
    x, y = xy(sq)
    return 3 <= x <= 5 and (y <= 2 if red else y >= 7)


def violation(fen, mv):
    """行棋方走 mv 犯了哪条规则：返回 VIOLATIONS 里的键，合法返回 None。起点必须是行棋方的子。"""
    board, stm = board_of(fen)
    fr, to = mv[:2], mv[2:4]
    p = board.get(fr)
    assert p is not None and is_red(p) == (stm == 'w'), ('起点不是行棋方的子', fen, mv)
    red, kind = is_red(p), p.lower()
    tgt = board.get(to)
    if tgt is not None and is_red(tgt) == red:
        return 'own'
    (x1, y1), (x2, y2) = xy(fr), xy(to)
    dx, dy = x2 - x1, y2 - y1
    adx, ady = abs(dx), abs(dy)
    fwd = dy if red else -dy
    path = _between(fr, to)
    if kind == 'k':
        if adx + ady != 1:
            return 'shape'
        if not _in_palace(to, red):
            return 'palace'
    elif kind == 'a':
        if (adx, ady) != (1, 1):
            return 'shape'
        if not _in_palace(to, red):
            return 'palace'
    elif kind == 'b':
        if (adx, ady) != (2, 2):
            return 'shape'
        if (y2 >= 5) if red else (y2 <= 4):
            return 'river'
        if board.get(sq_of(x1 + dx // 2, y1 + dy // 2)):
            return 'eye'
    elif kind == 'n':
        if sorted((adx, ady)) != [1, 2]:
            return 'shape'
        leg = sq_of(x1 + (dx // 2 if adx == 2 else 0), y1 + (dy // 2 if ady == 2 else 0))
        if board.get(leg):
            return 'leg'
    elif kind == 'r':
        if dx and dy:
            return 'shape'
        if any(board.get(s) for s in path):
            return 'jump'
    elif kind == 'c':
        if dx and dy:
            return 'shape'
        n = sum(1 for s in path if board.get(s))
        if tgt is None and n:
            return 'jump'
        if tgt is not None and n == 0:
            return 'screen0'
        if tgt is not None and n >= 2:
            return 'screen2'
    elif kind == 'p':
        crossed = (y1 >= 5) if red else (y1 <= 4)
        if adx + ady != 1:
            return 'shape'
        if fwd < 0:
            return 'pawn_back'
        if dy == 0 and not crossed:
            return 'pawn_side'
    after = dict(board)
    del after[fr]
    after[to] = p
    ks = {q: s for s, q in after.items() if q in 'Kk'}
    if ks['K'][0] == ks['k'][0] and not any(after.get(s) for s in _between(ks['K'], ks['k'])):
        return 'facing'
    return None if mv in legal_fen(fen) else 'self_check'


# ---------------------------------------------------------------- 终局与禁着（play_xiangqi.py）
def rule_end(fens, fsf):
    """按 pyffish 看走完 fsf（从开局起的着法）后对局是否因重复或限着结束。fens 是每步走之前的局面再加上当前局面。
    返回 None，或 (赢家 'w' / 'b' / None, pyffish 给的分值)。"""
    fen = fens[-1]
    key = key_of(fen)
    if int(fen.split()[4]) < 100 and all(key_of(f) != key for f in fens[:-1]):
        return None     # 局面头一回出现、限着也没到，pyffish 不会判结束；免得每步都把整局重放一遍
    stm = fen.split()[1]
    for fn in (sf.is_immediate_game_end, sf.is_optional_game_end):
        end, v = fn(XQ, fens[0], fsf)
        if end:
            return (None if v == 0 else (stm if v > 0 else other(stm))), v
    return None


def _ending(fens, fsf):
    fen = fens[-1]
    stm = fen.split()[1]
    st = status(fen)
    if st in ('mate', 'stalemate'):
        return {'winner': other(stm), 'reason': '将死' if st == 'mate' else '困毙'}
    r = rule_end(fens, fsf)
    if r is None:
        return None
    winner = r[0]
    if winner is None:
        return {'winner': None, 'reason': '一百个半回合没有吃子，判和' if int(fen.split()[4]) >= 100
                else '同一局面出现三次，判和'}
    # 输的一方在这个循环里每步都将军，就是长将；否则是 pyffish 判的长捉（它的近似实现）
    loser = other(winner)
    key = key_of(fen)
    first = next(i for i, f in enumerate(fens) if key_of(f) == key)
    checks = [in_check_fen(fens[t + 1]) for t in range(first, len(fens) - 1) if fens[t].split()[1] == loser]
    return {'winner': winner, 'reason': '长将，判负' if checks and all(checks) else '长捉，判负'}


def _key_after(fen, mv):
    board, stm = board_of(fen)
    board[mv[2:]] = board.pop(mv[:2])
    return '%s %s - -' % (board_fen(board), other(stm))


def _banned(fens, fsf, moves):
    """moves 里走了会因长将 / 长捉当场判负的着法。先用局面键筛，剩下的再交给 pyffish。"""
    seen = {key_of(f) for f in fens}
    mover = fens[-1].split()[1]
    out = set()
    for mv in moves:
        if _key_after(fens[-1], mv) not in seen:
            continue
        f = to_fsf(mv)
        r = rule_end(fens + [sf.get_fen(XQ, fens[-1], [f])], fsf + [f])
        if r is not None and r[0] == other(mover):
            out.add(mv)
    return out


# ---------------------------------------------------------------- 约定的函数：状态
def start():
    """状态：fens 是起始局面加每步之后的局面，fsf 是对应的 Fairy-Stockfish 着法，moves 是 ICCS，record 是中文记谱。"""
    return {'fens': [START], 'fsf': [], 'moves': [], 'record': []}


def turn(st):
    return st['fens'][-1].split()[1]


def legal(st):
    return legal_fen(st['fens'][-1])


BANNED_REASON = '这步会形成长将（或长捉），按规则判负，不许走'


def banned(st, moves):
    """{着法: 不许走的原因}。步步都判负就不拦了（同网页双人对弈）。"""
    ban = _banned(st['fens'], st['fsf'], moves)
    if len(ban) == len(moves):
        return {}
    return {m: BANNED_REASON for m in ban}


def push(st, mv):
    fen = st['fens'][-1]
    f = to_fsf(mv)
    assert f in sf.legal_moves(XQ, fen, []), ('非法着法', fen, mv)
    st['record'].append(notation(fen, mv))
    st['moves'].append(mv)
    st['fsf'].append(f)
    st['fens'].append(sf.get_fen(XQ, fen, [f]))


def ending(st):
    """{'winner': 'w' / 'b' / None, 'reason': ...}，没结束返回 None。"""
    return _ending(st['fens'], st['fsf'])


def in_check(st):
    return in_check_fen(st['fens'][-1])


# ---------------------------------------------------------------- 着法解析（llm_duel.py）
_DIG = {c: str(i) for s in ('零一二三四五六七八九', '０１２３４５６７８９', '0123456789') for i, c in enumerate(s)}
_UNIFY = str.maketrans({'車': '车', '俥': '车', '馬': '马', '傌': '马', '砲': '炮', '帥': '帅', '將': '帅', '士': '仕',
                        '象': '相', '卒': '兵', '進': '进', '後': '后', '将': '帅'})
NAME = {'k': ('帅', '将'), 'a': ('仕', '士'), 'b': ('相', '象'), 'n': ('马', '马'), 'r': ('车', '车'),
        'c': ('炮', '炮'), 'p': ('兵', '卒')}


def cn_key(text):
    t = re.sub(r'[\s()（）\[\]【】「」*`]', '', text).translate(_UNIFY)
    return ''.join(_DIG.get(c, c) for c in t)


_STRICT_ICCS = re.compile(r'^[a-i][0-9][a-i][0-9]\Z')


def _cn_key_strict(text):
    """严格中文纵线记谱归一：仅统一繁简字与数字写法，不剥离空白、括号或 markdown 符号。"""
    t = text.translate(_UNIFY)
    return ''.join(_DIG.get(c, c) for c in t)


def check_iccs(fen, mv):
    board, stm = board_of(fen)
    fr, to = mv[:2], mv[2:]
    if fr == to:
        return mv, '起点和终点是同一格'
    p = board.get(fr)
    if p is None:
        return mv, '起点 %s 上没有棋子' % fr
    if is_red(p) != (stm == 'w'):
        return mv, '起点 %s 上是对方的%s' % (fr, NAME[p.lower()][0 if is_red(p) else 1])
    v = violation(fen, mv)
    if v:
        return mv, '%s从 %s 走到 %s 不合规：%s' % (NAME[p.lower()][0 if is_red(p) else 1], fr, to, VIOLATIONS[v])
    return mv, None


def resolve(fen, text):
    """把模型写的着法换成 ICCS。返回 (着法或 None, 非法 / 解析不出的原因或 None)。"""
    if text is None:
        return None, '回复里没有找到「着法: 」那一行'
    t = text.strip().strip('*`「」"\'。.').lower()
    m = re.match(r'^([a-i])\s*[-]?\s*(\d)\s*[-–—>→ ]*\s*([a-i])\s*(\d)', t)
    if m:
        return check_iccs(fen, '%s%s%s%s' % m.groups())
    key = cn_key(text)
    table = {cn_key(notation(fen, mv)): mv for mv in legal_fen(fen)}
    for k, mv in table.items():
        if key.startswith(k):
            return mv, None
    return None, '既不是 ICCS 坐标，也对不上任何一步合法着法的中文记谱'


def resolve_strict(fen, text, allow_cn=True):
    """严格整串解析（供 JSON 输出格式使用）：先 .strip()，不剥 markdown、不前缀吞尾噪。
    接受严格 4 字符 ICCS（^[a-i][0-9][a-i][0-9]$）；allow_cn=True（zh）时另认精确整串中文纵线记谱。"""
    if text is None:
        return None, '回复里没有找到着法'
    t = text.strip()
    if _STRICT_ICCS.fullmatch(t):
        return check_iccs(fen, t)
    if allow_cn and t:
        key = _cn_key_strict(t)
        table = {_cn_key_strict(notation(fen, mv)): mv for mv in legal_fen(fen)}
        if key in table:
            return table[key], None
        return None, '既不是 ICCS 坐标，也对不上任何一步合法着法的中文记谱'
    return None, '既不是 ICCS 坐标（如 h2e2）'


def parse(st, text):
    """约定的解析函数：(着法或 None, 不合法原因或 None)。禁着（长将长捉）由循环按 banned() 另查。"""
    fen = st['fens'][-1]
    mv, why = resolve(fen, text)
    if mv and not why and mv not in legal_fen(fen):
        why = '走完自己的帅（将）被将军或照面'   # violation 查不出的兜底
    return mv, why


def parse_strict(st, text, sc=None):
    """严格整串着法解析（供 JSON 输出格式使用）：en 下只认严格 ICCS，zh 下另认精确整串中文纵线记谱。"""
    fen = st['fens'][-1]
    mv, why = resolve_strict(fen, text, allow_cn=not memory.en(sc))
    if mv and not why and mv not in legal_fen(fen):
        why = '走完自己的帅（将）被将军或照面'
    return mv, why


# ---------------------------------------------------------------- 局面呈现（llm_duel.py）
RED_CH = {'K': '帅', 'A': '仕', 'B': '相', 'N': '马', 'R': '车', 'C': '炮', 'P': '兵'}
BLACK_CH = {'k': '将', 'a': '士', 'b': '象', 'n': '馬', 'r': '車', 'c': '砲', 'p': '卒'}  # 黑方马车炮用繁体，和红方不同字
EMPTY = '＋'
RED_FILE = '九八七六五四三二一'
BLACK_FILE = '１２３４５６７８９'
LEGEND = '大写字母是红方，小写字母是黑方；K 帅/将，A 仕/士，B 相/象，N 马，R 车，C 炮，P 兵/卒；点是空格'


def view_grid(board):
    lines = ['棋盘（上方是黑方，下方是红方；每行开头是横线号 0–9，列头是纵线 a–i）：',
             '   ' + ' '.join(BLACK_FILE) + '   ← 黑方记谱的纵线号',
             '   ' + '  '.join('abcdefghi')]
    for y in range(9, -1, -1):
        cells = [board.get(sq_of(x, y)) for x in range(9)]
        row = ' '.join((RED_CH.get(p) or BLACK_CH.get(p)) if p else EMPTY for p in cells)
        lines.append('%d  %s' % (y, row))
        if y == 5:
            lines.append('   ～～～～ 楚河 汉界 ～～～～')
    lines.append('   ' + '  '.join('abcdefghi'))
    lines.append('   ' + ' '.join(RED_FILE) + '   ← 红方记谱的纵线号')
    lines.append('图例：红方 帅 仕 相 马 车 炮 兵；黑方 将 士 象 馬 車 砲 卒（黑方的马车炮用繁体字，以示区分）；%s 是空点。' % EMPTY)
    return '\n'.join(lines)


def view_pieces(board, count=True):
    """count=False（新协议）不写「（16 子）」：数子也算替棋手看棋（design.md 第九节）。"""
    out = ['子力清单（ICCS 坐标）：']
    for side, red in (('红方', True), ('黑方', False)):
        parts, n = [], 0
        for letter in 'KABRNCP':
            p = letter if red else letter.lower()
            sqs = sorted((s for s, q in board.items() if q == p), key=lambda s: (s[0], s[1]))
            if sqs:
                n += len(sqs)
                parts.append('%s %s' % (NAME[letter.lower()][0 if red else 1], ' '.join(sqs)))
        out.append('%s（%d 子）：%s' % (side, n, '；'.join(parts)) if count else '%s：%s' % (side, '；'.join(parts)))
    return '\n'.join(out)


def _label(p):
    return ('红' if is_red(p) else '黑') + CN_NAME[p]


def view_cells(board):
    """boards.state(..., 'cells') 的格子表：只列有子的格，按横线从上到下、纵线从左到右。"""
    order = [sq_of(x, y) for y in range(9, -1, -1) for x in range(9)]
    return '格子表：' + json.dumps({s: _label(board[s]) for s in order if s in board}, ensure_ascii=False)


def view_board(board):
    rows = []
    for y in range(9, -1, -1):
        rows.append('%d %s' % (y, ' '.join(board.get(sq_of(x, y), '.') for x in range(9))))
    rows.append('  ' + ' '.join('abcdefghi'))
    return '字符棋盘（%s）：\n%s' % (LEGEND, '\n'.join(rows))


VIEWS = {'grid': lambda fen, bd: view_grid(bd), 'pieces': lambda fen, bd: view_pieces(bd),
         'fen': lambda fen, bd: 'FEN：' + fen, 'cells': lambda fen, bd: view_cells(bd),
         'board': lambda fen, bd: view_board(bd)}

PIECE_EN = {'K': 'King (K)', 'A': 'Advisor (A)', 'B': 'Elephant (B)', 'N': 'Horse (N)',
            'R': 'Chariot (R)', 'C': 'Cannon (C)', 'P': 'Soldier (P)',
            'k': 'King (k)', 'a': 'Advisor (a)', 'b': 'Elephant (b)', 'n': 'Horse (n)',
            'r': 'Chariot (r)', 'c': 'Cannon (c)', 'p': 'Soldier (p)'}
LEGEND_EN = ('uppercase = Red, lowercase = Black; K King, A Advisor, B Elephant, N Horse, '
             'R Chariot, C Cannon, P Soldier; . = empty')


def view_grid_en(board):
    lines = ['Board (Black at top, Red at bottom; ranks 0-9 on left, files a-i at top/bottom):',
             '   ' + ' '.join('abcdefghi')]
    for y in range(9, -1, -1):
        lines.append('%d  %s' % (y, ' '.join(board.get(sq_of(x, y), '.') for x in range(9))))
        if y == 5:
            lines.append('   ~~~~~~ River ~~~~~~')
    lines.append('   ' + ' '.join('abcdefghi'))
    lines.append('Legend: %s.' % LEGEND_EN)
    return '\n'.join(lines)


def view_pieces_en(board):
    out = ['Piece list (ICCS coordinates):']
    for side, red in (('Red', True), ('Black', False)):
        parts = []
        for letter in 'KABRNCP':
            p = letter if red else letter.lower()
            sqs = sorted((s for s, q in board.items() if q == p), key=lambda s: (s[0], s[1]))
            if sqs:
                parts.append('%s %s' % (PIECE_EN[p], ' '.join(sqs)))
        out.append('%s: %s' % (side, '; '.join(parts)))
    return '\n'.join(out)


def view_cells_en(board):
    order = [sq_of(x, y) for y in range(9, -1, -1) for x in range(9)]
    return 'Occupied squares: ' + json.dumps(
        {s: ('Red ' if is_red(board[s]) else 'Black ') + PIECE_EN[board[s]].split()[0] for s in order if s in board})


def view_board_en(board):
    rows = ['%d %s' % (y, ' '.join(board.get(sq_of(x, y), '.') for x in range(9))) for y in range(9, -1, -1)]
    rows.append('  ' + ' '.join('abcdefghi'))
    return 'Board (%s):\n%s' % (LEGEND_EN, '\n'.join(rows))


VIEWS_EN = {'grid': lambda fen, bd: view_grid_en(bd), 'pieces': lambda fen, bd: view_pieces_en(bd),
            'fen': lambda fen, bd: 'FEN: ' + fen, 'cells': lambda fen, bd: view_cells_en(bd),
            'board': lambda fen, bd: view_board_en(bd)}


def history_text(st, n, title='着法记录'):
    rec = st['record']
    if n == 0 or not rec:
        return '' if n == 0 else '%s：（开局，还没有着法）' % title
    first = 0 if n < 0 else max(0, len(rec) - n)
    first -= first % 2                               # 从红方那步起，按回合成行
    lines = []
    for i in range(first, len(rec), 2):
        row = '%d. %s（%s）' % (i // 2 + 1, rec[i], st['moves'][i])
        if i + 1 < len(rec):
            row += '　%s（%s）' % (rec[i + 1], st['moves'][i + 1])
        lines.append(row)
    head = title + '（中文记谱，括号里是 ICCS）' + ('' if first == 0 else '，只列最近 %d 个半回合，更早的省略' % (len(rec) - first))
    return head + '：\n' + '\n'.join(lines)


RECITE_ASK = ('回答时先复述当前局面，再思考和走棋。复述写 10 行，从横线 9 写到横线 0：每行开头是横线号，后面 9 个字依次对应纵线 a 到 i，'
              '用和上面棋盘相同的字（红方 帅仕相马车炮兵，黑方 将士象馬車砲卒），空点写＋。')


def render(st, sc, fresh=True):
    """本步提示的局面部分（不含最后「请走一步」那句，那句由循环按思考延续方式补）。
    新协议（sc['protocol'] == 'real'）走 render_real；fresh 只对它有用，见那里。"""
    if sc.get('protocol') == 'real':
        return render_real(st, sc, fresh)
    fen = st['fens'][-1]
    board, stm = board_of(fen)
    ply = len(st['moves'])
    head = ['第 %d 回合（已走 %d 个半回合），轮到你（%s）走。' % (ply // 2 + 1, ply, SIDES[stm]),
            '你现在正被将军！' if in_check_fen(fen) else '你现在没有被将军。']
    if st['moves']:
        head.append('对方刚走：%s（%s）' % (st['record'][-1], st['moves'][-1]))
    parts = ['\n'.join(head)] + [VIEWS[v](fen, board) for v in sc['view']]
    h = history_text(st, sc['history'])
    if h:
        parts.append(h)
    if sc['legal'] == 'list':
        moves = legal_fen(fen)
        parts.append('你的全部合法着法（共 %d 个）：%s' % (
            len(moves), '、'.join('%s(%s)' % (notation(fen, m), m) for m in moves)))
    if sc.get('attackmap') == 'on':
        parts.append(attack_map(fen))
    if sc['recite'] == 'on':
        parts.append(RECITE_ASK)
    return '\n\n'.join(parts)


def render_real(st, sc, fresh):
    """「模型就是真实棋手」：只给轮到谁、对方上一步、局面（默认只有子力清单，不写子数），不说是否被将军。
    着法记录只在新会话的第一条给一次（fresh；session 档之后每步前文里已有），标题「此前已走着法」。"""
    fen = st['fens'][-1]
    board, stm = board_of(fen)
    ply = len(st['moves'])
    if memory.en(sc):
        head = ['Move %d (%d plies played). Your turn (%s).' % (ply // 2 + 1, ply, SIDES_EN[stm])]
        if st['moves']:
            head.append("Opponent's last move: %s" % st['moves'][-1])
        parts = ['\n'.join(head)] + [VIEWS_EN[v](fen, board) for v in sc['view']]
        if fresh and st['moves'] and sc['history'] != 0:
            first = 0 if sc['history'] < 0 else max(0, ply - sc['history'])
            first -= first % 2
            rows = ['%d. %s' % (i // 2 + 1, ' '.join(st['moves'][i:i + 2])) for i in range(first, ply, 2)]
            parts.append('Moves played so far (ICCS)' + ('' if first == 0 else ', last %d plies only' % (ply - first))
                         + ':\n' + '\n'.join(rows))
        return '\n\n'.join(parts)
    head = ['第 %d 回合（已走 %d 个半回合），轮到你（%s）走。' % (ply // 2 + 1, ply, SIDES[stm])]
    if st['moves']:
        head.append('对方刚走：%s（%s）' % (st['record'][-1], st['moves'][-1]))
    parts = ['\n'.join(head)] + [view_pieces(board, count=False) if v == 'pieces' else VIEWS[v](fen, board)
                                 for v in sc['view']]
    if fresh and st['moves']:
        h = history_text(st, sc['history'], '此前已走着法')
        if h:
            parts.append(h)
    if sc['legal'] == 'list':
        moves = legal_fen(fen)
        parts.append('你的全部合法着法（共 %d 个）：%s' % (
            len(moves), '、'.join('%s(%s)' % (notation(fen, m), m) for m in moves)))
    if sc.get('attackmap') == 'on':
        parts.append(attack_map(fen))
    if sc['recite'] == 'on':
        parts.append(RECITE_ASK)
    return '\n\n'.join(parts)


def feedback(text, why):
    """新协议下告诉棋手的非法原因类别（memory.FEEDBACK 的键）：写法问题照实说，其余一律「不合法」。"""
    if text is None:
        return 'no_move'
    if why.startswith('既不是 ICCS'):
        return 'unreadable'
    return 'illegal'


def _flip(fen):
    f = fen.split()
    f[1] = other(f[1])
    return ' '.join(f)


def attack_map(fen):
    """局面题 attackmap 档（诊断用，待用户拍板，见 design.md）：对方每个子现在能吃到我哪些子、我哪些子没有保护。
    能吃到：把行棋方换成对方后，pyffish 给出的合法吃子着法（炮架、马腿、象眼、照面都由 pyffish 判）。
    有保护：假设对方一个车站到这个格上，我方有合法着法能吃回来。帅（将）不列。"""
    board, stm = board_of(fen)
    me_red = stm == 'w'
    lines = ['攻击关系（程序按规则算出，只列事实）：', '对方现在能吃到你的子：']
    caps = {}
    for mv in legal_fen(_flip(fen)):
        tgt = board.get(mv[2:4])
        if tgt and is_red(tgt) == me_red and tgt.lower() != 'k':
            caps.setdefault(mv[:2], []).append(mv)
    for fr in sorted(caps):
        lines.append('- %s %s 能吃：%s' % (_label(board[fr]), fr, '、'.join(
            '%s %s（%s）' % (_label(board[m[2:4]]), m[2:4], m) for m in sorted(caps[fr]))))
    if not caps:
        lines.append('- 无')
    loose = []
    for sq, p in sorted(board.items()):
        if is_red(p) != me_red or p.lower() == 'k':
            continue
        b2 = dict(board)
        b2[sq] = 'r' if me_red else 'R'
        f2 = '%s %s - - 0 1' % (board_fen(b2), stm)
        try:
            ok = any(m[2:4] == sq for m in legal_fen(f2))
        except Exception:
            ok = False
        if not ok:
            loose.append('%s %s' % (_label(p), sq))
    lines.append('你没有保护的子：' + ('、'.join(loose) if loose else '无'))
    return '\n'.join(lines)


def last_move_text(st):
    return '%s（%s）' % (st['record'][-1], st['moves'][-1])


# ---------------------------------------------------------------- 提示（llm_duel.py）
SELFCHECK = ('每步落子前先自查：\n'
             '1. 对方上一步之后，对方下一步能吃我什么子、能不能将我、能不能将死我？\n'
             '2. 我打算走的这步走完以后，会不会白送子？会不会被对方将军、将死，或者把自己的帅（将）的出路堵死？\n'
             '3. 这步是否合规：马腿、象眼、炮架、九宫、兵是否过河、帅将是否照面。\n'
             '自查没问题再落子；有问题就换一步再查。')


def system_prompt(side, sc, memory_text):
    if sc.get('protocol') == 'real':
        return system_real(side, sc, memory_text)
    s = ['你在下一盘中国象棋，执%s。对手是另一位棋手。目标是赢棋。' % SIDES[side],
         '规则按标准中国象棋：将死或困毙对方为胜；长将判负（这类着法会被当作不合规退回）；同一局面出现三次且不属于长将、长捉判和；'
         '连续一百个半回合没有吃子判和；满 %d 个半回合仍未分胜负判和。' % sc['max_plies'],
         '坐标用 ICCS：纵线 a 到 i 从红方左手边数起，横线 0 到 9 从红方底线数起；一步棋写成起点加终点，例如 h2e2（红炮二平五）。',
         '每一步我都会给你当前局面。' + memory_text]
    if sc['selfcheck'] == 'on':
        s.append(SELFCHECK)
    s.append('回答格式：请用中文回答。可以先写简短的思路，最后一行只写「着法: 」加着法，用 ICCS 坐标（例如 着法: h2e2），'
             '也可以用中文记谱（例如 着法: 炮二平五）。')
    if sc.get('threats') == 'on':
        s.append(THREATS_ASK)
    return '\n\n'.join(s)


def cap_rule(sc):
    """系统提示里满半回合上限那句：有引擎一方的对局按评分判（sc 里有 cap_margin，cli.cap_margin），其余照旧判和、逐字不变。
    不提「引擎」，免得透露对手是引擎（第九节：对手是另一位棋手）。"""
    if sc.get('cap_margin'):
        return '满 %d 个半回合仍未分胜负时由裁判评估局面：一方领先至少 %d 厘兵判该方胜，否则判和。' % (
            sc['max_plies'], sc['cap_margin'])
    return '满 %d 个半回合仍未分胜负判和。' % sc['max_plies']


def cap_rule_en(sc):
    if sc.get('cap_margin'):
        return ('if the game is still undecided at %d plies, an arbiter evaluates the position: '
                'a side ahead by at least %d centipawns wins, otherwise it is a draw. ') % (
            sc['max_plies'], sc['cap_margin'])
    return 'if the game is still undecided at %d plies, it is a draw. ' % sc['max_plies']


ILLEGAL_RULE = '每步给出着法后，着法不合法或认不出会告诉你，由你重新选；一步里连续 %d 次都没给出合法着法判负。'
ILLEGAL_RULE_EN = ('If you submit an illegal or unrecognized move, you will be notified and asked to choose again; '
                   'failing to give a legal move %d times in a row on the same turn forfeits the game.')
SELFCHECK_EN = (
    "Before choosing each move, verify:\n"
    "1. After your opponent's last move, which of your pieces are under attack, and is check or checkmate threatened?\n"
    "2. After your intended move, does it leave a piece undefended, allow check or checkmate, or block your King's escape?\n"
    "3. Is the move legal: horse-leg block, elephant-eye block, cannon screen, palace bounds, soldier river crossing, "
    "and kings facing each other.\n"
    "If any issue is found, choose another move and verify again."
)


def system_real(side, sc, memory_text):
    """「模型就是真实棋手」的系统提示（design.md 第九节）：默认英文（lang=en），可选保留旧中文（lang=zh）。"""
    if memory.en(sc):
        s = ['You are playing a game of Xiangqi (Chinese Chess) as %s. Your opponent is another player. Your goal is to win.'
             % SIDES_EN[side],
             'Standard Xiangqi rules apply: checkmate or stalemate of the opponent wins; perpetual check and perpetual chase '
             'are prohibited and rejected as illegal moves; threefold repetition not involving perpetual check or perpetual chase '
             'is a draw; 100 consecutive plies (half-moves) without a capture is a draw; '
             + cap_rule_en(sc) + ILLEGAL_RULE_EN % (sc.get('retries', 3) + 1),
             "Coordinates use ICCS: files a to i run from Red's left to right, and ranks 0 to 9 run from Red's back rank "
             "to Black's back rank; write a move as origin square followed by destination square, e.g. h2e2.",
             memory_text]
        if sc['selfcheck'] == 'on':
            s.append(SELFCHECK_EN)
        if memory.is_json(sc):
            s.append(memory.json_format_prompt(
                sc,
                'your move only, using ICCS coordinates from origin to destination (e.g. h2e2), with no extra words',
                'h2e2',
            ))
        else:
            s.append('Response format: ' + memory.answer_lead(sc) + 'using ICCS coordinates (e.g. Move: h2e2).')
        return '\n\n'.join(s)
    s = ['你在下一盘中国象棋，执%s。对手是另一位棋手。目标是赢棋。' % SIDES[side],
         '规则按标准中国象棋：将死或困毙对方为胜；不许长将、长捉，走出这类着法按不合法退回；同一局面出现三次且不属于长将、'
         '长捉判和；连续一百个半回合没有吃子判和；' + cap_rule(sc) +
         ILLEGAL_RULE % (sc.get('retries', 3) + 1),
         '坐标用 ICCS：纵线 a 到 i 从红方左手边数起，横线 0 到 9 从红方底线数起；一步棋写成起点加终点，例如 h2e2（红炮二平五）。',
         memory_text]
    if sc['selfcheck'] == 'on':
        s.append(SELFCHECK)
    if memory.is_json(sc):
        s.append(memory.json_format_prompt(
            sc,
            '只写你的着法，用 ICCS 坐标（例如 h2e2），也可以用中文纵线记谱（例如 炮二平五），不要夹带其他文字',
            'h2e2',
        ))
    else:
        s.append('回答格式：' + memory.answer_lead(sc) + '用 ICCS 坐标（例如 着法: h2e2），'
                 '也可以用中文记谱（例如 着法: 炮二平五）。')
        if sc.get('threats') == 'on':
            s.append(THREATS_ASK)
    return '\n\n'.join(s)


# 局面题 threats 档（plan-batch2 块 A）：先列走后对方的吃子 / 将军着法，程序事后按真实局面打分（quiz.threat_score），不回灌
THREATS_HEAD = '走后威胁'
THREATS_ASK = ('在最后一行「着法: 」之前，先写一个以「%s:」开头的清单：假设你打算走的这步已经走了，列出对方下一步所有能吃掉你的子的着法、'
               '所有能将你的着法，每行一着，用 ICCS 坐标写对方那步的起点加终点（例如 b7b0），后面可以用括号注明吃什么或将军；'
               '一着都没有就只写一行「无」。清单写完，最后一行照常写「着法: 」加你的着法。' % THREATS_HEAD)


# ---------------------------------------------------------------- 复述打分（llm_duel.py）
_CELL = set(RED_CH.values()) | set(BLACK_CH.values()) | {EMPTY, '马', '车', '炮'}


def recite_score(st, reply):
    """回复里复述的网格和真实局面逐格比：每条横线取回复里第一行能读出 9 个格子的；没找到的横线整行算错。"""
    board = board_of(st['fens'][-1])[0]
    rows = {}
    for line in (reply or '').splitlines():
        m = re.match(r'^[\s`|>*]*(\d)[\s|:：.]+(.*)$', line)
        if not m or int(m[1]) in rows:
            continue
        cells = [c for c in m[2] if c in _CELL]
        if len(cells) == 9 and len(re.sub(r'[\s|]', '', m[2])) <= 12:
            rows[int(m[1])] = cells
    ok = 0
    for y in range(10):
        for x in range(9):
            p = board.get(sq_of(x, y))
            want = (RED_CH.get(p) or BLACK_CH.get(p)) if p else EMPTY
            ok += y in rows and rows[y][x] == want
    return {'cells_ok': ok, 'cells': 90, 'rows_found': len(rows), 'all_ok': ok == 90}


# ---------------------------------------------------------------- 棋谱
def _unfinished_reason(unfinished_reason):
    if (not isinstance(unfinished_reason, str) or '\r' in unfinished_reason or '\n' in unfinished_reason
            or not unfinished_reason.strip()):
        raise ValueError('未完局导出必须提供不含换行的非空 unfinished_reason')
    return unfinished_reason.strip()


def exports(st, cfg, end, summary_lines, meta=None, unfinished_reason=None):
    """meta：{半回合号: 元信息}（records.move_meta）。record.txt 不是哪种通行格式，每步元信息照 PGN 评注的写法
    跟在着法后面：{[%emt h:mm:ss] [%think N] … 说明文字}（design.md 第四节，自定义）。有评注时一个半回合一行，
    黑方照 PGN 写「N...」；没有评注时照旧一回合一行。
    未完局（end is None）需显式提供非空 unfinished_reason，写入 PGN [Result "*"] / [Termination "..."] 与 record.txt。"""
    if end is None:
        reason = _unfinished_reason(unfinished_reason)
        res = '未完（%s）' % reason
    else:
        if unfinished_reason is not None:
            raise ValueError('已结束对局不能传入 unfinished_reason')
        res = ('%s胜' % SIDES[end['winner']] if end['winner'] else '和棋') + '（%s）' % end['reason']
    lines = ['中国象棋 · 模型对弈 · %s' % cfg['tag'],
             '红方：%s　黑方：%s' % (cfg['players']['w'], cfg['players']['b']),
             '结果：%s，共 %d 个半回合' % (res, len(st['moves'])), '']
    rec = st['record']

    if meta:
        for i, text in enumerate(rec):
            c = records.meta_comment(meta.get(i + 1))
            lines.append('%d%s %s%s' % (i // 2 + 1, '.' if i % 2 == 0 else '...', text, ' {%s}' % c if c else ''))
    else:
        for i in range(0, len(rec), 2):
            lines.append('%d. %s%s' % (i // 2 + 1, rec[i], '　' + rec[i + 1] if i + 1 < len(rec) else ''))
    lines += ['', 'ICCS：' + ' '.join(st['moves']), ''] + summary_lines
    return {'record.txt': '\n'.join(lines) + '\n', 'game.pgn': pgn(st, cfg, end, meta or {}, unfinished_reason=unfinished_reason)}


def pgn(st, cfg, end, meta, unfinished_reason=None):
    """xqbase PGN（www.xqbase.com/protocol/cchess_pgn.htm）：Game 标签必须在第一个；双方是 Red / Black；
    不写 Format，着法默认即中文纵线记谱（pgn_move）；RedEffort / BlackEffort 是本项目自定义标签（只给模型棋手）。
    每步评注写法和国际象棋一致（records.meta_tokens）。评注后面的黑方着法照规范原文例子直接接着写，不补「N...」。
    起始局面都是标准开局（随机开局那几步也是着法），所以不写 FEN 标签。"""
    if end is None:
        res = '*'
        termination = _unfinished_reason(unfinished_reason)
    else:
        if unfinished_reason is not None:
            raise ValueError('已结束对局不能传入 unfinished_reason')
        res = '1-0' if end['winner'] == 'w' else '0-1' if end['winner'] == 'b' else '1/2-1/2'
        termination = end['reason']
    eff = records.efforts(cfg)
    fmts = records.output_formats(cfg)
    tags = [('Game', 'Chinese Chess'), ('Event', 'agi-chess %s' % cfg['tag']),
            ('Red', cfg['players']['w']), ('Black', cfg['players']['b'])]
    tags += [(('RedEffort' if side == 'w' else 'BlackEffort'), eff[side]) for side in 'wb' if side in eff]
    tags += [(('RedOutputFormat' if side == 'w' else 'BlackOutputFormat'), fmts[side]) for side in 'wb' if side in fmts]
    tags += [('Result', res), ('Termination', termination)]
    toks = []
    for i, mv in enumerate(st['moves']):
        if i % 2 == 0:
            toks.append('%d.' % (i // 2 + 1))
        toks.append(pgn_move(st['fens'][i], mv))
        c = records.meta_tokens(meta.get(i + 1))
        toks += ['{'] + c + ['}'] if c else []
    toks.append(res)
    return '\n'.join(records.pgn_tag(k, v) for k, v in tags) + '\n\n' + records.wrap(toks, 79) + '\n\n'


from agi_chess.engine import resolve_engine_cmd

# ---------------------------------------------------------------- 引擎对手
def engine_spec(desc):
    """'fsf'、'fsf:nodes=200'、'fsf:depth=2'、'fsf:movetime=100'（毫秒）。不写参数时 nodes=1000。
    本机 Fairy-Stockfish 14.0.1；UCI_Elo 的刻度是国际象棋的，在中国象棋上只当相对旋钮，所以只给节点数 / 深度 / 时间。"""
    name, _, arg = desc.partition(':')
    if name != 'fsf':
        raise ValueError('中国象棋引擎只认 fsf（Fairy-Stockfish），收到 %r' % desc)
    k, _, v = (arg or 'nodes=1000').partition('=')
    if k not in ('nodes', 'depth', 'movetime') or not v.isdigit():
        raise ValueError('fsf 的参数写成 nodes=N / depth=N / movetime=毫秒，收到 %r' % arg)
    path = resolve_engine_cmd('fairy-stockfish', 'FAIRY_STOCKFISH')
    return {'name': desc, 'cmd': [path], 'go': 'go %s %s' % (k, v),
            'options': [('UCI_Variant', 'xiangqi'), ('Threads', '1'), ('Hash', '16')]}


to_engine = to_fsf
from_engine = from_fsf
