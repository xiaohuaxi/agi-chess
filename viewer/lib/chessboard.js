// 国际象棋棋盘：包一层 vendor 的 cm-chessboard，只管「画某个局面 + 上一步高亮 + 被将军的王」。
// 棋子、标记两张精灵图由这里先 fetch 好、塞进 cm-chessboard 认的缓存 div（它自己用 XHR 异步加载、不给完成信号），
// 这样 load() 兑现时图已经在页面里，截图不用轮询。
import { Chessboard } from '../vendor/cm-chessboard/src/Chessboard.js';
import { Markers } from '../vendor/cm-chessboard/src/extensions/markers/Markers.js';
import { Position } from '../vendor/cm-chessboard/src/model/Position.js';
import { Moves } from './anim.js';
import { withAssetVer } from './nav.js';

const SVG_NS = 'http://www.w3.org/2000/svg';
const ASSETS = new URL('../vendor/cm-chessboard/assets/', import.meta.url).href;
const BROADCAST_ASSETS = new URL('../vendor/broadcast-theme/', import.meta.url).href;
const WALNUT_URL = BROADCAST_ASSETS + 'walnut-board.webp';
const MARKERS_URL = ASSETS + 'extensions/markers/markers.svg';
const PIECE_SPRITES = {
  modern: BROADCAST_ASSETS + 'pieces-modern.svg',
  sculpted: BROADCAST_ASSETS + 'pieces-staunton.svg',
};

const VALID_PIECES = new Set(['modern', 'sculpted']);
const REQUIRED_PIECE_IDS = ['wk', 'wq', 'wr', 'wb', 'wn', 'wp', 'bk', 'bq', 'br', 'bb', 'bn', 'bp'];
const REQUIRED_MARKER_IDS = ['markerSquare'];
function normPieces(p) {
  return VALID_PIECES.has(p) ? p : 'modern';
}

// 上一步起止两格标记（app.css 的 .marker-last，配合 enhanceBroadcastMarkers 渲染琥珀金锚点与折角框），
// 被将军的王所在格垫绯红径向渐变（.marker-check，渐变 #cb-check-bc / #cb-check-bc-inner 定义在 index.html）。两者均画在棋子下面。
const LAST = { class: 'marker-last', slice: 'markerSquare' };
const CHECK = { class: 'marker-check', slice: 'markerSquare' };

function svgEl(tag, attrs = {}) {
  const n = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, String(v));
  return n;
}

async function decodeImage(url) {
  const img = new Image();
  img.src = url;
  await img.decode();
}

function parseAndValidateSprite(text, url, requiredIds = []) {
  const doc = new DOMParser().parseFromString(text, 'image/svg+xml');
  const root = doc.documentElement;
  if (!root || root.localName !== 'svg' || root.namespaceURI !== SVG_NS || doc.querySelector('parsererror')) {
    throw new Error(`精灵图 ${url} 不是合法的 SVG`);
  }
  const missing = requiredIds.filter((pid) => !doc.getElementById(pid));
  if (missing.length) {
    throw new Error(`精灵图 ${url} 缺少必选元素：${missing.join(', ')}`);
  }
  return root;
}

async function prepareSprite([id, url, tag, skinTag, requiredIds = []], isCurrent) {
  const existing = document.getElementById(id);
  if (existing && existing.dataset.theme === tag && existing.dataset.pieces === skinTag && existing.firstChild) {
    return null;
  }
  let text;
  try {
    const res = await fetch(url);
    if (!isCurrent()) return null;
    if (!res.ok) throw new Error(`加载 ${url} 失败：${res.status}`);
    text = await res.text();
  } catch (e) {
    if (!isCurrent()) return null;
    throw e;
  }
  if (!isCurrent()) return null;
  const root = parseAndValidateSprite(text, url, requiredIds);
  const embedded = [...root.querySelectorAll('image')]
    .map((im) => im.getAttribute('href') || im.getAttributeNS('http://www.w3.org/1999/xlink', 'href'))
    .filter(Boolean);
  if (embedded.length) {
    try {
      await Promise.all(embedded.map((u) => decodeImage(u)));
    } catch (e) {
      if (!isCurrent()) return null;
      throw e;
    }
    if (!isCurrent()) return null;
  }
  return { id, tag, skinTag, text };
}

