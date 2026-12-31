// 广播暗场 2.5D 主题与 Phase 3（首局 3D 开场 + 去嵌套总比分页）端到端与录屏专项回归测试。
import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { accessSync, closeSync, constants, mkdirSync, mkdtempSync, openSync, readdirSync, readFileSync, readSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { hasCjk, parseNames } from '../lib/i18n.js';
import { matchTrail, shortDisplayName } from '../lib/match.js';
import { INTRO_HOLD, sequence } from '../lib/play.js';
import { decodeText, parsePgn } from '../lib/pgn.js';
import { replay } from '../lib/replay.js';
import { bestXqBannerTop, xqKingSquare } from '../lib/xqboard.js';
import { isForbiddenEntry } from '../build-pages.mjs';
import { resolveChromium, resolveFfmpeg, resolveFfprobe, serve } from '../serve.mjs';
import * as rec from '../record.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const FIX = '/viewer/test/fixtures/';
const TMP = mkdtempSync(join(tmpdir(), 'viewer-bc-test-'));

const REAL_SERIES = [
  '/runs/neon-xhigh-vs-astra63-max-20261217-2/game.pgn',
  '/runs/neon-xhigh-vs-astra63-max-20261217-3/game.pgn',
  '/runs/neon-xhigh-vs-astra63-max-20261217-4/game.pgn',
  '/runs/neon-xhigh-vs-astra63-max-20261217-5/game.pgn',
].join(',');

// ---------------------------------------------------------------- 纯函数单测
test('play.js intro 序列：默认关闭，intro:true 仅首局插入 1 格且 anim=0、sound=null，连播后续各局不重复', () => {
  const opt = { gap: 1.8, openhold: 0.5, titlehold: 3, resulthold: 4, summaryhold: 5, anim: 0.3, title: false };
  const plain = sequence([{ plies: 1, over: true }, { plies: 1, over: true }], opt);
  assert.equal(plain.some((c) => c.kind === 'intro'), false);

  const withIntro = sequence([{ plies: 1, over: true }, { plies: 1, over: true }], { ...opt, intro: true });
  assert.deepEqual(withIntro[0], { kind: 'intro', game: 0, ply: 0, hold: INTRO_HOLD, anim: 0, sound: null });
  assert.equal(withIntro.filter((c) => c.kind === 'intro').length, 1);
  assert.deepEqual(withIntro.slice(1), plain);

  const customHold = sequence([{ plies: 1, over: false }], { ...opt, intro: true, introhold: 1.5 });
  assert.equal(customHold[0].hold, 1.5);
});

test('match.js shortDisplayName、matchTrail 与 build-pages 打包排除：对称短名、显式 names= 不改写、未完赛 * 与 .tmp_render', () => {
  assert.equal(shortDisplayName('Gemini 4 Neon'), 'Neon 4');
  assert.equal(shortDisplayName('GPT-6.3 Astra'), 'Astra 6.3');
  assert.equal(shortDisplayName('Claude Opus 5.5'), 'Opus 5.5');
  assert.equal(shortDisplayName('Gemini Neon'), 'Neon');
  assert.equal(shortDisplayName('GPT Astra'), 'Astra');
  assert.equal(isForbiddenEntry('.tmp_render'), true);
  assert.equal(isForbiddenEntry('scripts'), true);

  const rawGames = REAL_SERIES.split(',').map((rel) => {
    const text = decodeText(readFileSync(join(ROOT, rel.slice(1))));
    return parsePgn(text)[0];
  });
  const zh = matchTrail(rawGames, null, { display: true, lang: 'zh' });
  const en = matchTrail(rawGames, null, { display: true, lang: 'en' });
  assert.equal(zh.length, 4);
  assert.deepEqual(zh.map((x) => x.scoreText), ['0–1', '1–0', '1–0', '½–½']);
  assert.deepEqual(zh.map((x) => x.winner), ['b', 'w', 'w', 'draw']);
  assert.equal(zh[0].white.short, 'Neon 4');
  assert.equal(zh[0].black.short, 'Astra 6.3');
  assert.equal(zh[3].shortReason, '子力不足');
  assert.equal(en[3].shortReason, 'Insufficient');
  assert.equal(en.some((x) => hasCjk(x.shortReason) || hasCjk(x.white.short) || hasCjk(x.black.short)), false);

  // 显式 names= 覆盖不被 shortDisplayName 二次改写
  const customNames = parseNames('agy:gemini-4-neon=Gemini 4 MyName');
  const withNames = matchTrail([rawGames[0]], customNames, { display: true, lang: 'zh' });
  assert.equal(withNames[0].white.short, 'Gemini 4 MyName');
  assert.equal(withNames[0].black.short, 'Astra 6.3');

  // 未完赛 '*' 显示「未完赛」/「Ongoing」，绝不显示「终局」
  const ongoingGame = { tags: { White: 'agy:gemini-4-neon', Black: 'codex:gpt-6.3-astra', Result: '*' }, result: '*' };
  assert.equal(matchTrail([ongoingGame], null, { display: true, lang: 'zh' })[0].shortReason, '未完赛');
  assert.equal(matchTrail([ongoingGame], null, { display: true, lang: 'en' })[0].shortReason, 'Ongoing');

  // 国象 + 中象混播：每条轨迹准确标注 xiangqi 布尔值（兼容显式字段与原始 PGN 标签）
  const xqSample = parsePgn(decodeText(readFileSync(join(ROOT, 'viewer', 'test', 'fixtures', 'xq-sample.pgn'))))[0];
  const mixedTrail = matchTrail([rawGames[0], xqSample], null, { display: true, lang: 'zh' });
  assert.deepEqual(mixedTrail.map((x) => x.xiangqi), [false, true]);
  assert.deepEqual(matchTrail([{ ...rawGames[0], xiangqi: false }, { ...xqSample, xiangqi: true }]).map((x) => x.xiangqi), [false, true]);
});

// ---------------------------------------------------------------- 浏览器环境探测
let pw = null;
try { pw = await import('playwright-core'); } catch { /* 没装开发依赖 */ }
let browser = null, skip = pw ? false : '没有 playwright-core（cd viewer && npm ci）';
if (pw) {
  // 禁用 GPU 光栅化（走确定性 CPU Skia 光栅器），避免并发负载下 macOS Metal MSAA/纹理采样产生非确定性边缘差异
  try { browser = await pw.chromium.launch({ executablePath: resolveChromium(undefined, pw), args: ['--disable-gpu-rasterization'] }); }
  catch (e) { skip = `起不来浏览器：${e.message.split('\n')[0]}`; }
}
if (process.env.VIEWER_REQUIRE_BROWSER === '1' && skip) throw new Error(skip);

async function withPage(query, fn, { viewport = { width: 540, height: 720 }, isMobile = false, files = {}, beforeGoto = null } = {}) {
  const server = await serve(ROOT, {}, files);
  const ctx = await browser.newContext({
    viewport,
    deviceScaleFactor: 2,
    isMobile,
    hasTouch: isMobile,
  });
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  try {
    if (beforeGoto) await beforeGoto(page);
    await page.goto(`http://127.0.0.1:${server.port}/viewer/?${query}`);
    await page.evaluate(() => window.viewer.ready);
    await fn(page);
    assert.deepEqual(errors, []);
  } finally {
    await ctx.close();
    await server.close();
  }
}

const visibleTexts = (page) => page.evaluate(() => {
  const out = [];
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    const e = n.parentElement;
    if (!n.textContent.trim() || !e || e.closest('.xq-piece, .xq-file, #s-note .why, #s-note .raw, .lang-switch, option, script')) continue;
    if (!e.getClientRects().length) continue;
    out.push(n.textContent.trim());
  }
  out.push(document.title);
  return out;
});

test('broadcast 布局像素账：compact(540×720)、桌面宽版(1280×800)、手机窄屏(375×740)与非法主题/中象回退', { skip }, async () => {
  // 1) .compact 540×720 精确像素账、胡桃木连续底图、全部 64 个 data-square 保留、零动画
  await withPage(`layout=compact&theme=broadcast&files=${REAL_SERIES}&game=1&ply=50`, async (page) => {
    const m = await page.evaluate(() => {
      const r = (sel) => document.querySelector(sel)?.getBoundingClientRect();
      const eb = r('#eval-bar');
      const bd = r('#board-chess');
      const sq = r('#board-chess rect[data-square="a8"]');
      return {
        cls: document.documentElement.classList.contains('theme-broadcast'),
        theme: document.documentElement.dataset.theme,
        spriteTheme: document.getElementById('cm-chessboard-sprite')?.dataset.theme,
        squares: document.querySelectorAll('#board-chess rect[data-square]').length,
        walnutCount: document.querySelectorAll('#board-chess image.bc-walnut-img').length,
        fromAnchor: !!document.querySelector('#board-chess .bc-from-anchor'),
        destCorners: !!document.querySelector('#board-chess .bc-dest-corners'),
        evalVisible: getComputedStyle(document.getElementById('eval-bar')).visibility === 'visible',
        evalLeft: eb.left, evalW: eb.width, evalH: eb.height,
        bdLeft: bd.left, bdW: bd.width, bdH: bd.height,
        sqW: sq.width, sqH: sq.height,
        totalH: r('#strip').height + r('#bar-top').height + r('#board-area').height + r('#bar-bottom').height,
        overflowX: document.documentElement.scrollWidth > window.innerWidth,
        evalBadge: document.querySelector('.eval-readout')?.textContent,
        anims: document.getAnimations().length,
      };
    });
    assert.equal(m.cls, true);
    assert.equal(m.theme, 'broadcast');
    assert.equal(m.spriteTheme, 'broadcast');
    assert.equal(m.squares, 64);
    assert.equal(m.walnutCount, 1);
    assert.equal(m.fromAnchor, true);
    assert.equal(m.destCorners, true);
    assert.equal(m.evalVisible, true);
    assert.equal(m.evalLeft, 4);
    assert.equal(m.evalW, 12);
    assert.equal(m.evalH, 516);
    assert.equal(m.bdLeft, 20);
    assert.equal(m.bdW, 516);
    assert.equal(m.bdH, 516);
    assert.ok(Math.abs(m.sqW - 64) < 0.2 && Math.abs(m.sqH - 64) < 0.2);
    assert.ok((m.sqW / 540) * 390 >= 46);
    assert.equal(m.totalH, 720);
    assert.equal(m.overflowX, false);
    assert.equal(m.evalBadge, '-6.1');
    assert.equal(m.anims, 0);
  });

  // 2) 桌面宽版 1280×800：Eval Bar 可见、棋盘 1:1 正方形、无横向溢出
  await withPage(`theme=broadcast&files=${REAL_SERIES}&game=1&ply=50`, async (page) => {
    const d = await page.evaluate(() => {
      const eb = document.getElementById('eval-bar').getBoundingClientRect();
      const bd = document.getElementById('board-chess').getBoundingClientRect();
      return {
        wide: document.getElementById('stage').classList.contains('wide'),
        evalVisible: !document.getElementById('eval-bar').hidden && eb.width === 12,
        squareRatio: bd.width / bd.height,
        noOverlap: eb.right <= bd.left + 0.5,
        overflowX: document.documentElement.scrollWidth > window.innerWidth,
      };
    });
    assert.equal(d.wide, true);
    assert.equal(d.evalVisible, true);
    assert.ok(Math.abs(d.squareRatio - 1) < 0.005);
    assert.equal(d.noOverlap, true);
    assert.equal(d.overflowX, false);
  }, { viewport: { width: 1280, height: 800 } });

  // 3) 手机窄屏 375×740：默认隐藏 Eval Bar 不挤占棋盘，显式 eval=1 时显示且零溢出
  await withPage(`theme=broadcast&files=${REAL_SERIES}&game=1&ply=50`, async (page) => {
    const mob = await page.evaluate(() => ({
      isMobile: document.getElementById('stage').classList.contains('mobile'),
      evalHidden: document.getElementById('eval-bar').hidden,
      bdW: document.getElementById('board-chess').getBoundingClientRect().width,
      overflowX: document.documentElement.scrollWidth > window.innerWidth,
    }));
    assert.equal(mob.isMobile, true);
    assert.equal(mob.evalHidden, true);
    assert.ok(mob.bdW >= 360);
    assert.equal(mob.overflowX, false);
  }, { viewport: { width: 375, height: 740 }, isMobile: true });

  await withPage(`theme=broadcast&eval=1&files=${REAL_SERIES}&game=1&ply=50`, async (page) => {
    const mobOn = await page.evaluate(() => {
      const eb = document.getElementById('eval-bar');
      const bd = document.getElementById('board-chess').getBoundingClientRect();
      return {
        evalHidden: eb.hidden,
        evalW: eb.getBoundingClientRect().width,
        bdAspect: bd.width / bd.height,
        overflowX: document.documentElement.scrollWidth > window.innerWidth,
      };
    });
    assert.equal(mobOn.evalHidden, false);
    assert.ok(mobOn.evalW >= 8);
    assert.ok(Math.abs(mobOn.bdAspect - 1) < 0.01);
    assert.equal(mobOn.overflowX, false);
  }, { viewport: { width: 375, height: 740 }, isMobile: true });

  // 3b) 390px 手机视口显式 ?eval=1：实测真实棋格 rect[data-square] 宽 ≥ 46px 且零溢出
  await withPage(`theme=broadcast&eval=1&files=${REAL_SERIES}&game=1&ply=50`, async (page) => {
    const mob390 = await page.evaluate(() => {
      const eb = document.getElementById('eval-bar');
      const sq = document.querySelector('#board-chess rect[data-square="a8"]')?.getBoundingClientRect();
      return {
        evalHidden: eb.hidden,
        sqW: sq?.width ?? 0,
        sqH: sq?.height ?? 0,
        overflowX: document.documentElement.scrollWidth > window.innerWidth,
      };
    });
    assert.equal(mob390.evalHidden, false);
    assert.ok(mob390.sqW >= 46, `390px eval=1 单格宽 ${mob390.sqW}px < 46px`);
    assert.ok(Math.abs(mob390.sqW / mob390.sqH - 1) < 0.01);
    assert.equal(mob390.overflowX, false);
  }, { viewport: { width: 390, height: 844 }, isMobile: true });

  // 4) 国际象棋永远统一为 broadcast（忽略遗留 ?theme=classic / ?theme=broadcast / 非法值，绝不切回旧版）；中国象棋始终保持原貌
  await withPage(`layout=compact&files=${FIX}chess-sample.pgn&ply=4`, async (page) => {
    assert.equal(await page.evaluate(() => document.documentElement.classList.contains('theme-broadcast')), true);
    assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), 'broadcast');
    assert.equal(await page.evaluate(() => document.getElementById('cm-chessboard-sprite')?.dataset.pieces), 'modern');
  });
  for (const legacy of ['theme=classic', 'theme=broadcast', 'theme=invalid']) {
    await withPage(`layout=compact&${legacy}&files=${FIX}chess-sample.pgn&ply=4`, async (page) => {
      assert.equal(await page.evaluate(() => document.documentElement.classList.contains('theme-broadcast')), true, legacy);
      assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), 'broadcast', legacy);
    });
  }

  // 遗留 ?theme=classic 书签打开国象将死局：依然保持新版广播主题（保留 '#'、显示「将死」徽章与对外显示名）
  await withPage(`layout=compact&theme=classic&files=/runs/neon-xhigh-vs-astra63-max-20261217-4/game.pgn&ply=end`, async (page) => {
    const bc = await page.evaluate(() => ({
      cls: document.documentElement.classList.contains('theme-broadcast'),
      mv: document.querySelector('#bar-bottom .mv')?.textContent,
      tag: document.querySelector('#bar-bottom .move .tag')?.textContent,
      tagMate: document.querySelector('#bar-bottom .move .tag')?.classList.contains('tag-mate'),
      topName: document.querySelector('#bar-top .name')?.textContent,
      botName: document.querySelector('#bar-bottom .name')?.textContent,
    }));
    assert.equal(bc.cls, true);
    assert.equal(bc.mv, '45. Rc8#');
    assert.equal(bc.tag, '将死');
    assert.equal(bc.tagMate, true);
    assert.equal(bc.topName, 'Gemini 4 Neon');
    assert.equal(bc.botName, 'GPT-6.3 Astra');
  });

  // 中国象棋统一启用 broadcast 暗场主题（忽略遗留 ?theme=classic，带与不带 100% 等价；显示「将死」徽章与 12px Eval Bar）
  const xqMatePath = '/runs/carbon-vs-agy-opus-high-xq-20261114-3/game.pgn';
  let classicXqSnap;
  await withPage(`layout=compact&theme=classic&files=${xqMatePath}&ply=end`, async (page) => {
    classicXqSnap = await page.evaluate(() => ({
      cls: document.documentElement.classList.contains('theme-broadcast'),
      theme: document.documentElement.dataset.theme,
      evalHidden: document.getElementById('eval-bar').hidden,
      topName: document.querySelector('#bar-top .name')?.textContent,
      botName: document.querySelector('#bar-bottom .name')?.textContent,
      topMv: document.querySelector('#bar-top .mv')?.textContent,
      botMv: document.querySelector('#bar-bottom .mv')?.textContent,
      tags: [...document.querySelectorAll('.bar .move .tag')].map((e) => [e.textContent, e.classList.contains('tag-mate')]),
    }));
    assert.equal(classicXqSnap.cls, true);
    assert.equal(classicXqSnap.theme, 'broadcast');
    assert.equal(classicXqSnap.evalHidden, false);
    assert.equal(classicXqSnap.tags[0]?.[0], '将死');
    assert.equal(classicXqSnap.tags[0]?.[1], true);
  });
  await withPage(`layout=compact&files=${xqMatePath}&ply=end`, async (page) => {
    const bcXqSnap = await page.evaluate(() => ({
      cls: document.documentElement.classList.contains('theme-broadcast'),
      theme: document.documentElement.dataset.theme,
      evalHidden: document.getElementById('eval-bar').hidden,
      topName: document.querySelector('#bar-top .name')?.textContent,
      botName: document.querySelector('#bar-bottom .name')?.textContent,
      topMv: document.querySelector('#bar-top .mv')?.textContent,
      botMv: document.querySelector('#bar-bottom .mv')?.textContent,
      tags: [...document.querySelectorAll('.bar .move .tag')].map((e) => [e.textContent, e.classList.contains('tag-mate')]),
    }));
    assert.deepEqual(bcXqSnap, classicXqSnap);
  });
});

