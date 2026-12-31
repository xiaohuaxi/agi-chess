// 宽版（docs/viewer.md「版式」）：lib/panel.js 的纯函数，加上无头浏览器里的版式自动切换、键盘单步 / 首尾 / 换盘、
// 点着法跳步、按钮播放暂停、评注面板的标签与标注。
// 浏览器部分要 viewer/node_modules 里的 playwright-core 和它配套的 Chromium（或 VIEWER_CHROMIUM），没有就跳过。
import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { blunderPlies, fmtSeconds, groupWarningSegments, moveRows, nagLabel, nearestBlunder, noteItems } from '../lib/panel.js';
import { decodeText, moveNote, parsePgn } from '../lib/pgn.js';
import { replay } from '../lib/replay.js';
import { resolveChromium, serve } from '../serve.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const FIX = '/viewer/test/fixtures/';

test('标注、用时、评注数字的中文写法', () => {
  assert.deepEqual([1, 2, 3, 4, 5, 6, 10].map(nagLabel), ['! 好棋', '? 错着', '!! 妙着', '?? 大错', '!? 有意思', '?! 可疑', '$10']);
  assert.deepEqual([5, 76, 3723.25].map(fmtSeconds), ['5 秒', '1 分 16 秒', '1 时 2 分 3.3 秒']);
  const n = moveNote({ comments: ['[%emt 0:01:02] [%think 12345] [%illegal 2] [%clk 0:10:00] 理由'] });
  assert.deepEqual(noteItems(n).map((x) => [x.label, x.value]), [['用时', '1 分 2 秒'], ['思考 token', '12,345'], ['非法重选', '2']]);
});

test('着法列表按回合成行，黑方先走时第一行红 / 白空着，带标注后缀', () => {
  const [g] = parsePgn('[FEN "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"]\n1... e5?! 2. Nf3! Nc6 *');
  const rep = replay(g);
  assert.deepEqual(moveRows(rep.steps, g.moves, 'b', 1, false), [
    { no: 1, w: null, b: { ply: 1, text: 'e5?!' } },
    { no: 2, w: { ply: 2, text: 'Nf3!' }, b: { ply: 3, text: 'Nc6' } },
  ]);
});

test('通道告警归组与恶手索引辅助函数', () => {
  const w1 = '⚠ Model produced invalid output.';
  const w2 = '⚠ Your previous response was blocked by content safety filters Please provide a response that complies with content policies, or briefly explain to the user why you cannot help with this request Retries remaining: 2';
  const grouped = groupWarningSegments(`${w1} ${w2} 正文理由`);
  assert.deepEqual(grouped, [{ warn: true, items: [w1, w2] }, { warn: false, text: '正文理由' }]);
  // 正文在前、告警在后时保持相对顺序
  assert.deepEqual(groupWarningSegments(`前文 ${w1}`), [{ warn: false, text: '前文' }, { warn: true, items: [w1] }]);

  const moves = [{ nags: [] }, { nags: [4] }, { nags: [2] }, { nags: [4] }, { nags: [1] }];
  const blunders = blunderPlies(moves, 5);
  assert.deepEqual(blunders, [2, 4]);
  assert.equal(nearestBlunder(blunders, 0, -1), null);
  assert.equal(nearestBlunder(blunders, 0, 1), 2);
  assert.equal(nearestBlunder(blunders, 2, -1), null);
  assert.equal(nearestBlunder(blunders, 2, 1), 4);
  assert.equal(nearestBlunder(blunders, 4, -1), 2);
  assert.equal(nearestBlunder(blunders, 4, 1), null);
  assert.equal(nearestBlunder(blunders, 5, -1), 4);
});

// ---------------------------------------------------------------- 浏览器
const plies = (file) => parsePgn(decodeText(readFileSync(join(ROOT, FIX, file)))).map((g) => replay(g).steps.length);

let pw = null;
try { pw = await import('playwright-core'); } catch { /* 没装开发依赖 */ }
let browser = null, skip = pw ? false : '没有 playwright-core（cd viewer && npm ci）';
if (pw) {
  try { browser = await pw.chromium.launch({ executablePath: resolveChromium(undefined, pw) }); }
  catch (e) { skip = `起不来浏览器：${e.message.split('\n')[0]}`; }
}
if (process.env.VIEWER_REQUIRE_BROWSER === '1' && skip) throw new Error(skip);

async function withPage(query, viewport, fn) {
  const server = await serve(ROOT);
  const page = await browser.newPage({ viewport });
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  try {
    await page.goto(`http://127.0.0.1:${server.port}/viewer/?${query}`);
    await page.evaluate(() => window.viewer.ready);
    await fn(page);
    assert.deepEqual(errors, []);
  } finally {
    await page.close();
    await server.close();
  }
}

const WIDE = { width: 1440, height: 900 };
const layout = (page) => page.evaluate(() => document.getElementById('stage').className.split(' ').filter((c) => ['wide', 'compact', 'mobile'].includes(c)).join());
// 右栏现在高亮的是第几盘、第几个半回合（等到画完为止）
async function at(page, gi, ply) {
  await page.waitForFunction(([gi, ply]) => {
    const moves = document.getElementById('s-moves');
    const c = moves?.querySelector('.cur');
    const sel = document.getElementById('s-game');
    return moves?.dataset.game === String(gi) && c?.dataset.ply === String(ply) && (!sel || sel.value === String(gi));
  }, [gi, ply], { timeout: 5000 });
}

