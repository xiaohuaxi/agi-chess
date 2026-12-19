// 中国象棋 2.5D 转播级棋盘（支持「新版 2.5D | 旧版 Classic」实时无刷新切换）：
// 新版：MIT 原创自然实木纹理底图（#D2B992）+ 零 <filter> 三层烘焙接触影 2.5D 车削立体圆子
//      （正宗传统双浅木底：温润浅象牙木红子 + 朱砂红字红圈 / 浅蜜暖木黑子 + 浓墨黑字黑圈）、
//      清晰高对比起止走子锚点、朱砂亮环将军/将死警示（绝不压灰棋子字面）与 WAAPI 走子滑动动画；
// 旧版：100% 自绘纯 SVG 亮暖黄平涂盘面、橘红/金黄木面棋子、蓝色四角走子框与柔和将军红晕。
// 棋盘全部 36 个汉字与全角路数（14 棋子字 + 楚河漢界 + 18 路数字）均采用霞鹜文楷 TC v1.530 Medium
// （SIL OFL 1.1）预烘焙居中 SVG <path> 矢量轮廓（xq-glyphs.js），零 <text>、零本机字体依赖、零偏差居中。
import { parseFen } from './xiangqi.js';
import { Moves } from './anim.js';
import { withAssetVer } from './nav.js';
import { XQ_GLYPH_EM, XQ_GLYPHS } from '../vendor/broadcast-theme/xq-glyphs.js';

const NS = 'http://www.w3.org/2000/svg';
const XQ_WOOD_URL = new URL('../vendor/broadcast-theme/xq-wood-board.webp', import.meta.url).href;
// 棋子字：红方俥傌相仕帥炮兵，黑方車馬象士將砲卒（象棋软件的常见写法，与此前素材一致）。
const GLYPH = { K: '帥', A: '仕', B: '相', N: '傌', R: '俥', C: '炮', P: '兵', k: '將', a: '士', b: '象', n: '馬', r: '車', c: '砲', p: '卒' };
const RED_FILES = '九八七六五四三二一';
const BLACK_FILES = '１２３４５６７８９';
// 英文界面（lang=en）：红方路数也用数字（WXF 记法两方都用阿拉伯数字），和黑方一样写全角、用同一字形集，两边看着一致；
// 河界「楚河 漢界」不画——英文画面上只留棋子的汉字（docs/viewer.md「英文界面」）。中文界面不变。
const RED_FILES_EN = '９８７６５４３２１';

export const XQ_STYLES = ['new', 'classic'];
export const normXqStyle = (s) => (XQ_STYLES.includes(s) ? s : 'new');

// 几何（SVG 用户单位，一格 = 1）：9 路 10 线外各留半格放棋子；上下各加一条标路数的带子（总高 10.68，与 xq-wood-board.webp 900×1068 严格等比）。
const BAND = 0.34;
// 路数字中心离棋盘外沿（格）：略微贴近外沿以避开底线棋子接触阴影，确保 390px 手机端清晰可读且不贴死边框。
const FILE_TOP = 0.185, FILE_BOTTOM = 0.195;
const W = 9, H = 10 + 2 * BAND;
const R = 0.448;              // 棋子半径（格）
const X = (x) => 0.5 + x;     // 纵线 x（0 = 红方左手 a 线）
const Y = (y) => BAND + 9.5 - y;  // 横线 y（0 = 红方底线）→ 屏幕从上往下

// 预烘焙居中 SVG <path> 渲染字号（格单位，对应 XQ_GLYPH_EM = 100 坐标系）
const GLYPH_SIZE_NEW = 0.54;
const GLYPH_SIZE_CLASSIC = 0.56;
const RIVER_SIZE = 0.36;
const FILE_SIZE_NEW = 0.27;
const FILE_SIZE_CLASSIC = 0.285;

function el(tag, attrs, parent) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, String(attrs[k]));
  if (parent) parent.appendChild(e);
  return e;
}

