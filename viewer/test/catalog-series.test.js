// 二期新增功能全套测试：
// 1. build-catalog.mjs --check 零漂移校验、220 盘（217 完赛 + 3 未完探索）/ 番棋金标与负面护栏断言；
// 2. og-card.png 1200×628 尺寸校验；
// 3. 逐着引擎评分先手视角换算、最佳着（国象 SAN 含升变、中象四字记谱与 WXF）及 24 条实盘 ⚠ 通道告警无损分段；
// 4. /agi-chess/ 空根子路径下 index / series / catalog 三页互跳、未完局全链路（wide/mobile/compact、中英、静音、多盘无 0 分）、返回状态保活与零横向溢出。
import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  aggregateMatchGroup,
  buildCatalogObject,
  collectAllowedUnfinished,
  serializeCatalog,
  validateGameResult,
} from '../build-catalog.mjs';
import { buildPages } from '../build-pages.mjs';
import { hasCjk } from '../lib/i18n.js';
import { formatStepEval, splitWarnings } from '../lib/panel.js';
import { decodeText, moveNote, parsePgn } from '../lib/pgn.js';
import { loadGamesWithAnalysis } from '../lib/replay.js';
import { resolveChromium, serve } from '../serve.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');

test('build-catalog.mjs：内存重算与入库 catalog-data.json 逐字节一致，220 盘（217 完赛 + 3 未完探索）分类与番棋金标精确匹配', () => {
  const checkedIn = readFileSync(join(ROOT, 'viewer', 'lib', 'catalog-data.json'), 'utf8');
  assert.equal(serializeCatalog(), checkedIn, 'catalog-data.json 与现场重算不一致');

  const out = execFileSync(process.execPath, [join(ROOT, 'viewer', 'build-catalog.mjs'), '--check'], {
    cwd: ROOT,
    encoding: 'utf8',
  });
  assert.match(out, /Catalog check passed: 220 games \(217 finished, 3 unfinished\), 17 symmetric series, 12 exploratory groups/);

  const data = buildCatalogObject();
  assert.deepEqual(data.counts, {
    total: 220,
    finished: 217,
    unfinished: 3,
    chess: 132,
    xiangqi: 88,
    h2h: 92,
    h2hFinished: 89,
    engine: 128,
    vsEngineOnly: 126,
    vsRandom: 2,
    analyzed: 219,
  });
  assert.equal(data.series.length, 17);
  assert.equal(data.exploratory.length, 12);
  const ab = data.exploratory.find((e) => e.id === 'control-ab-astra63-json-schema-ch-20261231');
  assert.deepEqual([ab.scoreA, ab.scoreB, ab.acplA, ab.acplB, ab.blundersA, ab.blundersB, ab.aFirst.pts, ab.aSecond.pts], [3.5, 0.5, 21.4, 33.2, 4, 5, 2, 1.5]);
  assert.deepEqual(ab.games.map((g) => g.aSide), ['w', 'b', 'w', 'b']);
  assert.deepEqual(
    data.roundRobin.chess20261119.standings.map((s) => [s.shortLabel, s.pts, s.losses]),
    [['Neon xhigh', 6, 2], ['Astra 6.2 max', 5, 3], ['Carbon high', 1, 7]],
  );
  // 校验 carbon-high-vs-astra-max-20261119 按 PGN 头与颜色键正确聚合（未因摘要旧名 codex:astra 漏算）
  const ca = data.series.find((s) => s.id === 'carbon-vs-astra62-20261119');
  assert.deepEqual([ca.scoreA, ca.scoreB, ca.acplA, ca.acplB, ca.blundersA, ca.blundersB], [1, 3, 45.1, 35.8, 14, 8]);

  // 校验 2 组未完探索聚合：无比分（null）、不混完赛、ACPL/恶手仍按已完成步加权聚合
  const expUnf = data.exploratory.filter((e) => e.unfinished);
  assert.equal(expUnf.length, 2);
  for (const e of expUnf) {
    assert.equal(e.scoreA, null);
    assert.equal(e.scoreB, null);
    assert.equal(e.completedCount, 0);
    assert.equal(e.unfinishedCount, e.gamesCount);
    assert.ok(typeof e.acplA === 'number' && typeof e.acplB === 'number');
    assert.ok(e.games.every((gm) => gm.aScore === null && gm.finished === false && gm.result === '*'));
  }
});