test('版式：按窗口宽度自动选（≥900 wide、<900 mobile），layout= 强制，rec=1 恒为窄版，窗口改大小时跟着切', { skip }, async () => {
  const q = `files=${FIX}chess-sample.pgn`;
  await withPage(q, WIDE, async (page) => {
    assert.equal(await layout(page), 'wide');
    await page.setViewportSize({ width: 540, height: 720 });
    await page.waitForFunction(() => document.getElementById('stage').classList.contains('mobile'));
    assert.equal(await page.evaluate(() => getComputedStyle(document.getElementById('side')).display), 'flex');
    assert.equal(await page.evaluate(() => document.documentElement.classList.contains('mobile-scroll')), true);
    await page.setViewportSize(WIDE);
    await page.waitForFunction(() => document.getElementById('stage').classList.contains('wide'));
    assert.equal(await page.evaluate(() => document.documentElement.classList.contains('mobile-scroll')), false);
  });
  await withPage(q, { width: 540, height: 720 }, async (page) => assert.equal(await layout(page), 'mobile'));
  await withPage(`layout=compact&${q}`, WIDE, async (page) => {
    assert.equal(await layout(page), 'compact');
    assert.equal(await page.evaluate(() => getComputedStyle(document.getElementById('side')).display), 'none');
  });
  await withPage(`rec=1&layout=wide&${q}`, WIDE, async (page) => {
    assert.equal(await layout(page), 'compact');
    assert.equal(await page.evaluate(() => getComputedStyle(document.getElementById('side')).display), 'none');
  });
  await withPage(`layout=wide&${q}`, { width: 800, height: 700 }, async (page) => assert.equal(await layout(page), 'wide'));
});

test('键盘：单步、连按、首尾、跨盘、换盘', { skip }, async () => {
  const [n1] = plies('chess-sample.pgn');
  await withPage(`layout=wide&files=${FIX}chess-sample.pgn,${FIX}xq-sample.pgn&game=1&ply=0`, WIDE, async (page) => {
    await at(page, 0, 0);
    await page.keyboard.press('ArrowRight');
    await at(page, 0, 1);
    for (let i = 0; i < 4; i++) await page.keyboard.press('ArrowRight');   // 连按不等画完也不丢步
    await at(page, 0, 5);
    await page.keyboard.press('ArrowLeft');
    await at(page, 0, 4);
    await page.keyboard.press('End');
    await at(page, 0, n1);
    assert.equal(await page.evaluate(() => document.getElementById('banner').hidden), false);   // 走到底带终局横幅
    await page.keyboard.press('ArrowRight');                                // 本盘到底再往后：下一盘开局
    await at(page, 1, 0);
    assert.equal(await page.evaluate(() => document.querySelector('#s-head span').textContent), '中国象棋');
    await page.keyboard.press('ArrowLeft');                                 // 再退回上一盘的最后一步
    await at(page, 0, n1);
    await page.keyboard.press('Home');
    await at(page, 0, 0);
    await page.keyboard.press('PageDown');
    await at(page, 1, 0);
    await page.keyboard.press('PageUp');
    await at(page, 0, 0);
    await page.selectOption('#s-game', '1');                               // 下拉框换盘
    await at(page, 1, 0);
  });
});

test('黑方回合号：中国象棋不带省略号（「4. 卒３进１」），国际象棋照标准写「1...」', { skip }, async () => {
  const look = (page) => page.evaluate(() => ({
    head: document.querySelector('#s-note .n-head').firstChild.textContent,
    bar: document.querySelector('#bar-top .mv').textContent,
  }));
  await withPage(`layout=wide&files=${FIX}xq-sample.pgn&ply=6`, WIDE, async (page) => {
    const x = await look(page);
    assert.match(x.head, /^3\. \S/);
    assert.match(x.bar, /^3\. \S/);
  });
  await withPage(`layout=wide&files=${FIX}chess-sample.pgn&ply=2`, WIDE, async (page) => {
    assert.deepEqual(await look(page), { head: '1... e5', bar: '1... e5' });
  });
});

test('点着法跳步，按钮与空格播放 / 暂停，评注面板带中文标签', { skip }, async () => {
  await withPage(`layout=wide&gap=0.05&files=${FIX}xq-sample.pgn`, WIDE, async (page) => {
    await page.click('#s-moves [data-ply="7"]');
    await at(page, 0, 7);
    const note = await page.evaluate(() => ({
      head: document.querySelector('#s-note .n-head').textContent,
      labels: [...document.querySelectorAll('#s-note dt')].map((e) => e.textContent),
      why: document.querySelector('#s-note .why')?.textContent.length > 0,
      bar: document.querySelector('#bar-bottom .mv').textContent,
    }));
    assert.match(note.head, /^4\. 兵七进一/);
    assert.deepEqual(note.labels, ['用时', '思考 token', '输出 token', '输入 token', '缓存读', '缓存写']);
    assert.equal(note.why, true);
    assert.equal(note.bar, '4. 兵七进一');                                  // 棋盘和棋手条跟着跳
    await page.click('#s-play');
    await page.waitForFunction(() => document.getElementById('s-play').textContent === '暂停');
    await page.waitForFunction(() => Number(document.querySelector('#s-moves .cur')?.dataset.ply) >= 9);   // 从跳到的那步往下播
    await page.keyboard.press('Space');
    await page.waitForFunction(() => document.getElementById('s-play').textContent === '播放');
    const p = await page.evaluate(() => document.querySelector('#s-moves .cur').dataset.ply);
    await new Promise((ok) => setTimeout(ok, 300));
    assert.equal(await page.evaluate(() => document.querySelector('#s-moves .cur').dataset.ply), p);   // 真停了
    await page.keyboard.press('ArrowRight');                               // 播放中按方向键：停下并走一步（这里已停，直接走）
    await at(page, 0, Number(p) + 1);
  });
});