test('中国象棋 2.5D 转播暗场专项：482px 零缩盘 + 12px Eval Bar、零 <filter>、动态避让、桌面着法表可见、手机 390px、WXF 与总结页', { skip }, async () => {
  const XQ_SERIES = [
    '/runs/carbon-vs-agy-opus-high-xq-20261114-1/game.pgn',
    '/runs/carbon-vs-agy-opus-high-xq-20261114-2/game.pgn',
    '/runs/carbon-vs-agy-opus-high-xq-20261114-3/game.pgn',
    '/runs/carbon-vs-agy-opus-high-xq-20261114-4/game.pgn',
  ].join(',');

  // 0) 纯函数校验：4 盘真实将死局面下 bestXqBannerTop 均严格避开被将死将/帅
  for (const rel of XQ_SERIES.split(',')) {
    const g = parsePgn(decodeText(readFileSync(join(ROOT, rel.slice(1)))))[0];
    const rep = replay(g);
    const last = rep.steps.at(-1);
    const matedSide = last.side === 'w' ? 'b' : 'w';
    const matedSq = xqKingSquare(last.fen, matedSide);
    const av = bestXqBannerTop(last.fen, { matedSq, lastTo: last.to });
    assert.ok(av.topPct >= 24 && av.topPct <= 76, `${rel}: topPct=${av.topPct}`);
    const matedY = (0.34 + 9.5 - Number(matedSq.slice(1))) / 10.68 * 100;
    assert.ok(Math.abs(av.topPct - matedY) >= 12, `${rel}: banner ${av.topPct}% too close to mated king ${matedY.toFixed(1)}%`);
  }

  // 1) compact 540×720 中局：482px 零缩盘、12px Eval Bar、+3.1（绝无 %）、零 <filter>、木纹底图、高对比走子锚点、零残留动画
  await withPage(`layout=compact&files=${XQ_SERIES}&game=1&ply=40`, async (page) => {
    const m = await page.evaluate(() => {
      const r = (sel) => document.querySelector(sel)?.getBoundingClientRect();
      const eb = r('#eval-bar');
      const bd = r('#board-xq');
      const svg = document.querySelector('#board-xq svg');
      return {
        theme: document.documentElement.dataset.theme,
        woodImg: svg.querySelector('image.xq-wood-img')?.getAttribute('href') || '',
        filters: svg.querySelectorAll('filter').length,
        starMarks: [...svg.querySelectorAll('.xq-lines polyline')].map((p) => ({
          attr: p.getAttribute('fill'),
          computed: getComputedStyle(p).fill,
        })),
        pieces: svg.querySelectorAll('.xq-pieces > g.xq-piece').length,
        rings: svg.querySelectorAll('.xq-pieces > g.xq-piece .xq-ring').length,
        fromDot: !!svg.querySelector('.xq-from-dot'),
        toBrackets: svg.querySelectorAll('.xq-last-to').length,
        evalLeft: eb.left, evalW: eb.width, evalH: eb.height,
        bdLeft: bd.left, bdW: bd.width, bdH: bd.height,
        totalH: r('#strip').height + r('#bar-top').height + r('#board-area').height + r('#bar-bottom').height,
        evalBadge: document.querySelector('.eval-readout')?.textContent || '',
        evalCls: document.querySelector('.eval-readout')?.className || '',
        overflowX: document.documentElement.scrollWidth > window.innerWidth,
        anims: document.getAnimations().length,
      };
    });
    assert.equal(m.theme, 'broadcast');
    assert.ok(m.woodImg.includes('xq-wood-board.webp'), m.woodImg);
    assert.equal(m.filters, 0);
    assert.equal(m.starMarks.length, 48);
    assert.equal(m.starMarks.every((s) => s.attr === 'none' && s.computed === 'none'), true, `星位折线 fill 必须为 none: ${JSON.stringify(m.starMarks.filter((s) => s.attr !== 'none' || s.computed !== 'none').slice(0, 3))}`);
    assert.ok(m.pieces > 10 && m.rings === m.pieces);
    assert.equal(m.fromDot, true);
    assert.equal(m.toBrackets, 4);
    assert.ok(Math.abs(m.evalW - 12) <= 0.5);
    assert.ok(m.evalH >= 550 && m.evalH <= 572);
    assert.ok(Math.abs(m.bdW - 482) <= 1.5, `boardW=${m.bdW}`);
    assert.ok(Math.abs(m.bdH - 572) <= 1, `boardH=${m.bdH}`);
    assert.ok(Math.abs((m.bdLeft - (m.evalLeft + m.evalW)) - 8) <= 1);
    assert.equal(m.totalH, 720);
    assert.equal(m.evalBadge, '+3.1');
    assert.equal(m.evalBadge.includes('%'), false);
    assert.ok(m.evalCls.includes('adv-red'));
    assert.equal(m.overflowX, false);
    assert.equal(m.anims, 0);
  });

  // 1b) 14 字预烘焙居中 SVG <path> 真实光栅化墨迹居中回归 + 正宗双浅木棋子配色校验：
  // 断言中象 SVG 内零 <text> 元素（全部 36 字由霞鹜文楷 TC v1.530 预烘焙 <path> 渲染）；
  // 在 new / classic 双模式下实测全部 14 字（含 炮、兵）真实墨迹上下留白对称度严格满足 |topGap - botGap| / pieceDiameter < 0.04，
  // 且禁用/覆盖页面所有中文字体后渲染结果 100% 像素级一致；同时断言新版红黑双方均为浅木底 + 红/黑墨字区分。
  const ALL_14 = [...'帥仕相傌俥炮兵將士象馬車砲卒'];
  const measureRealInk14 = async (page) => {
    const info = await page.evaluate(() => {
      const svg = document.querySelector('#board-xq svg');
      const bd = svg.getBoundingClientRect();
      const pieces = [...svg.querySelectorAll('.xq-piece')].map((p) => {
        const f = p.querySelector('.xq-face');
        const g = p.querySelector('.xq-glyph');
        const fr = f.getBoundingClientRect();
        return {
          ch: p.dataset.glyph || '',
          glyphTag: g.tagName.toLowerCase(),
          glyphData: g.dataset.glyph || '',
          pathLen: (g.getAttribute('d') || '').length,
          transform: g.getAttribute('transform') || '',
          fx: fr.left - bd.left,
          fy: fr.top - bd.top,
          fw: fr.width,
          fh: fr.height,
        };
      });
      const rivers = [...svg.querySelectorAll('.xq-river')].map((n) => ({
        tag: n.tagName.toLowerCase(),
        ch: n.dataset.glyph || '',
        dLen: (n.getAttribute('d') || '').length,
      }));
      const files = [...svg.querySelectorAll('.xq-file')].map((n) => ({
        tag: n.tagName.toLowerCase(),
        ch: n.dataset.glyph || '',
        dLen: (n.getAttribute('d') || '').length,
      }));
      const stopColor = (id) => svg.querySelector(`#${id} stop`)?.getAttribute('stop-color') || '';
      const redGlyph = svg.querySelector('.xq-piece.red .xq-glyph');
      const blkGlyph = svg.querySelector('.xq-piece.black .xq-glyph');
      return {
        bdW: bd.width,
        bdH: bd.height,
        textCount: svg.querySelectorAll('text').length,
        pieces,
        rivers,
        files,
        redFaceStop0: stopColor('xq-face-red'),
        blkFaceStop0: stopColor('xq-face-black'),
        redInk: redGlyph ? getComputedStyle(redGlyph).fill : '',
        blkInk: blkGlyph ? getComputedStyle(blkGlyph).fill : '',
      };
    });
    const styleEl = await page.addStyleTag({
      content: `
        #board-xq, #board-xq svg { background: #808080 !important; }
        #board-xq svg * { visibility: hidden !important; }
        #board-xq svg .xq-face { visibility: visible !important; fill: #ffffff !important; stroke: none !important; opacity: 1 !important; }
        #board-xq svg .xq-glyph { visibility: visible !important; fill: #000000 !important; color: #000000 !important; opacity: 1 !important; }
      `,
    });
    let pngB64;
    try {
      pngB64 = (await page.locator('#board-xq svg').screenshot()).toString('base64');
    } finally {
      await styleEl.evaluate((n) => n.remove());
    }
    const glyphs = await page.evaluate(async ({ b64, info: meta }) => {
      const img = new Image();
      img.src = `data:image/png;base64,${b64}`;
      await img.decode();
      const c = document.createElement('canvas');
      c.width = img.width;
      c.height = img.height;
      const ctx = c.getContext('2d');
      ctx.drawImage(img, 0, 0);
      const data = ctx.getImageData(0, 0, c.width, c.height).data;
      const sx = img.width / meta.bdW;
      const sy = img.height / meta.bdH;
      const seen = {};
      for (const p of meta.pieces) {
        const x0 = Math.max(0, Math.floor((p.fx - 2) * sx));
        const x1 = Math.min(c.width - 1, Math.ceil((p.fx + p.fw + 2) * sx));
        const y0 = Math.max(0, Math.floor((p.fy - 2) * sy));
        const y1 = Math.min(c.height - 1, Math.ceil((p.fy + p.fh + 2) * sy));
        let fMinX = x1, fMaxX = x0, fMinY = y1, fMaxY = y0;
        for (let y = y0; y <= y1; y++) {
          const row = y * c.width * 4;
          for (let x = x0; x <= x1; x++) {
            if (data[row + x * 4] > 200) {
              if (x < fMinX) fMinX = x;
              if (x > fMaxX) fMaxX = x;
              if (y < fMinY) fMinY = y;
              if (y > fMaxY) fMaxY = y;
            }
          }
        }
        const fCx = (fMinX + fMaxX + 1) / 2;
        const fCy = (fMinY + fMaxY + 1) / 2;
        const fR = Math.min(fMaxX - fMinX + 1, fMaxY - fMinY + 1) / 2 - 2;
        const fR2 = fR > 0 ? fR * fR : 0;
        let gMinY = y1, gMaxY = y0, inkPx = 0;
        for (let y = Math.max(y0, fMinY); y <= Math.min(y1, fMaxY); y++) {
          const row = y * c.width * 4;
          const ddy = y + 0.5 - fCy;
          for (let x = Math.max(x0, fMinX); x <= Math.min(x1, fMaxX); x++) {
            const ddx = x + 0.5 - fCx;
            if (ddx * ddx + ddy * ddy > fR2) continue;
            if (data[row + x * 4] < 80) {
              if (y < gMinY) gMinY = y;
              if (y > gMaxY) gMaxY = y;
              inkPx++;
            }
          }
        }
        const diam = fMaxY - fMinY + 1;
        const topGap = gMinY - fMinY;
        const botGap = fMaxY - gMaxY;
        const vAsym = diam > 0 ? Math.abs(topGap - botGap) / diam : 1;
        if (!seen[p.ch] || vAsym > seen[p.ch].vAsym) {
          seen[p.ch] = {
            glyphTag: p.glyphTag,
            glyphData: p.glyphData,
            pathLen: p.pathLen,
            transform: p.transform,
            diam,
            topGap,
            botGap,
            inkPx,
            vAsym,
          };
        }
      }
      return seen;
    }, { b64: pngB64, info });
    return { ...info, glyphs, pngB64 };
  };

  const parseRgb = (s) => {
    const m = /^rgb\(\s*(\d+),\s*(\d+),\s*(\d+)\s*\)$/i.exec(s || '');
    return m ? [+m[1], +m[2], +m[3]] : null;
  };
  const hexRgb = (h) => {
    const m = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(h || '');
    return m ? [parseInt(m[1], 16), parseInt(m[2], 16), parseInt(m[3], 16)] : null;
  };

  const assertInk14 = (m, label, { checkPalette = false } = {}) => {
    assert.equal(m.textCount, 0, `${label}: 中象棋盘 SVG 内禁止出现 <text> 元素`);
    assert.equal(m.rivers.length, 4, `${label}: 应有 4 个河界 <path>`);
    assert.equal(m.rivers.every((r) => r.tag === 'path' && r.dLen > 50), true, `${label}: 河界字必须为预烘焙 <path>`);
    assert.equal(m.files.length, 18, `${label}: 应有 18 个路数 <path>`);
    assert.equal(m.files.every((f) => f.tag === 'path' && f.dLen > 30), true, `${label}: 路数字必须为预烘焙 <path>`);
    assert.equal(Object.keys(m.glyphs).length, 14, `${label}: 应覆盖全部 14 字`);
    for (const ch of ALL_14) {
      const item = m.glyphs[ch];
      assert.ok(item, `${label}: 缺少棋子字 ${ch}`);
      assert.equal(item.glyphTag, 'path', `${label} ${ch}: 棋子字必须为 <path>`);
      assert.equal(item.glyphData, ch, `${label} ${ch}: data-glyph 须与字形一致`);
      assert.ok(item.pathLen > 50, `${label} ${ch}: SVG path d 过短`);
      assert.match(item.transform, /scale\(0\.005[46]\)/, `${label} ${ch}: 缩放变换异常 ${item.transform}`);
      assert.ok(item.diam >= 40 && item.inkPx > 100 && item.topGap > 5 && item.botGap > 5, `${label} ${ch}: 像素扫描异常 diam=${item.diam}, inkPx=${item.inkPx}, top=${item.topGap}, bot=${item.botGap}`);
      assert.ok(item.vAsym < 0.04, `${label} ${ch}: 真实墨迹 |topGap(${item.topGap})-botGap(${item.botGap})|/D(${item.diam}) = ${(item.vAsym * 100).toFixed(2)}% >= 4%`);
    }
    if (checkPalette) {
      // 新版正宗双浅木棋子：红/黑顶面主色均为高明度浅木（绝非反主流深黑底），字色为朱砂红与浓墨黑
      const rFace = hexRgb(m.redFaceStop0);
      const bFace = hexRgb(m.blkFaceStop0);
      assert.ok(rFace && rFace[0] >= 235 && rFace[1] >= 225 && rFace[2] >= 205, `${label}: 红子顶面应为浅象牙木，实测 ${m.redFaceStop0}`);
      assert.ok(bFace && bFace[0] >= 230 && bFace[1] >= 215 && bFace[2] >= 190, `${label}: 黑子顶面应为浅暖木底（非深黑底），实测 ${m.blkFaceStop0}`);
      const rInk = parseRgb(m.redInk);
      const bInk = parseRgb(m.blkInk);
      assert.ok(rInk && rInk[0] >= 145 && rInk[1] <= 55 && rInk[2] <= 50, `${label}: 红子字色应为朱砂红，实测 ${m.redInk}`);
      assert.ok(bInk && bInk[0] <= 45 && bInk[1] <= 45 && bInk[2] <= 45, `${label}: 黑子字色应为浓墨黑，实测 ${m.blkInk}`);
    }
  };

  let defaultNewSnap = null;
  let defaultBoardPng = null;
  await withPage(`layout=compact&files=${XQ_SERIES}&game=1&ply=0`, async (page) => {
    defaultBoardPng = await page.locator('#board-xq svg').screenshot();
    defaultNewSnap = await measureRealInk14(page);
    assertInk14(defaultNewSnap, 'default-new', { checkPalette: true });
    await page.evaluate(() => window.viewer.setXqStyle('classic'));
    assertInk14(await measureRealInk14(page), 'default-classic');
  });

  // 覆盖禁用棋盘内所有字体（强制回退不存在字体/monospace），验证预烘焙矢量 SVG 全彩棋盘 100% 像素级一致
  await withPage(`layout=compact&files=${XQ_SERIES}&game=1&ply=0`, async (page) => {
    const noCjkBoardPng = await page.locator('#board-xq svg').screenshot();
    const noCjkFontSnap = await measureRealInk14(page);
    assertInk14(noCjkFontSnap, 'no-cjk-font-new', { checkPalette: true });
    assert.equal(noCjkBoardPng.equals(defaultBoardPng), true, '覆盖棋盘字体后，中象预烘焙矢量全彩棋盘应 100% 像素级一致');
    assert.equal(noCjkFontSnap.pngB64, defaultNewSnap.pngB64, '覆盖棋盘字体后，中象预烘焙矢量墨迹遮罩应 100% 像素级一致');
  }, {
    beforeGoto: async (page) => {
      await page.addInitScript(() => {
        const inject = () => {
          const st = document.createElement('style');
          st.textContent = '#board-xq, #board-xq * { font-family: "NonExistentXiangqiFont", monospace !important; }';
          (document.head || document.documentElement).appendChild(st);
        };
        if (document.documentElement) inject();
        document.addEventListener('DOMContentLoaded', inject);
      });
    },
  });

  // 2) compact 将死终局：被将死「將」不压灰（沿用 #xq-face-black）+ 朱砂亮环 + 卡片零遮挡避让 + [将死] 标签 + 无 intro
  await withPage(`layout=compact&files=${XQ_SERIES}&game=1&ply=end`, async (page) => {
    const mate = await page.evaluate(() => {
      const svg = document.querySelector('#board-xq svg');
      const deadKing = svg.querySelector('.xq-piece.mated');
      const faceFill = deadKing?.querySelector('.xq-face')?.getAttribute('fill') || '';
      const bn = document.getElementById('banner').getBoundingClientRect();
      const kingRect = deadKing.getBoundingClientRect();
      const overlapKing = !(bn.bottom < kingRect.top || bn.top > kingRect.bottom || bn.right < kingRect.left || bn.left > kingRect.right);
      return {
        faceFill,
        checkRing: !!svg.querySelector('.xq-check-ring.mated'),
        checkHalo: !!svg.querySelector('.xq-check-halo'),
        tag: document.querySelector('#bar-bottom .move .tag')?.textContent,
        tagMate: document.querySelector('#bar-bottom .move .tag')?.classList.contains('tag-mate'),
        evalBadge: document.querySelector('#bar-bottom .eval-readout')?.textContent,
        overlapKing,
      };
    });
    assert.equal(mate.faceFill, 'url(#xq-face-black)');
    assert.equal(mate.checkRing, true);
    assert.equal(mate.checkHalo, true);
    assert.equal(mate.tag, '将死');
    assert.equal(mate.tagMate, true);
    assert.equal(mate.evalBadge, '1-0');
    assert.equal(mate.overlapKing, false);
  });

  // 3) 中国象棋绝不触发西洋棋 3D intro（即使显式 rec=1 或 intro=1）
  await withPage(`rec=1&intro=1&files=${XQ_SERIES}`, async (page) => {
    const first = await page.evaluate(() => window.viewer.next());
    assert.equal(first.kind, 'move');
    assert.equal(await page.evaluate(() => document.getElementById('stage').classList.contains('intro')), false);
  });

  // 4) 纯中国象棋系列总比分页：使用 xq-stage-summary.webp，3:1，零裁切
  await withPage(`layout=compact&files=${XQ_SERIES}&summary=1`, async (page) => {
    const s = await page.evaluate(() => {
      const el = document.getElementById('summary');
      return {
        isXqSum: el.classList.contains('summary-xq'),
        bgImg: getComputedStyle(el).backgroundImage,
        scores: [...el.querySelectorAll('.bc-sum-num')].map((n) => n.textContent),
        scrollH: el.scrollHeight,
        clientH: el.clientHeight,
        overflowX: document.documentElement.scrollWidth > window.innerWidth,
      };
    });
    assert.equal(s.isXqSum, true);
    assert.ok(s.bgImg.includes('xq-stage-summary.webp'), s.bgImg);
    assert.deepEqual(s.scores, ['3', '1']);
    assert.ok(s.scrollH <= s.clientH + 1);
    assert.equal(s.overflowX, false);
  });

  // 5) 桌面 1440×900：中象隐藏国象专属 #s-pieces、显示专属 #s-xqstyle（「新版 | 旧版」）、#s-head 最多两行不挤成 3 行、#s-game 不坍缩、#s-moves 当前步 100% 完整落在可视区内；
  // 实时点击切换「旧版 / 新版」、?xqstyle= 与 localStorage('agi-chess.xqStyle') 持久化及英文「2.5D | Classic」回归；
  // 窄侧栏（如 960×800，侧栏宽约 300px）允许 #s-head 自动折行且 #s-game 保持 ≥ 112px 可读宽度
  await withPage(`layout=wide&files=${XQ_SERIES}&game=1&ply=40`, async (page) => {
    const d = await page.evaluate(() => {
      const head = document.getElementById('s-head').getBoundingClientRect();
      const sel = document.getElementById('s-game').getBoundingClientRect();
      const box = document.getElementById('s-moves');
      const cur = box.querySelector('.cur');
      const br = box.getBoundingClientRect();
      const cr = cur.getBoundingClientRect();
      const visTop = br.top + box.clientTop;
      const visBot = visTop + box.clientHeight;
      return {
        hasPiecesToggle: !!document.getElementById('s-pieces'),
        hasXqToggle: !!document.getElementById('s-xqstyle'),
        xqLabels: [...document.querySelectorAll('#s-xqstyle button.xqstyle-opt')].map((b) => b.textContent),
        xqActive: document.querySelector('#s-xqstyle button.xqstyle-opt.active')?.dataset.xqstyle,
        svgStyle: document.querySelector('#board-xq svg')?.dataset.xqStyle,
        headH: head.height,
        selW: sel.width,
        curPly: Number(cur.dataset.ply),
        curFullyVisible: cr.top >= visTop - 0.5 && cr.bottom <= visBot + 0.5,
        overflowX: document.documentElement.scrollWidth > window.innerWidth,
      };
    });
    assert.equal(d.hasPiecesToggle, false);
    assert.equal(d.hasXqToggle, true);
    assert.deepEqual(d.xqLabels, ['新版', '旧版']);
    assert.equal(d.xqActive, 'new');
    assert.equal(d.svgStyle, 'new');
    assert.ok(d.headH <= 76, `桌面多盘中象 #s-head 不应挤成 3 行：实测 ${d.headH}px`);
    assert.ok(d.selW >= 112, `桌面 1440×900 切局下拉框过窄：${d.selW}px`);
    assert.equal(d.curPly, 40);
    assert.equal(d.curFullyVisible, true);
    assert.equal(d.overflowX, false);

    // 点击切到「旧版」：零刷新瞬间切换棋盘与棋子，保持步数/暗场外壳/Eval Bar 不变，并写 URL ?xqstyle=classic 与 localStorage
    await page.click('#s-xqstyle button[data-xqstyle="classic"]');
    await page.waitForFunction(() => document.querySelector('#board-xq svg')?.dataset.xqStyle === 'classic', null, { timeout: 3000 });
    const afterClassic = await page.evaluate(() => ({
      active: document.querySelector('#s-xqstyle button.xqstyle-opt.active')?.dataset.xqstyle,
      svgClassic: document.querySelector('#board-xq svg')?.classList.contains('xq-classic'),
      woodDisplay: getComputedStyle(document.querySelector('#board-xq image.xq-wood-img')).display,
      faceFill: document.querySelector('#board-xq .xq-piece.red .xq-face')?.getAttribute('fill') || '',
      classicBrackets: document.querySelectorAll('#board-xq .xq-last-classic').length,
      curPly: Number(document.querySelector('#s-moves .cur')?.dataset.ply),
      broadcastOn: document.documentElement.classList.contains('theme-broadcast'),
      evalVisible: !document.getElementById('eval-bar').hidden,
      urlXqStyle: new URL(location.href).searchParams.get('xqstyle'),
      langHref: document.querySelector('#s-head a.lang-switch')?.getAttribute('href') || '',
      saved: localStorage.getItem('agi-chess.xqStyle'),
    }));
    assert.equal(afterClassic.active, 'classic');
    assert.equal(afterClassic.svgClassic, true);
    assert.equal(afterClassic.woodDisplay, 'none');
    assert.equal(afterClassic.faceFill, 'url(#xq-classic-face-red)');
    assert.equal(afterClassic.classicBrackets, 8);
    assert.equal(afterClassic.curPly, 40);
    assert.equal(afterClassic.broadcastOn, true);
    assert.equal(afterClassic.evalVisible, true);
    assert.equal(afterClassic.urlXqStyle, 'classic');
    assert.ok(afterClassic.langHref.includes('xqstyle=classic'), afterClassic.langHref);
    assert.equal(afterClassic.saved, 'classic');

    // 同域无 ?xqstyle= 重新打开应从 localStorage 记忆恢复「旧版」；显式 ?xqstyle=new 覆盖 localStorage
    const base = new URL(page.url());
    await page.goto(`${base.origin}/viewer/?layout=wide&files=${XQ_SERIES}&game=1&ply=40`);
    await page.evaluate(() => window.viewer.ready);
    assert.equal(await page.evaluate(() => document.querySelector('#board-xq svg')?.dataset.xqStyle), 'classic');

    await page.goto(`${base.origin}/viewer/?layout=wide&xqstyle=new&files=${XQ_SERIES}&game=1&ply=40`);
    await page.evaluate(() => window.viewer.ready);
    assert.equal(await page.evaluate(() => document.querySelector('#board-xq svg')?.dataset.xqStyle), 'new');

    // 点回「新版」：更新 localStorage 为 new 并从 URL 省略冗余 xqstyle=
    await page.click('#s-xqstyle button[data-xqstyle="new"]');
    await page.waitForFunction(() => localStorage.getItem('agi-chess.xqStyle') === 'new', null, { timeout: 3000 });
    const backNew = await page.evaluate(() => ({
      active: document.querySelector('#s-xqstyle button.xqstyle-opt.active')?.dataset.xqstyle,
      svgStyle: document.querySelector('#board-xq svg')?.dataset.xqStyle,
      woodDisplay: getComputedStyle(document.querySelector('#board-xq image.xq-wood-img')).display,
      faceFill: document.querySelector('#board-xq .xq-piece.red .xq-face')?.getAttribute('fill') || '',
      urlXqStyle: new URL(location.href).searchParams.get('xqstyle'),
      saved: localStorage.getItem('agi-chess.xqStyle'),
    }));
    assert.equal(backNew.active, 'new');
    assert.equal(backNew.svgStyle, 'new');
    assert.notEqual(backNew.woodDisplay, 'none');
    assert.equal(backNew.faceFill, 'url(#xq-face-red)');
    assert.equal(backNew.urlXqStyle, null);
    assert.equal(backNew.saved, 'new');
  }, { viewport: { width: 1440, height: 900 } });

  // 5a) 英文桌面宽版中象：#s-xqstyle 标签为 ['2.5D', 'Classic'] 且全页零 CJK；单盘中象 #s-head 单行不折行
  await withPage(`layout=wide&lang=en&xqstyle=classic&files=/runs/carbon-vs-agy-opus-high-xq-20261114-1/game.pgn&ply=40`, async (page) => {
    const enXq = await page.evaluate(() => ({
      hasPiecesToggle: !!document.getElementById('s-pieces'),
      labels: [...document.querySelectorAll('#s-xqstyle button.xqstyle-opt')].map((b) => b.textContent),
      active: document.querySelector('#s-xqstyle button.xqstyle-opt.active')?.dataset.xqstyle,
      svgStyle: document.querySelector('#board-xq svg')?.dataset.xqStyle,
      headH: document.getElementById('s-head').getBoundingClientRect().height,
    }));
    assert.equal(enXq.hasPiecesToggle, false);
    assert.deepEqual(enXq.labels, ['2.5D', 'Classic']);
    assert.equal(enXq.active, 'classic');
    assert.equal(enXq.svgStyle, 'classic');
    assert.ok(enXq.headH <= 42, `单盘中象 #s-head 应保持单行：实测 ${enXq.headH}px`);
    const cjk = (await visibleTexts(page)).filter((t) => hasCjk(t));
    assert.deepEqual(cjk, []);
  }, { viewport: { width: 1440, height: 900 } });

  await withPage(`layout=wide&files=${XQ_SERIES}&game=1&ply=40`, async (page) => {
    const narrow = await page.evaluate(() => ({
      isWide: document.getElementById('stage').classList.contains('wide'),
      sideW: document.getElementById('side').getBoundingClientRect().width,
      selW: document.getElementById('s-game').getBoundingClientRect().width,
      overflowX: document.documentElement.scrollWidth > window.innerWidth,
    }));
    assert.equal(narrow.isWide, true);
    assert.ok(narrow.sideW <= 340, `预期窄侧栏，实测 sideW=${narrow.sideW}`);
    assert.ok(narrow.selW >= 112, `窄侧栏切局下拉框坍缩：${narrow.selW}px`);
    assert.equal(narrow.overflowX, false);
  }, { viewport: { width: 960, height: 800 } });

  // 5b) 矮窗口 1280×568 终局避让实测回归（G4：黑将在 f7、绝杀红马在 g5）：终局横幅与被将死黑将、绝杀马包围盒均零重叠，且 resize 后同步重算
  await withPage(`files=/runs/carbon-vs-agy-opus-high-xq-20261114-4/game.pgn&ply=end`, async (page) => {
    const checkNoOverlap = () => page.evaluate(() => {
      const bn = document.getElementById('banner').getBoundingClientRect();
      const bd = document.getElementById('board-xq').getBoundingClientRect();
      const king = document.querySelector('#board-xq .xq-piece.mated')?.getBoundingClientRect();
      const matePiece = document.querySelector('#board-xq .xq-piece[data-square="g5"]')?.getBoundingClientRect();
      const overlaps = (a, b) => !(a.bottom <= b.top || a.top >= b.bottom || a.right <= b.left || a.left >= b.right);
      return {
        bn: { top: bn.top, bottom: bn.bottom, height: bn.height },
        bd: { top: bd.top, bottom: bd.bottom, height: bd.height },
        kingOk: !!king,
        matePieceOk: !!matePiece,
        overlapKing: king ? overlaps(bn, king) : true,
        overlapMatePiece: matePiece ? overlaps(bn, matePiece) : true,
        insideBoard: bn.top >= bd.top - 1 && bn.bottom <= bd.bottom + 1,
      };
    });
    const rShort = await checkNoOverlap();
    assert.equal(rShort.kingOk, true);
    assert.equal(rShort.matePieceOk, true);
    assert.equal(rShort.overlapKing, false, `1280×568 横幅遮挡被将死黑将: ${JSON.stringify(rShort)}`);
    assert.equal(rShort.overlapMatePiece, false, `1280×568 横幅遮挡 g5 绝杀马: ${JSON.stringify(rShort)}`);
    assert.equal(rShort.insideBoard, true, `1280×568 横幅越出棋盘: ${JSON.stringify(rShort)}`);

    // 从标准桌面拉矮回 1280×568，验证 resize 触发重新选位后依然零重叠
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.evaluate(() => new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(ok))));
    await page.setViewportSize({ width: 1280, height: 568 });
    await page.evaluate(() => new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(ok))));
    const rAfterResize = await checkNoOverlap();
    assert.equal(rAfterResize.overlapKing, false);
    assert.equal(rAfterResize.overlapMatePiece, false);
    assert.equal(rAfterResize.insideBoard, true);
  }, { viewport: { width: 1280, height: 568 } });

  // 5c) 装饰性氛围背景图（xq-stage-summary / stage-summary / stage-intro）404 降级回归：绝不阻断棋谱初始化与总结页可读性
  const blockBackdrop = async (page) => {
    await page.route('**/{xq-stage-summary,stage-summary,stage-intro}.webp*', (route) => route.fulfill({ status: 404, body: 'not found' }));
  };
  await withPage(`layout=compact&files=${XQ_SERIES}&summary=1`, async (page) => {
    const ok = await page.evaluate(() => ({
      err: document.body.dataset.error || null,
      isErr: document.getElementById('stage').classList.contains('error'),
      scores: [...document.querySelectorAll('#summary .bc-sum-num')].map((n) => n.textContent),
    }));
    assert.equal(ok.err, null);
    assert.equal(ok.isErr, false);
    assert.deepEqual(ok.scores, ['3', '1']);
  }, { beforeGoto: blockBackdrop });
  await withPage(`layout=compact&intro=1&files=${REAL_SERIES}`, async (page) => {
    const ok = await page.evaluate(() => ({
      err: document.body.dataset.error || null,
      isErr: document.getElementById('stage').classList.contains('error'),
      introVisible: !document.getElementById('intro').hidden,
    }));
    assert.equal(ok.err, null);
    assert.equal(ok.isErr, false);
    assert.equal(ok.introVisible, true);
  }, { beforeGoto: blockBackdrop });

  // 6) 手机 390×844 与英文 WXF 模式（无楚河汉界、零 CJK）
  await withPage(`files=${XQ_SERIES}&game=1&ply=40`, async (page) => {
    const mob = await page.evaluate(() => ({
      isMobile: document.getElementById('stage').classList.contains('mobile'),
      evalHidden: document.getElementById('eval-bar').hidden,
      bdW: document.getElementById('board-xq').getBoundingClientRect().width,
      overflowX: document.documentElement.scrollWidth > window.innerWidth,
    }));
    assert.equal(mob.isMobile, true);
    assert.equal(mob.evalHidden, true);
    assert.ok(mob.bdW >= 360);
    assert.equal(mob.overflowX, false);
  }, { viewport: { width: 390, height: 844 }, isMobile: true });

  await withPage(`layout=compact&lang=en&files=${XQ_SERIES}&game=1&ply=40`, async (page) => {
    const en = await page.evaluate(() => ({
      rivers: document.querySelectorAll('.xq-river').length,
      topMv: document.querySelector('#bar-top .mv')?.textContent,
      botMv: document.querySelector('#bar-bottom .mv')?.textContent,
    }));
    assert.equal(en.rivers, 0);
    assert.equal(en.topMv, '20. R7+1');
    assert.equal(en.botMv, '20. H6+4');
    const cjk = (await visibleTexts(page)).filter((t) => hasCjk(t));
    assert.deepEqual(cjk, []);
  });
});

