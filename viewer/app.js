// 棋谱阅读器页面外壳（docs/viewer.md）。三种版式共用棋手条、棋盘、终局横幅、标题画面、总比分及自动播放/连播/录制接口：
// 宽版（≥ WIDE_MIN，给人读棋谱）右边多一栏 #side（对局信息、播放按钮、着法列表、逐着引擎评分与评注、快捷键提示）；
// 手机自动窄屏态（< WIDE_MIN 且未强制 layout=）纵向可滚动叠排；窄版录屏态（layout=compact 或 rec=1）仅显示棋手条与棋盘。
// 键盘（rec=1 时都不理）：← → 单步，空格 播放 / 暂停，Home / End 本盘首尾，PgUp / PgDn 上一盘 / 下一盘；
// 手动跳步会先停下自动播放，再播从跳到的那一格接着往下。
//
// 网址参数（docs/viewer.md「播放」有完整清单）：
//   files=逗号分隔的棋谱路径（按站点根解析，支持目录简写如 runs/<tag>，一个文件可以有多盘）；也可以把文件拖进页面。
//   autoplay=1 打开就自动播放；gap / titlehold / resulthold / summaryhold 各格停几秒，openhold 每盘开局局面停几秒（默认同 gap）；
//   title=1 加标题画面（默认不加）；
//   anim=走子滑动的秒数（默认 0.3，算在 gap 之内，0 关掉）。静态看某一格不带动画。
//   rec=1 录制模式：隐含 layout=compact，不起任何计时器，由脚本调 viewer.next() 一格一格走。
//   sound=1 打开走子音效（默认静音；浏览器要等页面上有过一次点击或按键才放得出声），vol=整体音量倍数（默认 1）。
//   录制时页面不出声，声音由录制脚本按 next() 给的 sound 混进视频。
//   静态看某一格（截图用）：game=第几盘（从 1 起）&ply=半回合数或 end；多盘时 summary=1 看总比分。
//   lang=en 英文界面（默认中文；对照表在 lib/i18n.js，象棋着法改显示 WXF 记法）；
//   names=棋谱里的名字=显示名,…  覆盖棋手显示名（两种语言都认，写法见 lib/i18n.js 的 parseNames）。
// window.viewer.ready：棋谱、棋子图、字体都加载好并画完第一格才兑现；失败时 reject，并在 body 上写 data-error。
// window.viewer.next()：前进一格，画完（再等两帧）才兑现 {kind, hold, anim, sound}；播完后再调返回 {kind: 'end', hold: 0, anim: 0, sound: null}。
//   sound 是这格响哪声（'move' / 'capture' / 'end' / null），响在这格开头再过 anim 秒（棋子落地那一刻）。
//   anim > 0 时这格开头有走子滑动：rec=1 下兑现时动画已开始、停在起点，由录制脚本拨进度；这格总长 anim + hold = gap。
// 播完（到了 end 那格）在 body 上置 data-done="1"，window.viewer.done 为 true。
// window.viewer.play() / pause()：自动播放的开关（rec=1 时不起作用）；空格键同样切换。
// window.viewer.show(game, ply) / summary()：直接画某一格（截图、调试用）。
import { decodeText, moveNote } from './lib/pgn.js';
import { loadGamesWithAnalysis } from './lib/replay.js';
import { displayPlayer, playerOf, fullName, startMoveNumber, fmtTokens, thinkTotals, points, scoresBefore, fmtScore, resultParts, resultText, totals, matchTrail } from './lib/match.js';
import { computeEvalState } from './lib/eval.js';
import { formatStepEval, moveRows, nagLabel, noteItems, splitWarnings } from './lib/panel.js';
import { INTRO_HOLD, playOptions, sequence } from './lib/play.js';
import { T, langOf, parseNames } from './lib/i18n.js';
import { VIEWER_DIR, SITE_ROOT, pageHref, consumeReturnContext, persistReturnForReload, clearReturnContext, buildBackHref, withAssetVer } from './lib/nav.js';
import { SOUNDS, linear, soundOptions, stepSound } from './lib/sound.js';
import { ChessBoard, kingSquare } from './lib/chessboard.js';
import { XiangqiBoard, XQ_STYLES, bestXqBannerTop, normXqStyle, xqKingSquare } from './lib/xqboard.js';

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const REC = params.get('rec') === '1';   // 录制模式，隐含 layout=compact
const EVAL_PARAM = ['0', '1'].includes(params.get('eval')) ? params.get('eval') : null;
const INTRO_PARAM = ['0', '1'].includes(params.get('intro')) ? params.get('intro') : null;
const PIECE_SKINS = ['modern', 'sculpted'];
const PIECES_SKIN_KEY = 'agi-chess.piecesSkin';
const normPiecesSkin = (p) => (PIECE_SKINS.includes(p) ? p : 'modern');
function readSavedPiecesSkin() {
  try {
    const v = (localStorage.getItem(PIECES_SKIN_KEY) || '').trim().toLowerCase();
    return PIECE_SKINS.includes(v) ? v : null;
  } catch {
    return null;
  }
}
let piecesSkin = (() => {
  if (params.has('pieces')) {
    const raw = (params.get('pieces') || '').trim().toLowerCase();
    return normPiecesSkin(raw);
  }
  if (!REC) return readSavedPiecesSkin() || 'modern';
  return 'modern';
})();
let desiredPiecesSkin = piecesSkin;
let piecesSwitchSeq = 0;
const XQ_STYLE_KEY = 'agi-chess.xqStyle';
function readSavedXqStyle() {
  try {
    const v = (localStorage.getItem(XQ_STYLE_KEY) || '').trim().toLowerCase();
    return XQ_STYLES.includes(v) ? v : null;
  } catch {
    return null;
  }
}
let xqStyle = (() => {
  if (params.has('xqstyle')) {
    const raw = (params.get('xqstyle') || '').trim().toLowerCase();
    return normXqStyle(raw);
  }
  if (!REC) return readSavedXqStyle() || 'new';
  return 'new';
})();
const INTRO_HOLD_SEC = (() => {
  const v = params.get('introhold');
  const x = v === null || v.trim() === '' ? NaN : Number(v);
  return Number.isFinite(x) && x >= 0 ? x : INTRO_HOLD;
})();
const OPT = playOptions(params);
const SND = REC ? { on: false, vol: 1 } : soundOptions(params);   // 录制时页面不出声，脚本自己混音
const VENDOR = params.get('vendor') !== '0';   // 标题画面名字前补厂商（「GPT astra」），vendor=0 不补
const LANG = langOf(params), L = T(LANG);      // 界面语言：lang=en 英文，默认中文
const NAMES = parseNames(params.get('names')); // 显示名覆盖，没给就是空表
const TITLE_INSET = 24;                        // 标题卡片左右各离棋盘边多远
const FORCED = REC ? 'compact' : ['compact', 'wide'].includes(params.get('layout')) ? params.get('layout') : null;
// 统一启用转播暗场主题与对外显示名（桌面、手机与录屏态保持一致，忽略遗留 ?theme= 参数）。
const plFor = (game, side) => displayPlayer(game, side, { lang: LANG, names: NAMES });
// 自动选版式的分界：宽 ≥ WIDE_MIN 为桌面宽版，未传 layout 的窄视口进可滚动手机态 .mobile；rec=1 恒为窄版 .compact
const WIDE_MIN = 900;
const SELF_DIR = VIEWER_DIR;
const BROADCAST_DIR = new URL('./vendor/broadcast-theme/', SELF_DIR).href;
const frames = (n = 2) => new Promise((ok) => {
  const step = () => (n-- <= 0 ? ok() : requestAnimationFrame(step));
  step();
});
const decodeImage = (url) => new Promise((ok, bad) => {
  const img = new Image();
  img.src = url;
  img.decode().then(ok, bad);
});

let broadcastActive = false;
function syncThemeClass(active) {
  broadcastActive = Boolean(active);
  document.documentElement.classList.toggle('theme-broadcast', broadcastActive);
  if (broadcastActive) document.documentElement.dataset.theme = 'broadcast';
  else delete document.documentElement.dataset.theme;
}

function wantEvalSlot() {
  if (layoutMode === 'mobile' && innerWidth <= 520 && EVAL_PARAM !== '1') return false;
  return true;
}

function evalFeatureOn() {
  return wantEvalSlot() && EVAL_PARAM !== '0';
}

function wantIntro(gs = games) {
  if (!gs.length || gs[0].xiangqi) return false;
  if (INTRO_PARAM === '0') return false;
  if (INTRO_PARAM === '1') return true;
  return REC;
}

function isMateStep(game, steps, j, xiangqi) {
  const st = steps[j];
  if (!st) return false;
  if (!xiangqi) return Boolean(st.san && st.san.endsWith('#'));
  const pts = points(game.result ?? game.tags.Result);
  return Boolean(j === steps.length - 1 && st.check && pts && pts.w !== pts.b && /将死/.test(game.tags.Termination || ''));
}

// ---------------------------------------------------------------- 读棋谱
// 支持传目录简写（如 ?files=/runs/g7-c-opus-astra-1 → 自动补 /game.pgn）；
// 仅对 runs/ 棋谱路径（/runs/... 或 runs/...）按 SITE_ROOT 归一化为完整 URL，绝不改写 /rec/... 与 /viewer/test/fixtures/...；
// 当路径以 /game.pgn 结尾且未显式传同目录 analysis.jsonl 时，自动尝试伴随加载同目录 analysis.jsonl（404 静默忽略）。
function resolveInputPath(raw) {
  const clean = raw.trim().replace(/\/+$/, '');
  const target = /\.(pgn|jsonl)$/i.test(clean) ? clean : `${clean}/game.pgn`;
  return /^\/?runs\//.test(target) ? new URL(target.replace(/^\/+/, ''), SITE_ROOT).href : target;
}

