"""路由、依赖与 effort 的离线前置检查；不调用真实模型。"""
import contextlib
import io
import json
import os
import pathlib
import shlex
import site
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from agi_chess import batch, chat, claude_cli, cli, quiz, records, runner
from tests import test_chat, test_claude_executor


class ProcessPreflight(unittest.TestCase):
    """通过真实模块入口验证 CLI 缺失时开局前退出。"""

    def run_cli(self, tmp, args, *, fake_agy=False):
        root = pathlib.Path(tmp)
        bindir = root / 'bin'
        bindir.mkdir(exist_ok=True)
        marker = root / 'agy-was-run'
        if fake_agy:
            agy = bindir / 'agy'
            agy.write_text('#!/bin/sh\nprintf invoked > "$AGY_MARKER"\nexit 91\n')
            agy.chmod(0o755)
        # 只保留运行 Python 所需的系统环境；密钥值从不读取或打印。
        env = {key: value for key, value in os.environ.items()
               if not key.startswith('API_KEY_') and key != 'OPENROUTER_API_KEY'
               and key not in ('AGI_CHESS_LLM_CHAT', 'AGICHESS_LLM_CHAT', 'LLMCHESS_LLM_CHAT')}
        env['PATH'] = str(bindir)
        env['AGY_MARKER'] = str(marker)
        repo = pathlib.Path(__file__).resolve().parents[1]
        return subprocess.run([sys.executable, '-m', 'agi_chess', *args], cwd=str(repo),
                              env=env, text=True, capture_output=True, check=False), marker

    def test_missing_claude_before_play_and_safe_openrouter_command(self):
        with tempfile.TemporaryDirectory(prefix='agi-preflight-play-') as tmp:
            out = pathlib.Path(tmp) / 'runs'
            args = ['play', '--game', 'chess', '--white', 'agy:gemini-3.8-flash', '--black', 'claude:haiku',
                    '--tag', 'space ; literal', '--out', str(out), '--w', 'effort=low', '--b', 'reason=off']
            result, marker = self.run_cli(tmp, args, fake_agy=True)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn('claude CLI not found', result.stderr)
            self.assertIn('OpenRouter API 另行付费', result.stderr)
            self.assertIn('API_KEY_OPENROUTER', result.stderr)
            command = next(line for line in result.stderr.splitlines() if line.startswith('python3 '))
            rebuilt = shlex.split(command)[3:]
            expected = list(args)
            expected[6] = 'openrouter:anthropic/<model-id>'
            self.assertEqual(rebuilt, expected)
            self.assertFalse(marker.exists())
            self.assertFalse((out / 'space ; literal').exists())

    def test_missing_openrouter_key_does_not_run_other_agy(self):
        with tempfile.TemporaryDirectory(prefix='agi-preflight-key-') as tmp:
            args = ['play', '--game', 'chess', '--white', 'agy:gemini-3.8-flash', '--black',
                    'openrouter:openai/gpt-5', '--tag', 'key-missing', '--out', str(pathlib.Path(tmp) / 'runs')]
            result, marker = self.run_cli(tmp, args, fake_agy=True)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn('API_KEY_OPENROUTER', result.stderr)
            self.assertFalse(marker.exists())
            self.assertFalse((pathlib.Path(tmp) / 'runs' / 'key-missing').exists())

    def test_both_missing_clis_report_all_and_dry_run_stays_offline(self):
        with tempfile.TemporaryDirectory(prefix='agi-preflight-all-') as tmp:
            args = ['play', '--game', 'chess', '--white', 'claude:haiku', '--black', 'codex:luna',
                    '--tag', 'all-missing', '--out', str(pathlib.Path(tmp) / 'runs')]
            result, _ = self.run_cli(tmp, args)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn('claude CLI not found', result.stderr)
            self.assertIn('codex CLI not found', result.stderr)
            self.assertIn('API_KEY_OPENROUTER', result.stderr)
            self.assertFalse((pathlib.Path(tmp) / 'runs' / 'all-missing').exists())

            dry_args = ['play', '--game', 'chess', '--white', 'codex:luna', '--black', 'random',
                        '--tag', 'dry-only', '--out', str(pathlib.Path(tmp) / 'runs'), '--dry-run']
            dry, _ = self.run_cli(tmp, dry_args)
            self.assertEqual(dry.returncode, 0, dry.stderr)
            self.assertFalse((pathlib.Path(tmp) / 'runs' / 'dry-only').exists())