test('宽版改窗口高度保标记、双皮肤分段切换（?pieces=modern|sculpted）及首页保参', { skip }, async () => {
  // 1) 桌面宽版停在将死步，默认现代皮肤，改变窗口高度后起点锚点、终点角框、将军光仍在场，且终局横幅水平中心同步对齐棋盘中心（误差 ≤ 2px）
  await withPage(`files=${REAL_SERIES}&game=3&ply=end`, async (page) => {
    const before = await page.evaluate(() => {
      const bd = document.getElementById('board-chess').getBoundingClientRect();
      const bn = document.getElementById('banner').getBoundingClientRect();
      const opts = [...document.querySelectorAll('#s-pieces button.pieces-opt')];
      return {
        from: !!document.querySelector('#board-chess .bc-from-anchor'),
        dest: !!document.querySelector('#board-chess .bc-dest-corners'),
        check: !!document.querySelector('#board-chess .bc-check-ring'),
        hasXqStyleToggle: !!document.getElementById('s-xqstyle'),
        optLabels: opts.map((b) => b.textContent),
        activeOpt: document.querySelector('#s-pieces button.pieces-opt.active')?.dataset.pieces,
        spritePieces: document.getElementById('cm-chessboard-sprite')?.dataset.pieces,
        bdW: bd.width,
        bannerDrift: Math.abs((bn.left + bn.width / 2) - (bd.left + bd.width / 2)),
        barScoreColor: getComputedStyle(document.querySelector('#bar-bottom .score')).color,
        barNameColor: getComputedStyle(document.querySelector('#bar-bottom .name')).color,
      };
    });
    assert.equal(before.from, true);
    assert.equal(before.dest, true);
    assert.equal(before.check, true);
    assert.equal(before.hasXqStyleToggle, false);
    assert.deepEqual(before.optLabels, ['现代', '雕塑']);
    assert.equal(before.activeOpt, 'modern');
    assert.equal(before.spritePieces, 'modern');
    assert.ok(before.bannerDrift <= 2, `resize 前横幅中心漂移 ${before.bannerDrift}px > 2px`);
    // 柔光暗场：不允许刺眼纯白 rgb(255, 255, 255)
    assert.notEqual(before.barScoreColor, 'rgb(255, 255, 255)');
    assert.notEqual(before.barNameColor, 'rgb(255, 255, 255)');

    await page.setViewportSize({ width: 1280, height: 640 });
    await page.evaluate(() => new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(ok))));
    const afterResize = await page.evaluate(() => {
      const bd = document.getElementById('board-chess').getBoundingClientRect();
      const bn = document.getElementById('banner').getBoundingClientRect();
      return {
        from: !!document.querySelector('#board-chess .bc-from-anchor'),
        dest: !!document.querySelector('#board-chess .bc-dest-corners'),
        check: !!document.querySelector('#board-chess .bc-check-ring'),
        bdW: bd.width,
        bannerHidden: document.getElementById('banner').hidden,
        bannerDrift: Math.abs((bn.left + bn.width / 2) - (bd.left + bd.width / 2)),
      };
    });
    assert.equal(afterResize.from, true);
    assert.equal(afterResize.dest, true);
    assert.equal(afterResize.check, true);
    assert.equal(afterResize.bannerHidden, false);
    assert.ok(afterResize.bdW < before.bdW - 100, `期望棋盘变窄: ${before.bdW} -> ${afterResize.bdW}`);
    assert.ok(afterResize.bannerDrift <= 2, `resize 后横幅中心漂移 ${afterResize.bannerDrift}px > 2px`);

    // 2) 点击分段按钮切到 sculpted 保留 pieces=sculpted，切回默认 modern 时省略冗余 pieces= 参数
    await page.click('#s-pieces button[data-pieces="sculpted"]');
    await page.waitForFunction(() => document.getElementById('cm-chessboard-sprite')?.dataset.pieces === 'sculpted', null, { timeout: 3000 });
    const afterSculpted = await page.evaluate(() => ({
      active: document.querySelector('#s-pieces button.pieces-opt.active')?.dataset.pieces,
      segData: document.getElementById('s-pieces')?.dataset.pieces,
      spritePieces: document.getElementById('cm-chessboard-sprite')?.dataset.pieces,
      urlPieces: new URL(location.href).searchParams.get('pieces'),
      urlTheme: new URL(location.href).searchParams.get('theme'),
      langHref: document.querySelector('#s-head a.lang-switch')?.getAttribute('href'),
    }));
    assert.equal(afterSculpted.active, 'sculpted');
    assert.equal(afterSculpted.segData, 'sculpted');
    assert.equal(afterSculpted.spritePieces, 'sculpted');
    assert.equal(afterSculpted.urlPieces, 'sculpted');
    assert.equal(afterSculpted.urlTheme, null);
    assert.ok(afterSculpted.langHref.includes('pieces=sculpted'), afterSculpted.langHref);

    await page.click('#s-pieces button[data-pieces="modern"]');
    await page.waitForFunction(() => document.getElementById('cm-chessboard-sprite')?.dataset.pieces === 'modern', null, { timeout: 3000 });
    const backModern = await page.evaluate(() => ({
      active: document.querySelector('#s-pieces button.pieces-opt.active')?.dataset.pieces,
      segData: document.getElementById('s-pieces')?.dataset.pieces,
      spritePieces: document.getElementById('cm-chessboard-sprite')?.dataset.pieces,
      urlPieces: new URL(location.href).searchParams.get('pieces'),
      langHref: document.querySelector('#s-head a.lang-switch')?.getAttribute('href'),
    }));
    assert.equal(backModern.active, 'modern');
    assert.equal(backModern.segData, 'modern');
    assert.equal(backModern.spritePieces, 'modern');
    assert.equal(backModern.urlPieces, null);
    assert.equal(backModern.langHref.includes('pieces='), false, backModern.langHref);
  }, { viewport: { width: 1280, height: 800 } });

  // 2b) 快速连点竞态回归：首次切 Sculpted 延迟返回中途快速点回 Modern，最终分段高亮/URL/实际 Sprite 均严格为 Modern
  await withPage(`files=${REAL_SERIES}&game=1&ply=10`, async (page) => {
    const initialSvg = await page.evaluate(() => document.getElementById('cm-chessboard-sprite')?.innerHTML || '');
    const sculptedSvg = readFileSync(join(ROOT, 'viewer', 'vendor', 'broadcast-theme', 'pieces-staunton.svg'), 'utf8');
    let releaseSculpted;
    let sculptedSeen;
    const sculptedStarted = new Promise((ok) => { sculptedSeen = ok; });
    const sculptedGate = new Promise((ok) => { releaseSculpted = ok; });

    await page.route('**/pieces-staunton.svg', async (route) => {
      sculptedSeen();
      await sculptedGate;
      await route.fulfill({ status: 200, contentType: 'image/svg+xml', body: sculptedSvg });
    });

    await page.click('#s-pieces button[data-pieces="sculpted"]');
    await sculptedStarted;
    await page.click('#s-pieces button[data-pieces="modern"]');
    releaseSculpted();
    await page.evaluate(() => new Promise((ok) => setTimeout(() => requestAnimationFrame(() => requestAnimationFrame(ok)), 80)));

    const raceRes = await page.evaluate(() => ({
      active: document.querySelector('#s-pieces button.pieces-opt.active')?.dataset.pieces,
      segData: document.getElementById('s-pieces')?.dataset.pieces,
      urlPieces: new URL(location.href).searchParams.get('pieces'),
      spritePieces: document.getElementById('cm-chessboard-sprite')?.dataset.pieces,
      spriteHtml: document.getElementById('cm-chessboard-sprite')?.innerHTML || '',
    }));
    assert.equal(raceRes.active, 'modern');
    assert.equal(raceRes.segData, 'modern');
    assert.equal(raceRes.urlPieces, null);
    assert.equal(raceRes.spritePieces, 'modern');
    assert.equal(raceRes.spriteHtml, initialSvg);
  }, { viewport: { width: 1280, height: 800 } });

  // 2c) 加载失败与解码异常原子回滚回归：HTTP 500 或图片解码异常时绝不提前修改 Sprite DOM，按钮/URL/Sprite 保持 Modern；
  // 恢复网络后即使 Image.decode 异常，纯矢量皮肤切换仍不依赖胡桃木重解码并可正常切到 Sculpted
  await withPage(`files=${REAL_SERIES}&game=1&ply=10`, async (page) => {
    const initialSvg = await page.evaluate(() => document.getElementById('cm-chessboard-sprite')?.innerHTML || '');
    const failRoute = async (route) => {
      await route.fulfill({ status: 500, contentType: 'text/plain', body: 'boom' });
    };
    await page.route('**/pieces-staunton.svg', failRoute);

    await assert.rejects(() => page.evaluate(() => window.viewer.setPieces('sculpted')), /500/);
    const afterHttpFail = await page.evaluate(() => ({
      active: document.querySelector('#s-pieces button.pieces-opt.active')?.dataset.pieces,
      segData: document.getElementById('s-pieces')?.dataset.pieces,
      urlPieces: new URL(location.href).searchParams.get('pieces'),
      spritePieces: document.getElementById('cm-chessboard-sprite')?.dataset.pieces,
      spriteHtml: document.getElementById('cm-chessboard-sprite')?.innerHTML || '',
    }));
    assert.equal(afterHttpFail.active, 'modern');
    assert.equal(afterHttpFail.segData, 'modern');
    assert.equal(afterHttpFail.urlPieces, null);
    assert.equal(afterHttpFail.spritePieces, 'modern');
    assert.equal(afterHttpFail.spriteHtml, initialSvg);

    await page.unroute('**/pieces-staunton.svg', failRoute);

    // 模拟 HTTP 200 返回空 <svg></svg> 或缺失棋子 ID：setPieces() 必须拒绝提交，原 Sprite / 按钮 / URL 全部保持不变
    for (const [label, body] of [
      ['empty svg', '<svg></svg>'],
      ['missing piece ids', '<svg xmlns="http://www.w3.org/2000/svg"><g id="wk"/></svg>'],
    ]) {
      const badSvgRoute = async (route) => {
        await route.fulfill({ status: 200, contentType: 'image/svg+xml', body });
      };
      await page.route('**/pieces-staunton.svg', badSvgRoute);
      await assert.rejects(() => page.evaluate(() => window.viewer.setPieces('sculpted')), /合法的 SVG|缺少必选元素/, label);
      const afterBadSvg = await page.evaluate(() => ({
        active: document.querySelector('#s-pieces button.pieces-opt.active')?.dataset.pieces,
        segData: document.getElementById('s-pieces')?.dataset.pieces,
        urlPieces: new URL(location.href).searchParams.get('pieces'),
        spritePieces: document.getElementById('cm-chessboard-sprite')?.dataset.pieces,
        spriteHtml: document.getElementById('cm-chessboard-sprite')?.innerHTML || '',
      }));
      assert.equal(afterBadSvg.active, 'modern', label);
      assert.equal(afterBadSvg.segData, 'modern', label);
      assert.equal(afterBadSvg.urlPieces, null, label);
      assert.equal(afterBadSvg.spritePieces, 'modern', label);
      assert.equal(afterBadSvg.spriteHtml, initialSvg, label);
      await page.unroute('**/pieces-staunton.svg', badSvgRoute);
    }

    // 模拟 SVG 内嵌图片解码异常：200 返回（含齐全 12 枚棋子 ID）但 decode reject，Sprite DOM / 按钮 / URL 仍保持原皮肤一致
    const allPieceIdsMarkup = ['wk', 'wq', 'wr', 'wb', 'wn', 'wp', 'bk', 'bq', 'br', 'bb', 'bn', 'bp']
      .map((id) => `<g id="${id}"/>`)
      .join('');
    const decodeFailRoute = async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'image/svg+xml',
        body: `<svg xmlns="http://www.w3.org/2000/svg">${allPieceIdsMarkup}<image href="/viewer/vendor/broadcast-theme/walnut-board.webp"/></svg>`,
      });
    };
    await page.route('**/pieces-staunton.svg', decodeFailRoute);
    await page.evaluate(() => {
      window.__origDecode = Image.prototype.decode;
      Image.prototype.decode = () => Promise.reject(new DOMException('mock decode boom', 'EncodingError'));
    });

    await assert.rejects(() => page.evaluate(() => window.viewer.setPieces('sculpted')), /mock decode boom|EncodingError/);
    const afterDecodeFail = await page.evaluate(() => ({
      active: document.querySelector('#s-pieces button.pieces-opt.active')?.dataset.pieces,
      segData: document.getElementById('s-pieces')?.dataset.pieces,
      urlPieces: new URL(location.href).searchParams.get('pieces'),
      spritePieces: document.getElementById('cm-chessboard-sprite')?.dataset.pieces,
      spriteHtml: document.getElementById('cm-chessboard-sprite')?.innerHTML || '',
    }));
    assert.equal(afterDecodeFail.active, 'modern');
    assert.equal(afterDecodeFail.segData, 'modern');
    assert.equal(afterDecodeFail.urlPieces, null);
    assert.equal(afterDecodeFail.spritePieces, 'modern');
    assert.equal(afterDecodeFail.spriteHtml, initialSvg);

    // 切回真实纯矢量 pieces-staunton.svg（此时 Image.decode 仍抛错），验证切纯矢量不重解码胡桃木底图且可正常切换
    await page.unroute('**/pieces-staunton.svg', decodeFailRoute);
    await page.click('#s-pieces button[data-pieces="sculpted"]');
    await page.waitForFunction(() => document.getElementById('cm-chessboard-sprite')?.dataset.pieces === 'sculpted', null, { timeout: 3000 });
    const afterRecover = await page.evaluate(() => {
      Image.prototype.decode = window.__origDecode;
      return {
        active: document.querySelector('#s-pieces button.pieces-opt.active')?.dataset.pieces,
        segData: document.getElementById('s-pieces')?.dataset.pieces,
        urlPieces: new URL(location.href).searchParams.get('pieces'),
        spritePieces: document.getElementById('cm-chessboard-sprite')?.dataset.pieces,
      };
    });
    assert.equal(afterRecover.active, 'sculpted');
    assert.equal(afterRecover.segData, 'sculpted');
    assert.equal(afterRecover.urlPieces, 'sculpted');
    assert.equal(afterRecover.spritePieces, 'sculpted');
  }, { viewport: { width: 1280, height: 800 } });

  // 2d) 记忆皮肤首次加载失败自动回退 modern（不覆盖 localStorage、无 data-error、切语保留 files）；
  // 以及基础皮肤加载失败时不缓存半残棋盘对象，错误页切语保留 files 且后续拖入棋谱可正常恢复
  const singleChessFile = '/runs/neon-xhigh-vs-astra63-max-20261217-2/game.pgn';
  await withPage(`files=${singleChessFile}&ply=20`, async (page) => {
    const fb = await page.evaluate(() => ({
      err: document.body.dataset.error || null,
      isErr: document.getElementById('stage').classList.contains('error'),
      spritePieces: document.getElementById('cm-chessboard-sprite')?.dataset.pieces,
      active: document.querySelector('#s-pieces button.pieces-opt.active')?.dataset.pieces,
      saved: localStorage.getItem('agi-chess.piecesSkin'),
      langHref: document.querySelector('#s-head a.lang-switch')?.getAttribute('href') || '',
      piecesCount: document.querySelectorAll('#board-chess g.pieces > g[data-piece]').length,
    }));
    assert.equal(fb.err, null);
    assert.equal(fb.isErr, false);
    assert.equal(fb.spritePieces, 'modern');
    assert.equal(fb.active, 'modern');
    assert.equal(fb.saved, 'sculpted');
    assert.ok(fb.piecesCount > 0);
    assert.ok(fb.langHref.includes(`files=${singleChessFile}`), fb.langHref);
    assert.ok(fb.langHref.includes('pieces=modern'), fb.langHref);

    await Promise.all([page.waitForNavigation(), page.click('#s-head a.lang-switch')]);
    await page.evaluate(() => window.viewer.ready);
    const afterLang = await page.evaluate(() => ({
      lang: document.documentElement.lang,
      err: document.body.dataset.error || null,
      spritePieces: document.getElementById('cm-chessboard-sprite')?.dataset.pieces,
      active: document.querySelector('#s-pieces button.pieces-opt.active')?.dataset.pieces,
      urlFiles: new URL(location.href).searchParams.get('files'),
      urlPieces: new URL(location.href).searchParams.get('pieces'),
    }));
    assert.deepEqual(afterLang, {
      lang: 'en',
      err: null,
      spritePieces: 'modern',
      active: 'modern',
      urlFiles: singleChessFile,
      urlPieces: 'modern',
    });
  }, {
    viewport: { width: 1280, height: 800 },
    beforeGoto: async (page) => {
      await page.addInitScript(() => {
        localStorage.setItem('agi-chess.piecesSkin', 'sculpted');
      });
      await page.route('**/pieces-staunton.svg*', (route) => route.fulfill({ status: 500, contentType: 'text/plain', body: 'boom' }));
    },
  });

  {
    const errSrv = await serve(ROOT);
    const errCtx = await browser.newContext({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2 });
    const errPage = await errCtx.newPage();
    try {
      const failModern = (route) => route.fulfill({ status: 500, contentType: 'text/plain', body: 'boom' });
      await errPage.route('**/pieces-modern.svg*', failModern);
      await errPage.goto(`http://127.0.0.1:${errSrv.port}/viewer/?files=${singleChessFile}&ply=20`);
      const errInfo = await errPage.evaluate(async () => {
        let rejected = false;
        try { await window.viewer.ready; } catch { rejected = true; }
        return {
          rejected,
          err: document.body.dataset.error || null,
          isErr: document.getElementById('stage').classList.contains('error'),
          langHref: document.querySelector('#hint a.lang-switch')?.getAttribute('href') || '',
        };
      });
      assert.equal(errInfo.rejected, true);
      assert.ok(errInfo.err);
      assert.equal(errInfo.isErr, true);
      assert.ok(errInfo.langHref.includes(`files=${singleChessFile}`), errInfo.langHref);
      assert.ok(errInfo.langHref.includes('ply=20'), errInfo.langHref);
      assert.ok(errInfo.langHref.includes('lang=en'), errInfo.langHref);

      // 恢复网络后拖入棋谱：因失败时未把半残棋盘缓存进 boards.chess，可重新加载并正常渲染
      await errPage.unroute('**/pieces-modern.svg*', failModern);
      const samplePgn = readFileSync(join(ROOT, 'viewer', 'test', 'fixtures', 'chess-sample.pgn'), 'utf8');
      await errPage.evaluate((pgn) => {
        const dt = new DataTransfer();
        dt.items.add(new File([pgn], 'recover.pgn', { type: 'text/plain' }));
        document.dispatchEvent(new DragEvent('drop', { dataTransfer: dt, bubbles: true, cancelable: true }));
      }, samplePgn);
      await errPage.waitForFunction(
        () => !document.getElementById('stage').classList.contains('error')
          && !document.getElementById('stage').classList.contains('empty')
          && document.querySelectorAll('#board-chess g.pieces > g[data-piece]').length > 0,
        null,
        { timeout: 5000 },
      );
      assert.equal(await errPage.evaluate(() => document.body.dataset.error || null), null);
    } finally {
      await errCtx.close();
      await errSrv.close();
    }
  }

  // 3) 直接带 ?pieces=sculpted 打开（英文分段按钮文字）及已移出/非法 pieces 值（3d/unknown）回退 modern
  await withPage(`pieces=sculpted&lang=en&files=${REAL_SERIES}&game=1&ply=10`, async (page) => {
    const st = await page.evaluate(() => ({
      spritePieces: document.getElementById('cm-chessboard-sprite')?.dataset.pieces,
      labels: [...document.querySelectorAll('#s-pieces button.pieces-opt')].map((b) => b.textContent),
      active: document.querySelector('#s-pieces button.pieces-opt.active')?.dataset.pieces,
    }));
    assert.equal(st.spritePieces, 'sculpted');
    assert.deepEqual(st.labels, ['Modern', 'Sculpted']);
    assert.equal(st.active, 'sculpted');
  }, { viewport: { width: 1280, height: 800 } });

  for (const fallbackVal of ['3d', 'unknown']) {
    await withPage(`pieces=${fallbackVal}&files=${REAL_SERIES}&game=1&ply=10`, async (page) => {
      assert.equal(await page.evaluate(() => document.getElementById('cm-chessboard-sprite')?.dataset.pieces), 'modern', fallbackVal);
    }, { viewport: { width: 1280, height: 800 } });
  }

  // 4) 首页切语与精选入口保参：仅保留非默认 pieces=sculpted，永不输出多余 theme= 参数（即使遗留 ?theme=classic）
  await withPage(`eval=1&intro=0&pieces=sculpted`, async (page) => {
    const links = await page.evaluate(() => ({
      langHref: document.querySelector('#hint a.lang-switch')?.getAttribute('href'),
      sampleHref: document.querySelector('#hint .h-link')?.getAttribute('href'),
    }));
    for (const k of ['eval=1', 'intro=0', 'pieces=sculpted']) {
      assert.ok(links.langHref.includes(k), `langHref 缺 ${k}: ${links.langHref}`);
      assert.ok(links.sampleHref.includes(k), `sampleHref 缺 ${k}: ${links.sampleHref}`);
    }
    assert.equal(links.langHref.includes('theme='), false, `不应带 theme=: ${links.langHref}`);
    assert.equal(links.sampleHref.includes('theme='), false, `不应带 theme=: ${links.sampleHref}`);
    assert.ok(links.langHref.includes('lang=en'), links.langHref);
  }, { viewport: { width: 1280, height: 800 } });

  await withPage(`theme=classic&pieces=modern`, async (page) => {
    const links = await page.evaluate(() => ({
      langHref: document.querySelector('#hint a.lang-switch')?.getAttribute('href'),
      sampleHref: document.querySelector('#hint .h-link')?.getAttribute('href'),
    }));
    assert.equal(links.langHref.includes('theme='), false, links.langHref);
    assert.equal(links.sampleHref.includes('theme='), false, links.sampleHref);
    assert.equal(links.langHref.includes('pieces='), false, links.langHref);
    assert.equal(links.sampleHref.includes('pieces='), false, links.sampleHref);
  }, { viewport: { width: 1280, height: 800 } });
});

