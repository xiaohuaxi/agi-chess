// 逐着引擎评估与 Eval Bar 共享纯函数模块（单一事实源，供 panel.js 与前端 Eval Bar / HUD 共用）。
// 不碰 DOM；浏览器与 node 都能 import。
//
// 口径约定（见 docs/viewer-visual-upgrade.md 约束 2）：
//   - analysis.jsonl 中每步的 after / wp_after 均为「刚走棋一方」视角；
//     本模块统一翻转为固定先手（白方 / 红方）视角。
//   - 国际象棋优先使用 wp_after（白方胜率 0..100）驱动条体，极端缺 wp_after 时按 cp/mate 饱和兜底。
//   - 中国象棋 wp_after 恒为空，使用独立单调饱和映射驱动红方占比（isWinProb 恒为 false），严禁伪造或输出 %。
//   - 开局（ply = 0）读取第 1 步（ply = 1）的 before / wp_before 并按走子方换算为先手视角；首步缺分析则隐藏。
//   - 终局格在末步本身存在有效分析时强制服从棋谱 Result（1-0 → 100，0-1 → 0，1/2-1/2 → 50），修正将死 wp_after=97.5 现象。
//   - 整盘无分析或当前步缺失分析时返回 available: false，前端隐藏条体并保持棋盘不动，严禁假装 50%。

import { T } from './i18n.js';

const EVAL_RE = /^(cp|mate|end)\s+([+-]?\d+)$/;
const VALID_RESULTS = new Set(['1-0', '0-1', '1/2-1/2']);
const XIANGQI_CP_SCALE = 450;
const CHESS_CP_FALLBACK_SCALE = 400;

function clamp(v, lo, hi) {
  return Math.max(lo, Math.min(hi, v));
}

function cleanPct(v) {
  return Math.round(clamp(v, 0, 100) * 1000) / 1000;
}

export function parseEvalRaw(raw) {
  if (typeof raw !== 'string') return null;
  const m = raw.trim().match(EVAL_RE);
  return m ? { kind: m[1], n: Number(m[2]) } : null;
}

// 整数十分位对称四舍五入（half-away-from-zero）：修正 JS 浮点 (-705/100).toFixed(1) === "-7.0" 边界。
export function formatCpOneDecimal(cp) {
  if (typeof cp !== 'number' || !Number.isFinite(cp)) return null;
  const sign = cp < 0 ? -1 : 1;
  const absTenths = Math.floor((Math.abs(cp) + 5) / 10);
  if (absTenths === 0) return '0.0';
  const whole = Math.floor(absTenths / 10);
  const frac = absTenths % 10;
  return `${sign < 0 ? '-' : '+'}${whole}.${frac}`;
}

function formatCpTwoDecimals(cp) {
  if (cp === 0) return '0.00';
  const sign = cp < 0 ? '-' : '+';
  const abs = Math.round(Math.abs(cp));
  const whole = Math.floor(abs / 100);
  const frac = String(abs % 100).padStart(2, '0');
  return `${sign}${whole}.${frac}`;
}

export function fmtEvalToken(parsed, k, xiangqi) {
  if (!parsed || parsed.kind === 'end') return null;
  if (parsed.kind === 'mate') {
    if (parsed.n === 0) return null;
    const m = k * parsed.n;
    return m > 0 ? `+M${Math.abs(parsed.n)}` : `-M${Math.abs(parsed.n)}`;
  }
  const v = k * parsed.n;
  if (xiangqi) return v === 0 ? '0' : v > 0 ? `+${v}` : String(v);
  return formatCpTwoDecimals(v);
}

export function formatStepEval(step, xiangqi, lang = 'zh') {
  const ev = step?.eval;
  if (!ev) return null;
  const L = T(lang);
  const k = step.side === 'w' ? 1 : -1;
  const bParsed = parseEvalRaw(ev.before);
  const aParsed = parseEvalRaw(ev.after);
  let score = null;
  if (bParsed && aParsed && aParsed.kind !== 'end') {
    const bTxt = fmtEvalToken(bParsed, k, xiangqi);
    const aTxt = fmtEvalToken(aParsed, k, xiangqi);
    if (bTxt !== null && aTxt !== null) {
      if (!xiangqi) score = `${bTxt} → ${aTxt}`;
      else if (bParsed.kind === 'cp' && aParsed.kind === 'cp') score = `${bTxt} → ${aTxt} cp`;
      else if (bParsed.kind === 'cp') score = `${bTxt} cp → ${aTxt}`;
      else if (aParsed.kind === 'cp') score = `${bTxt} → ${aTxt} cp`;
      else score = `${bTxt} → ${aTxt}`;
    }
  }
  let wp = null;
  if (!xiangqi && aParsed?.kind !== 'end' && typeof ev.wp_before === 'number' && typeof ev.wp_after === 'number') {
    const w1 = step.side === 'w' ? ev.wp_before : 100 - ev.wp_before;
    const w2 = step.side === 'w' ? ev.wp_after : 100 - ev.wp_after;
    wp = `${w1.toFixed(1)}% → ${w2.toFixed(1)}%`;
  }
  let best = null;
  if (ev.played_best === false && typeof ev.best === 'string' && ev.best.length >= 4) {
    best = xiangqi ? (lang === 'en' ? ev.bestWxf : ev.bestZh) : ev.bestSan;
  }
  if (!score && !wp && !best) return null;
  return {
    scoreLabel: xiangqi ? L.evalRed : L.evalWhite,
    score,
    wpLabel: L.evalWp,
    wp,
    bestLabel: L.evalBest,
    best,
  };
}