test('build-catalog.mjs 负面护栏：未授权 *、截断 PGN、缺 Termination、缺英文映射、主榜含未完与混合组均立即报错', () => {
  const allowed = new Set(['runs/demo-unfinished-1', 'runs/demo-unfinished-2']);
  const ruleUnf = { subcat: 'unfinished' };
  const ruleH2h = { subcat: 'h2h' };
  const okMoves = [{ text: 'e4', nags: [], comments: [] }];

  // 1) 未授权 *（不在白名单）
  assert.throws(() => validateGameResult({
    relPgn: 'runs/rogue/game.pgn',
    dir: 'runs/rogue',
    g: { result: '*', tags: { Result: '*', Termination: '白方思考量过大触及 5 小时额度上限' }, moves: okMoves },
    rule: ruleUnf,
    allowedUnfinished: allowed,
  }), /不在 exploratory\.unfinished 白名单中/);

  // 2) 缺正文 Result 或头尾 Result 不一致（截断 PGN）
  assert.throws(() => validateGameResult({
    relPgn: 'runs/trunc/game.pgn',
    dir: 'runs/trunc',
    g: { result: null, tags: { Result: '1-0', Termination: '将死' }, moves: okMoves },
    rule: ruleH2h,
    allowedUnfinished: allowed,
  }), /头尾 Result 缺失或不一致/);
  assert.throws(() => validateGameResult({
    relPgn: 'runs/mismatch/game.pgn',
    dir: 'runs/mismatch',
    g: { result: '1-0', tags: { Result: '*', Termination: '将死' }, moves: okMoves },
    rule: ruleH2h,
    allowedUnfinished: allowed,
  }), /头尾 Result 缺失或不一致/);

  // 3) * 缺 Termination
  assert.throws(() => validateGameResult({
    relPgn: 'runs/demo-unfinished-1/game.pgn',
    dir: 'runs/demo-unfinished-1',
    g: { result: '*', tags: { Result: '*' }, moves: okMoves },
    rule: ruleUnf,
    allowedUnfinished: allowed,
  }), /缺少有效的 Termination/);

  // 4) * 的 Termination 缺少无 CJK 英文映射
  assert.throws(() => validateGameResult({
    relPgn: 'runs/demo-unfinished-1/game.pgn',
    dir: 'runs/demo-unfinished-1',
    g: { result: '*', tags: { Result: '*', Termination: '未知中文停盘原因' }, moves: okMoves },
    rule: ruleUnf,
    allowedUnfinished: allowed,
  }), /缺少无 CJK 英文映射/);

  // 5) * 的 batchRule.subcat 非 unfinished，以及已完赛却仍在白名单或 subcat=unfinished 中
  assert.throws(() => validateGameResult({
    relPgn: 'runs/demo-unfinished-1/game.pgn',
    dir: 'runs/demo-unfinished-1',
    g: { result: '*', tags: { Result: '*', Termination: '白方思考量过大触及 5 小时额度上限' }, moves: okMoves },
    rule: ruleH2h,
    allowedUnfinished: allowed,
  }), /subcat 须为 unfinished/);
  assert.throws(() => validateGameResult({
    relPgn: 'runs/demo-unfinished-1/game.pgn',
    dir: 'runs/demo-unfinished-1',
    g: { result: '1-0', tags: { Result: '1-0', Termination: '将死' }, moves: okMoves },
    rule: ruleUnf,
    allowedUnfinished: allowed,
  }), /已完赛 .*仍在未完白名单/);

  // 6) series 严禁标记 unfinished: true 或引用未完白名单目录
  assert.throws(() => collectAllowedUnfinished({
    series: [{ id: 'bad-series', unfinished: true, files: ['runs/a'] }],
    exploratory: [],
  }), /严禁标记 unfinished/);
  assert.throws(() => collectAllowedUnfinished({
    series: [{ id: 'bad-series-ref', files: ['runs/demo-unfinished-1'] }],
    exploratory: [{ id: 'exp-u', unfinished: true, files: ['runs/demo-unfinished-1'] }],
  }), /严禁引用未完白名单目录/);

  // 7) aggregateMatchGroup：禁止 series 含 *、禁止同组混装完赛与未完
  const mkEntry = (dir, result) => ({
    dir,
    variant: 'chess',
    cat: 'h2h',
    result,
    finished: result !== '*',
    plies: 20,
    analyzed: true,
    w: { raw: 'claude:opus', name: 'Claude Opus', labelZh: 'Claude Opus', labelEn: 'Claude Opus', effort: 'max', plies: 10, acpl: 20, blunders: 0 },
    b: { raw: 'codex:gpt-6.3-astra', name: 'GPT-6.3 Astra', labelZh: 'GPT-6.3 Astra', labelEn: 'GPT-6.3 Astra', effort: 'max', plies: 10, acpl: 30, blunders: 1 },
  });
  const gameByDir = new Map([
    ['runs/demo-fin', mkEntry('runs/demo-fin', '1-0')],
    ['runs/demo-unfinished-1', mkEntry('runs/demo-unfinished-1', '*')],
  ]);
  const baseDef = {
    id: 'mix-test',
    variant: 'chess',
    date: '2026-12-30',
    lang: 'en',
    sideA: { raw: 'claude:opus', effort: 'max' },
    sideB: { raw: 'codex:gpt-6.3-astra', effort: 'max' },
    report: 'docs/results/demo.md',
  };
  assert.throws(() => aggregateMatchGroup(
    { ...baseDef, files: ['runs/demo-unfinished-1'] },
    { isExploratory: false, gameByDir, coveredH2h: new Set(), meta: { repoBlobBase: 'https://example.com/' } },
  ), /严禁包含未完局/);
  assert.throws(() => aggregateMatchGroup(
    { ...baseDef, unfinished: true, files: ['runs/demo-fin', 'runs/demo-unfinished-1'] },
    { isExploratory: true, gameByDir, coveredH2h: new Set(), meta: { repoBlobBase: 'https://example.com/' } },
  ), /严禁混装完赛局/);
});

test('og-card.png：PNG 签名有效且严格为 1200×628（1.91:1）', () => {
  const buf = readFileSync(join(ROOT, 'viewer', 'og-card.png'));
  assert.equal(buf.readUInt32BE(0), 0x89504e47);
  const w = buf.readUInt32BE(16), h = buf.readUInt32BE(20);
  assert.deepEqual([w, h], [1200, 628]);
});

test('逐着引擎评估换算与最佳着转换：实盘黄金断言、国象升变、杀棋符号与终局步去冗余', () => {
  const loadRun = (relDir) => {
    const pgn = decodeText(readFileSync(join(ROOT, relDir, 'game.pgn')));
    const ana = decodeText(readFileSync(join(ROOT, relDir, 'analysis.jsonl')));
    return loadGamesWithAnalysis([
      { name: `${relDir}/game.pgn`, text: pgn },
      { name: `${relDir}/analysis.jsonl`, text: ana },
    ])[0];
  };

  // 黄金断言 1：国象黑方走子恶手 20...Re8??（ply=40）
  const g1 = loadRun('runs/neon-xhigh-vs-carbon-high-20261119');
  const st40 = g1.rep.steps[39];
  assert.equal(st40.eval.best, 'f8g7');
  assert.equal(st40.eval.played_best, false);
  assert.deepEqual(formatStepEval(st40, false, 'en'), {
    scoreLabel: 'White eval',
    score: '+1.02 → +4.10',
    wpLabel: 'White win%',
    wp: '59.3% → 81.9%',
    bestLabel: 'Best',
    best: 'Kg7',
  });

  // 终局将死步（36.Qd8#，after="end +1", played_best=true）不重复渲染终局评分箭头
  assert.equal(formatStepEval(g1.rep.steps.at(-1), false, 'en'), null);

  // 黄金断言 2：中象红方走子恶手 5.车九平八??（ply=9）
  const g2 = loadRun('runs/carbon-vs-agy-opus-high-xq-20261114-3');
  const st9 = g2.rep.steps[8];
  assert.deepEqual(formatStepEval(st9, true, 'zh'), {
    scoreLabel: '红方评分',
    score: '0 → -469 cp',
    wpLabel: '白方胜率',
    wp: null,
    bestLabel: '最佳着',
    best: '车二进六',
  });
  assert.deepEqual(formatStepEval(st9, true, 'en'), {
    scoreLabel: 'Red eval',
    score: '0 → -469 cp',
    wpLabel: 'White win%',
    wp: null,
    bestLabel: 'Best',
    best: 'R2+6',
  });

  // 国象 5 字符升变最佳着转换（d7d8r -> d8=R#）
  const gProm = loadRun('runs/zc/maia-1900-s2-b');
  const st87 = gProm.rep.steps[86];
  assert.equal(st87.eval.best, 'd7d8r');
  assert.equal(formatStepEval(st87, false, 'en').best, 'd8=R#');

  // 杀棋分数先手固定视角符号翻转：黑走（side='b'），走前黑有 3 步杀 -> -M3，走后反被白 2 步杀 -> +M2
  const mateMock = formatStepEval({
    side: 'b',
    eval: { before: 'mate 3', after: 'mate -2', wp_before: 97.5, wp_after: 2.5, best: 'a8a1', played_best: false, bestSan: 'Ra1#' },
  }, false, 'en');
  assert.equal(mateMock.score, '-M3 → +M2');
  assert.equal(mateMock.wp, '2.5% → 97.5%');
  assert.equal(mateMock.best, 'Ra1#');
});

