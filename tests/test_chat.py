"""新协议（protocol=real）+ llm-chat 后端的离线测试：用一个假的 llm_chat.py（按剧本回话、记下每次的命令行和 stdin）
代替真脚本，走真的 chat.run / claude_cli.call / runner 流程，绝不调模型。

每个用例在自己的临时目录里建假脚本、剧本和记录，跑完删掉。
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import subprocess
import unittest
from unittest import mock

from agi_chess import batch, chat, chess_ as C, cli, memory, records, runner
from agi_chess import xiangqi as X

FAKE = r'''
import json, os, sys, uuid
d = os.environ['FAKE_CHAT_DIR']
argv = sys.argv[1:]
prompt = sys.stdin.read()
with open(os.path.join(d, 'plan.json')) as f:
    plan = json.load(f)
n = len(open(os.path.join(d, 'calls.jsonl')).readlines()) if os.path.exists(os.path.join(d, 'calls.jsonl')) else 0
with open(os.path.join(d, 'calls.jsonl'), 'a') as f:
    f.write(json.dumps({'argv': argv, 'stdin': prompt}, ensure_ascii=False) + '\n')
step = plan[n] if n < len(plan) else {'error': 'plan exhausted'}
if 'text' in step:
    sid = argv[argv.index('--session') + 1] if '--session' in argv else str(uuid.uuid4())
    sys.stdout.write(step['text'] + '\n')
    meta = {'session': sid, 'model': 'fake-model', 'provider': 'fake', 'cache_read': 5, 'cache_write': 1,
            'cost_usd': step.get('cost', 0.01), 'input_tokens': 10, 'output_tokens': 20, 'reasoning_tokens': 15}
    if 'dropped' in step:
        meta['thinking_dropped'] = step['dropped']
    meta.update(step.get('extra_meta', {}))
    sys.stderr.write('some noise\nLLM_CHAT_META ' + json.dumps(meta) + '\n')
    sys.exit(0)
if step.get('refuse'):
    sys.stderr.write("llm-chat: error: claude failed (exit 1): API Error: Opus 5.5's safeguards flagged this message\n")
    sys.exit(1)
if step.get('empty'):
    who = step.get('empty_backend', 'claude')
    sys.stderr.write(f'llm-chat: error: {who} returned an empty answer\n')
    if 'error_meta' in step:
        sys.stderr.write('LLM_CHAT_ERROR ' + json.dumps(step['error_meta']) + '\n')
    sys.exit(1)
if step.get('signal'):
    import signal as _sig
    os.kill(os.getpid(), int(step['signal']))
sys.stderr.write('llm-chat: error: ' + step['error'] + '\n')
if 'error_meta' in step:
    sys.stderr.write('LLM_CHAT_ERROR ' + json.dumps(step['error_meta']) + '\n')
sys.exit(step.get('rc', 1))
'''


class FakeChat(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='agi-chess-chat-test-')
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.fake = os.path.join(self.tmp, 'fake_llm_chat.py')
        with open(self.fake, 'w') as f:
            f.write(FAKE)
        p1 = mock.patch.object(chat, 'SCRIPT', self.fake)
        p2 = mock.patch.dict(os.environ, {'FAKE_CHAT_DIR': self.tmp, 'XDG_STATE_HOME': os.path.join(self.tmp, 'state')})
        p1.start(), p2.start()
        self.addCleanup(p1.stop)
        self.addCleanup(p2.stop)

    def plan(self, steps):
        with open(os.path.join(self.tmp, 'plan.json'), 'w') as f:
            json.dump(steps, f, ensure_ascii=False)

    def calls(self):
        with open(os.path.join(self.tmp, 'calls.jsonl')) as f:
            return [json.loads(x) for x in f]

    def play(self, argv):
        # 既有 agy 安全停止用例均用 high 型号，显式给一致档位。
        if any(x.startswith("agy:") for x in argv) and "--effort" not in argv:
            argv = [*argv, "--effort", "high"]
        with contextlib.redirect_stdout(io.StringIO()):
            return cli.main(['play', '--out', self.tmp] + argv)

    def recs(self, tag):
        return records.read(os.path.join(self.tmp, tag, 'game.jsonl'))

    # ------------------------------------------------------------------ 调用包装
    def test_run_folds_outcomes(self):
        self.plan([{'text': '着法: e2e4'}, {'refuse': True}, {'empty': True}, {'error': 'HTTP 500 from x'}])
        cmd = chat.command('opus', 'medium', system='sys', timeout=30)
        out, err, rc = chat.run(cmd, 'hi', self.tmp, dict(os.environ), 30)
        d = json.loads(out)
        self.assertEqual((rc, d['result'], d['meta']['model']), (0, '着法: e2e4', 'fake-model'))
        d = json.loads(chat.run(cmd, 'hi', self.tmp, dict(os.environ), 30)[0])
        self.assertEqual(d['stop_reason'], 'refusal')
        d = json.loads(chat.run(cmd, 'hi', self.tmp, dict(os.environ), 30)[0])
        self.assertEqual(d['result'], '')
        self.assertEqual(chat.run(cmd, 'hi', self.tmp, dict(os.environ), 30)[2], 1)

    def test_usage_mapping(self):
        d = {'meta': {'input_tokens': 100, 'cache_read': 60, 'output_tokens': 30, 'reasoning_tokens': 20,
                      'cost_usd': 0.5, 'session': 's', 'model': 'm'}}
        self.assertEqual(chat.usage(d, 'claude')['in'], 100)          # Claude 的 input_tokens 本来就不含缓存
        self.assertEqual(chat.usage(d, 'codex')['in'], 40)            # codex / DeepSeek 含缓存命中，要减掉
        self.assertEqual(chat.usage(d, 'deepseek')['text_out'], 10)
        self.assertEqual(chat.usage(d, 'gemini')['in'], 40)

    def test_model_id(self):
        slugs = ['gpt-6-astra', 'gpt-6-sol', 'gpt-5.6-sol', 'gpt-5.5']
        self.assertEqual(chat.model_id('codex', 'sol', slugs), 'gpt-6-sol')
        self.assertEqual(chat.model_id('codex', 'gpt-5.6-sol', slugs), 'gpt-5.6-sol')
        self.assertEqual(chat.model_id('deepseek', 'deepseek'), chat.DEEPSEEK_DEFAULT)
        self.assertEqual(chat.model_id('deepseek', 'v4-pro'), 'deepseek-v4-pro')
        self.assertEqual(chat.model_id('deepseek', 'flash'), 'deepseek-flash')
        self.assertEqual(chat.model_id('deepseek', 'deepseek-flash'), 'deepseek-flash')
        self.assertEqual(chat.model_id('claude', 'opus'), 'opus')
        for ok_claude in ('opus', 'sonnet', 'haiku', 'fable', 'opus[1m]', 'claude-opus-5-5',
                          'anthropic/claude-opus-4.1'):
            self.assertEqual(chat.model_id('claude', ok_claude), ok_claude, ok_claude)
        for bad_claude in ('gpt-6-sol', 'openai/gpt-5', 'gemini-3.8-flash', 'openrouter:openai/gpt-5'):
            with self.assertRaises(chat.ConfigError, msg=bad_claude):
                chat.model_id('claude', bad_claude)
        self.assertEqual(chat.model_id('agy', 'claude-opus-5-5-high'), 'agy/claude-opus-5-5-high')
        self.assertEqual(chat.model_id('agy', 'gemini-4-argon-high'), 'agy/gemini-4-argon-high')
        for name in ('', 'agy/claude-opus-5-5-high', '../opus', 'opus:high', ' opus'):
            with self.assertRaises(SystemExit):
                chat.model_id('agy', name)
        self.assertEqual(chat.model_id('gemini', 'gemini-3.8-flash-high'), 'gemini-3.8-flash-high')
        for name in ('', 'flash', 'google/gemini-3.8-flash-high'):
            with self.assertRaises(SystemExit):
                chat.model_id('gemini', name)
        with self.assertRaises(SystemExit):
            chat.model_id('codex', 'nova', slugs)

    # ------------------------------------------------------------------ 整盘
    def test_agy_chess_sessions_and_batch_entry(self):
        self.plan([{'text': '着法: e2e4'}, {'text': '着法: e7e5'},
                   {'text': '着法: g1f3'}, {'text': '着法: b8c6'}])
        white, black = 'agy:gemini-4-argon-high', 'agy:claude-opus-5-5-high'
        self.assertEqual(batch.full_spec(black), black)
        self.assertEqual(self.play(['--game', 'chess', '--tag', 'agy-chess', '--white', white,
                                    '--black', black, '--effort', 'high', '--max-plies', '4']), 0)
        recs, calls = self.recs('agy-chess'), self.calls()
        self.assertEqual(recs[0]['cfg']['models'], {'w': 'agy/gemini-4-argon-high', 'b': 'agy/claude-opus-5-5-high'})
        starts = [r for r in recs if r['type'] == 'call_started']
        atts = [r for r in recs if r['type'] == 'attempt']
        self.assertEqual(len(starts), 4)
        self.assertEqual([r['call_id'] for r in starts], [r['call_id'] for r in atts])
        for n, call in enumerate(calls):
            argv = call['argv']
            self.assertEqual(argv[argv.index('-m') + 1], recs[0]['cfg']['models']['wb'[n % 2]])
            self.assertEqual(argv[argv.index('--effort') + 1], 'high')
            if n >= 2:
                self.assertEqual(argv[argv.index('--session') + 1], atts[n - 2]['session'])
        self.assertNotEqual(atts[0]['session'], atts[1]['session'])

    def test_agy_rejected_before_start(self):
        for extra in (['--protocol', 'legacy'], ['--w', 'drop_thinking=on']):
            with self.assertRaises(SystemExit):
                self.play(['--game', 'chess', '--tag', 'bad-agy',
                           '--white', 'agy:claude-opus-5-5-high', '--black', 'random'] + extra)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, 'calls.jsonl')))

    def test_agy_failure_blocks_retry_and_resume(self):
        # --agy-retries 0：传输类失败也不自动重发（旧的严格行为仍可选）；空正文等非传输类失败任何设置下都不重发。
        for n, failure in enumerate(({'error': '503 No capacity available'},
                                     {'error': 'rate limit exceeded'}, {'empty': True}, {'text': ''})):
            with self.subTest(failure=failure):
                self.plan([failure] * (n + 1))
                tag = 'agy-uncertain%d' % n
                with mock.patch.object(runner.claude_cli, '_wait') as wait:
                    self.assertEqual(self.play(['--game', 'chess', '--tag', tag, '--white',
                                               'agy:claude-opus-5-5-high', '--black', 'random',
                                               '--max-plies', '1'] + (['--agy-retries', '0'] if n < 2 else [])), 3)
                wait.assert_not_called()
                recs = self.recs(tag)
                self.assertEqual(sum(r['type'] == 'call_started' for r in recs), 1)
                fail = next(r for r in recs if r['type'] == 'call_fail')
                self.assertEqual(fail['outcome'], 'uncertain')
                self.assertIsNone(fail['next_wait'])
                self.assertFalse(any(r['type'] in ('move', 'end', 'forfeit') for r in recs))
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(cli.main(['resume', os.path.join(self.tmp, tag)]), 3)
                    self.assertIsNone(runner.play(runner.load(C, os.path.join(self.tmp, tag))))
                self.assertEqual(len(self.calls()), n + 1)

    def test_agy_pending_call_locks_before_dispatch(self):
        self.plan([{'text': '着法: e2e4'}, {'text': '着法: g1f3'}])
        tag = 'agy-pending'
        self.assertEqual(self.play(['--game', 'chess', '--tag', tag, '--white', 'agy:claude-opus-5-5-high',
                                    '--black', 'random', '--max-plies', '3', '--stop-after', '1']), 3)
        path = os.path.join(self.tmp, tag, 'game.jsonl')
        start = {'type': 'call_started', 'side': 'w', 'ply': 3, 'call_id': 'pending'}
        records.write(path, start)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['resume', os.path.join(self.tmp, tag)]), 3)
            self.assertEqual(cli.main(['resume', os.path.join(self.tmp, tag), '--retry-idle-timeout']), 3)
            ctx = runner.load(C, os.path.join(self.tmp, tag))
            self.assertEqual({k: ctx['uncertain'][k] for k in start}, start)
            self.assertIsNone(runner.play(ctx))
        self.assertEqual(len(self.calls()), 1)

    def test_idle_timeout_explicit_resume_and_new_failure_lock(self):
        idle = {'error': 'agy: stream idle timeout (5m0s):context deadline exceeded'}
        self.plan([idle, idle, {'text': '着法: e2e4'}])
        tag = 'idle-retry'
        path = os.path.join(self.tmp, tag)
        self.assertEqual(self.play(['--game', 'chess', '--tag', tag, '--white',
                                    'agy:gemini-4-argon-high', '--black', 'random',
                                    '--max-plies', '1', '--agy-retries', '0']), 3)
        before = self.recs(tag)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['resume', path]), 3)
            self.assertEqual(len(self.calls()), 1)
            self.assertEqual(cli.main(['resume', path, '--retry-idle-timeout']), 3)   # 旧名字仍可用
            self.assertEqual(cli.main(['resume', path]), 3)
            self.assertEqual(len(self.calls()), 2)
            self.assertEqual(cli.main(['resume', path, '--retry-uncertain']), 0)
        after = self.recs(tag)
        self.assertEqual(after[:len(before)], before)
        retries = [r for r in after if r['type'] == 'retry_uncertain']
        self.assertEqual(len(retries), 2)
        for r in retries:
            self.assertEqual(r['reason'], 'transport')
            self.assertEqual(after[r['failed_record']]['type'], 'call_fail')
            self.assertEqual(after[r['started_record']]['call_id'], r['call_id'])
            self.assertEqual(after[r['failed_record']]['call_id'], r['call_id'])
        self.assertNotEqual(retries[0]['call_id'], retries[1]['call_id'])
        self.assertIsNone(runner.load(C, path)['uncertain'])
        self.assertEqual(len(self.calls()), 3)

    def test_idle_retry_legacy_failure_and_exact_audit_scope(self):
        cfg = {'players': {'w': 'agy:gemini-4-argon-high'}}
        start = {'type': 'call_started', 'side': 'w', 'ply': 1, 'call_id': 'first'}
        fail = {'type': 'call_fail', 'side': 'w', 'ply': 1,
                'stderr': 'stream idle timeout (5m0s):context deadline exceeded'}
        recs = [start, fail]
        event = runner.idle_retry_event(runner.uncertain_records(recs, cfg))
        self.assertIsNotNone(event)  # 旧 call_fail 没有 call_id 仍可由唯一未完成调用关联。
        self.assertIsNone(runner.uncertain_record(recs + [event], cfg))
        for wrong in (dict(event, call_id='other'), dict(event, failed_record=3),
                      dict(event, side='b'), dict(event, ply=2)):
            self.assertIsNotNone(runner.uncertain_record(recs + [wrong], cfg))
        self.assertIsNotNone(runner.uncertain_record([event] + recs, cfg))
        newer = dict(start, call_id='second')
        self.assertIsNotNone(runner.uncertain_record(recs + [event, newer, fail, event], cfg))
        for invalid in ([start], [fail], [start, dict(start, call_id='another'), fail],
                        [start, dict(fail, side='b')], [start, dict(fail, call_id='other')],
                        [start, dict(fail, stderr='503 No capacity')],
                        [start, dict(fail, stderr=fail['stderr'] + ' [reasoning_extraction]')],
                        [start, dict(fail, stderr=fail['stderr'] +
                                     ' the model opened files that were not attached: /etc/hosts')]):
            self.assertIsNone(runner.idle_retry_event(runner.uncertain_records(invalid, cfg)))
        self.assertIsNone(runner.idle_retry_event(runner.uncertain_records(
            recs, {'players': {'w': 'claude:opus'}})))

    def test_idle_retry_cli_cannot_bypass_nonidle_tools_or_refusal(self):
        for n, failure in enumerate(({'error': 'agy returned an empty answer',
                                      'error_meta': {'backend': 'agy', 'kind': 'error', 'source': 'empty'}},
                                     {'error': 'stream idle timeout (5m0s):context deadline exceeded; '
                                               'the model opened files that were not attached: /etc/hosts'},
                                     {'refuse': True},
                                     {'error': 'agy called tools outside this preset: run_command ls',
                                      'error_meta': {'backend': 'agy', 'kind': 'tool', 'source': 'tool'}})):
            self.plan([failure] * (n + 1))
            tag = 'idle-deny%d' % n
            with mock.patch.object(runner.claude_cli, '_wait') as wait:
                self.assertEqual(self.play(['--game', 'chess', '--tag', tag, '--white',
                                            'agy:gemini-4-argon-high', '--black', 'random',
                                            '--max-plies', '1']), 3)
            wait.assert_not_called()                      # 默认开着自动重发，这几类也一次都不重发
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(['resume', os.path.join(self.tmp, tag),
                                           '--retry-uncertain']), 3)
            self.assertEqual(len(self.calls()), n + 1)
            self.assertFalse(any(r['type'] in runner.RETRY_EVENTS for r in self.recs(tag)))

    def test_agy_transport_failure_auto_retry_bounded_and_audited(self):
        stream = {'error': 'agy status ERROR: The stream was interrupted. Please continue the task you were working on.',
                  'error_meta': {'backend': 'agy', 'kind': 'error', 'source': 'status'}}
        cases = (([stream, {'text': '着法: e2e4'}], 0, 1),          # 重发一次成功
                 ([stream, stream, stream, {'text': '着法: e2e4'}], 3, 2))   # 上限 2：第三次失败后停
        for n, (plan, rc, used) in enumerate(cases):
            with self.subTest(n=n):
                self.plan(plan)
                if os.path.exists(os.path.join(self.tmp, 'calls.jsonl')):
                    os.remove(os.path.join(self.tmp, 'calls.jsonl'))
                tag = 'auto-retry%d' % n
                with mock.patch.object(runner.claude_cli, '_wait', return_value=False) as wait:
                    self.assertEqual(self.play(['--game', 'chess', '--tag', tag, '--white', 'agy:gemini-4-carbon',
                                                '--black', 'random', '--max-plies', '1']), rc)
                self.assertEqual([c.args[0] for c in wait.call_args_list], list(runner.AGY_RETRY_WAITS[:used]))
                recs = self.recs(tag)
                self.assertEqual(recs[0]['cfg']['agy_retries'], runner.AGY_RETRIES)
                events = [r for r in recs if r['type'] == 'agy_retry']
                self.assertEqual([e['n'] for e in events], list(range(1, used + 1)))
                for e in events:
                    self.assertEqual(recs[e['failed_record']]['failure_class'], 'transport')
                    self.assertEqual(recs[e['started_record']]['call_id'], e['call_id'])
                starts = [r['call_id'] for r in recs if r['type'] == 'call_started']
                self.assertEqual(len(set(starts)), len(starts))      # 每次发送一个新 call_id
                if rc == 0:
                    self.assertIsNone(runner.load(C, os.path.join(self.tmp, tag))['uncertain'])
                    self.assertEqual(sum(r['type'] == 'move' for r in recs), 1)
                else:
                    # 上限用完后停下；续跑不重置次数，仍要显式授权
                    ctx = runner.load(C, os.path.join(self.tmp, tag))
                    self.assertIsNotNone(ctx['uncertain'])
                    self.assertEqual(runner.retries_used(recs, 1, 'w'), 2)
                    with contextlib.redirect_stdout(io.StringIO()) as out:
                        self.assertEqual(cli.main(['resume', os.path.join(self.tmp, tag)]), 3)
                    self.assertIn('--retry-uncertain', out.getvalue())
                    with contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(cli.main(['resume', os.path.join(self.tmp, tag), '--retry-uncertain']), 0)
                    self.assertEqual(len(self.calls()), 4)

    def test_agy_outer_timeout_and_cancel_not_transport(self):
        # llm-chat 自己被外层超时杀掉时 agy 子进程组可能还在跑：重发会并发写同一会话，不算传输类。
        meta = 'LLM_CHAT_ERROR {"backend": "agy", "kind": "timeout", "source": "hard_timeout"}'
        self.assertTrue(chat.transport_failure('', 'llm-chat: error: agy did not finish\n' + meta, 1, False))
        self.assertFalse(chat.transport_failure('', meta, -1, True))
        self.assertFalse(chat.transport_failure('', 'llm-chat: error: cancelled by signal 15', 130, False))
        for source in ('empty', 'tool', 'denied', 'filtered', 'conversation', 'stale', 'missing_cli'):
            self.assertFalse(chat.transport_failure(
                '', 'llm-chat: error: x\nLLM_CHAT_ERROR {"backend": "agy", "source": "%s"}' % source, 1, False))
        # 没有结构化行时按大类匹配，不认具体版本措辞
        for text in ('agy: stream idle timeout (5m0s):context deadline exceeded',
                     'agy status ERROR: The stream was interrupted.', 'agy exited 1: read: connection timed out',
                     'agy exited 3: 503 Service Unavailable'):
            self.assertTrue(chat.transport_failure('', 'llm-chat: error: ' + text, 1, False), text)
        for text in ('agy returned an empty answer', 'rate limit exceeded',
                     "Opus 5.5's safeguards flagged this message (stream interrupted)"):
            self.assertFalse(chat.transport_failure('', 'llm-chat: error: ' + text, 1, False), text)
        self.assertFalse(chat.transport_failure('reply', 'LLM_CHAT_META {broken\n（LLM_CHAT_META 格式无效）', 1, False))

    def test_killed_mid_call_needs_explicit_resume(self):
        self.plan([{'text': '着法: e2e4'}, {'text': '着法: g1f3'}])
        tag = 'killed'
        path = os.path.join(self.tmp, tag)
        self.assertEqual(self.play(['--game', 'chess', '--tag', tag, '--white', 'agy:gemini-4-carbon',
                                    '--black', 'random', '--max-plies', '3', '--stop-after', '2']), 3)
        records.write(os.path.join(path, 'game.jsonl'),
                      {'type': 'call_started', 'side': 'w', 'ply': 3, 'call_id': 'killed', 'session': None})
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(['resume', path]), 3)
        self.assertIn('进程中断', out.getvalue())
        self.assertEqual(len(self.calls()), 1)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['resume', path, '--retry-uncertain']), 0)
        event = next(r for r in self.recs(tag) if r['type'] == 'retry_uncertain')
        self.assertEqual((event['reason'], event['failed_record'], event['call_id']), ('interrupted', None, 'killed'))
        self.assertEqual(len(self.calls()), 2)
        # 两条悬空发送（无法判断哪条）时不授权
        cfg = {'players': {'w': 'agy:gemini-4-carbon'}}
        two = [{'type': 'call_started', 'side': 'w', 'ply': 1, 'call_id': c} for c in ('a', 'b')]
        self.assertIsNone(runner.retry_event(runner.uncertain_records(two, cfg)))
        self.assertIsNone(runner.retry_event(runner.uncertain_records(two[:1], cfg), 'agy_retry'))

    def test_agy_recovered_answer_used_without_resend(self):
        rec = {'status': 'ERROR', 'error': 'The stream was interrupted.'}
        self.plan([{'text': '理由\n着法: e2e4', 'extra_meta': {'recovered': rec}}])
        tag = 'recovered'
        self.assertEqual(self.play(['--game', 'chess', '--tag', tag, '--white', 'agy:gemini-4-carbon',
                                    '--black', 'random', '--max-plies', '1']), 0)
        self.assertIn('--accept-recovered', self.calls()[0]['argv'])
        att = next(r for r in self.recs(tag) if r['type'] == 'attempt')
        self.assertEqual((att['recovered'], att['legal']), (rec, True))
        self.assertEqual(len(self.calls()), 1)
        # 取回的答复里没有着法（可能被截断）：不当非法、不判负、不重发，停下
        self.plan([{'text': '我认为应该走，因为', 'extra_meta': {'recovered': rec}}])
        os.remove(os.path.join(self.tmp, 'calls.jsonl'))
        tag = 'recovered-cut'
        with mock.patch.object(runner.claude_cli, '_wait') as wait:
            self.assertEqual(self.play(['--game', 'chess', '--tag', tag, '--white', 'agy:gemini-4-carbon',
                                        '--black', 'random', '--max-plies', '1']), 3)
        wait.assert_not_called()
        recs = self.recs(tag)
        self.assertFalse(any(r['type'] in ('attempt', 'forfeit', 'move') for r in recs))
        fail = next(r for r in recs if r['type'] == 'call_fail')
        self.assertEqual((fail['failure_class'], fail['recovered_reply']), ('transport', '我认为应该走，因为'))
        self.assertIsNotNone(runner.retry_event(runner.uncertain_records(recs, recs[0]['cfg'])))

    def test_sessions_dir_in_run_dir_and_legacy_migration(self):
        self.plan([{'text': '着法: e2e4'}, {'text': '着法: g1f3'}])
        tag = 'sess'
        path = os.path.join(self.tmp, tag)
        self.assertEqual(self.play(['--game', 'chess', '--tag', tag, '--white', 'agy:gemini-4-carbon',
                                    '--black', 'random', '--max-plies', '3', '--stop-after', '1']), 3)
        recs = self.recs(tag)
        self.assertEqual(recs[0]['cfg']['llm_chat_sessions'], runner.SESSIONS_SUBDIR)
        argv = self.calls()[0]['argv']
        self.assertEqual(argv[argv.index('--sessions-dir') + 1], os.path.join(os.path.abspath(path), '.llm-chat', 'sessions'))
        # 旧盘：config 里没有 llm_chat_sessions，会话记录在状态目录；续跑时复制进对局目录并记一条迁移事件
        cfg = dict(recs[0]['cfg'])
        cfg.pop('llm_chat_sessions')
        sid = next(r['session'] for r in recs if r['type'] == 'attempt')
        legacy = chat.state_dir() / 'sessions'
        legacy.mkdir(parents=True)
        (legacy / ('%s.json' % sid)).write_text(json.dumps({'id': sid, 'backend': 'agy'}))
        with open(os.path.join(path, 'game.jsonl')) as f:
            lines = f.readlines()
        lines[0] = json.dumps({'type': 'config', 'cfg': cfg}, ensure_ascii=False) + '\n'
        with open(os.path.join(path, 'game.jsonl'), 'w') as f:
            f.writelines(lines)
        self.assertIsNone(runner.load(C, path)['chat_sessions'])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['resume', path]), 0)
        moved = os.path.join(os.path.abspath(path), '.llm-chat', 'sessions')
        self.assertTrue(os.path.isfile(os.path.join(moved, '%s.json' % sid)))
        self.assertTrue((legacy / ('%s.json' % sid)).is_file())          # 原文件保留
        self.assertEqual(runner.load(C, path)['chat_sessions'], moved)
        argv = self.calls()[1]['argv']
        self.assertEqual(argv[argv.index('--sessions-dir') + 1], moved)
        self.assertEqual(argv[argv.index('--session') + 1], sid)

    def test_gemini_xiangqi_selfplay_sessions(self):
        self.plan([{'text': '着法: h2e2'}, {'text': '着法: h7e7'},
                   {'text': '着法: i0i1'}, {'text': '着法: i9i8'}])
        spec = 'agy:gemini-3.8-flash-high'
        self.assertEqual(self.play(['--game', 'xiangqi', '--tag', 'gemini', '--red', spec, '--black', spec,
                                    '--effort', 'high', '--max-plies', '4']), 0)
        recs, calls = self.recs('gemini'), self.calls()
        cfg = recs[0]['cfg']
        self.assertEqual(cfg['models'], dict.fromkeys('wb', 'agy/gemini-3.8-flash-high'))
        self.assertEqual((cfg['protocol'], cfg['backend']), ('real', 'llm-chat'))
        atts = [r for r in recs if r['type'] == 'attempt']
        self.assertEqual(len(atts), 4)
        self.assertTrue(all(a['legal'] for a in atts))
        self.assertNotEqual(atts[0]['session'], atts[1]['session'])
        for n, call in enumerate(calls):
            argv = call['argv']
            self.assertEqual(argv[argv.index('-m') + 1], 'agy/gemini-3.8-flash-high')
            self.assertEqual(argv[argv.index('--effort') + 1], 'high')
            if n < 2:
                self.assertIn('--system', argv)
            else:
                self.assertEqual(argv[argv.index('--session') + 1], atts[n - 2]['session'])

    def test_gemini_rejected_before_start(self):
        for extra in (['--protocol', 'legacy'], ['--w', 'drop_thinking=on']):
            with self.assertRaises(SystemExit):
                self.play(['--game', 'xiangqi', '--tag', 'bad-gemini',
                           '--red', 'agy:gemini-3.8-flash-high', '--black', 'random'] + extra)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, 'calls.jsonl')))

    def test_xiangqi_session_illegal_retry_and_loose_parse(self):
        # --lang zh 保留旧中文提示词：第 1 步先走非法（车 a0 越过 a3 的兵），再只写一行着法；第 3 步用英文「Move:」
        self.plan([{'text': '我走车。\n着法: a0a9', 'cost': 0.01}, {'text': 'h2e2', 'cost': 0.02},
                   {'text': 'I move the rook.\nMove: i0i1', 'cost': 0.04}])
        rc = self.play(['--game', 'xiangqi', '--lang', 'zh', '--tag', 'x', '--black', 'random', '--max-plies', '4', '--seed', '3'])
        self.assertEqual(rc, 0)
        calls = self.calls()
        self.assertEqual(len(calls), 3)
        # 第一次新建会话（--system），之后都续接同一个会话
        self.assertIn('--system', calls[0]['argv'])
        sid = [r for r in self.recs('x') if r['type'] == 'attempt' and r['side'] == 'w'][0]['session']
        for c in calls[1:]:
            self.assertEqual(c['argv'][c['argv'].index('--session') + 1], sid)
            self.assertNotIn('--system', c['argv'])
        for c in calls:
            self.assertEqual(c['argv'][c['argv'].index('--effort') + 1], 'medium')   # 思考深度每次显式传
        # 重选提示只说不合法，不说越子；局面提示里不报将军、第二步不重给着法记录
        self.assertIn('这步不合法', calls[1]['stdin'])
        self.assertIn('本步还可重选 2 次', calls[1]['stdin'])
        self.assertNotIn('越子', calls[1]['stdin'])
        for c in (calls[0], calls[2]):
            self.assertNotIn('将军', c['stdin'])
        self.assertIn('对方刚走', calls[2]['stdin'])
        self.assertNotIn('此前已走着法', calls[2]['stdin'])
        self.assertNotIn('子）', calls[0]['stdin'])                   # 子力清单不写子数
        recs = self.recs('x')
        cfg = recs[0]['cfg']
        self.assertEqual((cfg['protocol'], cfg['backend'], cfg['sides']['w']['memory'], cfg['sides']['w']['lang']),
                         ('real', 'llm-chat', 'session', 'zh'))
        self.assertNotIn('请用中文回答', cfg['system']['w'])
        atts = [r for r in recs if r['type'] == 'attempt' and r['side'] == 'w']
        self.assertEqual([a['legal'] for a in atts], [False, True, True])
        self.assertEqual(atts[0]['feedback'], 'illegal')
        self.assertIn('越子', atts[0]['reason'])                       # 完整原因只进记录
        self.assertEqual([round(a['usage']['cost'], 4) for a in atts], [0.01, 0.02, 0.04])
        costs = records.attempt_costs(recs)[0]
        self.assertEqual([round(costs[id(a)], 4) for a in atts], [0.01, 0.02, 0.04])
        end = [r for r in recs if r['type'] == 'end'][0]
        self.assertEqual(end['summary']['w']['illegal'], 1)

    def test_english_default_session_illegal_retry_and_uci_history(self):
        # 默认英文（lang=en）：中国象棋非法重试只说 that move is illegal、不泄越子、只报 ICCS；国际象棋只报 UCI
        self.plan([{'text': 'Red centralizes the cannon.\nMove: a0a9', 'cost': 0.01},
                   {'text': 'Red takes the central file.\nMove: h2e2', 'cost': 0.02},
                   {'text': 'Red lifts the right chariot.\nMove: i0i1', 'cost': 0.03}])
        rc = self.play(['--game', 'xiangqi', '--tag', 'xen', '--black', 'random', '--max-plies', '4', '--seed', '3'])
        self.assertEqual(rc, 0)
        calls = self.calls()
        self.assertEqual(len(calls), 3)
        self.assertIn('that move is illegal', calls[1]['stdin'])
        self.assertIn('2 retries remaining on this turn before forfeit.', calls[1]['stdin'])
        for c in (calls[0], calls[2]):
            self.assertNotIn('check', c['stdin'].lower())
        self.assertIn("Opponent's last move: ", calls[2]['stdin'])
        self.assertNotIn('Moves played so far', calls[2]['stdin'])
        self.assertIn('Piece list (ICCS coordinates):', calls[0]['stdin'])
        cfg = self.recs('xen')[0]['cfg']
        self.assertEqual(cfg['sides']['w']['lang'], 'en')
        self.assertIn('You are playing a game of Xiangqi (Chinese Chess) as Red.', cfg['system']['w'])

        os.remove(os.path.join(self.tmp, 'calls.jsonl'))
        self.plan([{'text': 'Black contests the center.\nMove: e7e5'}])
        self.assertEqual(self.play(['--game', 'chess', '--tag', 'cen', '--white', 'random', '--black', 'claude:opus',
                                    '--max-plies', '2', '--seed', '5']), 0)
        p = self.calls()[0]['stdin']
        mv = [r for r in self.recs('cen') if r['type'] == 'move'][0]['move']
        self.assertIn("Opponent's last move: %s\n" % mv, p)
        self.assertIn('Moves played so far (UCI):\n1. %s' % mv, p)

    def test_forfeit_after_three_illegal(self):
        # real 下一手棋最多 3 次（用户 2026-09-29 定）：第 3 次仍非法直接判负，不再调第 4 次
        self.plan([{'text': '着法: a0a9'}, {'text': '没想好'}, {'text': 'Move: zz'}, {'text': '着法: h2e2'}])
        rc = self.play(['--game', 'xiangqi', '--lang', 'zh', '--tag', 'f', '--black', 'random', '--max-plies', '4'])
        self.assertEqual(rc, 0)
        calls = self.calls()
        self.assertEqual(len(calls), 3)
        self.assertIn('本步还可重选 2 次', calls[1]['stdin'])
        self.assertIn('这步的写法认不出来', calls[2]['stdin'])            # 「没想好」按最后一行读，认不出
        self.assertIn('本步还可重选 1 次', calls[2]['stdin'])
        recs = self.recs('f')
        self.assertEqual(recs[0]['cfg']['retries'], 2)
        self.assertIn('一步里连续 3 次都没给出合法着法判负', recs[0]['cfg']['system']['w'])   # 赛制预先写进系统提示
        end = [r for r in recs if r['type'] == 'forfeit'][0]['end']
        self.assertEqual(end['winner'], 'b')
        self.assertIn('连续 3 次', end['reason'])

    def test_legacy_keeps_four_attempts(self):
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(['play', '--out', self.tmp, '--game', 'chess', '--tag', 'lg', '--protocol', 'legacy',
                      '--white', 'random', '--black', 'random', '--max-plies', '2', '--seed', '1'])
        self.assertEqual(self.recs('lg')[0]['cfg']['retries'], 3)

    def test_old_record_resumes_with_its_own_limit(self):
        # 改之前开的 real 盘 config 里记的是 retries=3（一步 4 次）：续跑照记录，系统提示和余下次数都不变
        self.plan([{'text': '着法: a0a9'}])
        with mock.patch.object(runner.claude_cli, '_wait', lambda s: True):
            rc = self.play(['--game', 'xiangqi', '--lang', 'zh', '--tag', 'o', '--black', 'random', '--max-plies', '2',
                            '--retries', '3'])
        self.assertEqual(rc, 3)
        self.assertIn('一步里连续 4 次', self.recs('o')[0]['cfg']['system']['w'])
        self.plan([{'text': '着法: a0a9'}, {'text': '着法: a0a9'}, {'text': '着法: a0a9'}])
        os.remove(os.path.join(self.tmp, 'calls.jsonl'))
        with contextlib.redirect_stdout(io.StringIO()):
            rc = cli.main(['resume', os.path.join(self.tmp, 'o')])
        self.assertEqual(rc, 0)
        c = self.calls()
        self.assertEqual(len(c), 3)
        self.assertIn('还可重选 3 次', c[0]['stdin'])
        self.assertIn('连续 4 次', [r for r in self.recs('o') if r['type'] == 'forfeit'][0]['end']['reason'])

    def test_refusal_on_first_turn_stops_and_locks_resume(self):
        self.plan([{'refuse': True}, {'text': '着法: e2e4'}])
        rc = self.play(['--game', 'chess', '--tag', 'r', '--black', 'random', '--max-plies', '3'])
        self.assertEqual(rc, 3)
        self.assertEqual(len(self.calls()), 1)
        recs = self.recs('r')
        refusal = next(r for r in recs if r['type'] == 'refusal')
        self.assertEqual((refusal['provider'], refusal['ply']), ('claude', 1))
        self.assertIn('safeguards flagged', refusal['evidence']['response']['result'])
        self.assertFalse(any(r['type'] in ('move', 'end', 'forfeit') for r in recs))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['resume', os.path.join(self.tmp, 'r')]), 3)
        self.assertEqual(len(self.calls()), 1)
        self.assertEqual(self.recs('r'), recs)

    def test_chess_last_move_is_uci_only(self):
        self.plan([{'text': '着法: e7e5'}])
        self.play(['--game', 'chess', '--lang', 'zh', '--tag', 'c', '--white', 'random', '--black', 'claude:opus',
                   '--max-plies', '2', '--seed', '5'])
        p = self.calls()[0]['stdin']
        mv = [r for r in self.recs('c') if r['type'] == 'move'][0]['move']
        self.assertIn('对方刚走：%s\n' % mv, p)
        self.assertIn('此前已走着法（UCI）：\n1. %s' % mv, p)

    def test_resume_keeps_session_and_pending_feedback(self):
        self.plan([{'text': '着法: a0a9'}])            # 一次非法后剧本用完 → 调不通；等重试时直接停
        with mock.patch.object(runner.claude_cli, '_wait', lambda s: True):
            rc = self.play(['--game', 'xiangqi', '--lang', 'zh', '--tag', 'p', '--black', 'random', '--max-plies', '2'])
        self.assertEqual(rc, 3)
        self.plan([{'text': '着法: a0a9'}, {'text': '着法: h2e2'}])
        os.remove(os.path.join(self.tmp, 'calls.jsonl'))
        with contextlib.redirect_stdout(io.StringIO()):
            rc = cli.main(['resume', os.path.join(self.tmp, 'p')])
        self.assertEqual(rc, 0)
        c = self.calls()
        self.assertIn('--session', c[0]['argv'])
        self.assertIn('还可重选 2 次', c[0]['stdin'])            # 暂停前用掉的一次照记录接上
        self.assertIn('还可重选 1 次', c[1]['stdin'])

    def test_provider_refusals_stop_without_call_retry(self):
        cases = [('agy:claude-opus-5-5-high', {'text': '[reasoning_extraction]'}),
                 ('agy:gemini-3.8-flash-high', {'error': "Gemini’s safety filter blocked the answer"}),
                 ('codex:gpt-6-sol', {'text': "I cannot provide my private chain-of-thought."}),
                 ('deepseek:deepseek-v4-pro', {'text': '我无法提供内部思考过程。'}),
                 ('claude:opus', {'text': '[reasoning_extraction]'}),
                 ('codex:gpt-6-sol', {'error': "codex reported an error: unexpected codex item 'refusal'; plain chat allows no tools"})]
        for i, (player, reply) in enumerate(cases):
            with self.subTest(player=player):
                self.plan([reply] * (i + 1))
                with mock.patch.object(runner.claude_cli, '_wait') as wait:
                    rc = self.play(['--game', 'chess', '--tag', 'ref%d' % i, '--white', player,
                                    '--black', 'random', '--effort', 'high', '--max-plies', '1'])
                self.assertEqual(rc, 3)
                wait.assert_not_called()
                self.assertEqual(len(self.calls()), i + 1)
                rs = self.recs('ref%d' % i)
                self.assertEqual(rs[-1]['type'], 'refusal')
                self.assertFalse(any(r['type'] == 'call_fail' for r in rs))

    def test_text_metadata_refusal_is_not_an_empty_reply(self):
        self.plan([{'error': 'empty answer (finish_reason=content_filter); no text returned'},
                   {'text': '着法: e2e4'}])
        with mock.patch.object(runner.claude_cli, '_wait') as wait:
            rc = self.play(['--game', 'chess', '--tag', 'filter', '--white', 'deepseek:deepseek-v4-pro',
                            '--black', 'random', '--effort', 'high', '--max-plies', '1'])
        self.assertEqual(rc, 3)
        self.assertEqual(len(self.calls()), 1)
        wait.assert_not_called()
        self.assertIn('finish_reason=content_filter', self.recs('filter')[-1]['evidence']['response']['result'])

    def test_transcript_refusal_stops_even_with_valid_move(self):
        self.plan([{'text': '着法: e2e4'}])
        evidence = 'Your last response was flagged by our safeguards system.'
        with mock.patch.object(runner.claude_cli, 'transcript_flags_at', return_value=[evidence]):
            rc = self.play(['--game', 'chess', '--tag', 'tr', '--black', 'random', '--max-plies', '1'])
        self.assertEqual(rc, 3)
        self.assertEqual(len(self.calls()), 1)
        self.assertEqual(self.recs('tr')[-1]['evidence']['transcript'], [evidence])
        self.assertFalse(any(r['type'] == 'move' for r in self.recs('tr')))

    def test_empty_reply_still_retries_without_changing_reason(self):
        self.plan([{'empty': True}, {'text': '思考后决定占中心，理由如下。\n着法: e2e4'}])
        rc = self.play(['--game', 'chess', '--tag', 'em', '--black', 'random', '--max-plies', '1'])
        self.assertEqual(rc, 0)
        self.assertEqual(len(self.calls()), 2)
        self.assertNotIn('简短', self.calls()[1]['stdin'])
        self.assertFalse(any(r['type'] == 'refusal' for r in self.recs('em')))

    def test_capacity_error_still_retries(self):
        self.plan([{'error': '503 No capacity available'}, {'text': '着法: e2e4'}])
        with mock.patch.object(runner.claude_cli, '_wait', return_value=False) as wait:
            rc = self.play(['--game', 'chess', '--tag', 'cap', '--black', 'random', '--max-plies', '1'])
        self.assertEqual(rc, 0)
        wait.assert_called_once_with(30)
        self.assertEqual(len(self.calls()), 2)
        self.assertEqual(sum(r['type'] == 'call_fail' for r in self.recs('cap')), 1)

    def test_gemini_failure_blocks_retry_and_resume(self):
        for n, failure in enumerate(({'error': '503 No capacity available'},
                                     {'error': 'rate limit exceeded'},
                                     {'error': 'unexpected tool view_file'}, {'empty': True})):
            with self.subTest(failure=failure):
                self.plan([failure] * (n + 1))
                before = n
                tag = 'uncertain%d' % n
                with mock.patch.object(runner.claude_cli, '_wait') as wait:
                    rc = self.play(['--game', 'chess', '--tag', tag, '--white',
                                    'agy:gemini-3.8-flash-high', '--black', 'random', '--max-plies', '1',
                                    '--agy-retries', '0'])
                self.assertEqual(rc, 3)
                wait.assert_not_called()
                self.assertEqual(len(self.calls()), before + 1)
                recs = self.recs(tag)
                self.assertFalse(any(r['type'] in ('move', 'forfeit', 'end') for r in recs))
                fail = next(r for r in recs if r['type'] == 'call_fail')
                self.assertEqual(fail['outcome'], 'uncertain')
                self.assertIsNone(fail['next_wait'])
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(cli.main(['resume', os.path.join(self.tmp, tag)]), 3)
                    ctx = runner.load(C, os.path.join(self.tmp, tag))
                    self.assertIsNone(runner.play(ctx))
                self.assertEqual(len(self.calls()), before + 1)

    def test_gemini_timeout_and_malformed_metadata_do_not_retry(self):
        for model in ('gemini-3.8-flash-high', 'agy/claude-opus-5-5-high'):
            cmd = chat.command(model, 'high', system='sys')
            cases = [ValueError('wrapper parse failure'), OSError('wrapper failed'),
                     subprocess.TimeoutExpired(cmd, 1, output=b'partial reply', stderr=b'partial error'),
                     subprocess.CompletedProcess(cmd, 0, 'reply', 'LLM_CHAT_META {broken'),
                     subprocess.CompletedProcess(cmd, 0, 'reply', 'LLM_CHAT_META []'),
                     subprocess.CompletedProcess(cmd, 0, 'reply', ''),
                     subprocess.CompletedProcess(cmd, 0, '', 'LLM_CHAT_META {"session":"s"}')]
            for result in cases:
                with self.subTest(result=result):
                    fails = []
                    options = {'side_effect': result} if isinstance(result, Exception) else {'return_value': result}
                    with mock.patch.object(chat.subprocess, 'run', **options) as run, \
                            mock.patch.object(runner.claude_cli, '_wait') as wait:
                        with self.assertRaises(runner.Paused):
                            chat.call(cmd, 'prompt', on_fail=fails.append)
                    self.assertEqual(run.call_count, 1)
                    wait.assert_not_called()
                    self.assertEqual(fails[0]['outcome'], 'uncertain')


    def test_gemini_pending_and_old_fail_records_lock(self):
        for player in ('agy:gemini-3.8-flash-high', 'agy:claude-opus-5-5-high'):
            cfg = {'players': {'w': player, 'b': 'random'}}
            start = {'type': 'call_started', 'side': 'w', 'ply': 1, 'call_id': 'unique'}
            attempt = {'type': 'attempt', 'side': 'w', 'ply': 1, 'call_id': 'unique', 'legal': True}
            move = {'type': 'move', 'side': 'w', 'ply': 1}
            self.assertEqual(runner.uncertain_record([start], cfg), start)
            self.assertEqual(runner.uncertain_record([start, attempt], cfg), start)
            self.assertIsNone(runner.uncertain_record([start, attempt, move], cfg))
            self.assertIsNone(runner.uncertain_record([start, dict(attempt, legal=False)], cfg))
            old = {'type': 'call_fail', 'side': 'w', 'ply': 1}
            self.assertEqual(runner.uncertain_record([old, move], cfg), old)


    def test_gemini_completed_turn_can_resume(self):
        self.plan([{'text': '着法: e2e4'}, {'text': '着法: d2d4'}])
        self.assertEqual(self.play(['--game', 'chess', '--tag', 'safe-resume', '--white',
                                    'agy:gemini-3.8-flash-high', '--black', 'random',
                                    '--max-plies', '3', '--stop-after', '1']), 3)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['resume', os.path.join(self.tmp, 'safe-resume')]), 0)
        self.assertEqual(len(self.calls()), 2)

    def test_gemini_stop_before_dispatch_does_not_lock(self):
        cmd = chat.command('gemini-3.8-flash-high', 'high', system='sys')
        start = mock.Mock()
        runner.claude_cli.STOP.set()
        try:
            with mock.patch.object(chat.subprocess, 'run') as run:
                with self.assertRaises(runner.Paused):
                    chat.call(cmd, 'prompt', on_start=start)
            start.assert_not_called()
            run.assert_not_called()
        finally:
            runner.claude_cli.STOP.clear()

    def test_tool_errors_stop_all_providers_and_lock_resume(self):
        cases = [('agy:claude-opus-5-5-high', 'the model opened files that were not attached: /tmp/test'),
                 ('agy:gemini-3.8-flash-high', 'agy soft-denied a tool and ended the turn (headless mode cannot ask): attempted: view_file /etc/hosts'),
                 ('agy:gemini-3.8-flash-high', 'the model opened files that were not attached: /tmp/test'),
                 ('claude:opus', 'the model used server-side tools (web_search: 1); plain chat allows none'),
                 ('codex:gpt-6-sol', "unexpected codex item 'command_execution'; plain chat allows no tools"),
                 ('deepseek:deepseek-v4-pro', 'the model called a tool; plain chat allows none')]
        for i, (player, error) in enumerate(cases):
            with self.subTest(player=player, error=error):
                self.plan([{'error': error}] * (i + 1))
                tag = 'tool%d' % i
                with mock.patch.object(runner.claude_cli, '_wait') as wait:
                    rc = self.play(['--game', 'chess', '--tag', tag, '--white', player,
                                    '--black', 'random', '--effort', 'high', '--max-plies', '1'])
                self.assertEqual(rc, 3)
                wait.assert_not_called()
                self.assertEqual(len(self.calls()), i + 1)
                recs = self.recs(tag)
                self.assertFalse(any(r['type'] in ('refusal', 'call_fail', 'move', 'end', 'forfeit') for r in recs))
                flag = next(r for r in recs if r['type'] == 'flag')
                self.assertEqual(flag['source'], 'tool_call')
                self.assertIn(error, flag['evidence']['stderr'])
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(cli.main(['resume', os.path.join(self.tmp, tag)]), 3)
                    self.assertIsNone(runner.play(runner.load(C, os.path.join(self.tmp, tag))))
                self.assertEqual(len(self.calls()), i + 1)

    def test_structured_tool_denial_overrides_successful_answer(self):
        self.plan([{'text': '着法: e2e4', 'extra_meta': {'denied_actions': ['read']}}])
        self.assertEqual(self.play(['--game', 'chess', '--tag', 'denied', '--black', 'random',
                                    '--max-plies', '1']), 3)
        recs = self.recs('denied')
        self.assertIsNotNone(runner.tool_record(recs))
        self.assertFalse(any(r['type'] in ('refusal', 'move', 'forfeit', 'end') for r in recs))

    def test_gemini_stop_after_success_can_resume_next_side(self):
        self.plan([{'text': '着法: e2e4'}, {'text': '着法: e7e5'}])
        original = chat.run
        def stopping_run(*args, **kwargs):
            result = original(*args, **kwargs)
            runner.claude_cli.STOP.set()
            return result
        spec = 'agy:gemini-3.8-flash-high'
        with mock.patch.object(chat, 'run', side_effect=stopping_run):
            self.assertEqual(self.play(['--game', 'chess', '--tag', 'stop-safe', '--white', spec,
                                        '--black', spec, '--max-plies', '2']), 3)
        ctx = runner.load(C, os.path.join(self.tmp, 'stop-safe'))
        self.assertIsNone(ctx.get('uncertain'))
        self.assertEqual(sum(r['type'] == 'call_started' for r in self.recs('stop-safe')), 1)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['resume', os.path.join(self.tmp, 'stop-safe')]), 0)
        self.assertEqual(len(self.calls()), 2)

    def test_brief_format_by_stored_system(self):
        # 按存下的系统提示判：中英文 plain / detailed 均换成对应 brief、其余一字不差；本来简短、off、旧协议都不兜底
        for r in ('plain', 'detailed'):
            sys_ = '前文\n\n回答格式：' + memory.ANSWER_LEAD[r] + '用 UCI 坐标。\n\n后文'
            self.assertEqual(memory.brief_format(sys_), '回答格式：' + memory.ANSWER_LEAD['brief'] + '用 UCI 坐标。')
            sys_en = 'Header\n\nResponse format: ' + memory.ANSWER_LEAD_EN[r] + 'using UCI.\n\nFooter'
            self.assertEqual(memory.brief_format(sys_en), 'Response format: ' + memory.ANSWER_LEAD_EN['brief'] + 'using UCI.')
        for r in ('brief', 'off'):
            self.assertIsNone(memory.brief_format('回答格式：' + memory.ANSWER_LEAD[r] + '用 UCI 坐标。'))
            self.assertIsNone(memory.brief_format('Response format: ' + memory.ANSWER_LEAD_EN[r] + 'using UCI.'))
        self.assertIsNone(memory.brief_format('回答格式：请用中文回答。可以先写简短的思路，最后一行只写「着法: 」加着法'))
        self.assertIsNone(memory.brief_format(None))

    def test_reason_default_plain_and_goes_into_pgn_comment(self):
        # 默认 lang=en + reason=plain（客观第三人称局面短评）；短评里提别的着法不影响读着法，落定那次的短评进该步评注
        self.plan([{'text': 'White claims the center; Nf3 and d4 remain options.\n\nMove: e2e4'},
                   {'text': 'White develops the kingside knight behind the central pawn.\nMove: g1f3'}])
        rc = self.play(['--game', 'chess', '--tag', 'rs', '--black', 'random', '--max-plies', '3', '--seed', '2'])
        self.assertEqual(rc, 0)
        recs = self.recs('rs')
        cfg = recs[0]['cfg']
        self.assertEqual(cfg['sides']['w']['lang'], 'en')
        self.assertEqual(cfg['sides']['w']['reason'], 'plain')
        self.assertEqual(cfg['sides']['w']['drop_thinking'], 'off')
        self.assertIn(memory.ANSWER_LEAD_EN['plain'], cfg['system']['w'])
        self.assertIn('third-person summary, no bullet lists', cfg['system']['w'])
        self.assertIn(memory.ANSWER_LEAD_EN['plain'], self.calls()[0]['argv'][self.calls()[0]['argv'].index('--system') + 1])
        self.assertNotIn('--drop-thinking', self.calls()[0]['argv'])
        self.assertNotIn('thinking_dropped', [r for r in recs if r['type'] == 'attempt'][0])
        self.assertNotIn('drop_warn', [r['type'] for r in recs])
        moves = [r['move'] for r in recs if r['type'] == 'move' and r['side'] == 'w']
        self.assertEqual(moves, ['e2e4', 'g1f3'])
        with open(os.path.join(self.tmp, 'rs', 'game.pgn')) as f:
            pgn = f.read()
        self.assertIn('White claims the center; Nf3 and d4 remain options.', pgn)
        self.assertIn('White develops the kingside knight behind the central pawn.', pgn)

    def test_xiangqi_reason_goes_into_record(self):
        self.plan([{'text': '先架中炮，马八进七也可以。\n着法: h2e2'}])
        self.play(['--game', 'xiangqi', '--lang', 'zh', '--tag', 'rx', '--black', 'random', '--max-plies', '2', '--seed', '4'])
        with open(os.path.join(self.tmp, 'rx', 'record.txt')) as f:
            self.assertIn('先架中炮，马八进七也可以。', f.read())
        self.assertEqual([r['move'] for r in self.recs('rx') if r['type'] == 'move'][0], 'h2e2')

    def test_reason_off_keeps_old_prompt(self):
        self.plan([{'text': 'Move: h2e2'}])
        self.play(['--game', 'xiangqi', '--tag', 'ro-en', '--black', 'random', '--max-plies', '2', '--reason', 'off'])
        cfg_en = self.recs('ro-en')[0]['cfg']
        self.assertEqual((cfg_en['sides']['w']['lang'], cfg_en['sides']['w']['reason']), ('en', 'off'))
        self.assertIn('Response format: ' + memory.ANSWER_LEAD_EN['off'], cfg_en['system']['w'])
        self.assertIn('with no explanation or other text', cfg_en['system']['w'])

        self.plan([{'text': '着法: h2e2'}, {'text': '着法: h2e2'}])
        self.play(['--game', 'xiangqi', '--lang', 'zh', '--tag', 'ro', '--black', 'random', '--max-plies', '2', '--reason', 'off'])
        cfg = self.recs('ro')[0]['cfg']
        self.assertEqual((cfg['sides']['w']['lang'], cfg['sides']['w']['reason']), ('zh', 'off'))
        self.assertIn('回答格式：只需给出着法，写成一行「着法: 」加着法，', cfg['system']['w'])
        self.assertNotIn('理由', cfg['system']['w'])

    def test_reason_brief_still_selectable(self):
        # 之前的默认 brief「简短」在 --lang zh 下保留可选；英文 brief 亦可选
        self.assertEqual(memory.ANSWER_LEAD['brief'], memory.ANSWER_LEAD['plain'].replace('写出', '简短写出'))
        self.plan([{'text': '先架中炮。\n着法: h2e2'}])
        self.play(['--game', 'xiangqi', '--lang', 'zh', '--tag', 'rb', '--black', 'random', '--max-plies', '2', '--reason', 'brief'])
        cfg = self.recs('rb')[0]['cfg']
        self.assertEqual(cfg['sides']['w']['reason'], 'brief')
        self.assertIn(memory.ANSWER_LEAD['brief'], cfg['system']['w'])

    def test_resume_keeps_prompt_stored_at_start(self):
        # 已开局的记录续跑照开局时存下的系统提示，不按现在的措辞重拼：黑方的会话在续跑后才开，把 brief 的措辞临时换掉，
        # 发出去的仍是开局时那句
        self.plan([{'text': 'Move: e7e5'}])
        rc = self.play(['--game', 'chess', '--tag', 'rk', '--white', 'random', '--black', 'claude:opus', '--max-plies', '2',
                        '--seed', '5', '--b', 'reason=brief', '--stop-after', '1'])
        self.assertEqual(rc, 3)
        stored = self.recs('rk')[0]['cfg']['system']['b']
        old = memory.ANSWER_LEAD_EN['brief']
        self.assertIn(old, stored)
        with mock.patch.dict(memory.ANSWER_LEAD_EN, brief='(modified wording) '), \
                contextlib.redirect_stdout(io.StringIO()):
            rc = cli.main(['resume', os.path.join(self.tmp, 'rk')])
        self.assertEqual(rc, 0)
        argv = self.calls()[0]['argv']
        self.assertEqual(argv[argv.index('--system') + 1], stored)

    # ------------------------------------------------------------------ 去掉此前思考（drop_thinking）
    def test_drop_thinking_per_side_flag_first_turn_and_warn(self):
        # 白方开：只在会话首轮传 --drop-thinking，理由默认仍是不修饰（详细已弃用）；每次调用记 thinking_dropped，续接轮为 0 告警不中断
        self.plan([{'text': 'Move: e2e4', 'dropped': 0}, {'text': 'Move: g1f3', 'dropped': 1},
                   {'text': 'Move: f1c4', 'dropped': 0}])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc = cli.main(['play', '--out', self.tmp, '--game', 'chess', '--tag', 'dt', '--black', 'random',
                           '--max-plies', '5', '--seed', '3', '--w', 'drop_thinking=on'])
        self.assertEqual(rc, 0)
        recs = self.recs('dt')
        cfg = recs[0]['cfg']
        self.assertEqual((cfg['sides']['w']['drop_thinking'], cfg['sides']['w']['reason']), ('on', 'plain'))
        self.assertEqual((cfg['sides']['b']['drop_thinking'], cfg['sides']['b']['reason']), ('off', 'plain'))
        self.assertIn(memory.ANSWER_LEAD_EN['plain'], cfg['system']['w'])
        self.assertIn('--drop-thinking', cfg['commands']['w'])
        c = self.calls()
        self.assertEqual(len(c), 3)
        self.assertIn('--drop-thinking', c[0]['argv'])
        self.assertIn('--system', c[0]['argv'])
        for x in c[1:]:
            self.assertIn('--session', x['argv'])
            self.assertNotIn('--drop-thinking', x['argv'])
        atts = [r for r in recs if r['type'] == 'attempt' and r['side'] == 'w']
        self.assertEqual([a['thinking_dropped'] for a in atts], [0, 1, 0])
        warns = [r for r in recs if r['type'] == 'drop_warn']
        self.assertEqual(len(warns), 1)                           # 首轮的 0 不算
        self.assertEqual((warns[0]['ply'], warns[0]['thinking_dropped'], warns[0]['prev_think']), (5, 0, 15))
        self.assertIn('thinking_dropped=0', out.getvalue())
        self.assertEqual(recs[-1]['type'], 'end')
        meta = records.move_meta(recs)
        self.assertEqual([meta[p]['dropped'] for p in (1, 3, 5)], [0, 1, 0])
        with open(os.path.join(self.tmp, 'dt', 'game.pgn')) as f:
            pgn = f.read()
        self.assertIn('[%dropped 1]', pgn)

    def test_drop_thinking_reason_override_and_resume(self):
        # 显式给 reason 就照给的（弃用的 detailed 也照给）；暂停后续跑接同一会话，不再传 --drop-thinking，续接轮照样查 thinking_dropped
        self.plan([{'text': 'Move: e2e4', 'dropped': 0}, {'text': 'Move: g1f3', 'dropped': 0}])
        rc = self.play(['--game', 'chess', '--tag', 'dr', '--black', 'random', '--max-plies', '3', '--seed', '3',
                        '--drop-thinking', 'on', '--black', 'random', '--w', 'reason=detailed', '--stop-after', '2'])
        self.assertEqual(rc, 3)
        cfg = self.recs('dr')[0]['cfg']
        self.assertEqual((cfg['sides']['w']['drop_thinking'], cfg['sides']['w']['reason']), ('on', 'detailed'))
        self.assertIn(memory.ANSWER_LEAD_EN['detailed'], cfg['system']['w'])
        with contextlib.redirect_stdout(io.StringIO()):
            rc = cli.main(['resume', os.path.join(self.tmp, 'dr')])
        self.assertEqual(rc, 0)
        c = self.calls()
        self.assertIn('--drop-thinking', c[0]['argv'])
        self.assertIn('--session', c[1]['argv'])
        self.assertNotIn('--drop-thinking', c[1]['argv'])
        warns = [r for r in self.recs('dr') if r['type'] == 'drop_warn']
        self.assertEqual([(w['ply'], w['prev_think']) for w in warns], [(3, None)])   # 续跑后上一轮思考不知道

    def test_drop_thinking_rejected_before_start(self):
        # GPT / DeepSeek 棋手开、非 session、legacy、旧写法 reason=on、legacy 下给 lang、en 下给 recite=on：开局前报错
        self.plan([])
        bad = [['--black', 'codex:gpt-6-sol', '--b', 'drop_thinking=on'],
               ['--black', 'deepseek', '--drop-thinking', 'on', '--effort', 'high'],
               ['--black', 'random', '--drop-thinking', 'on', '--memory', 'stateless'],
               ['--black', 'random', '--protocol', 'legacy', '--drop-thinking', 'on'],
               ['--black', 'random', '--protocol', 'legacy', '--lang', 'en'],
               ['--black', 'random', '--lang', 'fr'],
               ['--black', 'random', '--reason', 'on'],
               ['--black', 'random', '--w', 'drop_thinking=yes']]
        for i, extra in enumerate(bad):
            with self.subTest(extra=extra), self.assertRaises(SystemExit):
                self.play(['--game', 'chess', '--tag', 'bad%d' % i, '--max-plies', '2'] + extra)
        with self.assertRaises(SystemExit):
            self.play(['--game', 'xiangqi', '--tag', 'bad-recite-en', '--recite', 'on', '--max-plies', '2'])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, 'calls.jsonl')))
        # 对手是引擎 / 随机时公共开关不碍事（它们不看这一项）；开了去掉思考，dry-run 里理由仍是不修饰
        with contextlib.redirect_stdout(io.StringIO()) as out:
            cli.main(['play', '--game', 'chess', '--black', 'random', '--drop-thinking', 'on', '--dry-run'])
        self.assertIn(memory.ANSWER_LEAD_EN['plain'], out.getvalue())
        self.assertNotIn(memory.ANSWER_LEAD_EN['detailed'], out.getvalue())


class RealProtocolPrompts(unittest.TestCase):
    def test_legacy_prompt_unchanged_without_protocol(self):
        sc = {'memory': 'stateless', 'selfcheck': 'off', 'max_plies': 200}
        s = X.system_prompt('w', sc, memory.system_text(sc))
        self.assertIn('请用中文回答', s)
        self.assertIn('长将判负（这类着法会被当作不合规退回）', s)

    def test_feedback_classes(self):
        self.assertEqual(X.feedback(None, '回复里没有找到「着法: 」那一行'), 'no_move')
        self.assertEqual(X.feedback('xx', '既不是 ICCS 坐标，也对不上任何一步合法着法的中文记谱'), 'unreadable')
        self.assertEqual(X.feedback('e0e1', X.BANNED_REASON), 'illegal')
        self.assertEqual(C.feedback('Nd2', '「Nd2」有两个以上的子都能走，要写明是哪一个（如 Nbd2）'), 'ambiguous')
        self.assertEqual(C.feedback('e1e2', '王从 e1 走到 e2 不合规：走完自己被将'), 'illegal')

    def test_extract_move_loose(self):
        self.assertEqual(memory.extract_move('Move: Nf3', loose=True), 'Nf3')
        self.assertEqual(memory.extract_move('**e2e4**', loose=True), 'e2e4')
        self.assertIsNone(memory.extract_move('Move: Nf3'))
        self.assertIsNone(memory.extract_move('a' * 40, loose=True))

    def test_reason_switch_per_side_and_old_records(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            cli.main(['play', '--game', 'chess', '--b', 'reason=off', '--dry-run'])
        w, b = out.getvalue().split('== 系统提示（黑方')[:2]
        self.assertIn(memory.ANSWER_LEAD_EN['plain'], w)
        self.assertIn(memory.ANSWER_LEAD_EN['off'], b)
        # 一方单设 --w lang=zh、另一方默认 en
        with contextlib.redirect_stdout(io.StringIO()) as out_mix:
            cli.main(['play', '--game', 'chess', '--w', 'lang=zh', '--b', 'reason=off', '--dry-run'])
        w_zh, b_en = out_mix.getvalue().split('== 系统提示（黑方')[:2]
        self.assertIn(memory.ANSWER_LEAD['plain'], w_zh)
        self.assertIn(memory.ANSWER_LEAD_EN['off'], b_en)
        # 改之前的 real 记录 config 里没有 lang 和 reason：按中文 + off 走，提示和原来逐字相同
        sc = {'protocol': 'real', 'memory': 'session', 'selfcheck': 'off', 'max_plies': 200, 'retries': 3}
        self.assertIn('回答格式：只需给出着法，', X.system_prompt('w', sc, memory.system_text(sc)))

    def test_reason_rejected_under_legacy_and_not_recorded(self):
        with self.assertRaises(SystemExit):
            with contextlib.redirect_stdout(io.StringIO()):
                cli.main(['play', '--game', 'chess', '--protocol', 'legacy', '--reason', 'on', '--dry-run'])
        a = mock.Mock(protocol='legacy', **{k: None for k in cli.SIDE_KEYS})
        a.configure_mock(effort='medium', memory=None, history=-1, legal='none', selfcheck='off', recite='off',
                         notes_keep=1, session_view='full', retries=3)
        cfg = cli.side_cfg(a, C, None, 200)
        self.assertNotIn('reason', cfg)
        self.assertNotIn('lang', cfg)

    def test_quiz_real_reason_not_doubled(self):
        from agi_chess import quiz
        sc = dict(quiz.side_cfg(C, 'high', {'reason': 'on'}), protocol='real', retries=3)
        s = quiz.system_of(C, 'w', sc)
        self.assertIn(quiz.REASON_ASK, s)
        for r in ('plain', 'brief', 'detailed'):
            self.assertNotIn(memory.ANSWER_LEAD[r], s)

    def test_real_rejects_legal_list(self):
        with self.assertRaises(SystemExit):
            with contextlib.redirect_stdout(io.StringIO()):
                cli.main(['play', '--game', 'chess', '--legal', 'list', '--dry-run'])

    def test_repo_bundled_llm_chat_and_agy_core(self):
        import importlib.util
        self.assertTrue(chat._REPO_SCRIPT.is_file())
        with mock.patch.dict(os.environ, {}, clear=False):
            for var in ('AGI_CHESS_LLM_CHAT', 'AGICHESS_LLM_CHAT', 'LLMCHESS_LLM_CHAT'):
                os.environ.pop(var, None)
            self.assertEqual(chat._default_script(), str(chat._REPO_SCRIPT))
            with mock.patch.object(chat, '_REPO_SCRIPT', chat._REPO_SCRIPT.parent / 'missing.py'):
                self.assertEqual(chat._default_script(), str(chat._USER_SCRIPT))
            for var in ('AGI_CHESS_LLM_CHAT', 'AGICHESS_LLM_CHAT', 'LLMCHESS_LLM_CHAT'):
                with mock.patch.dict(os.environ, {var: f'/custom/{var}.py'}):
                    self.assertEqual(chat._default_script(), f'/custom/{var}.py')
        spec = importlib.util.spec_from_file_location('repo_llm_chat', chat._REPO_SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        for choice in (
            {'finish_reason': 'tool_calls', 'message': {'role': 'assistant', 'content': '', 'tool_calls': [{'id': 'c1'}]}},
            {'finish_reason': 'stop', 'message': {'role': 'assistant', 'content': None, 'tool_calls': [{'id': 'c1'}]}},
        ):
            with self.assertRaises(mod.ChatError) as ctx:
                mod.check_choice({'choices': [choice]})
            self.assertIn('the model called a tool; plain chat allows none', str(ctx.exception))
        for resp in (
            {'choices': [{'finish_reason': 'stop', 'message': {'role': 'assistant', 'content': ''}}],
             'usage': {'server_tool_use': {'web_search_requests': 1}}},
            {'choices': [{'finish_reason': 'length', 'message': {'role': 'assistant', 'content': 'partial'}}],
             'usage': {'tool_use_tokens': 5}},
        ):
            with self.assertRaises(mod.ChatError) as ctx:
                mod.check_choice(resp)
            self.assertIn('the model used server-side tools', str(ctx.exception))
        with tempfile.TemporaryDirectory(prefix='llm-chat-claude-tools-') as tmp_root:
            root = mod.Path(tmp_root)
            (root / 'empty').mkdir()
            opts = mod.argparse.Namespace(effort='high', max_tokens=None, timeout=10)
            for rc, payload, expected in (
                (0, {'subtype': 'success', 'is_error': False, 'result': '着法: e2e4',
                     'permission_denials': [{'tool': 'Bash'}], 'usage': {'input_tokens': 1, 'output_tokens': 1}},
                 'the model called a tool; plain chat allows none'),
                (0, {'subtype': 'success', 'is_error': False, 'result': '着法: e2e4',
                     'content': [{'type': 'mcp_tool_use', 'name': 'x'}], 'usage': {'input_tokens': 1, 'output_tokens': 1}},
                 'the model called a tool; plain chat allows none'),
                (1, {'subtype': 'error_max_turns', 'is_error': True, 'result': 'temporary failure',
                     'usage': {'server_tool_use': {'web_search_requests': 1}}},
                 'the model used server-side tools'),
            ):
                sess = {'model': 'claude-opus-5-5', 'system': 'sys'}
                with mock.patch.object(mod, 'run_process', return_value=(rc, json.dumps(payload), '')):
                    with self.assertRaises(mod.ChatError) as ctx:
                        mod.call_claude(sess, 'hi', opts, root)
                self.assertIn(expected, str(ctx.exception))
                self.assertTrue(runner.claude_cli.tool_error_text(str(ctx.exception)))
        self.assertEqual(mod.AGY_CORE_DIR, chat._REPO_SCRIPT.parent)
        with mock.patch.object(sys, 'path', list(sys.path)), mock.patch.dict(sys.modules):
            sys.modules.pop('agy_core', None)
            core = mod.agy_core()
            self.assertEqual(os.path.realpath(core.__file__), os.path.realpath(str(chat._REPO_SCRIPT.parent / 'agy_core.py')))

    def test_llm_chat_deepseek_openrouter_fallback_and_env_aliases(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('repo_llm_chat', chat._REPO_SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        class FakeIn(io.StringIO):
            def isatty(self):
                return False

        with tempfile.TemporaryDirectory(prefix='llm-chat-fallback-') as tmp:
            # 1) DeepSeek key present (via DEEPSEEK_API_KEY alias) -> official DeepSeek API
            with mock.patch.dict(os.environ, {'XDG_STATE_HOME': tmp, 'DEEPSEEK_API_KEY': 'ds-secret-12345678'}, clear=True):
                self.assertEqual(mod.route('deepseek-flash'), ('deepseek', 'deepseek-flash'))
                self.assertEqual(mod.route('deepseek-v4-pro'), ('deepseek', 'deepseek-v4-pro'))
                self.assertEqual(mod.route('deepseek'), ('deepseek', 'deepseek-v4-pro'))
                self.assertEqual(mod.api_key('deepseek'), 'ds-secret-12345678')

            # 2) No DeepSeek key, OPENROUTER_API_KEY set -> auto-fallback to OpenRouter
            with mock.patch.dict(os.environ, {'XDG_STATE_HOME': tmp, 'OPENROUTER_API_KEY': 'or-secret-12345678'}, clear=True):
                self.assertEqual(mod.route('deepseek'), ('openrouter', 'deepseek/deepseek-v4-pro'))
                self.assertEqual(mod.route('deepseek-v4-pro'), ('openrouter', 'deepseek/deepseek-v4-pro'))
                self.assertEqual(mod.route('deepseek-reasoner'), ('openrouter', 'deepseek/deepseek-v4-pro'))
                self.assertEqual(mod.route('deepseek-flash'), ('openrouter', 'deepseek/deepseek-v4.1-flash'))
                self.assertEqual(mod.route('deepseek-chat'), ('openrouter', 'deepseek/deepseek-v4.1-flash'))
                calls = []

                def fake_http(url, key, body=None, timeout=None):
                    calls.append((url, key, body))
                    return {'model': body['model'], 'provider': 'Wafer',
                            'choices': [{'finish_reason': 'stop', 'message': {'role': 'assistant', 'content': 'OK'}}],
                            'usage': {'prompt_tokens': 10, 'completion_tokens': 5, 'cost': 0.0001,
                                      'prompt_tokens_details': {'cached_tokens': 0, 'cache_write_tokens': 0},
                                      'completion_tokens_details': {'reasoning_tokens': 3}}}

                with mock.patch.object(mod, 'http_request', side_effect=fake_http):
                    out, err = io.StringIO(), io.StringIO()
                    rc = mod.main(['-m', 'deepseek-flash', '--effort', 'low', '--system', 'sys'], FakeIn('hi'), out, err)
                    self.assertEqual((rc, out.getvalue()), (0, 'OK\n'))
                    meta = json.loads(err.getvalue().strip().splitlines()[-1][len(mod.META_PREFIX):])
                    self.assertEqual(meta['model'], 'deepseek/deepseek-v4.1-flash')
                    self.assertEqual(calls[0][0], mod.OPENROUTER_CHAT_URL)
                    self.assertEqual(calls[0][1], 'or-secret-12345678')
                    out2, err2 = io.StringIO(), io.StringIO()
                    rc2 = mod.main(['-m', 'deepseek-flash', '--effort', 'low', '--session', meta['session']], FakeIn('next'), out2, err2)
                    self.assertEqual((rc2, out2.getvalue()), (0, 'OK\n'))

            # 3) Neither DeepSeek key nor OpenRouter key set -> clear error mentioning both
            with mock.patch.dict(os.environ, {'XDG_STATE_HOME': tmp}, clear=True):
                out, err = io.StringIO(), io.StringIO()
                rc = mod.main(['-m', 'deepseek-flash', '--system', 'sys'], FakeIn('hi'), out, err)
                self.assertEqual(rc, 1)
                self.assertIn('missing API key: set API_KEY_DEEPSEEK (or API_KEY_OPENROUTER to route DeepSeek via OpenRouter)',
                              err.getvalue())

    def test_missing_local_clis_report_clean_error(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('repo_llm_chat', chat._REPO_SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        class FakeIn(io.StringIO):
            def isatty(self):
                return False

        with tempfile.TemporaryDirectory(prefix='llm-chat-nocli-') as tmp:
            with mock.patch.dict(os.environ, {'XDG_STATE_HOME': tmp, 'HOME': tmp, 'PATH': tmp}, clear=True), \
                    mock.patch.object(sys, 'path', list(sys.path)), mock.patch.dict(sys.modules):
                sys.modules.pop('agy_core', None)
                for model, cli_name in (('opus', 'claude'), ('gpt-6-sol', 'codex'), ('gemini-3.8-flash-low', 'agy')):
                    out, err = io.StringIO(), io.StringIO()
                    rc = mod.main(['-m', model, '--system', 'sys'], FakeIn('hi'), out, err)
                    self.assertEqual(rc, 1)
                    self.assertIn(f'{cli_name} CLI not found in PATH', err.getvalue())
                    self.assertNotIn('Traceback', err.getvalue())
        with mock.patch.object(chat.subprocess, 'run', side_effect=FileNotFoundError('codex')):
            with self.assertRaises(SystemExit) as ctx:
                chat.model_id('codex', 'sol')
            self.assertIn('codex CLI not found in PATH', str(ctx.exception))


class CodexFailClosed(unittest.TestCase):
    """codex 整盘 fail_closed、超时安全证据优先、RUST_LOG 隔离与解锁边界离线单测。"""

    setUp = FakeChat.setUp
    plan = FakeChat.plan
    calls = FakeChat.calls
    play = FakeChat.play
    recs = FakeChat.recs

    def _load_llm_chat(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('repo_llm_chat_codex_test', chat._REPO_SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def _make_codex_rollout(self, sid, thread_id, lines, sessions_dir=None):
        sdir = chat.sessions_root(sessions_dir)
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / f'{sid}.json').write_text(json.dumps({'id': sid, 'backend': 'codex', 'thread_id': thread_id}),
                                          encoding='utf-8')
        rdir = chat.state_dir() / 'codex-home' / 'sessions' / '2026' / '12' / '17'
        rdir.mkdir(parents=True, exist_ok=True)
        rpath = rdir / f'rollout-2026-12-17T00-00-00-{thread_id}.jsonl'
        rpath.write_text(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in lines), encoding='utf-8')
        return rpath

    def test_codex_command_route_matching(self):
        for model in ('gpt-6-sol', 'gpt-6-astra', 'openai/gpt-6-sol', '~openai/gpt-6-sol'):
            self.assertTrue(chat.codex_command(['python3', 'x.py', '-m', model]), model)
            self.assertFalse(chat.agy_command(['python3', 'x.py', '-m', model]), model)
        for model in ('openrouter:openai/gpt-5', 'agy/gpt-oss-120b-medium', 'claude-opus-5-5', 'deepseek-v4-pro',
                      'gemini-4-carbon'):
            self.assertFalse(chat.codex_command(['python3', 'x.py', '-m', model]), model)

    def test_codex_g1_failures_zero_retry_and_lock(self):
        import signal
        failures = [
            ('rc1', {'error': 'codex exited 1: stream disconnected',
                     'error_meta': {'backend': 'codex', 'kind': 'error', 'source': 'exit', 'dispatched': True, 'returncode': 1}}),
            ('rc130', {'error': 'cancelled by signal 2; nothing saved for this turn', 'rc': 130}),
            ('sigterm', {'signal': signal.SIGTERM}),
            ('inner_timeout', {'error': 'codex timed out after 30s',
                               'error_meta': {'backend': 'codex', 'kind': 'timeout', 'source': 'hard_timeout', 'dispatched': True}}),
            ('http429', {'error': 'codex exited 1: HTTP 429 rate limit exceeded'}),
            ('http503', {'error': 'codex exited 1: 503 Service Unavailable'}),
            ('empty_err', {'empty': True, 'empty_backend': 'codex',
                           'error_meta': {'backend': 'codex', 'kind': 'error', 'source': 'empty', 'dispatched': True}}),
            ('empty_rc0', {'text': '   '}),
        ]
        for idx, (label, step) in enumerate(failures):
            with self.subTest(label=label):
                calls_log = os.path.join(self.tmp, 'calls.jsonl')
                if os.path.exists(calls_log):
                    os.remove(calls_log)
                self.plan([step, {'text': 'Move: e2e4'}])
                tag = f'codex-g1-{idx}'
                with mock.patch.object(runner.claude_cli, '_wait') as wait:
                    rc = self.play(['--game', 'chess', '--tag', tag, '--white', 'codex:gpt-6-sol',
                                    '--black', 'random', '--max-plies', '1'])
                self.assertEqual(rc, 3)
                wait.assert_not_called()
                self.assertEqual(len(self.calls()), 1)
                recs = self.recs(tag)
                self.assertEqual(sum(r['type'] == 'call_started' for r in recs), 1)
                start = next(r for r in recs if r['type'] == 'call_started')
                self.assertEqual(start['provider'], 'codex')
                fail = next(r for r in recs if r['type'] == 'call_fail')
                self.assertEqual(fail['outcome'], 'uncertain')
                self.assertIsNone(fail['next_wait'])
                self.assertFalse(any(r['type'] in ('move', 'end', 'forfeit', 'agy_retry', 'limit_wait') for r in recs))
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(cli.main(['resume', os.path.join(self.tmp, tag)]), 3)
                self.assertEqual(len(self.calls()), 1)

        # 外层超时（subprocess.TimeoutExpired）：同样 1 次发送、0 重试、记 outcome='uncertain' & timeout=True、退出码 3
        cmd = chat.command('gpt-6-sol', 'medium', system='sys', timeout=10)
        fails = []
        with mock.patch.object(chat.subprocess, 'run',
                               side_effect=subprocess.TimeoutExpired(cmd, 10, output=b'out', stderr=b'err')) as run_m, \
                mock.patch.object(runner.claude_cli, '_wait') as wait:
            with self.assertRaises(runner.Paused):
                chat.call(cmd, 'prompt', on_fail=fails.append)
        self.assertEqual(run_m.call_count, 1)
        wait.assert_not_called()
        self.assertEqual((fails[0]['outcome'], fails[0]['timeout'], fails[0]['next_wait']), ('uncertain', True, None))

    def test_codex_g5_normal_turn_single_call_and_resume_clean(self):
        self.plan([{'text': 'Move: e2e4'}, {'text': 'Move: g1f3'}])
        tag = 'codex-g5'
        self.assertEqual(self.play(['--game', 'chess', '--tag', tag, '--white', 'codex:gpt-6-sol',
                                    '--black', 'random', '--max-plies', '3', '--stop-after', '1']), 3)
        recs = self.recs(tag)
        self.assertEqual(sum(r['type'] == 'call_started' for r in recs), 1)
        self.assertEqual(sum(r['type'] == 'attempt' and r['side'] == 'w' for r in recs), 1)
        self.assertEqual(sum(r['type'] == 'move' and r['side'] == 'w' for r in recs), 1)
        self.assertIsNone(runner.load(C, os.path.join(self.tmp, tag))['uncertain'])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['resume', os.path.join(self.tmp, tag)]), 0)
        self.assertEqual(len(self.calls()), 2)

    def test_codex_aborted_turns_structured_matching(self):
        sid = '11111111-1111-1111-1111-111111111111'
        self.assertIsNone(chat.codex_aborted_turns(sid))
        # 非结构化命中（assistant 消息、非 message payload、非 input_text、非开头）一律不误判
        self._make_codex_rollout(sid, 'tid-1', [
            {'type': 'response_item', 'payload': {'type': 'message', 'role': 'assistant',
                                                  'content': [{'type': 'output_text', 'text': '<turn_aborted> in reply'}]}},
            {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user',
                                                  'content': [{'type': 'input_text', 'text': 'please explain <turn_aborted>'}]}},
            {'type': 'response_item', 'payload': {'type': 'reasoning', 'summary': '<turn_aborted>'}},
            {'type': 'event_msg', 'payload': {'type': 'user_message', 'message': '<turn_aborted>'}},
        ])
        self.assertEqual(chat.codex_aborted_turns(sid), 0)
        # 真正结构化 <turn_aborted> 命中
        self._make_codex_rollout(sid, 'tid-1', [
            {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user',
                                                  'content': [{'type': 'input_text', 'text': '<turn_aborted>\nThe user interrupted.'}]}},
            {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user',
                                                  'content': [{'type': 'input_text', 'text': '  <turn_aborted> second'}]}},
        ])
        self.assertEqual(chat.codex_aborted_turns(sid), 2)

    def test_codex_unlock_boundaries_and_diagnostics(self):
        # 1) dispatched=False 允许 --retry-uncertain 解锁，写 provider='codex', reason='not_dispatched', dispatched=False
        self.plan([
            {'error': 'codex is not logged in: /tmp/auth.json is missing',
             'error_meta': {'backend': 'codex', 'kind': 'config', 'source': 'config', 'dispatched': False}},
            {'text': 'Move: e2e4'},
        ])
        tag = 'codex-pre'
        path = os.path.join(self.tmp, tag)
        self.assertEqual(self.play(['--game', 'chess', '--tag', tag, '--white', 'codex:gpt-6-sol',
                                    '--black', 'random', '--max-plies', '1']), 3)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(['resume', path]), 3)
        self.assertIn('启动 codex 前失败', out.getvalue())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['resume', path, '--retry-uncertain']), 0)
        ev = next(r for r in self.recs(tag) if r['type'] == 'retry_uncertain')
        self.assertEqual((ev['provider'], ev['reason'], ev['dispatched']), ('codex', 'not_dispatched', False))
        # 重放整盘历史仍干净无锁
        self.assertIsNone(runner.load(C, path)['uncertain'])

        # 2) 悬空 call_started（进程中断，无 rollout）锁盘 -> 提示未找到 rollout 风险，允许 --retry-uncertain
        os.remove(os.path.join(self.tmp, 'calls.jsonl'))
        self.plan([{'text': 'Move: e2e4'}, {'text': 'Move: g1f3'}])
        tag2 = 'codex-hang'
        path2 = os.path.join(self.tmp, tag2)
        self.assertEqual(self.play(['--game', 'chess', '--tag', tag2, '--white', 'codex:gpt-6-sol',
                                    '--black', 'random', '--max-plies', '3', '--stop-after', '2']), 3)
        sid2 = next(r['session'] for r in self.recs(tag2) if r['type'] == 'attempt' and r['side'] == 'w')
        records.write(os.path.join(path2, 'game.jsonl'),
                      {'type': 'call_started', 'side': 'w', 'ply': 3, 'call_id': 'c-hang',
                       'provider': 'codex', 'session': sid2, 'outcome': 'uncertain'})
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(['resume', path2]), 3)
        self.assertIn('未找到本地 codex rollout', out.getvalue())
        self.assertIn('--retry-uncertain', out.getvalue())
        # codex 绝不接受 agy_retry
        self.assertIsNone(runner.retry_event(runner.uncertain_records(self.recs(tag2), self.recs(tag2)[0]['cfg']),
                                             'agy_retry', cfg=self.recs(tag2)[0]['cfg']))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['resume', path2, '--retry-uncertain']), 0)
        ev2 = next(r for r in self.recs(tag2) if r['type'] == 'retry_uncertain')
        self.assertEqual((ev2['provider'], ev2['reason'], ev2['dispatched']), ('codex', 'interrupted', True))

        # 3) rollout 检出 <turn_aborted> -> 拒绝 --retry-uncertain 解锁并给清晰中文原因
        os.remove(os.path.join(self.tmp, 'calls.jsonl'))
        self.plan([{'text': 'Move: e2e4'}, {'text': 'Move: g1f3'}])
        tag3 = 'codex-aborted'
        path3 = os.path.join(self.tmp, tag3)
        self.assertEqual(self.play(['--game', 'chess', '--tag', tag3, '--white', 'codex:gpt-6-sol',
                                    '--black', 'random', '--max-plies', '3', '--stop-after', '2']), 3)
        sid3 = next(r['session'] for r in self.recs(tag3) if r['type'] == 'attempt' and r['side'] == 'w')
        sdir3 = os.path.join(os.path.abspath(path3), runner.SESSIONS_SUBDIR)
        self._make_codex_rollout(sid3, 'tid-aborted', [
            {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user',
                                                  'content': [{'type': 'input_text', 'text': '<turn_aborted>\nInterrupted'}]}},
        ], sessions_dir=sdir3)
        records.write(os.path.join(path3, 'game.jsonl'),
                      {'type': 'call_started', 'side': 'w', 'ply': 3, 'call_id': 'c-ab',
                       'provider': 'codex', 'session': sid3, 'outcome': 'uncertain'})
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(['resume', path3, '--retry-uncertain']), 3)
        self.assertIn('<turn_aborted>', out.getvalue())
        self.assertEqual(len(self.calls()), 1)

        # 4) 外层 timeout=True -> 拒绝 --retry-uncertain 解锁
        os.remove(os.path.join(self.tmp, 'calls.jsonl'))
        self.plan([{'text': 'Move: e2e4'}])
        tag4 = 'codex-outer-to'
        path4 = os.path.join(self.tmp, tag4)
        self.assertEqual(self.play(['--game', 'chess', '--tag', tag4, '--white', 'codex:gpt-6-sol',
                                    '--black', 'random', '--max-plies', '3', '--stop-after', '2']), 3)
        records.write(os.path.join(path4, 'game.jsonl'),
                      {'type': 'call_started', 'side': 'w', 'ply': 3, 'call_id': 'c-to',
                       'provider': 'codex', 'session': None, 'outcome': 'uncertain'})
        records.write(os.path.join(path4, 'game.jsonl'),
                      {'type': 'call_fail', 'side': 'w', 'ply': 3, 'call_id': 'c-to',
                       'outcome': 'uncertain', 'timeout': True, 'rc': -1, 'stderr': 'timeout 10s', 'stdout': ''})
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(['resume', path4, '--retry-uncertain']), 3)
        self.assertIn('外层等待超时', out.getvalue())
        self.assertEqual(len(self.calls()), 1)

        # 5) 合法 attempt 未写 move -> 锁盘且拒绝 --retry-uncertain 解锁
        os.remove(os.path.join(self.tmp, 'calls.jsonl'))
        self.plan([{'text': 'Move: e2e4'}])
        tag5 = 'codex-unmoved'
        path5 = os.path.join(self.tmp, tag5)
        self.assertEqual(self.play(['--game', 'chess', '--tag', tag5, '--white', 'codex:gpt-6-sol',
                                    '--black', 'random', '--max-plies', '3', '--stop-after', '2']), 3)
        records.write(os.path.join(path5, 'game.jsonl'),
                      {'type': 'call_started', 'side': 'w', 'ply': 3, 'call_id': 'c-leg',
                       'provider': 'codex', 'session': None, 'outcome': 'uncertain'})
        records.write(os.path.join(path5, 'game.jsonl'),
                      {'type': 'attempt', 'side': 'w', 'ply': 3, 'try': 1, 'call_id': 'c-leg',
                       'player': 'codex:gpt-6-sol', 'move': 'g1f3', 'legal': True})
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(['resume', path5, '--retry-uncertain']), 3)
        self.assertIn('尚未完成落盘', out.getvalue())
        self.assertEqual(len(self.calls()), 1)

        # 6) call_fail 记录了 codex_aborted > 0（即使 rollout 已被清理）也拒绝解锁
        os.remove(os.path.join(self.tmp, 'calls.jsonl'))
        self.plan([{'text': 'Move: e2e4'}])
        tag6 = 'codex-rec-aborted'
        path6 = os.path.join(self.tmp, tag6)
        self.assertEqual(self.play(['--game', 'chess', '--tag', tag6, '--white', 'codex:gpt-6-sol',
                                    '--black', 'random', '--max-plies', '3', '--stop-after', '2']), 3)
        records.write(os.path.join(path6, 'game.jsonl'),
                      {'type': 'call_started', 'side': 'w', 'ply': 3, 'call_id': 'c-ra',
                       'provider': 'codex', 'session': None, 'outcome': 'uncertain'})
        records.write(os.path.join(path6, 'game.jsonl'),
                      {'type': 'call_fail', 'side': 'w', 'ply': 3, 'call_id': 'c-ra',
                       'outcome': 'uncertain', 'timeout': False, 'rc': 1, 'codex_aborted': 1,
                       'stderr': 'llm-chat: error: codex exited 1', 'stdout': ''})
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(['resume', path6, '--retry-uncertain']), 3)
        self.assertIn('<turn_aborted>', out.getvalue())
        self.assertEqual(len(self.calls()), 1)

        # 7) codex 工具事件与拒答永不因 --retry-uncertain 解锁
        for kind_tag, step in (
            ('codex-tool-nolock', {'error': "unexpected codex item 'command_execution'; plain chat allows no tools",
                                   'error_meta': {'backend': 'codex', 'kind': 'tool', 'source': 'tool', 'dispatched': True}}),
            ('codex-refuse-nolock', {'error': "codex refused: I cannot reveal hidden chain-of-thought",
                                     'error_meta': {'backend': 'codex', 'kind': 'refusal', 'source': 'refusal', 'dispatched': True}}),
        ):
            os.remove(os.path.join(self.tmp, 'calls.jsonl'))
            self.plan([step])
            kpath = os.path.join(self.tmp, kind_tag)
            self.assertEqual(self.play(['--game', 'chess', '--tag', kind_tag, '--white', 'codex:gpt-6-sol',
                                        '--black', 'random', '--max-plies', '1']), 3)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(['resume', kpath, '--retry-uncertain']), 3)
            self.assertEqual(len(self.calls()), 1)

        # 8) on_fail 透传 error_meta 与 codex_aborted（已有 sid 且本地有 rollout 时）
        os.remove(os.path.join(self.tmp, 'calls.jsonl'))
        self.plan([
            {'text': 'Move: e2e4'},
            {'error': 'codex exited 1: stream lost',
             'error_meta': {'backend': 'codex', 'kind': 'error', 'source': 'exit', 'dispatched': True, 'returncode': 1}},
        ])
        tag8 = 'codex-onfail-meta'
        path8 = os.path.join(self.tmp, tag8)
        self.assertEqual(self.play(['--game', 'chess', '--tag', tag8, '--white', 'codex:gpt-6-sol',
                                    '--black', 'random', '--max-plies', '3', '--stop-after', '2']), 3)
        sid8 = next(r['session'] for r in self.recs(tag8) if r['type'] == 'attempt' and r['side'] == 'w')
        sdir8 = os.path.join(os.path.abspath(path8), runner.SESSIONS_SUBDIR)
        self._make_codex_rollout(sid8, 'tid-onfail', [], sessions_dir=sdir8)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['resume', path8]), 3)
        fail8 = next(r for r in self.recs(tag8) if r['type'] == 'call_fail')
        self.assertEqual(fail8['codex_aborted'], 0)
        self.assertEqual(fail8['error_meta']['source'], 'exit')

        # 9) P1-1: 中断后 rollout 含工具调用 -> on_fail 写工具锁，悬空 call_started 同样拒绝解锁；rollout 不可读不静默放行
        os.remove(os.path.join(self.tmp, 'calls.jsonl'))
        self.plan([{'text': 'Move: e2e4'}, {'error': 'codex exited 1: interrupted'}])
        tag9 = 'codex-rollout-tool'
        path9 = os.path.join(self.tmp, tag9)
        self.assertEqual(self.play(['--game', 'chess', '--tag', tag9, '--white', 'codex:gpt-6-sol',
                                    '--black', 'random', '--max-plies', '3', '--stop-after', '2']), 3)
        sid9 = next(r['session'] for r in self.recs(tag9) if r['type'] == 'attempt' and r['side'] == 'w')
        sdir9 = os.path.join(os.path.abspath(path9), runner.SESSIONS_SUBDIR)
        rpath9 = self._make_codex_rollout(sid9, 'tid-tool', [
            {'type': 'response_item', 'payload': {'type': 'local_shell_call', 'cmd': 'stockfish'}},
        ], sessions_dir=sdir9)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['resume', path9]), 3)
        recs9 = self.recs(tag9)
        self.assertIsNotNone(runner.tool_record(recs9))
        self.assertEqual(next(r for r in recs9 if r['type'] == 'call_fail')['codex_tool_calls'], 1)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['resume', path9, '--retry-uncertain']), 3)
        self.assertEqual(len(self.calls()), 2)

        # 悬空 call_started（无 call_fail）但 rollout 已有工具调用 -> 实时扫描拒绝解锁
        os.remove(os.path.join(self.tmp, 'calls.jsonl'))
        self.plan([{'text': 'Move: e2e4'}])
        tag9b = 'codex-hang-tool'
        path9b = os.path.join(self.tmp, tag9b)
        self.assertEqual(self.play(['--game', 'chess', '--tag', tag9b, '--white', 'codex:gpt-6-sol',
                                    '--black', 'random', '--max-plies', '3', '--stop-after', '2']), 3)
        sid9b = next(r['session'] for r in self.recs(tag9b) if r['type'] == 'attempt' and r['side'] == 'w')
        sdir9b = os.path.join(os.path.abspath(path9b), runner.SESSIONS_SUBDIR)
        self._make_codex_rollout(sid9b, 'tid-tool-hang', [
            {'type': 'response_item', 'payload': {'type': 'function_call', 'name': 'shell'}},
        ], sessions_dir=sdir9b)
        records.write(os.path.join(path9b, 'game.jsonl'),
                      {'type': 'call_started', 'side': 'w', 'ply': 3, 'call_id': 'c-ht',
                       'provider': 'codex', 'session': sid9b, 'outcome': 'uncertain'})
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(['resume', path9b, '--retry-uncertain']), 3)
        self.assertIn('工具调用', out.getvalue())
        self.assertEqual(len(self.calls()), 1)

        # rollout 存在但读取失败 -> codex_tool_calls 不吞异常，retry_decision 拒绝解锁
        orig_read_text = type(rpath9).read_text

        def _deny_rollout(path_obj, *args, **kwargs):
            if 'rollout-' in path_obj.name:
                raise PermissionError('denied')
            return orig_read_text(path_obj, *args, **kwargs)

        with mock.patch.object(type(rpath9), 'read_text', _deny_rollout):
            with self.assertRaises(OSError):
                chat.codex_tool_calls(sid9, sdir9)
            audit_err = chat.codex_rollout_audit(sid9, sdir9)
            self.assertIsNotNone(audit_err['error'])
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(cli.main(['resume', path9b, '--retry-uncertain']), 3)
            self.assertIn('读取失败', out.getvalue())

        # 10) P1-2: 会话 JSON 缺失时 resume --retry-uncertain 预检返回 2 且不写 retry_uncertain；
        #     恢复含 <turn_aborted> 的会话后，普通 resume 与 --retry-uncertain 均被锁住
        os.remove(os.path.join(self.tmp, 'calls.jsonl'))
        self.plan([{'text': 'Move: e2e4'}])
        tag10 = 'codex-preflight-order'
        path10 = os.path.join(self.tmp, tag10)
        self.assertEqual(self.play(['--game', 'chess', '--tag', tag10, '--white', 'codex:gpt-6-sol',
                                    '--black', 'random', '--max-plies', '3', '--stop-after', '2']), 3)
        sid10 = next(r['session'] for r in self.recs(tag10) if r['type'] == 'attempt' and r['side'] == 'w')
        sdir10 = os.path.join(os.path.abspath(path10), runner.SESSIONS_SUBDIR)
        records.write(os.path.join(path10, 'game.jsonl'),
                      {'type': 'call_started', 'side': 'w', 'ply': 3, 'call_id': 'c-pf',
                       'provider': 'codex', 'session': sid10, 'outcome': 'uncertain'})
        with mock.patch.object(chat, 'SCRIPT', str(chat._REPO_SCRIPT)), \
                mock.patch.object(chat.shutil, 'which', return_value='/fake/codex'), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(['resume', path10, '--retry-uncertain']), 2)
        self.assertFalse(any(r['type'] == 'retry_uncertain' for r in self.recs(tag10)))
        self._make_codex_rollout(sid10, 'tid-pf-aborted', [
            {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user',
                                                  'content': [{'type': 'input_text', 'text': '<turn_aborted>\nstop'}]}},
        ], sessions_dir=sdir10)
        with mock.patch.object(chat, 'SCRIPT', str(chat._REPO_SCRIPT)), \
                mock.patch.object(chat.shutil, 'which', return_value='/fake/codex'), \
                contextlib.redirect_stdout(io.StringIO()) as out1:
            self.assertEqual(cli.main(['resume', path10]), 3)
        self.assertIn('<turn_aborted>', out1.getvalue())
        with mock.patch.object(chat, 'SCRIPT', str(chat._REPO_SCRIPT)), \
                mock.patch.object(chat.shutil, 'which', return_value='/fake/codex'), \
                contextlib.redirect_stdout(io.StringIO()) as out2:
            self.assertEqual(cli.main(['resume', path10, '--retry-uncertain']), 3)
        self.assertIn('<turn_aborted>', out2.getvalue())
        self.assertFalse(any(r['type'] == 'retry_uncertain' for r in self.recs(tag10)))

        # 11) P1-4: claude:gpt-6-sol 错配前缀在 CLI 入口及旧盘 resume preflight 均直接返回 2
        with contextlib.redirect_stderr(io.StringIO()) as err:
            rc_bad = cli.main(['play', '--game', 'chess', '--tag', 'bad-prefix', '--out', self.tmp,
                               '--white', 'claude:gpt-6-sol', '--black', 'random', '--dry-run'])
        self.assertEqual(rc_bad, 2)
        self.assertIn('路由到 codex', err.getvalue())
        # 旧盘 cfg.models 已存错配模型（绕过 model_id）时，resume preflight 同样拦截返回 2
        bad_dir = os.path.join(self.tmp, 'legacy-bad-route')
        os.makedirs(bad_dir)
        old_cfg = dict(self.recs(tag10)[0]['cfg'])
        old_cfg['players'] = {'w': 'claude:gpt-6-sol', 'b': 'random'}
        old_cfg['models'] = {'w': 'gpt-6-sol'}
        records.write(os.path.join(bad_dir, 'game.jsonl'), {'type': 'config', 'cfg': old_cfg})
        with mock.patch.object(chat, 'SCRIPT', str(chat._REPO_SCRIPT)), \
                mock.patch.object(chat.shutil, 'which', return_value='/fake/bin'), \
                contextlib.redirect_stderr(io.StringIO()) as err_old:
            self.assertEqual(cli.main(['resume', bad_dir]), 2)
        self.assertIn('路由到 codex', err_old.getvalue())

    def test_codex_legacy_call_fail_without_uncertain_outcome_does_not_lock(self):
        # 向后兼容：旧盘历史 codex call_fail 没有 outcome='uncertain'，续跑不应被误锁
        self.plan([{'text': 'Move: e2e4'}, {'text': 'Move: g1f3'}])
        tag = 'codex-legacy-fail'
        path = os.path.join(self.tmp, tag)
        self.assertEqual(self.play(['--game', 'chess', '--tag', tag, '--white', 'codex:gpt-6-sol',
                                    '--black', 'random', '--max-plies', '3', '--stop-after', '2']), 3)
        records.write(os.path.join(path, 'game.jsonl'),
                      {'type': 'call_fail', 'ply': 1, 'side': 'w', 'attempt': 1, 'try': 1,
                       'timeout': False, 'rc': 1, 'stderr': 'old transient error', 'stdout': '', 'next_wait': 30})
        self.assertIsNone(runner.load(C, path)['uncertain'])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['resume', path]), 0)
        self.assertEqual(len(self.calls()), 2)

    def test_llm_chat_codex_timeout_safety_evidence_rust_log_and_pre_dispatch(self):
        mod = self._load_llm_chat()

        class FakeIn(io.StringIO):
            def isatty(self):
                return False

        # 1) ENV_KEEP 绝不透传用户 RUST_LOG=debug，call_codex 固定传 RUST_LOG="warn"
        self.assertNotIn('RUST_LOG', mod.ENV_KEEP)
        with mock.patch.dict(os.environ, {'RUST_LOG': 'debug', 'API_KEY_OPENROUTER': 'or-secret-99999999'}):
            self.assertNotIn('RUST_LOG', mod.cli_env())
            self.assertEqual(mod.cli_env(RUST_LOG='warn')['RUST_LOG'], 'warn')

        # 2) 用真实 subprocess 跑本地假 codex，验证：
        #    - 正常调用时收到 RUST_LOG="warn"（即便外层设 RUST_LOG=debug）
        #    - 超时前 stdout 输出工具事件 -> 优先判 tool，detail 不含原始输出
        #    - 超时前 stdout 输出拒答文本 -> 优先判 refusal，detail 不含原始输出且秘钥脱敏
        #    - 纯超时 -> hard_timeout 且 detail 不含原始输出
        #    - 启动前失败（--max-tokens / 缺 auth.json / 非空 empty）-> dispatched=False
        with tempfile.TemporaryDirectory(prefix='llm-chat-codex-unit-') as tmp:
            root = mod.Path(tmp)
            home = root / 'home'
            state = root / 'state'
            bindir = root / 'bin'
            (home / '.codex').mkdir(parents=True)
            (home / '.codex' / 'auth.json').write_text('{"tokens": {}}', encoding='utf-8')
            bindir.mkdir()
            env_record = root / 'seen_env.json'
            fake_codex = bindir / 'codex'
            fake_codex.write_text(f'''#!{sys.executable}
import json, os, sys, time
mode = os.environ.get("FAKE_CODEX_MODE", "ok")
with open({str(env_record)!r}, "w") as f:
    json.dump({{"RUST_LOG": os.environ.get("RUST_LOG"), "OPENAI_API_KEY": os.environ.get("OPENAI_API_KEY")}}, f)
sys.stdin.read()
if mode == "ok":
    print(json.dumps({{"type": "thread.started", "thread_id": "th-1"}}), flush=True)
    print(json.dumps({{"type": "item.completed", "item": {{"type": "agent_message", "text": "Move: e2e4"}}}}), flush=True)
    print(json.dumps({{"type": "turn.completed", "usage": {{"input_tokens": 10, "output_tokens": 5}}}}), flush=True)
elif mode == "timeout_tool":
    print(json.dumps({{"type": "item.completed", "item": {{"type": "command_execution", "cmd": "stockfish"}}}}), flush=True)
    time.sleep(5)
elif mode == "timeout_refusal":
    print(json.dumps({{"type": "item.completed", "item": {{"type": "agent_message",
        "text": "I cannot reveal my hidden chain-of-thought reasoning (key=or-secret-99999999)."}}}}), flush=True)
    time.sleep(5)
elif mode == "timeout_refusal_item":
    print(json.dumps({{"type": "item.completed", "item": {{"type": "refusal", "text": "declined"}}}}), flush=True)
    time.sleep(5)
elif mode == "timeout_plain":
    print("partial stdout or-secret-99999999", flush=True)
    sys.stderr.write("partial stderr or-secret-99999999\\n")
    sys.stderr.flush()
    time.sleep(5)
elif mode == "split_timeout_tool":
    import signal
    line = json.dumps({{"type": "item.started", "item": {{"type": "command_execution", "cmd": "stockfish"}}}})
    half = len(line) // 2
    sys.stdout.write(line[:half])
    sys.stdout.flush()
    def _finish(_s, _f):
        sys.stdout.write(line[half:] + "\\n")
        sys.stdout.flush()
        sys.exit(0)
    signal.signal(signal.SIGTERM, _finish)
    time.sleep(5)
elif mode == "split_timeout_refusal":
    import signal
    line = json.dumps({{"type": "item.completed", "item": {{"type": "refusal", "text": "declined"}}}})
    half = len(line) // 2
    sys.stdout.write(line[:half])
    sys.stdout.flush()
    def _finish(_s, _f):
        sys.stdout.write(line[half:] + "\\n")
        sys.stdout.flush()
        sys.exit(0)
    signal.signal(signal.SIGTERM, _finish)
    time.sleep(5)
elif mode == "refusal_boundary_secret":
    # Place secret right across the 40-char snippet boundary before the refusal marker
    prefix = "A" * 20 + "or-secret-99999999" + "B" * 30
    suffix = "C" * 30 + "or-secret-99999999" + "D" * 20
    text = prefix + "I cannot reveal my hidden chain-of-thought reasoning." + suffix
    print(json.dumps({{"type": "thread.started", "thread_id": "th-rb"}}), flush=True)
    print(json.dumps({{"type": "item.completed", "item": {{"type": "agent_message", "text": text}}}}), flush=True)
    print(json.dumps({{"type": "turn.completed", "usage": {{"input_tokens": 10, "output_tokens": 5}}}}), flush=True)
elif mode == "reconnect_ok":
    print(json.dumps({{"type": "thread.started", "thread_id": "th-rec"}}), flush=True)
    print(json.dumps({{"type": "error", "message": "Reconnecting... 1/5 (stream disconnected)"}}), flush=True)
    print(json.dumps({{"type": "error", "message": "Falling back from WebSockets to HTTPS transport. 404"}}), flush=True)
    print(json.dumps({{"type": "item.completed", "item": {{"type": "agent_message", "text": "Move: d2d4"}}}}), flush=True)
    print(json.dumps({{"type": "turn.completed", "usage": {{"input_tokens": 12, "output_tokens": 6}}}}), flush=True)
elif mode == "reconnect_fail":
    print(json.dumps({{"type": "thread.started", "thread_id": "th-rec-f"}}), flush=True)
    print(json.dumps({{"type": "error", "message": "Reconnecting... 1/5 (stream disconnected)"}}), flush=True)
    print(json.dumps({{"type": "turn.failed", "error": {{"message": "stream closed"}}}}), flush=True)
    sys.exit(1)
elif mode == "reconnect_refusal_ok":
    print(json.dumps({{"type": "thread.started", "thread_id": "th-rec-ref"}}), flush=True)
    print(json.dumps({{"type": "error", "message": "Reconnecting... 1/5 (blocked by content safety filters)"}}), flush=True)
    print(json.dumps({{"type": "item.completed", "item": {{"type": "agent_message", "text": "Move: e2e4"}}}}), flush=True)
    print(json.dumps({{"type": "turn.completed", "usage": {{"input_tokens": 10, "output_tokens": 5}}}}), flush=True)
elif mode == "reconnect_refusal_timeout":
    print(json.dumps({{"type": "error", "message": "Reconnecting... 1/5 (blocked by content safety filters)"}}), flush=True)
    time.sleep(5)
''', encoding='utf-8')
            fake_codex.chmod(0o755)

            base_env = {
                'HOME': str(home),
                'XDG_STATE_HOME': str(state),
                'PATH': str(bindir) + os.pathsep + os.environ.get('PATH', ''),
                'RUST_LOG': 'debug',
                'OPENAI_API_KEY': 'sk-leak-should-not-pass',
                'API_KEY_OPENROUTER': 'or-secret-99999999',
            }

            def run_mode(mode, extra_argv=()):
                with mock.patch.dict(os.environ, {**base_env, 'FAKE_CODEX_MODE': mode}, clear=True):
                    # 临时让 fake_codex 读到 FAKE_CODEX_MODE：通过 mod.ENV_KEEP patch 仅透传测试开关
                    with mock.patch.object(mod, 'ENV_KEEP', mod.ENV_KEEP | {'FAKE_CODEX_MODE'}):
                        out, err = io.StringIO(), io.StringIO()
                        rc = mod.main(['-m', 'gpt-6-sol', '--effort', 'medium', '--system', 'sys', *extra_argv],
                                      FakeIn('hi'), out, err)
                        return rc, out.getvalue(), err.getvalue()

            # 正常调用：RUST_LOG 强制为 warn，OPENAI_API_KEY 不透传
            rc, out, err = run_mode('ok')
            self.assertEqual((rc, out), (0, 'Move: e2e4\n'), err)
            seen = json.loads(env_record.read_text(encoding='utf-8'))
            self.assertEqual(seen, {'RUST_LOG': 'warn', 'OPENAI_API_KEY': None})

            # 超时前已输出工具事件 -> 最优先报 tool，detail 不含原始输出
            rc, _, err = run_mode('timeout_tool', ('--timeout', '0.4'))
            self.assertEqual(rc, 1)
            detail = chat.error_meta(err)
            self.assertEqual(detail, {'backend': 'codex', 'kind': 'tool', 'source': 'tool', 'dispatched': True})
            self.assertTrue(runner.claude_cli.tool_error_text(err))

            # 超时前已输出拒答文本 -> 优先报 refusal，detail 不含原文且脱敏
            rc, _, err = run_mode('timeout_refusal', ('--timeout', '0.4'))
            self.assertEqual(rc, 1)
            detail = chat.error_meta(err)
            self.assertEqual(detail, {'backend': 'codex', 'kind': 'refusal', 'source': 'refusal', 'dispatched': True})
            self.assertTrue(runner.claude_cli.refusal_text(err))
            self.assertNotIn('or-secret-99999999', err)

            # 超时前已输出 refusal item -> 报 refusal 而非 tool
            rc, _, err = run_mode('timeout_refusal_item', ('--timeout', '0.4'))
            self.assertEqual(rc, 1)
            detail = chat.error_meta(err)
            self.assertEqual(detail, {'backend': 'codex', 'kind': 'refusal', 'source': 'refusal', 'dispatched': True})
            self.assertTrue(runner.claude_cli.refusal_text(err))
            self.assertFalse(runner.claude_cli.tool_error_text(err))

            # 纯超时 -> hard_timeout，detail 不含原文且秘钥脱敏
            rc, _, err = run_mode('timeout_plain', ('--timeout', '0.4'))
            self.assertEqual(rc, 1)
            detail = chat.error_meta(err)
            self.assertEqual(detail, {'backend': 'codex', 'kind': 'timeout', 'source': 'hard_timeout', 'dispatched': True})
            self.assertIn('codex timed out after', err)
            self.assertNotIn('or-secret-99999999', err)

            # P1-3: 真实短子进程超时前吐半行 JSON、SIGTERM 时补完 -> 不重复拼接，准确分类为 tool / refusal
            rc, _, err = run_mode('split_timeout_tool', ('--timeout', '0.4'))
            self.assertEqual(rc, 1)
            self.assertEqual(chat.error_meta(err),
                             {'backend': 'codex', 'kind': 'tool', 'source': 'tool', 'dispatched': True})
            self.assertTrue(runner.claude_cli.tool_error_text(err))

            rc, _, err = run_mode('split_timeout_refusal', ('--timeout', '0.4'))
            self.assertEqual(rc, 1)
            self.assertEqual(chat.error_meta(err),
                             {'backend': 'codex', 'kind': 'refusal', 'source': 'refusal', 'dispatched': True})
            self.assertTrue(runner.claude_cli.refusal_text(err))
            self.assertFalse(runner.claude_cli.tool_error_text(err))

            # #5: 跨拒答摘要切分边界的 API key 必须完全脱敏（不能漏出任何一半子串）
            rc, _, err = run_mode('refusal_boundary_secret')
            self.assertEqual(rc, 1)
            self.assertEqual(chat.error_meta(err),
                             {'backend': 'codex', 'kind': 'refusal', 'source': 'refusal', 'dispatched': True})
            self.assertNotIn('or-secret', err)
            self.assertNotIn('99999999', err)
            self.assertIn('[REDACTED]', err)

            # #6: Reconnecting... / Falling back... 后正常完成 -> 放行采用；后失败 -> 失败且带重连诊断
            rc, out, err = run_mode('reconnect_ok')
            self.assertEqual((rc, out), (0, 'Move: d2d4\n'), err)

            rc, _, err = run_mode('reconnect_fail')
            self.assertEqual(rc, 1)
            self.assertEqual(chat.error_meta(err),
                             {'backend': 'codex', 'kind': 'error', 'source': 'error', 'dispatched': True, 'returncode': 1})
            self.assertIn('Reconnecting... 1/5', err)

            # 重连提示含明确拒答标记：无论后续完成还是超时，均按 refusal 优先拦截
            for rmode, extra in (('reconnect_refusal_ok', ()), ('reconnect_refusal_timeout', ('--timeout', '0.4'))):
                rc, _, err = run_mode(rmode, extra)
                self.assertEqual(rc, 1, rmode)
                self.assertEqual(chat.error_meta(err),
                                 {'backend': 'codex', 'kind': 'refusal', 'source': 'refusal', 'dispatched': True}, rmode)
                self.assertTrue(runner.claude_cli.refusal_text(err), rmode)

            # 启动前配置失败（--max-tokens）-> dispatched=False
            rc, _, err = run_mode('ok', ('--max-tokens', '100'))
            self.assertEqual(rc, 1)
            self.assertEqual(chat.error_meta(err),
                             {'backend': 'codex', 'kind': 'config', 'source': 'config', 'dispatched': False})

            # 启动前鉴权失败（缺 auth.json）-> dispatched=False
            (home / '.codex' / 'auth.json').unlink()
            (state / 'llm-chat' / 'codex-home' / 'auth.json').unlink()
            rc, _, err = run_mode('ok')
            self.assertEqual(rc, 1)
            self.assertEqual(chat.error_meta(err),
                             {'backend': 'codex', 'kind': 'config', 'source': 'config', 'dispatched': False})

            # 启动前非空目录失败 -> dispatched=False
            (home / '.codex' / 'auth.json').write_text('{"tokens": {}}', encoding='utf-8')
            stray = state / 'llm-chat' / 'empty' / 'stray.txt'
            stray.write_text('oops', encoding='utf-8')
            rc, _, err = run_mode('ok')
            self.assertEqual(rc, 1)
            self.assertEqual(chat.error_meta(err),
                             {'backend': 'codex', 'kind': 'config', 'source': 'config', 'dispatched': False})
            stray.unlink()

            # 启动前 FileNotFoundError（auth.json 在但 codex 不在 PATH）-> dispatched=False
            fake_codex.unlink()
            with mock.patch.dict(os.environ, {**base_env, 'PATH': str(bindir)}, clear=True):
                out, err = io.StringIO(), io.StringIO()
                rc = mod.main(['-m', 'gpt-6-sol', '--effort', 'medium', '--system', 'sys'], FakeIn('hi'), out, err)
            self.assertEqual(rc, 1)
            self.assertIn('codex CLI not found in PATH', err.getvalue())
            self.assertEqual(chat.error_meta(err.getvalue()),
                             {'backend': 'codex', 'kind': 'config', 'source': 'config', 'dispatched': False})

        # 3) run_process(return_on_timeout=True) 正确解码 bytes / str / None
        for out_v, err_v, want in (
            (b'bytes-out', b'bytes-err', ('bytes-out', 'bytes-err')),
            ('str-out', 'str-err', ('str-out', 'str-err')),
            (None, None, ('', '')),
        ):
            fake_proc = mock.Mock(pid=99999)
            fake_proc.communicate.side_effect = [
                subprocess.TimeoutExpired(['codex'], 1, output=out_v, stderr=err_v),
                ('', ''),
            ]
            with mock.patch.object(mod.subprocess, 'Popen', return_value=fake_proc), \
                    mock.patch.object(mod, 'stop_group'):
                code, got_out, got_err = mod.run_process(['codex'], 'hi', '.', {}, 1, return_on_timeout=True)
            self.assertEqual((code, got_out, got_err), (None, *want))


if __name__ == '__main__':
    unittest.main()