function glyphTransform(x, y, size) {
  const s = Number((size / XQ_GLYPH_EM).toFixed(6));
  const tx = (x !== 0 || y !== 0) ? `translate(${x} ${y}) ` : '';
  return `${tx}scale(${s})`;
}

function glyphPath(ch, { x = 0, y = 0, size, ...attrs }, parent) {
  const d = XQ_GLYPHS[ch];
  if (!d) throw new Error(`Missing pre-baked Xiangqi glyph: ${ch}`);
  return el('path', {
    ...attrs,
    'data-glyph': ch,
    d,
    transform: glyphTransform(x, y, size),
  }, parent);
}

async function decodeImage(url) {
  const img = new Image();
  img.src = url;
  await img.decode();
}

export class XiangqiBoard {
  constructor(el, { lang = 'zh', style = 'new' } = {}) {
    this.el = el;
    this.lang = lang;
    this.style = normXqStyle(style);
    this.filePaths = [];
    this.lastFrame = null;
    this.el.dataset.xqStyle = this.style;
    el.style.aspectRatio = `${W} / ${H}`;   // 容器宽高比跟着几何走（高度由 app.css 定）
    this.moves = new Moves();
  }

  buildDefs(defs) {
    const addGrad = (tag, attrs, stops) => {
      const g = el(tag, attrs, defs);
      for (const [offset, color, opacity] of stops) {
        const st = { offset, 'stop-color': color };
        if (opacity != null) st['stop-opacity'] = opacity;
        el('stop', st, g);
      }
    };

    // ---- 新版 2.5D 车削双浅木棋子渐变（正宗传统象棋双浅木配对） ----
    // 1. 2.5D 车削侧壁立体厚度渐变（顶左受光、中段深褐、底缘带极柔桌木反光）
    addGrad('linearGradient', { id: 'xq-rim-red', x1: 0.14, y1: 0.08, x2: 0.86, y2: 0.94 }, [
      [0, '#B39068'], [0.38, '#836240'], [0.80, '#47301B'], [1, '#5A3D23'],
    ]);
    addGrad('linearGradient', { id: 'xq-rim-black', x1: 0.14, y1: 0.08, x2: 0.86, y2: 0.94 }, [
      [0, '#A6835B'], [0.38, '#775839'], [0.80, '#412B16'], [1, '#53371E'],
    ]);

    // 2. 棋子顶面柔和拱面受光渐变（红子：温润浅象牙/黄杨木；黑子：微暖浅蜜木，自然同副实木配对）
    addGrad('radialGradient', { id: 'xq-face-red', cx: 0.33, cy: 0.25, r: 0.74 }, [
      [0, '#F8F1E3'], [0.42, '#EBDEC7'], [0.78, '#D6BF9A'], [1, '#C2A57D'],
    ]);
    addGrad('radialGradient', { id: 'xq-face-black', cx: 0.33, cy: 0.25, r: 0.74 }, [
      [0, '#F4E9D4'], [0.42, '#E5D4B6'], [0.78, '#CCB38C'], [1, '#B79971'],
    ]);

    // 3. 棋子外缘斜坡微光（bevel rim light；温润清晰不塑料）
    addGrad('linearGradient', { id: 'xq-bevel-red', x1: 0.12, y1: 0.08, x2: 0.88, y2: 0.92 }, [
      [0, '#FAF3E6', 0.76], [0.42, '#F5ECDC', 0.08], [1, '#452C17', 0.34],
    ]);
    addGrad('linearGradient', { id: 'xq-bevel-black', x1: 0.12, y1: 0.08, x2: 0.88, y2: 0.92 }, [
      [0, '#F6ECDA', 0.68], [0.42, '#EADCC2', 0.08], [1, '#3E2814', 0.36],
    ]);

    // 4. 落点暖金底光与高辨识朱砂将军/将死外晕
    addGrad('radialGradient', { id: 'xq-to-amber', cx: 0.5, cy: 0.5, r: 0.5 }, [
      [0, '#F5D680', 0.38], [0.65, '#E8B654', 0.20], [1, '#D89632', 0],
    ]);
    addGrad('radialGradient', { id: 'xq-check-bc', cx: 0.5, cy: 0.5, r: 0.5 }, [
      [0, '#EE3E36', 0.82], [0.44, '#DF372F', 0.58], [0.76, '#BA2922', 0.22], [1, '#96201C', 0],
    ]);

    // ---- 旧版 Classic 纯 SVG 棋子渐变（100% 自绘，无任何第三方素材） ----
    addGrad('radialGradient', { id: 'xq-classic-face-red', cx: 0.4, cy: 0.35, r: 0.7 }, [
      [0, '#f7c8a0'], [1, '#d98d5a'],
    ]);
    addGrad('radialGradient', { id: 'xq-classic-face-black', cx: 0.4, cy: 0.35, r: 0.7 }, [
      [0, '#fad9a0'], [1, '#e0a651'],
    ]);
    addGrad('radialGradient', { id: 'xq-classic-face-mated', cx: 0.4, cy: 0.35, r: 0.7 }, [
      [0, '#e4e4e4'], [1, '#9a9a9a'],
    ]);
  }