test('splitWarnings：全仓 24 条含 ⚠ 实盘评注 100% 识别且前后正常理由逐字无损还原', () => {
  const pgns = execFileSync('git', ['ls-files', '-z', 'runs/'], { cwd: ROOT, maxBuffer: 16 * 1024 * 1024 })
    .toString('utf8')
    .split('\0')
    .filter((f) => /^runs\/(?!quiz-).+\/game\.pgn$/.test(f))
    .sort();

  let hitMoves = 0, hitWarns = 0;
  for (const rel of pgns) {
    const [g] = parsePgn(decodeText(readFileSync(join(ROOT, rel))));
    g.moves.forEach((m, i) => {
      const txt = moveNote(m).text;
      if (!txt.includes('⚠')) return;
      hitMoves++;
      const segs = splitWarnings(txt);
      const warns = segs.filter((s) => s.warn);
      const bodies = segs.filter((s) => !s.warn);
      hitWarns += warns.length;
      assert.ok(warns.length >= 1, `${rel} ply=${i + 1} 未拆出通道告警`);
      assert.ok(bodies.length >= 1, `${rel} ply=${i + 1} 误吞正常理由`);
      assert.equal(segs.map((s) => s.text).join(' '), txt, `${rel} ply=${i + 1} 还原不一致`);
    });
  }
  assert.equal(hitMoves, 24);
  assert.equal(hitWarns, 27);

  // 未知 ⚠ 字符保持在普通正文中原样显示，绝不盲切
  assert.deepEqual(splitWarnings('注意 ⚠ 王翼空虚'), [{ warn: false, text: '注意 ⚠ 王翼空虚' }]);
});

// ---------------------------------------------------------------- 浏览器端到端（/agi-chess/ 空根子路径）
let pw = null;
try { pw = await import('playwright-core'); } catch { /* 未装开发依赖 */ }
let browser = null, skip = pw ? false : '没有 playwright-core（cd viewer && npm ci）';
if (pw) {
  try { browser = await pw.chromium.launch({ executablePath: resolveChromium(undefined, pw) }); }
  catch (e) { skip = `起不来浏览器：${e.message.split('\n')[0]}`; }
}
if (process.env.VIEWER_REQUIRE_BROWSER === '1' && skip) throw new Error(skip);

async function collectUiTexts(page) {
  return page.evaluate(() => {
    const out = [];
    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) {
      const e = n.parentElement;
      if (!n.textContent.trim() || !e || e.closest('.xq-piece, .xq-file, #s-note .why, #s-note .raw, .lang-switch, script')) continue;
      if (!e.getClientRects().length) continue;
      out.push(n.textContent.trim());
    }
    for (const e of document.querySelectorAll('input[placeholder], [aria-label], [title], option')) {
      if (e.placeholder) out.push(e.placeholder);
      const al = e.getAttribute('aria-label');
      if (al) out.push(al);
      if (e.title) out.push(e.title);
      if (e.tagName === 'OPTION') out.push(e.textContent.trim());
    }
    out.push(document.title);
    return out;
  });
}

async function checkNoOverflow(page, label) {
  const ov = await page.evaluate(() => {
    const bad = [];
    if (document.documentElement.scrollWidth > window.innerWidth) {
      bad.push(`doc:${document.documentElement.scrollWidth}>${window.innerWidth}`);
    }
    for (const e of document.querySelectorAll('#top-header, #app > *, #app .s-card, #app .cat-row')) {
      if (e.scrollWidth > e.clientWidth + 1) {
        bad.push(`${e.tagName}.${e.className}:${e.scrollWidth}>${e.clientWidth}`);
      }
    }
    return bad.slice(0, 5);
  });
  assert.deepEqual(ov, [], `${label} 横向溢出: ${ov.join(', ')}`);
}