function commitSprites(prepared) {
  for (const item of prepared) {
    if (!item) continue;
    let div = document.getElementById(item.id);
    if (!div) {
      div = document.createElement('div');
      div.id = item.id;
      div.setAttribute('aria-hidden', 'true');
      div.style.cssText = 'transform: scale(0); position: absolute';
      document.body.appendChild(div);
    }
    div.dataset.theme = item.tag;
    div.dataset.pieces = item.skinTag;
    div.innerHTML = item.text;
  }
}

async function preloadSprites(
  pieces = 'modern',
  isCurrent = () => true,
  { includeMarkers = true, includeWalnut = true } = {},
) {
  const skin = normPieces(pieces);
  const pieceUrl = withAssetVer(PIECE_SPRITES[skin] || PIECE_SPRITES.modern);
  const entries = [
    ['cm-chessboard-sprite', pieceUrl, 'broadcast', skin, REQUIRED_PIECE_IDS],
  ];
  if (includeMarkers) entries.push(['cm-chessboard-markers', withAssetVer(MARKERS_URL), 'common', 'common', REQUIRED_MARKER_IDS]);

  const tasks = [Promise.all(entries.map((entry) => prepareSprite(entry, isCurrent)))];
  if (includeWalnut) {
    tasks.push(decodeImage(withAssetVer(WALNUT_URL)).catch((e) => {
      if (!isCurrent()) return;
      throw e;
    }));
  }
  const [prepared] = await Promise.all(tasks);
  if (!isCurrent()) return false;
  commitSprites(prepared);
  return true;
}

export class ChessBoard {
  constructor(el, { pieces = 'modern' } = {}) {
    this.el = el;
    this.theme = 'broadcast';
    this.pieces = normPieces(pieces);
    this._piecesSeq = 0;
    this.board = null;
    this.moves = new Moves();
  }

  async load() {
    const seq = ++this._piecesSeq;
    await preloadSprites(
      this.pieces,
      () => seq === this._piecesSeq,
      { includeMarkers: true, includeWalnut: true },
    );
    this.board = new Chessboard(this.el, {
      assetsUrl: ASSETS,
      responsive: false,
      style: { animationDuration: 0, showCoordinates: true },
      extensions: [{ class: Markers, props: { autoMarkers: null } }],
    });
    this.syncBroadcastSurface();
  }

  async setPieces(pieces) {
    const next = normPieces(pieces);
    const seq = (this._piecesSeq = (this._piecesSeq || 0) + 1);
    const applied = await preloadSprites(
      next,
      () => seq === this._piecesSeq,
      { includeMarkers: false, includeWalnut: false },
    );
    if (!applied || seq !== this._piecesSeq) return false;
    this.pieces = next;
    return true;
  }

  // 容器尺寸变了（宽版随窗口高度定棋盘边长、切换版式）时按新尺寸重画；构造时 responsive 关着，所以要手动调。
  resize() {
    this.moves.stop();
    this.board?.view.handleResize();
    this.syncBroadcastSurface();
    this.enhanceBroadcastMarkers();
  }