test('评注面板：标注、将军、非法重选、不认识的命令', { skip }, async () => {
  await withPage('layout=wide&autoplay=0', WIDE, async (page) => {
    const pgn = '[White "claude:opus"]\n[Black "codex:astra"]\n[WhiteEffort "xhigh"]\n\n'
      + '1. e4! { [%think 10] [%illegal 2] [%clk 0:01:00] 走中心 } 1... e5?? 2. Qh5 Nc6 3. Bc4 Nf6?? 4. Qxf7# 1-0\n';
    const dt = await page.evaluateHandle((t) => { const d = new DataTransfer(); d.items.add(new File([t], 'x.pgn')); return d; }, pgn);
    await page.dispatchEvent('body', 'drop', { dataTransfer: dt });
    await page.waitForFunction(() => document.querySelector('#s-moves [data-ply="7"]'));
    assert.deepEqual(await page.evaluate(() => [...document.querySelectorAll('#s-moves .m.bad, #s-moves .m.good')]
      .map((e) => [e.textContent, e.className])), [['e4!', 'm good'], ['e5??', 'm bad'], ['Nf6??', 'm bad']]);
    assert.equal(await page.evaluate(() => document.querySelector('#s-players').textContent),
      'Claude Opus思考深度 xhighGPT Astra结果：白方胜');
    assert.deepEqual(await page.evaluate(() => [...document.querySelectorAll('.bar .name')].map((e) => e.textContent)),
      ['GPT Astra', 'Claude Opus']);
    await page.keyboard.press('ArrowRight');
    await at(page, 0, 1);
    const n1 = await page.evaluate(() => ({
      nags: [...document.querySelectorAll('#s-note .nag')].map((e) => e.textContent),
      who: document.querySelector('#s-note .who').textContent,
      warn: [...document.querySelectorAll('#s-note dd.warn')].map((e) => e.textContent),
      raw: document.querySelector('#s-note .raw').textContent, why: document.querySelector('#s-note .why').textContent,
    }));
    assert.deepEqual(n1, { nags: ['! 好棋'], who: 'Claude Opus +xhigh', warn: ['2'], raw: '[%clk 0:01:00]', why: '走中心' });
    await page.keyboard.press('End');
    await at(page, 0, 7);
    assert.deepEqual(await page.evaluate(() => [...document.querySelectorAll('#s-note .nag')].map((e) => e.textContent)), ['将死']);
    assert.match(await page.evaluate(() => document.getElementById('s-note').textContent), /终局白方胜/);
  });
});

test('目录简写与空白页示例：files=/runs/<dir> 自动加载 game.pgn 与同目录 analysis.jsonl 恶手标注，空白页提供代表局直达链接', { skip }, async () => {
  await withPage('', WIDE, async (page) => {
    const empty = await page.evaluate(() => ({
      isEmpty: document.getElementById('stage').classList.contains('empty'),
      msg: document.querySelector('#hint .h-msg')?.textContent,
      hrefs: [...document.querySelectorAll('#hint .h-link')].map((a) => a.getAttribute('href')),
    }));
    assert.equal(empty.isEmpty, true);
    assert.match(empty.msg, /把棋谱文件（\.pgn）拖进来/);
    assert.ok(empty.hrefs.includes('?files=/runs/g7-c-opus-astra-1') && empty.hrefs.length === 6);
  });
  await withPage('layout=wide&files=/runs/g7-c-opus-astra-1&ply=62', WIDE, async (page) => {
    await at(page, 0, 62);
    const loaded = await page.evaluate(() => ({
      badCount: document.querySelectorAll('#s-moves .m.bad').length,
      nags: [...document.querySelectorAll('#s-note .nag.bad')].map((e) => e.textContent),
    }));
    assert.ok(loaded.badCount > 0);
    assert.deepEqual(loaded.nags, ['?? 大错']);
  });
  // title=1 宽版下默认走 displayPlayer，显式 vendor=0 时不补厂商、退回 fullName(..., false)
  await withPage(`layout=wide&title=1&files=${FIX}chess-sample.pgn`, WIDE, async (page) => {
    assert.deepEqual(await page.evaluate(() => [...document.querySelectorAll('#title .t-row .name')].map((e) => e.textContent)),
      ['Claude Opus', 'Maia 1100']);
  });
  await withPage(`layout=wide&title=1&vendor=0&files=${FIX}chess-sample.pgn`, WIDE, async (page) => {
    assert.deepEqual(await page.evaluate(() => [...document.querySelectorAll('#title .t-row .name')].map((e) => e.textContent)),
      ['opus', 'engine:maia-1100']);
  });
});