test('/agi-chess/ 子路径三页全链路：英文零 CJK、手机窄屏零溢出、引擎评分/告警块渲染、翻步与切语言保留返回上下文', { skip }, async () => {
  const tmp = mkdtempSync(join(tmpdir(), 'viewer-p2-e2e-'));
  const emptyRoot = join(tmp, 'empty');
  const siteDir = join(tmp, '_site');
  mkdirSync(emptyRoot, { recursive: true });
  buildPages(siteDir);

  const server = await serve(emptyRoot, { '/agi-chess/': siteDir });
  const ctx = await browser.newContext({ viewport: { width: 375, height: 667 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));

  try {
    const base = `http://127.0.0.1:${server.port}/agi-chess/`;

    // 1) 新首页 index.html?lang=en（<h1> 品牌标题 + 三页顶栏 + 375×667 首屏 6 代表局完整可见 + 零 CJK）
    await page.goto(`${base}?lang=en`);
    await page.evaluate(() => window.viewer.ready);
    const homeInfo = await page.evaluate(() => ({
      h1Text: document.querySelector('#hint h1.h-brand')?.textContent || '',
      navCount: document.querySelectorAll('#hint .h-topbar .nav-pill').length,
      lastLinkBottom: [...document.querySelectorAll('#hint .h-link')].at(-1)?.getBoundingClientRect().bottom ?? Infinity,
    }));
    assert.equal(homeInfo.h1Text, 'agi-chess · Game Viewer');
    assert.equal(homeInfo.navCount, 4);
    assert.ok(homeInfo.lastLinkBottom <= 667, `lastLinkBottom ${homeInfo.lastLinkBottom} > 667`);
    assert.deepEqual((await collectUiTexts(page)).filter(hasCjk), []);
    await checkNoOverflow(page, 'home-375');

    // 2) series.html?lang=en（国象 + 展开 <details> + 切中象 + 展开 <details> 全部零 CJK 零溢出，且单局胶囊显示 W/L/D）
    await page.goto(`${base}series.html?lang=en`);
    await page.evaluate(() => window.pageReady);
    assert.equal(await page.evaluate(() => document.querySelector('meta[property="og:image"]')?.content.endsWith('/og-card.png')), true);
    const firstCardRes = await page.evaluate(() => [...document.querySelectorAll('.s-card')[0].querySelectorAll('.g-pill .g-res')].map((e) => e.textContent));
    assert.deepEqual(firstCardRes, ['L', 'L', 'L', 'W']);
    const sixthCardRes = await page.evaluate(() => [...document.querySelectorAll('.s-card')[5].querySelectorAll('.g-pill .g-res')].map((e) => e.textContent));
    assert.deepEqual(sixthCardRes, ['W', 'W', 'L', 'L']);
    await page.click('details.exp-details > summary');
    assert.deepEqual((await collectUiTexts(page)).filter(hasCjk), [], 'series-chess-en CJK');
    await checkNoOverflow(page, 'series-chess-375');

    await page.click('button.seg-btn[data-variant="xiangqi"]');
    await page.click('details.exp-details > summary');
    assert.deepEqual((await collectUiTexts(page)).filter(hasCjk), [], 'series-xq-en CJK');
    await checkNoOverflow(page, 'series-xq-375');

    // 切回国象，验证点击 .btn-play 连播整组（带多盘 files= 与 autoplay=1），再返回验证恶手胶囊
    await page.click('button.seg-btn[data-variant="chess"]');
    await Promise.all([
      page.waitForNavigation(),
      page.click('.s-card a.btn-play'),
    ]);
    await page.evaluate(() => window.viewer.ready);
    const playSeriesState = await page.evaluate(() => {
      const q = new URL(location.href).searchParams;
      return {
        filesCount: (q.get('files') || '').split(',').filter(Boolean).length,
        autoplay: q.get('autoplay'),
        backText: document.querySelector('#s-head .back-link')?.textContent || '',
      };
    });
    assert.equal(playSeriesState.filesCount, 4);
    assert.equal(playSeriesState.autoplay, '1');
    assert.equal(playSeriesState.backText, '← Series Board');

    await Promise.all([
      page.waitForNavigation(),
      page.click('#s-head .back-link'),
    ]);
    await page.evaluate(() => window.pageReady);

    // 点 G1 · 20...Re8?? 恶手胶囊进入读谱页（不带 autoplay=1，精准停在 ply=40，显示引擎评分 + 最佳着 + ← Series Board）
    await Promise.all([
      page.waitForNavigation(),
      page.click('a.b-pill[href*="neon-xhigh-vs-carbon-high-20261119&ply=40"]'),
    ]);
    await page.evaluate(() => window.viewer.ready);
    const readerFromSeries = await page.evaluate(() => ({
      search: location.search,
      curPly: Number(document.querySelector('#s-moves .cur')?.dataset.ply),
      evalText: document.querySelector('#s-note .n-eval')?.textContent || '',
      backText: document.querySelector('#s-head .back-link')?.textContent || '',
      firstSpan: document.querySelector('#s-head span')?.textContent || '',
    }));
    assert.ok(!readerFromSeries.search.includes('autoplay='), readerFromSeries.search);
    assert.equal(readerFromSeries.curPly, 40);
    assert.match(readerFromSeries.evalText, /\+1\.02 → \+4\.10/);
    assert.match(readerFromSeries.evalText, /White win% 59\.3% → 81\.9%/);
    assert.match(readerFromSeries.evalText, /Kg7/);
    assert.equal(readerFromSeries.backText, '← Series Board');
    assert.equal(readerFromSeries.firstSpan, 'Chess');
    assert.deepEqual((await collectUiTexts(page)).filter(hasCjk), [], 'reader-eval-en CJK');

    // 手动翻步触发 replaceState 后仍保留 ← Series Board；切换中文后变为 ← 对阵榜；点击成功返回 series.html
    await page.tap('#s-ctrl [data-act="next"]');
    await page.waitForFunction(() => new URL(location.href).searchParams.get('ply') === '41');
    await new Promise((ok) => setTimeout(ok, 220));
    assert.equal(await page.evaluate(() => document.querySelector('#s-head .back-link')?.textContent), '← Series Board');

    await Promise.all([
      page.waitForNavigation(),
      page.click('#s-head a.lang-switch'),
    ]);
    await page.evaluate(() => window.viewer.ready);
    assert.equal(await page.evaluate(() => document.querySelector('#s-head .back-link')?.textContent), '← 对阵榜');

    await Promise.all([
      page.waitForNavigation(),
      page.click('#s-head .back-link'),
    ]);
    await page.evaluate(() => window.pageReady);
    assert.match(page.url(), /\/agi-chess\/series\.html$/);
    const zhFirstCardRes = await page.evaluate(() => [...document.querySelectorAll('.s-card')[0].querySelectorAll('.g-pill .g-res')].map((e) => e.textContent));
    assert.deepEqual(zhFirstCardRes, ['负', '负', '负', '胜']);
    const zhSixthCardRes = await page.evaluate(() => [...document.querySelectorAll('.s-card')[5].querySelectorAll('.g-pill .g-res')].map((e) => e.textContent));
    assert.deepEqual(zhSixthCardRes, ['胜', '胜', '负', '负']);

    // 3) 从锚点卡一键跳入 catalog.html?batch=zc，再测 catalog.html?lang=en 全量筛选、关键词搜索、排序与返回目录
    await Promise.all([
      page.waitForNavigation(),
      page.click('.anchor-card a.btn-outline'),
    ]);
    await page.evaluate(() => window.pageReady);
    assert.equal(await page.evaluate(() => document.querySelectorAll('.cat-row').length), 30);

    await page.goto(`${base}catalog.html?lang=en`);
    await page.evaluate(() => window.pageReady);
    assert.equal(await page.evaluate(() => document.querySelectorAll('.cat-row').length), 220);
    assert.deepEqual((await collectUiTexts(page)).filter(hasCjk), [], 'catalog-en CJK');
    await checkNoOverflow(page, 'catalog-375');

    // 验证统一对外显示名：无重复 -high +high、无大小写混乱 Claude opus、搜索框短 placeholder 与完整 aria-label
    const catCheck = await page.evaluate(() => {
      const names = [...document.querySelectorAll('.cat-side')].map((e) => e.textContent);
      const inp = document.querySelector('.search-input');
      return {
        dupHigh: names.filter((t) => /-high\s*\+high/i.test(t)),
        lowerOpus: names.filter((t) => t.includes('Claude opus')),
        hasAgyOpus: names.some((t) => t.includes('Claude Opus 5.5 (agy)+high')),
        hasOpus56Cli: names.some((t) => t.includes('Claude Opus 5.6 (CLI)+xhigh')),
        hasArgon: names.some((t) => t.includes('Gemini 4 Argon+high')),
        hasAstra62: names.some((t) => t.includes('GPT-6.2 Astra+max')),
        placeholder: inp.placeholder,
        aria: inp.getAttribute('aria-label'),
      };
    });
    assert.deepEqual(catCheck.dupHigh, []);
    assert.deepEqual(catCheck.lowerOpus, []);
    assert.equal(catCheck.hasAgyOpus, true);
    assert.equal(catCheck.hasOpus56Cli, true);
    assert.equal(catCheck.hasArgon, true);
    assert.equal(catCheck.hasAstra62, true);
    assert.equal(catCheck.placeholder, 'Search players, engines or paths');
    assert.match(catCheck.aria, /maia-1900/);

    // 关键词搜索兼容性：maia-1900 / neon / gpt-6.2-astra / GPT-6.2 Astra / Opus 5.6 全命中
    await page.fill('.search-input', 'maia-1900');
    assert.equal(await page.evaluate(() => document.querySelectorAll('.cat-row').length), 30);
    assert.match(page.url(), /q=maia-1900/);
    await page.fill('.search-input', 'gpt-6.2-astra');
    assert.equal(await page.evaluate(() => document.querySelectorAll('.cat-row').length), 9);
    await page.fill('.search-input', 'GPT-6.2 Astra');
    assert.equal(await page.evaluate(() => document.querySelectorAll('.cat-row').length), 9);
    await page.fill('.search-input', 'neon');
    assert.equal(await page.evaluate(() => document.querySelectorAll('.cat-row').length), 22);
    await page.fill('.search-input', 'Opus 5.6');
    assert.equal(await page.evaluate(() => document.querySelectorAll('.cat-row').length), 15);
    await page.fill('.search-input', 'json-schema');
    assert.equal(await page.evaluate(() => document.querySelectorAll('.cat-row').length), 4);
    await page.click('.clear-btn');
    assert.equal(await page.evaluate(() => document.querySelectorAll('.cat-row').length), 220);

    // 筛选模型互弈 (92) + 快捷胶囊 Neon (22) + 排序步数最多
    await page.click('.filter-row .pill-group:nth-child(2) .f-pill[data-val="h2h"]');
    assert.equal(await page.evaluate(() => document.querySelectorAll('.cat-row').length), 92);
    await page.click('.model-pill[data-val="neon"]');
    assert.equal(await page.evaluate(() => document.querySelectorAll('.cat-row').length), 22);
    await page.selectOption('.sort-select', 'longest');
    const firstDir = await page.evaluate(() => document.querySelector('.cat-row')?.dataset.dir);
    assert.equal(firstDir, 'runs/neon-xhigh-vs-carbon-high-20261119-4');

    // 点击进入该局并验证 ← Catalog 返回保留筛选状态
    await Promise.all([
      page.waitForNavigation(),
      page.click('.cat-row'),
    ]);
    await page.evaluate(() => window.viewer.ready);
    assert.equal(await page.evaluate(() => document.querySelector('#s-head .back-link')?.textContent), '← Catalog');

    await Promise.all([
      page.waitForNavigation(),
      page.click('#s-head .back-link'),
    ]);
    await page.evaluate(() => window.pageReady);
    assert.equal(await page.evaluate(() => document.querySelectorAll('.cat-row').length), 22);
    assert.match(page.url(), /cat=h2h/);
    assert.match(page.url(), /model=neon/);

    // 4) 宽屏首页顶栏与 series.html 顶栏胶囊像素对齐，以及实盘 ⚠ 告警分段渲染核验（neon-xhigh-vs-carbon-high-20261119-2 ply=70）
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto(`${base}?lang=en`);
    await page.evaluate(() => window.viewer.ready);
    const homeNavRects = await page.evaluate(() => ({
      brandLeft: Math.round(document.querySelector('#hint .h-top-brand').getBoundingClientRect().left),
      firstTabLeft: Math.round(document.querySelector('#hint .h-topbar .nav-pill').getBoundingClientRect().left),
      langRight: Math.round(document.querySelector('#hint .h-topbar .lang-switch').getBoundingClientRect().right),
    }));
    await page.goto(`${base}series.html?lang=en`);
    await page.evaluate(() => window.pageReady);
    const seriesNavRects = await page.evaluate(() => ({
      brandLeft: Math.round(document.querySelector('#top-header .p-brand').getBoundingClientRect().left),
      firstTabLeft: Math.round(document.querySelector('#top-header .nav-pill').getBoundingClientRect().left),
      langRight: Math.round(document.querySelector('#top-header .lang-switch').getBoundingClientRect().right),
    }));
    assert.deepEqual(homeNavRects, seriesNavRects);

    await page.goto(`${base}?lang=en&files=runs/neon-xhigh-vs-carbon-high-20261119-2&ply=70`);
    await page.evaluate(() => window.viewer.ready);
    const warnDom = await page.evaluate(() => ({
      warns: document.querySelectorAll('#s-note .why-warn').length,
      bodies: document.querySelectorAll('#s-note .why-body').length,
    }));
    assert.deepEqual(warnDom, { warns: 1, bodies: 2 });
    assert.deepEqual((await collectUiTexts(page)).filter(hasCjk), [], 'warn-ply70-en CJK');

    assert.deepEqual(errors, []);
  } finally {
    await ctx.close();
    await server.close();
    rmSync(tmp, { recursive: true, force: true });
  }
});

test('serve.mjs 本机调试服务：/viewer/catalog/ 与 /viewer/series/ 尾斜杠回退到对应 .html 并保留 query 与 hash', { skip }, async () => {
  const server = await serve(ROOT);
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  try {
    await page.goto(`http://127.0.0.1:${server.port}/viewer/catalog/?q=neon&lang=en#local1`);
    await page.waitForFunction(() => location.pathname === '/viewer/catalog.html');
    await page.evaluate(() => window.pageReady);
    assert.deepEqual(await page.evaluate(() => ({
      pathname: location.pathname,
      q: new URLSearchParams(location.search).get('q'),
      hash: location.hash,
      rows: document.querySelectorAll('.cat-row').length,
    })), { pathname: '/viewer/catalog.html', q: 'neon', hash: '#local1', rows: 22 });

    await page.goto(`http://127.0.0.1:${server.port}/viewer/series/?variant=xiangqi&lang=en#local2`);
    await page.waitForFunction(() => location.pathname === '/viewer/series.html');
    await page.evaluate(() => window.pageReady);
    assert.deepEqual(await page.evaluate(() => ({
      pathname: location.pathname,
      variant: new URLSearchParams(location.search).get('variant'),
      hash: location.hash,
    })), { pathname: '/viewer/series.html', variant: 'xiangqi', hash: '#local2' });
    assert.deepEqual(errors, []);
  } finally {
    await page.close();
    await server.close();
  }
});

test('未完探索局端到端：wide/mobile/compact 双语末步横幅、Eval 非终局、定高着法表、静音、多盘无 0 分、catalog 与 series 展示', { skip }, async () => {
  const server = await serve(ROOT);
  const base = `http://127.0.0.1:${server.port}/viewer/`;

  const UNF1 = 'runs/opus56-max-vs-astra63-max-20261230-1';
  const UNF2 = 'runs/opus56-max-vs-astra63-max-20261230-2';
  const UNF3 = 'runs/neon-xhigh-vs-opus56-max-20261231-1';

  const checkSingleUnfinished = async ({ layout, viewport, isMobile = false, lang, file, wantFirstPct, wantEvalLabel, wantWhy }) => {
    const ctx = await browser.newContext({ viewport, deviceScaleFactor: 2, isMobile, hasTouch: isMobile });
    const page = await ctx.newPage();
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    try {
      const lq = lang === 'en' ? '&lang=en' : '';
      const layoutQ = layout === 'compact' ? '&layout=compact' : layout === 'wide' ? '&layout=wide' : '';
      const evalQ = isMobile ? '&eval=1' : '';
      await page.goto(`${base}?files=${file}&ply=end${lq}${layoutQ}${evalQ}`);
      await page.evaluate(() => window.viewer.ready);

      const snap = await page.evaluate(() => {
        const b = document.getElementById('banner');
        const top = document.getElementById('bar-top');
        const bot = document.getElementById('bar-bottom');
        const endEl = document.querySelector('#s-moves .end');
        const nFinal = document.querySelector('#s-note .n-final');
        const nFinalLbl = nFinal?.previousElementSibling?.textContent || '';
        const evalBar = document.getElementById('eval-bar');
        const readout = document.querySelector('.eval-readout');
        return {
          bannerHidden: b.hidden,
          bannerUnfinished: b.classList.contains('unfinished'),
          bannerSplit: b.classList.contains('split'),
          bannerRes: b.querySelector('.b-head .res')?.textContent || '',
          bannerWhy: b.querySelector('.b-head .why')?.textContent || '',
          hasWinnerRow: !!b.querySelector('.b-name'),
          topActive: top.classList.contains('active'),
          botActive: bot.classList.contains('active'),
          topDone: top.classList.contains('done'),
          botDone: bot.classList.contains('done'),
          winTags: document.querySelectorAll('.bar .win').length,
          evalFirstPct: evalBar?.dataset.firstPct || null,
          evalReadoutText: readout?.textContent || '',
          evalIsTerminalCls: readout?.classList.contains('adv-result') || false,
          nFinalLbl,
          nFinalText: nFinal?.textContent || '',
          playersRes: document.querySelector('#s-players .res')?.textContent || '',
          movesEndText: endEl?.textContent || '',
          movesEndH: endEl ? Math.round(endEl.getBoundingClientRect().height) : null,
          movesEndOverflowY: endEl ? endEl.scrollHeight > endEl.clientHeight + 1 : false,
          overflowX: document.documentElement.scrollWidth > window.innerWidth,
        };
      });

      assert.equal(snap.bannerHidden, false, `${layout}/${lang} banner hidden`);
      assert.equal(snap.bannerUnfinished, true, `${layout}/${lang} missing .unfinished`);
      assert.equal(snap.bannerSplit, true, `${layout}/${lang} missing .split`);
      assert.equal(snap.bannerRes, lang === 'en' ? 'Unfinished' : '未完赛');
      assert.equal(snap.bannerWhy, wantWhy);
      assert.equal(snap.hasWinnerRow, false);
      assert.equal(snap.topActive, false);
      assert.equal(snap.botActive, false);
      assert.equal(snap.topDone, false);
      assert.equal(snap.botDone, false);
      assert.equal(snap.winTags, 0);
      assert.equal(snap.evalFirstPct, wantFirstPct);
      assert.equal(snap.evalReadoutText, wantEvalLabel);
      assert.equal(snap.evalIsTerminalCls, false);
      assert.equal(snap.overflowX, false, `${layout}/${lang} overflowX`);

      if (layout !== 'compact') {
        assert.equal(snap.nFinalLbl, lang === 'en' ? 'Why play stopped' : '停盘原因');
        assert.equal(snap.nFinalText, wantWhy);
        assert.ok(!snap.nFinalText.includes('未完赛 ·') && !snap.nFinalText.includes('Unfinished ·'));
        assert.match(snap.playersRes, lang === 'en' ? /^Result: Unfinished · / : /^结果：未完赛 · /);
        assert.equal(snap.movesEndText, lang === 'en' ? '* · Unfinished' : '* · 未完赛');
        assert.equal(snap.movesEndH, layout === 'mobile' ? 34 : 28);
        assert.equal(snap.movesEndOverflowY, false);
      }

      if (lang === 'en') {
        assert.deepEqual((await collectUiTexts(page)).filter(hasCjk), [], `${layout}/en CJK`);
      }

      // 退一步后横幅隐藏且清理 .unfinished / .split；切到完赛局也不残余 .unfinished
      if (layout === 'wide') {
        await page.click('#s-ctrl [data-act="prev"]');
        await page.waitForFunction(() => document.getElementById('banner').hidden === true);
        const cleared = await page.evaluate(() => {
          const b = document.getElementById('banner');
          return { unfinished: b.classList.contains('unfinished'), split: b.classList.contains('split') };
        });
        assert.deepEqual(cleared, { unfinished: false, split: false });
      }
      assert.deepEqual(errors, []);
    } finally {
      await ctx.close();
    }
  };

  try {
    // 1) wide (1280×800), mobile (375×667), compact (540×720) 中英双语覆盖 3 盘真实未完探索局
    await checkSingleUnfinished({
      layout: 'wide', viewport: { width: 1280, height: 800 }, lang: 'zh', file: UNF1,
      wantFirstPct: '79.70', wantEvalLabel: '+3.7', wantWhy: '白方思考量过大触及 5 小时额度上限',
    });
    await checkSingleUnfinished({
      layout: 'wide', viewport: { width: 1280, height: 800 }, lang: 'en', file: UNF1,
      wantFirstPct: '79.70', wantEvalLabel: '+3.7', wantWhy: 'White hit 5-hour usage limit after heavy thinking',
    });
    await checkSingleUnfinished({
      layout: 'mobile', viewport: { width: 375, height: 667 }, isMobile: true, lang: 'en', file: UNF2,
      wantFirstPct: '89.90', wantEvalLabel: '+5.9', wantWhy: "Paused manually; not resumed due to Black's heavy thinking",
    });
    await checkSingleUnfinished({
      layout: 'compact', viewport: { width: 540, height: 720 }, lang: 'zh', file: UNF3,
      wantFirstPct: '44.40', wantEvalLabel: '-0.6', wantWhy: '黑方思考量过大触及 5 小时额度上限',
    });
    await checkSingleUnfinished({
      layout: 'compact', viewport: { width: 540, height: 720 }, lang: 'en', file: UNF3,
      wantFirstPct: '44.40', wantEvalLabel: '-0.6', wantWhy: 'Black hit 5-hour usage limit after heavy thinking',
    });

    // 2) 未完局录制与多盘全未完：result 帧 sound: null；自动播放/next() 停在最后一盘 #banner.unfinished 不进空总比分；棋手条无 0 分；?summary=1 无 0 : 0 与皇冠
    {
      const ctx = await browser.newContext({ viewport: { width: 540, height: 720 }, deviceScaleFactor: 2 });
      const page = await ctx.newPage();
      const errors = [];
      page.on('pageerror', (e) => errors.push(e.message));
      try {
        await page.goto(`${base}?rec=1&intro=0&files=${UNF3},${UNF2}`);
        await page.evaluate(() => window.viewer.ready);
        const recResult = await page.evaluate(async () => {
          const resultFrames = [];
          let endFrame = null;
          for (let i = 0; i < 400; i++) {
            const r = await window.viewer.next();
            if (r.kind === 'result') resultFrames.push(r);
            if (r.kind === 'end') { endFrame = r; break; }
          }
          return {
            resultFrames,
            endFrame,
            inSummary: document.getElementById('stage').classList.contains('summary'),
            bannerUnfinished: !document.getElementById('banner').hidden && document.getElementById('banner').classList.contains('unfinished'),
            scoreEls: document.querySelectorAll('.bar .score').length,
          };
        });
        assert.equal(recResult.resultFrames.length, 2);
        assert.deepEqual(recResult.resultFrames.map((f) => f.sound), [null, null]);
        assert.equal(recResult.endFrame.hold, 0);
        assert.equal(recResult.inSummary, false);
        assert.equal(recResult.bannerUnfinished, true);
        assert.equal(recResult.scoreEls, 0);

        // 显式 ?summary=1 打开全未完多盘总览（中文 & 英文）
        for (const lang of ['zh', 'en']) {
          const lq = lang === 'en' ? '&lang=en' : '';
          await page.goto(`${base}?layout=compact&files=${UNF1},${UNF2}&summary=1${lq}`);
          await page.evaluate(() => window.viewer.ready);
          const sum = await page.evaluate(() => ({
            sub: document.querySelector('#summary .bc-sum-sub')?.textContent || '',
            scorelines: document.querySelectorAll('#summary .bc-sum-scoreline').length,
            crowns: document.querySelectorAll('#summary .bc-sum-crown').length,
            players: [...document.querySelectorAll('#summary .bc-sum-pname')].map((e) => e.textContent),
            trail: [...document.querySelectorAll('#summary .bc-cap')].map((c) => [
              c.querySelector('.bc-cap-score')?.textContent || '',
              c.querySelector('.bc-cap-why')?.textContent || '',
            ]),
          }));
          assert.equal(sum.sub, lang === 'en' ? 'Unfinished Games' : '未完探索记录');
          assert.equal(sum.scorelines, 0);
          assert.equal(sum.crowns, 0);
          assert.equal(sum.players.length, 2);
          assert.deepEqual(
            sum.trail,
            lang === 'en' ? [['*', 'Usage limit'], ['*', 'Paused']] : [['*', '额度上限'], ['*', '人工暂停']],
          );
          if (lang === 'en') assert.deepEqual((await collectUiTexts(page)).filter(hasCjk), [], 'unfinished summary EN CJK');
        }
        assert.deepEqual(errors, []);
      } finally {
        await ctx.close();
      }
    }

    // 3) catalog.html：同日完赛优先于未完、未完绝不标和棋、内联链接一键筛出 ?batch=opus56-max-exploration 共 3 盘
    {
      const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
      const page = await ctx.newPage();
      const errors = [];
      page.on('pageerror', (e) => errors.push(e.message));
      try {
        for (const lang of ['zh', 'en']) {
          const lq = lang === 'en' ? '?lang=en' : '';
          await page.goto(`${base}catalog.html${lq}`);
          await page.evaluate(() => window.pageReady);
          const catOrder = await page.evaluate(() => {
            const rows = [...document.querySelectorAll('.cat-row')];
            const dirs = rows.map((r) => r.dataset.dir);
            const unfRows = rows.filter((r) => r.classList.contains('unfinished')).map((r) => ({
              dir: r.dataset.dir,
              res: r.querySelector('.cat-res')?.textContent || '',
              why: r.querySelector('.cat-why')?.textContent || '',
              badges: [...r.querySelectorAll('.cat-meta .badge')].map((b) => b.textContent),
            }));
            return { dirs, unfRows };
          });
          // 2026-12-31 的 12 盘完赛（4 盘输出格式 A/B 对照 + 8 盘正式番棋）全部排在 neon-xhigh-vs-opus56-max-20261231-1 前面
          assert.deepEqual(catOrder.dirs.slice(0, 13), [
            'runs/20261231-ab-astra63-max-chess-s1-b',
            'runs/20261231-ab-astra63-max-chess-s1-w',
            'runs/20261231-ab-astra63-max-chess-s2-b',
            'runs/20261231-ab-astra63-max-chess-s2-w',
            'runs/neon-xhigh-vs-astra63-max-20261231-1',
            'runs/neon-xhigh-vs-astra63-max-20261231-2',
            'runs/neon-xhigh-vs-astra63-max-20261231-3',
            'runs/neon-xhigh-vs-astra63-max-20261231-4',
            'runs/neon-xhigh-vs-opus56-xhigh-20261231-1',
            'runs/neon-xhigh-vs-opus56-xhigh-20261231-2',
            'runs/neon-xhigh-vs-opus56-xhigh-20261231-3',
            'runs/neon-xhigh-vs-opus56-xhigh-20261231-4',
            'runs/neon-xhigh-vs-opus56-max-20261231-1',
          ]);
          // 2026-12-30 的 8 盘完赛全部排在 2 盘 opus56-max-vs-astra63-max-20261230-* 前面
          assert.deepEqual(catOrder.dirs.slice(21, 23), [
            'runs/opus56-max-vs-astra63-max-20261230-1',
            'runs/opus56-max-vs-astra63-max-20261230-2',
          ]);
          assert.equal(catOrder.unfRows.length, 3);
          for (const r of catOrder.unfRows) {
            assert.equal(r.res, lang === 'en' ? '* · Unfinished' : '* · 未完赛');
            assert.ok(!/1\/2|和棋|Draw/.test(r.res));
            assert.ok(r.why.length > 0);
            assert.ok(r.badges.includes(lang === 'en' ? 'Unfinished' : '未完探索'));
          }

          // 点击副标题内联链接直达 ?batch=opus56-max-exploration 精准筛出 3 盘
          await page.click('.p-intro a.intro-batch-link');
          const batchFiltered = await page.evaluate(() => ({
            batch: new URLSearchParams(location.search).get('batch'),
            dirs: [...document.querySelectorAll('.cat-row')].map((r) => r.dataset.dir),
          }));
          assert.equal(batchFiltered.batch, 'opus56-max-exploration');
          assert.deepEqual(batchFiltered.dirs, [
            'runs/neon-xhigh-vs-opus56-max-20261231-1',
            'runs/opus56-max-vs-astra63-max-20261230-1',
            'runs/opus56-max-vs-astra63-max-20261230-2',
          ]);
          if (lang === 'en') assert.deepEqual((await collectUiTexts(page)).filter(hasCjk), [], 'catalog batch EN CJK');
        }

        // 4) series.html：折叠探索区首位为输出格式 A/B 对照（3.5 : 0.5 + 连播整组），其后 2 组未完探索显示「未完 · 不计比分 / Unfinished · No score」且无连播整组按钮
        for (const lang of ['zh', 'en']) {
          const lq = lang === 'en' ? '?lang=en' : '';
          await page.goto(`${base}series.html${lq}`);
          await page.evaluate(() => window.pageReady);
          await page.click('details.exp-details > summary');
          const expInfo = await page.evaluate(() => {
            const rows = [...document.querySelectorAll('.exp-row')];
            return rows.slice(0, 3).map((row) => ({
              score: row.querySelector('.exp-score')?.textContent || '',
              scoreUnf: row.querySelector('.exp-score')?.classList.contains('unfinished') || false,
              playBtns: row.querySelectorAll('a.btn-play').length,
              pills: [...row.querySelectorAll('a.g-pill')].map((a) => a.textContent),
            }));
          });
          assert.deepEqual(expInfo, [
            {
              score: '3.5 : 0.5',
              scoreUnf: false,
              playBtns: 1,
              pills: ['G1', 'G2', 'G3', 'G4'],
            },
            {
              score: lang === 'en' ? 'Unfinished · No score' : '未完 · 不计比分',
              scoreUnf: true,
              playBtns: 0,
              pills: [lang === 'en' ? 'G1 · 31 plies' : 'G1 · 31 半回合'],
            },
            {
              score: lang === 'en' ? 'Unfinished · No score' : '未完 · 不计比分',
              scoreUnf: true,
              playBtns: 0,
              pills: lang === 'en' ? ['G1 · 100 plies', 'G2 · 50 plies'] : ['G1 · 100 半回合', 'G2 · 50 半回合'],
            },
          ]);
          if (lang === 'en') assert.deepEqual((await collectUiTexts(page)).filter(hasCjk), [], 'series unfinished EN CJK');
        }

        // 4b) A/B 对照组端到端核验：单盘棋手条区分 (json-schema) vs (text)，4 盘总比分页正确拆出 3.5 : 0.5
        const abFiles = [
          'runs/20261231-ab-astra63-max-chess-s1-w',
          'runs/20261231-ab-astra63-max-chess-s1-b',
          'runs/20261231-ab-astra63-max-chess-s2-w',
          'runs/20261231-ab-astra63-max-chess-s2-b',
        ].join(',');
        await page.goto(`${base}?layout=compact&files=${abFiles}&summary=1&lang=en`);
        await page.evaluate(() => window.viewer.ready);
        const abSum = await page.evaluate(() => ({
          nums: [...document.querySelectorAll('#summary .bc-sum-num')].map((e) => e.textContent),
          players: [...document.querySelectorAll('#summary .bc-sum-pname')].map((e) => e.textContent),
        }));
        assert.deepEqual(abSum, {
          nums: ['3.5', '0.5'],
          players: ['GPT-6.3 Astra (json-schema)', 'GPT-6.3 Astra (text)'],
        });
        assert.deepEqual((await collectUiTexts(page)).filter(hasCjk), [], 'ab summary EN CJK');

        // 5) 零步未完局在末步态（ply=0 且 steps.length=0）侧栏渲染 .n-final，常规非零步开局（ply=0 且 steps.length>0）行为零改动
        const zeroPlyPgn = [
          '[Event "agi-chess zero-ply"]',
          '[White "claude:opus"]',
          '[Black "codex:gpt-6.3-astra"]',
          '[Result "*"]',
          '[Termination "人工暂停，未续跑"]',
          '',
          '*',
          '',
        ].join('\n');
        for (const lang of ['zh', 'en']) {
          const lq = lang === 'en' ? '&lang=en' : '';
          await page.goto(`${base}?files=${UNF1}&ply=0&layout=wide${lq}`);
          await page.evaluate(() => window.viewer.ready);
          const nonZeroStart = await page.evaluate(() => ({
            hasFinal: !!document.querySelector('#s-note .n-final'),
            bannerHidden: document.getElementById('banner').hidden,
          }));
          assert.deepEqual(nonZeroStart, { hasFinal: false, bannerHidden: true });

          await page.goto(`${base}?layout=wide&autoplay=0${lq}`);
          await page.evaluate(() => window.viewer.ready);
          const dt = await page.evaluateHandle((text) => {
            const d = new DataTransfer();
            d.items.add(new File([text], 'zero-unfinished.pgn'));
            return d;
          }, zeroPlyPgn);
          await page.dispatchEvent('body', 'drop', { dataTransfer: dt });
          await page.waitForFunction(() => document.querySelector('#s-moves-wrap .moves-count')?.textContent?.startsWith('0'));
          // 首帧（final=false）尚未揭示横幅与 .n-final
          const beforeFinal = await page.evaluate(() => ({
            hasFinal: !!document.querySelector('#s-note .n-final'),
            bannerHidden: document.getElementById('banner').hidden,
          }));
          assert.deepEqual(beforeFinal, { hasFinal: false, bannerHidden: true });

          // 点下一步（进入 final=true 末步态）同时渲染 #banner.unfinished 与侧栏 .n-final
          await page.click('#s-ctrl [data-act="next"]');
          await page.waitForFunction(() => !!document.querySelector('#s-note .n-final'));
          const afterFinal = await page.evaluate(() => {
            const b = document.getElementById('banner');
            const nf = document.querySelector('#s-note .n-final');
            return {
              bannerHidden: b.hidden,
              bannerUnfinished: b.classList.contains('unfinished'),
              nFinalLbl: nf?.previousElementSibling?.textContent || '',
              nFinalText: nf?.textContent || '',
            };
          });
          assert.deepEqual(afterFinal, {
            bannerHidden: false,
            bannerUnfinished: true,
            nFinalLbl: lang === 'en' ? 'Why play stopped' : '停盘原因',
            nFinalText: lang === 'en' ? 'Paused manually; not resumed' : '人工暂停，未续跑',
          });
          if (lang === 'en') assert.deepEqual((await collectUiTexts(page)).filter(hasCjk), [], 'zero-ply unfinished EN CJK');
        }
        assert.deepEqual(errors, []);
      } finally {
        await ctx.close();
      }
    }
  } finally {
    await server.close();
  }
});

after(() => browser?.close());
