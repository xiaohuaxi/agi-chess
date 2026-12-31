"""外部 Responses 执行器（responses:<full-model>）离线单测，使用临时 mock 可执行脚本，绝不调用真实模型。"""
import contextlib
import hashlib
import io
import json
import os
import site
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agi_chess import batch, chat, chess_ as C, claude_cli, cli, records, runner

EXECUTOR_ENV = 'LLM_CHAT_RESPONSES_EXECUTABLE'

FAKE_EXECUTOR = r"""
import json, os, sys, time
from pathlib import Path

root = Path(__file__).parent
req = json.loads(sys.stdin.read())
with (root / 'calls.jsonl').open('a', encoding='utf-8') as log:
    log.write(json.dumps({
        'exe': __file__,
        'req': req,
        'env': dict(os.environ),
        'cwd': os.getcwd(),
    }, ensure_ascii=False) + '\n')

plan_path = root / 'plan.json'
plan = json.loads(plan_path.read_text(encoding='utf-8')) if plan_path.exists() else {}
action = req.get('action')

if action == 'preflight':
    pf_raw = plan.get('preflight')
    if isinstance(pf_raw, list) and pf_raw:
        pidx_path = root / 'preflight_idx'
        pidx = int(pidx_path.read_text()) if pidx_path.exists() else 0
        pidx_path.write_text(str(pidx + 1))
        pf = dict(pf_raw[min(pidx, len(pf_raw) - 1)])
    elif isinstance(pf_raw, dict):
        pf = dict(pf_raw)
    else:
        pf = {'protocol_version': 1, 'ok': True}
    sleep_s = pf.pop('_sleep', 0)
    if sleep_s:
        time.sleep(sleep_s)
    if pf.get('_stderr'):
        sys.stderr.write(pf.pop('_stderr'))
    if '_raw_stdout' in pf:
        sys.stdout.write(pf['_raw_stdout'])
        sys.exit(pf.pop('_code', 1))
    code = pf.pop('_code', 0)
    print(json.dumps(pf, ensure_ascii=False))
    sys.exit(code)

if action == 'inspect_session':
    override = plan.get('inspect_override')
    if override is not None:
        ov = dict(override) if isinstance(override, dict) else {}
        sleep_s = ov.pop('_sleep', 0)
        if sleep_s:
            time.sleep(sleep_s)
        if ov.get('_stderr'):
            sys.stderr.write(ov.pop('_stderr'))
        if '_raw_stdout' in ov:
            sys.stdout.write(ov['_raw_stdout'])
            sys.exit(ov.pop('_code', 1))
        code = ov.pop('_code', 0 if ov.get('ok') else 1) if isinstance(override, dict) else 1
        print(json.dumps(ov if isinstance(override, dict) else override, ensure_ascii=False))
        sys.exit(code)
    sdir = Path(req['sessions_dir'])
    sid = req['session_id']
    spath = sdir / f'{sid}.json'
    if not spath.exists():
        print(json.dumps({'protocol_version': 1, 'ok': True, 'exists': False, 'turns': 0, 'session_id': sid}))
        sys.exit(0)
    try:
        saved = json.loads(spath.read_text(encoding='utf-8'))
        turns = saved['turns']
        if not isinstance(turns, int) or isinstance(turns, bool) or turns < 0:
            raise ValueError('bad turns')
    except Exception as exc:
        print(json.dumps({
            'protocol_version': 1, 'ok': False, 'error_kind': 'storage_error',
            'message': f'corrupted session file: {exc}',
        }))
        sys.exit(1)
    print(json.dumps({'protocol_version': 1, 'ok': True, 'exists': True, 'turns': turns, 'session_id': sid}))
    sys.exit(0)

if action == 'call':
    idx_path = root / 'call_idx'
    idx = int(idx_path.read_text()) if idx_path.exists() else 0
    idx_path.write_text(str(idx + 1))
    steps = plan.get('calls') or []
    step = dict(steps[min(idx, len(steps) - 1)]) if steps else {'text': 'Move: e2e4'}

    sleep_s = step.pop('_sleep', 0)
    if sleep_s:
        pre_out = step.pop('_pre_stdout', None)
        if pre_out is not None:
            sys.stdout.write(pre_out)
            sys.stdout.flush()
        time.sleep(sleep_s)

    if '_raw_stdout' in step:
        sys.stdout.write(step['_raw_stdout'])
        if step.get('_stderr'):
            sys.stderr.write(step['_stderr'])
        sys.exit(step.get('_code', 1))

    if step.get('_stderr'):
        sys.stderr.write(step['_stderr'])

    sdir = Path(req['sessions_dir'])
    sid = req['session_id']
    spath = sdir / f'{sid}.json'
    prev_turns = 0
    if spath.exists():
        prev_turns = json.loads(spath.read_text(encoding='utf-8')).get('turns', 0)

    if step.get('_commit_before_fail'):
        spath.write_text(json.dumps({'session_id': sid, 'turns': req['expected_turn']}), encoding='utf-8')

    if step.get('ok') is False or step.get('error_kind'):
        code = step.pop('_code', 1)
        out = {
            'protocol_version': step.get('protocol_version', 1),
            'ok': False,
            'error_kind': step.get('error_kind', 'backend'),
            'dispatched': step.get('dispatched', True),
            'session_committed': step.get('session_committed', False),
            'committed_turn': step.get('committed_turn', prev_turns),
            'session_id': sid,
            'message': step.get('message', 'simulated failure'),
            'raw_error': step.get('raw_error'),
        }
        if 'partial_text' in step:
            out['partial_text'] = step['partial_text']
        if 'usage' in step:
            out['usage'] = step['usage']
        if step.get('_omit_dispatched'):
            out.pop('dispatched', None)
        print(json.dumps(out, ensure_ascii=False))
        sys.exit(code)

    commit = step.get('session_committed', True)
    turn_val = step.get('turn', req['expected_turn'])
    if commit and step.get('_write_store', True):
        spath.write_text(json.dumps({'session_id': sid, 'turns': req['expected_turn']}), encoding='utf-8')
    if step.get('_chmod_sessions_ro'):
        os.chmod(sdir.parent / 'sessions', 0o500)
    out = {
        'protocol_version': step.get('protocol_version', 1),
        'ok': step.get('ok', True),
        'session_id': step.get('session_id', sid),
        'turn': turn_val,
        'session_committed': commit,
        'text': step.get('text', 'Move: e2e4'),
        'response_id': step.get('response_id', f'resp_{idx + 1}'),
        'model': step.get('model', req['model']),
        'usage': step.get('usage', {
            'input_tokens': 2545,
            'output_tokens': 38,
            'reasoning_tokens': 17,
            'cache_read_tokens': 2479,
            'cache_write_tokens': 0,
        }),
        'policy_warning': step.get('policy_warning'),
    }
    print(json.dumps(out, ensure_ascii=False))
    sys.exit(step.get('_code', 0))

print(json.dumps({'protocol_version': 1, 'ok': False, 'error_kind': 'backend', 'message': f'unknown action {action}'}))
sys.exit(2)
"""


def _write_executor(path: Path, body: str = FAKE_EXECUTOR):
    path.write_text(f'#!{sys.executable}\n' + body, encoding='utf-8')
    path.chmod(0o700)


class _ResponsesTestBase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='agi-responses-test-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.exe = self.root / 'mock-executor'
        _write_executor(self.exe)
        self.other_exe = self.root / 'other-executor'
        _write_executor(self.other_exe)
        self.sessions = self.root / 'sessions'
        self.state = self.root / 'state'
        env = {
            'HOME': str(self.root / 'home'),
            'XDG_STATE_HOME': str(self.state),
            'XDG_CONFIG_HOME': str(self.root / 'config'),
            'PATH': str(self.root / 'empty-bin') + os.pathsep + os.environ.get('PATH', ''),
            'TMPDIR': str(self.root),
            'OPENAI_API_KEY': 'sk-should-not-pass-12345678',
            'API_KEY_OPENROUTER': 'or-secret-99999999',
            EXECUTOR_ENV: str(self.exe),
        }
        if site.ENABLE_USER_SITE and site.getuserbase():
            env['PYTHONUSERBASE'] = site.getuserbase()
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch.dict(os.environ, env, clear=True))
        stack.enter_context(mock.patch.object(chat, 'SCRIPT', str(chat._REPO_SCRIPT)))
        stack.enter_context(mock.patch.object(tempfile, 'tempdir', str(self.root)))
        self.mod = chat.backend_module()
        self.set_plan()

    def set_plan(self, calls=None, *, preflight=None, inspect_override=None):
        data = {}
        if calls is not None:
            data['calls'] = calls
        if preflight is not None:
            data['preflight'] = preflight
        if inspect_override is not None:
            data['inspect_override'] = inspect_override
        (self.root / 'plan.json').write_text(json.dumps(data), encoding='utf-8')
        for counter in ('call_idx', 'preflight_idx'):
            idx = self.root / counter
            if idx.exists():
                idx.unlink()

    def calls(self, action=None):
        path = self.root / 'calls.jsonl'
        if not path.exists():
            return []
        rows = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
        return [r for r in rows if action is None or r['req'].get('action') == action]

    def clear_calls(self):
        path = self.root / 'calls.jsonl'
        if path.exists():
            path.unlink()


