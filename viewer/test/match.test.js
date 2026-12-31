import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { decodeText, moveNote, parsePgn } from '../lib/pgn.js';
import { cleanReason, compactTermination, displayName, displayPlayer, fmtTokens, fullName, matchTrail, playerOf, points, resultParts, resultText, scoresBefore, startMoveNumber, thinkTotals, totals } from '../lib/match.js';

test('棋手显示名：模型取冒号后小写并带深度，引擎照原名', () => {
  const g = { tags: { Red: 'claude:Opus', Black: 'engine:fsf:nodes=100', RedEffort: 'XHigh' } };
  assert.deepEqual(playerOf(g, 'w'), { name: 'opus', effort: 'xhigh', key: 'opus+XHigh' });
  assert.equal(playerOf(g, 'b').name, 'engine:fsf:nodes=100');
  assert.equal(playerOf({ tags: { White: 'codex:astra', WhiteEffort: 'max' } }, 'w').name, 'astra');
  const agyGame = { tags: { White: 'agy:gemini-4-neon', Black: 'agy:claude-opus-5-5', WhiteEffort: 'xhigh', BlackEffort: 'high' } };
  assert.deepEqual(playerOf(agyGame, 'w'), { name: 'gemini-4-neon', effort: 'xhigh', key: 'gemini-4-neon+xhigh' });
  assert.deepEqual(playerOf(agyGame, 'b'), { name: 'claude-opus-5-5', effort: 'high', key: 'claude-opus-5-5+high' });
});

test('标题画面全称：补厂商，认不出的照原名（agy 同时跑多家族模型，不映射固定厂商）', () => {
  const g = { tags: { White: 'codex:astra', Black: 'claude:opus', WhiteEffort: 'max' } };
  assert.deepEqual(fullName(g, 'w'), { name: 'GPT astra', effort: 'max' });
  assert.deepEqual(fullName(g, 'b'), { name: 'Claude opus', effort: '' });
  assert.equal(fullName({ tags: { Red: 'engine:fsf:nodes=100' } }, 'w').name, 'engine:fsf:nodes=100');
  assert.deepEqual(fullName(g, 'w', false), { name: 'astra', effort: 'max' });   // vendor=0
  const agyGame = { tags: { White: 'agy:gemini-4-neon', Black: 'agy:claude-opus-5-5', WhiteEffort: 'xhigh', BlackEffort: 'high' } };
  assert.deepEqual(fullName(agyGame, 'w'), { name: 'gemini-4-neon', effort: 'xhigh' });
  assert.deepEqual(fullName(agyGame, 'b'), { name: 'claude-opus-5-5', effort: 'high' });
  // 冒号后模型名本身已带厂商前缀时不再重复拼接（消除 GPT gpt-6.2-astra / Gemini gemini-4-argon-high）
  const dupGame = { tags: { White: 'codex:gpt-6.2-astra', Black: 'gemini:gemini-4-argon-high', WhiteEffort: 'max', BlackEffort: 'high' } };
  assert.deepEqual(fullName(dupGame, 'w'), { name: 'gpt-6.2-astra', effort: 'max' });
  assert.deepEqual(fullName(dupGame, 'b'), { name: 'gemini-4-argon-high', effort: 'high' });
  assert.deepEqual(playerOf(dupGame, 'w'), { name: 'gpt-6.2-astra', effort: 'max', key: 'gpt-6.2-astra+max' });
  const respGame = { tags: { White: 'responses:gpt-6.3-astra', WhiteEffort: 'max' } };
  assert.deepEqual(playerOf(respGame, 'w'), { name: 'gpt-6.3-astra', effort: 'max', key: 'gpt-6.3-astra+max' });
  assert.deepEqual(fullName(respGame, 'w'), { name: 'gpt-6.3-astra', effort: 'max' });
  assert.deepEqual(displayPlayer(respGame, 'w', { lang: 'en' }), { name: 'GPT-6.3 Astra', effort: 'max', key: 'gpt-6.3-astra+max' });
  const flashGame = { tags: { Red: 'gemini:gemini-3.8-flash-high', RedEffort: 'high' } };
  assert.deepEqual(fullName(flashGame, 'w'), { name: 'gemini-3.8-flash-high', effort: 'high' });
});