  syncFileSizes() {
    const fileSize = this.style === 'classic' ? FILE_SIZE_CLASSIC : FILE_SIZE_NEW;
    for (const item of this.filePaths) {
      item.node.setAttribute('transform', glyphTransform(item.x, item.y, fileSize));
    }
  }

  async load() {
    this.woodUrl = withAssetVer(XQ_WOOD_URL);
    this.svg = el('svg', {
      class: `xq-board${this.style === 'classic' ? ' xq-classic' : ''}`,
      viewBox: `0 0 ${W} ${H}`,
      'data-xq-style': this.style,
    }, this.el);
    this.buildDefs(el('defs', {}, this.svg));
    this.drawBoard(el('g', { class: 'xq-grid' }, this.svg));
    this.under = el('g', { class: 'xq-under' }, this.svg);
    this.pieces = el('g', { class: 'xq-pieces' }, this.svg);
    this.over = el('g', { class: 'xq-over' }, this.svg);
    // 预解码实木底图（失败自动回退纯色 .xq-bg），盘面全矢量零本机字体依赖
    await decodeImage(this.woodUrl).catch(() => {});
  }

  setStyle(style) {
    const next = normXqStyle(style);
    const changed = next !== this.style;
    this.style = next;
    this.el.dataset.xqStyle = next;
    if (this.svg) {
      this.svg.setAttribute('data-xq-style', next);
      this.svg.classList.toggle('xq-classic', next === 'classic');
      this.syncFileSizes();
    }
    if (changed && this.lastFrame) {
      return this.render(this.lastFrame, { anim: 0, paused: false });
    }
    return Promise.resolve();
  }

