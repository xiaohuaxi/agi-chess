"""离线整盘测试：runner.py 的对局循环 + cli.py 的入口，走 random / engine 棋手，绝不调 claude。

用 tempfile.mkdtemp() 建独立目录跑，跑完删掉；不碰仓库里的 runs/。
"""
import contextlib
import io
import os
import shutil
import tempfile
import unittest
from unittest import mock

from agi_chess import chess_ as C, claude_cli, cli, codex_cli, quiz, records, runner
from agi_chess import xiangqi as X
from agi_chess.claude_cli import Paused
from agi_chess.engine import find_engine_binary

FSF_MISSING = find_engine_binary('fairy-stockfish', 'FAIRY_STOCKFISH') is None


def run_quiet(argv):
    """跑 cli.main，把它往 stdout 打的棋谱、进度都吞掉，只要返回码。"""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = cli.main(argv)
    return rc


class WholeGameOffline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='agi-chess-test-')
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_legacy_direct_refusal_stops_without_forfeit(self):
        blocked = {'result': '[reasoning_extraction]', 'stop_reason': 'refusal', 'is_error': True}
        with mock.patch.object(cli.chat.shutil, 'which', return_value='/fake/claude'), \
                mock.patch.object(claude_cli, 'call', return_value=(blocked, 0.1)) as call:
            rc = run_quiet(['play', '--game', 'chess', '--tag', 'ref', '--out', self.tmp,
                            '--protocol', 'legacy', '--black', 'random', '--max-plies', '1'])
        self.assertEqual(rc, 3)
        call.assert_called_once()
        recs = records.read(os.path.join(self.tmp, 'ref', 'game.jsonl'))
        self.assertEqual(recs[-1]['type'], 'refusal')
        self.assertFalse(any(r['type'] in ('move', 'forfeit', 'end') for r in recs))
        with mock.patch.object(claude_cli, 'call') as call:
            self.assertEqual(run_quiet(['resume', os.path.join(self.tmp, 'ref')]), 3)
        call.assert_not_called()

    def test_old_flag_record_locks_resume(self):
        for record in ({'type': 'flag', 'source': 'transcript'},
                       {'type': 'attempt', 'flagged': True}):
            self.assertIs(runner.refusal_record([record]), record)
        self.assertIsNone(runner.refusal_record([{'type': 'attempt', 'empty': True}]))

    def test_direct_tool_attempt_stops_and_locks_resume(self):
        for n, outcome in enumerate(({'result': '着法: e2e4', 'permission_denials': [{'tool_name': 'Read'}]},
                                      codex_cli.ToolUsed('事件流里出现 command_execution'))):
            options = {'side_effect': outcome} if isinstance(outcome, Exception) else {'return_value': (outcome, 0.1)}
            with mock.patch.object(cli.chat.shutil, 'which', return_value='/fake/claude'), \
                    mock.patch.object(claude_cli, 'call', **options) as call:
                rc = run_quiet(['play', '--game', 'chess', '--tag', 'direct-tool%d' % n, '--out', self.tmp,
                                '--protocol', 'legacy', '--black', 'random', '--max-plies', '1'])
            self.assertEqual(rc, 3)
            call.assert_called_once()
            path = os.path.join(self.tmp, 'direct-tool%d' % n)
            recs = records.read(os.path.join(path, 'game.jsonl'))
            self.assertIsNotNone(runner.tool_record(recs))
            self.assertFalse(any(r['type'] in ('move', 'forfeit', 'end', 'refusal') for r in recs))
            with mock.patch.object(claude_cli, 'call') as call:
                self.assertEqual(run_quiet(['resume', path]), 3)
            call.assert_not_called()

    @unittest.skipIf(FSF_MISSING, '本机没有 fairy-stockfish')
    def test_xiangqi_random_vs_engine(self):
        out = os.path.join(self.tmp, 'runs')
        rc = run_quiet(['play', '--game', 'xiangqi', '--tag', 'x1', '--out', out,
                        '--red', 'random', '--black', 'engine:fsf:nodes=1',
                        '--seed', '5', '--max-plies', '10'])
        self.assertEqual(rc, 0)
        run_dir = os.path.join(out, 'x1')
        recs = records.read(os.path.join(run_dir, 'game.jsonl'))
        self.assertEqual(recs[0]['type'], 'config')
        ends = [r for r in recs if r['type'] == 'end']
        self.assertEqual(len(ends), 1)
        self.assertGreater(len(ends[0]['moves']), 0)
        self.assertTrue(os.path.exists(os.path.join(run_dir, 'record.txt')))
        players = {r.get('player') for r in recs if r['type'] == 'attempt'}
        self.assertEqual(players, {'random', 'engine:fsf:nodes=1'})

    def test_chess_random_vs_random(self):
        out = os.path.join(self.tmp, 'runs')
        rc = run_quiet(['play', '--game', 'chess', '--tag', 'c1', '--out', out,
                        '--white', 'random', '--black', 'random',
                        '--seed', '7', '--max-plies', '10'])
        self.assertEqual(rc, 0)
        run_dir = os.path.join(out, 'c1')
        recs = records.read(os.path.join(run_dir, 'game.jsonl'))
        ends = [r for r in recs if r['type'] == 'end']
        self.assertEqual(len(ends), 1)
        self.assertTrue(os.path.exists(os.path.join(run_dir, 'record.txt')))
        self.assertTrue(os.path.exists(os.path.join(run_dir, 'game.pgn')))


