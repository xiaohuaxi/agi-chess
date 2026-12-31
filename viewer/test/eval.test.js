// 共享评分纯函数模块（viewer/lib/eval.js）单元测试 + 全仓 216 盘入库对局（213 完赛 + 3 未完探索）离线方向回归测试。
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { computeEvalState, formatCpOneDecimal, formatStepEval, parseEvalRaw, xiangqiCpToPct } from '../lib/eval.js';
import { points } from '../lib/match.js';
import { decodeText } from '../lib/pgn.js';
import { loadGamesWithAnalysis } from '../lib/replay.js';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');

test('parseEvalRaw 与 formatCpOneDecimal：修正负厘兵浮点四舍五入边界（-705 → -7.1）', () => {
  assert.deepEqual(parseEvalRaw('cp -705'), { kind: 'cp', n: -705 });
  assert.deepEqual(parseEvalRaw('  mate +3 '), { kind: 'mate', n: 3 });
  assert.deepEqual(parseEvalRaw('end +1'), { kind: 'end', n: 1 });
  assert.equal(parseEvalRaw('invalid'), null);
  assert.equal(parseEvalRaw(null), null);

  // 关键回归：JS 中 (-705 / 100).toFixed(1) === "-7.0"，整数十分位四舍五入须得 "-7.1"
  assert.equal(formatCpOneDecimal(-705), '-7.1');
  assert.equal(formatCpOneDecimal(705), '+7.1');
  assert.equal(formatCpOneDecimal(-704), '-7.0');
  assert.equal(formatCpOneDecimal(-5), '-0.1');
  assert.equal(formatCpOneDecimal(-4), '0.0');
  assert.equal(formatCpOneDecimal(4), '0.0');
  assert.equal(formatCpOneDecimal(0), '0.0');
  assert.equal(formatCpOneDecimal(480), '+4.8');
  assert.equal(formatCpOneDecimal(-320), '-3.2');
  assert.equal(formatCpOneDecimal(180), '+1.8');
});