const analysisMapCache = new WeakMap();

function cpToPctScaled(signedCp, cpScale) {
  return cleanPct(clamp(50 + 50 * Math.tanh(signedCp / cpScale), 2, 98));
}

// 中国象棋红方视角厘兵 → 单调饱和条体占比（[2, 98]，严禁视作胜率百分比）。
export function xiangqiCpToPct(cp) {
  return cpToPctScaled(cp, XIANGQI_CP_SCALE);
}

function evalToPctScaled(parsed, k, cpScale) {
  if (!parsed) return null;
  if (parsed.kind === 'cp') return cpToPctScaled(k * parsed.n, cpScale);
  if (parsed.kind === 'mate') {
    if (parsed.n === 0) return null;
    const m = k * parsed.n;
    const dist = Math.min(Math.abs(m), 10);
    return cleanPct(m > 0 ? clamp(100 - dist * 0.2, 98, 99.8) : clamp(dist * 0.2, 0.2, 2));
  }
  if (parsed.kind === 'end') {
    const v = k * parsed.n;
    return v > 0 ? 100 : v < 0 ? 0 : 50;
  }
  return null;
}

function normalizeResult(raw) {
  if (typeof raw !== 'string') return null;
  const s = raw.trim();
  return VALID_RESULTS.has(s) ? s : null;
}

function unavailable(kind = 'chess') {
  return {
    available: false,
    kind,
    firstPct: null,
    secondPct: null,
    label: null,
    isWinProb: false,
    advantage: null,
    side: null,
    isTerminal: false,
    cp: null,
    mate: null,
  };
}

function terminalState(kind, result) {
  const firstPct = result === '1-0' ? 100 : result === '0-1' ? 0 : 50;
  const side = result === '1-0' ? 'first' : result === '0-1' ? 'second' : 'even';
  const label = result === '1/2-1/2' ? '½-½' : result;
  return {
    available: true,
    kind,
    firstPct,
    secondPct: 100 - firstPct,
    label,
    isWinProb: false,
    advantage: 'terminal',
    side,
    isTerminal: true,
    cp: null,
    mate: null,
  };
}

function hasUsableField(rawScore, wpVal, xiangqi) {
  const parsed = parseEvalRaw(rawScore);
  if (xiangqi) return Boolean(parsed && !(parsed.kind === 'mate' && parsed.n === 0));
  if (typeof wpVal === 'number' && Number.isFinite(wpVal)) return true;
  return Boolean(parsed && !(parsed.kind === 'mate' && parsed.n === 0));
}

function lookupAnalysisRow(rawAnalysis, ply) {
  if (!rawAnalysis || !rawAnalysis.length) return null;
  const direct = rawAnalysis[ply - 1];
  if (direct && typeof direct === 'object' && (direct.ply === undefined || direct.ply === ply)) return direct;
  let cached = analysisMapCache.get(rawAnalysis);
  if (!cached || cached.len !== rawAnalysis.length) {
    const map = new Map();
    rawAnalysis.forEach((row, idx) => {
      if (!row || typeof row !== 'object') return;
      const p = Number.isInteger(row.ply) ? row.ply : idx + 1;
      if (!map.has(p)) map.set(p, row);
    });
    cached = { len: rawAnalysis.length, map };
    analysisMapCache.set(rawAnalysis, cached);
  }
  return cached.map.get(ply) || null;
}

function lookupEval(steps, rawAnalysis, ply) {
  const stEval = steps[ply - 1]?.eval;
  if (stEval && typeof stEval === 'object') return stEval;
  return lookupAnalysisRow(rawAnalysis, ply);
}

function extractSource(source, opts) {
  const rep = source?.rep || source;
  const xiangqi = Boolean(
    source?.xiangqi === true
    || rep?.kind === 'xiangqi'
    || source?.kind === 'xiangqi'
    || source?.game === 'xiangqi'
  );
  const kind = xiangqi ? 'xiangqi' : 'chess';
  const steps = Array.isArray(rep?.steps)
    ? rep.steps
    : Array.isArray(source?.steps)
      ? source.steps
      : Array.isArray(source?.moves)
        ? source.moves
        : [];
  const rawAnalysis = Array.isArray(source?.analysis)
    ? source.analysis
    : Array.isArray(rep?.analysis)
      ? rep.analysis
      : null;

  const result = normalizeResult(
    opts?.result
    ?? source?.result
    ?? source?.game?.result
    ?? source?.game?.tags?.Result
    ?? rep?.result
  );

  return { kind, xiangqi, steps, totalPlies: steps.length, rawAnalysis, result };
}