test('token 写法', () => {
  assert.deepEqual([0, 999, 1000, 3449, 9949, 9950, 38400, 999499, 999500, 1234567].map(fmtTokens),
    ['0', '999', '1k', '3.4k', '9.9k', '10k', '38k', '999k', '1M', '1.2M']);
});

test('累计思考 token 按半回合（含 startTurn 黑先归属与 hasPos）', () => {
  const notes = ['[%think 10]', '[%think 5]', '', '[%think 7]'].map((c) => moveNote({ comments: [c] }));
  const { think, has, hasPos } = thinkTotals(notes);
  assert.deepEqual(think.w, [0, 10, 10, 10, 10]);
  assert.deepEqual(think.b, [0, 0, 5, 5, 12]);
  assert.deepEqual(has, { w: true, b: true });
  assert.deepEqual(hasPos, { w: true, b: true });

  // 黑先 FEN（startTurn = 'b'）：第 0 步归黑，第 1 步归白，避免错边累计
  const blackFirst = thinkTotals(notes, 'b');
  assert.deepEqual(blackFirst.think.b, [0, 10, 10, 10, 10]);
  assert.deepEqual(blackFirst.think.w, [0, 0, 5, 5, 12]);
  assert.deepEqual(blackFirst.has, { w: true, b: true });
  assert.deepEqual(blackFirst.hasPos, { w: true, b: true });

  // startTurn = 'r' 等价于先手 'w'
  assert.deepEqual(thinkTotals(notes, 'r'), { think, has, hasPos });

  // 全零席位与无 %think 席位：has 与 hasPos 精确区分
  const zeroNotes = ['[%think 0]', '', '[%think 0]', '[%think 20]'].map((c) => moveNote({ comments: [c] }));
  const zr = thinkTotals(zeroNotes, 'w');
  assert.deepEqual(zr.has, { w: true, b: true });
  assert.deepEqual(zr.hasPos, { w: false, b: true });
  assert.deepEqual(zr.think.w, [0, 0, 0, 0, 0]);
  assert.deepEqual(zr.think.b, [0, 0, 0, 0, 20]);

  const allZero = thinkTotals(['[%think 0]', '[%think 0]'].map((c) => moveNote({ comments: [c] })));
  assert.deepEqual(allZero.has, { w: true, b: true });
  assert.deepEqual(allZero.hasPos, { w: false, b: false });

  const noThink = thinkTotals(['', ''].map((c) => moveNote({ comments: [c] })));
  assert.deepEqual(noThink.has, { w: false, b: false });
  assert.deepEqual(noThink.hasPos, { w: false, b: false });

  // 真实黑先 FEN fixture（layout-extreme-chess.pgn G11）：黑走第 1 步归黑，不归白
  const extremeGames = parsePgn(decodeText(readFileSync(new URL('./fixtures/layout-extreme-chess.pgn', import.meta.url))));
  const g11 = extremeGames[10];
  const g11Notes = g11.moves.map(moveNote);
  const g11StartTurn = g11.tags.FEN.split(' ')[1];
  assert.equal(g11StartTurn, 'b');
  const g11Tok = thinkTotals(g11Notes, g11StartTurn);
  assert.ok(g11Tok.think.b[1] > 0 && g11Tok.think.w[1] === 0);
  assert.ok(g11Tok.think.w[2] > 0);
});

test('版式极限造局：比分、回合数、结果文字', () => {
  const games = parsePgn(decodeText(readFileSync(new URL('./fixtures/layout-extreme-chess.pgn', import.meta.url))));
  assert.equal(games.length, 12);
  const last = games[10];
  const s = scoresBefore(games, 10);
  assert.equal(s['deepseek-v4-pro+xhigh'], 10);
  assert.equal(startMoveNumber(last), 121);
  assert.equal(resultText(last, false), '和棋 · 满 200 个半回合，判和');
});

test('结束原因去括注', () => {
  assert.equal(cleanReason('满 200 个半回合（研究设的上限），判和'), '满 200 个半回合，判和');
  assert.equal(cleanReason('将死'), '将死');
  assert.equal(cleanReason('超时 (by rule) 判负'), '超时判负');
  assert.equal(cleanReason(undefined), '');
});