test('跨页防跳旧版、国象/中象双皮肤独立 localStorage 记忆与历史 ?theme=classic&pieces=3d 安全归一化', { skip }, async () => {
  const server = await serve(ROOT);
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  const errors = [];
  const failedReqs = [];
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') errors.push(`console.error: ${m.text()}`); });
  page.on('response', (res) => { if (res.status() >= 400) failedReqs.push(`${res.status()} ${res.url()}`); });
  const base = `http://127.0.0.1:${server.port}/viewer/`;

  try {
    // 1) index.html -> series.html -> 点某盘国象 -> 切「雕塑」并验证写入 localStorage
    await page.goto(base);
    await page.evaluate(() => window.viewer.ready);
    await Promise.all([page.waitForNavigation(), page.click('#hint a[href*="series.html"]')]);
    await page.evaluate(() => window.pageReady);
    await Promise.all([page.waitForNavigation(), page.click('.series-list .s-card .g-pill')]);
    await page.evaluate(() => window.viewer.ready);
    const ch1 = await page.evaluate(() => ({
      theme: document.documentElement.dataset.theme,
      cls: document.documentElement.classList.contains('theme-broadcast'),
      sprite: document.getElementById('cm-chessboard-sprite')?.dataset.pieces,
      hasPieces: !!document.getElementById('s-pieces'),
      hasXq: !!document.getElementById('s-xqstyle'),
    }));
    assert.deepEqual(ch1, { theme: 'broadcast', cls: true, sprite: 'modern', hasPieces: true, hasXq: false });

    await page.click('#s-pieces button[data-pieces="sculpted"]');
    await page.waitForFunction(() => document.getElementById('cm-chessboard-sprite')?.dataset.pieces === 'sculpted', null, { timeout: 3000 });
    assert.equal(await page.evaluate(() => localStorage.getItem('agi-chess.piecesSkin')), 'sculpted');

    // 2) 回 catalog.html -> 点另一盘国象：记住「雕塑」且仍为暗场转播版
    await page.goto(`${base}catalog.html?variant=chess`);
    await page.evaluate(() => window.pageReady);
    await Promise.all([page.waitForNavigation(), page.click('.cat-row')]);
    await page.evaluate(() => window.viewer.ready);
    const ch2 = await page.evaluate(() => ({
      theme: document.documentElement.dataset.theme,
      cls: document.documentElement.classList.contains('theme-broadcast'),
      sprite: document.getElementById('cm-chessboard-sprite')?.dataset.pieces,
      active: document.querySelector('#s-pieces button.pieces-opt.active')?.dataset.pieces,
      hasXq: !!document.getElementById('s-xqstyle'),
    }));
    assert.deepEqual(ch2, { theme: 'broadcast', cls: true, sprite: 'sculpted', active: 'sculpted', hasXq: false });

    // 3) 切中象对局：隐藏「现代|雕塑」、显示「新版|旧版」默认「新版」、URL 与切语不串台 pieces=
    await page.goto(`${base}catalog.html?variant=xiangqi`);
    await page.evaluate(() => window.pageReady);
    await Promise.all([page.waitForNavigation(), page.click('.cat-row')]);
    await page.evaluate(() => window.viewer.ready);
    const xq1 = await page.evaluate(() => ({
      theme: document.documentElement.dataset.theme,
      cls: document.documentElement.classList.contains('theme-broadcast'),
      hasPieces: !!document.getElementById('s-pieces'),
      hasXq: !!document.getElementById('s-xqstyle'),
      xqActive: document.querySelector('#s-xqstyle button.xqstyle-opt.active')?.dataset.xqstyle,
      svgStyle: document.querySelector('#board-xq svg')?.dataset.xqStyle,
      langHref: document.querySelector('#s-head a.lang-switch')?.getAttribute('href') || '',
    }));
    assert.equal(xq1.theme, 'broadcast');
    assert.equal(xq1.cls, true);
    assert.equal(xq1.hasPieces, false);
    assert.equal(xq1.hasXq, true);
    assert.equal(xq1.xqActive, 'new');
    assert.equal(xq1.svgStyle, 'new');
    assert.equal(xq1.langHref.includes('pieces='), false, `中象切语不应串台 pieces=: ${xq1.langHref}`);

    // 4) 中象切「旧版」-> 切 EN -> 切回 中文 -> 切另一局中象（应记住「旧版」）
    await page.click('#s-xqstyle button[data-xqstyle="classic"]');
    await page.waitForFunction(() => document.querySelector('#board-xq svg')?.dataset.xqStyle === 'classic', null, { timeout: 3000 });
    assert.equal(await page.evaluate(() => localStorage.getItem('agi-chess.xqStyle')), 'classic');

    await Promise.all([page.waitForNavigation(), page.click('#s-head a.lang-switch')]);
    await page.evaluate(() => window.viewer.ready);
    assert.equal(await page.evaluate(() => document.documentElement.lang), 'en');
    assert.equal(await page.evaluate(() => document.querySelector('#board-xq svg')?.dataset.xqStyle), 'classic');

    await Promise.all([page.waitForNavigation(), page.click('#s-head a.lang-switch')]);
    await page.evaluate(() => window.viewer.ready);
    assert.equal(await page.evaluate(() => document.documentElement.lang), 'zh-CN');
    assert.equal(await page.evaluate(() => document.querySelector('#board-xq svg')?.dataset.xqStyle), 'classic');

    await page.goto(`${base}?files=/runs/carbon-vs-agy-opus-high-xq-20261114-1/game.pgn&ply=20`);
    await page.evaluate(() => window.viewer.ready);
    assert.equal(await page.evaluate(() => document.querySelector('#board-xq svg')?.dataset.xqStyle), 'classic');
    assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), 'broadcast');

    // 5) 回国象对局：仍记住「雕塑」，且不串台 xqstyle=
    await page.goto(`${base}?files=/runs/neon-xhigh-vs-astra63-max-20261217-2/game.pgn&ply=20`);
    await page.evaluate(() => window.viewer.ready);
    const chBack = await page.evaluate(() => ({
      theme: document.documentElement.dataset.theme,
      sprite: document.getElementById('cm-chessboard-sprite')?.dataset.pieces,
      active: document.querySelector('#s-pieces button.pieces-opt.active')?.dataset.pieces,
      langHref: document.querySelector('#s-head a.lang-switch')?.getAttribute('href') || '',
    }));
    assert.equal(chBack.theme, 'broadcast');
    assert.equal(chBack.sprite, 'sculpted');
    assert.equal(chBack.active, 'sculpted');
    assert.equal(chBack.langHref.includes('xqstyle='), false, `国象切语不应串台 xqstyle=: ${chBack.langHref}`);

    // 6) 显式访问历史废参 ?theme=classic&pieces=3d（即使 localStorage 存着 sculpted）安全归一化回 broadcast + modern，
    // 且点击 EN 切语言后仍保持 modern（不意外跳回 localStorage 中的 sculpted）；中象非法 ?xqstyle=foo 同理
    await page.goto(`${base}?theme=classic&pieces=3d&files=/runs/neon-xhigh-vs-astra63-max-20261217-2/game.pgn&ply=20`);
    await page.evaluate(() => window.viewer.ready);
    const legacyNorm = await page.evaluate(() => ({
      theme: document.documentElement.dataset.theme,
      cls: document.documentElement.classList.contains('theme-broadcast'),
      sprite: document.getElementById('cm-chessboard-sprite')?.dataset.pieces,
      active: document.querySelector('#s-pieces button.pieces-opt.active')?.dataset.pieces,
      langHref: document.querySelector('#s-head a.lang-switch')?.getAttribute('href') || '',
      homeHref: document.querySelector('#s-head a.home-link')?.getAttribute('href') || '',
    }));
    assert.equal(legacyNorm.theme, 'broadcast');
    assert.equal(legacyNorm.cls, true);
    assert.equal(legacyNorm.sprite, 'modern');
    assert.equal(legacyNorm.active, 'modern');
    assert.equal(legacyNorm.langHref.includes('theme='), false, legacyNorm.langHref);
    assert.equal(legacyNorm.langHref.includes('pieces=3d'), false, legacyNorm.langHref);
    assert.ok(legacyNorm.langHref.includes('pieces=modern'), legacyNorm.langHref);
    assert.equal(legacyNorm.homeHref.includes('theme='), false, legacyNorm.homeHref);
    assert.equal(legacyNorm.homeHref.includes('pieces=3d'), false, legacyNorm.homeHref);
    assert.ok(legacyNorm.homeHref.includes('pieces=modern'), legacyNorm.homeHref);

    await Promise.all([page.waitForNavigation(), page.click('#s-head a.lang-switch')]);
    await page.evaluate(() => window.viewer.ready);
    const legacyAfterEn = await page.evaluate(() => ({
      lang: document.documentElement.lang,
      sprite: document.getElementById('cm-chessboard-sprite')?.dataset.pieces,
      active: document.querySelector('#s-pieces button.pieces-opt.active')?.dataset.pieces,
      urlPieces: new URL(location.href).searchParams.get('pieces'),
      saved: localStorage.getItem('agi-chess.piecesSkin'),
    }));
    assert.deepEqual(legacyAfterEn, {
      lang: 'en',
      sprite: 'modern',
      active: 'modern',
      urlPieces: 'modern',
      saved: 'sculpted',
    });

    await page.goto(`${base}?xqstyle=foo&files=/runs/carbon-vs-agy-opus-high-xq-20261114-1/game.pgn&ply=20`);
    await page.evaluate(() => window.viewer.ready);
    const xqLegacyNorm = await page.evaluate(() => ({
      svgStyle: document.querySelector('#board-xq svg')?.dataset.xqStyle,
      active: document.querySelector('#s-xqstyle button.xqstyle-opt.active')?.dataset.xqstyle,
      langHref: document.querySelector('#s-head a.lang-switch')?.getAttribute('href') || '',
      homeHref: document.querySelector('#s-head a.home-link')?.getAttribute('href') || '',
    }));
    assert.equal(xqLegacyNorm.svgStyle, 'new');
    assert.equal(xqLegacyNorm.active, 'new');
    assert.equal(xqLegacyNorm.langHref.includes('xqstyle=foo'), false, xqLegacyNorm.langHref);
    assert.ok(xqLegacyNorm.langHref.includes('xqstyle=new'), xqLegacyNorm.langHref);
    assert.equal(xqLegacyNorm.homeHref.includes('xqstyle=foo'), false, xqLegacyNorm.homeHref);
    assert.ok(xqLegacyNorm.homeHref.includes('xqstyle=new'), xqLegacyNorm.homeHref);

    await Promise.all([page.waitForNavigation(), page.click('#s-head a.lang-switch')]);
    await page.evaluate(() => window.viewer.ready);
    const xqAfterEn = await page.evaluate(() => ({
      lang: document.documentElement.lang,
      svgStyle: document.querySelector('#board-xq svg')?.dataset.xqStyle,
      active: document.querySelector('#s-xqstyle button.xqstyle-opt.active')?.dataset.xqstyle,
      urlXqStyle: new URL(location.href).searchParams.get('xqstyle'),
      saved: localStorage.getItem('agi-chess.xqStyle'),
    }));
    assert.deepEqual(xqAfterEn, {
      lang: 'en',
      svgStyle: 'new',
      active: 'new',
      urlXqStyle: 'new',
      saved: 'classic',
    });

    // 7) rec=1 录制模式无视 localStorage 皮肤记忆，保持确定性默认 modern / new
    await page.goto(`${base}?rec=1&intro=0&files=/runs/neon-xhigh-vs-astra63-max-20261217-2/game.pgn`);
    await page.evaluate(() => window.viewer.ready);
    assert.equal(await page.evaluate(() => document.getElementById('cm-chessboard-sprite')?.dataset.pieces), 'modern');
    await page.goto(`${base}?rec=1&files=/runs/carbon-vs-agy-opus-high-xq-20261114-1/game.pgn`);
    await page.evaluate(() => window.viewer.ready);
    assert.equal(await page.evaluate(() => document.querySelector('#board-xq svg')?.dataset.xqStyle), 'new');

    assert.deepEqual(errors, []);
    assert.deepEqual(failedReqs, []);
  } finally {
    await ctx.close();
    await server.close();
  }
});