function formatCompactMate(signedMate) {
  return signedMate > 0 ? `M${Math.abs(signedMate)}` : `-M${Math.abs(signedMate)}`;
}

function buildEvalState(rawScore, wpVal, k, xiangqi, kind) {
  if (!hasUsableField(rawScore, wpVal, xiangqi)) return unavailable(kind);
  const parsed = parseEvalRaw(rawScore);

  let firstPct = null;
  let isWinProb = false;
  let label = null;
  let cp = null;
  let mate = null;
  let isTerminal = false;

  if (xiangqi) {
    firstPct = evalToPctScaled(parsed, k, XIANGQI_CP_SCALE);
    if (firstPct === null) return unavailable(kind);
    isWinProb = false;
    if (parsed.kind === 'cp') {
      cp = k * parsed.n;
      label = formatCpOneDecimal(cp);
    } else if (parsed.kind === 'mate') {
      mate = k * parsed.n;
      label = formatCompactMate(mate);
    } else if (parsed.kind === 'end') {
      const v = k * parsed.n;
      label = v > 0 ? '1-0' : v < 0 ? '0-1' : '½-½';
      isTerminal = true;
    }
  } else {
    const hasWp = typeof wpVal === 'number' && Number.isFinite(wpVal);
    if (parsed?.kind === 'end') {
      const v = k * parsed.n;
      firstPct = v > 0 ? 100 : v < 0 ? 0 : 50;
      label = v > 0 ? '1-0' : v < 0 ? '0-1' : '½-½';
      isWinProb = false;
      isTerminal = true;
    } else {
      if (hasWp) {
        firstPct = cleanPct(k === 1 ? wpVal : 100 - wpVal);
        isWinProb = true;
      } else {
        firstPct = evalToPctScaled(parsed, k, CHESS_CP_FALLBACK_SCALE);
        isWinProb = false;
      }
      if (firstPct === null) return unavailable(kind);
      if (parsed?.kind === 'cp') {
        cp = k * parsed.n;
        label = formatCpOneDecimal(cp);
      } else if (parsed?.kind === 'mate' && parsed.n !== 0) {
        mate = k * parsed.n;
        label = formatCompactMate(mate);
      }
    }
  }

  const secondPct = cleanPct(100 - firstPct);
  const side = firstPct > 52 ? 'first' : firstPct < 48 ? 'second' : 'even';
  const advantage = isTerminal ? 'terminal' : side;

  return {
    available: true,
    kind,
    firstPct,
    secondPct,
    label,
    isWinProb,
    advantage,
    side,
    isTerminal,
    cp,
    mate,
  };
}

/**
 * 计算整盘第 ply 半回合的 Eval Bar 与 HUD 状态（固定先手白/红视角）。
 * source 支持：
 *   - { game, rep }（viewer/app.js 的对局对象）
 *   - rep（lib/replay.js 返回值，可附加 result 或由 opts.result 传入）
 *   - { kind|game, result, steps|moves, analysis }（轻量对象）
 */
export function computeEvalState(source, ply, opts = {}) {
  if (!source || typeof source !== 'object') return unavailable('chess');
  const { kind, xiangqi, steps, totalPlies, rawAnalysis, result } = extractSource(source, opts);
  if (!Number.isInteger(ply) || ply < 0 || ply > totalPlies) return unavailable(kind);

  const isFinalPly = totalPlies > 0 && ply === totalPlies;
  if (isFinalPly && result && opts.applyResult !== false) {
    const ev = lookupEval(steps, rawAnalysis, ply);
    if ((ev && hasUsableField(ev.after, ev.wp_after, xiangqi)) || opts.allowResultWithoutAnalysis) {
      return terminalState(kind, result);
    }
    return unavailable(kind);
  }

  if (ply === 0) {
    if (totalPlies === 0) return unavailable(kind);
    const firstStep = steps[0];
    const firstEv = lookupEval(steps, rawAnalysis, 1);
    if (!firstEv) return unavailable(kind);
    const firstSide = firstStep?.side === 'b' ? 'b' : firstStep?.side === 'w' ? 'w' : 'w';
    const k = firstSide === 'b' ? -1 : 1;
    return buildEvalState(firstEv.before, firstEv.wp_before, k, xiangqi, kind);
  }

  const step = steps[ply - 1];
  const ev = lookupEval(steps, rawAnalysis, ply);
  if (!ev) return unavailable(kind);

  const stepSide = step?.side === 'b' ? 'b' : step?.side === 'w' ? 'w' : (ply % 2 === 1 ? 'w' : 'b');
  const k = stepSide === 'b' ? -1 : 1;
  return buildEvalState(ev.after, ev.wp_after, k, xiangqi, kind);
}