async function fetchTexts(paths) {
  const norm = paths.map(resolveInputPath);
  const explicit = new Set(norm);
  const groups = await Promise.all(norm.map(async (p) => {
    const res = await fetch(p);
    if (!res.ok) throw new Error(L.fetchErr(p, res.status));
    const main = { name: p, text: decodeText(new Uint8Array(await res.arrayBuffer())) };
    if (!/(^|\/)game\.pgn$/i.test(p)) return [main];
    const ana = p.replace(/game\.pgn$/i, 'analysis.jsonl');
    if (explicit.has(ana)) return [main];
    explicit.add(ana);
    try {
      const aRes = await fetch(ana);
      if (aRes.ok) return [main, { name: ana, text: decodeText(new Uint8Array(await aRes.arrayBuffer())) }];
    } catch { /* 同目录无 analysis.jsonl 时静默忽略 */ }
    return [main];
  }));
  return groups.flat();
}

function parseGames(inputs) {
  return loadGamesWithAnalysis(inputs).map(({ game, rep }) => {
    const notes = game.moves.slice(0, rep.steps.length).map(moveNote);
    const startTurn = rep.kind === 'xiangqi'
      ? (/\sb(\s|$)/.test(rep.start) ? 'b' : 'w')
      : rep.start.split(' ')[1];
    return { game, rep, notes, startTurn, tokens: thinkTotals(notes), xiangqi: rep.kind === 'xiangqi' };
  });
}

// ---------------------------------------------------------------- 一格画面要显示什么（纯数据）
// final：画成终局那格（横幅、比分加上这盘、「胜」）。播放时走完最后一步那格还不是终局，下一格 result 才是；
// 这时两边都不点亮（棋已经下完，不该让输的一方亮着等走棋）。
function frameData(games, gi, ply, final = true) {
  const g = games[gi], { game, rep, notes, startTurn, tokens, xiangqi } = g;
  const steps = rep.steps;
  ply = Math.max(0, Math.min(ply, steps.length));
  const ended = ply === steps.length && points(game.result ?? game.tags.Result) !== null;
  const over = ended && final;
  const pts = over ? points(game.result ?? game.tags.Result) : null;
  const match = games.length > 1;
  const before = scoresBefore(games.map((x) => x.game), gi);
  const toMove = ply === 0 ? startTurn : steps[ply - 1].side === 'w' ? 'b' : 'w';
  const moveNo0 = startMoveNumber(game);
  const side = (s) => {
    const p = plFor(game, s);
    let j = ply - 1;
    while (j >= 0 && steps[j].side !== s) j--;
    let move = null;
    if (j >= 0) {
      const st = steps[j];
      const n = moveNo0 + Math.floor((j + (startTurn === 'b' ? 1 : 0)) / 2);
      // 广播主题：国象普通将军去掉末尾 '+'，将死步保留 '#'（如 36. Qf7#）；中象沿用中文/WXF 记谱且黑方不带省略号；将死步统一在徽章标注将死 / Mate。
      const mate = isMateStep(game, steps, j, xiangqi);
      const text = xiangqi ? (LANG === 'en' ? st.wxf : st.text) : st.san.replace(/\+$/, '');
      move = {
        text: s === 'w' || xiangqi ? `${n}. ${text}` : `${n}... ${text}`,
        check: st.check && j === ply - 1,
        mate: mate && j === ply - 1,
      };
    }
    const think = tokens.has[s] ? {
      total: fmtTokens(tokens.think[s][ply]),
      delta: ply > 0 && steps[ply - 1].side === s && notes[ply - 1].cmds.think !== undefined
        ? '+' + fmtTokens(notes[ply - 1].cmds.think) : null,
    } : null;
    const score = match ? fmtScore((before[p.key] || 0) + (pts ? pts[s] : 0)) : null;
    return { ...p, disc: s === 'w' ? (xiangqi ? 'red' : 'white') : 'black', move, think, score,
             active: !ended && toMove === s, won: !!pts && pts[s] === 1 };
  };
  const last = ply > 0 ? steps[ply - 1] : null;
  const fen = last ? last.fen : rep.start;
  const inCheck = last && last.check;
  const kingSq = inCheck ? (xiangqi ? xqKingSquare(fen, toMove) : kingSquare(fen, toMove)) : null;
  let banner = null;
  if (over) {
    const r = resultParts(game, xiangqi, LANG);
    banner = { head: r.head, why: r.why, winner: r.winner ? plFor(game, r.winner) : null };
  }
  if (rep.error && ply === steps.length && final) banner = { head: L.unreadable(rep.error.ply, rep.error.text), why: '', winner: null };
  const mated = !!(over && inCheck && pts && pts.w !== pts.b);
  if (banner) {
    if (xiangqi) {
      const matedSq = over && pts && pts.w !== pts.b ? xqKingSquare(fen, pts.w === 1 ? 'b' : 'w') : null;
      banner.xqAvoidInput = { fen, matedSq, lastTo: last?.to || null };
      banner.xqAvoid = bestXqBannerTop(fen, banner.xqAvoidInput);
    } else {
      const matedKingSq = over && pts && pts.w !== pts.b ? kingSquare(fen, pts.w === 1 ? 'b' : 'w') : null;
      banner.matedKingRank = matedKingSq ? Number(matedKingSq[1]) : null;
    }
  }
  return {
    xiangqi, fen, last: last ? { from: last.from, to: last.to } : null, check: kingSq, mated, banner,
    prev: ply > 1 ? steps[ply - 2].fen : ply === 1 ? rep.start : null,   // 走这步之前的局面（画走子滑动用）
    strip: match ? L.gameOf(gi + 1, games.length) : null,
    top: side('b'), bottom: side('w'),
  };
}