test('中英双语切换与翻步保参：永不输出冗余 theme=、遗留书签自动净化且英文界面各格零 CJK', { skip }, async () => {
  await withPage(`eval=1&intro=0&files=${REAL_SERIES}&game=1&ply=10`, async (page) => {
    await page.click('#s-ctrl [data-act="next"]');
    await page.waitForFunction(() => new URL(location.href).searchParams.get('ply') === '11', null, { timeout: 3000 });
    const q1 = await page.evaluate(() => Object.fromEntries(new URL(location.href).searchParams));
    assert.equal(q1.theme, undefined);
    assert.equal(q1.pieces, undefined);
    assert.equal(q1.eval, '1');
    assert.equal(q1.intro, '0');
    assert.equal(q1.ply, '11');

    await Promise.all([page.waitForNavigation(), page.click('#s-head a.lang-switch')]);
    await page.evaluate(() => window.viewer.ready);
    const q2 = await page.evaluate(() => ({
      lang: document.documentElement.lang,
      isBroadcast: document.documentElement.classList.contains('theme-broadcast'),
      theme: new URL(location.href).searchParams.get('theme'),
      eval: new URL(location.href).searchParams.get('eval'),
      intro: new URL(location.href).searchParams.get('intro'),
      ply: new URL(location.href).searchParams.get('ply'),
    }));
    assert.deepEqual(q2, { lang: 'en', isBroadcast: true, theme: null, eval: '1', intro: '0', ply: '11' });
  }, { viewport: { width: 1280, height: 800 } });

  // 遗留 ?theme=classic 书签翻步与切语均自动去掉多余 theme= 并始终保持广播新版
  await withPage(`theme=classic&files=${REAL_SERIES}&game=1&ply=10`, async (page) => {
    await page.click('#s-ctrl [data-act="next"]');
    await page.waitForFunction(() => new URL(location.href).searchParams.get('ply') === '11', null, { timeout: 3000 });
    assert.equal(await page.evaluate(() => new URL(location.href).searchParams.get('theme')), null);
    await Promise.all([page.waitForNavigation(), page.click('#s-head a.lang-switch')]);
    await page.evaluate(() => window.viewer.ready);
    assert.equal(await page.evaluate(() => new URL(location.href).searchParams.get('theme')), null);
    assert.equal(await page.evaluate(() => document.documentElement.classList.contains('theme-broadcast')), true);
  }, { viewport: { width: 1280, height: 800 } });

  // 多局首局停在 intro 时切换语言不塞入 game=1，刷新后仍停在对应语言的品牌开场
  await withPage(`theme=broadcast&intro=1&files=${REAL_SERIES}`, async (page) => {
    const beforeIntro = await page.evaluate(() => ({
      introActive: document.getElementById('stage').classList.contains('intro'),
      langHref: document.querySelector('#s-head a.lang-switch')?.getAttribute('href'),
    }));
    assert.equal(beforeIntro.introActive, true);
    assert.equal(/(?:^|[?&])game=/.test(beforeIntro.langHref), false, `intro 切语不应带 game=: ${beforeIntro.langHref}`);

    await Promise.all([page.waitForNavigation(), page.click('#s-head a.lang-switch')]);
    await page.evaluate(() => window.viewer.ready);
    const afterIntro = await page.evaluate(() => ({
      lang: document.documentElement.lang,
      introActive: document.getElementById('stage').classList.contains('intro'),
      introHidden: document.getElementById('intro').hidden,
      urlGame: new URL(location.href).searchParams.get('game'),
    }));
    assert.deepEqual(afterIntro, { lang: 'en', introActive: true, introHidden: false, urlGame: null });
  }, { viewport: { width: 1280, height: 800 } });

  for (const q of [
    `layout=compact&theme=broadcast&lang=en&intro=1&files=${REAL_SERIES}`,
    `layout=compact&theme=broadcast&lang=en&files=${REAL_SERIES}&game=3&ply=end`,
    `layout=compact&theme=broadcast&lang=en&files=${REAL_SERIES}&summary=1`,
  ]) {
    await withPage(q, async (page) => {
      const cjk = (await visibleTexts(page)).filter((t) => hasCjk(t));
      assert.deepEqual(cjk, [], q);
    });
  }
});