class ResumeReproducesRandomSeed(unittest.TestCase):
    """随机走子按 (种子, 半回合号) 起随机数，和暂停/续跑无关：直接一口气下完，
    和"中途暂停再续跑"应该走出完全一样的着法序列。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='agi-chess-test-')
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _moves_of(self, run_dir):
        recs = records.read(os.path.join(run_dir, 'game.jsonl'))
        return [r['move'] for r in recs if r['type'] == 'move']

    def test_xiangqi_stop_and_resume_matches_direct_run(self):
        common = ['--game', 'xiangqi', '--red', 'random', '--black', 'random',
                 '--seed', '99', '--max-plies', '12']

        out_direct = os.path.join(self.tmp, 'direct')
        rc = run_quiet(['play', '--tag', 'x'] + common + ['--out', out_direct])
        self.assertEqual(rc, 0)
        direct_moves = self._moves_of(os.path.join(out_direct, 'x'))
        self.assertEqual(len(direct_moves), 12)

        out_resumed = os.path.join(self.tmp, 'resumed')
        rc1 = run_quiet(['play', '--tag', 'x'] + common + ['--out', out_resumed, '--stop-after', '5'])
        self.assertEqual(rc1, 3, '按 --stop-after 停下应该退出码 3')
        run_dir = os.path.join(out_resumed, 'x')
        mid_types = [r['type'] for r in records.read(os.path.join(run_dir, 'game.jsonl'))]
        self.assertIn('pause', mid_types)
        self.assertEqual(len(self._moves_of(run_dir)), 5)

        rc2 = run_quiet(['resume', run_dir])
        self.assertEqual(rc2, 0)
        resumed_moves = self._moves_of(run_dir)
        self.assertEqual(resumed_moves, direct_moves)

    def test_resume_on_finished_game_refuses(self):
        out = os.path.join(self.tmp, 'runs')
        run_quiet(['play', '--game', 'xiangqi', '--tag', 'x2', '--out', out,
                  '--red', 'random', '--black', 'random', '--seed', '1', '--max-plies', '4'])
        run_dir = os.path.join(out, 'x2')
        with self.assertRaises(SystemExit):
            cli.main(['resume', run_dir])


class RepeatedPositionDetectedAfterReload(unittest.TestCase):
    """手写一份 game.jsonl（config 行 + 几条 move 行），让局面在重放之后恰好第三次重复；
    runner.load() 把完整历史重建出来后，G.ending() 应该能判出和棋——这是"续跑后重复局面还能判"的核心保证：
    ending() 靠的是完整着法历史，和当时给模型看了多少 history 无关。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='agi-chess-test-')
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_xiangqi_repetition_survives_reload(self):
        run_dir = os.path.join(self.tmp, 'rep1')
        os.makedirs(run_dir)
        log = os.path.join(run_dir, 'game.jsonl')

        cfg = {'game': 'xiangqi', 'tag': 'rep1', 'players': {'w': 'random', 'b': 'random'},
               'sides': {'w': {'memory': 'stateless'}, 'b': {'memory': 'stateless'}},
               'seed': 1, 'retries': 3, 'max_plies': 200}
        records.write(log, {'type': 'config', 'cfg': cfg})

        # 双方各自的马来回跳（b0<->c2、b9<->c7），两步一循环，跳两轮后回到开局局面第三次
        moves = ['b0c2', 'b9c7', 'c2b0', 'c7b9'] * 2
        sides = ['w', 'b'] * 4
        st = X.start()
        for i, (mv, side) in enumerate(zip(moves, sides)):
            X.push(st, mv)
            stat = records.new_stat()
            stat['attempts'] = 1
            stat['side'] = side
            records.write(log, {'type': 'move', 'ply': i + 1, 'side': side, 'move': mv,
                                'text': st['record'][-1], 'check': X.in_check(st), 'note': None, 'stat': stat})

        ctx = runner.load(X, run_dir)
        self.assertIsNone(ctx['end'], '手写的记录里没写 end，load() 不该自己编一个出来')
        self.assertEqual(ctx['st']['moves'], moves)
        end = X.ending(ctx['st'])
        self.assertEqual(end, {'winner': None, 'reason': '同一局面出现三次，判和'})