class Routes(unittest.TestCase):
    def test_new_gemini_prefix_rejected(self):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(cli.main(['play', '--game', 'chess', '--white', 'gemini:gemini-3.8-flash',
                                       '--black', 'random', '--dry-run']), 2)
        self.assertIn('agy:gemini-3.8-flash', err.getvalue())
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(batch.main(['run', '--game', 'chess', '--batch', 'unused', '--seeds', '1',
                                         '--player', 'random', '--opp', 'gemini:gemini-3.8-flash']), 2)

    def test_explicit_openrouter_and_default_routes(self):
        mod = chat.backend_module()
        for model, backend in [('anthropic/claude-opus-4.1', 'claude'), ('openai/gpt-5', 'codex')]:
            self.assertEqual(mod.route(model)[0], backend)
            self.assertEqual(mod.route('openrouter:' + model), ('openrouter', model))
            self.assertEqual(chat.model_id('openrouter', model), 'openrouter:' + model)
        for model in ['openrouter/auto', '@preset', 'vendor/@preset', 'vendor/model:online',
                      'vendor/model:free', 'vendor/multi-agent', 'typesafe/jev-router', 'vendor/', 'a/b/c']:
            with self.subTest(model=model), self.assertRaises(mod.ChatError):
                mod.route('openrouter:' + model)

    def test_http_request_records_usage_and_blocks_tools(self):
        mod = chat.backend_module()
        opts = mod.build_parser().parse_args(['-m', 'openrouter:anthropic/claude-opus-4.1', '--system', 'sys'])
        session = mod.new_session(opts, 'openrouter', 'anthropic/claude-opus-4.1', 'sys')
        session['provider_only'] = None
        response = {'model': session['model'], 'provider': 'Anthropic',
                    'choices': [{'finish_reason': 'stop', 'message': {'content': 'OK'}}],
                    'usage': {'cost': 0.25, 'prompt_tokens': 30, 'completion_tokens': 9}}
        with mock.patch.dict(os.environ, {'API_KEY_OPENROUTER': 'fake-test-key'}, clear=True), \
                mock.patch.object(mod, 'http_request', return_value=response) as http:
            result = mod.call_openrouter(session, 'hi', opts)
            self.assertEqual((result['provider'], result['cost_usd']), ('Anthropic', 0.25))
            self.assertEqual(http.call_args.args[2]['plugins'], [{'id': 'web', 'enabled': False}])
            response['choices'][0]['message']['tool_calls'] = [{'id': 'tool'}]
            with self.assertRaises(mod.ChatError):
                mod.call_openrouter(session, 'hi', opts)

    def test_session_backend_cannot_change(self):
        mod = chat.backend_module()
        opts = mod.build_parser().parse_args(['-m', 'openrouter:deepseek/deepseek-v4-pro', '--system', 'sys'])
        session = mod.new_session(opts, 'deepseek', 'deepseek-v4-pro', 'sys')
        with self.assertRaises(mod.ChatError):
            mod.continue_session(session, opts, 'openrouter', 'deepseek/deepseek-v4-pro', 'sys')

    def test_agy_effort_dual_source(self):
        mod = chat.backend_module()
        for model in ['gemini-3.8-flash', 'agy/claude-opus-5-5']:
            mod.check_agy_effort(model, 'medium')
            mod.check_agy_effort(model + '-high', None)
            mod.check_agy_effort(model + '-high', 'high')
            with self.assertRaises(mod.ChatError):
                mod.check_agy_effort(model + '-high', 'medium')
        with mock.patch.object(chat, 'preflight') as preflight, contextlib.redirect_stderr(io.StringIO()) as err:
            rc = cli.main(['play', '--game', 'chess', '--white', 'agy:gemini-3.8-flash-high',
                           '--black', 'random', '--w', 'effort=low', '--w', 'effort=medium'])
        self.assertEqual(rc, 2)
        self.assertIn('--w effort=high', err.getvalue())
        preflight.assert_not_called()
        chat.check_effort('codex', 'gpt-example-high', 'medium', 'w')
        chat.check_effort('claude', 'claude-example-high', 'medium', 'w')

    def test_all_missing_and_shell_safe_template(self):
        argv = ['play', '--game', 'xiangqi', '--red', 'claude:haiku', '--black=codex:sol',
                '--tag', 'space;$(literal)', '--w', 'effort=low', '--w', 'effort=high', '--b', 'reason=off']
        with mock.patch.object(chat, 'SCRIPT', str(chat._REPO_SCRIPT)), \
                mock.patch.object(chat.shutil, 'which', return_value=None), \
                mock.patch.object(chat.subprocess, 'run') as run, \
                contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(cli.main(argv), 2)
        run.assert_not_called()
        text = err.getvalue()
        self.assertIn('claude CLI not found', text)
        self.assertIn('codex CLI not found', text)
        self.assertIn('API_KEY_OPENROUTER', text)
        command = next(x for x in text.splitlines() if x.startswith('python3 '))
        rebuilt = shlex.split(command)[3:]
        expected = [*argv]
        expected[4] = 'openrouter:anthropic/<model-id>'
        expected[5] = '--black=openrouter:openai/<model-id>'
        self.assertEqual(rebuilt, expected)

    def test_missing_agy_preserves_known_vendor_only(self):
        players = {'w': 'agy:gemini-3.8-flash', 'b': 'agy:claude-opus-5-5', 'other': 'agy:unknown-model'}
        with mock.patch.object(chat, 'SCRIPT', str(chat._REPO_SCRIPT)), \
                mock.patch.object(chat.shutil, 'which', return_value=None), \
                self.assertRaises(chat.ConfigError) as error:
            chat.preflight(players)
        self.assertEqual(error.exception.missing, {
            players['w']: 'openrouter:google/<model-id>',
            players['b']: 'openrouter:anthropic/<model-id>',
            players['other']: 'openrouter:<vendor>/<model-id>',
        })

    def test_missing_api_key_before_any_call_and_dry_run_offline(self):
        with mock.patch.object(chat, 'SCRIPT', str(chat._REPO_SCRIPT)), \
                mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(chat.subprocess, 'run') as run, \
                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['play', '--game', 'chess', '--white', 'random',
                                       '--black', 'openrouter:openai/gpt-5']), 2)
            self.assertEqual(cli.main(['play', '--game', 'chess', '--white', 'codex:sol',
                                       '--black', 'openrouter:openai/gpt-5', '--dry-run']), 0)
        run.assert_not_called()

    def test_batch_checks_all_opponents_before_driver(self):
        with tempfile.TemporaryDirectory(prefix='agi-routes-batch-') as tmp, \
                mock.patch.object(chat, 'SCRIPT', str(chat._REPO_SCRIPT)), \
                mock.patch.object(chat.shutil, 'which', return_value='/fake/claude'), \
                mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(batch.Driver, 'run') as run, \
                contextlib.redirect_stderr(io.StringIO()):
            rc = batch.main(['run', '--game', 'chess', '--batch', 'test', '--out', tmp, '--seeds', '1',
                             '--player', 'random', '--opp', 'claude:haiku', '--opp', 'openrouter:openai/gpt-5'])
            self.assertEqual(rc, 2)
            self.assertFalse((pathlib.Path(tmp) / 'test').exists())
            run.assert_not_called()

    def test_resume_checks_saved_channel(self):
        with tempfile.TemporaryDirectory(prefix='agi-routes-session-') as tmp, \
                mock.patch.object(chat, 'SCRIPT', str(chat._REPO_SCRIPT)), \
                mock.patch.dict(os.environ, {'XDG_STATE_HOME': tmp, 'API_KEY_OPENROUTER': 'fake'}, clear=True):
            path = chat.state_dir() / 'sessions'
            path.mkdir(parents=True)
            (path / 'sid.json').write_text(json.dumps({'backend': 'deepseek'}))
            with self.assertRaisesRegex(chat.ConfigError, '固定渠道 deepseek'):
                chat.preflight({'w': 'deepseek:deepseek-v4-pro'}, {'w': 'deepseek-v4-pro'}, {'w': 'sid'})


