// 录制脚本（viewer/record.mjs，docs/viewer.md「录屏：脚本出片」）。
// 前半不碰浏览器：命令行解析、秒数换帧数、服务只供给点名的文件、开工前的检查。
// 后半真出片：用自带样例、把停留时长调小，ffprobe 核对编码 H.264/High、yuv420p、30 帧恒定、1080×1440、+faststart，
// 时长 = 各格停留之和（误差 < 1 帧），换 gap 时长跟着变；默认带 AAC 音轨、时长与画面一致、每声起点落在棋子落地那一帧，
// --no-sound 出无声片。没有 playwright-core / 浏览器 / ffmpeg / ffprobe 时跳过。
import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { chmodSync, accessSync, constants, existsSync, mkdtempSync, openSync, readFileSync, readSync, closeSync, rmSync, symlinkSync, writeFileSync, mkdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { findExecutable } from '../lib/bins.mjs';
import { decodeText, parsePgn } from '../lib/pgn.js';
import { replay } from '../lib/replay.js';
import { stepSound } from '../lib/sound.js';
import { parseServeCli, resolveBrowser, resolveChromium, resolveFfmpeg, resolveFfprobe, serve } from '../serve.mjs';
import { assertMeasure, buildShotQuery, parseShotCli } from '../shot.mjs';
import * as rec from '../record.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const FIX = join(ROOT, 'viewer', 'test', 'fixtures');
const TMP = mkdtempSync(join(tmpdir(), 'viewer-rec-test-'));

test('秒数换帧数：按累计时刻取整，总数 = round(总秒数 × 30)', () => {
  assert.deepEqual(rec.toFrames([3, 2.5, 4]), [90, 75, 120]);
  const f = rec.toFrames(Array(10).fill(0.11));                 // 每格 3.3 帧
  assert.equal(f.reduce((a, b) => a + b, 0), 33);
  assert.ok(f.every((n) => n === 3 || n === 4));
  assert.deepEqual(rec.toFrames([0.01, 0.01, 1]), [0, 1, 30]);   // 太短的格可能分到 0 帧，但总数不丢
});

test('命令行：停留时长透传、默认无标题 / --title 加 / --no-title 兼容、--set、不合法的报中文错', () => {
  const o = rec.parseCli(['a.pgn', 'b.pgn', '-o', 'x.mp4', '--gap', '1.5', '--resulthold', '0', '--set', 'layout=compact']);
  assert.deepEqual(o.inputs, ['a.pgn', 'b.pgn']);
  assert.deepEqual(o.params, { gap: '1.5', resulthold: '0', layout: 'compact' });   // 默认不带 title，页面默认无标题
  assert.deepEqual(rec.parseCli(['a', '-o', 'x.mp4', '--title']).params, { title: '1' });
  assert.deepEqual(rec.parseCli(['a', '-o', 'x.mp4', '--no-title']).params, {});
  assert.equal(o.aspect, '3:4');
  assert.equal(o.scale, 2);
  assert.deepEqual(rec.parseCli(['-h']), { help: true });
  assert.throws(() => rec.parseCli(['a', '-o', 'x.mp4', '--gap', '-1']), /--gap/);
  assert.throws(() => rec.parseCli(['a', '-o', 'x.mp4', '--gap', '']), /--gap/);
  assert.throws(() => rec.parseCli(['a', '-o', 'x.mp4', '--set', 'files=/etc/passwd']), /files/);
  assert.throws(() => rec.parseCli(['a', '-o', 'x.mp4', '--bogus']));
  assert.deepEqual(rec.parseCli(['a', '-o', 'x.mp4', '--anim', '0']).params, { anim: '0' });
  assert.throws(() => rec.parseCli(['a', '-o', 'x.mp4', '--anim', 'x']), /--anim/);
  assert.deepEqual(rec.parseCli(['a', '-o', 'x.mp4', '--openhold', '0.5']).params, { openhold: '0.5' });
  assert.throws(() => rec.parseCli(['a', '-o', 'x.mp4', '--openhold', '-1']), /--openhold/);
  assert.throws(() => rec.parseCli(['a', '-o', 'x.mp4', '--scale', 'Infinity']), /--scale/);
  assert.equal(rec.parseCli(['a', '-o', 'x.mp4']).force, false);
  assert.equal(rec.parseCli(['a', '-o', 'x.mp4', '--force']).force, true);
  assert.equal(rec.parseCli(['a', '-o', 'x.mp4', '-f']).force, true);
});

test('serve CLI 与可执行文件查找：端口 0 保留、非法参数报错、裸命令名从 PATH 解析', () => {
  assert.deepEqual(parseServeCli([]), { help: false, port: 8765, host: '127.0.0.1' });
  assert.deepEqual(parseServeCli(['--port', '0', '--bind', '0.0.0.0']), { help: false, port: 0, host: '0.0.0.0' });
  assert.deepEqual(parseServeCli(['-h']), { help: true });
  assert.throws(() => parseServeCli(['--port', 'abc']), /--port/);
  assert.throws(() => parseServeCli(['--port', '70000']), /--port/);
  assert.throws(() => parseServeCli(['--unknown']), /unknown/i);
  assert.throws(() => parseServeCli(['extra']), /位置参数/);
  assert.throws(() => resolveFfmpeg('nonexistent-ffmpeg-cmd'), /nonexistent-ffmpeg-cmd/);
  assert.throws(() => resolveFfprobe(undefined, 'nonexistent-ffprobe-cmd'), /nonexistent-ffprobe-cmd/);
  assert.throws(() => resolveChromium('nonexistent-browser-cmd', {}), /nonexistent-browser-cmd/);
  assert.throws(() => resolveBrowser('nonexistent-browser-cmd', {}), /nonexistent-browser-cmd/);
  // 首参 ffmpegPath 仅作同目录查找提示：自定义命名的 ffmpeg-4.4 不会被误当成 ffprobe，且 VIEWER_FFPROBE 优先
  const customDir = join(TMP, 'custom-ffmpeg-bin');
  mkdirSync(customDir, { recursive: true });
  const customFfmpeg = join(customDir, 'ffmpeg-4.4');
  writeFileSync(customFfmpeg, '#!/bin/sh\n');
  chmodSync(customFfmpeg, 0o755);
  assert.notEqual(resolveFfprobe(customFfmpeg), customFfmpeg);
  const oldFfprobeEnv = process.env.VIEWER_FFPROBE;
  const oldPath0 = process.env.PATH;
  try {
    process.env.PATH = `${customDir}${oldPath0 ? `:${oldPath0}` : ''}`;
    assert.equal(resolveFfmpeg('ffmpeg-4.4'), customFfmpeg);
    assert.equal(resolveFfprobe(undefined, 'ffmpeg-4.4'), customFfmpeg);
    assert.equal(resolveChromium('ffmpeg-4.4', {}), customFfmpeg);
    process.env.VIEWER_FFPROBE = 'ffmpeg-4.4';
    assert.equal(resolveFfprobe(customFfmpeg), customFfmpeg);
    process.env.VIEWER_FFPROBE = 'nonexistent-ffprobe-env';
    assert.throws(() => resolveFfprobe(customFfmpeg), /nonexistent-ffprobe-env/);
  } finally {
    process.env.PATH = oldPath0;
    if (oldFfprobeEnv === undefined) delete process.env.VIEWER_FFPROBE;
    else process.env.VIEWER_FFPROBE = oldFfprobeEnv;
  }
  // Windows 扩展名补全：在 PATH 中只认 .exe（不认需 shell 的 .cmd / .bat）
  const fakeBinDir = join(TMP, 'win-bin');
  mkdirSync(fakeBinDir, { recursive: true });
  const fakeExe = join(fakeBinDir, 'my-tool.exe');
  const fakeCmd = join(fakeBinDir, 'my-cmd.cmd');
  writeFileSync(fakeExe, '#!/bin/sh\n');
  writeFileSync(fakeCmd, '@echo off\r\n');
  chmodSync(fakeExe, 0o755);
  chmodSync(fakeCmd, 0o755);
  const oldPath = process.env.PATH;
  try {
    process.env.PATH = fakeBinDir;
    assert.equal(findExecutable('my-tool', [], 'win32'), fakeExe);
    assert.equal(findExecutable('my-cmd', [], 'win32'), null);
    assert.equal(findExecutable('my-tool', [], 'linux'), null);
  } finally {
    process.env.PATH = oldPath;
  }
});

test('shot.mjs CLI：--help 不创建目录、非法参数报错', () => {
  assert.deepEqual(parseShotCli(['--help']), { help: true });
  assert.deepEqual(parseShotCli(['-h']), { help: true });
  assert.deepEqual(parseShotCli(['/tmp/out', '--measure', '--size', '720x960', 'a=ply=0']), {
    out: '/tmp/out', runs: null, measure: true, size: [720, 960], shots: [['a', 'ply=0']],
  });
  assert.throws(() => parseShotCli([]), /缺少/);
  assert.throws(() => parseShotCli(['--unknown']), /第一个参数/);
  assert.throws(() => parseShotCli(['/tmp/out']), /至少给出/);
  assert.throws(() => parseShotCli(['/tmp/out', 'bad-entry']), /名字>=<网址参数/);
  assert.throws(() => parseShotCli(['/tmp/out', '--size', 'bad', 'a=b']), /--size/);
  const helpCwd = join(TMP, 'shot-help-cwd');
  mkdirSync(helpCwd, { recursive: true });
  const out = execFileSync(process.execPath, [join(ROOT, 'viewer', 'shot.mjs'), '--help'], { cwd: helpCwd, encoding: 'utf8' });
  assert.match(out, /用法：node viewer\/shot\.mjs/);
  assert.equal(existsSync(join(helpCwd, '--help')), false);
});

test('命令行：默认有声、--no-sound 关掉；--vol 是正的倍数', () => {
  const o = rec.parseCli(['a', '-o', 'x.mp4']);
  assert.equal(o.sound, true);
  assert.equal(o.vol, 1);
  assert.deepEqual(o.params, {});                                   // 声音选项不透传给页面
  assert.equal(rec.parseCli(['a', '-o', 'x.mp4', '--no-sound']).sound, false);
  assert.equal(rec.parseCli(['a', '-o', 'x.mp4', '--vol', '0.5']).vol, 0.5);
  for (const v of ['0', '-1', 'x', '']) assert.throws(() => rec.parseCli(['a', '-o', 'x.mp4', `--vol=${v}`]), /--vol/, v);
});

test('声音时刻：和画面同一套累计帧数——响在动画帧之后那张静止画面的开头', () => {
  // 开局 1.8 秒；第 1 步 9 张动画帧（各 1/30）+ 静止 1.5；第 2 步没动画、停 1；结果格停 4
  const sec = [1.8, ...Array(9).fill(1 / 30), 1.5, 1, 4];
  const t = rec.cueTimes(sec, [[10, 'move'], [11, 'capture'], [12, 'end'], [13, 'end']]);
  assert.deepEqual(t.map((c) => c.sound), ['move', 'capture', 'end', 'end']);
  for (const [got, want] of [[t[0].t, 2.1], [t[1].t, 3.6], [t[2].t, 4.6], [t[3].t, 8.6]]) assert.ok(Math.abs(got - want) < 1e-9, `${got} ≠ ${want}`);
  // 秒数不是整帧时，时刻跟着帧数取整走（第 2 张从第 round(0.25×30)=8 帧起）
  assert.equal(rec.cueTimes([0.25, 1], [[1, 'move']])[0].t, 8 / 30);
});

test('混音：按时刻叠进全长音轨、乘增益，超出片尾截掉、叠爆削到 ±1', () => {
  const pcm = { move: new Float32Array([0.5, 0.5]), capture: new Float32Array([1, 1, 1]), end: new Float32Array([0.9]) };
  const out = rec.mixTrack([{ t: 0, sound: 'move' }, { t: 2 / rec.RATE, sound: 'capture' }], 4 / rec.RATE, pcm, 1);
  assert.equal(out.length, 4);
  const km = 10 ** (1.7 / 20), kc = 10 ** (-7.9 / 20);
  assert.ok(Math.abs(out[0] - 0.5 * km) < 1e-6 && Math.abs(out[1] - 0.5 * km) < 1e-6);
  assert.ok(Math.abs(out[2] - kc) < 1e-6 && Math.abs(out[3] - kc) < 1e-6);   // 第三个样本超出片长，截掉
  const loud = rec.mixTrack([{ t: 0, sound: 'end' }, { t: 0, sound: 'end' }], 1 / rec.RATE, pcm, 2);
  assert.equal(loud[0], 1);
  assert.equal(rec.mixTrack([], 0.5, pcm).length, rec.RATE / 2);
});

test('开工前检查：缺棋谱、输出不是 mp4、画幅不认识、ffmpeg 不在都直接报错', async () => {
  const pgn = join(FIX, 'xq-sample.pgn');
  const base = { inputs: [pgn], out: join(TMP, 'x.mp4'), params: {}, ffmpeg: '/bin/sh' };
  const bad = async (o, re) => assert.rejects(rec.record({ ...base, ...o }, () => {}), (e) => e instanceof rec.RecordError && re.test(e.message));
  await bad({ inputs: [join(TMP, 'nope.pgn')] }, /棋谱不存在/);
  await bad({ inputs: [TMP] }, /game\.pgn/);
  const junk = join(TMP, `junk-${Math.random().toString(36).slice(2)}.pgn`);
  writeFileSync(junk, '# 这不是棋谱\nhello world\n');
  await bad({ inputs: [pgn, junk] }, /没读到任何一盘有着法的棋.*junk-/);
  await bad({ out: join(TMP, 'x.mov') }, /\.mp4/);
  await bad({ out: join(TMP, 'no-dir', 'x.mp4') }, /输出目录不存在/);
  await bad({ aspect: '1:1' }, /画幅/);
  await bad({ ffmpeg: join(TMP, 'no-ffmpeg') }, /ffmpeg/);
  await bad({ ffmpeg: 'nonexistent-ffmpeg-cmd' }, /ffmpeg/);
  await bad({ chromium: 'nonexistent-browser-cmd' }, /浏览器/);
  const existingMp4 = join(TMP, `exist-${Math.random().toString(36).slice(2)}.mp4`);
  writeFileSync(existingMp4, 'old');
  await bad({ out: existingMp4 }, /输出文件已存在/);
});

test('服务：精确映射的文件照给，同目录别的文件和站点根都 404', async () => {
  const dir = join(TMP, `srv-${process.pid}-${Math.random().toString(36).slice(2)}`);
  mkdirSync(join(dir, 'www'), { recursive: true });
  writeFileSync(join(dir, 'a.pgn'), 'A');
  writeFileSync(join(dir, 'b.pgn'), 'B');
  const s = await serve(join(dir, 'www'), { '/viewer/': join(ROOT, 'viewer') }, { '/rec/1.pgn': join(dir, 'a.pgn') });
  try {
    const get = async (p) => { const r = await fetch(`http://127.0.0.1:${s.port}${p}`); return [r.status, r.ok ? await r.text() : null]; };
    assert.deepEqual(await get('/rec/1.pgn'), [200, 'A']);
    for (const p of ['/rec/2.pgn', '/rec/b.pgn', '/b.pgn', '/', '/AGENTS.md', '/rec/../b.pgn', '/viewer/../AGENTS.md']) {
      assert.equal((await get(p))[0], 404, p);
    }
    assert.equal((await get('/viewer/index.html'))[0], 200);
  } finally { await s.close(); }
});

test('record CLI 新增参数：--pieces / --no-eval / --no-intro 解析与非法值拦截（已移除 --theme 与 3d）', () => {
  assert.deepEqual(rec.parseCli(['a', '-o', 'x.mp4', '--pieces', 'modern']).params, {});
  assert.deepEqual(rec.parseCli(['a', '-o', 'x.mp4', '--pieces', 'sculpted', '--no-eval', '--no-intro']).params, {
    pieces: 'sculpted', eval: '0', intro: '0',
  });
  assert.throws(() => rec.parseCli(['a', '-o', 'x.mp4', '--theme', 'classic']));
  assert.throws(() => rec.parseCli(['a', '-o', 'x.mp4', '--pieces', '3d']), /--pieces/);
  assert.throws(() => rec.parseCli(['a', '-o', 'x.mp4', '--pieces', 'wooden']), /--pieces/);
  assert.throws(() => rec.parseCli(['a', '-o', 'x.mp4', '--pieces', '']), /--pieces/);
});

test('buildRecFiles 白名单与安全预检：/rec/<i>/game.pgn + 内存快照 analysis.jsonl，拒绝软链、防 TOCTOU 与脏目录误挂', async () => {
  const realRun = join(ROOT, 'runs', 'g7-c-opus-astra-1');
  const dir = join(TMP, `rec-wl-${process.pid}-${Math.random().toString(36).slice(2)}`);
  const validDir = join(dir, 'valid');
  const renamedDir = join(dir, 'renamed');
  const mismatchDir = join(dir, 'mismatch');
  const corruptDir = join(dir, 'corrupt');
  const multiDir = join(dir, 'multi');
  const symlinkDir = join(dir, 'symlink');
  const www = join(dir, 'www');
  for (const d of [validDir, renamedDir, mismatchDir, corruptDir, multiDir, symlinkDir, www]) mkdirSync(d, { recursive: true });

  const pgn1 = readFileSync(join(realRun, 'game.pgn'));
  const ana1 = readFileSync(join(realRun, 'analysis.jsonl'));
  const otherPgn = readFileSync(join(FIX, 'chess-sample.pgn'));

  // 1. 合法目录：game.pgn + 匹配的 analysis.jsonl + 同目录无关秘密文件
  writeFileSync(join(validDir, 'game.pgn'), pgn1);
  writeFileSync(join(validDir, 'analysis.jsonl'), ana1);
  writeFileSync(join(validDir, 'secret.txt'), 'DO-NOT-EXPOSE');

  // 2. 非 game.pgn 文件名：同目录有 analysis.jsonl 也不得挂载
  writeFileSync(join(renamedDir, 'match.pgn'), pgn1);
  writeFileSync(join(renamedDir, 'analysis.jsonl'), ana1);

  // 3. 脏目录：game.pgn 与 analysis.jsonl 不匹配 → 预检拦截不挂载
  writeFileSync(join(mismatchDir, 'game.pgn'), otherPgn);
  writeFileSync(join(mismatchDir, 'analysis.jsonl'), ana1);

  // 4. 损坏的 analysis.jsonl → 预检拦截不挂载
  writeFileSync(join(corruptDir, 'game.pgn'), pgn1);
  writeFileSync(join(corruptDir, 'analysis.jsonl'), '{broken json\n');

  // 5. 多盘合并的 game.pgn → 防歧义不挂载 analysis.jsonl
  writeFileSync(join(multiDir, 'game.pgn'), Buffer.concat([pgn1, Buffer.from('\n\n'), pgn1]));
  writeFileSync(join(multiDir, 'analysis.jsonl'), ana1);

  // 6. 符号链接 analysis.jsonl → 即便目标匹配也一律拒绝不挂载
  writeFileSync(join(symlinkDir, 'game.pgn'), pgn1);
  symlinkSync(join(validDir, 'analysis.jsonl'), join(symlinkDir, 'analysis.jsonl'));

  const built = rec.buildRecFiles([
    join(validDir, 'game.pgn'),
    join(renamedDir, 'match.pgn'),
    join(mismatchDir, 'game.pgn'),
    join(corruptDir, 'game.pgn'),
    join(multiDir, 'game.pgn'),
    join(symlinkDir, 'game.pgn'),
  ]);

  assert.deepEqual(built.pgnUrls, [
    '/rec/1/game.pgn',
    '/rec/2/game.pgn',
    '/rec/3/game.pgn',
    '/rec/4/game.pgn',
    '/rec/5/game.pgn',
    '/rec/6/game.pgn',
  ]);
  assert.equal(built.files['/rec/1/game.pgn'], join(validDir, 'game.pgn'));
  assert.ok(Buffer.isBuffer(built.files['/rec/1/analysis.jsonl']?.buf));
  assert.equal(built.files['/rec/1/analysis.jsonl'].buf.equals(ana1), true);
  assert.equal('/rec/2/analysis.jsonl' in built.files, false);
  assert.equal('/rec/3/analysis.jsonl' in built.files, false);
  assert.equal('/rec/4/analysis.jsonl' in built.files, false);
  assert.equal('/rec/5/analysis.jsonl' in built.files, false);
  assert.equal('/rec/6/analysis.jsonl' in built.files, false);

  // TOCTOU 防护：预检后篡改磁盘文件，HTTP 仍供应预检通过的内存快照
  writeFileSync(join(validDir, 'analysis.jsonl'), 'TAMPERED-AFTER-PREFLIGHT\n');

  // 通过 serve 实测：只开放白名单路径，同目录其他文件与软链一律 404
  const s = await serve(www, { '/viewer/': join(ROOT, 'viewer') }, built.files);
  try {
    const status = async (p) => (await fetch(`http://127.0.0.1:${s.port}${p}`)).status;
    assert.equal(await status('/rec/1/game.pgn'), 200);
    const anaRes = await fetch(`http://127.0.0.1:${s.port}/rec/1/analysis.jsonl`);
    assert.equal(anaRes.status, 200);
    assert.equal(Buffer.from(await anaRes.arrayBuffer()).equals(ana1), true);
    assert.equal(await status('/rec/2/game.pgn'), 200);
    assert.equal(await status('/rec/2/analysis.jsonl'), 404);
    assert.equal(await status('/rec/3/analysis.jsonl'), 404);
    assert.equal(await status('/rec/6/analysis.jsonl'), 404);
    assert.equal(await status('/rec/1/secret.txt'), 404);
    assert.equal(await status('/secret.txt'), 404);
    assert.equal(await status('/'), 404);
  } finally {
    await s.close();
  }
});

test('shot.mjs 新增参数与 --measure 自动布局断言门禁', () => {
  const parsed = parseShotCli(['/tmp/out', '--pieces', 'sculpted', '--no-eval', '--intro', '--measure', 'a=ply=0']);
  assert.equal(parsed.pieces, 'sculpted');
  assert.equal(parsed.noEval, true);
  assert.equal(parsed.intro, true);
  assert.equal(parsed.measure, true);
  assert.equal(parseShotCli(['/tmp/out', '--pieces', 'modern', 'a=ply=0']).pieces, 'modern');
  assert.throws(() => parseShotCli(['/tmp/out', '--theme', 'classic', 'a=ply=0']), /不认识的选项/);
  assert.throws(() => parseShotCli(['/tmp/out', '--pieces', '3d', 'a=ply=0']), /--pieces/);
  assert.throws(() => parseShotCli(['/tmp/out', '--pieces', 'invalid', 'a=ply=0']), /--pieces/);

  assert.equal(buildShotQuery('files=/runs/x/game.pgn&ply=0', { pieces: 'sculpted', noEval: true, intro: true }),
    'layout=compact&pieces=sculpted&eval=0&intro=1&files=/runs/x/game.pgn&ply=0');
  // 网址参数中已显式指定的不重复追加
  assert.equal(buildShotQuery('layout=wide&pieces=modern&eval=1&intro=0', { pieces: 'sculpted', noEval: true, intro: true }),
    'layout=wide&pieces=modern&eval=1&intro=0');

  // 合法 broadcast 国象（4 + 12 + 4 + 516 + 4 = 540，纵高 24 + 76 + 544 + 76 = 720）
  const goodBroadcast = {
    viewport: [540, 720],
    compact: true,
    theme: 'broadcast',
    kind: 'chess',
    vertical: { mode: 'board', strip: 24, barTop: 76, boardArea: 544, barBottom: 76, total: 720 },
    horizontal: {
      viewportWidth: 540,
      evalSlot: { left: 4, width: 12, top: 114, height: 516 },
      evalBarVisible: true,
      evalBar: { left: 4, width: 12, top: 114, height: 516 },
      board: { left: 20, width: 516, top: 114, height: 516 },
      gap: 4,
      overflowX: false,
      overflowY: false,
    },
    boardGeometry: {
      boardWidth: 516,
      boardHeight: 516,
      boardAspect: 1,
      squareCount: 64,
      squareWidth: 64,
      squareHeight: 64,
      squareAspect: 1,
      phone390SquareWidth: (64 / 540) * 390,
    },
    overflow: { x: false, y: false },
  };
  assert.equal(assertMeasure(goodBroadcast).ok, true);
  // eval=0 / 缺分析隐藏条体但槽位与棋盘尺寸保持不变 → 通过
  assert.equal(assertMeasure({
    ...goodBroadcast,
    horizontal: { ...goodBroadcast.horizontal, evalBarVisible: false, evalBar: null },
  }).ok, true);

  // 纵向总高偏差报错
  assert.equal(assertMeasure({ ...goodBroadcast, vertical: { ...goodBroadcast.vertical, total: 722 } }).ok, false);
  // 棋盘宽超出 516±1 报错
  assert.equal(assertMeasure({
    ...goodBroadcast,
    horizontal: { ...goodBroadcast.horizontal, board: { left: 20, width: 510, top: 114, height: 510 } },
    boardGeometry: { ...goodBroadcast.boardGeometry, boardWidth: 510 },
  }).ok, false);
  // 单格变形报错
  assert.equal(assertMeasure({ ...goodBroadcast, boardGeometry: { ...goodBroadcast.boardGeometry, squareAspect: 1.02 } }).ok, false);
  // 390px 等效单格 < 46px 报错
  assert.equal(assertMeasure({ ...goodBroadcast, boardGeometry: { ...goodBroadcast.boardGeometry, phone390SquareWidth: 45.2 } }).ok, false);
  // Eval Bar 与棋盘重叠报错
  assert.equal(assertMeasure({
    ...goodBroadcast,
    horizontal: {
      ...goodBroadcast.horizontal,
      evalSlot: { left: 10, width: 12, top: 114, height: 516 },
      evalBar: { left: 10, width: 12, top: 114, height: 516 },
    },
  }).ok, false);

  // Astra 冷审 3 个关键负例：
  // 负例 1：Eval Bar 缩成 1×200px，棋盘仍为 516×516px → 必拦
  assert.equal(assertMeasure({
    ...goodBroadcast,
    horizontal: {
      ...goodBroadcast.horizontal,
      evalSlot: { left: 4, width: 1, top: 114, height: 200 },
      evalBar: { left: 4, width: 1, top: 114, height: 200 },
    },
  }).ok, false);
  // 负例 2：棋盘完全缺失（kind/boardGeometry 均为 null）→ 必拦
  assert.equal(assertMeasure({
    ...goodBroadcast,
    kind: null,
    horizontal: null,
    boardGeometry: null,
  }).ok, false);
  // 负例 3：eval=0 隐藏后棋盘缩至 420px → 必拦
  assert.equal(assertMeasure({
    ...goodBroadcast,
    horizontal: {
      ...goodBroadcast.horizontal,
      evalBarVisible: false,
      evalBar: null,
      board: { left: 20, width: 420, top: 162, height: 420 },
    },
    boardGeometry: {
      ...goodBroadcast.boardGeometry,
      boardWidth: 420,
      boardHeight: 420,
      squareWidth: 52,
      squareHeight: 52,
      phone390SquareWidth: (52 / 540) * 390,
    },
  }).ok, false);
  // 缺真实棋格 rect[data-square] → 必拦
  assert.equal(assertMeasure({
    ...goodBroadcast,
    boardGeometry: { ...goodBroadcast.boardGeometry, squareCount: 0, squareWidth: null, squareHeight: null, squareAspect: null, phone390SquareWidth: null },
  }).ok, false);
  // #summary 内部纵向裁切 → 必拦
  assert.equal(assertMeasure({
    viewport: [540, 720],
    compact: true,
    theme: 'broadcast',
    kind: null,
    vertical: { mode: 'summary', strip: 0, summary: 720, scrollHeight: 820, clientHeight: 720, total: 720 },
    horizontal: null,
    boardGeometry: null,
    overflow: { x: false, y: false },
  }).ok, false);

  // 合法 broadcast 中象（19 + 12 + 8 + 482 + 19 = 540，纵高 24 + 62 + 572 + 62 = 720）
  const goodBroadcastXq = {
    viewport: [540, 720],
    compact: true,
    theme: 'broadcast',
    kind: 'xiangqi',
    vertical: { mode: 'board', strip: 24, barTop: 62, boardArea: 572, barBottom: 62, total: 720 },
    horizontal: {
      viewportWidth: 540,
      evalSlot: { left: 19, width: 12, top: 93, height: 558 },
      evalBarVisible: true,
      evalBar: { left: 19, width: 12, top: 93, height: 558 },
      board: { left: 39, width: 482.02, top: 86, height: 572 },
      gap: 8,
      overflowX: false,
      overflowY: false,
    },
    boardGeometry: {
      boardWidth: 482.02,
      boardHeight: 572,
      boardAspect: 9 / 10.68,
      viewBoxAspect: 9 / 10.68,
    },
    overflow: { x: false, y: false },
  };
  assert.equal(assertMeasure(goodBroadcastXq).ok, true);
  // 中象棋盘缩盘（460px）→ 必拦
  assert.equal(assertMeasure({
    ...goodBroadcastXq,
    horizontal: { ...goodBroadcastXq.horizontal, board: { left: 39, width: 460, top: 86, height: 572 } },
    boardGeometry: { ...goodBroadcastXq.boardGeometry, boardWidth: 460 },
  }).ok, false);
  // 中象 Eval Bar 与棋盘重叠 → 必拦
  assert.equal(assertMeasure({
    ...goodBroadcastXq,
    horizontal: { ...goodBroadcastXq.horizontal, evalSlot: { left: 30, width: 12, top: 93, height: 558 } },
  }).ok, false);

  // 非 compact 模式不套用 720px 窄版契约
  assert.equal(assertMeasure({ ...goodBroadcast, compact: false, vertical: { mode: 'board', total: 900 } }).ok, true);
});

// ---------------------------------------------------------------- 真出片
const FFMPEG = resolveFfmpeg();
const FFPROBE = resolveFfprobe(FFMPEG);
let HAS_PW = false;
let pw = null;
try {
  pw = await import('playwright-core');
  HAS_PW = true;
} catch {}
let skip = HAS_PW ? false : '没有 playwright-core（cd viewer && npm ci）';
if (!skip) {
  try { accessSync(FFMPEG, constants.X_OK); accessSync(FFPROBE, constants.X_OK); } catch { skip = `没有 ffmpeg / ffprobe（${FFMPEG}）`; }
}
if (!skip) {
  try { await (await pw.chromium.launch({ executablePath: resolveChromium(undefined, pw) })).close(); }
  catch (e) { skip = `起不来浏览器：${e.message.split('\n')[0]}`; }
}

const plies = (file) => parsePgn(decodeText(readFileSync(join(FIX, file)))).map((g) => replay(g).steps.length);

function probe(file) {
  const j = JSON.parse(execFileSync(FFPROBE, ['-v', 'error', '-select_streams', 'v:0', '-count_frames', '-show_entries',
    'stream=codec_name,profile,pix_fmt,width,height,r_frame_rate,avg_frame_rate,nb_read_frames,color_range,color_space:format=duration',
    '-of', 'json', file]));
  const pts = execFileSync(FFPROBE, ['-v', 'error', '-select_streams', 'v:0', '-show_entries', 'frame=pts_time', '-of', 'csv=p=0', file])
    .toString().trim().split('\n').map((l) => parseFloat(l));   // 首行可能带多余的逗号
  return { ...j.streams[0], duration: Number(j.format.duration), pts };
}

// moov 在 mdat 前面（+faststart）。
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

async function make(name, files, params, extra = {}) {
  const out = join(TMP, `${name}-${Math.random().toString(36).slice(2)}.mp4`);
  const r = await rec.record({ inputs: files.map((f) => join(FIX, f)), out, params, ffmpeg: FFMPEG, ...extra }, () => {});
  return { r, p: probe(out), out };
}

function checkSpec(p, out, seconds) {
  assert.equal(p.codec_name, 'h264');
  assert.equal(p.profile, 'High');
  assert.equal(p.pix_fmt, 'yuv420p');
  assert.equal(p.color_range, 'tv');
  assert.equal(p.color_space, 'bt709');
  assert.deepEqual([p.width, p.height], [1080, 1440]);
  assert.equal(p.r_frame_rate, '30/1');
  assert.equal(p.avg_frame_rate, '30/1');
  assert.ok(Math.abs(p.duration - seconds) < 1 / 30, `时长 ${p.duration}，应为 ${seconds}`);
  assert.equal(Number(p.nb_read_frames), Math.round(seconds * 30));
  for (let i = 1; i < p.pts.length; i++) assert.ok(Math.abs(p.pts[i] - p.pts[i - 1] - 1 / 30) < 1e-4, `第 ${i} 帧间隔不是 1/30`);
  assert.ok(moovFirst(out), '没有 +faststart');
}

const H = { title: '1', titlehold: '0.2', resulthold: '0.3' };   // 这几条带标题画面出片

test('出片：两种棋 3:4、编码与时长对，换 gap 时长跟着变', { skip }, async () => {
  const [nx] = plies('xq-sample.pgn');
  const [nc] = plies('chess-sample.pgn');
  const a = await make('xq-a', ['xq-sample.pgn'], { ...H, gap: '0.1' });
  checkSpec(a.p, a.out, 0.2 + nx * 0.1 + 0.3);
  assert.deepEqual(a.r.cells.map((c) => c.kind), ['title', ...Array(nx).fill('move'), 'result', 'end']);
  const b = await make('xq-b', ['xq-sample.pgn'], { ...H, gap: '0.2' });
  checkSpec(b.p, b.out, 0.2 + nx * 0.2 + 0.3);
  assert.ok(Math.abs(b.p.duration - a.p.duration - nx * 0.1) < 1 / 30);
  const c = await make('chess', ['chess-sample.pgn'], { ...H, intro: '0', gap: '0.1' });
  checkSpec(c.p, c.out, 0.2 + nc * 0.1 + 0.3);
});

test('出片：两个文件连播、不要标题，末尾总比分停 summaryhold', { skip }, async () => {
  const counts = ['chess-sample.pgn', 'xq-sample.pgn'].flatMap(plies);
  const m = await make('match', ['chess-sample.pgn', 'xq-sample.pgn'], { intro: '0', gap: '0.05', resulthold: '0.2', summaryhold: '0.5' });
  // 默认无标题：每盘开局一格 move（停 gap）+ N 步 + result；最后一格总比分。
  const want = counts.reduce((s, n) => s + (n + 1) * 0.05 + 0.2, 0) + 0.5;
  checkSpec(m.p, m.out, want);
  assert.equal(m.r.cells.at(-1).kind, 'end');
  assert.equal(m.r.cells.at(-1).hold, 0.5);
  // --openhold：每盘开局局面那格改停 0.3，别的格不变——两盘共长 2 × (0.3 − 0.05) 秒
  const o = await make('match-open', ['chess-sample.pgn', 'xq-sample.pgn'], { intro: '0', gap: '0.05', resulthold: '0.2', summaryhold: '0.5', openhold: '0.3' });
  checkSpec(o.p, o.out, want + 2 * (0.3 - 0.05));
  assert.equal(o.r.cells.filter((c) => c.kind === 'move' && c.anim === 0 && c.hold === 0.3).length, 2);
});

test('出片：走子动画算在 gap 之内——时长不变，每步多出 round(anim×30) 张动画帧', { skip }, async () => {
  const [n] = plies('anim-special.pgn');
  const a = await make('anim', ['anim-special.pgn'], { ...H, intro: '0', gap: '0.5', anim: '0.3' });
  checkSpec(a.p, a.out, 0.2 + n * 0.5);                      // 这盘没结果：title + n 步，没有 result 格
  assert.ok(a.r.cells.filter((c) => c.kind === 'move').every((c) => c.anim === 0.3 && Math.abs(c.hold - 0.2) < 1e-9));
  assert.equal(a.r.shots, 1 + n * (9 + 1));                  // 标题 1 张；每步 9 张动画帧 + 1 张静止
  const b = await make('anim0', ['anim-special.pgn'], { ...H, intro: '0', gap: '0.5', anim: '0' });
  checkSpec(b.p, b.out, 0.2 + n * 0.5);
  assert.equal(b.r.shots, 1 + n);
});

// 音轨：codec、采样率、声道、时长；没有音轨时返回 null。
function probeAudio(file) {
  const j = JSON.parse(execFileSync(FFPROBE, ['-v', 'error', '-select_streams', 'a', '-show_entries',
    'stream=codec_name,sample_rate,channels,duration', '-of', 'json', file]));
  return j.streams[0] || null;
}

// 解码音轨，找每声的起点（幅度超过 −40 dBFS、且之前静了 50 ms 以上）。
function onsets(file) {
  const raw = execFileSync(FFMPEG, ['-v', 'error', '-i', file, '-vn', '-ac', '1', '-ar', '48000', '-f', 'f32le', '-'], { maxBuffer: 1 << 28 });
  const x = new Float32Array(raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.length));
  const out = [];
  let last = -Infinity;
  for (let i = 0; i < x.length; i++) {
    if (Math.abs(x[i]) > 0.01) { if (i - last > 2400) out.push(i / 48000); last = i; }
  }
  return out;
}