  // broadcast 主题：保留全部 64 个 <rect data-square>（anim.test.js 定位契约），
  // 在 g.board 内插入全盘单张连续胡桃木底图，并精修棋盘内坐标位置避免与棋子底座踩踏。
  syncBroadcastSurface() {
    const svg = this.board?.view?.svg;
    if (!svg) return;
    const boardGroup = svg.querySelector('g.board');
    if (boardGroup) {
      const a8 = boardGroup.querySelector('.square[data-square="a8"]');
      const h1 = boardGroup.querySelector('.square[data-square="h1"]');
      if (a8 && h1) {
        const x = parseFloat(a8.getAttribute('x'));
        const y = parseFloat(a8.getAttribute('y'));
        const w = parseFloat(h1.getAttribute('x')) + parseFloat(h1.getAttribute('width')) - x;
        const h = parseFloat(h1.getAttribute('y')) + parseFloat(h1.getAttribute('height')) - y;
        let img = boardGroup.querySelector('.bc-walnut-img');
        if (!img) {
          img = svgEl('image', { class: 'bc-walnut-img', href: withAssetVer(WALNUT_URL), preserveAspectRatio: 'none' });
          const firstSq = boardGroup.querySelector('.square');
          boardGroup.insertBefore(img, firstSq);
        }
        img.setAttribute('x', x.toFixed(3));
        img.setAttribute('y', y.toFixed(3));
        img.setAttribute('width', w.toFixed(3));
        img.setAttribute('height', h.toFixed(3));
      }
    }
    const coordsGroup = svg.querySelector('g.coordinates');
    if (boardGroup && coordsGroup) {
      const a8 = boardGroup.querySelector('.square[data-square="a8"]');
      const h1 = boardGroup.querySelector('.square[data-square="h1"]');
      if (a8 && h1) {
        const x0 = parseFloat(a8.getAttribute('x'));
        const y0 = parseFloat(a8.getAttribute('y'));
        const sqW = parseFloat(a8.getAttribute('width'));
        const sqH = parseFloat(a8.getAttribute('height'));
        const boardBottom = parseFloat(h1.getAttribute('y')) + parseFloat(h1.getAttribute('height'));
        const fontSize = Math.max(8.5, Math.min(11.2, sqH * 0.172));
        const files = [...coordsGroup.querySelectorAll('text.coordinate.file')];
        files.forEach((t, idx) => {
          t.setAttribute('text-anchor', 'end');
          t.setAttribute('x', (x0 + (idx + 1) * sqW - 2.4).toFixed(2));
          t.setAttribute('y', (boardBottom - 2.4).toFixed(2));
          t.setAttribute('style', `font-size: ${fontSize.toFixed(2)}px`);
        });
        const ranks = [...coordsGroup.querySelectorAll('text.coordinate.rank')];
        ranks.forEach((t, idx) => {
          t.setAttribute('text-anchor', 'start');
          t.setAttribute('x', (x0 + 2.5).toFixed(2));
          t.setAttribute('y', (y0 + idx * sqH + fontSize + 0.3).toFixed(2));
          t.setAttribute('style', `font-size: ${fontSize.toFixed(2)}px`);
        });
      }
    }
  }

  // broadcast 主题标注增强：区分起点格（暖琥珀柔和底罩 + 细内框 + 中心微圆点）与终点格（暖琥珀微底 + 四角短折角框），
  // 将军格叠加柔化绯红内发光，均挂在对应 <g data-square> 内并复用 <use> 的 scale transform，绝不错位。
  enhanceBroadcastMarkers() {
    const svg = this.board?.view?.svg;
    if (!svg) return;
    const markersGroup = svg.querySelector('g.markers-layer g.markers') || svg.querySelector('g.markers-layer');
    if (!markersGroup) return;
    for (const old of markersGroup.querySelectorAll('.bc-from-anchor, .bc-dest-corners, .bc-check-ring')) old.remove();

    const lastMarkers = [...markersGroup.querySelectorAll('.marker.marker-last')];
    if (lastMarkers.length >= 2) {
      const orig = lastMarkers[0];
      const dest = lastMarkers[1];
      orig.classList.add('bc-last-from');
      dest.classList.add('bc-last-to');

      const origParent = orig.parentElement || markersGroup;
      const anchor = svgEl('g', { class: 'bc-from-anchor', transform: orig.getAttribute('transform') || '' });
      anchor.append(
        svgEl('rect', { class: 'bc-from-frame', x: '1.2', y: '1.2', width: '37.6', height: '37.6', rx: '1.2' }),
        svgEl('circle', { class: 'bc-from-dot', cx: '20', cy: '20', r: '2.1' }),
      );
      origParent.appendChild(anchor);

      const destParent = dest.parentElement || markersGroup;
      const corners = svgEl('g', { class: 'bc-dest-corners', transform: dest.getAttribute('transform') || '' });
      corners.appendChild(svgEl('path', {
        d: [
          'M 2.0 10.0 L 2.0 2.0 L 10.0 2.0',
          'M 30.0 2.0 L 38.0 2.0 L 38.0 10.0',
          'M 2.0 30.0 L 2.0 38.0 L 10.0 38.0',
          'M 30.0 38.0 L 38.0 38.0 L 38.0 30.0',
        ].join(' '),
      }));
      destParent.appendChild(corners);
    } else if (lastMarkers.length === 1) {
      lastMarkers[0].classList.add('bc-last-to');
    }

    const checkMarker = markersGroup.querySelector('.marker.marker-check');
    if (checkMarker) {
      const checkParent = checkMarker.parentElement || markersGroup;
      checkParent.appendChild(svgEl('rect', {
        class: 'bc-check-ring',
        x: '0',
        y: '0',
        width: '40',
        height: '40',
        rx: '1.5',
        transform: checkMarker.getAttribute('transform') || '',
      }));
    }
  }