test('总比分：按人累计、高分在前', () => {
  const E = { 'claude:opus': 'xhigh', 'codex:astra': 'max' };
  const g = (w, b, r) => ({ tags: { White: w, Black: b, WhiteEffort: E[w], BlackEffort: E[b] }, result: r });
  const t = totals([g('claude:opus', 'codex:astra', '0-1'), g('codex:astra', 'claude:opus', '1/2-1/2')]);
  assert.deepEqual(t.map((p) => [p.name, p.score]), [['astra', 1.5], ['opus', 0.5]]);
  const td = totals([g('claude:opus', 'codex:astra', '0-1'), g('codex:astra', 'claude:opus', '1/2-1/2')], null, { display: true, lang: 'en' });
  assert.deepEqual(td.map((p) => [p.name, p.score]), [['GPT Astra', 1.5], ['Claude Opus', 0.5]]);
});

test('统一对外显示名 displayName / displayPlayer：规范全仓模型、去重尾档位、agy 不臆断厂商、引擎与随机规范化', () => {
  const cases = [
    ['agy:gemini-4-neon', 'Gemini 4 Neon'],
    ['agy:gemini-4-carbon', 'Gemini 4 Carbon'],
    ['agy:claude-opus-5-5', 'Claude Opus 5.5 (agy)'],
    ['agy:claude-opus-5-5-high', 'Claude Opus 5.5 (agy)'],
    ['gemini:gemini-4-argon-high', 'Gemini 4 Argon'],
    ['gemini:gemini-3.8-flash-high', 'Gemini 3.8 Flash'],
    ['codex:gpt-6.2-astra', 'GPT-6.2 Astra'],
    ['codex:gpt-6.3-astra', 'GPT-6.3 Astra'],
    ['responses:gpt-6.3-astra', 'GPT-6.3 Astra'],
    ['responses:gpt-6.3-astra-max', 'GPT-6.3 Astra'],
    ['claude:opus', 'Claude Opus'],
    ['codex:astra', 'GPT Astra'],
    ['codex:sol', 'GPT Sol'],
    ['deepseek:deepseek-reasoner', 'DeepSeek Reasoner'],
    ['deepseek:deepseek-v4-pro', 'DeepSeek V4 Pro'],
    ['openrouter:anthropic/claude-opus-5-5', 'Claude Opus 5.5'],
    ['engine:fsf:nodes=100', 'Fairy-Stockfish · nodes=100'],
    ['engine:fsf:depth=6', 'Fairy-Stockfish · depth=6'],
    ['engine:stockfish:elo=1900', 'Stockfish · elo=1900'],
    ['engine:sf:skill=5', 'Stockfish · skill=5'],
    ['engine:maia-1900', 'Maia 1900'],
    ['engine:maia-1100', 'Maia 1100'],
    ['gemini-4-neon', 'Gemini 4 Neon'],
    ['claude-opus-5-5-high', 'Claude Opus 5.5'],
    ['gpt-6.2-astra', 'GPT-6.2 Astra'],
    ['gpt-6.3-astra', 'GPT-6.3 Astra'],
    ['Claude-Dupont', 'Claude-Dupont'],
    ['Claude', 'Claude'],
    ['Gemini-Smith', 'Gemini-Smith'],
    ['GPT-Fan', 'GPT-Fan'],
    ['Grok-Player', 'Grok-Player'],
    ['Stockfish 16', 'Stockfish 16'],
    ['Magnus Carlsen', 'Magnus Carlsen'],
    ['胡荣华', '胡荣华'],
  ];
  for (const [raw, want] of cases) {
    assert.equal(displayName(raw, 'en'), want, raw);
    assert.equal(displayName(raw, 'zh'), want, raw);
  }
  assert.equal(displayName('random', 'en'), 'Random');
  assert.equal(displayName('random', 'zh'), '随机棋手');

  // 绝不修改 playerOf().key 与 effort；剥去重复 -high 后缀后与 effort 拼接不出现 -high +high
  const g = {
    tags: {
      White: 'gemini:gemini-4-argon-high',
      Black: 'agy:claude-opus-5-5-high',
      WhiteEffort: 'high',
      BlackEffort: 'high',
    },
  };
  assert.deepEqual(displayPlayer(g, 'w', { lang: 'en' }), { name: 'Gemini 4 Argon', effort: 'high', key: 'gemini-4-argon-high+high' });
  assert.deepEqual(displayPlayer(g, 'b', { lang: 'en' }), { name: 'Claude Opus 5.5 (agy)', effort: 'high', key: 'claude-opus-5-5-high+high' });
  // 显式 names= 覆盖优先于 displayName
  const names = new Map([['gemini:gemini-4-argon-high', 'Custom Argon']]);
  assert.equal(displayPlayer(g, 'w', { lang: 'en', names }).name, 'Custom Argon');
});