test('宽版零纵跳与棋盘零 24px 跳动（1440×900 / 1280×760 / 1024×700 单局与多局）+ 可折叠着法表与异常徽章/溢出渐隐', { skip }, async () => {
  const cases = [
    ['single-1440', { width: 1440, height: 900 }, 'layout=wide&files=/runs/carbon-vs-agy-opus-high-xq-20261114-2', [0, 1, 73, 141, 142, 143, 165], 124, true],
    ['single-1280', { width: 1280, height: 760 }, 'layout=wide&files=/runs/carbon-vs-agy-opus-high-xq-20261114-2', [0, 1, 73, 141, 142, 143, 165], 96, true],
    ['single-1024', { width: 1024, height: 700 }, 'layout=wide&files=/runs/carbon-vs-agy-opus-high-xq-20261114-2', [0, 1, 73, 141, 142, 143, 165], 96, true],
    ['multi-1440', { width: 1440, height: 900 }, 'layout=wide&files=/runs/opus56-xhigh-vs-astra63-max-20261230-1,/runs/opus56-xhigh-vs-astra63-max-xq-20261230-1', [0, 1, 74, 75, 76, 187], 124, false],
  ];
  for (const [label, vp, query, pliesList, wantMovesH, isSingle] of cases) {
    await withPage(`${query}&ply=${pliesList[0]}`, vp, async (page) => {
      const snaps = [];
      for (const p of pliesList) {
        await page.evaluate((ply) => window.viewer.show(0, ply), p);
        snaps.push(await page.evaluate(() => {
          const g = (s) => { const r = document.querySelector(s)?.getBoundingClientRect(); return r ? { y: r.y, h: r.height } : null; };
          const box = document.getElementById('s-moves');
          const cur = box.querySelector('.cur');
          const br = box.getBoundingClientRect();
          const cr = cur?.getBoundingClientRect();
          return {
            single: document.getElementById('stage').classList.contains('single'),
            barTop: g('#bar-top'),
            board: g('#board-area'),
            note: g('#s-note'),
            nBody: g('#s-note .n-body'),
            moves: g('#s-moves'),
            curVisible: Boolean(cr && cr.top >= br.top + box.clientTop - 0.5 && cr.bottom <= br.top + box.clientTop + box.clientHeight + 0.5),
            overflowX: document.documentElement.scrollWidth > window.innerWidth + 0.5,
            overflowY: document.documentElement.scrollHeight > window.innerHeight + 0.5,
          };
        }));
      }
      const span = (fn) => {
        const vals = snaps.map(fn);
        return Math.max(...vals) - Math.min(...vals);
      };
      assert.equal(snaps[0].single, isSingle, label);
      assert.ok(span((s) => s.barTop.y) <= 0.5, `${label} #bar-top.y 跳动`);
      assert.ok(span((s) => s.board.y) <= 0.5, `${label} #board-area.y 跳动`);
      assert.ok(span((s) => s.note.y) <= 0.5, `${label} #s-note.y 跳动`);
      assert.ok(span((s) => s.note.h) <= 0.5, `${label} #s-note.height 跳动`);
      assert.ok(span((s) => s.nBody.y) <= 0.5, `${label} .n-body.y 跳动`);
      assert.ok(span((s) => s.moves.h) <= 0.5, `${label} #s-moves.height 跳动`);
      assert.ok(Math.abs(snaps[0].moves.h - wantMovesH) <= 0.5, `${label} #s-moves.h=${snaps[0].moves.h} != ${wantMovesH}`);
      assert.equal(snaps.every((s) => s.curVisible), true, `${label} .cur 应 100% 在可视区内`);
      assert.equal(snaps.every((s) => !s.overflowX && !s.overflowY), true, `${label} 零溢出`);

      // 验证 #s-moves-wrap 折叠/展开与 #s-note 高度精确回弹
      if (label === 'single-1440') {
        const noteBefore = snaps[0].note.h;
        await page.click('#s-moves-toggle');
        const collapsed = await page.evaluate(() => ({
          expanded: document.getElementById('s-moves-toggle').getAttribute('aria-expanded'),
          movesHidden: document.getElementById('s-moves').hidden,
          noteH: document.getElementById('s-note').getBoundingClientRect().height,
        }));
        assert.equal(collapsed.expanded, 'false');
        assert.equal(collapsed.movesHidden, true);
        assert.ok(collapsed.noteH >= noteBefore + 120, `折叠后 #s-note 应吸收着法表高度：${collapsed.noteH} vs ${noteBefore}`);

        await page.click('#s-moves-toggle');
        const reopened = await page.evaluate(() => ({
          expanded: document.getElementById('s-moves-toggle').getAttribute('aria-expanded'),
          movesHidden: document.getElementById('s-moves').hidden,
          noteH: document.getElementById('s-note').getBoundingClientRect().height,
          movesH: document.getElementById('s-moves').getBoundingClientRect().height,
        }));
        assert.equal(reopened.expanded, 'true');
        assert.equal(reopened.movesHidden, false);
        assert.ok(Math.abs(reopened.noteH - noteBefore) <= 0.5);
        assert.ok(Math.abs(reopened.movesH - 124) <= 0.5);

        // 长评步 ply=142：验证 .why-warn 默认折叠，点击展开触发 toggle 后必溢出并点亮 .has-more，滚底自动消除
        await page.evaluate(() => window.viewer.show(0, 142));
        const initState = await page.evaluate(() => {
          const det = document.querySelector('#s-note details.why-warn');
          return { hasDet: !!det, detOpen: det?.open };
        });
        assert.equal(initState.hasDet, true);
        assert.equal(initState.detOpen, false);

        await page.click('#s-note details.why-warn > summary');
        await page.waitForFunction(() => {
          const note = document.getElementById('s-note');
          const body = note?.querySelector('.n-body');
          const det = note?.querySelector('details.why-warn');
          return Boolean(det?.open && body && body.scrollHeight > body.clientHeight + 4 && note.classList.contains('has-more'));
        });
        const expandedState = await page.evaluate(() => {
          const note = document.getElementById('s-note');
          const body = note.querySelector('.n-body');
          const det = note.querySelector('details.why-warn');
          const overflows = body.scrollHeight > body.clientHeight + 4;
          const beforeMore = note.classList.contains('has-more');
          body.scrollTop = body.scrollHeight;
          body.dispatchEvent(new Event('scroll'));
          return {
            detOpen: det?.open,
            overflows,
            beforeMore,
            afterMore: note.classList.contains('has-more'),
          };
        });
        assert.equal(expandedState.detOpen, true);
        assert.equal(expandedState.overflows, true);
        assert.equal(expandedState.beforeMore, true);
        assert.equal(expandedState.afterMore, false);
      }

      // 1024×700 较矮视口下，ply=142 即使折叠 .why-warn 也跨平台稳定溢出：验证默认 .has-more 与滚底消除
      if (label === 'single-1024') {
        await page.evaluate(() => window.viewer.show(0, 142));
        const longState = await page.evaluate(() => {
          const note = document.getElementById('s-note');
          const body = note.querySelector('.n-body');
          const det = note.querySelector('details.why-warn');
          const overflowPx = body.scrollHeight - body.clientHeight;
          const beforeMore = note.classList.contains('has-more');
          body.scrollTop = body.scrollHeight;
          body.dispatchEvent(new Event('scroll'));
          return {
            hasDet: !!det,
            detOpen: det?.open,
            overflowPx,
            beforeMore,
            afterMore: note.classList.contains('has-more'),
          };
        });
        assert.equal(longState.hasDet, true);
        assert.equal(longState.detOpen, false);
        assert.ok(longState.overflowPx > 4, `single-1024 ply=142 预期必然溢出：overflowPx=${longState.overflowPx}`);
        assert.equal(longState.beforeMore, true);
        assert.equal(longState.afterMore, false);
      }
    });
  }
});