  drawBoard(g) {
    el('rect', { class: 'xq-bg', x: 0, y: 0, width: W, height: H }, g);
    el('image', {
      class: 'xq-wood-img',
      href: this.woodUrl,
      x: 0,
      y: 0,
      width: W,
      height: H,
      preserveAspectRatio: 'none',
    }, g);
    const lines = el('g', { class: 'xq-lines' }, g);
    for (let y = 0; y < 10; y++) el('line', { x1: X(0), y1: Y(y), x2: X(8), y2: Y(y) }, lines);
    for (let x = 0; x < 9; x++) {
      if (x === 0 || x === 8) { el('line', { x1: X(x), y1: Y(0), x2: X(x), y2: Y(9) }, lines); continue; }
      el('line', { x1: X(x), y1: Y(0), x2: X(x), y2: Y(4) }, lines);
      el('line', { x1: X(x), y1: Y(5), x2: X(x), y2: Y(9) }, lines);
    }
    for (const [y0, y1] of [[0, 2], [7, 9]]) {       // 九宫斜线
      el('line', { x1: X(3), y1: Y(y0), x2: X(5), y2: Y(y1) }, lines);
      el('line', { x1: X(5), y1: Y(y0), x2: X(3), y2: Y(y1) }, lines);
    }
    // 炮位、兵位的「花」：交叉点四角各一个小直角，靠边的只画朝里的一半
    const d = 0.07, l = 0.2;
    const marks = [[1, 2], [7, 2], [1, 7], [7, 7], ...[0, 2, 4, 6, 8].flatMap((x) => [[x, 3], [x, 6]])];
    for (const [x, y] of marks) {
      for (const sx of [-1, 1]) {
        if ((x === 0 && sx < 0) || (x === 8 && sx > 0)) continue;
        for (const sy of [-1, 1]) {
          const cx = X(x) + sx * d, cy = Y(y) + sy * d;
          el('polyline', { fill: 'none', points: `${cx + sx * l},${cy} ${cx},${cy} ${cx},${cy + sy * l}` }, lines);
        }
      }
    }
    const m = 0.1;                                    // 外框：粗线，比网格外扩一点
    el('rect', { class: 'xq-frame', x: X(0) - m, y: Y(9) - m, width: 8 + 2 * m, height: 9 + 2 * m }, g);
    const mi = 0.056;                                 // 细腻内框高光线（classic 模式 CSS 隐藏）
    el('rect', { class: 'xq-frame-inner', x: X(0) - mi, y: Y(9) - mi, width: 8 + 2 * mi, height: 9 + 2 * mi }, g);
    // 棋盘最外圈深胡桃木细倒角边（classic 模式 CSS 隐藏）
    el('rect', { class: 'xq-outer-bezel', x: 0.025, y: 0.025, width: W - 0.05, height: H - 0.05, rx: 0.08 }, g);
    // 河界 4 字放在两条纵线之间的格子正中，使用预烘焙居中 <path>（英文模式隐藏）
    const ry = (Y(4) + Y(5)) / 2;
    if (this.lang !== 'en') {
      [['楚', 1.5], ['河', 2.5], ['漢', 5.5], ['界', 6.5]].forEach(([c, x]) => {
        glyphPath(c, { class: 'xq-river', x: X(x), y: ry, size: RIVER_SIZE }, g);
      });
    }
    // 路数 18 字：黑方在上（画面左起 １–９），红方在下（画面左起 九–一 / 英文 ９–１），预烘焙居中 <path>
    const red = this.lang === 'en' ? RED_FILES_EN : RED_FILES;
    const botY = H - (this.lang === 'en' ? FILE_TOP : FILE_BOTTOM);
    const fileSize = this.style === 'classic' ? FILE_SIZE_CLASSIC : FILE_SIZE_NEW;
    this.filePaths = [];
    for (let x = 0; x < 9; x++) {
      const px = X(x);
      const topNode = glyphPath(BLACK_FILES[x], { class: 'xq-file', x: px, y: FILE_TOP, size: fileSize }, g);
      const botNode = glyphPath(red[x], { class: 'xq-file', x: px, y: botY, size: fileSize }, g);
      this.filePaths.push({ node: topNode, x: px, y: FILE_TOP }, { node: botNode, x: px, y: botY });
    }
  }