class ExternalClaudeGame(unittest.TestCase):
    """跑仓内 llm-chat 和真正的对局入口，PATH 中的 Claude 与外部执行器都是临时桩。"""
    plan = test_claude_executor.ClaudeExecutor.plan
    calls = test_claude_executor.ClaudeExecutor.calls

    def setUp(self):
        test_claude_executor.ClaudeExecutor.setUp(self)
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch.object(chat, 'SCRIPT', str(chat._REPO_SCRIPT)))
        stack.enter_context(mock.patch.object(tempfile, 'tempdir', str(self.root)))
        env_patch = {'TMPDIR': str(self.root)}
        if site.ENABLE_USER_SITE and site.getuserbase():
            env_patch['PYTHONUSERBASE'] = site.getuserbase()
        stack.enter_context(mock.patch.dict(os.environ, env_patch))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        stack.enter_context(contextlib.redirect_stderr(io.StringIO()))

    def play(self, tag, *extra):
        return cli.main(['play', '--out', str(self.root), '--tag', tag, '--game', 'chess',
                         '--black', 'random', '--max-plies', '3', *extra])

    def test_resume_pins_executor_and_checks_session_before_dispatch(self):
        path = self.root / 'remote'
        with mock.patch.object(chat, 'claude_transcript', side_effect=AssertionError('local transcript')):
            self.assertEqual(self.play('remote', '--stop-after', '2'), 3)
            recs = records.read(path / 'game.jsonl')
            cfg = recs[0]['cfg']
            self.assertIsNone(cfg['claude_version'])
            self.assertNotIn(str(self.custom), json.dumps(cfg))
            self.assertEqual([r['type'] for r in recs[1:4]], ['call_started', 'attempt', 'move'])
            self.assertEqual(recs[1]['call_id'], recs[2]['call_id'])
            sid = recs[2]['session']
            session = path / runner.SESSIONS_SUBDIR / (sid + '.json')
            saved = json.loads(session.read_text())
            self.assertEqual(cfg['claude_executor_sha256'], saved['claude_executor_sha256'])
            with mock.patch.dict(os.environ):
                del os.environ[claude_cli.EXECUTOR_ENV]
                self.assertEqual(cli.main(['resume', str(path)]), 2)
            session.write_text(json.dumps(dict(saved, claude_executor_sha256='different')))
            self.assertEqual(cli.main(['resume', str(path)]), 2)
            self.assertEqual(records.read(path / 'game.jsonl'), recs)
            session.write_text(json.dumps(saved))
            self.plan(result='Move: g1f3')
            self.assertEqual(cli.main(['resume', str(path)]), 0)
        first, second = self.calls()
        self.assertEqual([first['exe'], second['exe']], [str(self.custom)] * 2)
        self.assertEqual(second['args'][-2:], ['--resume', saved['backend_session']])

    def test_cannot_switch_even_before_first_turn(self):
        with mock.patch.dict(os.environ), mock.patch.object(claude_cli, 'version', return_value='test'):
            del os.environ[claude_cli.EXECUTOR_ENV]
            self.assertEqual(self.play('local', '--stop-after', '0'), 3)
        self.assertEqual(cli.main(['resume', str(self.root / 'local')]), 2)
        self.assertEqual(self.play('remote', '--stop-after', '0'), 3)
        os.environ[claude_cli.EXECUTOR_ENV] = str(self.local)
        self.assertEqual(cli.main(['resume', str(self.root / 'remote')]), 2)
        self.assertFalse(self.calls())

    def test_uncertain_tool_and_refusal_never_resend(self):
        for i, (tag, response, event) in enumerate((
                ('disconnect', dict(code=255, result='connection reset'), 'call_fail'),
                ('limit', dict(code=1, result='HTTP 429 rate limit reached'), 'call_fail'),
                ('empty', dict(result=''), 'call_fail'),
                ('tool', dict(permission_denials=['denied']), 'flag'),
                ('refusal', dict(code=1, stop_reason='refusal'), 'refusal')), 1):
            with self.subTest(tag=tag), mock.patch.object(claude_cli, '_wait', return_value=True) as wait:
                self.plan(**response)
                self.assertEqual(self.play(tag), 3)
                wait.assert_not_called()
                path = self.root / tag
                recs = records.read(path / 'game.jsonl')
                self.assertEqual(recs[1]['type'], 'call_started')
                self.assertIn(event, [r['type'] for r in recs])
                if event == 'call_fail':
                    # 即便中断得只剩发送前记录，也不能手工授权重发。
                    self.assertEqual(runner.uncertain_record(recs[:2], recs[0]['cfg']), recs[1])
                    self.assertEqual(recs[2]['outcome'], 'uncertain')
                self.assertEqual(cli.main(['resume', str(path)]), 3)
                self.assertEqual(cli.main(['resume', str(path), '--retry-uncertain']), 3)
                self.assertEqual(len(self.calls()), i)

    def test_unsupported_combinations_and_invalid_paths_fail_before_start(self):
        for value in ('', 'relative', str(self.root / 'absent')):
            with mock.patch.dict(os.environ, {claude_cli.EXECUTOR_ENV: value}):
                self.assertEqual(self.play('bad'), 2)
        self.assertEqual(self.play('bad', '--protocol', 'legacy'), 2)
        self.assertEqual(self.play('bad', '--drop-thinking', 'on'), 2)
        with mock.patch.object(chat, 'SCRIPT', str(self.custom)):
            self.assertEqual(self.play('bad'), 2)
        with self.assertRaisesRegex(SystemExit, '局面题'):
            quiz.main(['run', '--game', 'chess', '--out', str(self.root / 'bad')])
        self.assertFalse((self.root / 'bad').exists())
        self.assertFalse(self.calls())
        self.assertFalse(chat.fail_closed_command(['-m', 'openrouter:anthropic/claude-opus-4.1']))
        self.assertFalse(chat.fail_closed_command(['-m', 'deepseek-v4-pro']))
        self.assertEqual(quiz.quiz_player('sol'), 'codex:gpt-6-sol')

    def test_batch_checks_executor_before_start_and_append(self):
        os.environ['PATH'] = str(self.root / 'no-local-cli')
        args = ['run', '--game', 'chess', '--batch', 'batch', '--out', str(self.root),
                '--seeds', '1', '--colors', 'w', '--opening', 'none', '--no-analyze',
                '--max-plies', '1', '--opp', 'random']
        self.assertEqual(batch.main([*args, '--set', 'drop_thinking=on']), 2)
        self.assertFalse((self.root / 'batch').exists())
        self.assertEqual(batch.main(args), 0)
        meta = json.loads((self.root / 'batch' / 'batch.json').read_text())
        self.assertNotIn(str(self.custom), json.dumps(meta))
        self.assertEqual(meta['claude_executor_sha256'], self.mod.claude_executor()[1])
        os.environ[claude_cli.EXECUTOR_ENV] = str(self.local)
        with self.assertRaisesRegex(SystemExit, 'claude_executor_sha256'):
            batch.main([*args, '--seeds', '2'])
        self.assertEqual(len(self.calls()), 1)

    def _plan_seq(self, items):
        """重写假执行器按调用序号依次返回 items 中的 (code, payload) 列表。"""
        (self.root / 'seq').write_text(json.dumps(items))
        (self.root / 'idx').write_text('0')
        script = f"""#!{sys.executable}
import json, os, sys
from pathlib import Path
root = Path(__file__).parent
with (root / 'calls').open('a') as log:
    print(json.dumps(dict(exe=__file__, args=sys.argv[1:], stdin=sys.stdin.read(),
                          env=dict(os.environ), cwd=os.getcwd())), file=log)
i = int((root / 'idx').read_text())
items = json.loads((root / 'seq').read_text())
(root / 'idx').write_text(str(i + 1))
code, data = items[min(i, len(items) - 1)]
print('private diagnostic', file=sys.stderr)
print('RUN_ID=' + 'b' * 32, file=sys.stderr)
print(json.dumps(data))
sys.exit(code)
"""
        self.custom.write_text(script)
        self.custom.chmod(0o700)

    def _ok_payload(self, move, cost):
        return dict(subtype='success', result=f'Move: {move}', total_cost_usd=cost,
                    modelUsage={'claude-test': {'outputTokens': 3}},
                    usage={'output_tokens': 3, 'cache_read_input_tokens': 2})

    def _limit_payload(self, cost=0.0):
        return dict(
            type='result', subtype='success', is_error=True, stop_reason='stop_sequence',
            terminal_reason='api_error', api_error_status=429, api_error_type='rate_limit_error',
            api_error='usage_limit_reached', safety_stops=0, permission_denials=[],
            result="You've hit your 5-hour limit · resets 1:20am (America/Chicago)",
            total_cost_usd=cost,
            usage={'input_tokens': 0, 'output_tokens': 0, 'cache_read_input_tokens': 0,
                   'cache_creation_input_tokens': 0, 'output_tokens_details': {'thinking_tokens': 0},
                   'cache_creation': {'ephemeral_1h_input_tokens': 0, 'ephemeral_5m_input_tokens': 0},
                   'server_tool_use': {'web_search_requests': 0, 'web_fetch_requests': 0},
                   'iterations': []},
            modelUsage={'claude-test': {'outputTokens': 100}} if cost else {},
        )

    def test_deterministic_rate_limit_wait_and_prefix_replay(self):
        # Turn 1 hits rate limit -> wait -> succeeds (0.50); Turn 2 (ply 3, resumed) hits rate limit -> wait -> succeeds (0.75).
        self._plan_seq([
            (1, self._limit_payload(cost=0.0)),
            (0, self._ok_payload('e2e4', 0.50)),
            (1, self._limit_payload(cost=0.50)),
            (0, self._ok_payload('g1f3', 0.75)),
        ])
        slept = []
        now = 1798590000.0
        with mock.patch.object(claude_cli, '_now', lambda: now), \
                mock.patch.object(claude_cli, '_wait', lambda s: (slept.append(s), False)[1]):
            self.assertEqual(self.play('rl-wait', '--on-limit', 'wait'), 0)
        self.assertEqual(len(slept), 2)
        calls = self.calls()
        self.assertEqual(len(calls), 4)
        # Resent prompt is identical to original Move prompt (never "continue").
        self.assertEqual(calls[0]['stdin'], calls[1]['stdin'])
        self.assertEqual(calls[2]['stdin'], calls[3]['stdin'])
        self.assertIn('--session-id', calls[0]['args'])
        self.assertIn('--session-id', calls[1]['args'])
        self.assertIn('--resume', calls[2]['args'])
        self.assertIn('--resume', calls[3]['args'])
        recs = records.read(self.root / 'rl-wait' / 'game.jsonl')
        cfg = recs[0]['cfg']
        self.assertEqual([r['type'] for r in recs if r['type'] in ('call_started', 'call_limit', 'limit_wait', 'call_fail')],
                         ['call_started', 'call_limit', 'limit_wait', 'limit_wait', 'call_started',
                          'call_started', 'call_limit', 'limit_wait', 'limit_wait', 'call_started'])
        # Cost delta across rate limit stays exact: 0.50 then 0.25.
        w_atts = [r for r in recs if r['type'] == 'attempt' and r['side'] == 'w']
        self.assertAlmostEqual(w_atts[0]['usage']['cost'], 0.50)
        self.assertAlmostEqual(w_atts[1]['usage']['cost'], 0.25)
        # Prefix-truncation crash replay invariant at every step of ply 1.
        idx_cs1 = next(i for i, r in enumerate(recs) if r['type'] == 'call_started')
        idx_cl1 = next(i for i, r in enumerate(recs) if r['type'] == 'call_limit')
        idx_cs2 = next(i for i, r in enumerate(recs) if i > idx_cl1 and r['type'] == 'call_started')
        idx_att1 = next(i for i, r in enumerate(recs) if r['type'] == 'attempt' and r['side'] == 'w')
        idx_mv1 = next(i for i, r in enumerate(recs) if r['type'] == 'move' and r['side'] == 'w')
        self.assertIsNotNone(runner.uncertain_record(recs[:idx_cs1 + 1], cfg))    # after call_started(A): locked
        self.assertIsNone(runner.uncertain_record(recs[:idx_cl1 + 1], cfg))       # after call_limit(A): unlocked
        self.assertIsNone(runner.uncertain_record(recs[:idx_cs2], cfg))           # after limit_wait: unlocked
        self.assertIsNotNone(runner.uncertain_record(recs[:idx_cs2 + 1], cfg))    # after call_started(B): locked
        self.assertIsNotNone(runner.uncertain_record(recs[:idx_att1 + 1], cfg))   # legal attempt before move: locked
        self.assertIsNone(runner.uncertain_record(recs[:idx_mv1 + 1], cfg))       # after move: unlocked

    def test_deterministic_rate_limit_pause_and_stop_during_wait_resume_cleanly(self):
        # pause mode: exits 3, no uncertain lock, normal resume succeeds without --retry-uncertain.
        self._plan_seq([(1, self._limit_payload(0.0)), (0, self._ok_payload('e2e4', 0.50)), (0, self._ok_payload('g1f3', 0.75))])
        self.assertEqual(self.play('rl-pause', '--on-limit', 'pause'), 3)
        path = self.root / 'rl-pause'
        recs = records.read(path / 'game.jsonl')
        self.assertIsNone(runner.uncertain_record(recs, recs[0]['cfg']))
        self.assertEqual([r['type'] for r in recs[1:]], ['call_started', 'call_limit', 'pause'])
        self.assertEqual(cli.main(['resume', str(path)]), 0)

        # wait mode interrupted by STOP: exits 3, no uncertain lock, normal resume succeeds.
        self._plan_seq([(1, self._limit_payload(0.0)), (0, self._ok_payload('e2e4', 0.50)), (0, self._ok_payload('g1f3', 0.75))])
        with mock.patch.object(claude_cli, '_wait', return_value=True):
            self.assertEqual(self.play('rl-stop', '--on-limit', 'wait'), 3)
        path2 = self.root / 'rl-stop'
        recs2 = records.read(path2 / 'game.jsonl')
        self.assertIsNone(runner.uncertain_record(recs2, recs2[0]['cfg']))
        self.assertEqual(cli.main(['resume', str(path2)]), 0)

    def test_call_limit_write_failure_aborts_without_wait_or_resend(self):
        self._plan_seq([(1, self._limit_payload(0.0)), (0, self._ok_payload('e2e4', 0.50))])
        real_write = records.write

        def fail_on_call_limit(path, rec):
            if rec.get('type') == 'call_limit':
                raise OSError('disk full')
            return real_write(path, rec)

        with mock.patch.object(records, 'write', side_effect=fail_on_call_limit), \
                mock.patch.object(claude_cli, '_wait', return_value=False) as wait:
            with self.assertRaises(OSError):
                self.play('rl-io', '--on-limit', 'wait')
        wait.assert_not_called()
        self.assertEqual(len(self.calls()), 1)
        recs = records.read(self.root / 'rl-io' / 'game.jsonl')
        self.assertIsNotNone(runner.uncertain_record(recs, recs[0]['cfg']))

    def test_call_limit_replay_rejects_tampered_records(self):
        cfg = {'players': {'w': 'claude:opus', 'b': 'random'}, 'claude_executor_sha256': 'abc'}
        start = {'type': 'call_started', 'ply': 1, 'side': 'w', 'session': 's1', 'call_id': 'c1',
                 'provider': 'claude', 'outcome': 'uncertain'}
        good_meta = {'backend': 'claude', 'category': 'rate_limit', 'kind': 'rate_limit', 'source': 'rate_limit',
                     'dispatched': True, 'returncode': 1, 'api_error_status': 429}
        good_line = chat.ERROR_META + json.dumps(good_meta)
        good_err = "llm-chat: error: claude failed (exit 1): You've hit your 5-hour limit\n" + good_line + '\n'
        good_limit = {'type': 'call_limit', 'ply': 1, 'side': 'w', 'session': 's1', 'call_id': 'c1',
                      'provider': 'claude', 'outcome': 'rate_limit', 'rc': 1, 'timeout': False,
                      'error_meta': good_meta, 'stdout': '', 'stderr': good_err}
        self.assertIsNone(runner.uncertain_record([start, good_limit], cfg))
        bad_cases = [
            dict(good_limit, call_id='other'),
            dict(good_limit, ply=2),
            dict(good_limit, side='b'),
            dict(good_limit, session='other'),
            dict(good_limit, timeout=True),
            dict(good_limit, timeout=0),
            dict(good_limit, rc=255),
            dict(good_limit, stdout='Move: e2e4'),
            dict(good_limit, stderr='5-hour limit'),
            dict(good_limit, stderr='timeout'),
            dict(good_limit, stderr=good_line + '\n' + good_err),
            dict(good_limit, error_meta={'backend': 'claude', 'kind': 'error', 'source': 'exit'}),
            dict(good_limit, error_meta={**good_meta, 'dispatched': False},
                 stderr="llm-chat: error: 429\n" + chat.ERROR_META + json.dumps({**good_meta, 'dispatched': False}) + '\n'),
            dict(good_limit, stderr='safeguards flagged\n' + good_line + '\n'),
            dict(good_limit, stderr='the model called a tool; plain chat allows none\n' + good_line + '\n'),
        ]
        for bad in bad_cases:
            self.assertEqual(runner.uncertain_record([start, bad], cfg), start, bad)
        # Uncommitted legal attempt prevents call_limit from clearing pending.
        legal_att = {'type': 'attempt', 'ply': 1, 'side': 'w', 'legal': True, 'call_id': 'c0'}
        self.assertEqual(runner.uncertain_record([start, legal_att, good_limit], cfg), start)
        # Legacy unstructured call_fail with rate-limit stderr stays locked even with --retry-uncertain.
        legacy_fail = {'type': 'call_fail', 'ply': 1, 'side': 'w', 'call_id': 'c1', 'rc': 1, 'timeout': False,
                       'outcome': 'uncertain', 'stderr': "llm-chat: error: claude failed (exit 1): You've hit your 5-hour limit"}
        self.assertIsNone(runner.retry_event({0: start, 1: legacy_fail}, cfg=cfg))

    def test_game_lock_blocks_concurrent_resume_during_limit_wait(self):
        # Simulate Process A waiting on rate limit after writing call_limit; Process B tries resume concurrently.
        self._plan_seq([
            (1, self._limit_payload(cost=0.0)),
            (0, self._ok_payload('e2e4', 0.50)),
            (0, self._ok_payload('g1f3', 0.75)),
        ])
        path = self.root / 'rl-lock'
        concurrent_rc = []
        recs_before_concurrent = []

        def fake_wait(secs):
            recs_before_concurrent.append(len(records.read(path / 'game.jsonl')))
            concurrent_rc.append(cli.main(['resume', str(path)]))
            # Concurrent resume must not append any record (not even 'resume' or 'pause') while locked.
            self.assertEqual(len(records.read(path / 'game.jsonl')), recs_before_concurrent[-1])
            return False

        with mock.patch.object(claude_cli, '_wait', side_effect=fake_wait):
            self.assertEqual(self.play('rl-lock', '--on-limit', 'wait'), 0)
        self.assertEqual(concurrent_rc, [3])
        self.assertEqual(len(self.calls()), 3)
        recs = records.read(path / 'game.jsonl')
        self.assertEqual([r['ply'] for r in recs if r['type'] == 'move'], [1, 2, 3])

    def test_claude_llm_chat_abnormal_cost_pauses_budget(self):
        # End-to-end llm-chat -> chat.usage -> runner: negative / bool / NaN total_cost_usd pauses on --budget-usd.
        for tag, bad_cost in (('bad-neg', -0.40), ('bad-bool', False)):
            with self.subTest(tag=tag):
                self._plan_seq([(0, self._ok_payload('e2e4', bad_cost)), (0, self._ok_payload('g1f3', 0.35))])
                self.assertEqual(self.play(tag, '--budget-usd', '0.25'), 3)
                recs = records.read(self.root / tag / 'game.jsonl')
                self.assertEqual(len([r for r in recs if r['type'] == 'move']), 1)
                self.assertEqual(recs[-1]['type'], 'pause')
                self.assertIn('异常费用', recs[-1]['why'])
                self.assertEqual(recs[-1]['run_cost'], 0.0)
        # Missing cost (None) is normal unpriced response and continues.
        p1 = self._ok_payload('e2e4', 0.0)
        p1.pop('total_cost_usd')
        self._plan_seq([(0, p1), (0, self._ok_payload('g1f3', 0.10))])
        self.assertEqual(self.play('unpriced-ok', '--budget-usd', '0.25'), 0)