test('未完赛 resultParts / resultText / compactTermination / matchTrail：带停盘原因 vs 裸 * vs 和棋', () => {
  assert.equal(points('*'), null);

  const gLimit = {
    tags: { White: 'claude:opus', Black: 'codex:gpt-6.3-astra', Result: '*', Termination: '白方思考量过大触及 5 小时额度上限' },
    result: '*',
  };
  const gPaused = {
    tags: { White: 'codex:gpt-6.3-astra', Black: 'claude:opus', Result: '*', Termination: '人工暂停，因黑方思考量过大未续跑' },
    result: '*',
  };
  const gBare = {
    tags: { White: 'claude:opus', Black: 'codex:gpt-6.3-astra', Result: '*' },
    result: '*',
  };
  const gBlankTerm = {
    tags: { White: 'claude:opus', Black: 'codex:gpt-6.3-astra', Result: '*', Termination: '   ' },
    result: '*',
  };
  const gDraw = {
    tags: { White: 'claude:opus', Black: 'codex:gpt-6.3-astra', Result: '1/2-1/2', Termination: '逼和，判和' },
    result: '1/2-1/2',
  };

  // * + Termination 返回 unfinished: true 且无 winner
  assert.deepEqual(resultParts(gLimit, false, 'zh'), {
    head: '未完赛',
    why: '白方思考量过大触及 5 小时额度上限',
    winner: null,
    unfinished: true,
  });
  assert.deepEqual(resultParts(gLimit, false, 'en'), {
    head: 'Unfinished',
    why: 'White hit 5-hour usage limit after heavy thinking',
    winner: null,
    unfinished: true,
  });
  assert.equal(resultText(gLimit, false, 'zh'), '未完赛 · 白方思考量过大触及 5 小时额度上限');
  assert.equal(resultText(gLimit, false, 'en'), 'Unfinished · White hit 5-hour usage limit after heavy thinking');

  assert.deepEqual(resultParts(gPaused, false, 'en'), {
    head: 'Unfinished',
    why: "Paused manually; not resumed due to Black's heavy thinking",
    winner: null,
    unfinished: true,
  });

  // 裸 *（无 Termination 或全空白）继续返回 null
  assert.equal(resultParts(gBare, false, 'zh'), null);
  assert.equal(resultParts(gBare, false, 'en'), null);
  assert.equal(resultText(gBare, false, 'zh'), null);
  assert.equal(resultParts(gBlankTerm, false, 'zh'), null);

  // 1/2-1/2 不带 unfinished 标记
  const drawParts = resultParts(gDraw, false, 'en');
  assert.equal(drawParts.head, 'Draw');
  assert.equal(Boolean(drawParts.unfinished), false);

  // compactTermination & matchTrail 兼容新旧两态
  assert.equal(compactTermination('', '*', 'zh'), '未完赛');
  assert.equal(compactTermination('', '*', 'en'), 'Ongoing');
  assert.equal(compactTermination(gLimit.tags.Termination, '*', 'zh'), '额度上限');
  assert.equal(compactTermination(gLimit.tags.Termination, '*', 'en'), 'Usage limit');
  assert.equal(compactTermination(gPaused.tags.Termination, '*', 'zh'), '人工暂停');
  assert.equal(compactTermination(gPaused.tags.Termination, '*', 'en'), 'Paused');
  assert.equal(compactTermination('其他未归类停盘', '*', 'zh'), '未完赛');
  assert.equal(compactTermination('Other stop reason', '*', 'en'), 'Ongoing');

  const trailZh = matchTrail([gLimit, gPaused, gBare], null, { display: true, lang: 'zh' });
  const trailEn = matchTrail([gLimit, gPaused, gBare], null, { display: true, lang: 'en' });
  assert.deepEqual(trailZh.map((x) => [x.scoreText, x.winner, x.shortReason]), [
    ['*', null, '额度上限'],
    ['*', null, '人工暂停'],
    ['*', null, '未完赛'],
  ]);
  assert.deepEqual(trailEn.map((x) => [x.scoreText, x.winner, x.shortReason]), [
    ['*', null, 'Usage limit'],
    ['*', null, 'Paused'],
    ['*', null, 'Ongoing'],
  ]);
});