test('computeEvalState：国象开局真实 wp_before、白优/黑优奇偶视角翻转、将死强制按 Result 覆盖、和棋居中与稀疏缺失边界', () => {
  const chessGame = {
    kind: 'chess',
    result: '1-0',
    steps: [
      { ply: 1, side: 'w', eval: { before: 'cp 37', wp_before: 53.4, after: 'cp 480', wp_after: 86.2 } },
      { ply: 2, side: 'b', eval: { after: 'cp 705', wp_after: 91.5 } }, // 黑走后黑优 +705 → 白视角 -705 / 8.5%
      { ply: 3, side: 'w', eval: { after: 'mate 3', wp_after: 97.5 } },
      { ply: 4, side: 'b', eval: { after: 'mate 2', wp_after: 97.5 } }, // 黑走后黑 2 步杀 → 白视角 -M2 / 2.5%
      { ply: 5, side: 'w', eval: { after: 'end +1', wp_after: 97.5 } }, // 终局将死实测 wp_after=97.5 → 强制 100 / 1-0
    ],
  };

  // 开局 ply=0（读取第 1 步真实 before / wp_before，不再硬编码 50% / 0.0）
  const s0 = computeEvalState(chessGame, 0);
  assert.equal(s0.available, true);
  assert.equal(s0.firstPct, 53.4);
  assert.equal(s0.secondPct, 46.6);
  assert.equal(s0.label, '+0.4');
  assert.equal(s0.isWinProb, true);
  assert.equal(s0.side, 'first');
  assert.equal(s0.advantage, 'first');
  assert.equal(s0.cp, 37);
  assert.equal(s0.isTerminal, false);

  // 黑先开局（自定义 FEN）：第 1 步黑走，before/wp_before 按黑方视角翻转回白方视角
  const blackStartGame = {
    kind: 'chess',
    result: '*',
    steps: [{ ply: 1, side: 'b', eval: { before: 'cp 50', wp_before: 56.0, after: 'cp 40', wp_after: 54.0 } }],
  };
  const sb0 = computeEvalState(blackStartGame, 0);
  assert.equal(sb0.available, true);
  assert.equal(sb0.firstPct, 44.0);
  assert.equal(sb0.label, '-0.5');
  assert.equal(sb0.side, 'second');

  // 奇数 ply 白走：直接取白方视角
  const s1 = computeEvalState(chessGame, 1);
  assert.equal(s1.available, true);
  assert.equal(s1.firstPct, 86.2);
  assert.equal(s1.secondPct, 13.8);
  assert.equal(s1.label, '+4.8');
  assert.equal(s1.isWinProb, true);
  assert.equal(s1.advantage, 'first');

  // 偶数 ply 黑走：翻转为白方视角，且 -705 cp 显示为 -7.1
  const s2 = computeEvalState(chessGame, 2);
  assert.equal(s2.available, true);
  assert.equal(s2.firstPct, 8.5);
  assert.equal(s2.secondPct, 91.5);
  assert.equal(s2.label, '-7.1');
  assert.equal(s2.cp, -705);
  assert.equal(s2.advantage, 'second');

  // 杀棋步方向翻转
  assert.equal(computeEvalState(chessGame, 3).label, 'M3');
  assert.equal(computeEvalState(chessGame, 4).label, '-M2');
  assert.equal(computeEvalState(chessGame, 4).firstPct, 2.5);

  // 终局格强制按 Result 覆盖 wp_after=97.5
  const sEndW = computeEvalState(chessGame, 5);
  assert.equal(sEndW.available, true);
  assert.equal(sEndW.firstPct, 100);
  assert.equal(sEndW.secondPct, 0);
  assert.equal(sEndW.label, '1-0');
  assert.equal(sEndW.advantage, 'terminal');
  assert.equal(sEndW.isTerminal, true);

  const sEndB = computeEvalState({ ...chessGame, result: '0-1' }, 5);
  assert.equal(sEndB.firstPct, 0);
  assert.equal(sEndB.secondPct, 100);
  assert.equal(sEndB.label, '0-1');
  assert.equal(sEndB.isTerminal, true);

  const sEndD = computeEvalState({ ...chessGame, result: '1/2-1/2' }, 5);
  assert.equal(sEndD.firstPct, 50);
  assert.equal(sEndD.secondPct, 50);
  assert.equal(sEndD.label, '½-½');
  assert.equal(sEndD.isTerminal, true);

  // 缺 wp_after 但有 after 的兜底
  const fallbackGame = {
    kind: 'chess',
    result: '*',
    steps: [{ ply: 1, side: 'w', eval: { after: 'cp 200', wp_after: null } }],
  };
  const fb = computeEvalState(fallbackGame, 1);
  assert.equal(fb.available, true);
  assert.equal(fb.isWinProb, false);
  assert.ok(fb.firstPct > 50 && fb.firstPct < 98);
  assert.equal(fb.label, '+2.0');

  // 无分析数据时严禁假装 50%
  const noAna = { kind: 'chess', result: '1-0', steps: [{ ply: 1, side: 'w' }, { ply: 2, side: 'b' }] };
  for (const p of [0, 1, 2]) {
    const st = computeEvalState(noAna, p);
    assert.equal(st.available, false);
    assert.equal(st.firstPct, null);
    assert.equal(st.label, null);
  }
  // 显式 allowResultWithoutAnalysis 选项只在终局步生效
  const allowEnd = computeEvalState(noAna, 2, { allowResultWithoutAnalysis: true });
  assert.equal(allowEnd.available, true);
  assert.equal(allowEnd.firstPct, 100);
  assert.equal(allowEnd.label, '1-0');

  // 单步缺失分析（中间步）返回 available: false
  const partial = {
    kind: 'chess',
    result: '*',
    steps: [
      { ply: 1, side: 'w', eval: { before: 'cp 37', wp_before: 53.4, after: 'cp 50', wp_after: 54 } },
      { ply: 2, side: 'b' },
      { ply: 3, side: 'w', eval: { after: 'cp 60', wp_after: 55 } },
    ],
  };
  assert.equal(computeEvalState(partial, 0).available, true);
  assert.equal(computeEvalState(partial, 1).available, true);
  assert.equal(computeEvalState(partial, 2).available, false);
  assert.equal(computeEvalState(partial, 3).available, true);

  // 稀疏缺失分析（仅含第 2 步，缺第 1 步与末步）：ply=0、ply=1、末步一律返回 available: false，绝不凭空显示 50% 或 0%
  const sparse = {
    kind: 'chess',
    result: '0-1',
    steps: [
      { ply: 1, side: 'w' },
      { ply: 2, side: 'b', eval: { before: 'cp -32', wp_before: 47.1, after: 'cp -35', wp_after: 46.8 } },
      { ply: 3, side: 'w' },
      { ply: 4, side: 'b' },
    ],
  };
  assert.equal(computeEvalState(sparse, 0).available, false);
  assert.equal(computeEvalState(sparse, 1).available, false);
  assert.equal(computeEvalState(sparse, 2).available, true);
  assert.equal(computeEvalState(sparse, 2).firstPct, 53.2);
  assert.equal(computeEvalState(sparse, 3).available, false);
  assert.equal(computeEvalState(sparse, 4).available, false);
});