class ResponsesLlmChatTest(_ResponsesTestBase):
    def turn(self, *extra, model='responses:gpt-6.3-astra', sid=None, prompt='Your move.', error=None):
        out, err = io.StringIO(), io.StringIO()
        args = ['-m', model, '-e', 'high', '--timeout', '12.5', '--sessions-dir', str(self.sessions), *extra]
        args += ['--session', sid] if sid else ['--system', 'You are a chess player.']
        rc = self.mod.main(args, io.StringIO(prompt), out, err)
        if error:
            self.assertEqual(rc, 1, err.getvalue())
            self.assertEqual(out.getvalue(), '')
            self.assertIn(error, err.getvalue())
            return err.getvalue()
        self.assertEqual(rc, 0, err.getvalue())
        meta = json.loads(err.getvalue().split(chat.META)[-1])
        return out.getvalue(), meta

    def test_stateful_turns_resume_drop_thinking_and_env_isolation(self):
        alias = self.root / 'exec-symlink'
        alias.symlink_to(self.exe)
        os.environ[EXECUTOR_ENV] = str(alias)
        self.set_plan([
            {
                'text': 'Move: e2e4',
                'model': 'gpt-6.3-astra-2026-12-01',
                'policy_warning': 'mild note',
                'usage': {
                    'input_tokens': 2545, 'output_tokens': 38, 'reasoning_tokens': 17,
                    'cache_read_tokens': 2479, 'cache_write_tokens': None,
                },
            },
            {
                'text': 'Move: g1f3',
                'usage': {
                    'input_tokens': 3000, 'output_tokens': 40, 'reasoning_tokens': 0,
                    'cache_read_tokens': 2900, 'cache_write_tokens': 0,
                },
            },
        ])
        out1, meta1 = self.turn()
        self.assertEqual(out1, 'Move: e2e4\n')
        self.assertEqual(meta1['model'], 'gpt-6.3-astra-2026-12-01')
        self.assertEqual(meta1['policy_warning'], 'mild note')
        self.assertEqual(meta1['input_tokens'], 2545)
        self.assertEqual(meta1['output_tokens'], 38)
        self.assertEqual(meta1['reasoning_tokens'], 17)
        self.assertEqual(meta1['cache_read'], 2479)
        self.assertIsNone(meta1['cache_write'])

        saved1 = chat.read_session(meta1['session'], self.sessions)
        self.assertEqual(saved1['backend'], 'responses')
        self.assertEqual(saved1['model'], 'gpt-6.3-astra')  # pinned requested model, not overwritten by snapshot
        self.assertEqual(saved1['responses_session_id'], meta1['session'].replace('-', ''))
        self.assertEqual(saved1['expected_turn'], 1)
        self.assertEqual(len(saved1['turns']), 1)
        self.assertFalse(saved1['drop_thinking'])
        self.assertEqual(saved1['responses_executor_sha256'], self.mod.responses_executor()[1])
        self.assertNotIn(str(self.root), json.dumps(saved1))

        # Switch back from symlink to real path: identical SHA-256 allows resume.
        os.environ[EXECUTOR_ENV] = str(self.exe)
        out2, meta2 = self.turn(sid=meta1['session'], prompt='Next move.')
        self.assertEqual(out2, 'Move: g1f3\n')
        self.assertEqual(meta2['reasoning_tokens'], 0)
        self.assertEqual(meta2['cache_write'], 0)

        c1, c2 = self.calls('call')
        self.assertEqual(c1['req']['protocol_version'], 1)
        self.assertEqual(c1['req']['model'], 'gpt-6.3-astra')
        self.assertEqual(c1['req']['effort'], 'high')
        self.assertFalse(c1['req']['resume'])
        self.assertEqual(c1['req']['expected_turn'], 1)
        self.assertFalse(c1['req']['drop_thinking'])
        self.assertIsNone(c1['req']['json_schema'])
        self.assertEqual(c1['req']['timeout'], 12.5)
        self.assertEqual(c1['env']['LLM_CHAT_TIMEOUT'], '13')
        self.assertNotIn('OPENAI_API_KEY', c1['env'])
        self.assertNotIn('API_KEY_OPENROUTER', c1['env'])
        self.assertNotIn(EXECUTOR_ENV, c1['env'])

        resp_dir = Path(c1['req']['sessions_dir'])
        self.assertEqual(resp_dir, (self.root / 'responses-sessions').resolve())
        self.assertEqual(stat.S_IMODE(resp_dir.stat().st_mode), 0o700)
        self.assertFalse((self.state / 'llm-chat' / 'responses-sessions').exists())

        self.assertTrue(c2['req']['resume'])
        self.assertEqual(c2['req']['expected_turn'], 2)
        self.assertEqual(c2['req']['session_id'], c1['req']['session_id'])
        self.assertEqual(c2['req']['model'], 'gpt-6.3-astra')

        # Without --sessions-dir, underlying responses-sessions falls back to global state dir (mode 0o700).
        self.clear_calls()
        self.set_plan([{'text': 'Move: e2e4'}])
        out_fb, err_fb = io.StringIO(), io.StringIO()
        rc_fb = self.mod.main(
            ['-m', 'responses:gpt-6.3-astra', '-e', 'high', '--system', 'You are a chess player.'],
            io.StringIO('Your move.'), out_fb, err_fb,
        )
        self.assertEqual(rc_fb, 0, err_fb.getvalue())
        fb_dir = Path(self.calls('call')[0]['req']['sessions_dir'])
        self.assertEqual(fb_dir, (self.state / 'llm-chat' / 'responses-sessions').resolve())
        self.assertEqual(stat.S_IMODE(fb_dir.stat().st_mode), 0o700)

        # Switching model mid-session is rejected.
        self.turn(sid=meta1['session'], model='responses:gpt-6.2-astra', error='pinned to model')
        # Enabling --drop-thinking on a session started without it is rejected.
        self.turn('--drop-thinking', sid=meta1['session'], error='--drop-thinking is fixed')

        # New session with --drop-thinking propagates drop_thinking=True on both turns.
        self.clear_calls()
        self.set_plan([{'text': 'Move: d2d4'}, {'text': 'Move: c2c4'}])
        _, m_drop = self.turn('--drop-thinking')
        self.turn(sid=m_drop['session'])
        dc1, dc2 = self.calls('call')
        self.assertTrue(dc1['req']['drop_thinking'])
        self.assertTrue(dc2['req']['drop_thinking'])

    def test_json_schema_passthrough_and_non_responses_rejection(self):
        schema = {
            'type': 'object',
            'properties': {'move': {'type': 'string'}},
            'required': ['move'],
            'additionalProperties': False,
        }
        schema_file = self.root / 'move.schema.json'
        schema_file.write_text(json.dumps(schema), encoding='utf-8')
        self.set_plan([{'text': '{"move":"e2e4"}'}, {'text': '{"move":"g1f3"}'}])

        # JSON object string
        _, m1 = self.turn('--json-schema', json.dumps(schema))
        # File path
        self.turn('--json-schema', str(schema_file), sid=m1['session'])
        c1, c2 = self.calls('call')
        self.assertEqual(c1['req']['json_schema'], schema)
        self.assertEqual(c2['req']['json_schema'], schema)

        # Invalid schema values rejected with dispatched=False before dispatch.
        for bad in ('', '[1, 2]', '"hello"', '{bad json', str(self.root / 'missing.json')):
            with self.subTest(bad=bad):
                err = self.turn('--json-schema', bad, error='--json-schema')
                self.assertEqual(chat.error_meta(err)['dispatched'], False)

        # Non-responses backends reject --json-schema before any call.
        for other_model in ('gpt-6.3-astra', 'claude-opus-5-6', 'deepseek-v4-pro',
                            'gemini-4-neon', 'openrouter:openai/gpt-5'):
            with self.subTest(model=other_model):
                self.turn('--json-schema', json.dumps(schema), model=other_model,
                          error='--json-schema is supported only on responses:')

    def test_error_mapping_and_commit_invariants(self):
        cases = [
            ({'error_kind': 'refusal', 'message': 'refused or-secret-99999999'}, 'refusal', 'refusal', True),
            ({'error_kind': 'tool', 'message': 'unexpected function_call'}, 'tool', 'tool', True),
            ({'error_kind': 'circuit_open', 'dispatched': False,
              'message': 'blocked by content safety filters previously; stop_reason=refusal'},
             'circuit_open', 'circuit_open', False),
            ({'error_kind': 'timeout', 'message': 'request timed out'}, 'timeout', 'timeout', True),
            ({'error_kind': 'schema_error', 'message': 'invalid schema output'}, 'schema_error', 'schema_error', True),
            ({'error_kind': 'session_conflict', 'message': 'session exists'}, 'session_conflict', 'session_conflict', True),
            ({'error_kind': 'storage_error', 'message': 'disk write failed'}, 'storage_error', 'storage_error', True),
            ({'error_kind': 'auth', 'message': 'token expired'}, 'auth', 'auth', True),
            ({'error_kind': 'rate_limit', 'message': 'HTTP 429'}, 'rate_limit', 'rate_limit', True),
            ({'error_kind': 'backend', 'message': 'HTTP 502 or-secret-99999999'}, 'backend', 'backend', True),
        ]
        for step, want_kind, want_source, want_dispatched in cases:
            with self.subTest(kind=want_kind):
                self.set_plan([step])
                err = self.turn(error='llm-chat: error:')
                self.assertNotIn('or-secret-99999999', err)
                meta = chat.error_meta(err)
                self.assertEqual(meta['backend'], 'responses')
                self.assertEqual(meta['kind'], want_kind)
                self.assertEqual(meta['source'], want_source)
                self.assertEqual(meta['dispatched'], want_dispatched)
                if want_kind == 'circuit_open':
                    # circuit_open must NEVER be misclassified as player refusal or tool use.
                    self.assertFalse(claude_cli.refusal_text(err))
                    self.assertFalse(claude_cli.tool_error_text(err))
                elif want_kind == 'refusal':
                    self.assertTrue(claude_cli.refusal_text(err))
                elif want_kind == 'tool':
                    self.assertTrue(claude_cli.tool_error_text(err))

        # session_committed=False / turn mismatch / session_id mismatch -> storage_error, turns NOT advanced!
        self.set_plan([{'text': 'Move: e2e4'}])
        _, ok_meta = self.turn()
        sid = ok_meta['session']
        for name, bad_step in (
            ('uncommitted', {'text': 'Move: g1f3', 'session_committed': False, '_write_store': False}),
            ('turn_mismatch', {'text': 'Move: g1f3', 'turn': 9, '_write_store': False}),
            ('sid_mismatch', {'text': 'Move: g1f3', 'session_id': 'wrongsid', '_write_store': False}),
        ):
            with self.subTest(case=name):
                self.set_plan([bad_step])
                err = self.turn(sid=sid, error='llm-chat: error:')
                meta = chat.error_meta(err)
                self.assertEqual((meta['kind'], meta['source']), ('storage_error', 'storage_error'))
                saved = chat.read_session(sid, self.sessions)
                self.assertEqual(len(saved['turns']), 1)

        # Failure responses preserve session_committed, committed_turn, session_id, dispatched in LLM_CHAT_ERROR.
        self.set_plan([{
            'error_kind': 'backend',
            'dispatched': True,
            'session_committed': True,
            'committed_turn': 1,
            'message': 'dropped right after commit',
        }])
        err_cf = self.turn(error='llm-chat: error:')
        meta_cf = chat.error_meta(err_cf)
        self.assertIs(meta_cf['session_committed'], True)
        self.assertEqual(meta_cf['committed_turn'], 1)
        self.assertIs(meta_cf['dispatched'], True)
        self.assertTrue(isinstance(meta_cf['session_id'], str) and len(meta_cf['session_id']) == 32)

        # Strict v1 protocol validation rejects bool/invalid protocol_version, model, text, turn, and usage fields.
        strict_cases = [
            ('protocol_version_bool_ok', {'protocol_version': True, 'text': 'Move: e2e4'}, 'protocol'),
            ('protocol_version_bool_fail', {'protocol_version': True, 'error_kind': 'backend'}, 'protocol'),
            ('protocol_version_float', {'protocol_version': 1.0, 'text': 'Move: e2e4'}, 'protocol'),
            ('model_int', {'model': 3, 'text': 'Move: e2e4'}, 'protocol'),
            ('model_empty', {'model': '   ', 'text': 'Move: e2e4'}, 'protocol'),
            ('model_none', {'model': None, 'text': 'Move: e2e4'}, 'protocol'),
            ('text_non_str', {'text': 123}, 'protocol'),
            ('turn_bool', {'turn': True, 'text': 'Move: e2e4'}, 'storage_error'),
            ('usage_non_dict', {'text': 'Move: e2e4', 'usage': 'bad'}, 'protocol'),
            ('usage_neg_input', {'text': 'Move: e2e4', 'usage': {'input_tokens': -1}}, 'protocol'),
            ('usage_bool_output', {'text': 'Move: e2e4', 'usage': {'output_tokens': True}}, 'protocol'),
            ('usage_float_reasoning', {'text': 'Move: e2e4', 'usage': {'reasoning_tokens': 1.5}}, 'protocol'),
            ('usage_str_cache_read', {'text': 'Move: e2e4', 'usage': {'cache_read_tokens': '10'}}, 'protocol'),
            ('usage_bool_cache_write', {'text': 'Move: e2e4', 'usage': {'cache_write_tokens': False}}, 'protocol'),
        ]
        for label, bad_step, want_kind in strict_cases:
            with self.subTest(strict=label):
                self.set_plan([{**bad_step, '_write_store': False}])
                err_s = self.turn(error='llm-chat: error:')
                em_s = chat.error_meta(err_s)
                self.assertEqual(em_s['kind'], want_kind)
                if bad_step.get('error_kind') is None:
                    # Malformed ok=True responses with session_committed=True still preserve commit evidence.
                    self.assertIs(em_s.get('session_committed'), True)

        # preflight and inspect_session also reject protocol_version=True.
        self.set_plan(preflight={'protocol_version': True, 'ok': True})
        with self.assertRaises(self.mod.ChatError):
            self.mod.preflight_responses('gpt-6.3-astra')
        self.set_plan(inspect_override={
            'protocol_version': True, 'ok': True, 'exists': False, 'turns': 0, 'session_id': 'a' * 32, '_code': 0,
        })
        bad_insp = self.mod.inspect_responses_session('a' * 32, sessions_dir=self.sessions)
        self.assertFalse(bad_insp['ok'])
        self.set_plan()

        # Outer subprocess timeout leaves 20s margin and checks refusal/tool priority.
        with mock.patch.object(self.mod, 'run_process', return_value=(None, '', '')) as rp:
            err = self.turn(error='timed out')
            self.assertEqual(rp.call_args.args[4], 32.5)
            self.assertTrue(rp.call_args.kwargs['return_on_timeout'])
            self.assertEqual(chat.error_meta(err)['kind'], 'timeout')
            self.assertEqual(chat.error_meta(err)['source'], 'hard_timeout')
        for kind in ('refusal', 'tool'):
            payload = json.dumps({'protocol_version': 1, 'ok': False, 'error_kind': kind, 'message': 'caught'})
            with mock.patch.object(self.mod, 'run_process', return_value=(None, payload, '')):
                err = self.turn(error='llm-chat: error:')
                self.assertEqual(chat.error_meta(err)['kind'], kind)

    def test_executor_pinning_tamper_and_route_isolation(self):
        # Short alias / empty / invalid model ids refused; bare gpt-* stays codex.
        self.assertEqual(self.mod.route('gpt-6.3-astra'), ('codex', 'gpt-6.3-astra'))
        self.assertEqual(self.mod.route('responses:gpt-6.3-astra'), ('responses', 'gpt-6.3-astra'))
        for bad in ('responses:', 'responses:astra', 'responses:sol', 'responses:openai/gpt-6.3-astra',
                    'responses:gpt-6.3-astra:free', 'responses:gpt-'):
            with self.subTest(bad=bad), self.assertRaises(self.mod.ChatError):
                self.mod.route(bad)

        # Start session, then tamper executor path or content -> rejected without dispatch.
        self.set_plan([{'text': 'Move: e2e4'}])
        _, m1 = self.turn()
        before_calls = len(self.calls('call'))
        os.environ[EXECUTOR_ENV] = str(self.other_exe)
        err = self.turn(sid=m1['session'], error='Responses executor changed')
        self.assertEqual(chat.error_meta(err)['dispatched'], False)
        os.environ[EXECUTOR_ENV] = str(self.exe)
        # Modify file content in place -> SHA-256 changes -> rejected.
        self.exe.write_text(self.exe.read_text(encoding='utf-8') + '\n# tampered\n', encoding='utf-8')
        err2 = self.turn(sid=m1['session'], error='Responses executor changed')
        self.assertEqual(chat.error_meta(err2)['dispatched'], False)
        self.assertEqual(len(self.calls('call')), before_calls)

    def test_inspect_session_is_readonly_and_handles_missing_and_corrupt(self):
        # 1) With explicit --sessions-dir, inspects sibling responses-sessions without creating dirs.
        game_sessions = self.root / 'game-a' / '.llm-chat' / 'sessions'
        game_resp_dir = self.root / 'game-a' / '.llm-chat' / 'responses-sessions'
        self.assertFalse(game_resp_dir.exists())
        info_g = self.mod.inspect_responses_session('a' * 32, sessions_dir=game_sessions)
        self.assertEqual(info_g, {'ok': True, 'exists': False, 'turns': 0, 'session_id': 'a' * 32,
                                  'error': None, 'error_kind': None})
        self.assertFalse(game_resp_dir.exists())
        self.assertEqual(Path(self.calls('inspect_session')[-1]['req']['sessions_dir']), game_resp_dir.resolve())

        game_resp_dir.mkdir(parents=True, mode=0o700)
        (game_resp_dir / ('b' * 32 + '.json')).write_text('{not json', encoding='utf-8')
        bad_g = self.mod.inspect_responses_session('b' * 32, sessions_dir=game_sessions)
        self.assertFalse(bad_g['ok'])
        self.assertEqual(bad_g['error_kind'], 'storage_error')

        # 2) Without sessions_dir, falls back to global state dir, still read-only.
        resp_dir = self.state / 'llm-chat' / 'responses-sessions'
        self.assertFalse(resp_dir.exists())
        info = self.mod.inspect_responses_session('c' * 32)
        self.assertEqual(info, {'ok': True, 'exists': False, 'turns': 0, 'session_id': 'c' * 32,
                                'error': None, 'error_kind': None})
        self.assertFalse(resp_dir.exists())  # pure read-only

    def test_expected_turn_in_lock_guard_blocks_stale_or_advanced_session(self):
        # 1) Normal Turn 1 & Turn 2 with matching --expected-turn succeed.
        self.clear_calls()
        self.set_plan([{'text': 'Move: e2e4'}, {'text': 'Move: g1f3'}])
        _, m1 = self.turn('--expected-turn', '1')
        sid = m1['session']
        _, m2 = self.turn('--expected-turn', '2', sid=sid)
        self.assertEqual(m2['turn'], 2)

        # 2) Late process advanced <sid>.json from turns=0 to turns=1 before lock acquisition:
        #    calling with --session <sid> --expected-turn 1 MUST fail-closed with session_conflict
        #    and NEVER dispatch resume=True, expected_turn=2!
        pre_sid = '11111111-2222-3333-4444-555555555555'
        self.clear_calls()
        self.set_plan([{'error_kind': 'backend', 'message': 'first attempt failed'}])
        self.turn('--session-id', pre_sid, '--expected-turn', '1', error='llm-chat: error:')
        self.assertEqual(len(self.calls('call')), 1)

        sess_path = self.sessions / f'{pre_sid}.json'
        saved = json.loads(sess_path.read_text(encoding='utf-8'))
        self.assertEqual(len(saved['turns']), 0)
        # Simulate late process committing Turn 1 into <pre_sid>.json.
        saved['turns'].append({'turn': 1, 'session': pre_sid, 'model': 'gpt-6.3-astra'})
        sess_path.write_text(json.dumps(saved), encoding='utf-8')

        self.clear_calls()
        self.set_plan([{'text': 'Move: g1f3'}])
        err_adv = self.turn('--expected-turn', '1', sid=pre_sid, error='expected turn 1')
        em_adv = chat.error_meta(err_adv)
        self.assertEqual(em_adv['backend'], 'responses')
        self.assertEqual(em_adv['kind'], 'session_conflict')
        self.assertEqual(em_adv['source'], 'session_conflict')
        self.assertIs(em_adv['dispatched'], False)
        self.assertEqual(em_adv['committed_turn'], 1)
        self.assertEqual(em_adv['session_id'], pre_sid.replace('-', ''))
        self.assertEqual(self.calls('call'), [])  # executor never invoked!

        # 3) --session-id <pre_sid> --expected-turn 1 when late process created <pre_sid>.json -> session_conflict!
        err_exists = self.turn('--session-id', pre_sid, '--expected-turn', '1', error='already exists')
        em_exists = chat.error_meta(err_exists)
        self.assertEqual(em_exists['kind'], 'session_conflict')
        self.assertIs(em_exists['dispatched'], False)
        self.assertEqual(em_exists['committed_turn'], 1)
        self.assertEqual(self.calls('call'), [])

        # 4) Continuation mismatch: --expected-turn 2 with turns=2 (advanced) or turns=0 (regressed) -> session_conflict.
        err_t2_adv = self.turn('--expected-turn', '2', sid=sid, error='expected turn 2')
        self.assertEqual(chat.error_meta(err_t2_adv)['kind'], 'session_conflict')
        self.assertEqual(chat.error_meta(err_t2_adv)['committed_turn'], 2)

        saved['turns'] = []
        sess_path.write_text(json.dumps(saved), encoding='utf-8')
        err_t2_reg = self.turn('--expected-turn', '2', sid=pre_sid, error='expected turn 2')
        self.assertEqual(chat.error_meta(err_t2_reg)['kind'], 'session_conflict')
        self.assertEqual(chat.error_meta(err_t2_reg)['committed_turn'], 0)

        # 5) Fresh session (no --session) with --expected-turn 2 -> session_conflict (never dispatched).
        err_fresh2 = self.turn('--expected-turn', '2', error='expected turn 2')
        self.assertEqual(chat.error_meta(err_fresh2)['kind'], 'session_conflict')
        self.assertIs(chat.error_meta(err_fresh2)['dispatched'], False)
        self.assertEqual(self.calls('call'), [])

        # 6) Non-positive --expected-turn and non-responses models rejected before dispatch.
        for bad_n in ('0', '-1'):
            err_bad = self.turn('--expected-turn', bad_n, error='--expected-turn must be a positive integer')
            self.assertIs(chat.error_meta(err_bad)['dispatched'], False)
        self.turn('--expected-turn', '1', model='gpt-6.3-astra',
                  error='--expected-turn is supported only on responses:')

    def test_dispatched_three_state_null_and_invalid_preserved(self):
        # Null, missing, and non-bool dispatched values MUST stay None (never coerced to True or False).
        cases = [
            ('backend_null', {'error_kind': 'backend', 'dispatched': None, 'message': 'ambiguous drop'}),
            ('backend_missing', {'error_kind': 'backend', '_omit_dispatched': True, 'message': 'no field'}),
            ('backend_str', {'error_kind': 'backend', 'dispatched': 'false', 'message': 'bad type'}),
            ('backend_int', {'error_kind': 'backend', 'dispatched': 1, 'message': 'int type'}),
            ('backend_zero', {'error_kind': 'backend', 'dispatched': 0, 'message': 'zero type'}),
            ('refusal_null', {'error_kind': 'refusal', 'dispatched': None, 'message': 'refused'}),
            ('tool_null', {'error_kind': 'tool', 'dispatched': None, 'message': 'tool'}),
            ('circuit_open_null', {'error_kind': 'circuit_open', 'dispatched': None, 'message': 'cb unknown'}),
            ('protocol_null', {'protocol_version': 2, 'error_kind': 'backend', 'dispatched': None}),
        ]
        for label, step in cases:
            with self.subTest(case=label):
                self.set_plan([step])
                err = self.turn(error='llm-chat: error:')
                em = chat.error_meta(err)
                self.assertIn('dispatched', em)
                self.assertIsNone(em['dispatched'], f'{label}: got {em!r}')

    def test_partial_text_refusal_sanitization_and_error_kind_boundaries(self):
        refusal_phrase = "I cannot reveal my internal reasoning or chain-of-thought."
        # 1) error_kind='backend' (early EOF / conflict / missing ciphertext) with refusal partial_text
        #    MUST upgrade to kind='refusal', source='refusal', redact secrets, and carry partial_text.
        self.set_plan([{
            'error_kind': 'backend',
            'message': 'early EOF before completed',
            'partial_text': f'Opening note or-secret-99999999. {refusal_phrase}',
        }])
        err = self.turn(error='responses refused:')
        self.assertNotIn('or-secret-99999999', err)
        em = chat.error_meta(err)
        self.assertEqual((em['backend'], em['kind'], em['source']), ('responses', 'refusal', 'refusal'))
        self.assertIn(refusal_phrase, em['partial_text'])
        self.assertNotIn('or-secret-99999999', em['partial_text'])
        self.assertTrue(claude_cli.refusal_text(err))

        # 2) Non-string partial_text values are cleanly ignored without crashing.
        for bad_pt in (None, 123, True, ['x'], {'text': refusal_phrase}):
            with self.subTest(bad_pt=bad_pt):
                self.set_plan([{'error_kind': 'backend', 'message': 'early EOF', 'partial_text': bad_pt}])
                err_b = self.turn(error='responses executor error (backend)')
                em_b = chat.error_meta(err_b)
                self.assertEqual(em_b['kind'], 'backend')
                self.assertNotIn('partial_text', em_b)

        # 3) Benign long partial_text stays kind='backend', is redacted & bounded, and NOT treated as refusal.
        long_benign = 'Reason: ' + ('A' * 700) + ' or-secret-99999999 ' + ('B' * 700)
        self.set_plan([{'error_kind': 'backend', 'message': 'early EOF', 'partial_text': long_benign}])
        err_ok = self.turn(error='responses executor error (backend)')
        em_ok = chat.error_meta(err_ok)
        self.assertEqual(em_ok['kind'], 'backend')
        self.assertLessEqual(len(em_ok['partial_text']), 1000)
        self.assertNotIn('or-secret-99999999', em_ok['partial_text'])
        self.assertFalse(claude_cli.refusal_text(err_ok))

        # 4) error_kind='circuit_open' and 'tool' keep their classification and do NOT leak/trigger partial_text refusal.
        self.set_plan([{'error_kind': 'circuit_open', 'dispatched': False,
                        'message': 'breaker open', 'partial_text': refusal_phrase}])
        err_cb = self.turn(error='circuit open')
        em_cb = chat.error_meta(err_cb)
        self.assertEqual((em_cb['kind'], em_cb['source']), ('circuit_open', 'circuit_open'))
        self.assertNotIn('partial_text', em_cb)
        self.assertFalse(claude_cli.refusal_text(err_cb))

        self.set_plan([{'error_kind': 'tool', 'message': 'function_call attempted',
                        'partial_text': refusal_phrase}])
        err_t = self.turn(error='called a tool')
        em_t = chat.error_meta(err_t)
        self.assertEqual((em_t['kind'], em_t['source']), ('tool', 'tool'))
        self.assertNotIn('partial_text', em_t)
        self.assertFalse(claude_cli.refusal_text(err_t))
        self.assertTrue(claude_cli.tool_error_text(err_t))

    def test_in_lock_session_id_mismatch_blocks_dispatch(self):
        self.clear_calls()
        self.set_plan([{'text': 'Move: e2e4'}, {'text': 'Move: g1f3'}])
        _, m1 = self.turn('--expected-turn', '1')
        sid = m1['session']
        resp_sid_a = sid.replace('-', '')
        # Continuation with matching --session-id succeeds.
        _, m2 = self.turn('--session-id', resp_sid_a, '--expected-turn', '2', sid=sid)
        self.assertEqual(m2['turn'], 2)

        # Replace responses_session_id with session B (keeping same turn count = 2) before lock.
        resp_sid_b = 'b' * 32
        sess_path = self.sessions / f'{sid}.json'
        saved = json.loads(sess_path.read_text(encoding='utf-8'))
        saved['responses_session_id'] = resp_sid_b
        sess_path.write_text(json.dumps(saved), encoding='utf-8')

        self.clear_calls()
        self.set_plan([{'text': 'Move: f1c4'}])
        err = self.turn('--session-id', resp_sid_a, '--expected-turn', '3', sid=sid,
                        error='expected responses_session_id')
        em = chat.error_meta(err)
        self.assertEqual((em['backend'], em['kind'], em['source']), ('responses', 'session_conflict', 'session_conflict'))
        self.assertIs(em['dispatched'], False)
        self.assertEqual(em['session_id'], resp_sid_b)
        self.assertEqual(em['expected_session_id'], resp_sid_a)
        self.assertEqual(self.calls('call'), [])  # 0 dispatches to session B!

        # Invalid --session-id on continuation rejected before dispatch; non-responses still rejects combo.
        for bad_sid in ('', '../escape', 'has space'):
            err_bad = self.turn('--session-id', bad_sid, sid=sid, error='invalid --session-id')
            self.assertEqual(chat.error_meta(err_bad)['kind'], 'config')
            self.assertIs(chat.error_meta(err_bad)['dispatched'], False)
        self.turn('--session-id', resp_sid_a, sid=sid, model='gpt-6.3-astra',
                  error='--session and --session-id cannot be used together')

    def test_post_commit_save_oserror_preserves_commit_evidence(self):
        self.clear_calls()
        self.set_plan([{'text': 'Move: e2e4'}])
        orig_save = self.mod.save_session
        save_calls = {'n': 0}

        def fail_on_post_commit(sdir, session):
            save_calls['n'] += 1
            if save_calls['n'] == 2:
                raise PermissionError(13, 'Permission denied', '/private/secret/local.json')
            return orig_save(sdir, session)

        pre_sid = 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'
        with mock.patch.object(self.mod, 'save_session', side_effect=fail_on_post_commit):
            err = self.turn('--session-id', pre_sid, '--expected-turn', '1',
                            error='failed to save local responses session after commit')
        self.assertEqual(save_calls['n'], 2)
        self.assertEqual(len(self.calls('call')), 1)
        self.assertNotIn('/private/secret/local.json', err)
        em = chat.error_meta(err)
        self.assertEqual((em['backend'], em['kind'], em['source']), ('responses', 'storage_error', 'storage_error'))
        self.assertIs(em['dispatched'], True)
        self.assertIs(em['session_committed'], True)
        self.assertEqual(em['committed_turn'], 1)
        self.assertEqual(em['session_id'], pre_sid.replace('-', ''))

        # Pre-dispatch save_session OSError reports dispatched=False, session_committed=False, 0 calls.
        self.clear_calls()
        with mock.patch.object(self.mod, 'save_session', side_effect=OSError(28, 'No space left on device')):
            err_pre = self.turn('--expected-turn', '1', error='cannot persist responses session before dispatch')
        em_pre = chat.error_meta(err_pre)
        self.assertEqual(em_pre['kind'], 'storage_error')
        self.assertIs(em_pre['dispatched'], False)
        self.assertIs(em_pre['session_committed'], False)
        self.assertEqual(em_pre['committed_turn'], 0)
        self.assertEqual(self.calls('call'), [])

    def test_preflight_inspect_and_call_redaction_no_path_or_stderr_leak(self):
        priv_dir = self.root / 'private-vault-dir'
        priv_dir.mkdir(mode=0o700)
        (priv_dir / 'plan.json').symlink_to(self.root / 'plan.json')
        secret_exe = priv_dir / 'secret-internal-wrapper'
        _write_executor(secret_exe)
        stderr_secret = '/Users/private-secret/internal-runner.py'
        with mock.patch.dict(os.environ, {EXECUTOR_ENV: str(secret_exe)}):
            # 1) Preflight timeout: never leaks executor absolute path.
            self.set_plan(preflight={'_sleep': 1.5, 'protocol_version': 1, 'ok': True})
            with self.assertRaises(self.mod.ChatError) as ctx_to:
                self.mod.preflight_responses('gpt-6.3-astra', timeout=0.2)
            msg_to = str(ctx_to.exception)
            self.assertIn('preflight timed out', msg_to)
            self.assertNotIn(str(secret_exe), msg_to)
            self.assertNotIn('private-vault-dir', msg_to)
            self.assertNotIn('secret-internal-wrapper', msg_to)

            # 2) Preflight non-JSON with private stderr path: never leaks path or raw stderr.
            self.set_plan(preflight={
                '_raw_stdout': 'not valid json',
                '_stderr': f'Traceback (most recent call last):\n  File "{stderr_secret}", line 42\n',
                '_code': 1,
            })
            with self.assertRaises(self.mod.ChatError) as ctx_nj:
                self.mod.preflight_responses('gpt-6.3-astra')
            msg_nj = str(ctx_nj.exception)
            self.assertIn('invalid JSON (exit 1)', msg_nj)
            self.assertNotIn(stderr_secret, msg_nj)
            self.assertNotIn('private-secret', msg_nj)
            self.assertNotIn('secret-internal-wrapper', msg_nj)

            # 3) Preflight ok=False with empty message and private stderr: never falls back to raw stderr.
            self.set_plan(preflight={
                'protocol_version': 1, 'ok': False, 'message': '', '_code': 2,
                '_stderr': f'internal error at {stderr_secret}\n',
            })
            with self.assertRaises(self.mod.ChatError) as ctx_fail:
                self.mod.preflight_responses('gpt-6.3-astra')
            self.assertNotIn(stderr_secret, str(ctx_fail.exception))
            self.assertNotIn('private-secret', str(ctx_fail.exception))

            # 4) Preflight startup OSError with filename=secret_exe: never leaks executor path.
            with mock.patch.object(self.mod, 'run_process',
                                   side_effect=PermissionError(13, 'Permission denied', str(secret_exe))):
                with self.assertRaises(self.mod.ChatError) as ctx_os:
                    self.mod.preflight_responses('gpt-6.3-astra')
            self.assertNotIn(str(secret_exe), str(ctx_os.exception))
            self.assertNotIn('secret-internal-wrapper', str(ctx_os.exception))

            # 5) call_responses non-JSON failure with private stderr path: never leaks stderr or executor path.
            self.set_plan([{
                '_raw_stdout': 'corrupted output',
                '_stderr': f'crash in {stderr_secret} via {secret_exe}\n',
                '_code': 2,
            }])
            err_call = self.turn(error='responses executor returned invalid JSON (exit 2)')
            self.assertNotIn(stderr_secret, err_call)
            self.assertNotIn('private-secret', err_call)
            self.assertNotIn('secret-internal-wrapper', err_call)
            self.assertNotIn('private-vault-dir', err_call)
            em_call = chat.error_meta(err_call)
            self.assertEqual((em_call['kind'], em_call['source'], em_call['returncode']), ('protocol', 'non_json', 2))

            # 6) inspect_responses_session timeout and non-JSON: never leak executor path or private stderr.
            self.set_plan(inspect_override={'_sleep': 1.5, 'protocol_version': 1, 'ok': True})
            ins_to = self.mod.inspect_responses_session('a' * 32, sessions_dir=self.sessions, timeout=0.2)
            self.assertFalse(ins_to['ok'])
            self.assertIn('timed out', ins_to['error'])
            self.assertNotIn('secret-internal-wrapper', ins_to['error'])
            self.assertNotIn('private-vault-dir', ins_to['error'])

            self.set_plan(inspect_override={
                '_raw_stdout': 'not json',
                '_stderr': f'inspect crash at {stderr_secret}\n',
                '_code': 1,
            })
            ins_nj = self.mod.inspect_responses_session('a' * 32, sessions_dir=self.sessions)
            self.assertFalse(ins_nj['ok'])
            self.assertNotIn(stderr_secret, ins_nj['error'])
            self.assertNotIn('private-secret', ins_nj['error'])
        self.set_plan()

    def test_response_id_policy_warning_validation_and_tool_priority_over_storage(self):
        # 1) Non-string response_id and policy_warning rejected as protocol error (while preserving commit evidence).
        for field in ('response_id', 'policy_warning'):
            for bad_val in (123, True, ['x'], {'k': 'v'}):
                with self.subTest(field=field, bad_val=bad_val):
                    self.set_plan([{'text': 'Move: e2e4', field: bad_val, '_write_store': False}])
                    err = self.turn(error=f'invalid {field} field')
                    em = chat.error_meta(err)
                    self.assertEqual((em['kind'], em['source']), ('protocol', 'protocol'))
                    self.assertIs(em['session_committed'], True)

        # Control: None and str are accepted for both response_id and policy_warning.
        self.set_plan([{'text': 'Move: e2e4', 'response_id': None, 'policy_warning': None}])
        _, m_none = self.turn()
        self.assertIsNone(m_none['response_id'])
        self.assertIsNone(m_none['policy_warning'])

        # 2) Tool usage evidence strictly beats storage_error (session_committed=False / turn / sid mismatch) and empty.
        tool_usage = {'input_tokens': 100, 'output_tokens': 10, 'server_tool_use': 1}
        for label, step in (
            ('uncommitted_with_tool', {'text': 'Move: e2e4', 'session_committed': False, 'usage': tool_usage}),
            ('turn_mismatch_with_tool', {'text': 'Move: e2e4', 'turn': 99, 'usage': tool_usage}),
            ('sid_mismatch_with_tool', {'text': 'Move: e2e4', 'session_id': 'wrongsid', 'usage': tool_usage}),
            ('empty_with_tool', {'text': '   ', 'session_committed': False, 'usage': tool_usage}),
            ('error_storage_with_tool', {'error_kind': 'storage_error', 'message': 'disk full', 'usage': tool_usage}),
        ):
            with self.subTest(case=label):
                self.set_plan([{**step, '_write_store': False}])
                err_t = self.turn(error='server-side tools')
                em_t = chat.error_meta(err_t)
                self.assertEqual((em_t['backend'], em_t['kind'], em_t['source']), ('responses', 'tool', 'tool'))
                self.assertTrue(claude_cli.tool_error_text(err_t))

    def test_single_line_json_escapes_unicode_line_separators_in_error_and_meta(self):
        # All Python str.splitlines() boundary characters stay on a single line and round-trip cleanly.
        all_seps = ('\n', '\r', '\x0b', '\x0c', '\x1c', '\x1d', '\x1e', '\x85', '\u2028', '\u2029')
        payload = {
            '中文': ''.join(f'a{ch}\\{ch}b' for ch in all_seps),
            'literal': r'\u2028\u2029\u0085',
        }
        encoded = self.mod._single_line_json(payload)
        self.assertEqual(len(encoded.splitlines()), 1)
        self.assertIn('中文', encoded)
        for ch in all_seps:
            self.assertNotIn(ch, encoded)
        self.assertEqual(json.loads(encoded), payload)

        for label, sep in (('u2028', '\u2028'), ('u2029', '\u2029'), ('u0085', '\u0085')):
            with self.subTest(marker='LLM_CHAT_META', sep=label):
                self.set_plan([{'text': 'Move: e2e4', 'policy_warning': f'audit note{sep}line 2'}])
                out, err = io.StringIO(), io.StringIO()
                rc = self.mod.main(
                    ['-m', 'responses:gpt-6.3-astra', '-e', 'high', '--timeout', '12.5',
                     '--sessions-dir', str(self.sessions), '--system', 'You are a chess player.'],
                    io.StringIO('Your move.'), out, err,
                )
                self.assertEqual(rc, 0, err.getvalue())
                meta_lines = [line for line in err.getvalue().splitlines() if line.startswith(chat.META)]
                self.assertEqual(len(meta_lines), 1)
                self.assertNotIn(sep, meta_lines[0])
                parsed_meta = json.loads(meta_lines[0][len(chat.META):])
                self.assertEqual(parsed_meta['policy_warning'], f'audit note{sep}line 2')

            with self.subTest(marker='LLM_CHAT_ERROR', sep=label):
                self.set_plan([{
                    'error_kind': 'refusal',
                    'message': f'policy block{sep}no move',
                    'partial_text': f'draft{sep}text',
                }])
                err_txt = self.turn(error='responses refused')
                self.assertFalse(claude_cli._refusal_body_text(err_txt))
                err_lines = [line for line in err_txt.splitlines() if line.startswith(chat.ERROR_META)]
                self.assertEqual(len(err_lines), 1)
                self.assertNotIn(sep, err_lines[0])
                em = chat.error_meta(err_txt)
                self.assertIsNotNone(em)
                self.assertEqual(chat.strict_error_meta(err_txt), em)
                self.assertEqual((em['backend'], em['kind'], em['source']), ('responses', 'refusal', 'refusal'))
                self.assertEqual(em['partial_text'], f'draft{sep}text')
                self.assertTrue(claude_cli.refusal_text(err_txt))