// ---------------------------------------------------------------- 画出来
function h(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

// 名字太长时从中间省略（思考深度、比分不截）：逐字从中间去掉，直到放得下。
function fitMiddle(span, full) {
  span.textContent = full;
  if (span.scrollWidth <= span.clientWidth) return;
  const cs = Array.from(full);
  for (let keep = cs.length - 1; keep > 1; keep--) {
    const head = Math.ceil(keep / 2), tail = keep - head;
    span.textContent = cs.slice(0, head).join('') + '…' + cs.slice(cs.length - tail).join('');
    if (span.scrollWidth <= span.clientWidth) return;
  }
}

function renderBar(el, d, evalBadge = null) {
  el.className = 'bar' + (d.active ? ' active' : '') + (d.won ? ' done' : '');
  const row1 = h('div', 'row1');
  row1.append(h('span', 'disc ' + d.disc));
  const name = h('span', 'name');
  row1.append(name);
  if (d.effort) row1.append(h('span', 'effort', '+' + d.effort));
  if (d.won) row1.append(h('span', 'win', L.won));
  if (d.score !== null) row1.append(h('span', 'score', d.score));
  const row2 = h('div', 'row2');
  const mv = h('span', 'move');
  if (d.move) {
    mv.append(h('span', 'mv', d.move.text));
    if (d.move.mate) mv.append(h('span', 'tag tag-mate', L.checkmate));
    else if (d.move.check) mv.append(h('span', 'tag', L.check));
  }
  row2.append(mv);
  if (evalBadge) {
    const right = h('span', 'row2-right');
    right.append(h('span', `eval-readout ${evalBadge.cls}`, evalBadge.text));
    if (d.think) {
      const t = h('span', 'think', L.thinking + ' ' + d.think.total);
      if (d.think.delta) t.append(h('span', 'delta', d.think.delta));
      right.append(t);
    }
    row2.append(right);
  } else if (d.think) {
    const t = h('span', 'think', L.thinking + ' ' + d.think.total);
    if (d.think.delta) t.append(h('span', 'delta', d.think.delta));
    row2.append(t);
  }
  el.replaceChildren(row1, row2);
  fitMiddle(name, d.name);
}

let activeBannerXq = null;

function syncBannerPosition(xiangqi = games[pos.gi]?.xiangqi) {
  const b = $('banner');
  if (!b || b.hidden || !broadcastActive) return;
  const area = $('board-area').getBoundingClientRect();
  const bd = $(xiangqi ? 'board-xq' : 'board-chess').getBoundingClientRect();
  if (bd.width > 0 && area.width > 0) {
    b.style.left = `${(bd.left - area.left + bd.width / 2).toFixed(1)}px`;
    b.style.right = 'auto';
  }
  const head = b.querySelector('.b-head');
  if (head) {
    b.classList.remove('split');
    if (head.scrollWidth > head.clientWidth) b.classList.add('split');
  }
  const name = b.querySelector('.b-name .name');
  if (name?.dataset.fullName) fitMiddle(name, name.dataset.fullName);
  if (xiangqi && activeBannerXq && bd.height > 0) {
    const br = b.getBoundingClientRect();
    if (br.height > 0) {
      const av = bestXqBannerTop(activeBannerXq.fen, {
        ...activeBannerXq,
        bannerHeightRatio: br.height / bd.height,
      });
      const topPx = (bd.top - area.top) + (av.topPct / 100) * bd.height;
      b.style.top = `${topPx.toFixed(1)}px`;
      b.dataset.avoidPos = av.avoidPos;
    }
  }
}

// 终局横幅：第一行「黑方胜 · 将死」（放不下就把原因挪到下一行、小一号）；第二行胜方名字，太长从中间省略，和棋没有这行。
// 轻量化暗玻卡片，水平对齐棋盘中心：国象按被将死王排位避让（5–8 排 62%，1–4 排 38%），中象按真实盘面棋子分布与实测卡片高度动态避让。
function showBanner(d, xiangqi = false) {
  const b = $('banner');
  b.hidden = !d;
  b.classList.remove('split');
  b.style.top = '';
  b.style.left = '';
  b.style.right = '';
  delete b.dataset.avoidPos;
  activeBannerXq = xiangqi && d?.xqAvoidInput ? d.xqAvoidInput : null;
  if (!d) return;
  const head = h('div', 'b-head');
  head.append(h('span', 'res', d.head));
  if (d.why) head.append(h('span', 'sep', ' · '), h('span', 'why', d.why));
  const kids = [head];
  if (d.winner) {
    const row = h('div', 'b-name');
    const name = h('span', 'name');
    name.dataset.fullName = d.winner.name;
    row.append(name);
    if (d.winner.effort) row.append(h('span', 'effort', '+' + d.winner.effort));
    kids.push(row);
  }
  b.replaceChildren(...kids);
  if (xiangqi) {
    const av = d.xqAvoid || { topPct: 50, avoidPos: 'center' };
    b.style.top = `${av.topPct}%`;
    b.dataset.avoidPos = av.avoidPos;
  } else {
    const r = d.matedKingRank;
    if (r >= 5) {
      b.style.top = '62%';
      b.dataset.avoidPos = 'lower';
    } else if (r >= 1 && r <= 4) {
      b.style.top = '38%';
      b.dataset.avoidPos = 'upper';
    } else {
      b.style.top = '50%';
      b.dataset.avoidPos = 'center';
    }
  }
  syncBannerPosition(xiangqi);
}

// 首局 3D 品牌开场（broadcast 国象，静止帧复用）：文字清爽落在中上部深暗负空间，绝不压住下方双王特写。
function showIntro() {
  const box = $('intro');
  const first = games[0];
  if (!first) return;
  const kinds = [...new Set(games.map((g) => (g.xiangqi ? L.xiangqi : L.chess)))].join(' / ');
  const wp = displayPlayer(first.game, 'w', { lang: LANG, names: NAMES });
  const bp = displayPlayer(first.game, 'b', { lang: LANG, names: NAMES });

  const inner = h('div', 'bc-intro-inner');
  const eyebrow = h('div', 'bc-intro-eyebrow', `${kinds} · ${L.matchSeries(games.length)}`);
  const matchup = h('div', 'bc-intro-matchup');

  const names = [];
  const makeSide = (p, cls) => {
    const col = h('div', `bc-intro-player ${cls}`);
    const nm = h('div', 'bc-intro-name');
    col.append(nm);
    names.push([nm, p.name]);
    if (p.effort) col.append(h('span', 'bc-intro-effort', '+' + p.effort));
    return col;
  };
  const vs = h('div', 'bc-intro-vs');
  vs.append(h('span', 'bc-intro-vs-line'), h('span', 'bc-intro-vs-text', L.vsHero), h('span', 'bc-intro-vs-line'));

  matchup.append(makeSide(wp, 'white'), vs, makeSide(bp, 'black'));
  inner.append(eyebrow, matchup);
  box.replaceChildren(inner);
  for (const [el, full] of names) fitMiddle(el, full);
}

function fitCompactSummary() {
  if (layoutMode !== 'compact') return;
  const box = $('summary');
  if (!box || box.hidden || box.scrollHeight <= box.clientHeight + 1) return;
  box.classList.add('bc-sum-long', 'bc-sum-tight');
  const caps = box.querySelector('.bc-sum-caps');
  const legend = box.querySelector('.bc-sum-legend');
  if (caps?.classList.contains('grid-2') && box.scrollHeight > box.clientHeight + 1) {
    caps.classList.replace('grid-2', 'grid-3');
    if (legend) legend.hidden = false;
  }
  if (box.scrollHeight <= box.clientHeight + 1) return;
  if (caps) {
    const trail = caps.parentElement;
    let moreEl = trail.querySelector(':scope > .bc-sum-more');
    let omitted = moreEl ? Number(moreEl.dataset.omitted) || 0 : 0;
    if (!moreEl) {
      moreEl = h('div', 'bc-sum-more');
      trail.append(moreEl);
    }
    while (caps.children.length > 0 && box.scrollHeight > box.clientHeight + 1) {
      caps.lastElementChild.remove();
      omitted++;
      moreEl.dataset.omitted = String(omitted);
      moreEl.textContent = L.moreGamesOmitted(omitted);
    }
    if (omitted === 0) moreEl.remove();
    else if (caps.children.length === 0) {
      caps.hidden = true;
      if (legend) legend.hidden = true;
    }
  }
  const multi = box.querySelector('.bc-sum-multi');
  if (multi && box.scrollHeight > box.clientHeight + 1) {
    let morePlayersEl = multi.querySelector(':scope > .bc-sum-more-players');
    let omittedPlayers = morePlayersEl ? Number(morePlayersEl.dataset.omitted) || 0 : 0;
    if (!morePlayersEl) {
      morePlayersEl = h('div', 'bc-sum-more bc-sum-more-players');
      multi.append(morePlayersEl);
    }
    const rows = [...multi.querySelectorAll(':scope > .bc-sum-mrow')];
    while (rows.length > 1 && box.scrollHeight > box.clientHeight + 1) {
      rows.pop().remove();
      omittedPlayers++;
      morePlayersEl.dataset.omitted = String(omittedPlayers);
      morePlayersEl.textContent = L.morePlayersOmitted(omittedPlayers);
    }
    if (omittedPlayers === 0) morePlayersEl.remove();
  }
}

// 总比分画面（多盘连播播完后的一格，docs/viewer.md「播放」的 kind=end）：
// 统一渲染去嵌套大字号通透版（直接浮在暗场底图上 + 单层逐局轨迹列表）；纯中象系列切换为东方暗场底图。
function showSummary() {
  if (!games.length) return;
  const box = $('summary');
  box.classList.remove('bc-sum-long', 'bc-sum-tight');
  box.classList.toggle('summary-xq', games.every((g) => g.xiangqi));
  const kinds = [...new Set(games.map((g) => (g.xiangqi ? L.xiangqi : L.chess)))].join(' / ');
  const rawGames = games.map((g) => g.game);
  const ranked = totals(rawGames, NAMES, { display: true, lang: LANG });
  // 仅当确为两位不同棋手对阵（ranked.length === 2）才渲染双栏大比分视图；自弈（1 人）或 3+ 人混战优雅回退单列排名视图。
  let pair = ranked;
  if (ranked.length === 2) {
    const firstWhiteKey = playerOf(rawGames[0], 'w').key;
    const idx = ranked.findIndex((p) => p.key === firstWhiteKey);
    if (idx === 1) pair = [ranked[1], ranked[0]];
  }
  const maxScore = Math.max(...pair.map((p) => p.score));
  const minScore = Math.min(...pair.map((p) => p.score));
  const hasLeader = pair.length > 1 && maxScore > minScore;

  const top = h('div', 'bc-sum-top');
  top.append(
    h('div', 'bc-sum-eyebrow', `${kinds} · ${L.matchSeries(games.length)}`),
    h('div', 'bc-sum-sub', L.finalScoreTitle),
  );

  const scoreBlock = h('div', 'bc-sum-score-block');
  const names = [];
  if (pair.length === 2) {
    const [leftP, rightP] = pair;
    const leftWon = hasLeader && leftP.score === maxScore;
    const rightWon = hasLeader && rightP.score === maxScore;
    const scoreline = h('div', 'bc-sum-scoreline');
    scoreline.append(
      h('span', 'bc-sum-num' + (leftWon ? ' winner' : hasLeader ? ' runner' : ' tied'), fmtScore(leftP.score)),
      h('span', 'bc-sum-colon', ':'),
      h('span', 'bc-sum-num' + (rightWon ? ' winner' : hasLeader ? ' runner' : ' tied'), fmtScore(rightP.score)),
    );
    const playersRow = h('div', 'bc-sum-players');
    for (const [p, isWin] of [[leftP, leftWon], [rightP, rightWon]]) {
      const col = h('div', 'bc-sum-player' + (isWin ? ' winner' : ''));
      const nm = h('div', 'bc-sum-pname');
      col.append(nm);
      names.push([nm, p.name]);
      const meta = h('div', 'bc-sum-meta');
      if (p.effort) meta.append(h('span', 'bc-sum-effort', '+' + p.effort));
      if (isWin) meta.append(h('span', 'bc-sum-crown', L.matchWinner));
      if (meta.childNodes.length) col.append(meta);
      playersRow.append(col);
    }
    scoreBlock.append(scoreline, playersRow);
  } else {
    const multi = h('div', 'bc-sum-multi');
    for (const p of ranked) {
      const isWin = hasLeader && p.score === maxScore;
      const row = h('div', 'bc-sum-mrow' + (isWin ? ' winner' : ''));
      const nm = h('span', 'bc-sum-pname');
      row.append(nm);
      names.push([nm, p.name]);
      if (p.effort) row.append(h('span', 'bc-sum-effort', '+' + p.effort));
      row.append(h('span', 'bc-sum-mscore' + (isWin ? ' winner' : ''), fmtScore(p.score)));
      multi.append(row);
    }
    scoreBlock.append(multi);
  }

  const longMatch = games.length > 4;
  if (longMatch || ranked.length > 2) box.classList.add('bc-sum-long');
  const capsCls = games.length > 16 ? 'bc-sum-caps grid-3' : longMatch ? 'bc-sum-caps grid-2' : 'bc-sum-caps';

  const trailItems = matchTrail(games.map((g) => ({ ...g.game, xiangqi: g.xiangqi })), NAMES, { display: true, lang: LANG });
  const shortByKey = new Map();
  for (const item of trailItems) {
    if (!shortByKey.has(item.white.key)) shortByKey.set(item.white.key, item.white.short);
    if (!shortByKey.has(item.black.key)) shortByKey.set(item.black.key, item.black.short);
  }
  const shortCounts = new Map();
  for (const p of ranked) {
    const sh = shortByKey.get(p.key) || p.name;
    shortCounts.set(sh, (shortCounts.get(sh) || 0) + 1);
  }
  const playerCodes = new Map();
  const legend = h('div', 'bc-sum-legend');
  ranked.forEach((p, idx) => {
    const code = `P${idx + 1}`;
    playerCodes.set(p.key, code);
    const base = shortByKey.get(p.key) || p.name;
    const label = shortCounts.get(base) > 1 && p.effort ? `${base} +${p.effort}` : base;
    const entry = h('span', 'bc-sum-legend-item');
    entry.append(h('span', 'bc-sum-legend-code', `${code}=`), h('span', 'bc-sum-legend-name', label));
    if (idx > 0) legend.append(h('span', 'bc-sum-legend-sep', '·'));
    legend.append(entry);
  });

  const trail = h('div', 'bc-sum-trail');
  trail.append(h('div', 'bc-sum-trail-head', L.matchTrailTitle));
  legend.hidden = games.length <= 16;
  trail.append(legend);
  const caps = h('div', capsCls);
  for (const item of trailItems) {
    const cap = h('div', 'bc-cap' + (item.winner === 'w' || item.winner === 'b' ? ' decisive' : item.winner === 'draw' ? ' draw' : ''));
    cap.append(h('span', 'bc-cap-g', L.gameShort(item.index)));

    const match = h('div', 'bc-cap-match');
    const wSide = h('span', 'bc-cap-side' + (item.winner === 'w' ? ' won' : ''));
    wSide.append(
      h('span', 'bc-cap-disc ' + (item.xiangqi ? 'disc-red' : 'w')),
      h('span', 'bc-cap-name', item.white.short),
      h('span', 'bc-cap-code', playerCodes.get(item.white.key) || 'P?'),
    );
    const bSide = h('span', 'bc-cap-side' + (item.winner === 'b' ? ' won' : ''));
    bSide.append(
      h('span', 'bc-cap-disc b'),
      h('span', 'bc-cap-name', item.black.short),
      h('span', 'bc-cap-code', playerCodes.get(item.black.key) || 'P?'),
    );
    match.append(wSide, h('span', 'bc-cap-vs', L.vsShort), bSide);

    const resWrap = h('div', 'bc-cap-res');
    resWrap.append(h('span', 'bc-cap-score', item.scoreText), h('span', 'bc-cap-why', item.shortReason));
    cap.append(match, resWrap);
    caps.append(cap);
  }
  trail.append(caps);
  box.replaceChildren(top, scoreBlock, trail);
  fitCompactSummary();
  for (const [el, full] of names) fitMiddle(el, full);
}

// 标题画面（每盘开头一格，盖在开局局面上）：第几局（多盘时），双方全称与思考深度，红 / 白方在前。
// 不写棋种（棋盘一看便知，用户 2026-09-30）；名字前补厂商，网址参数 vendor=0 不补。
// 卡片左右各离棋盘边 24：象棋棋盘比页面窄，按棋盘实际位置算，两种棋看着一样。
function showTitle(gi) {
  const g = games[gi], box = $('title');
  const kids = games.length > 1 ? [h('div', 't-head', L.gameOf(gi + 1, games.length))] : [];
  const names = [];
  for (const s of ['w', 'b']) {
    if (s === 'b') kids.push(h('div', 't-vs', L.vs));
    const p = VENDOR
      ? displayPlayer(g.game, s, { lang: LANG, names: NAMES })
      : fullName(g.game, s, false, NAMES);
    const row = h('div', 't-row');
    row.append(h('span', 'disc ' + (s === 'w' ? (g.xiangqi ? 'red' : 'white') : 'black')));
    const name = h('span', 'name');
    row.append(name);
    if (p.effort) row.append(h('span', 'effort', '+' + p.effort));
    kids.push(row);
    names.push([name, p.name]);
  }
  box.replaceChildren(...kids);
  const area = $('board-area').getBoundingClientRect(), bd = $(g.xiangqi ? 'board-xq' : 'board-chess').getBoundingClientRect();
  box.style.left = `${bd.left - area.left + TITLE_INSET}px`;
  box.style.right = `${area.right - bd.right + TITLE_INSET}px`;
  box.hidden = false;
  for (const [el, full] of names) fitMiddle(el, full);
}

// ---------------------------------------------------------------- 宽版右栏 / 手机面板与导航链接
// 换了一盘（或换了棋谱）才重建对局信息和着法列表；同一盘里走动只改高亮和下面的评注。
let side = { games: null, gi: -1, hasNav: false, backKey: '', showPiecesToggle: false, showXqStyleToggle: false, cells: new Map() };
let hasUrlFiles = false;
let manualStepped = false;
let urlTimer = null;
let backContext = null;

const HOME_KEEP_PARAMS = ['eval', 'intro', 'pieces', 'xqstyle'];

function piecesSkinUrlValue(skin = piecesSkin) {
  const rawParam = (params.get('pieces') || '').trim().toLowerCase();
  const hasChessGame = games.some((g) => !g.xiangqi);
  if (skin === 'sculpted' && (hasChessGame || rawParam === 'sculpted')) return 'sculpted';
  if (!REC && skin === 'modern' && (hasChessGame || params.has('pieces')) && readSavedPiecesSkin() === 'sculpted') return 'modern';
  return null;
}

function xqStyleUrlValue(style = xqStyle) {
  const rawParam = (params.get('xqstyle') || '').trim().toLowerCase();
  const hasXqGame = games.some((g) => g.xiangqi);
  if (style === 'classic' && (hasXqGame || rawParam === 'classic')) return 'classic';
  if (!REC && style === 'new' && (hasXqGame || params.has('xqstyle')) && readSavedXqStyle() === 'classic') return 'new';
  return null;
}

function appendKeptHomeParams(q) {
  for (const k of HOME_KEEP_PARAMS) {
    const v = k === 'pieces'
      ? piecesSkinUrlValue()
      : k === 'xqstyle'
        ? xqStyleUrlValue()
        : params.get(k);
    if (v !== null && v !== '') q.set(k, v);
  }
}

function homeHref(lang = LANG) {
  const q = new URLSearchParams();
  if (lang === 'en') q.set('lang', 'en');
  appendKeptHomeParams(q);
  const s = q.toString();
  return location.pathname + (s ? `?${s}` : '');
}

function buildStateUrl({ lang = LANG, dropAutoplay = manualStepped, pieces = piecesSkin, xqstyle = xqStyle } = {}) {
  const q = new URLSearchParams();
  if ((hasUrlFiles || !games.length) && params.has('files')) q.set('files', params.get('files'));
  if (lang === 'en') q.set('lang', 'en');
  for (const k of ['eval', 'intro', 'introhold', 'layout', 'names', 'sound', 'vol', 'vendor', 'title', 'gap', 'openhold', 'titlehold', 'resulthold', 'summaryhold', 'anim']) {
    if (params.has(k)) q.set(k, params.get(k));
  }
  const piecesVal = piecesSkinUrlValue(pieces);
  if (piecesVal) q.set('pieces', piecesVal);
  const xqVal = xqStyleUrlValue(xqstyle);
  if (xqVal) q.set('xqstyle', xqVal);
  if (!dropAutoplay && params.has('autoplay')) q.set('autoplay', params.get('autoplay'));
  if (hasUrlFiles && games.length) {
    if (summaryShown()) {
      q.set('summary', '1');
    } else if (!introShown()) {
      if (games.length > 1) q.set('game', String(pos.gi + 1));
      if (pos.ply > 0) q.set('ply', String(pos.ply));
    }
  } else if (!games.length && params.has('files')) {
    for (const k of ['game', 'ply', 'summary']) if (params.has(k)) q.set(k, params.get(k));
  }
  const s = q.toString().replace(/%2F/gi, '/').replace(/%2C/gi, ',');
  return location.pathname + (s ? `?${s}` : '');
}

function syncNavLinks() {
  const nextLang = LANG === 'en' ? 'zh' : 'en';
  const href = !games.length && !params.has('files') ? homeHref(nextLang) : buildStateUrl({ lang: nextLang, dropAutoplay: true });
  for (const a of document.querySelectorAll('a.lang-switch')) a.href = href;
  for (const a of document.querySelectorAll('a.home-link')) a.href = homeHref();
}

function scheduleReplaceUrl() {
  if (REC || !hasUrlFiles) return;
  clearTimeout(urlTimer);
  urlTimer = setTimeout(() => {
    urlTimer = null;
    if (REC || !hasUrlFiles || playing || !games.length) return;
    const url = buildStateUrl({ lang: LANG, dropAutoplay: true });
    try { history.replaceState(history.state, '', url); } catch { /* 受限沙箱静默忽略 */ }
  }, 150);
}

function renderSide(gi, ply, final) {
  const g = games[gi], { game, rep, notes, startTurn, xiangqi } = g;
  const steps = rep.steps;
  const wantNav = !REC && hasUrlFiles;
  const showPiecesToggle = !REC && FORCED !== 'compact' && !xiangqi;
  const showXqStyleToggle = !REC && FORCED !== 'compact' && xiangqi;
  const backKey = backContext ? `${backContext.page}:${JSON.stringify(backContext.params)}` : '';
  if (
    side.games !== games
    || side.gi !== gi
    || side.hasNav !== wantNav
    || side.backKey !== backKey
    || side.showPiecesToggle !== showPiecesToggle
    || side.showXqStyleToggle !== showXqStyleToggle
  ) {
    side = { games, gi, hasNav: wantNav, backKey, showPiecesToggle, showXqStyleToggle, cells: new Map() };
    // 对局信息：棋种（保持第一个 span 为棋种名）、第几局（多盘时是下拉框，可以换盘）、末尾导航与中英切换
    const head = [h('span', null, xiangqi ? L.xiangqi : L.chess)];
    if (games.length > 1) {
      const sel = h('select');
      sel.id = 's-game';
      sel.title = L.switchGame;
      games.forEach((x, i) => {
        const o = h('option', null, L.gameItem(i + 1, plFor(x.game, 'w').name, plFor(x.game, 'b').name, x.game.result ?? x.game.tags.Result ?? '*'));
        o.value = i;
        sel.append(o);
      });
      sel.value = gi;
      head.push(sel);
    }
    if (showPiecesToggle) {
      const seg = h('div', 'pieces-seg');
      seg.id = 's-pieces';
      seg.setAttribute('role', 'group');
      seg.setAttribute('aria-label', L.piecesSwitchTitle);
      seg.title = L.piecesSwitchTitle;
      seg.dataset.pieces = piecesSkin;
      for (const [skin, label] of [
        ['modern', L.piecesModern],
        ['sculpted', L.piecesSculpted],
      ]) {
        const b = h('button', 'pieces-opt' + (piecesSkin === skin ? ' active' : ''), label);
        b.type = 'button';
        b.dataset.pieces = skin;
        b.setAttribute('aria-pressed', String(piecesSkin === skin));
        seg.append(b);
      }
      head.push(seg);
    }
    if (showXqStyleToggle) {
      const seg = h('div', 'pieces-seg xqstyle-seg');
      seg.id = 's-xqstyle';
      seg.setAttribute('role', 'group');
      seg.setAttribute('aria-label', L.xqStyleSwitchTitle);
      seg.title = L.xqStyleSwitchTitle;
      seg.dataset.xqstyle = xqStyle;
      for (const [st, label] of [
        ['new', L.xqStyleNew],
        ['classic', L.xqStyleClassic],
      ]) {
        const b = h('button', 'pieces-opt xqstyle-opt' + (xqStyle === st ? ' active' : ''), label);
        b.type = 'button';
        b.dataset.xqstyle = st;
        b.setAttribute('aria-pressed', String(xqStyle === st));
        seg.append(b);
      }
      head.push(seg);
    }
    if (wantNav) {
      const nav = h('div', 's-nav');
      if (backContext) {
        const back = h('a', 'nav-pill back-link', backContext.page === 'series' ? L.backSeries : L.backCatalog);
        back.href = buildBackHref(backContext, LANG);
        nav.append(back);
      }
      const home = h('a', 'nav-pill home-link', L.home);
      home.href = homeHref();
      nav.append(home);
      if (!backContext) {
        const series = h('a', 'nav-pill series-link', L.navSeriesShort);
        series.href = pageHref('series', xiangqi ? { variant: 'xiangqi' } : {}, LANG);
        const cat = h('a', 'nav-pill catalog-link', L.navCatalogShort);
        cat.href = pageHref('catalog', {}, LANG);
        nav.append(series, cat);
      }
      const lang = h('a', 'nav-pill lang-switch', LANG === 'en' ? '中文' : 'EN');
      lang.href = buildStateUrl({ lang: LANG === 'en' ? 'zh' : 'en', dropAutoplay: true });
      nav.append(lang);
      head.push(nav);
    }
    $('s-head').replaceChildren(...head);
    // 双方：圆片、全称、思考深度；最后一行结果
    const ps = ['w', 'b'].map((s) => {
      const p = displayPlayer(game, s, { lang: LANG, names: NAMES }), row = h('div', 'p');
      row.append(h('span', 'disc ' + (s === 'w' ? (xiangqi ? 'red' : 'white') : 'black')), h('span', 'pname', p.name));
      if (p.effort) { const e = h('span', 'eff', L.effort + ' '); e.append(h('b', null, p.effort)); row.append(e); }
      return row;
    });
    const res = rep.error ? L.unreadable(rep.error.ply, rep.error.text) : resultText(game, xiangqi, LANG) || L.unfinished;
    $('s-players').replaceChildren(...ps, h('div', 'res', L.result + res));
    // 着法列表：开局一格，之后每回合一行（回合号、红 / 白、黑），末尾写结果
    const list = [];
    const start = h('div', 'r');
    const s0 = h('div', 'm start', L.start);
    s0.dataset.ply = 0;
    side.cells.set(0, s0);
    start.append(h('div', 'no'), s0);
    list.push(start);
    for (const r of moveRows(steps, game.moves, startTurn, startMoveNumber(game), xiangqi, LANG === 'en')) {
      const row = h('div', 'r');
      row.append(h('div', 'no', r.no + '.'));
      for (const s of ['w', 'b']) {
        const c = h('div', 'm', r[s] ? r[s].text : '');
        if (r[s]) {
          c.dataset.ply = r[s].ply;
          const nag = game.moves[r[s].ply - 1].nags[0];
          if ([2, 4, 6].includes(nag)) c.classList.add('bad');
          if ([1, 3, 5].includes(nag)) c.classList.add('good');
          side.cells.set(r[s].ply, c);
        } else c.style.visibility = 'hidden';
        row.append(c);
      }
      list.push(row);
    }
    list.push(h('div', 'end', res));
    $('s-moves').replaceChildren(...list);
  }
  const sel = $('s-game');
  if (sel) sel.value = gi;
  // 先更新 #s-note 再量 #s-moves 高度与滚动位置，避免首帧 #s-note 撑高后挤矮 #s-moves 导致当前步落出可视区
  $('s-note').replaceChildren(...noteView(g, ply, final));
  for (const c of $('s-moves').querySelectorAll('.cur')) c.classList.remove('cur');
  const cell = side.cells.get(ply);
  if (cell) {
    cell.classList.add('cur');
    ensureMoveVisible(ply);
  }
  syncNavLinks();
}

function ensureMoveVisible(ply = pos.ply) {
  const cell = side.cells.get(ply);
  const box = $('s-moves');
  if (!cell || !box || box.clientHeight <= 0) return;
  if (layoutMode === 'mobile') {
    const row = cell.closest('.r') || cell;
    const rTop = row.offsetTop, rBot = rTop + row.offsetHeight;
    if (rTop < box.scrollTop) box.scrollTop = rTop;
    else if (rBot > box.scrollTop + box.clientHeight) box.scrollTop = rBot - box.clientHeight;
    return;
  }
  const br = box.getBoundingClientRect();
  const cr = cell.getBoundingClientRect();
  const visTop = br.top + box.clientTop;
  const visBot = visTop + box.clientHeight;
  const pad = Math.min(8, Math.max(0, Math.floor((box.clientHeight - cr.height) / 2)));
  if (cr.top < visTop + pad) {
    box.scrollTop = Math.max(0, box.scrollTop - (visTop + pad - cr.top));
  } else if (cr.bottom > visBot - pad) {
    box.scrollTop += cr.bottom - (visBot - pad);
  }
}

// 当前这步的评注：记谱、标注、谁走的；各项数字（带中文标签）；理由文字；不认识的命令原样列出。
function noteView(g, ply, final) {
  const { game, rep, notes, startTurn, xiangqi } = g;
  if (ply === 0) {
    const kids = [h('div', 'n-head', L.startPos)];
    if (game.pre.length) kids.push(h('div', 'lbl', L.comment), h('div', 'why', game.pre.join('\n')));
    return kids;
  }
  const st = rep.steps[ply - 1], note = notes[ply - 1], move = game.moves[ply - 1];
  const no = startMoveNumber(game) + Math.floor((ply - 1 + (startTurn === 'b' ? 1 : 0)) / 2);
  const text = xiangqi ? (LANG === 'en' ? st.wxf : st.text) : st.san;
  const head = h('div', 'n-head', `${no}${st.side === 'w' || xiangqi ? '.' : '...'} ${text}`);   // 象棋黑方不带省略号
  for (const n of move.nags) head.append(h('span', 'nag' + ([2, 4, 6].includes(n) ? ' bad' : [1, 3, 5].includes(n) ? ' good' : ''), nagLabel(n, LANG)));
  if (st.check) {
    const mateTag = isMateStep(game, rep.steps, ply - 1, xiangqi);
    head.append(h('span', 'nag bad', mateTag ? L.checkmate : L.check));
  }
  const p = plFor(game, st.side);
  head.append(h('span', 'who', p.name + (p.effort ? ' +' + p.effort : '')));
  const kids = [head];
  const ev = formatStepEval(st, xiangqi, LANG);
  if (ev) {
    const evalBox = h('div', 'n-eval');
    const addEv = (cls, kText, vText, strong = false) => {
      const item = h('span', 'ev-item' + (cls ? ' ' + cls : ''));
      item.append(h('span', 'ev-k', kText), ' ', h(strong ? 'b' : 'span', 'ev-v', vText));
      evalBox.append(item);
    };
    if (ev.score) addEv('', ev.scoreLabel, ev.score, true);
    if (ev.wp) addEv('', ev.wpLabel, ev.wp, false);
    if (ev.best) addEv('ev-best', ev.bestLabel, ev.best, true);
    kids.push(evalBox);
  }
  const items = noteItems(note, LANG);
  if (items.length) {
    const dl = h('dl');
    for (const it of items) {
      dl.append(h('dt', null, it.label));
      dl.append(h('dd', ['illegal', 'flagged', 'empty'].includes(it.key) && it.value !== '0' ? 'warn' : null, it.value));
    }
    kids.push(dl);
  }
  if (note.text) {
    kids.push(h('div', 'lbl', L.reason));
    const segs = splitWarnings(note.text);
    if (segs.some((s) => s.warn)) {
      const whyWrap = h('div', 'why why-split');
      segs.forEach((s, idx) => {
        if (idx > 0) whyWrap.append(' ');
        whyWrap.append(h('div', s.warn ? 'why-warn' : 'why-body', s.text));
      });
      kids.push(whyWrap);
    } else {
      kids.push(h('div', 'why', note.text));
    }
  }
  if (note.unknown.length) kids.push(h('div', 'lbl', L.otherCmds), h('div', 'raw', note.unknown.join(' ')));
  if (!ev && !items.length && !note.text && !note.unknown.length) kids.push(h('div', 'none', L.noNote));
  if (final && ply === rep.steps.length) {
    const r = rep.error ? L.unreadable(rep.error.ply, rep.error.text) : resultText(game, xiangqi, LANG);
    if (r) kids.push(h('div', 'lbl', L.finalLbl), h('div', null, r));
  }
  return kids;
}

let games = [];
const boards = {};
let pos = { gi: 0, ply: 0, opts: {} };   // 现在画着哪一格（总比分 / 开场格不改它）
let layoutMode = 'compact';
let lastViewportW = typeof innerWidth === 'number' ? innerWidth : 0;
const hasSide = () => layoutMode === 'wide' || layoutMode === 'mobile';
let evalStateTracker = { gi: -1, available: false, pct: null, anim: null };

function stopEvalAnim(reset = false) {
  if (evalStateTracker.anim) {
    try { evalStateTracker.anim.finish(); } catch { /* 动画已结束 */ }
    evalStateTracker.anim = null;
  }
  if (reset) evalStateTracker = { gi: -1, available: false, pct: null, anim: null };
}

function updateEvalBar(gi, evalState, xiangqi, animSec) {
  stopEvalAnim();
  const bar = $('eval-bar');
  const slot = wantEvalSlot();
  bar.hidden = !slot;
  if (!slot) {
    bar.classList.remove('eval-hidden');
    evalStateTracker = { gi, available: false, pct: null, anim: null };
    return;
  }
  const showFill = Boolean(evalState && evalState.available);
  bar.classList.toggle('eval-hidden', !showFill);
  const whiteEl = bar.querySelector('.eval-white');
  if (!showFill || !whiteEl) {
    evalStateTracker = { gi, available: false, pct: null, anim: null };
    return;
  }
  const nextPct = evalState.firstPct;
  const prevPct = evalStateTracker.gi === gi && evalStateTracker.available ? evalStateTracker.pct : null;
  // 先写终态高度，仅在 anim > 0 且比例变化时挂载 fill: 'none' 的 300ms WAAPI 动画（严格遵守 document.getAnimations() 契约）
  whiteEl.style.height = `${nextPct}%`;
  bar.dataset.firstPct = nextPct.toFixed(2);
  if (animSec > 0 && prevPct !== null && Math.abs(prevPct - nextPct) > 0.01) {
    const a = whiteEl.animate(
      [{ height: `${prevPct}%` }, { height: `${nextPct}%` }],
      { duration: animSec * 1000, easing: 'ease-in-out', fill: 'none' },
    );
    if (REC) a.pause();
    evalStateTracker.anim = a;
    a.finished.then(() => { if (evalStateTracker.anim === a) evalStateTracker.anim = null; }, () => {});
  }
  evalStateTracker.gi = gi;
  evalStateTracker.available = true;
  evalStateTracker.pct = nextPct;
}

function evalBadgesForBars(evalState, xiangqi) {
  if (!broadcastActive || !evalState || !evalState.available || !evalState.label) {
    return { top: null, bottom: null };
  }
  const cls = evalState.isTerminal
    ? 'adv-result'
    : evalState.side === 'first'
      ? (xiangqi ? 'adv-red' : 'adv-white')
      : evalState.side === 'second'
        ? 'adv-black'
        : 'adv-even';
  const badge = { text: evalState.label, cls };
  return evalState.side === 'second' ? { top: badge, bottom: null } : { top: null, bottom: badge };
}

// opts.final：见 frameData（默认 true，静态看 ply=end 时带横幅）；opts.title：盖上标题画面；
// opts.anim：走子滑动的秒数（0 或不给就不动），rec=1 时动画停在起点等录制脚本拨进度。
async function show(gi, ply, opts = {}) {
  $('stage').classList.remove('summary', 'intro', 'empty', 'error');
  $('summary').hidden = true;
  $('intro').hidden = true;
  $('title').hidden = true;
  ply = Math.max(0, Math.min(ply, games[gi].rep.steps.length));
  pos = { gi, ply, opts };
  const d = frameData(games, gi, ply, opts.final ?? true);
  syncThemeClass(true);
  const evalState = evalFeatureOn()
    ? computeEvalState(games[gi], ply, { applyResult: opts.final ?? true })
    : null;
  const badges = evalBadgesForBars(evalState, d.xiangqi);
  $('strip').hidden = !d.strip;
  $('strip').textContent = d.strip || '';
  renderBar($('bar-top'), d.top, badges.top);
  renderBar($('bar-bottom'), d.bottom, badges.bottom);
  $('board-chess').hidden = d.xiangqi;
  $('board-xq').hidden = !d.xiangqi;
  $('stage').classList.toggle('xq', d.xiangqi);
  updateEvalBar(gi, evalState, d.xiangqi, opts.anim || 0);
  if (!d.xiangqi) boards.chess?.resize();
  const other = d.xiangqi ? boards.chess : boards.xq;
  other?.moves.stop();                   // 换了棋种：另一块棋盘上没走完的那段直接结束
  await (d.xiangqi ? boards.xq : boards.chess).render(d, { anim: opts.anim || 0, paused: REC });
  showBanner(d.banner, d.xiangqi);
  if (opts.title) showTitle(gi);
  if (hasSide()) renderSide(gi, ply, opts.final ?? true);
  await document.fonts.ready;
  // 字体就绪后再对齐一次当前着法可见区与终局横幅水平中心，防止字形宽度/高度回流造成半行裁切
  if (hasSide()) ensureMoveVisible(ply);
  syncBannerPosition(d.xiangqi);
  await frames(2);
}

async function intro() {
  boards.chess?.moves.stop();
  boards.xq?.moves.stop();
  stopEvalAnim(true);
  activeBannerXq = null;
  syncThemeClass(games.length > 0 && !games[0].xiangqi);
  $('stage').classList.remove('summary', 'empty', 'error');
  $('stage').classList.add('intro');
  $('strip').hidden = true;
  $('summary').hidden = true;
  $('title').hidden = true;
  $('banner').hidden = true;
  $('intro').hidden = false;
  showIntro();
  if (hasSide() && games.length) renderSide(0, 0, false);
  await document.fonts.ready;
  await frames(2);
}

async function summary() {
  boards.chess?.moves.stop();
  boards.xq?.moves.stop();
  stopEvalAnim(true);
  activeBannerXq = null;
  syncThemeClass(games.length > 0);
  $('stage').classList.remove('intro', 'empty', 'error');
  $('stage').classList.add('summary');
  $('strip').hidden = true;
  $('intro').hidden = true;
  $('summary').hidden = false;
  showSummary();
  if (hasSide() && games.length) renderSide(pos.gi, pos.ply, true);
  await document.fonts.ready;
  fitCompactSummary();
  await frames(2);
}

// ---------------------------------------------------------------- 播放
let seq = [], cur = -1, done = false;
let chain = Promise.resolve();          // next() 串行：上一格画完才画下一格
let run = 0, playing = false, wake = null;   // run 是自动播放的轮次编号，pause() 让正在跑的那轮作废

function setDone(v) {
  done = v;
  if (v) document.body.dataset.done = '1';
  else delete document.body.dataset.done;
}

const hasEnd = (g) => !!g.rep.error || points(g.game.result ?? g.game.tags.Result) !== null;

function resetSequence() {
  seq = sequence(games.map((g) => ({
    plies: g.rep.steps.length,
    over: hasEnd(g),
    captures: g.rep.steps.map((st) => stepSound(st) === 'capture'),
  })), { ...OPT, intro: wantIntro(), introhold: INTRO_HOLD_SEC });
  cur = -1;
  setDone(false);
}

async function draw(f) {
  if (f.kind === 'intro') {
    await intro();
    return;
  }
  if (f.kind === 'end') {
    if (games.length > 1) await summary();
    else await frames(2);                // 单盘：不改画面
    return;
  }
  await show(f.game, f.ply, { final: f.kind === 'result', title: f.kind === 'title', anim: f.anim });
}

function next() {
  const step = async () => {
    if (!seq.length || cur >= seq.length - 1) return { kind: 'end', hold: 0, anim: 0, sound: null };
    const f = seq[++cur];
    await draw(f);
    if (f.kind === 'end') setDone(true);
    return { kind: f.kind, hold: f.hold, anim: f.anim, sound: f.sound };
  };
  const p = chain.then(step);
  chain = p.catch(() => {});
  return p;
}

function fail(e) {
  document.body.dataset.error = String(e && e.message || e);
  console.error(e);
}

// 自动播放：画一格、停 anim + hold 秒（走子滑动算在这格之内）、再下一格，到 end 那格为止。播完再调从头来。
async function play() {
  if (REC || playing || !seq.length) return;
  clearTimeout(urlTimer);
  urlTimer = null;
  if (done) resetSequence();
  playing = true;
  syncPlay();
  const me = ++run;
  try {
    while (me === run) {
      const r = await next();
      if (me === run) ring(r.sound, r.anim);
      if (me !== run || cur >= seq.length - 1) break;
      await new Promise((ok) => { wake = ok; setTimeout(ok, (r.anim + r.hold) * 1000); });
    }
  } catch (e) {
    fail(e);
  } finally {
    if (me === run) { playing = false; syncPlay(); }
  }
}

function pause() {
  run++;
  playing = false;
  syncPlay();
  if (wake) wake();
}

function syncPlay() {
  const b = $('s-play');
  b.textContent = playing ? L.pause : L.play;
  b.classList.toggle('on', playing);
}

// ---------------------------------------------------------------- 手动跳步（宽版按钮、点着法、键盘）
// 先停下自动播放，画「第 gi 盘走完 ply 个半回合」（走完最后一步时带终局横幅），再把播放位置对到这一格，
// 之后按播放就从这里往下。want 是最近一次要去的位置：连按方向键时按它累加，不等上一格画完。
let want = null;

function seqIndex(gi, ply) {
  let at = -1;                     // 同一位置有几格时取最后一格：开局有标题格（title=1 时）和开局格，最后一步有走子格和结果格
  seq.forEach((f, i) => { if (f.game === gi && f.ply === ply) at = i; });
  return at;
}

function goto(gi, ply) {
  if (!games.length) return Promise.resolve();
  pause();
  gi = Math.max(0, Math.min(games.length - 1, gi));
  ply = Math.max(0, Math.min(games[gi].rep.steps.length, ply));
  const me = want = { gi, ply, final: true };
  const p = chain.then(async () => {
    // 同一盘往前走一步才滑（上一段没走完的由棋盘直接结束）、才响落子 / 吃子声；往回、跳步、换盘直接画、不出声。
    // 停在最后一步还没出横幅时（自动播放停下的那格）再往前，是补上终局那格，响终局声。
    const one = pos.gi === gi && pos.ply === ply - 1 && !summaryShown() && !introShown();
    const fin = pos.gi === gi && pos.ply === ply && pos.opts.final === false && !summaryShown() && !introShown() && hasEnd(games[gi]);
    await show(gi, ply, { anim: one ? OPT.anim : 0 });
    if (one) ring(stepSound(games[gi].rep.steps[ply - 1]), OPT.anim);
    else if (fin) ring('end');
    cur = seqIndex(gi, ply);
    setDone(false);
    if (!REC && hasUrlFiles) {
      manualStepped = true;
      syncNavLinks();
      scheduleReplaceUrl();
    }
  }).finally(() => { if (want === me) want = null; });
  chain = p.catch(() => {});
  return p;
}

const summaryShown = () => $('stage').classList.contains('summary');
const introShown = () => $('stage').classList.contains('intro');
const here = () => want || { ...pos, final: pos.opts.final ?? true };

function step(d) {
  if (introShown()) return d > 0 ? goto(0, 0) : Promise.resolve();
  const { gi, ply, final } = here(), n = games[gi]?.rep.steps.length ?? 0;
  if (d > 0) {
    if (ply < n || !final) return goto(gi, ply + (ply < n ? 1 : 0));   // 播到最后一步还没出横幅时，先补上终局那格
    if (gi < games.length - 1) return goto(gi + 1, 0);
    return Promise.resolve();
  }
  if (ply > 0) return goto(gi, ply - 1);
  if (gi > 0) return goto(gi - 1, Infinity);
  return Promise.resolve();
}

const toStart = () => goto(here().gi, 0);
const toEnd = () => goto(here().gi, Infinity);
const toGame = (d) => goto(here().gi + d, 0);

function toggle() {
  if (playing) pause(); else play();
}

// ---------------------------------------------------------------- 走子音效
// 看棋谱时默认静音（sound=1 打开）。声音文件在载入时读好（不挡 ready），没读好或浏览器还不让出声时就不响。
// 浏览器的自动播放限制：页面上没点过、没按过键时音频是挂起的，第一次点击或按键时恢复。
let audio = null;   // { ctx, bufs: { move, capture, end } }

function loadAudio() {
  if (!SND.on || audio || typeof AudioContext === 'undefined') return;
  const ctx = new AudioContext();
  audio = { ctx, bufs: {} };
  for (const [k, s] of Object.entries(SOUNDS)) {
    fetch(withAssetVer(new URL(s.file, SELF_DIR).href)).then((r) => r.arrayBuffer()).then((b) => ctx.decodeAudioData(b))
      .then((buf) => { audio.bufs[k] = buf; })
      .catch((e) => console.warn(`音效 ${k} 读不了：${e.message || e}`));   // 只是少一声，不影响看棋
  }
  const resume = () => { if (ctx.state === 'suspended') ctx.resume().catch(() => {}); };
  for (const ev of ['pointerdown', 'keydown']) document.addEventListener(ev, resume, true);
}

// 过 delay 秒响一声 sound（null 不响）。
function ring(sound, delay = 0) {
  const buf = audio?.bufs[sound];
  if (!SND.on || !buf) return;
  try {
    const src = audio.ctx.createBufferSource();
    const g = audio.ctx.createGain();
    src.buffer = buf;
    g.gain.value = linear(sound, SND.vol);
    src.connect(g).connect(audio.ctx.destination);
    src.start(audio.ctx.currentTime + delay);
  } catch (e) { console.warn(`音效没放出来：${e.message || e}`); }
}

// ---------------------------------------------------------------- 界面语言
// index.html 里写的是中文；英文界面在这里换掉页面上那几处固定文字（html 的 lang、标题、按钮提示、快捷键提示）。
// 中文界面什么都不动，页面与加语言之前逐字节一致。
function applyLang() {
  if (LANG === 'zh') return;
  document.documentElement.lang = L.htmlLang;
  document.title = L.pageTitle;
  for (const b of $('s-ctrl').querySelectorAll('button')) b.title = L.btn[b.dataset.act];
  syncPlay();
  $('s-keys').replaceChildren(...L.keys.map(([keys, what]) => {
    const sp = h('span');
    keys.forEach((k) => sp.append(h('b', null, k), ' '));
    sp.append(what);
    return sp;
  }));
}

// ---------------------------------------------------------------- 版式
function applyLayout() {
  const mode = FORCED ?? (innerWidth >= WIDE_MIN ? 'wide' : 'mobile');
  const st = $('stage');
  st.classList.toggle('wide', mode === 'wide');
  st.classList.toggle('compact', mode === 'compact');
  st.classList.toggle('mobile', mode === 'mobile');
  document.documentElement.classList.toggle('mobile-scroll', mode === 'mobile');
  const widthChanged = mode === 'mobile' && innerWidth !== lastViewportW;
  const changed = mode !== layoutMode || widthChanged;
  layoutMode = mode;
  lastViewportW = innerWidth;
  boards.chess?.resize();
  syncBannerPosition();
  if (hasSide() && games.length) ensureMoveVisible();
  // 换了版式或手机屏宽变了：棋手条宽度变了（名字从中间省略要重算），面板要补画，把当前这格重画一遍
  if (changed && games.length && !st.classList.contains('summary') && !st.classList.contains('intro') && !st.classList.contains('empty')) {
    const { gi, ply, opts } = pos;
    chain = chain.then(() => show(gi, ply, opts)).catch(() => {});
  }
}

// ---------------------------------------------------------------- 载入
async function ensureBoards(gs = games) {
  // 用到哪种棋就先加载哪种棋盘（棋子图/木纹底图读好、解码完）
  // （cm-chessboard 在构造时按容器尺寸定棋盘大小，所以加载时先让容器显示出来，show() 再按当前这盘切换）
  const hasChess = gs.some((g) => !g.xiangqi);
  const hasXq = gs.some((g) => g.xiangqi);
  const allXq = gs.length > 0 && gs.every((g) => g.xiangqi);
  if (gs.length) {
    syncThemeClass(true);
    $('eval-bar').hidden = !wantEvalSlot();
  }
  const tasks = [];
  if (!boards.chess && hasChess) {
    $('board-chess').hidden = false;
    tasks.push((async () => {
      let cb = new ChessBoard($('board-chess'), { pieces: piecesSkin });
      try {
        await cb.load();
      } catch (err) {
        if (piecesSkin === 'modern') {
          $('board-chess').replaceChildren();
          throw err;
        }
        // 非默认棋子皮肤首次加载失败时自动回退 modern（保留 localStorage 原偏好，最多回退 1 次）
        console.warn(`棋子皮肤 ${piecesSkin} 加载失败，自动回退 modern：${err?.message || err}`);
        $('board-chess').replaceChildren();
        piecesSkin = 'modern';
        desiredPiecesSkin = 'modern';
        syncPiecesControl();
        cb = new ChessBoard($('board-chess'), { pieces: 'modern' });
        try {
          await cb.load();
        } catch (fallbackErr) {
          $('board-chess').replaceChildren();
          throw fallbackErr;
        }
      }
      boards.chess = cb;
    })());
  }
  if (!boards.xq && hasXq) {
    tasks.push((async () => {
      const xq = new XiangqiBoard($('board-xq'), { lang: LANG, style: xqStyle });
      try {
        await xq.load();
      } catch (err) {
        $('board-xq').replaceChildren();
        throw err;
      }
      boards.xq = xq;
    })());
  }
  // 装饰性暗场氛围背景预解码失败时自然回退 CSS 暗底，绝不阻断看谱初始化
  if (hasChess && wantIntro(gs)) {
    tasks.push(decodeImage(withAssetVer(BROADCAST_DIR + 'stage-intro.webp')).catch(() => {}));
  }
  if (gs.length > 1) {
    const sumImg = allXq ? 'xq-stage-summary.webp' : 'stage-summary.webp';
    tasks.push(decodeImage(withAssetVer(BROADCAST_DIR + sumImg)).catch(() => {}));
  }
  await Promise.all(tasks);
}

function syncPiecesControl() {
  const seg = $('s-pieces');
  if (!seg) return;
  seg.dataset.pieces = piecesSkin;
  for (const b of seg.querySelectorAll('button.pieces-opt')) {
    const active = b.dataset.pieces === piecesSkin;
    b.classList.toggle('active', active);
    b.setAttribute('aria-pressed', String(active));
  }
}

async function switchPieces(next) {
  const target = normPiecesSkin(next);
  if (target === piecesSkin && target === desiredPiecesSkin) {
    if (!REC && readSavedPiecesSkin() !== target) {
      try { localStorage.setItem(PIECES_SKIN_KEY, target); } catch { /* 静默忽略 */ }
      syncNavLinks();
      if (hasUrlFiles && games.length) {
        try { history.replaceState(history.state, '', buildStateUrl({ lang: LANG, dropAutoplay: manualStepped })); } catch { /* 静默忽略 */ }
      }
    }
    return;
  }
  const seq = ++piecesSwitchSeq;
  desiredPiecesSkin = target;
  try {
    if (boards.chess) {
      const applied = await boards.chess.setPieces(target);
      if (!applied || seq !== piecesSwitchSeq) return;
    }
    if (seq !== piecesSwitchSeq) return;
    piecesSkin = target;
    if (!REC) {
      try { localStorage.setItem(PIECES_SKIN_KEY, target); } catch { /* 静默忽略 */ }
    }
    syncPiecesControl();
    syncNavLinks();
    if (!REC && hasUrlFiles && games.length) {
      try { history.replaceState(history.state, '', buildStateUrl({ lang: LANG, dropAutoplay: manualStepped })); } catch { /* 静默忽略 */ }
    }
    await frames(2);
  } catch (e) {
    if (seq === piecesSwitchSeq) {
      desiredPiecesSkin = piecesSkin;
      syncPiecesControl();
      syncNavLinks();
      if (!REC && hasUrlFiles && games.length) {
        try { history.replaceState(history.state, '', buildStateUrl({ lang: LANG, dropAutoplay: manualStepped })); } catch { /* 静默忽略 */ }
      }
    }
    throw e;
  }
}

function syncXqStyleControl() {
  const seg = $('s-xqstyle');
  if (!seg) return;
  seg.dataset.xqstyle = xqStyle;
  for (const b of seg.querySelectorAll('button.xqstyle-opt')) {
    const active = b.dataset.xqstyle === xqStyle;
    b.classList.toggle('active', active);
    b.setAttribute('aria-pressed', String(active));
  }
}

async function switchXqStyle(next) {
  const target = normXqStyle(next);
  xqStyle = target;
  if (!REC) {
    try { localStorage.setItem(XQ_STYLE_KEY, target); } catch { /* 静默忽略 */ }
  }
  if (boards.xq) await boards.xq.setStyle(target);
  syncXqStyleControl();
  syncNavLinks();
  if (!REC && hasUrlFiles && games.length) {
    try { history.replaceState(history.state, '', buildStateUrl({ lang: LANG, dropAutoplay: manualStepped })); } catch { /* 静默忽略 */ }
  }
  await frames(2);
}

async function useTexts(texts) {
  const gs = parseGames(texts);
  if (!gs.length) throw new Error('棋谱里没有读到对局');
  pause();
  await chain;
  stopEvalAnim(true);
  $('stage').classList.remove('empty', 'error');
  await ensureBoards(gs);
  games = gs;
  resetSequence();
  delete document.body.dataset.error;
}

function makeSamplesList() {
  if (!L.samples?.length) return null;
  const wrap = h('div', 'h-samples');
  wrap.append(h('div', 'h-title', L.samplesTitle));
  const extra = new URLSearchParams();
  if (LANG === 'en') extra.set('lang', 'en');
  appendKeptHomeParams(extra);
  const tail = extra.toString() ? `&${extra.toString()}` : '';
  for (const [label, path] of L.samples) {
    const a = h('a', 'h-link');
    a.href = `?files=${path}${tail}`;
    a.append(h('span', 'h-name', label), h('span', 'h-arr', '›'));
    wrap.append(a);
  }
  return wrap;
}

function makeHomeTopbar(langHref) {
  const top = h('div', 'h-topbar');
  const inner = h('div', 'h-topbar-inner');
  const left = h('div', 'h-brand-nav');
  const brand = h('a', 'h-top-brand', L.pages.brand);
  brand.href = homeHref();
  const group = h('nav', 'h-nav-group');
  const cur = h('a', 'nav-pill active', L.navFeatured);
  cur.href = homeHref();
  cur.setAttribute('aria-current', 'page');
  const series = h('a', 'nav-pill', L.navSeries);
  series.href = pageHref('series', {}, LANG);
  const cat = h('a', 'nav-pill', L.navCatalog(197));
  cat.href = pageHref('catalog', {}, LANG);
  group.append(cur, series, cat);
  left.append(brand, group);
  const lang = h('a', 'nav-pill lang-switch', LANG === 'en' ? '中文' : 'EN');
  lang.href = langHref;
  inner.append(left, lang);
  top.append(inner);
  return top;
}

function showHint(text, withSamples = false) {
  $('stage').classList.remove('error');
  $('stage').classList.add('empty');
  const box = $('hint');
  const kids = [];
  if (!REC && FORCED !== 'compact') {
    kids.push(makeHomeTopbar(homeHref(LANG === 'en' ? 'zh' : 'en')));
  }
  if (withSamples) {
    kids.push(h('h1', 'h-brand', L.homeBrand));
    const samples = makeSamplesList();
    if (samples) kids.push(samples);
  }
  kids.push(h('div', 'h-msg', text));
  box.replaceChildren(...kids);
}

function showError(err) {
  if (REC) return;
  const raw = String(err && err.message || err);
  const displayErr = location.origin && location.origin !== 'null' ? raw.replaceAll(location.origin, '') : raw;
  $('stage').classList.add('empty', 'error');
  const box = $('hint');
  const kids = [];
  if (FORCED !== 'compact') {
    kids.push(makeHomeTopbar(buildStateUrl({ lang: LANG === 'en' ? 'zh' : 'en' })));
  }
  const card = h('div', 'h-error');
  card.append(h('div', 'e-title', L.errTitle), h('div', 'e-detail', displayErr), h('div', 'e-hint', L.errHint));
  const back = h('a', 'e-home home-link', `← ${L.backHome}`);
  back.href = homeHref();
  card.append(back);
  kids.push(card);
  const samples = makeSamplesList();
  if (samples) kids.push(samples);
  box.replaceChildren(...kids);
}

async function init() {
  try {
    loadAudio();
    const rawFiles = params.get('files') || '';
    const files = rawFiles.split(',').map((s) => s.trim()).filter(Boolean);
    if (!files.length) {
      if (REC) throw new Error('没给棋谱：网址加 ?files=/runs/xxx/game.pgn');
      hasUrlFiles = false;
      backContext = null;
      showHint(L.hint, true);
      return true;
    }
    backContext = !REC ? consumeReturnContext(rawFiles) : null;
    await useTexts(await fetchTexts(files));
    hasUrlFiles = true;
    manualStepped = false;
    const still = !REC && params.get('autoplay') !== '1' && ['game', 'ply', 'summary'].some((k) => params.has(k));
    if (still) {                                            // 静态看某一格
      const gi = Math.max(0, Math.min(games.length - 1, (Number(params.get('game')) || 1) - 1));
      const p = params.get('ply');
      if (params.get('summary') === '1' && games.length > 1) await summary();
      else {
        await show(gi, p === 'end' ? Infinity : Number(p) || 0);
        cur = seqIndex(pos.gi, pos.ply);                     // 之后按播放从这一格接着往下
      }
    } else {
      await draw(seq[0]);                                   // 先画出第一格；next() 第一次调用仍从这一格算起
    }
    if (!REC && params.get('autoplay') === '1') play();
    return true;
  } catch (e) {
    fail(e);
    showError(e);
    throw e;
  }
}

// 拖文件进页面：按文件名排序后当作一场比赛，从头播（autoplay=0 时只画第一格）。
// analysis.jsonl 会按每步坐标与走前局面自动校验并叠加到对应棋谱，不受文件名排序先后影响。
async function onDrop(e) {
  e.preventDefault();
  const list = [...(e.dataTransfer?.files || [])].sort((a, b) => a.name.localeCompare(b.name));
  if (!list.length) return;
  hasUrlFiles = false;
  manualStepped = false;
  backContext = null;
  clearReturnContext();
  clearTimeout(urlTimer);
  urlTimer = null;
  try {
    await useTexts(await Promise.all(list.map(async (f) => ({
      name: f.name,
      text: decodeText(new Uint8Array(await f.arrayBuffer())),
    }))));
    if (!REC && params.get('autoplay') !== '0') play();
    else await draw(seq[0]);
  } catch (err) {
    fail(err);
    showError(err);
  }
}
document.addEventListener('dragover', (e) => e.preventDefault());
document.addEventListener('drop', onDrop);
document.addEventListener('click', (e) => {
  const a = e.target.closest?.('a.lang-switch');
  if (a && backContext && hasUrlFiles) persistReturnForReload(backContext);
});
const KEYS = {
  Space: toggle, ArrowRight: () => step(1), ArrowLeft: () => step(-1), Home: toStart, End: toEnd,
  PageDown: () => toGame(1), PageUp: () => toGame(-1),
};
document.addEventListener('keydown', (e) => {
  const act = KEYS[e.code];
  if (REC || !act || e.altKey || e.ctrlKey || e.metaKey || e.target.closest?.('select, input, textarea')) return;
  e.preventDefault();
  if (!games.length) return;
  Promise.resolve(act()).catch(fail);
});
// 宽版右栏：按钮、点着法、下拉换盘。按钮不拿焦点，免得空格键既触发按钮又切换播放。
$('s-ctrl').addEventListener('mousedown', (e) => e.preventDefault());
$('s-ctrl').addEventListener('click', (e) => {
  const act = e.target.closest('button')?.dataset.act;
  const fn = { first: toStart, prev: () => step(-1), play: toggle, next: () => step(1), last: toEnd }[act];
  if (fn && games.length) Promise.resolve(fn()).catch(fail);
});
$('s-moves').addEventListener('click', (e) => {
  const c = e.target.closest('[data-ply]');
  if (c) goto(side.gi, Number(c.dataset.ply)).catch(fail);
});
$('s-head').addEventListener('change', (e) => {
  if (e.target.id !== 's-game') return;
  e.target.blur();
  goto(Number(e.target.value), 0).catch(fail);
});
$('s-head').addEventListener('click', (e) => {
  const btn = e.target.closest?.('#s-pieces button.pieces-opt');
  if (btn) {
    btn.blur();
    switchPieces(btn.dataset.pieces).catch(fail);
    return;
  }
  const xqBtn = e.target.closest?.('#s-xqstyle button.xqstyle-opt');
  if (xqBtn) {
    xqBtn.blur();
    switchXqStyle(xqBtn.dataset.xqstyle).catch(fail);
  }
});
applyLang();
applyLayout();
addEventListener('resize', applyLayout);

window.viewer = {
  show, intro, summary, next, play, pause, setPieces: switchPieces, setXqStyle: switchXqStyle,
  get done() { return done; },
  ready: init(),
};
window.viewer.ready.catch(() => {});
