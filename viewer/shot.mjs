// 静态截图：起本机服务，无头打开 index.html 的若干格画面，各截一张 2 倍图（540×720 → 1080×1440）。
// 用法：node viewer/shot.mjs <输出目录> [--runs <目录>] [--measure] [--size 宽x高] [--pieces <modern|sculpted>] [--no-eval] [--intro] <名字>=<网址参数> ...
//   例：node viewer/shot.mjs /tmp/shots --runs ~/repos/agi-chess/runs chess-open='files=/runs/g1-c-opus-sol/game.pgn&ply=0'
//   --runs 把网址 /runs/ 映射到给定目录（供查看外部未入库的本地对局目录；已入库对局直接在仓内 runs/ 下）；
//   --measure 另存 <名字>.json：页面里实测的各块尺寸，并在 .compact 模式下执行自动布局断言（失败返回退出码 1）。
//   --size 换视口（默认 540x720，宽版截图用如 1440x900）；网址参数里没写 layout= 时补 layout=compact。
// 浏览器：优先用 VIEWER_CHROMIUM，其次用 playwright-core 配套的缓存浏览器，再从 PATH 与常见系统路径查找 Chromium / Chrome。
import { mkdirSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import { resolveChromium, serve } from './serve.mjs';

const PIECE_SKINS = new Set(['modern', 'sculpted']);

export const HELP = `用法：node viewer/shot.mjs <输出目录> [--runs <目录>] [--measure] [--size 宽x高] [--pieces <modern|sculpted>] [--no-eval] [--intro] <名字>=<网址参数> ...

选项：
  --runs <目录>              把网址 /runs/ 映射到给定目录
  --measure                  另存 <名字>.json：实测各块尺寸，并在 .compact 模式下执行自动布局断言（不通过退出码 1）
  --size <宽x高>             视口尺寸（默认 540x720，截图按 2x 导出为 1080x1440）
  --pieces <modern|sculpted> 透传国际象棋棋子皮肤参数（默认 modern，网址参数已带 pieces= 时不覆盖）
  --no-eval                  透传 eval=0（隐藏 Eval Bar）
  --intro                    透传 intro=1（截取品牌开场）
  -h, --help                 显示本说明
`;

export function parseShotCli(argv) {
  const args = [...argv];
  if (args.includes('-h') || args.includes('--help')) return { help: true };
  if (!args.length) throw new Error('缺少 <输出目录> 与 <名字>=<网址参数>');
  const out = args.shift();
  if (out.startsWith('-')) throw new Error(`第一个参数须为 <输出目录>，收到选项：${out}`);
  let runs = null, measure = false, size = [540, 720];
  let pieces = null, noEval = false, intro = false;
  const shots = [];
  while (args.length) {
    const a = args.shift();
    if (a === '--runs') {
      const v = args.shift();
      if (!v) throw new Error('--runs 缺少目录参数');
      runs = path.resolve(v);
    } else if (a === '--measure') {
      measure = true;
    } else if (a === '--size') {
      const v = args.shift();
      if (!v || !/^\d+x\d+$/.test(v)) throw new Error(`--size 格式须为 宽x高（如 540x720）：${v ?? ''}`);
      size = v.split('x').map(Number);
      if (size[0] <= 0 || size[1] <= 0) throw new Error(`--size 宽高须大于 0：${v}`);
    } else if (a === '--pieces') {
      const v = args.shift();
      if (!v || !PIECE_SKINS.has(v.trim())) throw new Error(`--pieces 只支持 modern 或 sculpted，收到：${v ?? ''}`);
      pieces = v.trim();
    } else if (a === '--no-eval') {
      noEval = true;
    } else if (a === '--intro') {
      intro = true;
    } else if (a.startsWith('-')) {
      throw new Error(`不认识的选项：${a}`);
    } else {
      const i = a.indexOf('=');
      if (i <= 0) throw new Error(`截图项格式须为 <名字>=<网址参数>：${a}`);
      shots.push([a.slice(0, i), a.slice(i + 1)]);
    }
  }
  if (!shots.length) throw new Error('至少给出一项 <名字>=<网址参数>');
  const res = { out, runs, measure, size, shots };
  if (pieces !== null) res.pieces = pieces;
  if (noEval) res.noEval = true;
  if (intro) res.intro = true;
  return res;
}

export function buildShotQuery(query, opts = {}) {
  const parts = [];
  if (!/(^|&)layout=/.test(query)) parts.push('layout=compact');
  if (opts.pieces && !/(^|&)pieces=/.test(query)) parts.push(`pieces=${encodeURIComponent(opts.pieces)}`);
  if (opts.noEval && !/(^|&)eval=/.test(query)) parts.push('eval=0');
  if (opts.intro && !/(^|&)intro=/.test(query)) parts.push('intro=1');
  if (query) parts.push(query);
  return parts.join('&');
}

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

// 在页面里量：各块的实际矩形、每行文字的字号 / 行高 / 实际高度，以及纵向/横向/棋盘几何/溢出指标。
function measurePage() {
  const r = (e) => { const b = e.getBoundingClientRect(); return { top: b.top, height: b.height, left: b.left, width: b.width }; };
  const font = (e) => { const s = getComputedStyle(e); return { size: s.fontSize, lh: s.lineHeight, weight: s.fontWeight }; };
  const shown = (e) => e && !e.hidden && getComputedStyle(e).display !== 'none';
  const visibleBox = (e) => {
    if (!shown(e)) return false;
    const cs = getComputedStyle(e);
    if (cs.visibility === 'hidden' || Number(cs.opacity) === 0) return false;
    const b = e.getBoundingClientRect();
    return b.width > 0 && b.height > 0;
  };
  const stage = document.querySelector('#stage');
  const compact = Boolean(stage?.classList.contains('compact'));
  const theme = document.documentElement.dataset.theme
    || (document.documentElement.classList.contains('theme-broadcast') ? 'broadcast' : null);

  const blocks = ['#stage', '#strip', '#bar-top', '#board-area', '#eval-bar', '#bar-bottom', '#board-chess', '#board-xq', '#banner', '#title', '#summary', '#intro']
    .map((s) => [s, document.querySelector(s)]).filter(([, e]) => shown(e)).map(([s, e]) => ({ sel: s, ...r(e) }));
  const texts = [];
  const item = (where, sel, e, extra = {}) => texts.push({ where, sel, text: e.textContent, ...font(e), ...r(e),
    scrollWidth: e.scrollWidth, clientWidth: e.clientWidth, ...extra });
  for (const bar of ['#bar-top', '#bar-bottom']) {
    const b = document.querySelector(bar);
    if (!shown(b)) continue;
    for (const sel of ['.row1', '.row2', '.disc', '.name', '.effort', '.score', '.win', '.move', '.mv', '.tag', '.think', '.delta', '.eval-readout']) {
      for (const e of b.querySelectorAll(sel)) item(bar, sel, e);
    }
    const row1 = b.querySelector('.row1'), row2 = b.querySelector('.row2');
    const cs = getComputedStyle(b);
    if (row1 && row2) {
      texts.push({ where: bar, sel: '(padding)', padTop: cs.paddingTop, padBottom: cs.paddingBottom, padLeft: cs.paddingLeft,
        padRight: cs.paddingRight, gap: cs.rowGap, contentTop: row1.getBoundingClientRect().top - b.getBoundingClientRect().top,
        contentBottom: b.getBoundingClientRect().bottom - row2.getBoundingClientRect().bottom });
    }
  }
  const strip = document.querySelector('#strip');
  if (shown(strip)) item('#strip', '#strip', strip);
  const banner = document.querySelector('#banner');
  if (shown(banner)) {
    const cs = getComputedStyle(banner);
    item('#banner', '#banner', banner, { split: banner.classList.contains('split'), bg: cs.backgroundColor, padTop: cs.paddingTop,
      padLeft: cs.paddingLeft, padRight: cs.paddingRight });
    for (const sel of ['.b-head', '.b-head .res', '.b-head .why', '.b-name', '.b-name .name', '.b-name .effort']) {
      for (const e of banner.querySelectorAll(sel)) item('#banner', sel, e);
    }
  }
  const sum = document.querySelector('#summary');
  if (shown(sum)) {
    for (const sel of ['.bc-sum-eyebrow', '.bc-sum-sub', '.bc-sum-num', '.bc-sum-pname', '.bc-sum-effort', '.bc-sum-crown', '.bc-cap', '.bc-sum-mrow']) {
      for (const e of sum.querySelectorAll(sel)) item('#summary', sel, e);
    }
  }
  const title = document.querySelector('#title');
  if (shown(title)) {
    const cs = getComputedStyle(title), area = document.querySelector('#board-area').getBoundingClientRect();
    item('#title', '#title', title, { padTop: cs.paddingTop, padBottom: cs.paddingBottom,
      areaTop: area.top, areaBottom: area.bottom });
    for (const sel of ['.t-head', '.t-row', '.t-row .name', '.t-row .effort', '.t-vs']) {
      for (const e of title.querySelectorAll(sel)) item('#title', sel, e);
    }
  }

  const barTop = document.querySelector('#bar-top');
  const boardArea = document.querySelector('#board-area');
  const barBottom = document.querySelector('#bar-bottom');
  const boardChess = document.querySelector('#board-chess');
  const boardXq = document.querySelector('#board-xq');
  const evalBar = document.querySelector('#eval-bar');
  const introEl = document.querySelector('#intro');

  const stripH = shown(strip) ? r(strip).height : 0;
  let vertical;
  if (shown(sum)) {
    const sumH = r(sum).height;
    vertical = {
      mode: 'summary',
      strip: stripH,
      summary: sumH,
      scrollHeight: sum.scrollHeight,
      clientHeight: sum.clientHeight,
      total: stripH + sumH,
    };
  } else if (shown(introEl) && !shown(barTop) && !shown(boardArea) && !shown(barBottom)) {
    const introH = r(introEl).height;
    vertical = { mode: 'intro', strip: stripH, intro: introH, total: stripH + introH };
  } else {
    const topH = shown(barTop) ? r(barTop).height : 0;
    const areaH = shown(boardArea) ? r(boardArea).height : 0;
    const botH = shown(barBottom) ? r(barBottom).height : 0;
    vertical = { mode: 'board', strip: stripH, barTop: topH, boardArea: areaH, barBottom: botH, total: stripH + topH + areaH + botH };
  }

  const kind = shown(boardArea) ? (shown(boardXq) ? 'xiangqi' : shown(boardChess) ? 'chess' : null) : null;
  const activeBoard = kind === 'xiangqi' ? boardXq : kind === 'chess' ? boardChess : null;
  const overflow = {
    x: document.documentElement.scrollWidth > innerWidth + 0.5,
    y: document.documentElement.scrollHeight > innerHeight + 0.5,
  };

  let horizontal = null;
  let boardGeometry = null;
  if (activeBoard && shown(boardArea)) {
    const boardRect = r(activeBoard);
    const areaRect = r(boardArea);
    const evalSlot = shown(evalBar) ? r(evalBar) : null;
    const evalBarVisible = visibleBox(evalBar);
    const evalRect = evalBarVisible ? evalSlot : null;
    const leftAnchor = evalSlot || evalRect;
    const leftEdge = leftAnchor ? Math.min(leftAnchor.left, boardRect.left) : boardRect.left;
    const rightEdge = leftAnchor ? Math.max(leftAnchor.left + leftAnchor.width, boardRect.left + boardRect.width) : (boardRect.left + boardRect.width);
    const gap = leftAnchor ? (boardRect.left - (leftAnchor.left + leftAnchor.width)) : null;
    const overflowX = overflow.x || leftEdge < -0.5 || rightEdge > innerWidth + 0.5;
    const overflowY = overflow.y || boardRect.top < -0.5 || (boardRect.top + boardRect.height) > innerHeight + 0.5;
    horizontal = {
      viewportWidth: innerWidth,
      area: areaRect,
      board: boardRect,
      evalSlot,
      evalBarVisible,
      evalBar: evalRect,
      gap,
      leftMargin: leftEdge,
      rightMargin: innerWidth - rightEdge,
      spanWidth: rightEdge - leftEdge,
      overflowX,
      overflowY,
    };

    const boardAspect = boardRect.height > 0 ? boardRect.width / boardRect.height : 0;
    if (kind === 'chess') {
      const squares = activeBoard.querySelectorAll('rect[data-square]');
      const sq = activeBoard.querySelector('rect[data-square="a8"]') || squares[0];
      const sqRect = sq ? sq.getBoundingClientRect() : null;
      const squareWidth = sqRect && sqRect.width > 0 ? sqRect.width : null;
      const squareHeight = sqRect && sqRect.height > 0 ? sqRect.height : null;
      const squareAspect = (squareWidth && squareHeight) ? squareWidth / squareHeight : null;
      boardGeometry = {
        boardWidth: boardRect.width,
        boardHeight: boardRect.height,
        boardAspect,
        squareCount: squares.length,
        squareWidth,
        squareHeight,
        squareAspect,
        phone390SquareWidth: (squareWidth && innerWidth > 0) ? (squareWidth / innerWidth) * 390 : null,
      };
    } else {
      const svg = activeBoard.querySelector('svg');
      const vb = svg?.viewBox?.baseVal;
      const viewBoxAspect = vb && vb.height > 0 ? vb.width / vb.height : null;
      boardGeometry = {
        boardWidth: boardRect.width,
        boardHeight: boardRect.height,
        boardAspect,
        viewBoxAspect,
      };
    }
  }

  return {
    viewport: [innerWidth, innerHeight],
    compact,
    theme,
    kind,
    vertical,
    horizontal,
    boardGeometry,
    overflow,
    blocks,
    texts,
  };
}

// .compact 模式自动布局断言门禁（docs/viewer-visual-upgrade.md 约束 5）。
export function assertMeasure(m) {
  const failures = [];
  if (!m || !m.compact) return { ok: true, failures };

  const [vpW, vpH] = m.viewport || [0, 0];
  const mode = m.vertical?.mode;
  if (m.theme !== 'broadcast') {
    failures.push(`预期统一广播暗场主题 broadcast，实测 theme=${m.theme ?? 'null'}`);
  }

  // 1. 纵向总高精确契约（默认 3:4 视口即 720px）
  if (!m.vertical || Math.abs(m.vertical.total - vpH) > 0.5) {
    failures.push(`纵向高度加总 ${m.vertical?.total?.toFixed?.(2) ?? m.vertical?.total}px ≠ 视口高 ${vpH}px`);
  }
  if (mode === 'summary') {
    if (!(m.vertical.summary > 0)) {
      failures.push(`#summary 高度异常：${m.vertical.summary}`);
    }
    if (
      typeof m.vertical.scrollHeight === 'number'
      && typeof m.vertical.clientHeight === 'number'
      && m.vertical.scrollHeight > m.vertical.clientHeight + 1
    ) {
      failures.push(`#summary 内部纵向溢出裁切：scrollHeight=${m.vertical.scrollHeight}px > clientHeight=${m.vertical.clientHeight}px`);
    }
  }

  // 2. 全局溢出检测
  if (m.overflow?.x || m.horizontal?.overflowX) {
    failures.push(`检测到横向溢出（viewportWidth=${vpW}）`);
  }
  if (m.overflow?.y || m.horizontal?.overflowY) {
    failures.push(`检测到纵向溢出（viewportHeight=${vpH}）`);
  }

  // 3. 非 summary / 非 intro 的正常棋盘帧，强制要求存在棋盘元素与几何数据
  if (mode !== 'summary' && mode !== 'intro') {
    if ((m.kind !== 'chess' && m.kind !== 'xiangqi') || !m.boardGeometry || !m.horizontal?.board) {
      failures.push(`棋盘帧缺少棋盘元素或几何测量数据（kind=${m.kind ?? 'null'}）`);
      return { ok: false, failures };
    }
  }

  // 4. 棋盘几何与变形检测
  if (m.kind === 'chess' && m.boardGeometry) {
    const g = m.boardGeometry;
    const bd = m.horizontal?.board;
    if (Math.abs(g.boardAspect - 1) > 0.005) {
      failures.push(`国际象棋棋盘宽高比变形：${g.boardAspect.toFixed(4)}（期望 1.000 ± 0.005）`);
    }
    if (typeof g.squareCount === 'number' && g.squareCount !== 64) {
      failures.push(`国际象棋缺少完整 64 个真实棋格 rect[data-square]：实测 ${g.squareCount}`);
    }
    if (!(typeof g.squareWidth === 'number' && g.squareWidth > 0 && typeof g.squareHeight === 'number' && g.squareHeight > 0 && typeof g.squareAspect === 'number')) {
      failures.push('国际象棋缺少真实棋格 rect[data-square] 尺寸实测值');
    } else if (Math.abs(g.squareAspect - 1) > 0.005) {
      failures.push(`国际象棋单格宽高比变形：${g.squareAspect.toFixed(4)}（期望 1.000 ± 0.005）`);
    }

    // broadcast 主题国象 540px 横向像素账硬约束：区分 Eval Bar 槽位（恒占位）与条体可见性，无论隐藏与否均守住 4+12+4+516+4=540 与 390px 等效格宽 ≥ 46px
    if (vpW === 540) {
      const slot = m.horizontal?.evalSlot || m.horizontal?.evalBar;
      if (!slot || !bd) {
        failures.push('broadcast 540px 国象缺少 Eval Bar 槽位或棋盘边界（需固定占左 4+12+4=20px 防位移）');
      } else {
        const leftMargin = slot.left;
        const gap = bd.left - (slot.left + slot.width);
        const rightMargin = vpW - (bd.left + bd.width);
        const sumW = leftMargin + slot.width + gap + bd.width + rightMargin;
        if (Math.abs(leftMargin - 4) > 1) {
          failures.push(`broadcast 左留白 ${leftMargin.toFixed(2)}px 超出 4 ± 1px`);
        }
        if (Math.abs(slot.width - 12) > 0.5) {
          failures.push(`broadcast Eval Bar 槽宽 ${slot.width.toFixed(2)}px 超出 12 ± 0.5px`);
        }
        if (Math.abs(slot.height - 516) > 1) {
          failures.push(`broadcast Eval Bar 槽高 ${slot.height.toFixed(2)}px 超出 516 ± 1px`);
        }
        if (Math.abs(slot.top - bd.top) > 1 || Math.abs((slot.top + slot.height) - (bd.top + bd.height)) > 1) {
          failures.push(`broadcast Eval Bar 与棋盘纵向未精确对齐：slot=[${slot.top.toFixed(1)}, ${(slot.top + slot.height).toFixed(1)}], board=[${bd.top.toFixed(1)}, ${(bd.top + bd.height).toFixed(1)}]`);
        }
        if (Math.abs(gap - 4) > 1) {
          failures.push(`broadcast Eval Bar 与棋盘间距 ${gap.toFixed(2)}px 超出 4 ± 1px`);
        }
        if (slot.left + slot.width > bd.left + 0.5) {
          failures.push(`Eval Bar 与棋盘重叠：evalBar.right=${(slot.left + slot.width).toFixed(1)} > board.left=${bd.left.toFixed(1)}`);
        }
        if (Math.abs(bd.width - 516) > 1 || Math.abs(g.boardWidth - 516) > 1) {
          failures.push(`broadcast 国象棋盘宽 ${g.boardWidth.toFixed(2)}px 超出 516 ± 1px`);
        }
        if (Math.abs(rightMargin - 4) > 1) {
          failures.push(`broadcast 右留白 ${rightMargin.toFixed(2)}px 超出 4 ± 1px`);
        }
        if (Math.abs(sumW - 540) > 1) {
          failures.push(`broadcast 横向像素加总 ${sumW.toFixed(2)}px ≠ 540px`);
        }
      }
      if (!(typeof g.phone390SquareWidth === 'number') || g.phone390SquareWidth < 46) {
        failures.push(`390px 手机等效单格宽 ${g.phone390SquareWidth?.toFixed?.(2) ?? g.phone390SquareWidth}px < 46px`);
      }
    }
  } else if (m.kind === 'xiangqi' && m.boardGeometry) {
    const g = m.boardGeometry;
    const bd = m.horizontal?.board;
    if (g.viewBoxAspect && Math.abs(g.boardAspect - g.viewBoxAspect) > 0.01) {
      failures.push(`中国象棋棋盘宽高比变形：实测 ${g.boardAspect.toFixed(4)}，viewBox ${g.viewBoxAspect.toFixed(4)}`);
    }
    // broadcast 主题中象 540×720 零缩盘像素账硬约束：19 + 12 (#eval-bar 槽) + 8 + 482 (#board-xq 零缩盘) + 19 = 540，纵高 #board-area = 572
    if (vpW === 540) {
      const slot = m.horizontal?.evalSlot || m.horizontal?.evalBar;
      if (!slot || !bd) {
        failures.push('broadcast 540px 中象缺少 Eval Bar 槽位或棋盘边界');
      } else {
        const leftMargin = slot.left;
        const gap = bd.left - (slot.left + slot.width);
        const rightMargin = vpW - (bd.left + bd.width);
        const sumW = leftMargin + slot.width + gap + bd.width + rightMargin;
        if (Math.abs(leftMargin - 19) > 1.5) {
          failures.push(`broadcast 中象左留白 ${leftMargin.toFixed(2)}px 超出 19 ± 1.5px`);
        }
        if (Math.abs(slot.width - 12) > 0.5) {
          failures.push(`broadcast 中象 Eval Bar 槽宽 ${slot.width.toFixed(2)}px 超出 12 ± 0.5px`);
        }
        if (slot.height < 550 || slot.height > 572.5) {
          failures.push(`broadcast 中象 Eval Bar 槽高 ${slot.height.toFixed(2)}px 超出 [550, 572]px`);
        }
        if (Math.abs(gap - 8) > 1) {
          failures.push(`broadcast 中象 Eval Bar 与棋盘间距 ${gap.toFixed(2)}px 超出 8 ± 1px`);
        }
        if (slot.left + slot.width > bd.left + 0.5) {
          failures.push(`中象 Eval Bar 与棋盘重叠：evalBar.right=${(slot.left + slot.width).toFixed(1)} > board.left=${bd.left.toFixed(1)}`);
        }
        if (Math.abs(bd.width - 482) > 1.5 || Math.abs(g.boardWidth - 482) > 1.5) {
          failures.push(`broadcast 中象棋盘宽 ${g.boardWidth.toFixed(2)}px 超出 482 ± 1.5px（零缩盘契约）`);
        }
        if (Math.abs(bd.height - 572) > 1 || Math.abs(g.boardHeight - 572) > 1) {
          failures.push(`broadcast 中象棋盘高 ${g.boardHeight.toFixed(2)}px 超出 572 ± 1px`);
        }
        if (Math.abs(rightMargin - 19) > 1.5) {
          failures.push(`broadcast 中象右留白 ${rightMargin.toFixed(2)}px 超出 19 ± 1.5px`);
        }
        if (Math.abs(sumW - 540) > 1) {
          failures.push(`broadcast 中象横向像素加总 ${sumW.toFixed(2)}px ≠ 540px`);
        }
      }
      if (vpH === 720 && Math.abs((m.vertical?.boardArea ?? 0) - 572) > 1) {
        failures.push(`broadcast 中象 #board-area 高 ${m.vertical?.boardArea}px 超出 572 ± 1px`);
      }
    } else if (m.horizontal?.evalBarVisible && bd) {
      const eb = m.horizontal.evalBar;
      if (eb.left + eb.width > bd.left + 0.5) {
        failures.push(`中象 Eval Bar 与棋盘重叠：evalBar.right=${(eb.left + eb.width).toFixed(1)} > board.left=${bd.left.toFixed(1)}`);
      }
    }
  }

  return { ok: failures.length === 0, failures };
}

async function main() {
  let o;
  try {
    o = parseShotCli(process.argv.slice(2));
  } catch (e) {
    console.error(`参数不对：${e.message}\n`);
    console.error(HELP);
    process.exit(2);
  }
  if (o.help) {
    process.stdout.write(HELP);
    return;
  }
  let chromium;
  try {
    ({ chromium } = await import('playwright-core'));
  } catch (e) {
    console.error(`未安装 playwright-core，请先执行：cd viewer && npm ci --ignore-scripts（${e.message.split('\n')[0]}）`);
    process.exit(1);
  }
  const { out, runs, measure, size, shots } = o;
  const server = await serve(root, runs ? { '/runs/': runs } : {});
  let browser;
  try {
    browser = await chromium.launch({ executablePath: resolveChromium(undefined, { chromium }) });
  } catch (e) {
    await server.close();
    console.error(`起不来浏览器：${e.message.split('\n')[0]}（用环境变量 VIEWER_CHROMIUM 指到 Chromium / Chrome）`);
    process.exit(1);
  }
  mkdirSync(out, { recursive: true });
  let failed = 0;
  try {
    const ctx = await browser.newContext({ viewport: { width: size[0], height: size[1] }, deviceScaleFactor: 2 });
    for (const [name, query] of shots) {
      const page = await ctx.newPage();
      page.on('pageerror', (e) => console.error(name, 'pageerror', e.message));
      const fullQuery = buildShotQuery(query, o);
      await page.goto(`http://127.0.0.1:${server.port}/viewer/?${fullQuery}`);
      try {
        await page.evaluate(() => window.viewer.ready);
      } catch (e) {
        console.error(name, 'ready failed:', e.message);
        failed++;
        await page.close();
        continue;
      }
      const file = path.join(out, `${name}.png`);
      await page.screenshot({ path: file });
      if (measure) {
        const measured = await page.evaluate(measurePage);
        const assertions = assertMeasure(measured);
        measured.assertions = assertions;
        writeFileSync(path.join(out, `${name}.json`), JSON.stringify(measured, null, 1));
        if (!assertions.ok) {
          for (const msg of assertions.failures) console.error(`[measure 断言失败] ${name}: ${msg}`);
          failed++;
        }
      }
      console.log(file);
      await page.close();
    }
  } finally {
    await browser.close();
    await server.close();
  }
  process.exit(failed ? 1 : 0);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) await main();