test('#s-jump 局势折线、点击跳步、◀ ?? ▶ 恶手跳转与无分析降级', { skip }, async () => {
  // 1) 有分析多恶手局（4 恶手：ply 75 / 76 / 83 / 86）
  await withPage('layout=wide&files=/runs/opus56-xhigh-vs-astra63-max-20261230-1&ply=0', WIDE, async (page) => {
    const init = await page.evaluate(() => ({
      hasSvg: !!document.querySelector('#s-jump .j-svg'),
      filters: document.querySelectorAll('#s-jump filter').length,
      lineCount: document.querySelectorAll('#s-jump .j-line').length,
      dots: [...document.querySelectorAll('#s-jump .j-dot')].map((e) => Number(e.dataset.ply)),
      plyText: document.querySelector('#s-jump .j-ply')?.textContent,
      prevDisabled: document.querySelector('#s-jump .j-bprev')?.disabled,
      nextDisabled: document.querySelector('#s-jump .j-bnext')?.disabled,
    }));
    assert.equal(init.hasSvg, true);
    assert.equal(init.filters, 0);
    assert.ok(init.lineCount >= 1);
    assert.deepEqual(init.dots, [75, 76, 83, 86]);
    assert.equal(init.plyText, '0 / 187');
    assert.equal(init.prevDisabled, true);
    assert.equal(init.nextDisabled, false);

    // 连续点击下一恶手 75 → 76 → 83 → 86，末恶手禁用「下一恶手」，再点「上一恶手」退回 83
    for (const target of [75, 76, 83, 86]) {
      await page.click('#s-jump .j-bnext');
      await at(page, 0, target);
    }
    assert.equal(await page.evaluate(() => document.querySelector('#s-jump .j-bnext').disabled), true);
    assert.equal(await page.evaluate(() => document.querySelector('#s-jump .j-bprev').disabled), false);
    await page.click('#s-jump .j-bprev');
    await at(page, 0, 83);
    assert.equal(await page.evaluate(() => document.querySelector('#s-jump .j-ply').textContent), '83 / 187');

    // 点击 .j-track 中点约跳到 94 步，点击左端精准跳回 0 步，拖动到右端精准跳到末步 187
    const box = await page.locator('#s-jump .j-track').boundingBox();
    await page.mouse.click(box.x + box.width * 0.5, box.y + box.height / 2);
    await page.waitForFunction(() => {
      const p = Number(document.querySelector('#s-moves .cur')?.dataset.ply);
      return p >= 90 && p <= 98;
    });
    await page.mouse.click(box.x + 1, box.y + box.height / 2);
    await at(page, 0, 0);
    await page.mouse.move(box.x + 20, box.y + box.height / 2);
    await page.mouse.down();
    await page.mouse.move(box.x + box.width - 1, box.y + box.height / 2, { steps: 4 });
    await page.mouse.up();
    await at(page, 0, 187);
  });

  // 2) 无分析局（降级为细进度条 .j-prog，无恶手时 .j-blunders 隐藏）
  await withPage('layout=wide&autoplay=0', WIDE, async (page) => {
    const pgnNoBlunder = '[White "Alice"]\n[Black "Bob"]\n\n1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 1/2-1/2\n';
    const dt1 = await page.evaluateHandle((t) => { const d = new DataTransfer(); d.items.add(new File([t], 'plain.pgn')); return d; }, pgnNoBlunder);
    await page.dispatchEvent('body', 'drop', { dataTransfer: dt1 });
    await page.waitForFunction(() => document.querySelectorAll('#s-moves [data-ply]').length === 7);
    const plain = await page.evaluate(() => ({
      hasSvg: !!document.querySelector('#s-jump .j-svg'),
      hasProg: !!document.querySelector('#s-jump .j-prog'),
      blundersHidden: document.querySelector('#s-jump .j-blunders')?.hidden,
      plyText: document.querySelector('#s-jump .j-ply')?.textContent,
    }));
    assert.deepEqual(plain, { hasSvg: false, hasProg: true, blundersHidden: true, plyText: '0 / 6' });

    // 拖入含异常 [%illegal 2] 与 $4 恶手的无分析 PGN：顶部 .n-anom 亮标、无分析仍可按 ◀ ?? ▶ 跳恶手
    const pgnWarn = '[White "claude:opus"]\n[Black "codex:astra"]\n\n1. e4 { [%illegal 2] ok } 1... e5?? 2. Qh5 Nc6 3. Bc4 Nf6?? 4. Qxf7# 1-0\n';
    const dt2 = await page.evaluateHandle((t) => { const d = new DataTransfer(); d.items.add(new File([t], 'warn.pgn')); return d; }, pgnWarn);
    await page.dispatchEvent('body', 'drop', { dataTransfer: dt2 });
    await page.waitForFunction(() => document.querySelector('#s-jump .j-ply')?.textContent === '0 / 7');
    await page.click('#s-ctrl [data-act="next"]');
    await at(page, 0, 1);
    assert.equal(await page.evaluate(() => document.querySelector('#s-note .n-anom')?.textContent), '非法×2');
    await page.click('#s-jump .j-bnext');
    await at(page, 0, 2);
    assert.equal(await page.evaluate(() => document.querySelector('#s-note .n-anom')), null);
  });
});