test('Eval Bar 缺失/关闭零位移、将死 100% + [将死]/[Mate] 徽章与暗玻横幅智能上下避让', { skip }, async () => {
  // 1) 同为单局下：有分析 vs eval=0 vs 无分析，棋盘边界像素级零位移
  let boardWithEval;
  const singleReal = '/runs/neon-xhigh-vs-astra63-max-20261217-2/game.pgn';
  await withPage(`layout=compact&theme=broadcast&files=${singleReal}&ply=20`, async (page) => {
    boardWithEval = await page.evaluate(() => {
      const r = document.getElementById('board-chess').getBoundingClientRect();
      return { left: r.left, top: r.top, width: r.width, height: r.height };
    });
  });
  await withPage(`layout=compact&theme=broadcast&eval=0&files=${singleReal}&ply=20`, async (page) => {
    const res = await page.evaluate(() => {
      const r = document.getElementById('board-chess').getBoundingClientRect();
      return {
        rect: { left: r.left, top: r.top, width: r.width, height: r.height },
        vis: getComputedStyle(document.getElementById('eval-bar')).visibility,
        badgeCount: document.querySelectorAll('.eval-readout').length,
      };
    });
    assert.deepEqual(res.rect, boardWithEval);
    assert.equal(res.vis, 'hidden');
    assert.equal(res.badgeCount, 0);
  });
  // chess-sample.pgn 无 analysis.jsonl（同样单局对比，四项几何坐标完全相等）
  await withPage(`layout=compact&theme=broadcast&files=${FIX}chess-sample.pgn&ply=10`, async (page) => {
    const res = await page.evaluate(() => {
      const r = document.getElementById('board-chess').getBoundingClientRect();
      return {
        rect: { left: r.left, top: r.top, width: r.width, height: r.height },
        vis: getComputedStyle(document.getElementById('eval-bar')).visibility,
      };
    });
    assert.deepEqual(res.rect, boardWithEval);
    assert.equal(res.vis, 'hidden');
  });

  // 2) 将死格：100% Eval Bar、保留 '#'、[将死] 徽章、黑王在 8 排 → 横幅避让至 lower (62%)
  await withPage(`layout=compact&theme=broadcast&files=${REAL_SERIES}&game=3&ply=end`, async (page) => {
    const m = await page.evaluate(() => ({
      mv: document.querySelector('#bar-bottom .mv').textContent,
      tag: document.querySelector('#bar-bottom .move .tag').textContent,
      tagMate: document.querySelector('#bar-bottom .move .tag').classList.contains('tag-mate'),
      evalBadge: document.querySelector('#bar-bottom .eval-readout').textContent,
      evalPct: document.getElementById('eval-bar').dataset.firstPct,
      avoidPos: document.getElementById('banner').dataset.avoidPos,
      bannerTop: document.getElementById('banner').style.top,
      checkRing: !!document.querySelector('#board-chess .bc-check-ring'),
    }));
    assert.equal(m.mv, '45. Rc8#');
    assert.equal(m.tag, '将死');
    assert.equal(m.tagMate, true);
    assert.equal(m.evalBadge, '1-0');
    assert.equal(m.evalPct, '100.00');
    assert.equal(m.avoidPos, 'lower');
    assert.equal(m.bannerTop, '62%');
    assert.equal(m.checkRing, true);
  });

  // 3) 英文将死徽章为 Mate；且白王在 1 排被将死（game=1）→ 横幅避让至 upper (38%)
  await withPage(`layout=compact&theme=broadcast&lang=en&files=${REAL_SERIES}&game=1&ply=end`, async (page) => {
    const m = await page.evaluate(() => ({
      mv: document.querySelector('#bar-top .mv').textContent,
      tag: document.querySelector('#bar-top .move .tag').textContent,
      evalBadge: document.querySelector('#bar-top .eval-readout').textContent,
      evalPct: document.getElementById('eval-bar').dataset.firstPct,
      avoidPos: document.getElementById('banner').dataset.avoidPos,
      bannerTop: document.getElementById('banner').style.top,
    }));
    assert.ok(m.mv.endsWith('#'), m.mv);
    assert.equal(m.tag, 'Mate');
    assert.equal(m.evalBadge, '0-1');
    assert.equal(m.evalPct, '0.00');
    assert.equal(m.avoidPos, 'upper');
    assert.equal(m.bannerTop, '38%');
  });
});

test('broadcast 特殊走子（吃过路兵/升变/长易位）与 WAAPI document.getAnimations() 契约', { skip }, async () => {
  await withPage(`rec=1&theme=broadcast&intro=0&files=${FIX}anim-special.pgn`, async (page) => {
    // 静态开局格零动画
    const r0 = await page.evaluate(() => window.viewer.next());
    assert.equal(r0.anim, 0);
    assert.equal(await page.evaluate(() => document.getAnimations().length), 0);

    // 走到第 5 步（吃过路兵）、第 9 步（升变）、第 12 步（长易位）
    await page.evaluate(async () => { for (let i = 0; i < 5; i++) await window.viewer.next(); });
    const ep = await page.evaluate(() => ({
      states: document.getAnimations().map((a) => a.playState),
      hasTaken: !!document.querySelector("#board-chess g.pieces > g[data-piece='bp'][data-square='f5']"),
    }));
    assert.ok(ep.states.length > 0 && ep.states.every((s) => s === 'paused'));
    assert.equal(ep.hasTaken, true);

    await page.evaluate(async () => { for (let i = 0; i < 4; i++) await window.viewer.next(); });
    assert.equal(await page.evaluate(() => document.querySelector('#board-chess g.pieces > g:last-child').dataset.piece), 'wp');

    await page.evaluate(async () => { for (let i = 0; i < 3; i++) await window.viewer.next(); });
    const castle = await page.evaluate(async () => {
      const states = document.getAnimations().map((a) => a.playState);
      for (const a of document.getAnimations()) a.finish();
      await new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(ok)));
      return {
        states,
        leftAnims: document.getAnimations().length,
        kc: !!document.querySelector("#board-chess g.pieces > g[data-piece='bk'][data-square='c8']"),
        rd: !!document.querySelector("#board-chess g.pieces > g[data-piece='br'][data-square='d8']"),
      };
    });
    assert.ok(castle.states.every((s) => s === 'paused'));
    assert.equal(castle.leftAnims, 0);
    assert.equal(castle.kc, true);
    assert.equal(castle.rd, true);
  });

  // 带 analysis.jsonl 的实盘走子：Eval Bar 过渡动画（53.4% -> 52.9%）与走子同步初始 paused，结束后零残留
  await withPage(`rec=1&theme=broadcast&intro=0&files=/runs/neon-xhigh-vs-astra63-max-20261217-2/game.pgn`, async (page) => {
    await page.evaluate(() => window.viewer.next()); // ply 0 (53.4%)
    assert.equal(await page.evaluate(() => document.getAnimations().length), 0);
    assert.equal(await page.evaluate(() => document.getElementById('eval-bar').dataset.firstPct), '53.40');
    await page.evaluate(() => window.viewer.next()); // ply 1 (53.4% -> 52.9%)
    const animInfo = await page.evaluate(async () => {
      const anims = document.getAnimations();
      const states = anims.map((a) => a.playState);
      const hasEvalAnim = anims.some((a) => a.effect?.target?.classList?.contains('eval-white'));
      for (const a of anims) a.finish();
      await new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(ok)));
      return { states, hasEvalAnim, after: document.getAnimations().length };
    });
    assert.ok(animInfo.states.every((s) => s === 'paused'));
    assert.equal(animInfo.hasEvalAnim, true);
    assert.equal(animInfo.after, 0);
  });

  // anim=0 走子零动画；动画中途回退（prev）与静态跳步（show）后 document.getAnimations() 恒为 0
  await withPage(`theme=broadcast&anim=0&files=/runs/neon-xhigh-vs-astra63-max-20261217-2/game.pgn&ply=0`, async (page) => {
    await page.click('#s-ctrl [data-act="next"]');
    await page.waitForFunction(() => document.getElementById('eval-bar').dataset.firstPct === '52.90', null, { timeout: 3000 });
    assert.equal(await page.evaluate(() => document.getAnimations().length), 0);
  }, { viewport: { width: 1280, height: 800 } });

  await withPage(`theme=broadcast&anim=0.8&files=/runs/neon-xhigh-vs-astra63-max-20261217-2/game.pgn&ply=0`, async (page) => {
    // 往前走一步启动 800ms 动画，中途立刻点击 prev 回退
    await page.click('#s-ctrl [data-act="next"]');
    await page.waitForFunction(() => document.getAnimations().length > 0, null, { timeout: 3000 });
    await page.click('#s-ctrl [data-act="prev"]');
    await page.waitForFunction(() => document.getElementById('eval-bar').dataset.firstPct === '53.40', null, { timeout: 3000 });
    assert.equal(await page.evaluate(() => document.getAnimations().length), 0);

    // 静态跳步到 ply=10 后零残留动画
    await page.evaluate(() => window.viewer.show(0, 10));
    assert.equal(await page.evaluate(() => document.getAnimations().length), 0);
  }, { viewport: { width: 1280, height: 800 } });
});