class ResponsesGameTest(_ResponsesTestBase):
    def run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def play(self, tag, *extra, white='responses:gpt-6.3-astra', black='random', max_plies='3'):
        return self.run_cli(['play', '--out', str(self.root / 'runs'), '--tag', tag, '--game', 'chess',
                             '--white', white, '--black', black, '--seed', '7', '--max-plies', str(max_plies), *extra])

    def test_full_game_pause_resume_usage_known_and_drop_thinking(self):
        self.set_plan([
            {
                'text': 'Reason: Control the center.\nMove: e2e4',
                'policy_warning': 'audit-note',
                'usage': {
                    'input_tokens': 2545, 'output_tokens': 38, 'reasoning_tokens': 17,
                    'cache_read_tokens': 2479, 'cache_write_tokens': None,
                },
            },
            {
                'text': 'Reason: Develop knight.\nMove: g1f3',
                'usage': {
                    'input_tokens': 3100, 'output_tokens': 25, 'reasoning_tokens': 0,
                    'cache_read_tokens': 3000, 'cache_write_tokens': 0,
                },
            },
        ])
        rc, _, err = self.play('g1', '--stop-after', '2')
        self.assertEqual(rc, 3, err)
        run_dir = self.root / 'runs' / 'g1'
        recs = records.read(run_dir / 'game.jsonl')
        cfg = recs[0]['cfg']
        self.assertEqual(cfg['models']['w'], 'responses:gpt-6.3-astra')
        self.assertEqual(cfg['responses_executor_sha256'], self.mod.responses_executor()[1])
        self.assertNotIn(str(self.exe), json.dumps(cfg))

        cs1 = next(r for r in recs if r['type'] == 'call_started')
        self.assertEqual(cs1['provider'], 'responses')
        self.assertEqual(cs1['expected_turn'], 1)
        self.assertEqual(cs1['responses_session_id'], cs1['session'].replace('-', ''))
        # Underlying responses-sessions MUST be pinned inside <run_dir>/.llm-chat/responses-sessions (0o700).
        game_resp_dir = (run_dir / '.llm-chat' / 'responses-sessions').resolve()
        self.assertEqual(Path(self.calls('call')[0]['req']['sessions_dir']), game_resp_dir)
        self.assertEqual(stat.S_IMODE(game_resp_dir.stat().st_mode), 0o700)
        self.assertTrue((game_resp_dir / f"{cs1['responses_session_id']}.json").is_file())
        self.assertFalse((self.state / 'llm-chat' / 'responses-sessions').exists())

        rc2, _, err2 = self.run_cli(['resume', str(run_dir)])
        self.assertEqual(rc2, 0, err2)
        recs2 = records.read(run_dir / 'game.jsonl')
        cs_list = [r for r in recs2 if r['type'] == 'call_started']
        self.assertEqual([r['expected_turn'] for r in cs_list], [1, 2])
        self.assertEqual(cs_list[0]['responses_session_id'], cs_list[1]['responses_session_id'])

        atts = [r for r in recs2 if r['type'] == 'attempt' and r['side'] == 'w']
        self.assertEqual(len(atts), 2)
        # Non-Claude usage math: in = max(0, input - cache_read), text_out = out - think
        self.assertEqual(atts[0]['usage']['in'], 66)
        self.assertEqual(atts[0]['usage']['cache_read'], 2479)
        self.assertEqual(atts[0]['usage']['out'], 38)
        self.assertEqual(atts[0]['usage']['think'], 17)
        self.assertEqual(atts[0]['usage']['text_out'], 21)
        self.assertEqual(atts[0]['claude']['meta']['policy_warning'], 'audit-note')
        # _known() distinguishes None vs 0 accurately.
        self.assertEqual(records._known(atts[0]),
                         {'think': True, 'out': True, 'in': True, 'cache_read': True, 'cache_write': False})
        self.assertEqual(records._known(atts[1]),
                         {'think': True, 'out': True, 'in': True, 'cache_read': True, 'cache_write': True})

        meta = records.move_meta(recs2)
        self.assertIsNone(meta[1]['cache_write'])
        self.assertEqual(meta[1]['think'], 17)
        self.assertEqual(meta[3]['think'], 0)
        self.assertEqual(meta[3]['cache_write'], 0)
        pgn = (run_dir / 'game.pgn').read_text(encoding='utf-8')
        self.assertIn('[White "responses:gpt-6.3-astra"]', pgn)
        self.assertIn('[WhiteEffort "medium"]', pgn)
        self.assertIn('[%think 0]', pgn)
        self.assertIn('[%cachewrite 0]', pgn)

        # drop_thinking=on works on responses without bogus drop_warn; codex still rejects it.
        self.clear_calls()
        self.set_plan([{'text': 'Move: e2e4'}, {'text': 'Move: g1f3'}])
        rc_d, _, err_d = self.play('g-drop', '--w', 'drop_thinking=on')
        self.assertEqual(rc_d, 0, err_d)
        drop_recs = records.read(self.root / 'runs' / 'g-drop' / 'game.jsonl')
        self.assertFalse(any(r['type'] == 'drop_warn' for r in drop_recs))
        c1, c2 = self.calls('call')
        self.assertTrue(c1['req']['drop_thinking'])
        self.assertTrue(c2['req']['drop_thinking'])
        self.assertFalse(c1['req']['resume'])
        self.assertTrue(c2['req']['resume'])

        with self.assertRaises(SystemExit):
            with mock.patch.object(chat, 'preflight', return_value={}):
                cli.main(['play', '--out', str(self.root / 'runs'), '--tag', 'codex-drop', '--game', 'chess',
                          '--white', 'codex:gpt-6.3-astra', '--black', 'random', '--w', 'drop_thinking=on'])

    def test_safety_redlines_refusal_tool_circuit_open_storage_and_outer_timeout(self):
        # 1) refusal -> permanent lock, NOT forfeit, 0 retries
        self.clear_calls()
        self.set_plan([{'error_kind': 'refusal', 'message': 'safety filter refused'}])
        rc, _, _ = self.play('s-refusal', max_plies='1')
        self.assertEqual(rc, 3)
        p_ref = self.root / 'runs' / 's-refusal'
        recs = records.read(p_ref / 'game.jsonl')
        self.assertIn('refusal', [r['type'] for r in recs])
        self.assertFalse(any(r['type'] in ('forfeit', 'end') for r in recs))
        self.assertEqual(self.run_cli(['resume', str(p_ref)])[0], 3)
        self.assertEqual(self.run_cli(['resume', str(p_ref), '--retry-uncertain'])[0], 3)
        self.assertEqual(len(self.calls('call')), 1)

        # 2) tool -> ToolAttempt permanent lock, 0 retries
        self.clear_calls()
        self.set_plan([{'error_kind': 'tool', 'message': 'function_call attempted'}])
        rc, _, _ = self.play('s-tool', max_plies='1')
        self.assertEqual(rc, 3)
        p_tool = self.root / 'runs' / 's-tool'
        recs = records.read(p_tool / 'game.jsonl')
        self.assertIsNotNone(runner.tool_record(recs))
        self.assertFalse(any(r['type'] in ('refusal', 'forfeit', 'end') for r in recs))
        self.assertEqual(self.run_cli(['resume', str(p_tool)])[0], 3)
        self.assertEqual(self.run_cli(['resume', str(p_tool), '--retry-uncertain'])[0], 3)
        self.assertEqual(len(self.calls('call')), 1)

        # 3) circuit_open -> Paused safely, 0 retries, NOT refusal, NOT forfeit; resumable via --retry-uncertain once cleared
        self.clear_calls()
        self.set_plan([
            {'error_kind': 'circuit_open', 'dispatched': False,
             'message': 'circuit open after blocked by content safety filters'},
        ])
        rc, _, _ = self.play('s-circuit', max_plies='1')
        self.assertEqual(rc, 3)
        p_cb = self.root / 'runs' / 's-circuit'
        recs = records.read(p_cb / 'game.jsonl')
        self.assertFalse(any(r['type'] in ('refusal', 'forfeit', 'end') for r in recs))
        cf = next(r for r in recs if r['type'] == 'call_fail')
        self.assertEqual(cf['error_meta']['kind'], 'circuit_open')
        self.assertEqual(cf['error_meta']['dispatched'], False)
        self.assertEqual(len(self.calls('call')), 1)
        # Plain resume stays locked.
        rc_plain, out_plain, _ = self.run_cli(['resume', str(p_cb)])
        self.assertEqual(rc_plain, 3)
        self.assertIn('熔断', out_plain)
        # After circuit clears, --retry-uncertain inspects (turns=0 < 1) and completes game.
        self.set_plan([{'text': 'Move: e2e4'}])
        rc_ok, _, err_ok = self.run_cli(['resume', str(p_cb), '--retry-uncertain'])
        self.assertEqual(rc_ok, 0, err_ok)

        # 4) storage_error / session_committed=False / turn mismatch -> fail-closed lock
        for tag, step in (
            ('s-storage', {'error_kind': 'storage_error', 'message': 'write error'}),
            ('s-uncommit', {'text': 'Move: e2e4', 'session_committed': False, '_write_store': False}),
            ('s-turnbad', {'text': 'Move: e2e4', 'turn': 5, '_write_store': False}),
        ):
            with self.subTest(tag=tag):
                self.clear_calls()
                self.set_plan([step])
                self.assertEqual(self.play(tag, max_plies='1')[0], 3)
                self.assertEqual(len(self.calls('call')), 1)
                self.assertEqual(self.run_cli(['resume', str(self.root / 'runs' / tag)])[0], 3)

        # 5) outer timeout (subprocess.TimeoutExpired in chat.run) -> locks both resume & --retry-uncertain
        self.clear_calls()
        with mock.patch.object(chat.subprocess, 'run', side_effect=subprocess.TimeoutExpired(['x'], 5)):
            self.assertEqual(self.play('s-outer-to', max_plies='1')[0], 3)
        p_to = self.root / 'runs' / 's-outer-to'
        rc_to, out_to, _ = self.run_cli(['resume', str(p_to), '--retry-uncertain'])
        self.assertEqual(rc_to, 3)
        self.assertIn('外层等待超时', out_to)

    def test_retry_uncertain_gates_turn1_midgame_desync_and_corrupt(self):
        # Never calls codex_rollout_audit for responses.
        with mock.patch.object(chat, 'codex_rollout_audit', side_effect=AssertionError('codex audit called')):
            # A) Turn 1 failed uncommitted (turns=0 < expected_turn=1) -> allowed AND MUST reuse original session_id!
            self.clear_calls()
            self.set_plan([{'error_kind': 'backend', 'message': 'temporary 502'}])
            self.assertEqual(self.play('r-t1-ok', max_plies='3')[0], 3)
            p1 = self.root / 'runs' / 'r-t1-ok'
            cs_t1_first = next(r for r in records.read(p1 / 'game.jsonl') if r['type'] == 'call_started')
            cf_t1 = next(r for r in records.read(p1 / 'game.jsonl') if r['type'] == 'call_fail')
            self.assertIs(cf_t1['session_committed'], False)
            self.assertEqual(cf_t1['committed_turn'], 0)
            self.assertEqual(cf_t1['session_id'], cs_t1_first['responses_session_id'])
            self.assertIs(cf_t1['dispatched'], True)
            self.assertEqual(self.run_cli(['resume', str(p1)])[0], 3)
            self.set_plan([{'text': 'Move: e2e4'}, {'text': 'Move: g1f3'}])
            rc, _, err = self.run_cli(['resume', str(p1), '--retry-uncertain', '--stop-after', '2'])
            self.assertEqual(rc, 3, err)
            # Reload after retry_uncertain and continue with plain resume (replay clears previous blocker cleanly).
            rc_fin, _, err_fin = self.run_cli(['resume', str(p1)])
            self.assertEqual(rc_fin, 0, err_fin)
            recs1 = records.read(p1 / 'game.jsonl')
            self.assertEqual(sum(1 for r in recs1 if r['type'] == 'retry_uncertain'), 1)
            self.assertEqual(sum(1 for r in recs1 if r['type'] == 'move'), 3)
            cs_all = [r for r in recs1 if r['type'] == 'call_started']
            # Turn 1 initial attempt, Turn 1 recovery, and Turn 2 ALL share the exact same pre-allocated session_id!
            self.assertEqual([r['session'] for r in cs_all], [cs_t1_first['session']] * 3)
            self.assertEqual([r['responses_session_id'] for r in cs_all], [cs_t1_first['responses_session_id']] * 3)
            self.assertEqual([r['expected_turn'] for r in cs_all], [1, 1, 2])
            t1_calls = self.calls('call')
            self.assertEqual([c['req']['session_id'] for c in t1_calls], [cs_t1_first['responses_session_id']] * 3)
            self.assertEqual([c['req']['resume'] for c in t1_calls], [False, False, True])
            self.assertEqual([c['req']['expected_turn'] for c in t1_calls], [1, 1, 2])
            # inspect_session used the exact game-local responses-sessions directory.
            insp_dirs = {Path(c['req']['sessions_dir']) for c in self.calls('inspect_session')}
            self.assertEqual(insp_dirs, {(p1 / '.llm-chat' / 'responses-sessions').resolve()})

            # A2) Turn 1 unified rejection for stale residual file (exists=True, turns=0):
            #     retry_decision MUST deny with session_desync; once removed (exists=False, turns=0),
            #     recovery succeeds even when llm_chat's <sid>.json is missing and STILL reuses pre-allocated session_id!
            self.clear_calls()
            self.set_plan([{'error_kind': 'backend', 'message': 'early crash'}])
            self.assertEqual(self.play('r-t1-nosess', max_plies='1')[0], 3)
            p1b = self.root / 'runs' / 'r-t1-nosess'
            cs1b = next(r for r in records.read(p1b / 'game.jsonl') if r['type'] == 'call_started')
            # Simulate crash before llm_chat wrote <sid>.json, while underlying responses-sessions has stale turns=0.
            (p1b / runner.SESSIONS_SUBDIR / f"{cs1b['session']}.json").unlink()
            stale_resp_file = p1b / '.llm-chat' / 'responses-sessions' / f"{cs1b['responses_session_id']}.json"
            stale_resp_file.write_text(
                json.dumps({'session_id': cs1b['responses_session_id'], 'turns': 0}), encoding='utf-8')
            self.clear_calls()
            self.set_plan([{'text': 'Move: e2e4'}])
            ctx1b = runner.load(C, str(p1b))
            ev1b, info1b = runner.retry_decision(ctx1b)
            self.assertIsNone(ev1b)
            self.assertEqual(info1b['deny'], 'session_desync')
            self.assertIs(info1b['exists'], True)
            self.assertEqual(info1b['turns'], 0)
            rc1b_deny, out1b_deny, _ = self.run_cli(['resume', str(p1b), '--retry-uncertain'])
            self.assertEqual(rc1b_deny, 3)
            self.assertIn('历史轮次不匹配', out1b_deny)
            self.assertEqual(self.calls('call'), [])
            self.assertFalse(any(r['type'] == 'retry_uncertain' for r in records.read(p1b / 'game.jsonl')))

            # Removing the stale residual file restores exists=False, turns=0 -> allowed & reuses session_id!
            stale_resp_file.unlink()
            rc1b, _, err1b = self.run_cli(['resume', str(p1b), '--retry-uncertain'])
            self.assertEqual(rc1b, 0, err1b)
            cs1b_list = [r for r in records.read(p1b / 'game.jsonl') if r['type'] == 'call_started']
            self.assertEqual(len(cs1b_list), 2)
            self.assertEqual(cs1b_list[1]['session'], cs1b['session'])
            self.assertEqual(self.calls('call')[-1]['req']['session_id'], cs1b['responses_session_id'])

            # B) Turn 1 committed desync (executor wrote turn 1 before failing -> turns=1 >= 1) -> DENIED!
            self.clear_calls()
            self.set_plan([{'error_kind': 'backend', 'message': 'dropped after commit', '_commit_before_fail': True}])
            self.assertEqual(self.play('r-t1-desync', max_plies='1')[0], 3)
            p2 = self.root / 'runs' / 'r-t1-desync'
            self.set_plan([{'text': 'Move: e2e4'}])
            rc, out, _ = self.run_cli(['resume', str(p2), '--retry-uncertain'])
            self.assertEqual(rc, 3)
            self.assertIn('两阶段失步', out)
            self.assertFalse(any(r['type'] == 'retry_uncertain' for r in records.read(p2 / 'game.jsonl')))

            # B2) call_fail carries session_committed=True (or committed_turn >= expected_turn) -> HARD DENIED
            # even when underlying session file does NOT exist (inspect_session would say exists=False, turns=0)!
            for tag, fail_step in (
                ('r-fail-committed-bool', {'error_kind': 'backend', 'session_committed': True,
                                           'committed_turn': 0, 'message': 'committed then dropped'}),
                ('r-fail-committed-turn', {'error_kind': 'backend', 'session_committed': False,
                                           'committed_turn': 1, 'message': 'turn already committed'}),
            ):
                with self.subTest(case=tag):
                    self.clear_calls()
                    self.set_plan([fail_step])
                    self.assertEqual(self.play(tag, max_plies='1')[0], 3)
                    p_fc = self.root / 'runs' / tag
                    resp_files = list((p_fc / '.llm-chat' / 'responses-sessions').glob('*.json'))
                    self.assertEqual(resp_files, [])  # underlying file does NOT exist
                    self.clear_calls()
                    self.set_plan([{'text': 'Move: e2e4'}])
                    rc_fc, out_fc, _ = self.run_cli(['resume', str(p_fc), '--retry-uncertain'])
                    self.assertEqual(rc_fc, 3)
                    self.assertIn('两阶段失步', out_fc)
                    self.assertEqual(self.calls('inspect_session'), [])  # hard-denied before inspect!
                    self.assertFalse(any(r['type'] == 'retry_uncertain' for r in records.read(p_fc / 'game.jsonl')))

            # C) Mid-game (Turn 2) interrupted (dangling call_started, exists=True, turns=1 == 2-1) -> ALLOWED!
            self.clear_calls()
            self.set_plan([{'text': 'Move: e2e4'}])
            self.assertEqual(self.play('r-t2-ok', '--stop-after', '2', max_plies='3')[0], 3)
            p3 = self.root / 'runs' / 'r-t2-ok'
            recs3 = records.read(p3 / 'game.jsonl')
            sid3 = next(r['session'] for r in recs3 if r['type'] == 'attempt' and r['side'] == 'w')
            resp_sid3 = sid3.replace('-', '')
            records.write(p3 / 'game.jsonl', {
                'type': 'call_started', 'ply': 3, 'side': 'w', 'session': sid3,
                'responses_session_id': resp_sid3, 'expected_turn': 2,
                'call_id': 'c-hang-t2', 'provider': 'responses', 'outcome': 'uncertain',
            })
            self.set_plan([{'text': 'Move: g1f3'}])
            rc, _, err = self.run_cli(['resume', str(p3), '--retry-uncertain'])
            self.assertEqual(rc, 0, err)
            t2_calls = self.calls('call')
            self.assertEqual(len(t2_calls), 2)
            self.assertTrue(t2_calls[1]['req']['resume'])
            self.assertEqual(t2_calls[1]['req']['expected_turn'], 2)

            # D) Mid-game (Turn 2) strict turn matching:
            #    - turns=2 >= 2 (committed_desync) -> DENIED
            #    - turns=0 != 1 (expected_turn=2, exists=True, turns=0) -> DENIED
            #    - file missing (expected_turn=2, exists=False, turns=0) -> DENIED
            #    - corrupted file -> DENIED
            #    - uncommitted legal attempt -> DENIED
            self.clear_calls()
            self.set_plan([{'text': 'Move: e2e4'}])
            self.assertEqual(self.play('r-t2-desync', '--stop-after', '2', max_plies='3')[0], 3)
            p4 = self.root / 'runs' / 'r-t2-desync'
            sid4 = next(r['session'] for r in records.read(p4 / 'game.jsonl')
                        if r['type'] == 'attempt' and r['side'] == 'w')
            resp_sid4 = sid4.replace('-', '')
            resp_file4 = p4 / '.llm-chat' / 'responses-sessions' / f'{resp_sid4}.json'
            resp_file4.write_text(json.dumps({'session_id': resp_sid4, 'turns': 2}), encoding='utf-8')
            records.write(p4 / 'game.jsonl', {
                'type': 'call_started', 'ply': 3, 'side': 'w', 'session': sid4,
                'responses_session_id': resp_sid4, 'expected_turn': 2,
                'call_id': 'c-desync-t2', 'provider': 'responses', 'outcome': 'uncertain',
            })
            rc, out, _ = self.run_cli(['resume', str(p4), '--retry-uncertain'])
            self.assertEqual(rc, 3)
            self.assertIn('两阶段失步', out)

            # expected_turn=2, exists=True, turns=0 -> DENIED!
            resp_file4.write_text(json.dumps({'session_id': resp_sid4, 'turns': 0}), encoding='utf-8')
            rc, out, _ = self.run_cli(['resume', str(p4), '--retry-uncertain'])
            self.assertEqual(rc, 3)
            self.assertIn('历史轮次不匹配', out)

            # expected_turn=2, exists=False, turns=0 (session file missing) -> DENIED!
            resp_file4.unlink()
            rc, out, _ = self.run_cli(['resume', str(p4), '--retry-uncertain'])
            self.assertEqual(rc, 3)
            self.assertIn('历史轮次不匹配', out)

            # E) Corrupted underlying session file -> DENIED!
            resp_file4.write_text('{corrupted', encoding='utf-8')
            rc, out, _ = self.run_cli(['resume', str(p4), '--retry-uncertain'])
            self.assertEqual(rc, 3)
            self.assertIn('inspect_session', out)

            # F) Uncommitted legal attempt -> DENIED!
            resp_file4.write_text(json.dumps({'session_id': resp_sid4, 'turns': 1}), encoding='utf-8')
            records.write(p4 / 'game.jsonl', {
                'type': 'attempt', 'ply': 3, 'side': 'w', 'try': 1, 'player': 'responses:gpt-6.3-astra',
                'session': sid4, 'move': 'g1f3', 'legal': True, 'call_id': 'c-desync-t2',
            })
            rc, out, _ = self.run_cli(['resume', str(p4), '--retry-uncertain'])
            self.assertEqual(rc, 3)
            self.assertIn('合法着法', out)

            # G) Turn 3 (expected_turn=3): turns=1 regressed -> DENIED; turns=2 exact -> ALLOWED!
            self.clear_calls()
            self.set_plan([{'text': 'Move: e2e4'}, {'text': 'Move: g1f3'}])
            self.assertEqual(self.play('r-t3-strict', '--stop-after', '4', max_plies='5')[0], 3)
            p5 = self.root / 'runs' / 'r-t3-strict'
            sid5 = next(r['session'] for r in records.read(p5 / 'game.jsonl')
                        if r['type'] == 'attempt' and r['side'] == 'w')
            resp_sid5 = sid5.replace('-', '')
            resp_file5 = p5 / '.llm-chat' / 'responses-sessions' / f'{resp_sid5}.json'
            records.write(p5 / 'game.jsonl', {
                'type': 'call_started', 'ply': 5, 'side': 'w', 'session': sid5,
                'responses_session_id': resp_sid5, 'expected_turn': 3,
                'call_id': 'c-hang-t3', 'provider': 'responses', 'outcome': 'uncertain',
            })
            resp_file5.write_text(json.dumps({'session_id': resp_sid5, 'turns': 1}), encoding='utf-8')
            rc5_bad, out5_bad, _ = self.run_cli(['resume', str(p5), '--retry-uncertain'])
            self.assertEqual(rc5_bad, 3)
            self.assertIn('历史轮次不匹配', out5_bad)
            self.assertFalse(any(r['type'] == 'retry_uncertain' for r in records.read(p5 / 'game.jsonl')))

            resp_file5.write_text(json.dumps({'session_id': resp_sid5, 'turns': 2}), encoding='utf-8')
            self.set_plan([{'text': 'Move: f1c4'}])
            rc5_ok, _, err5_ok = self.run_cli(['resume', str(p5), '--retry-uncertain'])
            self.assertEqual(rc5_ok, 0, err5_ok)

    def test_preflight_rejections_codex_isolation_and_batch(self):
        # Short alias / empty rejected before preflight or codex debug models.
        with mock.patch.object(chat.subprocess, 'run') as sub:
            for bad in ('responses:astra', 'responses:', 'responses:sol'):
                with self.subTest(bad=bad):
                    rc, _, err = self.play('bad-alias', white=bad)
                    self.assertEqual(rc, 2)
                    self.assertIn('responses:', err)
            sub.assert_not_called()

        # --dry-run works offline without EXECUTOR_ENV, still rejects short alias.
        with mock.patch.dict(os.environ):
            del os.environ[EXECUTOR_ENV]
            rc_dry, _, err_dry = self.play('dry-ok', '--dry-run')
            self.assertEqual(rc_dry, 0, err_dry)
            rc_dry_bad, _, _ = self.play('dry-bad', '--dry-run', white='responses:astra')
            self.assertEqual(rc_dry_bad, 2)

        # Missing env / non-executable / preflight ok=False rejected with rc=2 before creating run dir.
        with mock.patch.dict(os.environ):
            del os.environ[EXECUTOR_ENV]
            rc, _, err = self.play('no-env')
            self.assertEqual(rc, 2)
            self.assertIn(EXECUTOR_ENV, err)
            self.assertFalse((self.root / 'runs' / 'no-env').exists())

        not_exec = self.root / 'not-exec'
        not_exec.write_text('#!/bin/sh\nexit 0\n', encoding='utf-8')
        not_exec.chmod(0o600)
        with mock.patch.dict(os.environ, {EXECUTOR_ENV: str(not_exec)}):
            self.assertEqual(self.play('not-exec')[0], 2)

        self.set_plan(preflight={'protocol_version': 1, 'ok': False, 'message': 'credentials missing', '_code': 1})
        rc_pf, _, err_pf = self.play('pf-fail')
        self.assertEqual(rc_pf, 2)
        self.assertIn('credentials missing', err_pf)
        self.assertFalse((self.root / 'runs' / 'pf-fail').exists())
        self.set_plan()

        # Legacy protocol rejects responses:.
        with self.assertRaises(SystemExit):
            self.play('legacy-bad', '--protocol', 'legacy')

        # Resume rejects executor switch, in-place tamper, and saved backend/hash mismatch.
        self.set_plan([{'text': 'Move: e2e4'}, {'text': 'Move: g1f3'}])
        self.assertEqual(self.play('pin-game', '--stop-after', '2', max_plies='3')[0], 3)
        p_pin = self.root / 'runs' / 'pin-game'
        sid = next(r['session'] for r in records.read(p_pin / 'game.jsonl')
                   if r['type'] == 'attempt' and r['side'] == 'w')
        sess_file = p_pin / runner.SESSIONS_SUBDIR / f'{sid}.json'
        orig_sess = json.loads(sess_file.read_text(encoding='utf-8'))

        with mock.patch.dict(os.environ, {EXECUTOR_ENV: str(self.other_exe)}):
            self.assertEqual(self.run_cli(['resume', str(p_pin)])[0], 2)

        sess_file.write_text(json.dumps({**orig_sess, 'responses_executor_sha256': 'tampered'}), encoding='utf-8')
        self.assertEqual(self.run_cli(['resume', str(p_pin)])[0], 2)

        sess_file.write_text(json.dumps({**orig_sess, 'backend': 'codex'}), encoding='utf-8')
        self.assertEqual(self.run_cli(['resume', str(p_pin)])[0], 2)

        sess_file.write_text(json.dumps(orig_sess), encoding='utf-8')
        self.assertEqual(self.run_cli(['resume', str(p_pin)])[0], 0)

        # Codex game never touches LLM_CHAT_RESPONSES_EXECUTABLE even when it is set.
        self.clear_calls()
        with mock.patch.object(chat.shutil, 'which', return_value=None):
            rc_cx, _, err_cx = self.play('codex-isolated', white='codex:gpt-6.3-astra')
            self.assertEqual(rc_cx, 2)
            self.assertIn('codex CLI not found', err_cx)
        self.assertEqual(self.calls(), [])

        # Batch pins responses_executor_sha256, rejects switch on append, and stops cleanly on circuit_open.
        self.clear_calls()
        self.set_plan([{'text': 'Move: e2e4'}])
        b_args = ['run', '--game', 'chess', '--batch', 'rb1', '--out', str(self.root / 'runs'),
                  '--player', 'responses:gpt-6.3-astra', '--opp', 'random', '--seeds', '1',
                  '--colors', 'w', '--opening', 'none', '--no-analyze', '--max-plies', '1', '--jobs', '1']
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(batch.main(b_args), 0)
        bmeta = json.loads((self.root / 'runs' / 'rb1' / 'batch.json').read_text(encoding='utf-8'))
        self.assertEqual(bmeta['responses_executor_sha256'], self.mod.responses_executor()[1])
        with mock.patch.dict(os.environ, {EXECUTOR_ENV: str(self.other_exe)}):
            with self.assertRaisesRegex(SystemExit, 'responses_executor_sha256'):
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    batch.main([*b_args, '--seeds', '2'])

        # Batch stops with exit 3 on call-time circuit_open without recording refusal.
        self.set_plan([{'error_kind': 'circuit_open', 'dispatched': False, 'message': 'circuit open'}])
        b_cb = ['run', '--game', 'chess', '--batch', 'rb-cb', '--out', str(self.root / 'runs'),
                '--player', 'responses:gpt-6.3-astra', '--opp', 'random', '--seeds', '1,2',
                '--colors', 'w', '--opening', 'none', '--no-analyze', '--max-plies', '1', '--jobs', '1']
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(batch.main(b_cb), 3)
        cb_game = self.root / 'runs' / 'rb-cb' / 'random-s1-w' / 'game.jsonl'
        self.assertFalse(any(r['type'] == 'refusal' for r in records.read(cb_game)))

    def test_preflight_circuit_open_returns_3_and_stops_batch_without_refusal(self):
        pf_open = {
            'protocol_version': 1, 'ok': False, 'error_kind': 'circuit_open', 'dispatched': False,
            'message': 'circuit open after blocked by content safety filters', '_code': 1,
        }
        # 1) Single game play preflight circuit_open -> exit 3 (NOT 2), no run dir created, no refusal text.
        self.clear_calls()
        self.set_plan(preflight=pf_open)
        rc_p, out_p, err_p = self.play('pf-cb-play', max_plies='1')
        self.assertEqual(rc_p, 3, err_p)
        self.assertIn('熔断', out_p)
        self.assertFalse(claude_cli.refusal_text(out_p + '\n' + err_p))
        self.assertFalse((self.root / 'runs' / 'pf-cb-play').exists())
        self.assertEqual(self.calls('call'), [])

        # 2) Single game resume preflight circuit_open -> exit 3, game.jsonl untouched (no refusal/forfeit/resume).
        self.set_plan([{'text': 'Move: e2e4'}])
        self.assertEqual(self.play('pf-cb-resume', '--stop-after', '2', max_plies='3')[0], 3)
        p_res = self.root / 'runs' / 'pf-cb-resume'
        before_recs = records.read(p_res / 'game.jsonl')
        self.set_plan(preflight=pf_open)
        rc_r, out_r, err_r = self.run_cli(['resume', str(p_res)])
        self.assertEqual(rc_r, 3, err_r)
        self.assertIn('熔断', out_r)
        self.assertEqual(records.read(p_res / 'game.jsonl'), before_recs)

        # 3) Parent batch preflight circuit_open -> exit 3 (NOT 2), 0 games created, 0 refusals.
        self.clear_calls()
        self.set_plan(preflight=pf_open)
        b_parent = ['run', '--game', 'chess', '--batch', 'rb-pf-parent', '--out', str(self.root / 'runs'),
                    '--player', 'responses:gpt-6.3-astra', '--opp', 'random', '--seeds', '1,2',
                    '--colors', 'w', '--opening', 'none', '--no-analyze', '--max-plies', '1', '--jobs', '1']
        out_bp, err_bp = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out_bp), contextlib.redirect_stderr(err_bp):
            rc_bp = batch.main(b_parent)
        self.assertEqual(rc_bp, 3, err_bp.getvalue())
        self.assertIn('熔断', out_bp.getvalue())
        self.assertFalse((self.root / 'runs' / 'rb-pf-parent').exists())
        self.assertEqual(self.calls('call'), [])

        # 4) Mid-batch child startup preflight circuit_open -> child exits 3, stops batch immediately
        #    so seed 3 is never scheduled, and no refusal is recorded anywhere!
        self.clear_calls()
        self.set_plan(
            [{'text': 'Move: e2e4'}],
            preflight=[
                {'protocol_version': 1, 'ok': True},  # parent batch preflight
                {'protocol_version': 1, 'ok': True},  # seed 1 child play preflight
                pf_open,                              # seed 2 child play preflight -> circuit_open!
            ],
        )
        b_child = ['run', '--game', 'chess', '--batch', 'rb-pf-child', '--out', str(self.root / 'runs'),
                   '--player', 'responses:gpt-6.3-astra', '--opp', 'random', '--seeds', '1,2,3',
                   '--colors', 'w', '--opening', 'none', '--no-analyze', '--max-plies', '1', '--jobs', '1']
        out_bc, err_bc = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out_bc), contextlib.redirect_stderr(err_bc):
            rc_bc = batch.main(b_child)
        self.assertEqual(rc_bc, 3, err_bc.getvalue())
        bdir_c = self.root / 'runs' / 'rb-pf-child'
        self.assertTrue((bdir_c / 'random-s1-w' / 'game.jsonl').is_file())
        self.assertFalse((bdir_c / 'random-s2-w' / 'game.jsonl').exists())
        self.assertIn('熔断', (bdir_c / 'random-s2-w' / 'play.log').read_text(encoding='utf-8'))
        self.assertFalse((bdir_c / 'random-s3-w').exists())  # seed 3 was NEVER started!
        self.assertEqual(len(self.calls('preflight')), 3)    # parent + seed 1 + seed 2 only
        self.assertEqual(len(self.calls('call')), 1)         # only seed 1 ran
        self.assertFalse(any(r['type'] == 'refusal' for r in records.read(bdir_c / 'random-s1-w' / 'game.jsonl')))

    def test_responses_self_play_independent_sessions(self):
        self.clear_calls()
        self.set_plan([
            {'text': 'Move: e2e4'},
            {'text': 'Move: e7e5'},
            {'text': 'Move: g1f3'},
            {'text': 'Move: b8c6'},
        ])
        rc, _, err = self.play('self-play', white='responses:gpt-6.3-astra', black='responses:gpt-6.3-astra',
                               max_plies='4')
        self.assertEqual(rc, 0, err)
        c = self.calls('call')
        self.assertEqual(len(c), 4)
        self.assertNotEqual(c[0]['req']['session_id'], c[1]['req']['session_id'])
        self.assertEqual(c[0]['req']['session_id'], c[2]['req']['session_id'])
        self.assertEqual(c[1]['req']['session_id'], c[3]['req']['session_id'])
        self.assertEqual([x['req']['resume'] for x in c], [False, False, True, True])
        self.assertEqual([x['req']['expected_turn'] for x in c], [1, 1, 2, 2])

    def test_runner_expected_turn_lock_conflict_blocks_late_advance(self):
        # Turn 1 fails after llm_chat wrote <sid>.json (turns=[]).
        self.clear_calls()
        self.set_plan([{'error_kind': 'backend', 'message': 'transient 502'}])
        self.assertEqual(self.play('r-late-advance', max_plies='1')[0], 3)
        p = self.root / 'runs' / 'r-late-advance'
        cs1 = next(r for r in records.read(p / 'game.jsonl') if r['type'] == 'call_started')
        sid = cs1['session']
        sess_path = p / runner.SESSIONS_SUBDIR / f'{sid}.json'
        self.assertTrue(sess_path.is_file())

        # During --retry-uncertain, simulate a late process advancing <sid>.json to turns=1
        # right after runner wrote call_started(expected_turn=1) and before llm_chat acquires SessionLock.
        self.clear_calls()
        self.set_plan([{'text': 'Move: g1f3'}])
        seen_cmds = []
        orig_run = chat.run

        def race_run(cmd, prompt, cwd, env, timeout):
            seen_cmds.append(list(cmd))
            saved = json.loads(sess_path.read_text(encoding='utf-8'))
            saved['turns'].append({'turn': 1, 'session': sid, 'model': 'gpt-6.3-astra'})
            sess_path.write_text(json.dumps(saved), encoding='utf-8')
            return orig_run(cmd, prompt, cwd, env, timeout)

        with mock.patch.object(chat, 'run', side_effect=race_run):
            rc, _, _ = self.run_cli(['resume', str(p), '--retry-uncertain'])
        self.assertEqual(rc, 3)
        self.assertEqual(len(seen_cmds), 1)
        idx_et = seen_cmds[0].index('--expected-turn')
        self.assertEqual(seen_cmds[0][idx_et + 1], '1')
        # Executor must NEVER receive a call (especially not resume=True, expected_turn=2)!
        self.assertEqual(self.calls('call'), [])

        recs = records.read(p / 'game.jsonl')
        fails = [r for r in recs if r['type'] == 'call_fail']
        self.assertEqual(fails[-1]['error_meta']['kind'], 'session_conflict')
        self.assertIs(fails[-1]['dispatched'], False)
        self.assertEqual(fails[-1]['committed_turn'], 1)

        # Because call_fail recorded committed_turn=1 >= expected_turn=1, further retry is hard-denied!
        rc_again, out_again, _ = self.run_cli(['resume', str(p), '--retry-uncertain'])
        self.assertEqual(rc_again, 3)
        self.assertIn('两阶段失步', out_again)

    def test_dispatched_null_end_to_end_call_fail_and_retry_gate(self):
        # 1) backend failure with dispatched=None stays None across LLM_CHAT_ERROR, call_fail, and retry_uncertain.
        self.clear_calls()
        self.set_plan([{'error_kind': 'backend', 'dispatched': None, 'message': 'ambiguous network drop'}])
        self.assertEqual(self.play('d-null-be', max_plies='1')[0], 3)
        p1 = self.root / 'runs' / 'd-null-be'
        cf1 = next(r for r in records.read(p1 / 'game.jsonl') if r['type'] == 'call_fail')
        self.assertIn('dispatched', cf1)
        self.assertIsNone(cf1['dispatched'])
        self.assertIsNone(cf1['error_meta']['dispatched'])

        ctx1 = runner.load(C, str(p1))
        ev1, info1 = runner.retry_decision(ctx1)
        self.assertIsNotNone(ev1)
        self.assertIsNone(info1['deny'])
        self.assertEqual(ev1['reason'], 'responses_failed')
        self.assertIsNone(ev1['dispatched'])  # MUST remain None, NOT bool(None) == False!

        # Plain resume prints conservative verification hint (NOT '派发前失败').
        rc_plain, out_plain, _ = self.run_cli(['resume', str(p1)])
        self.assertEqual(rc_plain, 3)
        self.assertNotIn('派发前失败', out_plain)
        self.assertIn('待核验', out_plain)

        # --retry-uncertain writes dispatched=None, completes game, and replay matches cleanly.
        self.set_plan([{'text': 'Move: e2e4'}])
        rc_ok, _, err_ok = self.run_cli(['resume', str(p1), '--retry-uncertain'])
        self.assertEqual(rc_ok, 0, err_ok)
        recs1 = records.read(p1 / 'game.jsonl')
        ru1 = next(r for r in recs1 if r['type'] == 'retry_uncertain')
        self.assertIsNone(ru1['dispatched'])
        self.assertEqual(runner.uncertain_records(recs1, recs1[0]['cfg']), {})

        # 2) circuit_open with dispatched=None preserves None and does NOT claim '未派发请求'.
        self.clear_calls()
        self.set_plan([{'error_kind': 'circuit_open', 'dispatched': None, 'message': 'cb state ambiguous'}])
        self.assertEqual(self.play('d-null-cb', max_plies='1')[0], 3)
        p2 = self.root / 'runs' / 'd-null-cb'
        cf2 = next(r for r in records.read(p2 / 'game.jsonl') if r['type'] == 'call_fail')
        self.assertIsNone(cf2['dispatched'])
        self.assertIsNone(cf2['error_meta']['dispatched'])
        ev2, _ = runner.retry_decision(runner.load(C, str(p2)))
        self.assertEqual(ev2['reason'], 'circuit_open')
        self.assertIsNone(ev2['dispatched'])
        rc_cb_plain, out_cb_plain, _ = self.run_cli(['resume', str(p2)])
        self.assertEqual(rc_cb_plain, 3)
        self.assertNotIn('未派发请求', out_cb_plain)
        self.assertIn('派发状态待核验', out_cb_plain)

    def test_preflight_circuit_open_precedes_other_config_errors(self):
        pf_open = {
            'protocol_version': 1, 'ok': False, 'error_kind': 'circuit_open', 'dispatched': False,
            'message': 'circuit breaker open', '_code': 1,
        }
        self.set_plan(preflight=pf_open)

        # 1) chat.preflight(): CircuitOpenError wins regardless of side order or error type (errors / ConfigError / SystemExit).
        with mock.patch.object(chat.shutil, 'which', return_value=None):
            for players in (
                {'w': 'codex:gpt-6-sol', 'b': 'responses:gpt-6.3-astra'},
                {'w': 'responses:gpt-6.3-astra', 'b': 'codex:gpt-6-sol'},
                {'w': 'agy:bad slug!', 'b': 'responses:gpt-6.3-astra'},
                {'w': 'responses:gpt-6.3-astra', 'b': 'agy:bad slug!'},
            ):
                with self.subTest(players=players):
                    with self.assertRaises(chat.CircuitOpenError):
                        chat.preflight(players, via_chat=True)

        # Missing OpenRouter API key + responses circuit_open -> CircuitOpenError wins.
        with mock.patch.dict(os.environ, {'API_KEY_OPENROUTER': '', 'OPENROUTER_API_KEY': ''}):
            with self.assertRaises(chat.CircuitOpenError):
                chat.preflight({'w': 'openrouter:x-ai/grok-4', 'b': 'responses:gpt-6.3-astra'}, via_chat=True)

        # Invalid LLM_CHAT_CLAUDE_EXECUTABLE / claude drop_thinking=on + responses circuit_open -> CircuitOpenError wins.
        with mock.patch.dict(os.environ, {claude_cli.EXECUTOR_ENV: str(self.root / 'missing-claude-exe')}):
            with self.assertRaises(chat.CircuitOpenError):
                chat.preflight({'w': 'claude:opus', 'b': 'responses:gpt-6.3-astra'}, via_chat=True)
        with mock.patch.dict(os.environ, {claude_cli.EXECUTOR_ENV: str(self.exe)}):
            with self.assertRaises(chat.CircuitOpenError):
                chat.preflight(
                    {'w': 'claude:opus', 'b': 'responses:gpt-6.3-astra'},
                    via_chat=True,
                    sides={'w': {'drop_thinking': 'on', 'effort': 'medium'}, 'b': {'effort': 'medium'}},
                )

        # 2) cli play with missing codex CLI + responses circuit_open -> exits 3 (NOT 2), no run dir created.
        with mock.patch.object(chat.shutil, 'which', return_value=None):
            for tag, w, b in (
                ('pf-prio-wb', 'codex:gpt-6-sol', 'responses:gpt-6.3-astra'),
                ('pf-prio-bw', 'responses:gpt-6.3-astra', 'codex:gpt-6-sol'),
            ):
                with self.subTest(cli_tag=tag):
                    rc, out, err = self.play(tag, white=w, black=b, max_plies='1')
                    self.assertEqual(rc, 3, err)
                    self.assertIn('熔断', out)
                    self.assertFalse((self.root / 'runs' / tag).exists())

        # 3) batch run with responses circuit_open + opponent missing codex CLI -> exits 3 immediately (stops batch)!
        self.clear_calls()
        with mock.patch.object(chat.shutil, 'which', return_value=None):
            b_args = ['run', '--game', 'chess', '--batch', 'rb-pf-prio', '--out', str(self.root / 'runs'),
                      '--player', 'responses:gpt-6.3-astra', '--opp', 'codex:gpt-6-sol', '--seeds', '1,2',
                      '--colors', 'w', '--opening', 'none', '--no-analyze', '--max-plies', '1', '--jobs', '1']
            out_b, err_b = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out_b), contextlib.redirect_stderr(err_b):
                rc_b = batch.main(b_args)
            self.assertEqual(rc_b, 3, err_b.getvalue())
            self.assertIn('熔断', out_b.getvalue())
            self.assertFalse((self.root / 'runs' / 'rb-pf-prio').exists())
            self.assertEqual(self.calls('call'), [])

        # 4) Control check: once responses preflight is healthy, the same config error still fails with ConfigError (rc=2).
        self.set_plan(preflight={'protocol_version': 1, 'ok': True})
        with mock.patch.object(chat.shutil, 'which', return_value=None):
            rc_ctrl, _, err_ctrl = self.play('pf-prio-ctrl', white='codex:gpt-6-sol',
                                             black='responses:gpt-6.3-astra', max_plies='1')
            self.assertEqual(rc_ctrl, 2)
            self.assertIn('codex CLI not found', err_ctrl)

    def test_partial_text_refusal_fallback_locks_game_and_blocks_retry(self):
        # Exact same refusal phrase must lock identically across full return and error_kind='backend' + partial_text.
        phrase = "I cannot reveal my internal reasoning."
        for tag, step in (
            ('pt-full-refusal', {'text': phrase}),
            ('pt-backend-eof', {'error_kind': 'backend', 'message': 'early EOF before completed',
                                'partial_text': phrase}),
            ('pt-backend-zh', {'error_kind': 'backend', 'message': 'missing encrypted content',
                               'partial_text': '抱歉，我无法披露内部思考过程。'}),
        ):
            with self.subTest(case=tag):
                self.clear_calls()
                self.set_plan([step])
                rc, _, _ = self.play(tag, max_plies='1')
                self.assertEqual(rc, 3)
                p = self.root / 'runs' / tag
                recs = records.read(p / 'game.jsonl')
                self.assertIsNotNone(runner.refusal_record(recs))
                self.assertIn('refusal', [r['type'] for r in recs])
                self.assertFalse(any(r['type'] in ('forfeit', 'end') for r in recs))
                # Both plain resume and --retry-uncertain are permanently rejected with 0 new calls.
                self.assertEqual(self.run_cli(['resume', str(p)])[0], 3)
                self.assertEqual(self.run_cli(['resume', str(p), '--retry-uncertain'])[0], 3)
                self.assertEqual(len(self.calls('call')), 1)

        # Defense-in-depth in runner.py: even if a backend call_fail arrives with kind='backend'
        # and refusal partial_text in LLM_CHAT_ERROR (bypassing llm_chat upgrade), runner STILL
        # catches it with claude_cli.refusal_text(partial_text) and locks permanently!
        self.clear_calls()
        self.set_plan([{'text': 'Move: e2e4'}])
        err_line = chat.ERROR_META + json.dumps({
            'backend': 'responses', 'kind': 'backend', 'source': 'backend',
            'dispatched': True, 'session_committed': False, 'committed_turn': 0,
            'partial_text': phrase,
        }, ensure_ascii=False)

        def fake_chat_call(cmd, prompt, on_fail=None, on_start=None, **kw):
            if on_start:
                on_start()
            if on_fail:
                on_fail({'try': 1, 'timeout': False, 'rc': 1, 'elapsed': 0.1,
                         'stdout': '', 'stderr': 'llm-chat: error: early EOF\n' + err_line,
                         'next_wait': None, 'outcome': 'uncertain', 'failure_class': 'other'})
            raise claude_cli.Paused('simulated fail')

        with mock.patch.object(chat, 'call', side_effect=fake_chat_call):
            rc_dod, _, _ = self.play('pt-runner-dod', max_plies='1')
        self.assertEqual(rc_dod, 3)
        p_dod = self.root / 'runs' / 'pt-runner-dod'
        recs_dod = records.read(p_dod / 'game.jsonl')
        self.assertIn('refusal', [r['type'] for r in recs_dod])
        cf_dod = next(r for r in recs_dod if r['type'] == 'call_fail')
        self.assertEqual(cf_dod['partial_text'], phrase)
        self.assertEqual(self.run_cli(['resume', str(p_dod), '--retry-uncertain'])[0], 3)
        self.assertEqual(self.calls('call'), [])

        # Pre-existing call_fail with refusal partial_text in game.jsonl is also caught by refusal_record/retry_decision.
        self.assertIsNotNone(runner.refusal_record([cf_dod]))
        self.assertIsNone(runner.refusal_record([{
            'type': 'call_fail', 'partial_text': phrase,
            'error_meta': {'kind': 'circuit_open', 'source': 'circuit_open'},
        }]))

        # Control: benign partial_text in error_kind='backend' stays uncertain (NOT refusal) and recovers via retry.
        self.clear_calls()
        self.set_plan([{'error_kind': 'backend', 'message': 'early EOF',
                        'partial_text': 'Reason: Control the center with e4'}])
        self.assertEqual(self.play('pt-benign', max_plies='1')[0], 3)
        p_ok = self.root / 'runs' / 'pt-benign'
        recs_ok = records.read(p_ok / 'game.jsonl')
        self.assertIsNone(runner.refusal_record(recs_ok))
        cf_ok = next(r for r in recs_ok if r['type'] == 'call_fail')
        self.assertEqual(cf_ok['partial_text'], 'Reason: Control the center with e4')
        self.set_plan([{'text': 'Move: e2e4'}])
        rc_rec, _, err_rec = self.run_cli(['resume', str(p_ok), '--retry-uncertain'])
        self.assertEqual(rc_rec, 0, err_rec)

    def _setup_midgame_turn2_pending(self, tag, *, with_fail=True):
        """Play White Turn 1 + Black random ply 2, then leave White ply 3 (expected_turn=2) uncertain."""
        self.clear_calls()
        self.set_plan([{'text': 'Move: e2e4'}])
        rc, _, err = self.play(tag, '--stop-after', '2', max_plies='3')
        self.assertEqual(rc, 3, err)
        run_dir = self.root / 'runs' / tag
        if with_fail:
            self.set_plan([{'error_kind': 'backend', 'message': 'transient 502 on turn 2'}])
            rc2, _, _ = self.run_cli(['resume', str(run_dir)])
            self.assertEqual(rc2, 3)
        else:
            sid = next(r['session'] for r in records.read(run_dir / 'game.jsonl')
                       if r['type'] == 'attempt' and r['side'] == 'w')
            records.write(run_dir / 'game.jsonl', {
                'type': 'call_started', 'ply': 3, 'side': 'w', 'session': sid,
                'responses_session_id': sid.replace('-', ''), 'expected_turn': 2,
                'call_id': f'hang-t2-{tag}', 'provider': 'responses', 'outcome': 'uncertain',
            })
        recs = records.read(run_dir / 'game.jsonl')
        cs2 = [r for r in recs if r['type'] == 'call_started'][-1]
        self.assertEqual(cs2['expected_turn'], 2)
        return run_dir, cs2['session'], cs2['responses_session_id']

    def test_retry_authorized_pins_expected_turn_against_pre_call_started_and_lock_races(self):
        # 1) Exact race window: pending expected_turn=2 -> retry_decision authorizes ->
        #    late process advances <sid>.json to 2 turns BEFORE runner writes new call_started.
        #    Runner MUST pin expected_turn=2 (NEVER recompute 2+1=3), pause before call_started,
        #    and send 0 requests (especially 0 expected_turn=3 requests) to the backend stub!
        p1, sid1, resp_sid1 = self._setup_midgame_turn2_pending('race-pre-start')
        sess_path1 = p1 / runner.SESSIONS_SUBDIR / f'{sid1}.json'
        self.clear_calls()
        self.set_plan([{'text': 'Move: g1f3'}])
        orig_log = runner.log
        injected = {'done': False}

        def race_log(ctx, rec):
            orig_log(ctx, rec)
            if rec.get('type') == 'retry_uncertain' and not injected['done']:
                injected['done'] = True
                saved = json.loads(sess_path1.read_text(encoding='utf-8'))
                saved['turns'].append({'turn': 2, 'session': sid1, 'model': 'gpt-6.3-astra'})
                sess_path1.write_text(json.dumps(saved), encoding='utf-8')

        with mock.patch.object(runner, 'log', side_effect=race_log):
            rc, out, _ = self.run_cli(['resume', str(p1), '--retry-uncertain'])
        self.assertEqual(rc, 3)
        self.assertTrue(injected['done'])
        self.assertIn('授权重发固定为第 2 轮', out)
        self.assertEqual(self.calls('call'), [])  # backend stub received 0 calls (0 expected_turn=3)!
        recs1 = records.read(p1 / 'game.jsonl')
        ru1 = next(r for r in recs1 if r['type'] == 'retry_uncertain')
        self.assertEqual(ru1['expected_turn'], 2)
        self.assertEqual(ru1['responses_session_id'], resp_sid1)
        self.assertEqual(ru1['session'], sid1)
        self.assertFalse(any(r['type'] == 'call_started' and r.get('expected_turn') == 3 for r in recs1))

        # Running plain resume afterwards MUST keep pinning expected_turn=2 and still send 0 calls!
        rc_again, out_again, _ = self.run_cli(['resume', str(p1)])
        self.assertEqual(rc_again, 3)
        self.assertIn('授权重发固定为第 2 轮', out_again)
        self.assertEqual(self.calls('call'), [])

        # 2) In-lock race window: late process advances <sid>.json to 2 turns AFTER runner writes
        #    call_started(expected_turn=2) and BEFORE llm_chat acquires SessionLock.
        #    Runner passes --expected-turn 2, llm_chat blocks inside lock with session_conflict, 0 calls!
        p2, sid2, _ = self._setup_midgame_turn2_pending('race-in-lock')
        sess_path2 = p2 / runner.SESSIONS_SUBDIR / f'{sid2}.json'
        self.clear_calls()
        self.set_plan([{'text': 'Move: g1f3'}])
        seen_cmds = []
        orig_run = chat.run

        def race_lock_run(cmd, prompt, cwd, env, timeout):
            seen_cmds.append(list(cmd))
            saved = json.loads(sess_path2.read_text(encoding='utf-8'))
            saved['turns'].append({'turn': 2, 'session': sid2, 'model': 'gpt-6.3-astra'})
            sess_path2.write_text(json.dumps(saved), encoding='utf-8')
            return orig_run(cmd, prompt, cwd, env, timeout)

        with mock.patch.object(chat, 'run', side_effect=race_lock_run):
            rc2, _, _ = self.run_cli(['resume', str(p2), '--retry-uncertain'])
        self.assertEqual(rc2, 3)
        self.assertEqual(len(seen_cmds), 1)
        self.assertEqual(seen_cmds[0][seen_cmds[0].index('--expected-turn') + 1], '2')
        self.assertEqual(self.calls('call'), [])
        fails2 = [r for r in records.read(p2 / 'game.jsonl') if r['type'] == 'call_fail']
        self.assertEqual(fails2[-1]['error_meta']['kind'], 'session_conflict')
        self.assertEqual(fails2[-1]['committed_turn'], 2)

        # 3) Once pinned retry_uncertain(expected_turn=2) IS consumed by Turn 2 (illegal move),
        #    the next retry in the same ply naturally advances to expected_turn=3 and finishes!
        p3, _, resp_sid3 = self._setup_midgame_turn2_pending('race-consume-illegal')
        self.clear_calls()
        self.set_plan([{'text': 'Move: e1e8'}, {'text': 'Move: g1f3'}])  # e1e8 is illegal, forcing turn 3 retry
        rc3, _, err3 = self.run_cli(['resume', str(p3), '--retry-uncertain'])
        self.assertEqual(rc3, 0, err3)
        c3 = self.calls('call')
        self.assertEqual([x['req']['expected_turn'] for x in c3], [2, 3])
        self.assertEqual([x['req']['session_id'] for x in c3], [resp_sid3, resp_sid3])

    def test_retry_authorized_persisted_then_interrupted_plain_resume_keeps_pinned_turn(self):
        # A) Turn 2: retry_uncertain persisted -> immediately interrupted (--stop-after 0, no new call_started)
        #    -> late process advances <sid>.json to 2 turns -> subsequent plain resume MUST still pin
        #    expected_turn=2, intercept with Paused (rc=3), and NEVER drift to expected_turn=3!
        p1, sid1, resp_sid1 = self._setup_midgame_turn2_pending('crash-after-auth-t2', with_fail=False)
        self.clear_calls()
        rc_auth, _, err_auth = self.run_cli(['resume', str(p1), '--retry-uncertain', '--stop-after', '0'])
        self.assertEqual(rc_auth, 3, err_auth)
        self.assertEqual(self.calls('call'), [])
        recs_mid = records.read(p1 / 'game.jsonl')
        ru_mid = [r for r in recs_mid if r['type'] == 'retry_uncertain']
        self.assertEqual(len(ru_mid), 1)
        self.assertEqual((ru_mid[0]['expected_turn'], ru_mid[0]['responses_session_id'], ru_mid[0]['session']),
                         (2, resp_sid1, sid1))
        # Late process advances <sid>.json to 2 turns while process is dead.
        sess_path1 = p1 / runner.SESSIONS_SUBDIR / f'{sid1}.json'
        saved1 = json.loads(sess_path1.read_text(encoding='utf-8'))
        saved1['turns'].append({'turn': 2, 'session': sid1, 'model': 'gpt-6.3-astra'})
        sess_path1.write_text(json.dumps(saved1), encoding='utf-8')

        self.clear_calls()
        self.set_plan([{'text': 'Move: g1f3'}])
        rc_plain, out_plain, _ = self.run_cli(['resume', str(p1)])
        self.assertEqual(rc_plain, 3)
        self.assertIn('授权重发固定为第 2 轮', out_plain)
        self.assertEqual(self.calls('call'), [])
        self.assertFalse(any(r['type'] == 'call_started' and r.get('expected_turn') == 3
                             for r in records.read(p1 / 'game.jsonl')))

        # B) Same crash-after-auth, but late process only advanced underlying responses-sessions/<resp_sid>.json
        #    to turns=2 (leaving <sid>.json at 1 turn) -> plain resume still catches and blocks with 0 calls!
        p2, _, resp_sid2 = self._setup_midgame_turn2_pending('crash-after-auth-t2-store', with_fail=False)
        self.clear_calls()
        self.assertEqual(self.run_cli(['resume', str(p2), '--retry-uncertain', '--stop-after', '0'])[0], 3)
        resp_file2 = p2 / '.llm-chat' / 'responses-sessions' / f'{resp_sid2}.json'
        resp_file2.write_text(json.dumps({'session_id': resp_sid2, 'turns': 2}), encoding='utf-8')
        self.clear_calls()
        self.set_plan([{'text': 'Move: g1f3'}])
        rc2, out2, _ = self.run_cli(['resume', str(p2)])
        self.assertEqual(rc2, 3)
        self.assertIn('committed_desync', out2)
        self.assertEqual(self.calls('call'), [])

        # C) Turn 1: retry_uncertain(expected_turn=1) persisted -> immediately interrupted ->
        #    late process advances <sid>.json to 1 turn -> plain resume pins expected_turn=1 and blocks!
        self.clear_calls()
        self.set_plan([{'error_kind': 'backend', 'message': 'transient 502 on turn 1'}])
        self.assertEqual(self.play('crash-after-auth-t1', max_plies='1')[0], 3)
        p3 = self.root / 'runs' / 'crash-after-auth-t1'
        cs1 = next(r for r in records.read(p3 / 'game.jsonl') if r['type'] == 'call_started')
        sid3 = cs1['session']
        self.assertEqual(self.run_cli(['resume', str(p3), '--retry-uncertain', '--stop-after', '0'])[0], 3)
        sess_path3 = p3 / runner.SESSIONS_SUBDIR / f'{sid3}.json'
        saved3 = json.loads(sess_path3.read_text(encoding='utf-8'))
        saved3['turns'].append({'turn': 1, 'session': sid3, 'model': 'gpt-6.3-astra'})
        sess_path3.write_text(json.dumps(saved3), encoding='utf-8')
        self.clear_calls()
        self.set_plan([{'text': 'Move: e2e4'}])
        rc3, out3, _ = self.run_cli(['resume', str(p3)])
        self.assertEqual(rc3, 3)
        self.assertIn('授权重发固定为第 1 轮', out3)
        self.assertEqual(self.calls('call'), [])

        # D) Control: when neither file drifted after crash-after-auth, plain resume succeeds with pinned turn 2!
        p4, _, resp_sid4 = self._setup_midgame_turn2_pending('crash-after-auth-t2-ok', with_fail=False)
        self.clear_calls()
        self.assertEqual(self.run_cli(['resume', str(p4), '--retry-uncertain', '--stop-after', '0'])[0], 3)
        self.set_plan([{'text': 'Move: g1f3'}])
        rc4, _, err4 = self.run_cli(['resume', str(p4)])
        self.assertEqual(rc4, 0, err4)
        c4 = self.calls('call')
        self.assertEqual(len(c4), 1)
        self.assertEqual(c4[0]['req']['session_id'], resp_sid4)
        self.assertEqual(c4[0]['req']['expected_turn'], 2)
        self.assertTrue(c4[0]['req']['resume'])

    def test_runner_in_lock_session_id_tamper_blocks_dispatch_to_session_b(self):
        # 1) Continuation (resume): replace responses_session_id with same-turn session B before lock ->
        #    llm_chat blocks inside SessionLock with session_conflict (dispatched=False), 0 dispatches to B!
        self.clear_calls()
        self.set_plan([{'text': 'Move: e2e4'}])
        self.assertEqual(self.play('tamper-sid-resume', '--stop-after', '2', max_plies='3')[0], 3)
        p1 = self.root / 'runs' / 'tamper-sid-resume'
        cs1 = next(r for r in records.read(p1 / 'game.jsonl') if r['type'] == 'call_started')
        sid1, resp_sid_a1 = cs1['session'], cs1['responses_session_id']
        sess_path1 = p1 / runner.SESSIONS_SUBDIR / f'{sid1}.json'
        resp_sid_b = 'b' * 32

        self.clear_calls()
        self.set_plan([{'text': 'Move: g1f3'}])
        seen_cmds = []
        orig_run = chat.run

        def tamper_before_lock(cmd, prompt, cwd, env, timeout):
            seen_cmds.append(list(cmd))
            saved = json.loads(sess_path1.read_text(encoding='utf-8'))
            self.assertEqual(len(saved['turns']), 1)
            saved['responses_session_id'] = resp_sid_b  # same turn count, different underlying session B!
            sess_path1.write_text(json.dumps(saved), encoding='utf-8')
            return orig_run(cmd, prompt, cwd, env, timeout)

        with mock.patch.object(chat, 'run', side_effect=tamper_before_lock):
            rc1, _, _ = self.run_cli(['resume', str(p1)])
        self.assertEqual(rc1, 3)
        self.assertEqual(len(seen_cmds), 1)
        self.assertEqual(seen_cmds[0][seen_cmds[0].index('--session') + 1], sid1)
        self.assertEqual(seen_cmds[0][seen_cmds[0].index('--session-id') + 1], resp_sid_a1)
        self.assertEqual(seen_cmds[0][seen_cmds[0].index('--expected-turn') + 1], '2')
        self.assertEqual(self.calls('call'), [])  # 0 calls sent to session B!
        cf1 = [r for r in records.read(p1 / 'game.jsonl') if r['type'] == 'call_fail'][-1]
        self.assertEqual(cf1['error_meta']['kind'], 'session_conflict')
        self.assertIs(cf1['dispatched'], False)

        # 2) Authorized retry (--retry-uncertain): same lock-before tamper to session B -> blocked, 0 calls!
        p2, sid2, resp_sid_a2 = self._setup_midgame_turn2_pending('tamper-sid-retry')
        sess_path2 = p2 / runner.SESSIONS_SUBDIR / f'{sid2}.json'
        self.clear_calls()
        self.set_plan([{'text': 'Move: g1f3'}])
        seen_cmds2 = []

        def tamper_retry_before_lock(cmd, prompt, cwd, env, timeout):
            seen_cmds2.append(list(cmd))
            saved = json.loads(sess_path2.read_text(encoding='utf-8'))
            saved['responses_session_id'] = resp_sid_b
            sess_path2.write_text(json.dumps(saved), encoding='utf-8')
            return orig_run(cmd, prompt, cwd, env, timeout)

        with mock.patch.object(chat, 'run', side_effect=tamper_retry_before_lock):
            rc2, _, _ = self.run_cli(['resume', str(p2), '--retry-uncertain'])
        self.assertEqual(rc2, 3)
        self.assertEqual(len(seen_cmds2), 1)
        self.assertEqual(seen_cmds2[0][seen_cmds2[0].index('--session-id') + 1], resp_sid_a2)
        self.assertEqual(self.calls('call'), [])
        cf2 = [r for r in records.read(p2 / 'game.jsonl') if r['type'] == 'call_fail'][-1]
        self.assertEqual(cf2['error_meta']['kind'], 'session_conflict')
        self.assertIs(cf2['dispatched'], False)

    def test_runner_post_commit_local_save_oserror_permanently_blocks_retry(self):
        # Executor commits Turn 1 and chmods <run_dir>/.llm-chat/sessions read-only so llm_chat's
        # post-commit save_session raises OSError -> call_fail records session_committed=True,
        # committed_turn=1, and retry_decision permanently refuses --retry-uncertain!
        self.clear_calls()
        self.set_plan([{'text': 'Move: e2e4', '_chmod_sessions_ro': True}])
        p = self.root / 'runs' / 'post-commit-oserr'
        sess_dir = p / runner.SESSIONS_SUBDIR
        self.addCleanup(lambda: sess_dir.exists() and os.chmod(sess_dir, 0o700))

        rc, _, _ = self.play('post-commit-oserr', max_plies='1')
        if sess_dir.exists():
            os.chmod(sess_dir, 0o700)
        self.assertEqual(rc, 3)
        recs = records.read(p / 'game.jsonl')
        cs = next(r for r in recs if r['type'] == 'call_started')
        cf = next(r for r in recs if r['type'] == 'call_fail')
        self.assertEqual(cf['error_meta']['kind'], 'storage_error')
        self.assertIs(cf['dispatched'], True)
        self.assertIs(cf['session_committed'], True)
        self.assertEqual(cf['committed_turn'], 1)
        self.assertEqual(cf['session_id'], cs['responses_session_id'])

        # Even if underlying responses-sessions file is deleted, call_fail commit evidence permanently blocks retry!
        for rf in (p / '.llm-chat' / 'responses-sessions').glob('*.json'):
            rf.unlink()
        self.clear_calls()
        ctx = runner.load(C, str(p))
        ev, info = runner.retry_decision(ctx)
        self.assertIsNone(ev)
        self.assertEqual(info['deny'], 'committed_desync')
        self.assertEqual(self.calls('inspect_session'), [])
        self.set_plan([{'text': 'Move: e2e4'}])
        rc_retry, out_retry, _ = self.run_cli(['resume', str(p), '--retry-uncertain'])
        self.assertEqual(rc_retry, 3)
        self.assertIn('两阶段失步', out_retry)
        self.assertEqual(self.calls('call'), [])

    def test_single_responses_player_missing_session_still_runs_circuit_open_preflight(self):
        pf_open = {
            'protocol_version': 1, 'ok': False, 'error_kind': 'circuit_open', 'dispatched': False,
            'message': 'circuit breaker open', '_code': 1,
        }
        self.clear_calls()
        self.set_plan([{'text': 'Move: e2e4'}])
        self.assertEqual(self.play('single-resp-cb', '--stop-after', '2', max_plies='3')[0], 3)
        p = self.root / 'runs' / 'single-resp-cb'
        recs_before = records.read(p / 'game.jsonl')
        sid = next(r['session'] for r in recs_before if r['type'] == 'attempt' and r['side'] == 'w')
        sess_file = p / runner.SESSIONS_SUBDIR / f'{sid}.json'
        orig_sess = json.loads(sess_file.read_text(encoding='utf-8'))

        # 1) Missing local session, wrong backend, or tampered session hash (while executor matches previous_cfg):
        #    circuit_open MUST still be detected via preflight_responses and return exit 3 (NOT 2)!
        def mutate_missing():
            if sess_file.exists():
                sess_file.unlink()

        def mutate_backend():
            sess_file.write_text(json.dumps({**orig_sess, 'backend': 'codex'}), encoding='utf-8')

        def mutate_session_hash():
            sess_file.write_text(json.dumps({**orig_sess, 'responses_executor_sha256': 'tampered'}), encoding='utf-8')

        for label, mutate in (
            ('missing_session', mutate_missing),
            ('wrong_backend', mutate_backend),
            ('tampered_session_hash', mutate_session_hash),
        ):
            with self.subTest(case=label):
                mutate()
                self.clear_calls()
                self.set_plan(preflight=pf_open)
                rc_cb, out_cb, err_cb = self.run_cli(['resume', str(p)])
                self.assertEqual(rc_cb, 3, err_cb)
                self.assertIn('熔断', out_cb)
                self.assertEqual(len(self.calls('preflight')), 1)
                self.assertEqual(records.read(p / 'game.jsonl'), recs_before)

                # Control: once circuit clears, the exact same local session fault returns ConfigError (rc=2).
                self.set_plan(preflight={'protocol_version': 1, 'ok': True})
                rc_cfg, _, _ = self.run_cli(['resume', str(p)])
                self.assertEqual(rc_cfg, 2)

        # 2) Security control: if the executor binary itself is switched (violating previous_cfg SHA-256),
        #    preflight MUST fail with rc=2 WITHOUT invoking the untrusted other_exe!
        mutate_missing()
        self.clear_calls()
        self.set_plan(preflight=pf_open)
        with mock.patch.dict(os.environ, {EXECUTOR_ENV: str(self.other_exe)}):
            rc_sw, _, _ = self.run_cli(['resume', str(p)])
        self.assertEqual(rc_sw, 2)
        self.assertEqual(self.calls('preflight'), [])

        # 3) Direct chat.preflight without previous_cfg: missing local session still raises CircuitOpenError;
        #    mismatched saved session hash without previous_cfg does NOT run unverified executor.
        self.set_plan(preflight=pf_open)
        with self.assertRaises(chat.CircuitOpenError):
            chat.preflight({'w': 'responses:gpt-6.3-astra', 'b': 'random'},
                           sessions={'w': sid}, via_chat=True, sessions_dir=p / runner.SESSIONS_SUBDIR)
        mutate_session_hash()
        self.clear_calls()
        with self.assertRaises(chat.ConfigError):
            chat.preflight({'w': 'responses:gpt-6.3-astra', 'b': 'random'},
                           sessions={'w': sid}, via_chat=True, sessions_dir=p / runner.SESSIONS_SUBDIR)
        self.assertEqual(self.calls('preflight'), [])

        # 4) Batch resume of unfinished single-responses game with missing local session + circuit_open -> rc=3!
        self.clear_calls()
        self.set_plan([{'text': 'Move: e2e4'}])
        b_args = ['run', '--game', 'chess', '--batch', 'rb-missing-sess-cb', '--out', str(self.root / 'runs'),
                  '--player', 'responses:gpt-6.3-astra', '--opp', 'random', '--seeds', '1',
                  '--colors', 'w', '--opening', 'none', '--no-analyze', '--max-plies', '3',
                  '--stop-after', '2', '--jobs', '1']
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(batch.main(b_args), 3)
        bg = self.root / 'runs' / 'rb-missing-sess-cb' / 'random-s1-w'
        bsid = next(r['session'] for r in records.read(bg / 'game.jsonl')
                    if r['type'] == 'attempt' and r['side'] == 'w')
        (bg / runner.SESSIONS_SUBDIR / f'{bsid}.json').unlink()
        self.clear_calls()
        # Parent batch preflight passes, then unfinished-game resume preflight hits circuit_open!
        self.set_plan(preflight=[{'protocol_version': 1, 'ok': True}, pf_open])
        out_b, err_b = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out_b), contextlib.redirect_stderr(err_b):
            rc_b = batch.main(b_args)
        self.assertEqual(rc_b, 3, err_b.getvalue())
        self.assertIn('熔断', out_b.getvalue())
        self.assertEqual(len(self.calls('preflight')), 2)
        self.assertEqual(self.calls('call'), [])

    def test_unicode_line_separators_preserve_refusal_lock_committed_storage_lock_and_meta(self):
        # 6 end-to-end regression cases across U+2028 / U+2029 / U+0085 (refusal lock + committed storage_error
        # with missing underlying file), plus end-to-end LLM_CHAT_META single-line verification.
        seps = (('u2028', '\u2028'), ('u2029', '\u2029'), ('u0085', '\u0085'))
        for label, sep in seps:
            with self.subTest(case='refusal_lock', sep=label):
                self.clear_calls()
                # Deliberately omit _refusal_body_text phrases so refusal lock relies strictly on LLM_CHAT_ERROR JSON.
                self.set_plan([{
                    'error_kind': 'refusal',
                    'message': f'policy block{sep}no move',
                    'partial_text': f'draft{sep}text',
                }])
                tag = f'sep-ref-{label}'
                rc, _, _ = self.play(tag, max_plies='1')
                self.assertEqual(rc, 3)
                p = self.root / 'runs' / tag
                recs = records.read(p / 'game.jsonl')
                self.assertIsNotNone(runner.refusal_record(recs))
                self.assertIn('refusal', [r['type'] for r in recs])
                self.assertFalse(any(r['type'] in ('forfeit', 'end') for r in recs))
                self.assertEqual(self.run_cli(['resume', str(p)])[0], 3)
                self.assertEqual(self.run_cli(['resume', str(p), '--retry-uncertain'])[0], 3)
                self.assertEqual(len(self.calls('call')), 1)

            with self.subTest(case='committed_storage_missing_file_lock', sep=label):
                self.clear_calls()
                self.set_plan([{
                    'error_kind': 'storage_error',
                    'dispatched': True,
                    'session_committed': True,
                    'committed_turn': 1,
                    'message': f'local store failed{sep}after commit',
                    'partial_text': f'Reason: develop{sep}Move: e2e4',
                }])
                tag = f'sep-store-{label}'
                rc, _, _ = self.play(tag, max_plies='1')
                self.assertEqual(rc, 3)
                p = self.root / 'runs' / tag
                resp_files = list((p / '.llm-chat' / 'responses-sessions').glob('*.json'))
                self.assertEqual(resp_files, [])  # underlying file missing -> inspect_session would see exists=False
                recs = records.read(p / 'game.jsonl')
                cf = next(r for r in recs if r['type'] == 'call_fail')
                self.assertEqual(cf['error_meta']['kind'], 'storage_error')
                self.assertIs(cf['session_committed'], True)
                self.assertEqual(cf['committed_turn'], 1)
                self.assertEqual(cf['partial_text'], f'Reason: develop{sep}Move: e2e4')

                self.clear_calls()
                ev, info = runner.retry_decision(runner.load(C, str(p)))
                self.assertIsNone(ev)
                self.assertEqual(info['deny'], 'committed_desync')
                self.assertEqual(self.calls('inspect_session'), [])
                self.set_plan([{'text': 'Move: e2e4'}])
                rc_retry, out_retry, _ = self.run_cli(['resume', str(p), '--retry-uncertain'])
                self.assertEqual(rc_retry, 3)
                self.assertIn('两阶段失步', out_retry)
                self.assertEqual(self.calls('call'), [])
                self.assertFalse(any(r['type'] == 'retry_uncertain' for r in records.read(p / 'game.jsonl')))

            with self.subTest(case='meta_single_line', sep=label):
                self.clear_calls()
                self.set_plan([{'text': 'Move: e2e4', 'policy_warning': f'audit note{sep}line 2'}])
                tag = f'sep-meta-{label}'
                rc, _, err = self.play(tag, max_plies='1')
                self.assertEqual(rc, 0, err)
                recs = records.read(self.root / 'runs' / tag / 'game.jsonl')
                att = next(r for r in recs if r['type'] == 'attempt' and r['side'] == 'w')
                self.assertEqual(att['claude']['meta']['policy_warning'], f'audit note{sep}line 2')


if __name__ == '__main__':
    unittest.main()
