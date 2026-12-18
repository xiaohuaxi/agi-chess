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
  try { browser = await pw.chromium.launch({ executablePath: resolveChromium(undefined, pw) }); }
  catch (e) { skip = `起不来浏览器：${e.message.split('\n')[0]}`; }
}
if (process.env.VIEWER_REQUIRE_BROWSER === '1' && skip) throw new Error(skip);

async function withPage(query, fn, { viewport = { width: 540, height: 720 }, isMobile = false, files = {} } = {}) {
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

  // 中国象棋保持原貌、零回归（带与不带遗留 ?theme=classic 100% 等价）
  const xqMatePath = '/runs/carbon-vs-agy-opus-high-xq-20261114-3/game.pgn';
  let classicXqSnap;
  await withPage(`layout=compact&theme=classic&files=${xqMatePath}&ply=end`, async (page) => {
    classicXqSnap = await page.evaluate(() => ({
      cls: document.documentElement.classList.contains('theme-broadcast'),
      evalHidden: document.getElementById('eval-bar').hidden,
      topName: document.querySelector('#bar-top .name')?.textContent,
      botName: document.querySelector('#bar-bottom .name')?.textContent,
      topMv: document.querySelector('#bar-top .mv')?.textContent,
      botMv: document.querySelector('#bar-bottom .mv')?.textContent,
      tags: [...document.querySelectorAll('.bar .move .tag')].map((e) => [e.textContent, e.classList.contains('tag-mate')]),
    }));
    assert.equal(classicXqSnap.cls, false);
    assert.equal(classicXqSnap.tags[0]?.[0], '将军');
    assert.equal(classicXqSnap.tags[0]?.[1], false);
  });
  await withPage(`layout=compact&files=${xqMatePath}&ply=end`, async (page) => {
    const bcXqSnap = await page.evaluate(() => ({
      cls: document.documentElement.classList.contains('theme-broadcast'),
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
  assert.equal(JSON.parse(readFileSync(join(shotDir, 'xq.json'), 'utf8')).theme, 'classic');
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

after(async () => {
  await browser?.close();
  rmSync(TMP, { recursive: true, force: true });
});