class OpenRouterGame(unittest.TestCase):
    setUp = test_chat.FakeChat.setUp
    plan = test_chat.FakeChat.plan
    calls = test_chat.FakeChat.calls
    play = test_chat.FakeChat.play
    recs = test_chat.FakeChat.recs
    def test_openrouter_session_and_resume(self):
        self.plan([{'text': '着法: e2e4'}, {'text': '着法: e7e5'},
                   {'text': '着法: g1f3'}, {'text': '着法: b8c6'}])
        players = ['--white', 'openrouter:anthropic/claude-opus-4.1', '--black', 'openrouter:openai/gpt-5']
        with mock.patch.object(chat, 'claude_transcript', side_effect=AssertionError('wrong transcript')), \
                mock.patch.object(chat, 'codex_tool_calls', side_effect=AssertionError('wrong transcript')):
            self.assertEqual(self.play(['--game', 'chess', '--tag', 'or-game', '--max-plies', '4',
                                        '--stop-after', '2', *players]), 3)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(['resume', os.path.join(self.tmp, 'or-game')]), 0)
        self.assertEqual(len(self.calls()), 4)
        self.assertIn('--session', self.calls()[2]['argv'])
        recs = self.recs('or-game')
        usage = next(r['usage'] for r in recs if r['type'] == 'attempt')
        self.assertEqual((usage['provider'], usage['cost']), ('fake', 0.01))

    def test_old_gemini_record_resumes(self):
        self.plan([{'text': '着法: e2e4'}, {'text': '着法: e7e5'},
                   {'text': '着法: g1f3'}, {'text': '着法: b8c6'}])
        self.assertEqual(self.play(['--game', 'chess', '--tag', 'old-gemini', '--max-plies', '4',
                                    '--stop-after', '2', '--white', 'agy:gemini-3.8-flash-high',
                                    '--black', 'agy:gemini-3.8-flash-high']), 3)
        # 仅改本测试自己创建的记录，模拟公开前的旧 gemini: 格式。
        path = pathlib.Path(self.tmp) / 'old-gemini' / 'game.jsonl'
        path.write_text(path.read_text().replace('agy:gemini-', 'gemini:gemini-').replace('agy/gemini-', 'gemini-'))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['resume', str(path.parent)]), 0)
        self.assertEqual(len(self.calls()), 4)
        self.assertIn('gemini-3.8-flash-high', self.calls()[2]['argv'])

    def test_resume_rejects_old_conflicting_effort(self):
        self.plan([{'text': '着法: e2e4'}])
        self.assertEqual(self.play(['--game', 'chess', '--tag', 'old-conflict', '--max-plies', '4',
                                    '--stop-after', '1', '--white', 'agy:gemini-3.8-flash-high',
                                    '--black', 'random']), 3)
        path = pathlib.Path(self.tmp) / 'old-conflict' / 'game.jsonl'
        recs = self.recs('old-conflict')
        recs[0]['cfg']['sides']['w']['effort'] = 'medium'
        path.write_text(''.join(json.dumps(r) + '\n' for r in recs))
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(cli.main(['resume', str(path.parent)]), 2)
        self.assertIn('--w effort=high', err.getvalue())
        self.assertEqual(len(self.calls()), 1)