test('Phase 3：首局 3D 开场与去嵌套大字号总比分页（字号层次、无多余套盒、中英双语）', { skip }, async () => {
  // 1) 首局 intro 仅在首局出现一次、anim=0、intro=0 可关闭
  await withPage(`rec=1&theme=broadcast&files=${REAL_SERIES}`, async (page) => {
    const first = await page.evaluate(() => window.viewer.next());
    assert.deepEqual(first, { kind: 'intro', hold: INTRO_HOLD, anim: 0, sound: null });
    const introDom = await page.evaluate(() => ({
      active: document.getElementById('stage').classList.contains('intro'),
      visible: !document.getElementById('intro').hidden,
      eyebrow: document.querySelector('#intro .bc-intro-eyebrow').textContent,
      names: [...document.querySelectorAll('#intro .bc-intro-name')].map((e) => e.textContent),
      anims: document.getAnimations().length,
      eyebrowSize: parseFloat(getComputedStyle(document.querySelector('#intro .bc-intro-eyebrow')).fontSize),
    }));
    assert.equal(introDom.active, true);
    assert.equal(introDom.visible, true);
    assert.equal(introDom.eyebrow, '国际象棋 · 共 4 局');
    assert.deepEqual(introDom.names, ['Gemini 4 Neon', 'GPT-6.3 Astra']);
    assert.equal(introDom.anims, 0);
    assert.ok(introDom.eyebrowSize >= 15);
  });

  await withPage(`rec=1&theme=broadcast&intro=0&files=${REAL_SERIES}`, async (page) => {
    const first = await page.evaluate(() => window.viewer.next());
    assert.equal(first.kind, 'move');
  });

  // 2) 去嵌套大字号 #summary（无多余外层套盒，.compact 辅助字号 ≥ 15px，大比分 88–96px，零内部裁切，对称短名）
  await withPage(`layout=compact&theme=broadcast&files=${REAL_SERIES}&summary=1`, async (page) => {
    const sum = await page.evaluate(() => {
      const el = document.getElementById('summary');
      const nums = [...document.querySelectorAll('#summary .bc-sum-num')];
      const caps = [...document.querySelectorAll('#summary .bc-cap')];
      const auxSizes = [
        '.bc-sum-eyebrow', '.bc-sum-sub', '.bc-sum-effort', '.bc-sum-crown',
        '.bc-sum-trail-head', '.bc-cap-g', '.bc-cap-match', '.bc-cap-score', '.bc-cap-why',
      ].map((sel) => parseFloat(getComputedStyle(document.querySelector(`#summary ${sel}`)).fontSize));
      const scoreBlockBg = getComputedStyle(document.querySelector('#summary .bc-sum-score-block')).backgroundColor;
      return {
        eyebrow: document.querySelector('#summary .bc-sum-eyebrow').textContent,
        hasLegacyHeroBox: !!document.querySelector('#summary .bc-sum-hero'),
        scoreBlockTransparent: scoreBlockBg === 'rgba(0, 0, 0, 0)',
        scores: nums.map((e) => e.textContent),
        scoreSize: parseFloat(getComputedStyle(nums[0]).fontSize),
        pnameSize: parseFloat(getComputedStyle(document.querySelector('#summary .bc-sum-pname')).fontSize),
        minAuxSize: Math.min(...auxSizes),
        capCount: caps.length,
        capScores: caps.map((c) => c.querySelector('.bc-cap-score').textContent),
        cap0Names: [...caps[0].querySelectorAll('.bc-cap-name')].map((e) => e.textContent),
        scrollH: el.scrollHeight,
        clientH: el.clientHeight,
        anims: document.getAnimations().length,
      };
    });
    assert.equal(sum.eyebrow, '国际象棋 · 共 4 局');
    assert.equal(sum.hasLegacyHeroBox, false);
    assert.equal(sum.scoreBlockTransparent, true);
    assert.deepEqual(sum.scores, ['0.5', '3.5']);
    assert.ok(sum.scoreSize >= 88 && sum.scoreSize <= 96, `scoreSize=${sum.scoreSize}`);
    assert.ok(sum.pnameSize >= 20 && sum.pnameSize <= 22, `pnameSize=${sum.pnameSize}`);
    assert.ok(sum.minAuxSize >= 15, `minAuxSize=${sum.minAuxSize}`);
    assert.equal(sum.capCount, 4);
    assert.deepEqual(sum.capScores, ['0–1', '1–0', '1–0', '½–½']);
    assert.deepEqual(sum.cap0Names, ['Neon 4', 'Astra 6.3']);
    assert.ok(sum.scrollH <= sum.clientH + 1, `scrollH=${sum.scrollH} > clientH=${sum.clientH}`);
    assert.equal(sum.anims, 0);
  });

  // 3) 长连播（12 局 layout-extreme-chess.pgn）在 540×720 下自动切多列且零纵向裁切
  await withPage(`layout=compact&theme=broadcast&files=${FIX}layout-extreme-chess.pgn&summary=1`, async (page) => {
    const longSum = await page.evaluate(() => {
      const el = document.getElementById('summary');
      const caps = document.querySelector('#summary .bc-sum-caps');
      return {
        eyebrow: document.querySelector('#summary .bc-sum-eyebrow').textContent,
        capCount: document.querySelectorAll('#summary .bc-cap').length,
        isGrid: caps.classList.contains('grid-2') || caps.classList.contains('grid-3'),
        scrollH: el.scrollHeight,
        clientH: el.clientHeight,
      };
    });
    assert.equal(longSum.eyebrow, '国际象棋 · 共 12 局');
    assert.equal(longSum.capCount, 12);
    assert.equal(longSum.isGrid, true);
    assert.ok(longSum.scrollH <= longSum.clientH + 1, `12 局 summary 裁切: ${longSum.scrollH} > ${longSum.clientH}`);
  });

  // 3b) 超长多棋手连播（真实 runs/zc 共 30 局、5 名棋手）：grid-3 保留可区分 P1..P5 棋手代号与图例，且 720px 内零纵向裁切
  const zcFiles = readdirSync(join(ROOT, 'runs', 'zc'), { withFileTypes: true })
    .filter((d) => d.isDirectory())
    .map((d) => `/runs/zc/${d.name}/game.pgn`)
    .sort()
    .join(',');
  await withPage(`layout=compact&theme=broadcast&files=${zcFiles}&summary=1`, async (page) => {
    const zcSum = await page.evaluate(() => {
      const el = document.getElementById('summary');
      const caps = document.querySelector('#summary .bc-sum-caps');
      const legend = document.querySelector('#summary .bc-sum-legend');
      const legendItems = [...document.querySelectorAll('#summary .bc-sum-legend-item')].map((e) => e.textContent);
      const cards = [...document.querySelectorAll('#summary .bc-cap')];
      const cardCodeVisibility = cards.map((c) => {
        const codes = [...c.querySelectorAll('.bc-cap-code')];
        return codes.map((cd) => ({
          text: cd.textContent,
          visible: getComputedStyle(cd).display !== 'none' && cd.getBoundingClientRect().width > 0,
        }));
      });
      const decisiveWonOk = cards.filter((c) => c.classList.contains('decisive'))
        .every((c) => c.querySelectorAll('.bc-cap-side.won').length === 1);
      return {
        eyebrow: document.querySelector('#summary .bc-sum-eyebrow').textContent,
        isGrid3: caps.classList.contains('grid-3'),
        legendHidden: legend.hidden,
        legendVisible: getComputedStyle(legend).display !== 'none' && legend.getBoundingClientRect().height > 0,
        legendItems,
        capCount: cards.length,
        allCardsHaveTwoVisibleCodes: cardCodeVisibility.every((pair) => pair.length === 2 && pair.every((x) => /^P[1-5]$/.test(x.text) && x.visible)),
        distinctCodesUsed: [...new Set(cardCodeVisibility.flat().map((x) => x.text))].sort(),
        decisiveWonOk,
        scrollH: el.scrollHeight,
        clientH: el.clientHeight,
        overflowX: document.documentElement.scrollWidth > window.innerWidth,
      };
    });
    assert.equal(zcSum.eyebrow, '国际象棋 · 共 30 局');
    assert.equal(zcSum.isGrid3, true);
    assert.equal(zcSum.legendHidden, false);
    assert.equal(zcSum.legendVisible, true);
    assert.equal(zcSum.legendItems.length, 5);
    assert.deepEqual(zcSum.legendItems.map((s) => s.split('=')[0]), ['P1', 'P2', 'P3', 'P4', 'P5']);
    assert.equal(zcSum.capCount, 30);
    assert.equal(zcSum.allCardsHaveTwoVisibleCodes, true);
    assert.deepEqual(zcSum.distinctCodesUsed, ['P1', 'P2', 'P3', 'P4', 'P5']);
    assert.equal(zcSum.decisiveWonOk, true);
    assert.ok(zcSum.scrollH <= zcSum.clientH + 1, `30 局 summary 裁切: ${zcSum.scrollH} > ${zcSum.clientH}`);
    assert.equal(zcSum.overflowX, false);
  });

  // 3c) 390px 手机普通态（非 .compact）30 局 runs/zc 总比分页：宽裕两列、每张卡内双棋手代号完整落在卡片可见区内且零水平裁切
  await withPage(`theme=broadcast&files=${zcFiles}&summary=1`, async (page) => {
    const mobZc = await page.evaluate(() => {
      const stage = document.getElementById('stage');
      const caps = document.querySelector('#summary .bc-sum-caps');
      const cols = getComputedStyle(caps).gridTemplateColumns.trim().split(/\s+/).length;
      const cards = [...document.querySelectorAll('#summary .bc-cap')];
      const checks = cards.map((c, idx) => {
        const cr = c.getBoundingClientRect();
        const match = c.querySelector('.bc-cap-match');
        const gEl = c.querySelector('.bc-cap-g');
        const scoreEl = c.querySelector('.bc-cap-score');
        const gR = gEl.getBoundingClientRect();
        const scoreR = scoreEl.getBoundingClientRect();
        const codes = [...c.querySelectorAll('.bc-cap-code')].map((cd) => {
          const r = cd.getBoundingClientRect();
          return {
            text: cd.textContent,
            inCard: r.width > 0 && r.height > 0
              && r.left >= cr.left - 0.5 && r.right <= cr.right + 0.5
              && r.top >= cr.top - 0.5 && r.bottom <= cr.bottom + 0.5
              && r.left >= gR.right - 0.5 && r.right <= scoreR.left + 0.5,
          };
        });
        return {
          idx,
          cardOverflow: c.scrollWidth > c.clientWidth + 1,
          matchOverflow: match.scrollWidth > match.clientWidth + 1,
          cardW: cr.width,
          codesOk: codes.length === 2 && codes.every((x) => /^P[1-5]$/.test(x.text) && x.inCard),
        };
      });
      return {
        isMobile: stage.classList.contains('mobile'),
        isCompact: stage.classList.contains('compact'),
        cols,
        capCount: cards.length,
        badCards: checks.filter((x) => x.cardOverflow || x.matchOverflow || !x.codesOk),
        overflowX: document.documentElement.scrollWidth > window.innerWidth,
      };
    });
    assert.equal(mobZc.isMobile, true);
    assert.equal(mobZc.isCompact, false);
    assert.equal(mobZc.cols, 2);
    assert.equal(mobZc.capCount, 30);
    assert.deepEqual(mobZc.badCards, []);
    assert.equal(mobZc.overflowX, false);
  }, { viewport: { width: 390, height: 844 }, isMobile: true });

  // 3d) 1280×568 桌面矮窗口窄栏（#summary 实际可用宽 ≤ 472px）30 局 runs/zc 总比分页：容器查询切两列、双棋手代号零裁切
  await withPage(`files=${zcFiles}&summary=1`, async (page) => {
    const deskZc = await page.evaluate(() => {
      const stage = document.getElementById('stage');
      const sumEl = document.getElementById('summary');
      const caps = document.querySelector('#summary .bc-sum-caps');
      const cols = getComputedStyle(caps).gridTemplateColumns.trim().split(/\s+/).length;
      const cards = [...document.querySelectorAll('#summary .bc-cap')];
      const checks = cards.map((c, idx) => {
        const cr = c.getBoundingClientRect();
        const match = c.querySelector('.bc-cap-match');
        const gEl = c.querySelector('.bc-cap-g');
        const scoreEl = c.querySelector('.bc-cap-score');
        const gR = gEl.getBoundingClientRect();
        const scoreR = scoreEl.getBoundingClientRect();
        const codes = [...c.querySelectorAll('.bc-cap-code')].map((cd) => {
          const r = cd.getBoundingClientRect();
          return {
            text: cd.textContent,
            inCard: r.width > 0 && r.height > 0
              && r.left >= cr.left - 0.5 && r.right <= cr.right + 0.5
              && r.top >= cr.top - 0.5 && r.bottom <= cr.bottom + 0.5
              && r.left >= gR.right - 0.5 && r.right <= scoreR.left + 0.5,
          };
        });
        return {
          idx,
          cardOverflow: c.scrollWidth > c.clientWidth + 1,
          matchOverflow: match.scrollWidth > match.clientWidth + 1,
          cardW: cr.width,
          codesOk: codes.length === 2 && codes.every((x) => /^P[1-5]$/.test(x.text) && x.inCard),
        };
      });
      return {
        isWide: stage.classList.contains('wide'),
        isCompact: stage.classList.contains('compact'),
        sumW: sumEl.getBoundingClientRect().width,
        cols,
        capCount: cards.length,
        badCards: checks.filter((x) => x.cardOverflow || x.matchOverflow || !x.codesOk),
        overflowX: document.documentElement.scrollWidth > window.innerWidth,
      };
    });
    assert.equal(deskZc.isWide, true);
    assert.equal(deskZc.isCompact, false);
    assert.ok(deskZc.sumW <= 365, `1280×568 左栏应为窄栏: ${deskZc.sumW}`);
    assert.equal(deskZc.cols, 2);
    assert.equal(deskZc.capCount, 30);
    assert.deepEqual(deskZc.badCards, []);
    assert.equal(deskZc.overflowX, false);
  }, { viewport: { width: 1280, height: 568 } });

  // 3e) 国象 + 中象混播总比分页：逐局胶囊按棋种区分先手圆点（国象白点 .w、中象红点 .disc-red）
  await withPage(`layout=compact&files=${FIX}chess-sample.pgn,${FIX}xq-sample.pgn&summary=1`, async (page) => {
    const mixed = await page.evaluate(() => {
      const caps = [...document.querySelectorAll('#summary .bc-cap')];
      return caps.map((c) => {
        const firstDisc = c.querySelector('.bc-cap-side .bc-cap-disc');
        return {
          classes: [...firstDisc.classList],
          bg: getComputedStyle(firstDisc).backgroundColor,
        };
      });
    });
    assert.equal(mixed.length, 2);
    assert.equal(mixed[0].classes.includes('w'), true);
    assert.equal(mixed[0].classes.includes('disc-red'), false);
    assert.equal(mixed[1].classes.includes('disc-red'), true);
    assert.equal(mixed[1].classes.includes('w'), false);
    assert.equal(mixed[1].bg, 'rgb(210, 60, 50)');
  });

  // 4) 同模型自弈多盘：优雅回退单列排名视图，绝不把同一人复制到左右两边
  const selfPlayPgn = [
    '[Event "Self-Play 1"]',
    '[White "agy:gemini-4-argon"]',
    '[Black "agy:gemini-4-argon"]',
    '[WhiteEffort "high"]',
    '[BlackEffort "high"]',
    '[Result "1-0"]',
    '[Termination "将死"]',
    '',
    '1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0',
    '',
    '[Event "Self-Play 2"]',
    '[White "agy:gemini-4-argon"]',
    '[Black "agy:gemini-4-argon"]',
    '[WhiteEffort "high"]',
    '[BlackEffort "high"]',
    '[Result "1/2-1/2"]',
    '[Termination "双方子力都不足以将死，判和"]',
    '',
    '1. e4 e5 1/2-1/2',
    '',
  ].join('\n');
  await withPage(`layout=compact&theme=broadcast&files=/selfplay.pgn&summary=1`, async (page) => {
    const sp = await page.evaluate(() => ({
      hasTwoCol: !!document.querySelector('#summary .bc-sum-scoreline'),
      multiRows: document.querySelectorAll('#summary .bc-sum-mrow').length,
      scrollH: document.getElementById('summary').scrollHeight,
      clientH: document.getElementById('summary').clientHeight,
    }));
    assert.equal(sp.hasTwoCol, false);
    assert.equal(sp.multiRows, 1);
    assert.ok(sp.scrollH <= sp.clientH + 1);
  }, { files: { '/selfplay.pgn': { buf: Buffer.from(selfPlayPgn), type: 'text/plain; charset=utf-8' } } });
  // 5) 超长多棋手探索集（55 盘 6 棋手）：.compact 540×720 完整保留头/排名/图例，自动收口末尾行并附「其余 N 局省略」/「+N more games」胶囊且零硬裁切；
  // 交互宽屏下保留全部 55 盘可滚动查看
  const players6 = [
    ['agy:gemini-4-neon', 'xhigh'],
    ['codex:gpt-6.3-astra', 'max'],
    ['agy:gemini-4-carbon', 'high'],
    ['agy:claude-opus-5-5', 'high'],
    ['codex:gpt-6.2-astra', 'max'],
    ['agy:gemini-4-argon', 'high'],
  ];
  const long55Pgn = Array.from({ length: 55 }, (_, idx) => {
    const [w, we] = players6[idx % players6.length];
    const [b, be] = players6[(idx + 1 + Math.floor(idx / players6.length)) % players6.length];
    const res = idx % 3 === 0 ? '1-0' : idx % 3 === 1 ? '0-1' : '1/2-1/2';
    const mv = res === '1-0' ? '1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0'
      : res === '0-1' ? '1. f3 e5 2. g4 Qh4# 0-1'
        : '1. e4 e5 1/2-1/2';
    return [
      `[Event "Long55 #${idx + 1}"]`,
      `[White "${w}"]`,
      `[Black "${b}"]`,
      `[WhiteEffort "${we}"]`,
      `[BlackEffort "${be}"]`,
      `[Result "${res}"]`,
      `[Termination "${res === '1/2-1/2' ? '双方子力都不足以将死，判和' : '将死'}"]`,
      '',
      mv,
      '',
    ].join('\n');
  }).join('\n');
  const long55Files = { '/long55.pgn': { buf: Buffer.from(long55Pgn), type: 'text/plain; charset=utf-8' } };

  await withPage(`layout=compact&files=/long55.pgn&summary=1`, async (page) => {
    const s = await page.evaluate(() => {
      const el = document.getElementById('summary');
      const more = el.querySelector('.bc-sum-more');
      const moreRect = more?.getBoundingClientRect();
      const elRect = el.getBoundingClientRect();
      return {
        eyebrow: el.querySelector('.bc-sum-eyebrow')?.textContent,
        multiRows: el.querySelectorAll('.bc-sum-mrow').length,
        legendVisible: !el.querySelector('.bc-sum-legend')?.hidden,
        capCount: el.querySelectorAll('.bc-cap').length,
        moreText: more?.textContent || '',
        moreOmitted: Number(more?.dataset.omitted || 0),
        moreVisible: !!moreRect && moreRect.height > 0 && moreRect.bottom <= elRect.bottom + 1,
        scrollH: el.scrollHeight,
        clientH: el.clientHeight,
        overflowX: document.documentElement.scrollWidth > window.innerWidth,
      };
    });
    assert.equal(s.eyebrow, '国际象棋 · 共 55 局');
    assert.equal(s.multiRows, 6);
    assert.equal(s.legendVisible, true);
    assert.ok(s.capCount > 0 && s.capCount < 55, `期望收口部分局卡，实测 ${s.capCount}`);
    assert.equal(s.capCount + s.moreOmitted, 55);
    assert.equal(s.moreText, `其余 ${s.moreOmitted} 局省略`);
    assert.equal(s.moreVisible, true);
    assert.ok(s.scrollH <= s.clientH + 1, `55 局 compact 仍溢出: ${s.scrollH} > ${s.clientH}`);
    assert.equal(s.overflowX, false);
  }, { files: long55Files });

  await withPage(`layout=compact&lang=en&files=/long55.pgn&summary=1`, async (page) => {
    const s = await page.evaluate(() => {
      const el = document.getElementById('summary');
      const more = el.querySelector('.bc-sum-more');
      return {
        capCount: el.querySelectorAll('.bc-cap').length,
        moreText: more?.textContent || '',
        moreOmitted: Number(more?.dataset.omitted || 0),
        scrollH: el.scrollHeight,
        clientH: el.clientHeight,
      };
    });
    assert.equal(s.capCount + s.moreOmitted, 55);
    assert.equal(s.moreText, `+${s.moreOmitted} more games`);
    assert.ok(s.scrollH <= s.clientH + 1);
    const cjk = (await visibleTexts(page)).filter((t) => hasCjk(t));
    assert.deepEqual(cjk, []);
  }, { files: long55Files });

  await withPage(`layout=wide&files=/long55.pgn&summary=1`, async (page) => {
    const w = await page.evaluate(() => ({
      capCount: document.querySelectorAll('#summary .bc-cap').length,
      hasMore: !!document.querySelector('#summary .bc-sum-more'),
      overflowY: getComputedStyle(document.getElementById('summary')).overflowY,
    }));
    assert.equal(w.capCount, 55);
    assert.equal(w.hasMore, false);
    assert.equal(w.overflowY, 'auto');
  }, { viewport: { width: 1280, height: 800 }, files: long55Files });

  // 26 名棋手超长多人系列（13 局）：.compact 删尽局卡后继续收口 .bc-sum-multi 末尾行并显示省略人数，零裁切；宽版完整展示 26 人
  const roster26Pgn = Array.from({ length: 13 }, (_, idx) => {
    const p1 = `model-alpha-${String(idx * 2 + 1).padStart(2, '0')}`;
    const p2 = `model-beta-${String(idx * 2 + 2).padStart(2, '0')}`;
    const res = idx % 3 === 0 ? '1-0' : idx % 3 === 1 ? '0-1' : '1/2-1/2';
    const mv = res === '1-0' ? '1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0'
      : res === '0-1' ? '1. f3 e5 2. g4 Qh4# 0-1'
        : '1. e4 e5 1/2-1/2';
    return [
      `[Event "Roster26 #${idx + 1}"]`,
      `[White "${p1}"]`,
      `[Black "${p2}"]`,
      `[Result "${res}"]`,
      `[Termination "${res === '1/2-1/2' ? '双方子力都不足以将死，判和' : '将死'}"]`,
      '',
      mv,
      '',
    ].join('\n');
  }).join('\n');
  const roster26Files = { '/roster26.pgn': { buf: Buffer.from(roster26Pgn), type: 'text/plain; charset=utf-8' } };

  await withPage(`layout=compact&files=/roster26.pgn&summary=1`, async (page) => {
    const s = await page.evaluate(() => {
      const el = document.getElementById('summary');
      const morePlayers = el.querySelector('.bc-sum-more-players');
      const moreGames = el.querySelector('.bc-sum-trail > .bc-sum-more');
      const elRect = el.getBoundingClientRect();
      const mpRect = morePlayers?.getBoundingClientRect();
      return {
        multiRows: el.querySelectorAll('.bc-sum-multi > .bc-sum-mrow').length,
        omittedPlayers: Number(morePlayers?.dataset.omitted || 0),
        morePlayersText: morePlayers?.textContent || '',
        morePlayersVisible: !!mpRect && mpRect.height > 0 && mpRect.bottom <= elRect.bottom + 1,
        capCount: el.querySelectorAll('.bc-cap').length,
        omittedGames: Number(moreGames?.dataset.omitted || 0),
        scrollH: el.scrollHeight,
        clientH: el.clientHeight,
        overflowX: document.documentElement.scrollWidth > window.innerWidth,
      };
    });
    assert.ok(s.multiRows >= 1 && s.multiRows < 26, `期望收口多人排名区，实测 ${s.multiRows}`);
    assert.equal(s.multiRows + s.omittedPlayers, 26);
    assert.equal(s.morePlayersText, `其余 ${s.omittedPlayers} 位棋手省略`);
    assert.equal(s.morePlayersVisible, true);
    assert.equal(s.capCount, 0);
    assert.equal(s.omittedGames, 13);
    assert.ok(s.scrollH <= s.clientH + 1, `26 人 compact 仍溢出: ${s.scrollH} > ${s.clientH}`);
    assert.equal(s.overflowX, false);
  }, { files: roster26Files });

  await withPage(`layout=compact&lang=en&files=/roster26.pgn&summary=1`, async (page) => {
    const s = await page.evaluate(() => {
      const el = document.getElementById('summary');
      const morePlayers = el.querySelector('.bc-sum-more-players');
      return {
        multiRows: el.querySelectorAll('.bc-sum-multi > .bc-sum-mrow').length,
        omittedPlayers: Number(morePlayers?.dataset.omitted || 0),
        morePlayersText: morePlayers?.textContent || '',
        scrollH: el.scrollHeight,
        clientH: el.clientHeight,
      };
    });
    assert.equal(s.multiRows + s.omittedPlayers, 26);
    assert.equal(s.morePlayersText, `+${s.omittedPlayers} more players`);
    assert.ok(s.scrollH <= s.clientH + 1);
    const cjk = (await visibleTexts(page)).filter((t) => hasCjk(t));
    assert.deepEqual(cjk, []);
  }, { files: roster26Files });

  await withPage(`layout=wide&files=/roster26.pgn&summary=1`, async (page) => {
    const w = await page.evaluate(() => ({
      multiRows: document.querySelectorAll('#summary .bc-sum-multi > .bc-sum-mrow').length,
      hasMorePlayers: !!document.querySelector('#summary .bc-sum-more-players'),
      capCount: document.querySelectorAll('#summary .bc-cap').length,
    }));
    assert.equal(w.multiRows, 26);
    assert.equal(w.hasMorePlayers, false);
    assert.equal(w.capCount, 13);
  }, { viewport: { width: 1280, height: 800 }, files: roster26Files });
});