  // fen：局面；last：{from, to}（ICCS 格名，如 'h2'）或 null；check：被将军一方的将 / 帅所在格名或 null；mated：被将死；
  // prev：走这步之前的局面。anim > 0（秒）且有 last、prev 时画走子滑动（走的子从起点滑到落点，被吃的子待到结束才消失）；
  // paused：录制模式，动画停在起点等脚本拨进度。
  async render(frame, { anim = 0, paused = false } = {}) {
    const { fen, last, check, mated, prev } = frame;
    this.lastFrame = frame;
    this.moves.stop();
    const { board } = parseFen(fen);
    const classic = this.style === 'classic';
    this.under.replaceChildren();
    this.pieces.replaceChildren();
    this.over.replaceChildren();
    const at = (sq) => [X('abcdefghi'.indexOf(sq[0])), Y(Number(sq.slice(1)))];

    if (classic) {
      // 旧版 Classic：柔和将军红晕（被将死则将/帅圆面转灰）
      if (check && !mated) {
        const [cx, cy] = at(check);
        el('circle', { class: 'xq-check', cx, cy, r: R + 0.07 }, this.under);
      }
    } else {
      // 新版 2.5D：起点高对比暖金锚点（深棕暗边衬底）与落点柔光
      if (last) {
        const [fx, fy] = at(last.from);
        el('circle', { class: 'xq-from-halo', cx: fx, cy: fy, r: 0.29 }, this.under);
        const fs = 0.33, fk = 0.12;
        for (const sx of [-1, 1]) {
          for (const sy of [-1, 1]) {
            const x0 = fx + sx * fs, y0 = fy + sy * fs;
            const pts = `${x0 - sx * fk},${y0} ${x0},${y0} ${x0},${y0 - sy * fk}`;
            el('polyline', { class: 'xq-from-tick-under', points: pts }, this.under);
            el('polyline', { class: 'xq-from-tick', points: pts }, this.under);
          }
        }
        el('circle', { class: 'xq-from-dot-under', cx: fx, cy: fy, r: 0.145 }, this.under);
        el('circle', { class: 'xq-from-dot', cx: fx, cy: fy, r: 0.112 }, this.under);

        const [tx, ty] = at(last.to);
        el('circle', { class: 'xq-to-glow', cx: tx, cy: ty, r: 0.56 }, this.under);
      }

      // 将军 / 将死警示：保持棋子本体 100% 锐利，在下方/外围叠高对比朱砂亮环与轻度外扩朱砂光晕
      if (check) {
        const [cx, cy] = at(check);
        el('circle', { class: 'xq-check-glow', cx, cy, r: mated ? 0.68 : 0.60 }, this.under);
        el('circle', { class: 'xq-check-ring-under', cx, cy, r: R + 0.068 }, this.under);
        el('circle', { class: `xq-check-ring${mated ? ' mated' : ''}`, cx, cy, r: R + 0.068 }, this.under);
        if (mated) {
          el('circle', { class: 'xq-check-halo', cx, cy, r: R + 0.145 }, this.under);
        }
      }
    }

    // 棋子绘制：两种风格均使用霞鹜文楷 TC 预烘焙居中 <path>（天然零偏差对齐 .xq-face 圆心）
    const piece = (p, x, y, dead = false) => {
      const red = p === p.toUpperCase();
      const side = red ? 'red' : 'black';
      const ch = GLYPH[p];
      const g = el('g', {
        class: `xq-piece ${side}${dead ? ' mated' : ''}`,
        'data-square': 'abcdefghi'[x] + y,
        'data-glyph': ch,
        transform: `translate(${X(x)} ${Y(y)})`,
      }, this.pieces);

      if (classic) {
        const faceSide = dead ? 'mated' : side;
        el('circle', { class: 'xq-shadow', cx: 0.03, cy: 0.05, r: R }, g);
        el('circle', { class: 'xq-face', cx: 0, cy: 0, r: R, fill: `url(#xq-classic-face-${faceSide})` }, g);
        el('circle', { class: 'xq-ring', cx: 0, cy: 0, r: R * 0.8 }, g);
        glyphPath(ch, { class: 'xq-glyph', x: 0, y: 0, size: GLYPH_SIZE_CLASSIC }, g);
      } else {
        const fy = -0.015;
        // 三层静态烘焙接触影（零 <filter>，紧凑纵向偏移避免压到下方路数坐标）
        el('ellipse', { class: 'xq-shadow-far', cx: 0.048, cy: 0.072, rx: R + 0.012, ry: R + 0.004 }, g);
        el('ellipse', { class: 'xq-shadow-mid', cx: 0.030, cy: 0.050, rx: R + 0.002, ry: R - 0.002 }, g);
        el('ellipse', { class: 'xq-shadow-near', cx: 0.015, cy: 0.031, rx: R - 0.004, ry: R - 0.006 }, g);
        // 车削侧壁厚度 + 拱面顶面 + 斜坡微光 + 雕刻底纹与利落内环
        el('circle', { class: 'xq-rim', cx: 0.005, cy: 0.030, r: R, fill: `url(#xq-rim-${side})` }, g);
        el('circle', { class: 'xq-face', cx: 0, cy: fy, r: R - 0.008, fill: `url(#xq-face-${side})` }, g);
        el('circle', { class: 'xq-bevel', cx: 0, cy: fy, r: R - 0.024, fill: 'none', stroke: `url(#xq-bevel-${side})`, 'stroke-width': 0.022 }, g);
        el('circle', { class: 'xq-ring-carve', cx: 0.005, cy: fy + 0.008, r: R * 0.805 }, g);
        el('circle', { class: 'xq-ring', cx: 0, cy: fy, r: R * 0.805 }, g);
        // 凹刻底影（相对主字微偏 +0.005, +0.009 格）+ 精确居中锐利楷体主字
        glyphPath(ch, { class: 'xq-glyph-carve', x: 0.005, y: Number((fy + 0.009).toFixed(4)), size: GLYPH_SIZE_NEW }, g);
        glyphPath(ch, { class: 'xq-glyph', x: 0, y: fy, size: GLYPH_SIZE_NEW }, g);
      }
      return g;
    };

    let moving = null;
    board.forEach((p, i) => {
      if (!p) return;
      const x = i % 9, y = (i - x) / 9;
      const g = piece(p, x, y, !!(mated && check && 'abcdefghi'[x] + y === check));
      if (last && 'abcdefghi'[x] + y === last.to) moving = g;
    });

    if (anim > 0 && last && prev && moving) {
      const ms = anim * 1000, xy = (sq) => ({ x: X('abcdefghi'.indexOf(sq[0])), y: Y(Number(sq.slice(1))) });
      const taken = parseFen(prev).board[Number(last.to.slice(1)) * 9 + 'abcdefghi'.indexOf(last.to[0])];
      if (taken) {                                    // 被吃的子垫在最底下，待到动画结束
        const x = 'abcdefghi'.indexOf(last.to[0]), g = piece(taken, x, Number(last.to.slice(1)));
        this.pieces.insertBefore(g, this.pieces.firstChild);
        this.moves.during(g, ms, paused);
      }
      this.pieces.appendChild(moving);                // 走的子压在所有棋子上面
      this.moves.slide(moving, xy(last.from), xy(last.to), ms, paused);
    }

    // 4. 走子外框：旧版起止两格蓝色四角框；新版落点高对比亮暖金四角短折角框
    if (last) {
      if (classic) {
        const s = 0.47, k = 0.15;
        for (const sq of [last.from, last.to]) {
          const [cx, cy] = at(sq);
          for (const sx of [-1, 1]) {
            for (const sy of [-1, 1]) {
              const x0 = cx + sx * s, y0 = cy + sy * s;
              el('polyline', { class: 'xq-last xq-last-classic', points: `${x0 - sx * k},${y0} ${x0},${y0} ${x0},${y0 - sy * k}` }, this.over);
            }
          }
        }
      } else {
        const [tx, ty] = at(last.to);
        const s = 0.475, k = 0.155;
        for (const sx of [-1, 1]) {
          for (const sy of [-1, 1]) {
            const x0 = tx + sx * s, y0 = ty + sy * s;
            const pts = `${x0 - sx * k},${y0} ${x0},${y0} ${x0},${y0 - sy * k}`;
            el('polyline', { class: 'xq-last-to-under', points: pts }, this.over);
            el('polyline', { class: 'xq-last-to xq-last', points: pts }, this.over);
          }
        }
      }
    }
  }
}

