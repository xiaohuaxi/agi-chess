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