test('shot.mjs 默认 broadcast / --pieces sculpted / 中象原貌与 --measure 自动断言门禁', { skip }, () => {
  const shotDir = join(TMP, 'shots');
  mkdirSync(shotDir, { recursive: true });
  execFileSync(process.execPath, [
    join(ROOT, 'viewer', 'shot.mjs'),
    shotDir,
    '--measure',
    `intro=intro=1&files=${REAL_SERIES}`,
    `open=game=1&ply=0&files=${REAL_SERIES}`,
    `mid=game=1&ply=50&files=${REAL_SERIES}`,
    `mate=game=3&ply=end&files=${REAL_SERIES}`,
    `sum=summary=1&files=${REAL_SERIES}`,
    `sculpted=pieces=sculpted&game=1&ply=50&files=${REAL_SERIES}`,
    `xq=files=/runs/carbon-vs-agy-opus-high-xq-20261114-3/game.pgn&ply=end`,
  ], { cwd: ROOT, stdio: 'pipe' });

  for (const name of ['intro', 'open', 'mid', 'mate', 'sum', 'sculpted', 'xq']) {
    const j = JSON.parse(readFileSync(join(shotDir, `${name}.json`), 'utf8'));
    assert.equal(j.assertions.ok, true, `${name}: ${j.assertions.failures.join('; ')}`);
  }
  assert.equal(JSON.parse(readFileSync(join(shotDir, 'mid.json'), 'utf8')).theme, 'broadcast');
  assert.equal(JSON.parse(readFileSync(join(shotDir, 'xq.json'), 'utf8')).theme, 'broadcast');
});

// ---------------------------------------------------------------- 短切片真实录屏验证
const FFMPEG = resolveFfmpeg();
const FFPROBE = resolveFfprobe(FFMPEG);
let recSkip = skip;
if (!recSkip) {
  try { accessSync(FFMPEG, constants.X_OK); accessSync(FFPROBE, constants.X_OK); }
  catch { recSkip = `没有 ffmpeg / ffprobe（${FFMPEG}）`; }
}

function moovFirst(file) {
  const fd = openSync(file, 'r');
  try {
    const buf = Buffer.alloc(8);
    for (let pos = 0; ;) {
      if (readSync(fd, buf, 0, 8, pos) < 8) return false;
      const type = buf.toString('latin1', 4, 8);
      if (type === 'moov') return true;
      if (type === 'mdat') return false;
      pos += buf.readUInt32BE(0);
    }
  } finally { closeSync(fd); }
}

test('短切片真实录屏（国象广播暗场默认）：/rec/<i>/analysis.jsonl、首局 intro 仅 1 张 PNG、编码规格与音画同步', { skip: recSkip }, async () => {
  // 截取 runs/neon-xhigh-vs-astra63-max-20261217-2 的前 6 半回合（含吃子 + 真实 analysis.jsonl）组成 2 局短连播
  const srcAna = readFileSync(join(ROOT, 'runs', 'neon-xhigh-vs-astra63-max-20261217-2', 'analysis.jsonl'), 'utf8')
    .trim().split('\n').slice(0, 6).join('\n') + '\n';
  const slicePgn1 = [
    '[Event "Broadcast Slice 1"]',
    '[White "agy:gemini-4-neon"]',
    '[Black "codex:gpt-6.3-astra"]',
    '[WhiteEffort "xhigh"]',
    '[BlackEffort "max"]',
    '[Result "0-1"]',
    '[Termination "将死"]',
    '',
    '1. e4 c5 2. Nf3 d6 3. d4 cxd4 0-1',
    '',
  ].join('\n');
  const slicePgn2 = [
    '[Event "Broadcast Slice 2"]',
    '[White "codex:gpt-6.3-astra"]',
    '[Black "agy:gemini-4-neon"]',
    '[WhiteEffort "max"]',
    '[BlackEffort "xhigh"]',
    '[Result "0-1"]',
    '[Termination "将死"]',
    '',
    '1. f3 e5 2. g4 Qh4# 0-1',
    '',
  ].join('\n');

  const g1 = join(TMP, 'slice-g1');
  const g2 = join(TMP, 'slice-g2');
  mkdirSync(g1, { recursive: true });
  mkdirSync(g2, { recursive: true });
  writeFileSync(join(g1, 'game.pgn'), slicePgn1);
  writeFileSync(join(g1, 'analysis.jsonl'), srcAna);
  writeFileSync(join(g2, 'game.pgn'), slicePgn2);

  // 确认 buildRecFiles 为第 1 局挂载 /rec/1/analysis.jsonl 内存快照，第 2 局无分析不挂载
  const wl = rec.buildRecFiles([join(g1, 'game.pgn'), join(g2, 'game.pgn')]);
  assert.ok(Buffer.isBuffer(wl.files['/rec/1/analysis.jsonl']?.buf));
  assert.equal('/rec/2/analysis.jsonl' in wl.files, false);

  const outMp4 = join(TMP, 'broadcast-slice.mp4');
  const r = await rec.record({
    inputs: [g1, g2],
    out: outMp4,
    params: { introhold: '0.4', openhold: '0.2', gap: '0.5', anim: '0.3', resulthold: '0.3', summaryhold: '0.5' },
    ffmpeg: FFMPEG,
  }, () => {});

  // 核对序列：intro 仅在首局出现 1 次（anim=0）
  assert.equal(r.cells[0].kind, 'intro');
  assert.equal(r.cells[0].anim, 0);
  assert.equal(r.cells.filter((c) => c.kind === 'intro').length, 1);
  assert.equal(r.cells.at(-1).kind, 'end');

  // 静止帧复用 PNG 数量严格精确：
  // 1 (intro) + G1(1 open + 6*(9 anim + 1 hold) + 1 result) + G2(1 open + 4*(9 anim + 1 hold) + 1 result) + 1 (summary) = 106
  const wantShots = 1 + (1 + 6 * 10 + 1) + (1 + 4 * 10 + 1) + 1;
  assert.equal(r.shots, wantShots);

  // 核对 ffprobe 视频与音频规格
  const j = JSON.parse(execFileSync(FFPROBE, [
    '-v', 'error', '-show_entries',
    'stream=codec_type,codec_name,profile,pix_fmt,width,height,r_frame_rate,avg_frame_rate,color_range,color_space,sample_rate,channels,duration:format=duration',
    '-of', 'json', outMp4,
  ], { encoding: 'utf8' }));
  const v = j.streams.find((s) => s.codec_type === 'video');
  const a = j.streams.find((s) => s.codec_type === 'audio');
  assert.equal(v.codec_name, 'h264');
  assert.equal(v.profile, 'High');
  assert.equal(v.pix_fmt, 'yuv420p');
  assert.equal(v.color_range, 'tv');
  assert.equal(v.color_space, 'bt709');
  assert.deepEqual([v.width, v.height], [1080, 1440]);
  assert.equal(v.r_frame_rate, '30/1');
  assert.equal(v.avg_frame_rate, '30/1');
  assert.equal(moovFirst(outMp4), true);

  const wantSec = 0.4 + (0.2 + 6 * 0.5 + 0.3) + (0.2 + 4 * 0.5 + 0.3) + 0.5;
  assert.ok(Math.abs(Number(j.format.duration) - wantSec) < 1 / 30);
  assert.equal(a.codec_name, 'aac');
  assert.equal(a.sample_rate, '48000');
  assert.equal(a.channels, 1);
  assert.ok(Math.abs(Number(a.duration) - wantSec) < 1 / 30);

  // 核对音画同步：第 1 步落子声在 intro(0.4) + open(0.2) + anim(0.3) = 0.9s
  assert.ok(Math.abs(r.sounds[0].t - 0.9) < 1e-9);
  assert.equal(r.sounds[5].sound, 'capture'); // 3... cxd4
});

test('棋手条 .think 防抖、零 +0 闪动、上下累计右缘对齐与无增量/引擎降级（compact / wide / mobile）', { skip }, async () => {
  // 1) .compact (540×720)、.wide (1440×900)、.mobile (390×844 默认与 eval=1) 中英文：
  //    同宽段 .think-main.x 与 .eval-readout.right/.x 零跳动，绝不渲染 +0，上下累计右缘严格对齐
  const shapeKey = (s) => s.replace(/\d/g, '0');
  const thinkModes = [
    ['compact', 'layout=compact', { viewport: { width: 540, height: 720 } }, 80],
    ['wide', '', { viewport: { width: 1440, height: 900 } }, 40],
    ['mobile', '', { viewport: { width: 390, height: 844 }, isMobile: true }, 40],
    ['mobile-eval', 'eval=1', { viewport: { width: 390, height: 844 }, isMobile: true }, 40],
  ];
  for (const [modeLabel, extraQuery, pageOpts, maxPly] of thinkModes) {
    const wantMode = modeLabel.startsWith('mobile') ? 'mobile' : modeLabel;
    for (const lang of ['zh', 'en']) {
      const q = `${extraQuery ? `${extraQuery}&` : ''}lang=${lang}&files=/runs/opus56-xhigh-vs-astra63-max-20261230-1&ply=0`;
      await withPage(q, async (page) => {
        assert.equal(await page.evaluate((cls) => document.getElementById('stage').classList.contains(cls), wantMode), true, `${modeLabel}-${lang}`);
        let prev = { top: null, bot: null };
        for (let p = 0; p <= maxPly; p++) {
          await page.evaluate((ply) => window.viewer.show(0, ply), p);
          const cur = await page.evaluate(() => {
            const read = (sel) => {
              const b = document.querySelector(sel);
              const main = b.querySelector('.think-main');
              const tot = b.querySelector('.think-total');
              const del = b.querySelector('.delta');
              const ev = b.querySelector('.eval-readout');
              const evRect = ev ? ev.getBoundingClientRect() : null;
              return {
                totalText: tot?.textContent || '',
                mainX: main ? main.getBoundingClientRect().x : null,
                mainRight: main ? main.getBoundingClientRect().right : null,
                deltaText: del ? del.textContent : null,
                hasEmptyDelta: Boolean(del && !del.textContent.trim()),
                evalX: evRect ? evRect.x : null,
                evalRight: evRect ? evRect.right : null,
              };
            };
            return { top: read('#bar-top'), bot: read('#bar-bottom') };
          });
          assert.ok(Math.abs(cur.top.mainRight - cur.bot.mainRight) <= 0.5, `${modeLabel} ${lang} ply=${p} 上下累计右缘未对齐`);
          for (const k of ['top', 'bot']) {
            assert.notEqual(cur[k].deltaText, '+0', `${modeLabel} ${lang} ply=${p} ${k} 不得渲染 +0`);
            assert.equal(cur[k].hasEmptyDelta, false, `${modeLabel} ${lang} ply=${p} ${k} 不得渲染空 .delta`);
            if (prev[k] && shapeKey(cur[k].totalText) === shapeKey(prev[k].totalText)) {
              assert.ok(Math.abs(cur[k].mainX - prev[k].mainX) <= 0.5, `${modeLabel} ${lang} ply=${p} ${k} .think-main.x 跳动`);
              if (cur[k].evalRight !== null && prev[k].evalRight !== null) {
                assert.ok(Math.abs(cur[k].evalRight - prev[k].evalRight) <= 0.5, `${modeLabel} ${lang} ply=${p} ${k} .eval-readout.right 跳动`);
              }
              if (cur[k].evalX !== null && prev[k].evalX !== null) {
                assert.ok(Math.abs(cur[k].evalX - prev[k].evalX) <= 0.5, `${modeLabel} ${lang} ply=${p} ${k} .eval-readout.x 跳动`);
              }
            }
          }
          prev = cur;
        }
      }, pageOpts);
    }
  }

  // 2) 单边全零对手有正增量（xq_carbon）：黑方无 +0 且与红方共享双轨右缘对齐
  await withPage('layout=compact&files=/runs/carbon-vs-agy-opus-high-xq-20261114-2&ply=2', async (page) => {
    const xq = await page.evaluate(() => ({
      topDelta: document.querySelector('#bar-top .delta'),
      topNoSlot: document.querySelector('#bar-top .think')?.classList.contains('no-delta-slot'),
      topRight: document.querySelector('#bar-top .think-main')?.getBoundingClientRect().right,
      botRight: document.querySelector('#bar-bottom .think-main')?.getBoundingClientRect().right,
    }));
    assert.equal(xq.topDelta, null);
    assert.equal(xq.topNoSlot, false);
    assert.ok(Math.abs(xq.topRight - xq.botRight) <= 0.5);
  });

  // 3) 引擎对局（Maia 1900）：引擎方整块不渲染 .think
  await withPage('layout=compact&files=/runs/zc/maia-1900-s1-w&ply=20', async (page) => {
    assert.equal(await page.evaluate(() => document.querySelector('#bar-top .think')), null);
    assert.ok(await page.evaluate(() => Boolean(document.querySelector('#bar-bottom .think'))));
  });

  // 4) 双方均无正增量（全 [%think 0]）：启用 .no-delta-slot 省去右轨
  const zeroPgn = '[White "claude:opus"]\n[Black "codex:astra"]\n\n1. e4 { [%think 0] } 1... e5 { [%think 0] } 1/2-1/2\n';
  await withPage('layout=compact&files=/zero.pgn&ply=2', async (page) => {
    const z = await page.evaluate(() => ({
      topNoSlot: document.querySelector('#bar-top .think')?.classList.contains('no-delta-slot'),
      botNoSlot: document.querySelector('#bar-bottom .think')?.classList.contains('no-delta-slot'),
      deltas: document.querySelectorAll('.bar .delta').length,
    }));
    assert.deepEqual(z, { topNoSlot: true, botNoSlot: true, deltas: 0 });
  }, { files: { '/zero.pgn': { type: 'text/plain; charset=utf-8', buf: Buffer.from(zeroPgn, 'utf8') } } });

  // 5) 黑先 FEN 极限局（layout-extreme-chess.pgn G11）：黑先累计归属正确且 +100k 不截断
  await withPage(`layout=compact&lang=en&files=${FIX}layout-extreme-chess.pgn&game=11&ply=1`, async (page) => {
    const g11p1 = await page.evaluate(() => ({
      topTotal: document.querySelector('#bar-top .think-total')?.textContent,
      topDelta: document.querySelector('#bar-top .delta')?.textContent,
      botTotal: document.querySelector('#bar-bottom .think-total')?.textContent,
      botDelta: document.querySelector('#bar-bottom .delta'),
    }));
    assert.equal(g11p1.topTotal, '877k');
    assert.equal(g11p1.topDelta, '+877k');
    assert.equal(g11p1.botTotal, '0');
    assert.equal(g11p1.botDelta, null);
  });
});

after(async () => {
  await browser?.close();
  rmSync(TMP, { recursive: true, force: true });
});