test('#s-jump 高频拖动合并且拖动中切换版式不回退旧局面', { skip }, async () => {
  await withPage('files=/runs/opus56-xhigh-vs-astra63-max-20261230-1&ply=0', WIDE, async (page) => {
    await at(page, 0, 0);
    // 观察 #s-jump .j-cur 实际 DOM 渲染次数，验证高频 pointermove 被合并而非逐帧串行回放
    await page.evaluate(() => {
      window.__jumpChanges = 0;
      const cur = document.querySelector('#s-jump .j-cur');
      window.__jumpObs = new MutationObserver(() => { window.__jumpChanges++; });
      window.__jumpObs.observe(cur, { childList: true, characterData: true, subtree: true });
    });

    // 1) wide 下启动高频拖动（50 次连续 move 扫到末步 187），不等渲染完成立刻切视口触发 wide -> mobile 的 applyLayout()
    await page.evaluate(() => {
      const track = document.querySelector('#s-jump .j-track');
      const r = track.getBoundingClientRect();
      const left = r.left + track.clientLeft;
      const width = track.clientWidth || r.width;
      const cy = r.top + r.height / 2;
      const fire = (type, ratio) => {
        track.dispatchEvent(new PointerEvent(type, {
          pointerId: 1,
          pointerType: 'mouse',
          button: 0,
          buttons: type === 'pointerup' ? 0 : 1,
          clientX: left + width * ratio,
          clientY: cy,
          bubbles: true,
          cancelable: true,
        }));
      };
      fire('pointerdown', 0.06);
      for (let i = 1; i <= 50; i++) {
        fire('pointermove', 0.06 + (0.94 * i) / 50);
      }
    });
    await page.setViewportSize({ width: 540, height: 720 });
    await page.evaluate(() => {
      const track = document.querySelector('#s-jump .j-track');
      const r = track.getBoundingClientRect();
      track.dispatchEvent(new PointerEvent('pointerup', {
        pointerId: 1,
        pointerType: 'mouse',
        button: 0,
        buttons: 0,
        clientX: r.right,
        clientY: r.top + r.height / 2,
        bubbles: true,
        cancelable: true,
      }));
    });
    await page.waitForFunction(() => document.getElementById('stage').classList.contains('mobile'));
    await at(page, 0, 187);
    await new Promise((ok) => setTimeout(ok, 250));
    const afterMob = await page.evaluate(() => ({
      mode: document.getElementById('stage').classList.contains('mobile') ? 'mobile' : 'other',
      curPly: Number(document.querySelector('#s-moves .cur')?.dataset.ply),
      jumpText: document.querySelector('#s-jump .j-ply')?.textContent,
      changes: window.__jumpChanges,
    }));
    assert.equal(afterMob.mode, 'mobile');
    assert.equal(afterMob.curPly, 187);
    assert.equal(afterMob.jumpText, '187 / 187');
    assert.ok(afterMob.changes < 25, `期望高频 50 次拖动被合并，实际渲染变更 ${afterMob.changes} 次`);

    // 2) mobile 下反向高频拖回 0，途中立刻切回 wide，松手等待后仍稳定落定在 0 不回退
    await page.evaluate(() => {
      const track = document.querySelector('#s-jump .j-track');
      const r = track.getBoundingClientRect();
      const left = r.left + track.clientLeft;
      const width = track.clientWidth || r.width;
      const cy = r.top + r.height / 2;
      const fire = (type, ratio) => {
        track.dispatchEvent(new PointerEvent(type, {
          pointerId: 2,
          pointerType: 'mouse',
          button: 0,
          buttons: type === 'pointerup' ? 0 : 1,
          clientX: left + width * ratio,
          clientY: cy,
          bubbles: true,
          cancelable: true,
        }));
      };
      fire('pointerdown', 0.9);
      for (let i = 1; i <= 40; i++) {
        fire('pointermove', 0.9 * (1 - i / 40));
      }
    });
    await page.setViewportSize(WIDE);
    await page.evaluate(() => {
      const track = document.querySelector('#s-jump .j-track');
      const r = track.getBoundingClientRect();
      track.dispatchEvent(new PointerEvent('pointerup', {
        pointerId: 2,
        pointerType: 'mouse',
        button: 0,
        buttons: 0,
        clientX: r.left,
        clientY: r.top + r.height / 2,
        bubbles: true,
        cancelable: true,
      }));
    });
    await page.waitForFunction(() => document.getElementById('stage').classList.contains('wide'));
    await at(page, 0, 0);
    await new Promise((ok) => setTimeout(ok, 250));
    assert.equal(await page.evaluate(() => Number(document.querySelector('#s-moves .cur')?.dataset.ply)), 0);
    assert.equal(await page.evaluate(() => document.querySelector('#s-jump .j-ply')?.textContent), '0 / 187');
  });
});

test('#s-jump 拖动中途换盘、lostpointercapture 与鼠标未按键均不残留悬停跳步', { skip }, async () => {
  await withPage(`layout=wide&files=${FIX}chess-sample.pgn,${FIX}xq-sample.pgn&game=1&ply=0`, WIDE, async (page) => {
    await at(page, 0, 0);

    // 1) 在第 0 盘按下拖动但未发 pointerup，中途按 PageDown 换到第 1 盘
    await page.evaluate(() => {
      const track = document.querySelector('#s-jump .j-track');
      const r = track.getBoundingClientRect();
      track.dispatchEvent(new PointerEvent('pointerdown', {
        pointerId: 1, pointerType: 'mouse', button: 0, buttons: 1,
        clientX: r.left + r.width * 0.5, clientY: r.top + r.height / 2, bubbles: true, cancelable: true,
      }));
    });
    await page.waitForFunction(() => Number(document.querySelector('#s-moves .cur')?.dataset.ply) > 0);
    await page.keyboard.press('PageDown');
    await at(page, 1, 0);

    // 在新盘轨道上悬停（buttons: 0）及同 pointerId 移动（buttons: 1）均不得触发跳步
    await page.evaluate(() => {
      const track = document.querySelector('#s-jump .j-track');
      const r = track.getBoundingClientRect();
      for (const buttons of [0, 1]) {
        track.dispatchEvent(new PointerEvent('pointermove', {
          pointerId: 1, pointerType: 'mouse', buttons,
          clientX: r.left + r.width * 0.8, clientY: r.top + r.height / 2, bubbles: true,
        }));
      }
    });
    await new Promise((ok) => setTimeout(ok, 180));
    assert.deepEqual(await page.evaluate(() => ({
      gi: Number(document.getElementById('s-game').value),
      ply: Number(document.querySelector('#s-moves .cur')?.dataset.ply),
    })), { gi: 1, ply: 0 });

    // 2) lostpointercapture 必须清理拖动状态，后续 pointermove 不再跳步
    await page.evaluate(() => {
      const track = document.querySelector('#s-jump .j-track');
      const r = track.getBoundingClientRect();
      track.dispatchEvent(new PointerEvent('pointerdown', {
        pointerId: 2, pointerType: 'mouse', button: 0, buttons: 1,
        clientX: r.left + r.width * 0.4, clientY: r.top + r.height / 2, bubbles: true, cancelable: true,
      }));
    });
    await page.waitForFunction(() => Number(document.querySelector('#s-moves .cur')?.dataset.ply) > 0);
    const p1 = await page.evaluate(() => Number(document.querySelector('#s-moves .cur')?.dataset.ply));
    await page.evaluate(() => {
      const track = document.querySelector('#s-jump .j-track');
      const r = track.getBoundingClientRect();
      track.dispatchEvent(new PointerEvent('lostpointercapture', { pointerId: 2, bubbles: true }));
      track.dispatchEvent(new PointerEvent('pointermove', {
        pointerId: 2, pointerType: 'mouse', buttons: 1,
        clientX: r.left + r.width * 0.9, clientY: r.top + r.height / 2, bubbles: true,
      }));
    });
    await new Promise((ok) => setTimeout(ok, 180));
    assert.equal(await page.evaluate(() => Number(document.querySelector('#s-moves .cur')?.dataset.ply)), p1);

    // 3) 鼠标 pointermove 若左键未按下（buttons: 0）立即取消拖动且不跳步
    await page.evaluate(() => {
      const track = document.querySelector('#s-jump .j-track');
      const r = track.getBoundingClientRect();
      track.dispatchEvent(new PointerEvent('pointerdown', {
        pointerId: 3, pointerType: 'mouse', button: 0, buttons: 1,
        clientX: r.left + r.width * 0.7, clientY: r.top + r.height / 2, bubbles: true, cancelable: true,
      }));
    });
    await page.waitForFunction((prev) => Number(document.querySelector('#s-moves .cur')?.dataset.ply) !== prev, p1);
    const p2 = await page.evaluate(() => Number(document.querySelector('#s-moves .cur')?.dataset.ply));
    await page.evaluate(() => {
      const track = document.querySelector('#s-jump .j-track');
      const r = track.getBoundingClientRect();
      track.dispatchEvent(new PointerEvent('pointermove', {
        pointerId: 3, pointerType: 'mouse', buttons: 0,
        clientX: r.left + r.width * 0.1, clientY: r.top + r.height / 2, bubbles: true,
      }));
      track.dispatchEvent(new PointerEvent('pointermove', {
        pointerId: 3, pointerType: 'mouse', buttons: 1,
        clientX: r.left + r.width * 0.1, clientY: r.top + r.height / 2, bubbles: true,
      }));
    });
    await new Promise((ok) => setTimeout(ok, 180));
    assert.equal(await page.evaluate(() => Number(document.querySelector('#s-moves .cur')?.dataset.ply)), p2);
  });
});

