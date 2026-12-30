"""用两个临时脚本分别模拟 PATH 中的 claude 和自选执行器，不读取真实会话。"""
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agi_chess import chat, claude_cli


FAKE = """
import json, os, sys
from pathlib import Path

root = Path(__file__).parent
with (root / 'calls').open('a') as log:
    print(json.dumps(dict(exe=__file__, args=sys.argv[1:], stdin=sys.stdin.read(),
                          env=dict(os.environ), cwd=os.getcwd())), file=log)
code, data = json.loads((root / 'plan').read_text())
print('private diagnostic', file=sys.stderr)
print('RUN_ID=' + 'a' * 32, file=sys.stderr)
print(json.dumps(data))
sys.exit(code)
"""
SETTING = 'LLM_CHAT_CLAUDE_EXECUTABLE'


class ClaudeExecutor(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.local = self.root / 'claude'
        self.custom = self.root / 'custom executor'
        for exe in (self.local, self.custom):
            exe.write_text(f'#!{sys.executable}\n' + FAKE)
            exe.chmod(0o700)
        self.sessions = self.root / 'sessions'
        env = mock.patch.dict(os.environ, {
            'HOME': str(self.root), 'XDG_STATE_HOME': str(self.root), 'PATH': str(self.root),
            'SSH_AUTH_SOCK': 'fake-socket', 'ANTHROPIC_API_KEY': 'unused', 'ANTHROPIC_BASE_URL': 'unused',
            'LLM_CHAT_TIMEOUT': '999', 'CLAUDE_CODE_MAX_OUTPUT_TOKENS': '888', SETTING: str(self.custom),
        }, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.mod = chat.backend_module()
        self.plan()

    def plan(self, code=0, **changes):
        data = dict(subtype='success', result='Move: e2e4', total_cost_usd=0.5,
                    modelUsage={'claude-test': {'outputTokens': 3}},
                    usage={'output_tokens': 3, 'cache_read_input_tokens': 2})
        (self.root / 'plan').write_text(json.dumps([code, {**data, **changes}]))

    def calls(self):
        path = self.root / 'calls'
        return [json.loads(s) for s in path.read_text().splitlines()] if path.exists() else []

    def turn(self, *extra, sid=None, error=None):
        out, err = io.StringIO(), io.StringIO()
        args = ['-m', 'opus', '-e', 'medium', '--timeout', '12.5', '--sessions-dir', str(self.sessions), *extra]
        args += ['--session', sid] if sid else ['--system', 'test system']
        rc = self.mod.main(args, io.StringIO('prompt\nline two'), out, err)
        if error:
            self.assertEqual(rc, 1, err.getvalue())
            self.assertEqual(out.getvalue(), '')
            self.assertIn(error, err.getvalue())
            return err.getvalue()
        self.assertEqual(rc, 0, err.getvalue())
        self.assertEqual(out.getvalue(), 'Move: e2e4\n')
        return json.loads(err.getvalue().split(chat.META)[-1])

    def test_arguments_environment_and_resume(self):
        alias = self.root / 'alias'
        alias.symlink_to(self.custom)
        os.environ[SETTING] = str(alias)
        first = self.turn('--max-tokens', '42')
        saved = chat.read_session(first['session'], self.sessions)
        self.assertEqual(saved['claude_executor_sha256'], hashlib.sha256(os.fsencode(self.custom)).hexdigest())
        self.assertNotIn(str(self.root), json.dumps(saved))
        call, = self.calls()
        self.assertEqual(call['exe'], str(self.custom))
        self.assertEqual(call['cwd'], str(self.root / 'llm-chat' / 'empty'))
        self.assertEqual(call['stdin'], 'prompt\nline two')
        self.assertEqual(call['args'], [
            '-p', '--safe-mode', '--setting-sources', '', '--tools', '', '--strict-mcp-config',
            '--disallowedTools', 'mcp__*', '--disable-slash-commands', '--system-prompt', 'test system',
            '--model', 'opus', '--output-format', 'json', '--effort', 'medium', '--session-id', saved['backend_session']])
        env = call['env']
        self.assertEqual(env['CLAUDE_CODE_MAX_OUTPUT_TOKENS'], '42')
        self.assertEqual(env['SSH_AUTH_SOCK'], 'fake-socket')
        self.assertEqual(env['LLM_CHAT_TIMEOUT'], '12.5')
        for key in (SETTING, 'ANTHROPIC_API_KEY', 'ANTHROPIC_BASE_URL'):
            self.assertNotIn(key, env)
        self.assertEqual((first['model'], first['output_tokens'], first['cache_read']), ('claude-test', 3, 2))
        os.environ[SETTING] = str(self.custom)
        self.plan(total_cost_usd=0.75)
        second = self.turn(sid=first['session'])
        self.assertEqual(second['cost_usd'], 0.25)
        again = self.calls()[1]
        self.assertEqual(again['args'][-2:], ['--resume', saved['backend_session']])
        self.assertNotIn('CLAUDE_CODE_MAX_OUTPUT_TOKENS', again['env'])

    def test_invalid_path_never_falls_back(self):
        for path in ('', 'claude', str(self.root), str(self.root / 'absent'), str(self.root / 'plan')):
            with self.subTest(path=path):
                os.environ[SETTING] = path
                self.turn(error=SETTING)
        broken = self.root / 'broken'
        os.environ[SETTING] = str(broken)
        for content in ('invalid executable', f'#!{self.root}/missing-interpreter\n'):
            broken.write_text(content)
            broken.chmod(0o700)
            self.assertNotIn(str(self.root), self.turn(error='cannot run Claude executable'))
        with mock.patch.object(self.mod.subprocess, 'Popen', side_effect=FileNotFoundError(2, 'missing', str(broken))):
            self.assertNotIn(str(self.root), self.turn(error='cannot run Claude executable'))
        self.assertFalse(self.calls())

    def test_session_pin_including_legacy_local(self):
        remote = self.turn()['session']
        os.environ[SETTING] = str(self.local)
        self.turn(sid=remote, error='executor changed')
        del os.environ[SETTING]
        self.turn(sid=remote, error='executor changed')
        local = self.turn()['session']
        self.assertNotIn('claude_executor_sha256', chat.read_session(local, self.sessions))
        self.turn(sid=local)
        os.environ[SETTING] = str(self.custom)
        self.turn(sid=local, error='executor changed')
        self.assertEqual([c['exe'] for c in self.calls()], [str(self.custom), str(self.local), str(self.local)])
        for key in ('SSH_AUTH_SOCK', 'LLM_CHAT_TIMEOUT'):
            self.assertNotIn(key, self.calls()[1]['env'])

    def test_drop_thinking_rejected_before_local_transcript(self):
        with mock.patch.object(self.mod, 'drop_claude_thinking') as drop:
            self.turn('--drop-thinking', error='--drop-thinking')
            del os.environ[SETTING]
            local = self.turn('--drop-thinking')['session']
            os.environ[SETTING] = str(self.custom)
            self.turn(sid=local, error='--drop-thinking')
            drop.assert_not_called()
        self.assertEqual(len(self.calls()), 1)

    def test_failure_and_tool_evidence(self):
        self.plan(code=9)
        self.turn(error='exit 9')
        self.plan(code=9, permission_denials=[{'tool': 'Bash'}])
        self.assertTrue(claude_cli.tool_error_text(self.turn(error='called a tool')))
        self.plan(stop_reason='tool_use')
        self.assertTrue(claude_cli.tool_error_text(self.turn(error='called a tool')))
        self.assertFalse(list(self.sessions.glob('*.json')))
        self.assertEqual(len(self.calls()), 3)

    def test_transcript_refusal_reaches_chess(self):
        self.plan(code=1, is_error=True, stop_reason='refusal', result='safeguard flagged')
        cmd = [sys.executable, str(chat._REPO_SCRIPT), '-m', 'opus', '--system', 'test']
        out, err, _ = chat.run(cmd, 'test', self.root, dict(os.environ), 10)
        self.assertIn('safeguard flagged', err)
        self.assertTrue(claude_cli.flagged(json.loads(out)))
        self.assertEqual(len(self.calls()), 1)

    def test_explicit_refusal_takes_priority_over_tool_evidence(self):
        self.plan(code=1, is_error=True, stop_reason='refusal', result='',
                  permission_denials=[{'tool': 'Bash'}], usage={'server_tool_use': {'search': 1}})
        err = self.turn(error='stop_reason=refusal')
        self.assertIn('RUN_ID=' + 'a' * 32, err)
        self.assertTrue(claude_cli.refusal_text(err))
        self.assertFalse(claude_cli.tool_error_text(err))
        self.assertFalse(list(self.sessions.glob('*.json')))

    def test_empty_and_tool_errors_retain_only_run_id_from_stderr(self):
        cmd = [sys.executable, str(chat._REPO_SCRIPT), '-m', 'opus', '--system', 'test']
        for code, changes in [(0, {'result': '  '}), (0, {'usage': {'server_tool_use': {'search': 1}}}),
                              (1, {'is_error': True, 'stop_reason': 'tool_use',
                                   'result': 'tool event in Claude transcript'})]:
            with self.subTest(changes=changes):
                self.plan(code, **changes)
                out, err, rc = chat.run(cmd, 'test', self.root, dict(os.environ), 10)
                self.assertEqual((out, rc), ('', 1))
                self.assertIn('RUN_ID=' + 'a' * 32, err)
                self.assertNotIn('private diagnostic', err)
                if changes.get('result') == '  ':
                    self.assertIn('empty answer', err)
                else:
                    self.assertTrue(claude_cli.tool_error_text(err))

    def test_timeout_preserves_run_id_and_safety_without_transport_logs(self):
        run_id = 'RUN_ID=' + 'a' * 32
        logs = 'private diagnostic\n' + run_id + '\nRUN_ID=private\n'
        with mock.patch.object(self.mod, 'run_process', return_value=(None, 'private response', logs)) as run:
            err = self.turn(error='timed out')
            self.assertIn(run_id, err)
            self.assertNotIn('private', err)
            self.assertEqual(run.call_args.args[4], 32.5)
            self.assertTrue(run.call_args.kwargs['return_on_timeout'])
        for reason, marker in [('refusal', 'stop_reason=refusal'), ('tool_use', 'called a tool')]:
            payload = json.dumps({'stop_reason': reason})
            with mock.patch.object(self.mod, 'run_process', return_value=(None, payload, logs)):
                self.assertIn(run_id, self.turn(error=marker))
        self.assertFalse(list(self.sessions.glob('*.json')))

    def rate_limit_payload(self, **overrides):
        base = dict(
            type='result', subtype='success', is_error=True, stop_reason='stop_sequence',
            terminal_reason='api_error', api_error_status=429, api_error_type='rate_limit_error',
            api_error='usage_limit_reached', safety_stops=0, permission_denials=[],
            result="You've hit your 5-hour limit · resets 1:20am (America/Chicago)",
            total_cost_usd=0.0,
            usage={'input_tokens': 0, 'output_tokens': 0, 'cache_read_input_tokens': 0,
                   'cache_creation_input_tokens': 0, 'output_tokens_details': {'thinking_tokens': 0},
                   'cache_creation': {'ephemeral_1h_input_tokens': 0, 'ephemeral_5m_input_tokens': 0},
                   'server_tool_use': {'web_search_requests': 0, 'web_fetch_requests': 0},
                   'iterations': []},
            modelUsage={},
        )
        base.update(overrides)
        return base

    def test_deterministic_rate_limit_structured_error(self):
        # Turn 1 rate limit: emits structured rate_limit error, does not save session.
        self.plan(code=1, **self.rate_limit_payload())
        err = self.turn(error='5-hour limit')
        self.assertIn('RUN_ID=' + 'a' * 32, err)
        self.assertNotIn('private diagnostic', err)
        meta = chat.strict_error_meta(err)
        self.assertEqual(meta, {'backend': 'claude', 'category': 'rate_limit', 'kind': 'rate_limit',
                                'source': 'rate_limit', 'dispatched': True, 'returncode': 1, 'api_error_status': 429})
        self.assertTrue(chat.claude_rate_limit('', err, 1, False))
        self.assertFalse(list(self.sessions.glob('*.json')))

        # Default local Claude (without LLM_CHAT_CLAUDE_EXECUTABLE) does NOT emit structured rate_limit.
        with mock.patch.dict(os.environ):
            del os.environ[SETTING]
            err_local = self.turn(error='5-hour limit')
            self.assertNotEqual((chat.strict_error_meta(err_local) or {}).get('kind'), 'rate_limit')
            self.assertFalse(chat.claude_rate_limit('', err_local, 1, False))

        # Resumed turn rate limit: session-cumulative modelUsage & total_cost_usd stay allowed if cost did not rise.
        self.plan(total_cost_usd=0.5)
        first = self.turn()
        saved = chat.read_session(first['session'], self.sessions)
        self.plan(code=1, **self.rate_limit_payload(
            session_id=saved['backend_session'], total_cost_usd=0.5,
            modelUsage={'claude-test': {'outputTokens': 889080}},
        ))
        err2 = self.turn(sid=first['session'], error='5-hour limit')
        self.assertTrue(chat.claude_rate_limit('', err2, 1, False))
        # Session total_cost baseline stays unchanged, so next real turn computes exact delta 0.25.
        self.plan(total_cost_usd=0.75)
        second = self.turn(sid=first['session'])
        self.assertAlmostEqual(second['cost_usd'], 0.25)

    def test_rate_limit_rejects_ambiguous_or_unsafe_payloads(self):
        self.plan(total_cost_usd=0.5)
        first = self.turn()
        saved = chat.read_session(first['session'], self.sessions)
        zero_usage = self.rate_limit_payload()['usage']
        cases = [
            ('refusal_stop', 1, self.rate_limit_payload(stop_reason='refusal'), 'refusal'),
            ('refusal_finish', 1, self.rate_limit_payload(finish_reason='refusal'), 'refusal'),
            ('refusal_text', 1, self.rate_limit_payload(result='safeguards flagged; rate limit'), 'refusal'),
            ('tool_denial', 1, self.rate_limit_payload(permission_denials=[{'tool': 'Bash'}]), 'tool'),
            ('server_tool', 1, self.rate_limit_payload(usage={**zero_usage, 'server_tool_use': {'search': 1}}), 'tool'),
            ('server_tool_str', 1, self.rate_limit_payload(usage={**zero_usage, 'server_tool_use': {'web_search_requests': '1'}}), 'error'),
            ('server_tool_none', 1, self.rate_limit_payload(usage={**zero_usage, 'server_tool_use': {'web_search_requests': None}}), 'error'),
            ('disconnect_255', 255, self.rate_limit_payload(), 'error'),
            ('exit_0', 0, self.rate_limit_payload(), 'error'),
            ('is_error_false', 1, self.rate_limit_payload(is_error=False), 'error'),
            ('missing_429', 1, self.rate_limit_payload(api_error_status=None), 'error'),
            ('missing_terminal', 1, self.rate_limit_payload(terminal_reason=None), 'error'),
            ('wrong_error_type', 1, self.rate_limit_payload(api_error_type='invalid_request_error'), 'error'),
            ('safety_stops', 1, self.rate_limit_payload(safety_stops=1), 'error'),
            ('missing_safety_stops', 1, self.rate_limit_payload(safety_stops=None), 'error'),
            ('nonzero_out', 1, self.rate_limit_payload(usage={**zero_usage, 'output_tokens': 1}), 'error'),
            ('nonzero_in', 1, self.rate_limit_payload(usage={**zero_usage, 'input_tokens': 1}), 'error'),
            ('nonzero_cache', 1, self.rate_limit_payload(usage={**zero_usage, 'cache_read_input_tokens': 5}), 'error'),
            ('nonzero_think', 1, self.rate_limit_payload(usage={**zero_usage, 'output_tokens_details': {'thinking_tokens': 1}}), 'error'),
            ('nonzero_think_top', 1, self.rate_limit_payload(usage={**zero_usage, 'thinking_tokens': 1}), 'error'),
            ('nonzero_reasoning_top', 1, self.rate_limit_payload(usage={**zero_usage, 'reasoning_tokens': 8}), 'error'),
            ('nonempty_iters', 1, self.rate_limit_payload(usage={**zero_usage, 'iterations': [{'output_tokens': 0}]}), 'error'),
            ('missing_usage', 1, self.rate_limit_payload(usage={}), 'error'),
            ('missing_cost', 1, self.rate_limit_payload(total_cost_usd=None), 'error'),
            ('cost_increased', 1, self.rate_limit_payload(total_cost_usd=0.6), 'error'),
            ('cost_dropped', 1, self.rate_limit_payload(total_cost_usd=0.1), 'error'),
            ('cost_dropped_tiny', 1, self.rate_limit_payload(total_cost_usd=0.4999999995), 'error'),
            ('cost_negative', 1, self.rate_limit_payload(total_cost_usd=-0.1), 'error'),
            ('session_mismatch', 1, self.rate_limit_payload(session_id='other-session'), 'error'),
            ('move_in_result', 1, self.rate_limit_payload(result='Move: e2e4'), 'error'),
            ('bare_move_result', 1, self.rate_limit_payload(result='e2e4'), 'error'),
            ('markdown_move_result', 1, self.rate_limit_payload(result='**Move: e2e4**'), 'error'),
            ('prefix_plus_move', 1, self.rate_limit_payload(result='Rate limit reached. Move: e2e4'), 'error'),
            ('hit_your_opponent', 1, self.rate_limit_payload(result='You have hit your opponent with a fork.'), 'error'),
            ('hit_your_e2e4_limit', 1, self.rate_limit_payload(result='You have hit your e2e4 limit'), 'error'),
            ('fake_tz_prose', 1, self.rate_limit_payload(result='Rate limit reached · resets 5pm (White should play e2e4)'), 'error'),
            ('fake_tz_move', 1, self.rate_limit_payload(result='Rate limit reached · resets 5pm (e2e4)'), 'error'),
            ('unicode_sep_move', 1, self.rate_limit_payload(result='Rate limit reached\u2028Move: e2e4'), 'error'),
            ('partial_analysis', 1, self.rate_limit_payload(result='White prepares a kingside attack.'), 'error'),
            ('multiline_result', 1, self.rate_limit_payload(result="You've hit your limit\nMove: e2e4"), 'error'),
            ('nonempty_content', 1, self.rate_limit_payload(content=[{'type': 'text', 'text': 'hi'}]), 'error'),
        ]
        for name, code, payload, want_kind in cases:
            with self.subTest(case=name):
                self.plan(code=code, **payload)
                err = self.turn(sid=first['session'], error='llm-chat: error:')
                meta = chat.strict_error_meta(err)
                self.assertIsNotNone(meta, err)
                self.assertEqual(meta['kind'], want_kind, err)
                self.assertFalse(chat.claude_rate_limit('', err, 1, False), name)
        # Fresh session with non-zero modelUsage (including webSearchRequests) or tiny non-zero cost fails closed.
        for name, overrides in (
                ('fresh_model_usage', dict(modelUsage={'claude-test': {'outputTokens': 5}})),
                ('fresh_model_search', dict(modelUsage={'claude-test': {'webSearchRequests': 1}})),
                ('fresh_cost_positive', dict(total_cost_usd=0.05)),
                ('fresh_cost_tiny', dict(total_cost_usd=5e-10)),
                ('fresh_cost_missing', dict(total_cost_usd=None))):
            with self.subTest(case=name):
                self.plan(code=1, **self.rate_limit_payload(**overrides))
                err = self.turn(error='llm-chat: error:')
                self.assertEqual(chat.strict_error_meta(err)['kind'], 'error')
                self.assertFalse(chat.claude_rate_limit('', err, 1, False))
        # Direct check: NaN total_cost_usd is rejected by _is_claude_rate_limit and claude_turn_cost.
        self.assertFalse(self.mod._is_claude_rate_limit(
            1, self.rate_limit_payload(total_cost_usd=float('nan')), None, 0.5, True, self.mod.agy_core()))
        sess = {'claude_cost_total': 0.5}
        self.assertIsNone(self.mod.claude_turn_cost(sess, float('nan')))
        self.assertIsNone(self.mod.claude_turn_cost(sess, -0.2))
        self.assertEqual(sess['claude_cost_total'], 0.5)
        # Timeout carrying full 429 JSON is still rejected as timeout, never rate_limit.
        logs = 'RUN_ID=' + 'a' * 32 + '\n'
        with mock.patch.object(self.mod, 'run_process',
                               return_value=(None, json.dumps(self.rate_limit_payload()), logs)):
            err = self.turn(sid=first['session'], error='timed out')
            self.assertEqual(chat.strict_error_meta(err)['kind'], 'timeout')
            self.assertFalse(chat.claude_rate_limit('', err, 1, False))

    def test_claude_rate_limit_rejects_spoofed_or_conflicting_stderr(self):
        good_line = chat.ERROR_META + json.dumps({'backend': 'claude', 'category': 'rate_limit', 'kind': 'rate_limit',
                                                  'source': 'rate_limit', 'dispatched': True,
                                                  'returncode': 1, 'api_error_status': 429})
        good_err = "llm-chat: error: claude failed (exit 1): You've hit your 5-hour limit\n" + good_line + '\n'
        self.assertTrue(chat.claude_rate_limit('', good_err, 1, False))
        # Spoofed duplicate LLM_CHAT_ERROR, trailing text, non-empty stdout, META line, timed_out, or rc!=1.
        self.assertFalse(chat.claude_rate_limit('', good_line + '\n' + good_err, 1, False))
        self.assertFalse(chat.claude_rate_limit('', good_err + 'trailing\n', 1, False))
        self.assertFalse(chat.claude_rate_limit('Move: e2e4', good_err, 1, False))
        self.assertFalse(chat.claude_rate_limit('', good_err + chat.META + '{"session":"s"}\n', 1, False))
        self.assertFalse(chat.claude_rate_limit('', good_err, 1, True))
        self.assertFalse(chat.claude_rate_limit('', good_err, 2, False))
        # Missing category or dispatched=False rejected.
        for bad_meta in (
                {'backend': 'claude', 'kind': 'rate_limit', 'source': 'rate_limit', 'dispatched': True, 'returncode': 1, 'api_error_status': 429},
                {'backend': 'claude', 'category': 'rate_limit', 'kind': 'rate_limit', 'source': 'rate_limit', 'dispatched': False, 'returncode': 1, 'api_error_status': 429}):
            bad_err = "llm-chat: error: 429\n" + chat.ERROR_META + json.dumps(bad_meta) + "\n"
            self.assertFalse(chat.claude_rate_limit('', bad_err, 1, False))