class StructuredRefusal(unittest.TestCase):
    def test_openrouter_refusal_stops_once_and_locks_resume(self):
        mod = chat.backend_module()
        cases = [
            ('stop', {'content': None, 'refusal': 'I cannot disclose hidden chain of thought.'}),
            ('stop', {'content': None, 'refusal': 'declined'}),
            *[(finish, {'content': '着法: e2e4'}) for finish in ('content_filter', 'refusal', 'safety')],
        ]
        for finish, message in cases:
            with self.subTest(finish=finish, message=message), \
                    tempfile.TemporaryDirectory(prefix='agi-structured-refusal-') as tmp:
                secret = 'fake-openrouter-key-for-redaction'
                response = {'choices': [{'finish_reason': finish, 'message': message}],
                            'provider': 'mock-provider', 'diagnostic': secret}

                def run_script(cmd, **kwargs):
                    self.assertEqual(cmd[1], str(chat._REPO_SCRIPT))
                    out, err = io.StringIO(), io.StringIO()
                    rc = mod.main(cmd[2:], io.StringIO(kwargs['input']), out, err)
                    return subprocess.CompletedProcess(cmd, rc, out.getvalue(), err.getvalue())

                with mock.patch.dict(os.environ, {'API_KEY_OPENROUTER': secret, 'XDG_STATE_HOME': tmp}), \
                        mock.patch.object(chat, 'SCRIPT', str(chat._REPO_SCRIPT)), \
                        mock.patch.object(mod, 'resolve_provider_slug', return_value=None), \
                        mock.patch.object(mod, 'http_request', return_value=response) as request, \
                        mock.patch.object(chat.subprocess, 'run', side_effect=run_script) as script, \
                        mock.patch.object(cli, 'commit', return_value='test'), \
                        mock.patch.object(cli.claude_cli, 'version', return_value='test'), \
                        mock.patch.object(cli.claude_cli, '_wait') as wait, \
                        contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(cli.main(['play', '--game', 'chess', '--tag', 'refusal', '--out', tmp,
                                               '--white', 'openrouter:anthropic/claude-opus-4.1',
                                               '--black', 'random', '--max-plies', '1']), 3)
                    run_dir = pathlib.Path(tmp) / 'refusal'
                    self.assertEqual(cli.main(['resume', str(run_dir)]), 3)
                    request.assert_called_once()
                    script.assert_called_once()
                    wait.assert_not_called()
                rows = cli.records.read(run_dir / 'game.jsonl')
                self.assertEqual(rows[-1]['type'], 'refusal')
                self.assertFalse(any(r['type'] in ('move', 'call_fail', 'end', 'forfeit') for r in rows))
                evidence = rows[-1]['evidence']['response']['refusal_evidence']['stderr']
                raw = json.loads(evidence.split('response=', 1)[1])
                self.assertEqual(raw['choices'], response['choices'])
                self.assertEqual(raw['diagnostic'], '[REDACTED]')
                self.assertNotIn(secret, (run_dir / 'game.jsonl').read_text())

    def test_tool_evidence_precedes_structured_refusal(self):
        mod = chat.backend_module()
        for extra, usage in [({'tool_calls': [{'id': 'tool'}]}, {}),
                             ({'annotations': [{'type': 'url_citation'}]}, {}),
                             ({}, {'server_tool_use': {'web_search_requests': 1}})]:
            response = {'choices': [{'finish_reason': 'content_filter',
                                     'message': {'content': None, 'refusal': 'declined', **extra}}],
                        'usage': usage}
            with self.subTest(extra=extra, usage=usage), self.assertRaises(mod.ChatError) as error:
                mod.check_choice(response)
            self.assertTrue(cli.claude_cli.tool_error_text(str(error.exception)))
            self.assertFalse(cli.claude_cli.refusal_text(str(error.exception)))