test('出片：默认带音轨——AAC 48k 单声道、时长同画面；每声起点对上棋子落地那一帧；--no-sound 没有音轨', { skip }, async () => {
  const [rep] = parsePgn(decodeText(readFileSync(join(FIX, 'xq-sample.pgn')))).map((g) => replay(g));
  const n = rep.steps.length;
  const a = await make('snd', ['xq-sample.pgn'], { gap: '0.5', anim: '0.3', resulthold: '0.8' });
  const seconds = 0.5 + n * 0.5 + 0.8;
  checkSpec(a.p, a.out, seconds);
  const au = probeAudio(a.out);
  assert.deepEqual([au.codec_name, au.sample_rate, au.channels], ['aac', '48000', 1]);
  assert.ok(Math.abs(Number(au.duration) - seconds) < 1 / 30, `音轨时长 ${au.duration}，应为 ${seconds}`);
  // 哪几声：每步 capture / move，最后终局
  assert.deepEqual(a.r.sounds.map((c) => c.sound), [...rep.steps.map(stepSound), 'end']);
  // 什么时候：第 k 步落地在 0.5（开局格）+ (k − 1) × 0.5 + 0.3；终局在 0.5 + n × 0.5
  const want = [...rep.steps.map((_, k) => 0.5 + k * 0.5 + 0.3), 0.5 + n * 0.5];
  a.r.sounds.forEach((c, i) => assert.ok(Math.abs(c.t - want[i]) < 1e-9, `第 ${i + 1} 声在 ${c.t}，应为 ${want[i]}`));
  // 成片里真的在那儿：解码出的起点比该响的时刻晚一点点，是素材开头自带的静音——落子 / 吃子约 8–11 ms，
  // 终局声（一串碰撞声）约 30–40 ms，都不到一帧多
  const on = onsets(a.out);
  assert.equal(on.length, want.length);
  on.forEach((t, i) => {
    const late = i < n ? 0.015 : 0.045;
    assert.ok(t - want[i] >= -0.002 && t - want[i] < late, `第 ${i + 1} 声起点 ${t}，应在 ${want[i]}`);
  });
  const b = await make('mute', ['xq-sample.pgn'], { gap: '0.5', anim: '0.3', resulthold: '0.8' }, { sound: false });
  checkSpec(b.p, b.out, seconds);
  assert.equal(probeAudio(b.out), null);
  assert.deepEqual(b.r.sounds, []);
});

// 放在文件末尾：顶层 await 之后才登记的测试，要在它们之后收临时目录。
after(() => rmSync(TMP, { recursive: true, force: true }));