test('computeEvalState：中国象棋红方视角、独立单调饱和映射且严禁输出 %', () => {
  // 单调性与边界 [2, 98]
  assert.equal(xiangqiCpToPct(0), 50);
  assert.ok(xiangqiCpToPct(180) > 50 && xiangqiCpToPct(180) < xiangqiCpToPct(600));
  assert.ok(xiangqiCpToPct(-180) < 50 && xiangqiCpToPct(-180) > xiangqiCpToPct(-600));
  assert.equal(xiangqiCpToPct(50000), 98);
  assert.equal(xiangqiCpToPct(-50000), 2);

  const xqGame = {
    kind: 'xiangqi',
    result: '0-1',
    steps: [
      { ply: 1, side: 'w', eval: { after: 'cp 180', wp_after: null } },  // 红走红优 +180
      { ply: 2, side: 'b', eval: { after: 'cp 320', wp_after: null } },  // 黑走黑优 +320 → 红视角 -320
      { ply: 3, side: 'w', eval: { after: 'mate 4', wp_after: null } },  // 红走红 4 步杀 → M4
      { ply: 4, side: 'b', eval: { after: 'mate 2', wp_after: null } },  // 黑走黑 2 步杀 → -M2
      { ply: 5, side: 'w', eval: { after: 'cp -705', wp_after: null } }, // 红走红劣 -705 → -7.1
      { ply: 6, side: 'b', eval: { after: 'end +1', wp_after: null } },  // 终局 0-1
    ],
  };

  const r1 = computeEvalState(xqGame, 1);
  assert.equal(r1.available, true);
  assert.equal(r1.isWinProb, false);
  assert.equal(r1.label, '+1.8');
  assert.ok(!r1.label.includes('%'));
  assert.ok(r1.firstPct > 50 && r1.firstPct <= 98);
  assert.equal(r1.advantage, 'first');

  const r2 = computeEvalState(xqGame, 2);
  assert.equal(r2.isWinProb, false);
  assert.equal(r2.label, '-3.2');
  assert.ok(!r2.label.includes('%'));
  assert.ok(r2.firstPct < 50 && r2.firstPct >= 2);
  assert.equal(r2.advantage, 'second');

  const r3 = computeEvalState(xqGame, 3);
  assert.equal(r3.isWinProb, false);
  assert.equal(r3.label, 'M4');
  assert.ok(r3.firstPct >= 98 && r3.firstPct <= 100);

  const r4 = computeEvalState(xqGame, 4);
  assert.equal(r4.isWinProb, false);
  assert.equal(r4.label, '-M2');
  assert.ok(r4.firstPct >= 0 && r4.firstPct <= 2);

  const r5 = computeEvalState(xqGame, 5);
  assert.equal(r5.label, '-7.1');

  const rEnd = computeEvalState(xqGame, 6);
  assert.equal(rEnd.firstPct, 0);
  assert.equal(rEnd.label, '0-1');
  assert.equal(rEnd.isWinProb, false);
  assert.equal(rEnd.isTerminal, true);

  // formatStepEval 向后兼容校验
  assert.equal(formatStepEval({ side: 'w', eval: { before: 'cp 0', after: 'cp -705', wp_before: 50, wp_after: 5 } }, false, 'en').score, '0.00 → -7.05');
});