// 被将军的一方的将 / 帅在哪格：side 是被将的一方（'w' 红 / 'b' 黑）。
export function xqKingSquare(fen, side) {
  const { board } = parseFen(fen);
  const i = board.indexOf(side === 'w' ? 'K' : 'k');
  if (i < 0) return null;
  const x = i % 9;
  return 'abcdefghi'[x] + (i - x) / 9;
}

// 终局卡片动态棋子占位避让：扫描当前 10 线真实棋子分布，同时将「被将死的将/帅」与「绝杀最后一步落点」
// 一并纳入强避让保护区，按实测卡片高度占比（未测得时取安全默认半高 5.8%）在安全带内选出遮挡最少的水平带。
export function bestXqBannerTop(fen, { matedSq = null, lastTo = null, bannerHeightRatio = null } = {}) {
  if (!fen) return { topPct: 50, avoidPos: 'center' };
  const { board } = parseFen(fen);
  const pieces = [];
  for (let i = 0; i < board.length; i++) {
    if (!board[i]) continue;
    const x = i % 9;
    const y = (i - x) / 9;
    const sq = 'abcdefghi'[x] + y;
    pieces.push({
      x,
      y,
      ny: Y(y) / H,
      isMatedKing: sq === matedSq,
      isLastTo: sq === lastTo,
    });
  }

  // 实测卡片高度占比（app.js 在横幅可见后传入 bannerRect.height / boardRect.height）；未测得时沿用安全默认值 5.8% 半高
  const cardHalf = Number.isFinite(bannerHeightRatio) && bannerHeightRatio > 0
    ? Math.min(0.32, Math.max(0.058, bannerHeightRatio / 2))
    : 0.058;
  // 棋子 <g class="xq-piece"> 上沿至顶面外缘（0.455）、下沿含三层接触影（0.524），绝杀落点再计入四角折角框（0.475）
  const pieceTop = 0.455 / H;
  const pieceBot = 0.524 / H;
  const lastToTop = 0.475 / H;
  const clearPad = 0.005;

  // 在避开上下底线坐标带的前提下逐 1% 精扫安全带，保证矮窗下也能精准卡进绝杀区与其余棋子间的净空
  const minPct = Math.max(24, Math.ceil((cardHalf + 0.04) * 100));
  const maxPct = Math.min(76, Math.floor((1 - cardHalf - 0.04) * 100));
  const candidates = [];
  if (minPct <= maxPct) {
    for (let p = minPct; p <= maxPct; p++) candidates.push(p);
  } else {
    candidates.push(50);
  }

  let bestPct = 50;
  let bestCost = Infinity;
  for (const pct of candidates) {
    const cy = pct / 100;
    const bTop = cy - cardHalf;
    const bBot = cy + cardHalf;
    let cost = 0;
    for (const p of pieces) {
      const pTop = p.ny - (p.isLastTo ? lastToTop : pieceTop);
      const pBot = p.ny + pieceBot;
      const overlap = Math.min(bBot, pBot) - Math.max(bTop, pTop);
      if (overlap + clearPad > 0) {
        const span = Math.max(1e-6, (bBot - bTop) + (pBot - pTop));
        const ov = (overlap + clearPad) / span;
        // 卡片水平居中覆盖中间 7 路（x=1..7），普通边路棋子（x=0,8）仅作极轻权重；将死将/帅与绝杀落点始终强避让
        const horizW = (p.x === 0 || p.x === 8) ? 0.12 : 1.0;
        if (p.isMatedKing) {
          cost += (30 + 24 * ov);
        } else if (p.isLastTo) {
          cost += (24 + 20 * ov);
        } else {
          cost += horizW * (1.2 + 1.8 * ov);
        }
      } else {
        const gap = -overlap;
        // 对被将死的将/帅与绝杀落点留出额外呼吸净空（避免卡片紧贴朱砂亮环或落点折角框）
        if (p.isMatedKing && gap < 0.06) {
          cost += 4.0 * ((0.06 - gap) / 0.06);
        } else if (p.isLastTo && gap < 0.035) {
          cost += 3.0 * ((0.035 - gap) / 0.035);
        }
      }
    }
    // 同等无遮挡时，略微偏好靠近河界/视觉重心（50%），避免无故漂到极边
    cost += 0.14 * Math.abs(cy - 0.50);
    if (cost < bestCost) {
      bestCost = cost;
      bestPct = pct;
    }
  }
  const avoidPos = bestPct <= 45 ? 'upper' : bestPct >= 55 ? 'lower' : 'center';
  return { topPct: bestPct, avoidPos };
}