class SessionCostIsCumulative(unittest.TestCase):
    """claude -p --resume 返回的 total_cost_usd 是整段会话的累计值：session 档每次调用的花费要按会话做差，
    续跑时从记录里接上一次的累计值；stateless 原样记。claude 调用打桩，不真调。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='agi-chess-test-')
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def make_ctx(self, mem):
        run_dir = os.path.join(self.tmp, 'run-' + mem)
        os.makedirs(run_dir)
        sc = dict(quiz.side_cfg(C, 'medium'), memory=mem)
        cfg = {'game': 'chess', 'players': {'w': 'claude:opus', 'b': 'random'}, 'sides': {'w': sc, 'b': dict(sc)},
               'retries': 3, 'max_plies': 200, 'seed': 1, 'system': {'w': 'sys', 'b': 'sys'},
               'claude_cwd': os.path.join(run_dir, 'cwd')}
        ctx = runner.new_ctx(C, cfg, run_dir)
        runner.log(ctx, {'type': 'config', 'cfg': cfg})
        return ctx

    @staticmethod
    def fake_call(totals, seen):
        """按顺序回放累计花费：(文本, 累计值)；用完抛 Paused。会话 id 取命令行里的那个，seen 记下每次的会话参数。"""
        it = iter(totals)

        def call(cmd, prompt, cwd, **k):
            try:
                text, total = next(it)
            except StopIteration:
                raise Paused('额度限制：test')
            flag = next((x for x in ('--session-id', '--resume') if x in cmd), None)
            seen.append(flag)
            sid = cmd[cmd.index(flag) + 1] if flag else 'x'
            return {'result': text, 'stop_reason': 'end_turn', 'total_cost_usd': total, 'session_id': sid,
                    'usage': {'input_tokens': 10, 'output_tokens': 20}}, 1.0
        return call

    def turn(self, ctx):
        st = ctx['st']
        moves = C.legal(st)
        with contextlib.redirect_stdout(io.StringIO()):
            return runner.model_turn(ctx, 'w', moves, C.banned(st, moves))

    def attempts(self, ctx):
        return [r for r in records.read(ctx['log']) if r['type'] == 'attempt']

    def test_session_deltas_and_resume(self):
        ctx = self.make_ctx('session')
        seen = []
        # 非法 0.01 → 空回复累计 0.03 → 撞额度暂停
        with mock.patch.object(claude_cli, 'call', self.fake_call([('着法: a1a1', 0.01), ('', 0.03)], seen)):
            with self.assertRaises(Paused):
                self.turn(ctx)
        runner.log(ctx, {'type': 'pause', 'ply': 0, 'why': 'test'})
        ctx2 = runner.load(C, ctx['dir'])
        sid = ctx['sessions']['w']
        self.assertEqual(ctx2['sessions']['w'], sid)
        self.assertAlmostEqual(ctx2['cost_total'][sid], 0.03)      # 续跑从记录里接上累计值
        self.assertAlmostEqual(ctx2['pending']['stat']['cost'], 0.03)
        with mock.patch.object(claude_cli, 'call', self.fake_call([('着法: e2e4', 0.06)], seen)):
            mv, stat, _ = self.turn(ctx2)
        self.assertEqual(mv, 'e2e4')
        self.assertEqual(seen, ['--session-id', '--resume', '--resume'])
        atts = self.attempts(ctx)
        self.assertTrue(atts[1]['empty'])
        for a, cost, total in zip(atts, (0.01, 0.02, 0.03), (0.01, 0.03, 0.06)):
            self.assertAlmostEqual(a['usage']['cost'], cost)
            self.assertAlmostEqual(a['usage']['cost_total'], total)
        self.assertAlmostEqual(stat['cost'], 0.06)

    def test_session_old_records_resume(self):
        """旧记录没有 cost_total、cost 就是累计值：pending 统计和续跑后的做差照样对。"""
        ctx = self.make_ctx('session')
        base = {'type': 'attempt', 'ply': 1, 'side': 'w', 'player': 'claude:opus', 'session': 's1', 'elapsed': 1.0}
        runner.log(ctx, dict(base, **{'try': 1, 'legal': False, 'move_text': 'a1a1', 'reason': 'x',
                                      'usage': {'cost': 0.02}}))
        runner.log(ctx, dict(base, **{'try': 2, 'legal': False, 'move_text': 'a1a1', 'reason': 'x',
                                      'usage': {'cost': 0.05}}))
        ctx2 = runner.load(C, ctx['dir'])
        self.assertAlmostEqual(ctx2['pending']['stat']['cost'], 0.05)
        with mock.patch.object(claude_cli, 'call', self.fake_call([('着法: e2e4', 0.09)], [])):
            mv, stat, _ = self.turn(ctx2)
        self.assertAlmostEqual(self.attempts(ctx)[-1]['usage']['cost'], 0.04)
        self.assertAlmostEqual(stat['cost'], 0.09)

    def test_stateless_unchanged(self):
        ctx = self.make_ctx('stateless')
        with mock.patch.object(claude_cli, 'call', self.fake_call([('着法: a1a1', 0.01), ('着法: e2e4', 0.01)], [])):
            mv, stat, _ = self.turn(ctx)
        self.assertEqual(mv, 'e2e4')
        for a in self.attempts(ctx):
            self.assertAlmostEqual(a['usage']['cost'], 0.01)
            self.assertNotIn('cost_total', a['usage'])
        self.assertAlmostEqual(stat['cost'], 0.02)

    def test_call_fail_logged_with_ply_and_timeout_passed(self):
        ctx = self.make_ctx('stateless')
        ctx['cfg']['timeout'] = 77
        seen = []

        def call(cmd, prompt, cwd, **k):
            seen.append(k['timeout'])
            k['on_fail']({'try': 1, 'timeout': True, 'rc': -1, 'elapsed': 77.0, 'stderr': 'timeout 77s', 'stdout': '',
                          'next_wait': 30})
            return {'result': '着法: e2e4', 'stop_reason': 'end_turn', 'usage': {}}, 1.0
        with mock.patch.object(claude_cli, 'call', call):
            mv, _, _ = self.turn(ctx)
        self.assertEqual((mv, seen), ('e2e4', [77]))
        fails = [r for r in records.read(ctx['log']) if r['type'] == 'call_fail']
        self.assertEqual(len(fails), 1)
        self.assertEqual((fails[0]['ply'], fails[0]['side'], fails[0]['attempt'], fails[0]['timeout']), (1, 'w', 1, True))

    def test_limit_wait_logged_with_ply(self):
        ctx = self.make_ctx('stateless')

        def call(cmd, prompt, cwd, **k):
            k['on_wait']({'phase': 'start', 'start': 'a', 'reset_at': None, 'planned': 600, 'n': 1, 'reason': 'limit'})
            k['on_wait']({'phase': 'end', 'start': 'a', 'end': 'b', 'waited': 600, 'stopped': False})
            return {'result': '着法: e2e4', 'stop_reason': 'end_turn', 'usage': {}}, 1.0
        with mock.patch.object(claude_cli, 'call', call):
            mv, stat, _ = self.turn(ctx)
        self.assertEqual((mv, stat['illegal']), ('e2e4', 0))
        waits = [r for r in records.read(ctx['log']) if r['type'] == 'limit_wait']
        self.assertEqual([(w['phase'], w['ply'], w['side']) for w in waits], [('start', 1, 'w'), ('end', 1, 'w')])

    def test_play_records_timeout_and_chinese_prompt(self):
        out = os.path.join(self.tmp, 'runs')
        run_quiet(['play', '--game', 'chess', '--tag', 'c9', '--out', out, '--white', 'random', '--black', 'random',
                   '--seed', '1', '--max-plies', '2', '--timeout', '900'])
        cfg = records.read(os.path.join(out, 'c9', 'game.jsonl'))[0]['cfg']
        self.assertEqual(cfg['timeout'], 900)
        for G in (C, X):
            sc = quiz.side_cfg(G, 'medium')
            self.assertIn('请用中文回答。', G.system_prompt('w', sc, 'x'))

    def test_resume_timeout_overrides_this_resume_only(self):
        out = os.path.join(self.tmp, 'runs')
        rc = run_quiet(['play', '--game', 'chess', '--tag', 'c10', '--out', out, '--white', 'random', '--black', 'random',
                        '--seed', '1', '--max-plies', '4', '--timeout', '900', '--stop-after', '1'])
        self.assertEqual(rc, 3)
        run_dir = os.path.join(out, 'c10')
        seen = []
        real = runner.play
        with mock.patch.object(runner, 'play', lambda ctx, *x: seen.append(ctx['cfg']['timeout']) or real(ctx, *x)):
            self.assertEqual(run_quiet(['resume', run_dir, '--timeout', '120', '--stop-after', '1']), 3)
            self.assertEqual(run_quiet(['resume', run_dir]), 0)
        self.assertEqual(seen, [120, 900])                 # 只改那一次续跑，config 里的值不动
        recs = records.read(os.path.join(run_dir, 'game.jsonl'))
        self.assertEqual([r.get('timeout') for r in recs if r['type'] == 'resume'], [120, None])
        self.assertEqual(recs[0]['cfg']['timeout'], 900)

    def test_cost_delta_reset(self):
        self.assertEqual(records.cost_delta(0.5, None), 0.5)
        self.assertAlmostEqual(records.cost_delta(0.5, 0.2), 0.3)
        self.assertEqual(records.cost_delta(0.1, 0.4), 0.1)       # 累计值变小（被重置）：用原值


if __name__ == '__main__':
    unittest.main()


class GameShow(unittest.TestCase):
    """整盘对局的呈现方式：默认给法中国象棋 pieces、国际象棋 all；--show all 回到改默认之前的提示；
    --show / --view 二选一，一方单设覆盖公共的；每方实际用的 show 记进 config。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='agi-chess-test-')
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def sides(self, game, *extra):
        out = os.path.join(self.tmp, 'runs')
        tag = 'g%d' % len(os.listdir(out)) if os.path.isdir(out) else 'g0'
        rc = run_quiet(['play', '--game', game, '--tag', tag, '--out', out, '--white', 'random', '--black', 'random',
                        '--seed', '1', '--max-plies', '1'] + list(extra))
        self.assertEqual(rc, 0)
        return records.read(os.path.join(out, tag, 'game.jsonl'))[0]['cfg']['sides']

    def dry_user(self, game, *extra):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(cli.main(['play', '--game', game, '--dry-run'] + list(extra)), 0)
        return buf.getvalue().split('第一步的用户提示')[1]

    def test_defaults_recorded(self):
        s = self.sides('xiangqi')
        self.assertEqual({k: (s[k]['show'], s[k]['view']) for k in 'wb'}, {k: ('pieces', ['pieces']) for k in 'wb'})
        s = self.sides('chess')
        self.assertEqual({k: (s[k]['show'], s[k]['view']) for k in 'wb'}, {k: ('all', ['fen', 'ascii']) for k in 'wb'})

    def test_switch_back_to_all_and_overrides(self):
        s = self.sides('xiangqi', '--show', 'all')
        self.assertEqual(s['w']['view'], X.ALL_VIEW.split(','))       # 和改默认之前的整盘默认 view 一样
        self.assertEqual(s['w']['view'], ['grid', 'pieces', 'fen'])
        s = self.sides('xiangqi', '--b', 'show=all')
        self.assertEqual((s['w']['show'], s['b']['show'], s['b']['view']), ('pieces', 'all', ['grid', 'pieces', 'fen']))
        s = self.sides('xiangqi', '--show', 'board', '--b', 'view=fen')
        self.assertEqual((s['w']['view'], s['b']['show'], s['b']['view']), (['grid'], None, ['fen']))
        s = self.sides('xiangqi', '--view', 'fen,grid')
        self.assertEqual((s['w']['show'], s['w']['view']), (None, ['fen', 'grid']))
        with self.assertRaises(SystemExit):
            self.sides('xiangqi', '--show', 'all', '--view', 'fen')
        with self.assertRaises(SystemExit):
            self.sides('xiangqi', '--b', 'show=all', '--b', 'view=fen')
        with self.assertRaises(SystemExit):
            self.sides('chess', '--show', 'boardpieces')              # 国际象棋没有这档
        with self.assertRaises(SystemExit):
            self.sides('xiangqi', '--show', 'grid')

    def test_prompt_matches_quiz_show(self):
        # 默认英文（lang=en）与 --lang zh 共用同一套 show → view
        user_en = self.dry_user('xiangqi')
        self.assertIn('Piece list (ICCS coordinates):', user_en)
        self.assertNotIn('FEN: ', user_en)
        self.assertNotIn('Board (Black at top', user_en)
        user_en_all = self.dry_user('xiangqi', '--show', 'all')
        for mark in ('Piece list (ICCS coordinates):', 'FEN: ', 'Board (Black at top'):
            self.assertIn(mark, user_en_all)
        self.assertEqual(self.dry_user('chess'), self.dry_user('chess', '--show', 'all'))
        self.assertIn('FEN: ', self.dry_user('chess'))
        self.assertIn('Board (Black at top', self.dry_user('chess'))
        # --lang zh 保留旧中文提示词呈现段
        user = self.dry_user('xiangqi', '--lang', 'zh')
        self.assertIn('子力清单', user)
        self.assertNotIn('FEN：', user)
        self.assertNotIn('棋盘（上方是黑方', user)
        user = self.dry_user('xiangqi', '--lang', 'zh', '--show', 'all')
        for mark in ('子力清单', 'FEN：', '棋盘（上方是黑方'):
            self.assertIn(mark, user)
        self.assertEqual(self.dry_user('chess', '--lang', 'zh'), self.dry_user('chess', '--lang', 'zh', '--show', 'all'))
        self.assertIn('FEN：', self.dry_user('chess', '--lang', 'zh'))