test('输出格式标签（WhiteOutputFormat / BlackOutputFormat）：同模型 A/B 区分身份与总比分，无标签局零变更', () => {
  const g1 = {
    tags: {
      White: 'responses:gpt-6.3-astra',
      Black: 'responses:gpt-6.3-astra',
      WhiteEffort: 'max',
      BlackEffort: 'max',
      WhiteOutputFormat: 'json-schema',
      Termination: '将死',
    },
    result: '1-0',
  };
  const g2 = {
    tags: {
      White: 'responses:gpt-6.3-astra',
      Black: 'responses:gpt-6.3-astra',
      WhiteEffort: 'max',
      BlackEffort: 'max',
      BlackOutputFormat: 'json-schema',
      Termination: '满 200 个半回合（研究设的上限），判和',
    },
    result: '1/2-1/2',
  };
  const g3 = { ...g1 };
  const g4 = { ...g2, tags: { ...g2.tags, Termination: '将死' }, result: '0-1' };

  assert.deepEqual(playerOf(g1, 'w'), { name: 'gpt-6.3-astra', effort: 'max', key: 'gpt-6.3-astra+max+json-schema' });
  assert.deepEqual(playerOf(g1, 'b'), { name: 'gpt-6.3-astra', effort: 'max', key: 'gpt-6.3-astra+max' });
  assert.deepEqual(displayPlayer(g1, 'w', { lang: 'en' }), {
    name: 'GPT-6.3 Astra (json-schema)', effort: 'max', key: 'gpt-6.3-astra+max+json-schema',
  });
  assert.deepEqual(displayPlayer(g1, 'b', { lang: 'en' }), {
    name: 'GPT-6.3 Astra (text)', effort: 'max', key: 'gpt-6.3-astra+max',
  });
  assert.deepEqual(fullName(g1, 'w', false), { name: 'gpt-6.3-astra (json-schema)', effort: 'max' });
  assert.deepEqual(fullName(g1, 'b', false), { name: 'gpt-6.3-astra (text)', effort: 'max' });

  // 异模型单侧带格式标签时，仅标注带格式侧，不强行给另一模型补 (text)
  const mixed = {
    tags: { White: 'agy:gemini-4-neon', Black: 'responses:gpt-6.3-astra', WhiteEffort: 'xhigh', BlackEffort: 'max', BlackOutputFormat: 'json-schema' },
  };
  assert.equal(displayPlayer(mixed, 'w', { lang: 'en' }).name, 'Gemini 4 Neon');
  assert.equal(displayPlayer(mixed, 'b', { lang: 'en' }).name, 'GPT-6.3 Astra (json-schema)');

  // 4 盘 A/B 总比分按格式键拆出 3.5 : 0.5，且逐局短名保持版本号在前、后缀在后
  const t = totals([g1, g2, g3, g4], null, { display: true, lang: 'en' });
  assert.deepEqual(t.map((p) => [p.name, p.score]), [
    ['GPT-6.3 Astra (json-schema)', 3.5],
    ['GPT-6.3 Astra (text)', 0.5],
  ]);
  const trail = matchTrail([g1, g2], null, { display: true, lang: 'en' });
  assert.deepEqual(trail.map((x) => [x.white.short, x.black.short, x.scoreText]), [
    ['Astra 6.3 (json-schema)', 'Astra 6.3 (text)', '1–0'],
    ['Astra 6.3 (text)', 'Astra 6.3 (json-schema)', '½–½'],
  ]);
});