test('键盘焦点与快捷键隔离（summary / 折叠 / 恶手按钮 / role="slider"）及 intro 恶手按钮状态对齐', { skip }, async () => {
  // 1) 焦点在 <summary>、#s-moves-toggle、恶手按钮时按 Space 保留原生操作，绝不错误启动自动播放
  await withPage('layout=wide&gap=0.05&files=/runs/carbon-vs-agy-opus-high-xq-20261114-2&ply=142', WIDE, async (page) => {
    await at(page, 0, 142);
    const isPlaying = () => page.evaluate(() => document.getElementById('s-play').classList.contains('on'));

    // <summary> 折叠/展开
    await page.locator('#s-note details.why-warn > summary').focus();
    await page.keyboard.press('Space');
    assert.equal(await page.evaluate(() => document.querySelector('#s-note details.why-warn').open), true);
    assert.equal(await isPlaying(), false);
    await page.keyboard.press('Space');
    assert.equal(await page.evaluate(() => document.querySelector('#s-note details.why-warn').open), false);
    assert.equal(await isPlaying(), false);

    // #s-moves-toggle 收起/展开
    await page.locator('#s-moves-toggle').focus();
    await page.keyboard.press('Space');
    assert.equal(await page.evaluate(() => document.getElementById('s-moves').hidden), true);
    assert.equal(await isPlaying(), false);
    await page.keyboard.press('Space');
    assert.equal(await page.evaluate(() => document.getElementById('s-moves').hidden), false);
    assert.equal(await isPlaying(), false);

    // 恶手按钮：第 142 步的下一恶手 150、上一恶手 134
    await page.locator('#s-jump .j-bnext').focus();
    await page.keyboard.press('Space');
    await at(page, 0, 150);
    assert.equal(await isPlaying(), false);

    await page.locator('#s-jump .j-bprev').focus();
    await page.keyboard.press('Space');
    await at(page, 0, 134);
    assert.equal(await isPlaying(), false);
  });

  // 2) 聚焦 role="slider"：Space 不启播，ArrowUp/Down/Left/Right/Home/End 仅在本盘钳位生效、绝不跨盘越界
  const [n1] = plies('chess-sample.pgn');
  await withPage(`layout=wide&gap=0.05&files=${FIX}chess-sample.pgn,${FIX}xq-sample.pgn&game=1&ply=0`, WIDE, async (page) => {
    await at(page, 0, 0);
    await page.locator('#s-jump .j-track').focus();

    await page.keyboard.press('Space');
    await new Promise((ok) => setTimeout(ok, 150));
    assert.equal(await page.evaluate(() => document.getElementById('s-play').classList.contains('on')), false);
    await at(page, 0, 0);

    await page.keyboard.press('ArrowLeft');
    await page.keyboard.press('ArrowDown');
    await new Promise((ok) => setTimeout(ok, 120));
    await at(page, 0, 0);

    await page.keyboard.press('ArrowRight');
    await at(page, 0, 1);
    await page.keyboard.press('ArrowUp');
    await at(page, 0, 2);
    await page.keyboard.press('ArrowDown');
    await at(page, 0, 1);
    await page.keyboard.press('ArrowLeft');
    await at(page, 0, 0);

    await page.keyboard.press('End');
    await at(page, 0, n1);
    // 本盘末步再按 ArrowRight / ArrowUp 必须钳位在本盘末步，绝不跨到第 2 盘
    await page.keyboard.press('ArrowRight');
    await page.keyboard.press('ArrowUp');
    await new Promise((ok) => setTimeout(ok, 150));
    await at(page, 0, n1);

    await page.keyboard.press('Home');
    await at(page, 0, 0);

    // 切到第 2 盘 ply 0，聚焦 slider 按 ArrowLeft / ArrowDown 绝不退回第 1 盘
    await page.selectOption('#s-game', '1');
    await at(page, 1, 0);
    await page.locator('#s-jump .j-track').focus();
    await page.keyboard.press('ArrowLeft');
    await page.keyboard.press('ArrowDown');
    await new Promise((ok) => setTimeout(ok, 150));
    await at(page, 1, 0);
  });

  // 3) intro 帧下恶手按钮按 #s-jump 当前展示态（0）计算目标，不被旧 pos.ply 干扰
  await withPage('layout=wide&intro=1&files=/runs/opus56-xhigh-vs-astra63-max-20261230-1', WIDE, async (page) => {
    await page.evaluate(() => window.viewer.show(0, 187));
    await at(page, 0, 187);
    await page.evaluate(() => window.viewer.intro());
    const introState = await page.evaluate(() => ({
      isIntro: document.getElementById('stage').classList.contains('intro'),
      plyText: document.querySelector('#s-jump .j-ply')?.textContent,
      prevDisabled: document.querySelector('#s-jump .j-bprev')?.disabled,
      nextDisabled: document.querySelector('#s-jump .j-bnext')?.disabled,
    }));
    assert.deepEqual(introState, { isIntro: true, plyText: '0 / 187', prevDisabled: true, nextDisabled: false });

    await page.click('#s-jump .j-bnext');
    await at(page, 0, 75);
    assert.equal(await page.evaluate(() => document.getElementById('stage').classList.contains('intro')), false);
  });
});