class BudgetControl(unittest.TestCase):
    """路线 A：--budget-usd 按本次运行新增已知费用软上限在两步之间优雅暂停。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='agi-chess-budget-')
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _run_play(self, tag, responses, *extra):
        it = iter(responses)

        def fake_call(cmd, prompt, cwd, **k):
            text, cost = next(it)
            return {'result': text, 'stop_reason': 'end_turn', 'total_cost_usd': cost,
                    'usage': {'input_tokens': 10, 'output_tokens': 20}}, 0.5

        with mock.patch.object(cli.chat.shutil, 'which', return_value='/fake/claude'), \
                mock.patch.object(claude_cli, 'call', fake_call):
            return run_quiet(['play', '--game', 'chess', '--tag', tag, '--out', self.tmp,
                              '--protocol', 'legacy', '--white', 'claude:opus', '--black', 'random',
                              '--seed', '1', '--max-plies', '6', *extra])

    def test_invalid_budget_rejected_before_creating_dir(self):
        for bad in ('0', '-1', 'nan', 'inf', '-inf', 'abc'):
            with self.subTest(bad=bad), self.assertRaises(SystemExit):
                run_quiet(['play', '--game', 'chess', '--tag', 'bad', '--out', self.tmp,
                           '--white', 'random', '--black', 'random', '--budget-usd', bad])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, 'bad')))

    def test_budget_pauses_between_moves_and_finishes_illegal_retries(self):
        # Ply 1: illegal ($0.10) + legal ($0.20) => $0.30 total; hits --budget-usd 0.30 (float boundary) cleanly!
        # Ply 2 (random) must NOT run.
        with mock.patch.object(cli.sys, 'argv', ['agi_chess', 'play', '--budget-usd', '0.30',
                                                 '--budget-usd=0.30', '--budget', '0.30', '--bu=0.30',
                                                 '--b', 'effort=high', '--tag', 'b1']):
            rc = self._run_play('b1', [('着法: a1a1', 0.10), ('着法: e2e4', 0.20)], '--budget-usd', '0.30')
        self.assertEqual(rc, 3)
        run_dir = os.path.join(self.tmp, 'b1')
        recs = records.read(os.path.join(run_dir, 'game.jsonl'))
        self.assertNotIn('budget_usd', recs[0]['cfg'])
        argv = recs[0]['cfg']['argv']
        self.assertFalse(any(str(x).startswith('--bu') for x in argv))
        self.assertNotIn('0.30', argv)
        self.assertIn('--b', argv)
        self.assertIn('effort=high', argv)
        moves = [r for r in recs if r['type'] == 'move']
        self.assertEqual(len(moves), 1)
        self.assertEqual(moves[0]['move'], 'e2e4')
        self.assertEqual(recs[-1]['type'], 'pause')
        self.assertAlmostEqual(recs[-1]['budget_usd'], 0.30)
        self.assertAlmostEqual(recs[-1]['run_cost'], 0.30)

        # Resume resets incremental run_cost to 0: allows ply 2 (random, $0) + ply 3 (white, $0.15 < $0.25)
        # + ply 4 (random, $0) + ply 5 (white, $0.10 => run_cost $0.25 >= $0.25) -> pauses after ply 5!
        it = iter([('着法: g1f3', 0.15), ('着法: b1c3', 0.10)])
        with mock.patch.object(cli.chat.shutil, 'which', return_value='/fake/claude'), \
                mock.patch.object(claude_cli, 'call', lambda cmd, p, cwd, **k: (
                    {'result': (x := next(it))[0], 'stop_reason': 'end_turn', 'total_cost_usd': x[1],
                     'usage': {'input_tokens': 10, 'output_tokens': 20}}, 0.5)):
            rc2 = run_quiet(['resume', run_dir, '--budget-usd', '0.25'])
        self.assertEqual(rc2, 3)
        recs2 = records.read(os.path.join(run_dir, 'game.jsonl'))
        self.assertEqual(len([r for r in recs2 if r['type'] == 'move']), 5)
        self.assertEqual([r.get('budget_usd') for r in recs2 if r['type'] == 'resume'], [0.25])

    def test_tiny_budget_does_not_pause_before_first_move_and_ending_wins(self):
        # 1e-10 must not trigger at run_cost=0 before ply 1; max-plies 1 hits ending before budget pause.
        rc = self._run_play('b-end', [('着法: e2e4', 0.50)], '--max-plies', '1', '--budget-usd', '1e-10')
        self.assertEqual(rc, 0)
        recs = records.read(os.path.join(self.tmp, 'b-end', 'game.jsonl'))
        self.assertEqual(recs[-1]['type'], 'end')
        self.assertFalse(any(r['type'] == 'pause' for r in recs))

    def test_resume_does_not_double_count_pending_ply_cost(self):
        # Pre-pause ply 1 spent $0.50 on an illegal attempt, then paused before completing ply 1.
        # On resume with --budget-usd 0.40, legal attempt costs $0.20 (run_cost=0.20 < 0.40), so ply 2 & ply 3 still run!
        run_dir = os.path.join(self.tmp, 'b-pend')
        os.makedirs(run_dir)
        sc = dict(quiz.side_cfg(C, 'medium'), memory='stateless')
        cfg = {'game': 'chess', 'tag': 'b-pend', 'players': {'w': 'claude:opus', 'b': 'random'},
               'sides': {'w': sc, 'b': dict(sc)}, 'retries': 3, 'max_plies': 3, 'seed': 1,
               'system': {'w': 'sys', 'b': 'sys'}, 'claude_cwd': os.path.join(run_dir, 'cwd')}
        log_path = os.path.join(run_dir, 'game.jsonl')
        records.write(log_path, {'type': 'config', 'cfg': cfg})
        records.write(log_path, {'type': 'attempt', 'ply': 1, 'side': 'w', 'try': 1, 'player': 'claude:opus',
                                 'legal': False, 'move_text': 'a1a1', 'reason': 'bad',
                                 'usage': {'cost': 0.50}, 'elapsed': 1.0})
        records.write(log_path, {'type': 'pause', 'ply': 0, 'why': 'prev'})
        it = iter([('着法: e2e4', 0.20), ('着法: g1f3', 0.15)])
        with mock.patch.object(cli.chat.shutil, 'which', return_value='/fake/claude'), \
                mock.patch.object(claude_cli, 'call', lambda cmd, p, cwd, **k: (
                    {'result': (x := next(it))[0], 'stop_reason': 'end_turn', 'total_cost_usd': x[1],
                     'usage': {'input_tokens': 10, 'output_tokens': 20}}, 0.5)):
            rc = run_quiet(['resume', run_dir, '--budget-usd', '0.40'])
        self.assertEqual(rc, 0)
        recs = records.read(log_path)
        self.assertEqual(len([r for r in recs if r['type'] == 'move']), 3)

    def test_abnormal_backend_cost_pauses_budget_and_preserves_session_baseline(self):
        # NaN and negative costs must pause when --budget-usd is active, never poison/offset run_cost.
        for tag, bad in (('b-nan', float('nan')), ('b-neg', -0.40)):
            with self.subTest(tag=tag):
                rc = self._run_play(tag, [('着法: e2e4', bad), ('着法: g1f3', 0.30)], '--budget-usd', '0.25')
                self.assertEqual(rc, 3)
                recs = records.read(os.path.join(self.tmp, tag, 'game.jsonl'))
                self.assertEqual(len([r for r in recs if r['type'] == 'move']), 1)
                self.assertEqual(recs[-1]['type'], 'pause')
                self.assertIn('异常费用', recs[-1]['why'])
                self.assertEqual(recs[-1]['run_cost'], 0.0)

        # Direct Claude session: missing total_cost_usd ($0.50 -> None -> $0.60) keeps $0.50 baseline (delta $0.10).
        it = iter([('着法: e2e4', 0.50), ('着法: g1f3', None), ('着法: b1c3', 0.60)])

        def fake_session_call(cmd, prompt, cwd, **k):
            text, total = next(it)
            d = {'result': text, 'stop_reason': 'end_turn', 'session_id': 's-direct',
                 'usage': {'input_tokens': 10, 'output_tokens': 20}}
            if total is not None:
                d['total_cost_usd'] = total
            return d, 0.5

        with mock.patch.object(cli.chat.shutil, 'which', return_value='/fake/claude'), \
                mock.patch.object(claude_cli, 'call', fake_session_call):
            rc = run_quiet(['play', '--game', 'chess', '--tag', 'b-base', '--out', self.tmp,
                            '--protocol', 'legacy', '--white', 'claude:opus', '--black', 'random',
                            '--w', 'memory=session', '--seed', '1', '--max-plies', '6', '--budget-usd', '0.70'])
        self.assertEqual(rc, 0)
        recs = records.read(os.path.join(self.tmp, 'b-base', 'game.jsonl'))
        costs = [r['usage']['cost'] for r in recs if r['type'] == 'attempt' and r['side'] == 'w']
        self.assertEqual([round(c, 4) for c in costs], [0.5, 0.0, 0.1])
        ac = records.attempt_costs(recs)[0]
        w_replayed = [round(ac[id(r)], 4) for r in recs if r['type'] == 'attempt' and r['side'] == 'w']
        self.assertEqual(w_replayed, [0.5, 0.0, 0.1])