test('全仓 216 盘入库对局离线方向回归：128 盘国象 wp_after 与 87 盘中象厘兵零反转、零越界；213 完赛终局对齐 Result、3 未完末步保留真实评分', (t) => {
  const pgns = execFileSync('git', ['ls-files', '-z', 'runs/'], { cwd: ROOT, maxBuffer: 16 * 1024 * 1024 })
    .toString('utf8')
    .split('\0')
    .filter((f) => /^runs\/(?!quiz-).+\/game\.pgn$/.test(f))
    .sort();

  assert.equal(pgns.length, 216, '入库对局应为 216 盘（213 完赛 + 3 未完探索）');

  let chessGames = 0, chessPlies = 0;
  let xqGames = 0, xqWithAna = 0, xqPlies = 0, noAnaGames = 0;
  let finishedWithAna = 0, unfinishedWithAna = 0;

  for (const rel of pgns) {
    const pgnAbs = join(ROOT, rel);
    const anaRel = rel.replace(/game\.pgn$/, 'analysis.jsonl');
    const anaAbs = join(ROOT, anaRel);
    const hasAna = existsSync(anaAbs);
    const inputs = [{ name: rel, text: decodeText(readFileSync(pgnAbs)) }];
    if (hasAna) inputs.push({ name: anaRel, text: decodeText(readFileSync(anaAbs)) });

    const loaded = loadGamesWithAnalysis(inputs);
    assert.equal(loaded.length, 1, rel);
    const entry = loaded[0];
    const { game, rep } = entry;
    const total = rep.steps.length;
    const res = game.result || game.tags.Result;

    if (!hasAna) {
      noAnaGames++;
      if (rep.kind === 'xiangqi') xqGames++;
      else chessGames++;
      // 无分析盘所有半回合（含开局与终局）均须返回 available: false
      for (const p of [0, Math.min(1, total), total]) {
        const st = computeEvalState(entry, p);
        assert.equal(st.available, false, `${rel} ply=${p} 无分析时不得假装可用`);
        assert.equal(st.firstPct, null, `${rel} ply=${p} firstPct 须为 null`);
      }
      continue;
    }

    // 开局 ply=0：读取第 1 步真实的 wp_before / before
    const s0 = computeEvalState(entry, 0);
    assert.equal(s0.available, true, `${rel} ply=0`);
    const firstStep = rep.steps[0];
    if (rep.kind === 'chess') {
      const k0 = firstStep.side === 'b' ? -1 : 1;
      const expected0 = k0 === 1 ? firstStep.eval.wp_before : 100 - firstStep.eval.wp_before;
      assert.equal(s0.isWinProb, true, `${rel} ply=0`);
      assert.ok(Math.abs(s0.firstPct - expected0) < 0.002, `${rel} ply=0: got ${s0.firstPct}, expected ${expected0}`);
      assert.equal(s0.firstPct, 53.4, `${rel} ply=0 国象标准开局应为 53.4%`);
      assert.equal(s0.label, '+0.4', `${rel} ply=0 国象标准开局应为 +0.4`);
    } else {
      assert.equal(s0.isWinProb, false, `${rel} ply=0 中象严禁 isWinProb=true`);
      assert.ok(typeof s0.label === 'string' && !s0.label.includes('%'), `${rel} ply=0 label=${s0.label}`);
      const p0 = parseEvalRaw(firstStep.eval.before);
      const k0 = firstStep.side === 'b' ? -1 : 1;
      if (p0?.kind === 'cp') {
        assert.equal(s0.firstPct, xiangqiCpToPct(k0 * p0.n), `${rel} ply=0`);
      }
    }

    if (rep.kind === 'chess') {
      chessGames++;
      for (let p = 1; p < total; p++) {
        chessPlies++;
        const step = rep.steps[p - 1];
        const st = computeEvalState(entry, p);
        assert.equal(st.available, true, `${rel} ply=${p}`);
        assert.equal(st.isWinProb, true, `${rel} ply=${p}`);
        assert.ok(Number.isFinite(st.firstPct) && st.firstPct >= 0 && st.firstPct <= 100, `${rel} ply=${p} firstPct=${st.firstPct}`);
        assert.ok(Math.abs(st.firstPct + st.secondPct - 100) < 1e-6, `${rel} ply=${p}`);
        const expectedWhiteWp = p % 2 === 1 ? step.eval.wp_after : 100 - step.eval.wp_after;
        assert.ok(Math.abs(st.firstPct - expectedWhiteWp) < 0.002,
          `${rel} ply=${p} side=${step.side}: got ${st.firstPct}, expected ${expectedWhiteWp}`);
        if (st.label !== null) assert.ok(!st.label.includes('%'), `${rel} ply=${p} label=${st.label}`);
      }
      chessPlies++;
    } else {
      xqGames++;
      xqWithAna++;
      for (let p = 1; p < total; p++) {
        xqPlies++;
        const step = rep.steps[p - 1];
        const st = computeEvalState(entry, p);
        assert.equal(st.available, true, `${rel} ply=${p}`);
        assert.equal(st.isWinProb, false, `${rel} ply=${p} 中象严禁 isWinProb=true`);
        assert.ok(Number.isFinite(st.firstPct) && st.firstPct >= 0 && st.firstPct <= 100, `${rel} ply=${p} firstPct=${st.firstPct}`);
        assert.ok(Math.abs(st.firstPct + st.secondPct - 100) < 1e-6, `${rel} ply=${p}`);
        assert.ok(typeof st.label === 'string' && !st.label.includes('%'), `${rel} ply=${p} 中象严禁输出 %：${st.label}`);
        const parsed = parseEvalRaw(step.eval.after);
        const k = p % 2 === 1 ? 1 : -1;
        if (parsed.kind === 'cp') {
          const redCp = k * parsed.n;
          if (redCp > 0) assert.ok(st.firstPct > 50, `${rel} ply=${p} redCp=${redCp} firstPct=${st.firstPct}`);
          else if (redCp < 0) assert.ok(st.firstPct < 50, `${rel} ply=${p} redCp=${redCp} firstPct=${st.firstPct}`);
          else assert.equal(st.firstPct, 50, `${rel} ply=${p}`);
        } else if (parsed.kind === 'mate' && parsed.n !== 0) {
          const redMate = k * parsed.n;
          if (redMate > 0) assert.ok(st.firstPct >= 98, `${rel} ply=${p} redMate=${redMate} firstPct=${st.firstPct}`);
          else assert.ok(st.firstPct <= 2, `${rel} ply=${p} redMate=${redMate} firstPct=${st.firstPct}`);
        }
      }
      xqPlies++;
    }

    // 末步按 points(res) 分流：213 完赛严格对齐 Result（isTerminal=true），3 未完保留真实非终局白方视角 wp_after（isTerminal=false）
    const sEnd = computeEvalState(entry, total);
    assert.equal(sEnd.available, true, `${rel} end`);
    if (points(res) !== null) {
      finishedWithAna++;
      assert.equal(sEnd.isTerminal, true, `${rel} end`);
      assert.equal(sEnd.advantage, 'terminal', `${rel} end`);
      if (res === '1-0') {
        assert.equal(sEnd.firstPct, 100, `${rel} 1-0`);
        assert.equal(sEnd.label, '1-0', `${rel} 1-0`);
      } else if (res === '0-1') {
        assert.equal(sEnd.firstPct, 0, `${rel} 0-1`);
        assert.equal(sEnd.label, '0-1', `${rel} 0-1`);
      } else if (res === '1/2-1/2') {
        assert.equal(sEnd.firstPct, 50, `${rel} 1/2-1/2`);
        assert.equal(sEnd.label, '½-½', `${rel} 1/2-1/2`);
      }
      if (rep.kind === 'xiangqi') assert.equal(sEnd.isWinProb, false, `${rel} end`);
    } else {
      unfinishedWithAna++;
      const lastStep = rep.steps[total - 1];
      assert.equal(res, '*', `${rel} 未完局 Result 应为 *`);
      assert.equal(sEnd.isTerminal, false, `${rel} 未完局末步严禁标记 isTerminal`);
      assert.notEqual(sEnd.advantage, 'terminal', `${rel} 未完局末步严禁标记 advantage=terminal`);
      if (rep.kind === 'chess') {
        const expectedWhiteWp = total % 2 === 1 ? lastStep.eval.wp_after : 100 - lastStep.eval.wp_after;
        assert.equal(sEnd.isWinProb, true, `${rel} 未完国象末步应保留 wp_after 胜率口径`);
        assert.ok(Math.abs(sEnd.firstPct - expectedWhiteWp) < 0.002,
          `${rel} end: got ${sEnd.firstPct}, expected ${expectedWhiteWp}`);
      }
    }
  }

  assert.equal(chessGames, 128);
  assert.equal(xqGames, 88);
  assert.equal(xqWithAna, 87);
  assert.equal(noAnaGames, 1);
  assert.equal(finishedWithAna, 212);
  assert.equal(unfinishedWithAna, 3);
  t.diagnostic(`全仓 216 盘回归通过：国象 ${chessGames} 盘（${chessPlies} 半回合），中象 ${xqWithAna}/${xqGames} 盘带分析（${xqPlies} 半回合），完赛带分析 ${finishedWithAna} 盘，未完探索 ${unfinishedWithAna} 盘，无分析 ${noAnaGames} 盘`);
});