test('900×788 与 900×900 单局国象/中象 .wide 零横向裁切', { skip }, async () => {
  const cases = [
    ['chess-900x788', { width: 900, height: 788 }, 'files=/runs/opus56-xhigh-vs-astra63-max-20261230-1&ply=75', '#board-chess'],
    ['chess-900x900', { width: 900, height: 900 }, 'files=/runs/opus56-xhigh-vs-astra63-max-20261230-1&ply=75', '#board-chess'],
    ['xq-900x788', { width: 900, height: 788 }, 'files=/runs/carbon-vs-agy-opus-high-xq-20261114-2&ply=40', '#board-xq'],
    ['xq-900x900', { width: 900, height: 900 }, 'files=/runs/carbon-vs-agy-opus-high-xq-20261114-2&ply=40', '#board-xq'],
  ];
  for (const [label, vp, query, boardSel] of cases) {
    await withPage(query, vp, async (page) => {
      const m = await page.evaluate((sel) => {
        const st = document.getElementById('stage');
        const de = document.documentElement;
        const boxes = ['#bar-top', '#board-area', '#bar-bottom', '#side', sel].map((s) => {
          const r = document.querySelector(s).getBoundingClientRect();
          return { sel: s, left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width, height: r.height };
        });
        return {
          wide: st.classList.contains('wide'),
          single: st.classList.contains('single'),
          scrollW: de.scrollWidth,
          clientW: de.clientWidth,
          scrollH: de.scrollHeight,
          clientH: de.clientHeight,
          boxes,
        };
      }, boardSel);
      assert.equal(m.wide, true, `${label}: 应为 wide`);
      assert.equal(m.single, true, `${label}: 应为 single`);
      assert.ok(m.scrollW <= m.clientW, `${label}: 横向溢出 scrollWidth=${m.scrollW} > clientWidth=${m.clientW}`);
      assert.ok(m.scrollH <= m.clientH, `${label}: 纵向溢出 scrollHeight=${m.scrollH} > clientHeight=${m.clientH}`);
      for (const b of m.boxes) {
        assert.ok(b.left >= -0.5 && b.right <= vp.width + 0.5, `${label} ${b.sel} 横向越界: [${b.left}, ${b.right}]`);
      }
    });
  }
});

test('多盘换盘未画完前向旧滑块发方向键，渲染完后按普通下一步仍进入新盘第 1 步', { skip }, async () => {
  await withPage(`layout=wide&files=${FIX}chess-sample.pgn,${FIX}xq-sample.pgn&game=1&ply=0`, WIDE, async (page) => {
    await at(page, 0, 0);

    // 聚焦旧滑块并按 PageDown 触发换盘（goto(1, 0)），在新盘渲染重建滑块前向旧滑块连发方向键
    await page.evaluate(() => {
      const oldTrack = document.querySelector('#s-jump .j-track');
      oldTrack.focus();
      oldTrack.dispatchEvent(new KeyboardEvent('keydown', {
        key: 'PageDown', code: 'PageDown', bubbles: true, cancelable: true,
      }));
      oldTrack.dispatchEvent(new KeyboardEvent('keydown', {
        key: 'ArrowRight', code: 'ArrowRight', bubbles: true, cancelable: true,
      }));
      oldTrack.dispatchEvent(new KeyboardEvent('keydown', {
        key: 'ArrowRight', code: 'ArrowRight', bubbles: true, cancelable: true,
      }));
    });

    // 等第 2 盘开局渲染完毕并让异步链落地
    await at(page, 1, 0);
    await page.evaluate(() => new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(ok, 80)))));
    assert.deepEqual(await page.evaluate(() => ({
      gi: Number(document.getElementById('s-game').value),
      ply: Number(document.querySelector('#s-moves .cur')?.dataset.ply),
      kind: document.querySelector('#s-head span').textContent,
    })), { gi: 1, ply: 0, kind: '中国象棋' });

    // 按普通「下一步」按钮：必须进入第 2 盘第 1 步，绝不能被残留 want 拉回第 1 盘旧步
    await page.click('#s-ctrl [data-act="next"]');
    await page.waitForFunction(() => Number(document.querySelector('#s-moves .cur')?.dataset.ply) !== 0, null, { timeout: 5000 });
    assert.deepEqual(await page.evaluate(() => ({
      gi: Number(document.getElementById('s-game').value),
      ply: Number(document.querySelector('#s-moves .cur')?.dataset.ply),
      kind: document.querySelector('#s-head span').textContent,
    })), { gi: 1, ply: 1, kind: '中国象棋' });
  });
});

after(() => browser?.close());