  // fen：局面；last：{from, to} 或 null；check：走完后被将军一方的王所在格，或 null；prev：走这步之前的局面。
  // anim > 0（秒）且有 last、prev 时画走子滑动；paused：录制模式，动画停在起点等脚本拨进度。
  // cm-chessboard 自带的动画（requestAnimationFrame 手写、不能定格）一直关着（animationDuration: 0），
  // 滑动由 slide() 在它画好的终局上叠一层补上。
  async render({ fen, last, check, prev }, { anim = 0, paused = false } = {}) {
    this.moves.stop();
    const b = this.board;
    await b.setPosition(fen, false);
    b.removeMarkers();
    if (last) { b.addMarker(LAST, last.from); b.addMarker(LAST, last.to); }
    if (check) b.addMarker(CHECK, check);
    this.syncBroadcastSurface();
    this.enhanceBroadcastMarkers();
    if (anim > 0 && last && prev) this.slide(prev, last, anim * 1000, paused);
  }

  // 棋盘已画成走完的样子。动画期间：落点上的真棋子藏起来，另叠一枚走之前的棋子从起点滑到落点
  // （升变时滑的是兵、结束才变成后）；被吃的子在原位（吃过路兵是旁边那格）待到结束；王车易位时车同时滑。
  slide(prevFen, { from, to }, ms, paused) {
    const view = this.board.view, pos = new Position(prevFen);
    const piece = pos.getPiece(from);
    if (!piece) return;
    const real = (sq) => view.piecesGroup.querySelector(`g[data-square='${sq}']`);
    const pairs = [[from, to, piece]];
    let taken = pos.getPiece(to), takenAt = to;
    if (piece[1] === 'p' && from[0] !== to[0] && !taken) {           // 吃过路兵：被吃的兵在起点那一横排
      takenAt = to[0] + from[1];
      taken = pos.getPiece(takenAt);
    }
    if (piece[1] === 'k' && Math.abs(from.charCodeAt(0) - to.charCodeAt(0)) === 2) {   // 王车易位
      const r = from[1], short = to[0] === 'g';
      pairs.push([(short ? 'h' : 'a') + r, (short ? 'f' : 'd') + r, piece[0] + 'r']);
    }
    if (taken) this.moves.during(view.drawPieceOnSquare(takenAt, taken), ms, paused);
    for (const [a, z, name] of pairs) {
      const dest = real(z);
      if (dest) this.moves.hide(dest, ms, paused);
      const g = view.drawPieceOnSquare(a, name);
      this.moves.during(g, ms, paused);
      this.moves.slide(g, view.squareToPoint(a), view.squareToPoint(z), ms, paused);
    }
  }
}

// 被将军时王在哪格：side 是被将的一方（'w' / 'b'）。fen 取棋子段逐格找 K / k。
export function kingSquare(fen, side) {
  const want = side === 'w' ? 'K' : 'k';
  const rows = fen.split(' ')[0].split('/');
  for (let r = 0; r < 8; r++) {
    let f = 0;
    for (const ch of rows[r]) {
      if (/\d/.test(ch)) { f += Number(ch); continue; }
      if (ch === want) return 'abcdefgh'[f] + (8 - r);
      f++;
    }
  }
  return null;
}
