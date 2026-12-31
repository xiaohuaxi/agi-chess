"""离线单元测试：JSON 结构化输出三档（text / json / json-schema）、严格解析、A/B 自弈与向后兼容。

绝不调用真实模型 API；使用临时目录与本地 mock 执行器，跑完自动清理。
"""
import argparse
import contextlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import chess
import chess.pgn

from agi_chess import analyze as A, batch as B, chat, chess_ as C, cli, memory as M, records, runner
from agi_chess import xiangqi as X
from agi_chess.engine import find_engine_binary

STOCKFISH_MISSING = find_engine_binary('stockfish', 'STOCKFISH') is None

FAKE_CHAT = r'''
import json, os, sys, uuid
d = os.environ['FAKE_CHAT_DIR']
argv = sys.argv[1:]
prompt = sys.stdin.read()
with open(os.path.join(d, 'plan.json'), encoding='utf-8') as f:
    plan = json.load(f)
calls_p = os.path.join(d, 'calls.jsonl')
n = len(open(calls_p, encoding='utf-8').readlines()) if os.path.exists(calls_p) else 0
with open(calls_p, 'a', encoding='utf-8') as f:
    f.write(json.dumps({'argv': argv, 'stdin': prompt}, ensure_ascii=False) + '\n')
step = plan[n] if n < len(plan) else {'error': 'plan exhausted'}
if 'text' in step:
    sid = argv[argv.index('--session') + 1] if '--session' in argv else str(uuid.uuid4())
    sys.stdout.write(step['text'] + '\n')
    meta = {'session': sid, 'model': 'fake-model', 'provider': 'fake', 'cache_read': 5, 'cache_write': 1,
            'cost_usd': step.get('cost', 0.01), 'input_tokens': 10, 'output_tokens': 20, 'reasoning_tokens': 15}
    meta.update(step.get('extra_meta', {}))
    sys.stderr.write('LLM_CHAT_META ' + json.dumps(meta, ensure_ascii=False) + '\n')
    sys.exit(0)
sys.stderr.write('llm-chat: error: ' + step['error'] + '\n')
if 'error_meta' in step:
    sys.stderr.write('LLM_CHAT_ERROR ' + json.dumps(step['error_meta'], ensure_ascii=False) + '\n')
sys.exit(step.get('rc', 1))
'''

FAKE_RESPONSES_EXEC = r'''
import json, os, sys
from pathlib import Path

root = Path(__file__).parent
req = json.loads(sys.stdin.read())
with (root / 'calls.jsonl').open('a', encoding='utf-8') as log:
    log.write(json.dumps(req, ensure_ascii=False) + '\n')

action = req.get('action')
if action == 'preflight':
    print(json.dumps({'protocol_version': 1, 'ok': True}))
    sys.exit(0)
if action == 'inspect_session':
    sdir = Path(req['sessions_dir'])
    sid = req['session_id']
    spath = sdir / f'{sid}.json'
    if not spath.exists():
        print(json.dumps({'protocol_version': 1, 'ok': True, 'exists': False, 'turns': 0, 'session_id': sid}))
    else:
        saved = json.loads(spath.read_text(encoding='utf-8'))
        print(json.dumps({'protocol_version': 1, 'ok': True, 'exists': True, 'turns': saved['turns'], 'session_id': sid}))
    sys.exit(0)

plan = json.loads((root / 'plan.json').read_text(encoding='utf-8'))
idx_p = root / 'call_idx'
idx = int(idx_p.read_text()) if idx_p.exists() else 0
idx_p.write_text(str(idx + 1))
step = plan[idx] if idx < len(plan) else {'ok': False, 'error_kind': 'backend', 'message': 'plan exhausted'}

sdir = Path(req['sessions_dir'])
sdir.mkdir(parents=True, exist_ok=True)
sid = req['session_id']
spath = sdir / f'{sid}.json'
prev = json.loads(spath.read_text(encoding='utf-8')).get('turns', 0) if spath.exists() else 0

if step.get('error_kind'):
    out = {
        'protocol_version': 1,
        'ok': False,
        'error_kind': step['error_kind'],
        'dispatched': step.get('dispatched', True),
        'session_committed': False,
        'committed_turn': prev,
        'session_id': sid,
        'message': step.get('message', 'simulated error'),
        'raw_error': None,
    }
    print(json.dumps(out, ensure_ascii=False))
    sys.exit(1)

turn = req['expected_turn']
spath.write_text(json.dumps({'session_id': sid, 'turns': turn}), encoding='utf-8')
out = {
    'protocol_version': 1,
    'ok': True,
    'session_id': sid,
    'turn': turn,
    'session_committed': True,
    'text': step['text'],
    'response_id': f'resp_{idx}',
    'model': req['model'],
    'usage': {
        'input_tokens': 100,
        'output_tokens': 25,
        'reasoning_tokens': 10,
        'cache_read_tokens': 40,
        'cache_write_tokens': 0,
    },
    'policy_warning': None,
}
print(json.dumps(out, ensure_ascii=False))
sys.exit(0)
'''


def mkchess(fen):
    b = chess.Board(fen)
    return {'board': b, 'fens': [fen], 'moves': [], 'record': []}


def mkxq(pieces, stm):
    fen = X.board_fen(pieces) + ' %s - - 0 1' % stm
    return {'fens': [fen], 'fsf': [], 'moves': [], 'record': []}


class FormatHelpersAndSchema(unittest.TestCase):
    def test_format_helpers_defaults(self):
        self.assertEqual(M.OUTPUT_FORMATS, ('text', 'json', 'json-schema'))
        for sc in (None, {}, {'output_format': None}, {'output_format': 'text'}):
            self.assertEqual(M.output_format(sc), 'text')
            self.assertFalse(M.is_json(sc))
            self.assertFalse(M.is_json_schema(sc))
        sc_json = {'output_format': 'json'}
        self.assertEqual(M.output_format(sc_json), 'json')
        self.assertTrue(M.is_json(sc_json))
        self.assertFalse(M.is_json_schema(sc_json))
        sc_schema = {'output_format': 'json-schema'}
        self.assertEqual(M.output_format(sc_schema), 'json-schema')
        self.assertTrue(M.is_json(sc_schema))
        self.assertTrue(M.is_json_schema(sc_schema))

    def test_four_strict_schemas_and_key_order(self):
        cases = [
            ({'reason': 'plain', 'memory': 'session'}, ['reason', 'move']),
            ({'reason': 'off', 'memory': 'session'}, ['move']),
            ({'reason': 'plain', 'memory': 'notes'}, ['reason', 'note', 'move']),
            ({'reason': 'off', 'memory': 'notes'}, ['note', 'move']),
            ({'reason': 'brief', 'memory': 'stateless'}, ['reason', 'move']),
            ({}, ['reason', 'move']),
        ]
        for sc, want_keys in cases:
            with self.subTest(sc=sc):
                sch = M.json_schema_for(sc)
                self.assertEqual(sch['type'], 'object')
                self.assertIs(sch['additionalProperties'], False)
                self.assertEqual(sch['required'], want_keys)
                self.assertEqual(list(sch['properties'].keys()), want_keys)
                for k in want_keys:
                    self.assertEqual(sch['properties'][k], {'type': 'string'})
                    self.assertNotIn('pattern', sch['properties'][k])


class JsonPromptsAndRedlines(unittest.TestCase):
    def _sc(self, **kw):
        base = {'protocol': 'real', 'lang': 'en', 'memory': 'session', 'reason': 'plain',
                'selfcheck': 'off', 'max_plies': 200, 'retries': 2, 'output_format': 'json'}
        base.update(kw)
        return base

    def test_system_prompts_preserve_redlines_and_have_no_text_markers(self):
        for G, ex_mv in ((C, 'e2e4'), (X, 'h2e2')):
            for fmt in ('json', 'json-schema'):
                for lang in ('en', 'zh'):
                    for mem in ('session', 'notes'):
                        for reason in ('plain', 'brief', 'detailed', 'off'):
                            sc = self._sc(lang=lang, memory=mem, reason=reason, output_format=fmt)
                            s = G.system_prompt('w', sc, M.system_text(sc))
                            # 不混入旧文本格式标记
                            self.assertNotIn('Move: ', s)
                            self.assertNotIn('Note: ', s)
                            self.assertNotIn('着法: ', s)
                            self.assertNotIn('便条: ', s)
                            # 包含合法单行 JSON 示例且键序与 schema 完全一致
                            marker = 'Example: ' if lang == 'en' else '示例：'
                            self.assertIn(marker, s)
                            ex_str = s.split(marker, 1)[1].splitlines()[0]
                            ex_obj = json.loads(ex_str)
                            self.assertEqual(list(ex_obj.keys()), M.json_schema_for(sc)['required'])
                            self.assertEqual(ex_obj['move'], ex_mv)
                            if lang == 'en':
                                self.assertNotIn('thinking', s.lower())
                                self.assertNotIn('reasoning', s.lower())
                                if reason == 'plain':
                                    self.assertIn('1-3 sentences, third-person summary, no bullet lists', s)
                                elif reason == 'brief':
                                    self.assertIn('one-sentence objective note on the position in third person', s)
                                if mem == 'notes':
                                    self.assertIn('up to ~80 words, content up to you; empty string if none', s)
                            else:
                                self.assertNotIn('思考', s)
                                self.assertNotIn('思路过程', s)
                                if reason == 'plain':
                                    self.assertIn('用你自己的话写出这步的理由（为什么这样走）', s)
                                elif reason == 'brief':
                                    self.assertIn('用你自己的话简短写出这步的理由（为什么这样走）', s)

    def test_ask_and_redo_prompt_under_json_notes(self):
        for lang in ('en', 'zh'):
            sc = self._sc(lang=lang, memory='notes', output_format='json')
            for txt in (M.ask(sc), M.redo_prompt(sc)):
                self.assertNotIn('Note: ', txt)
                self.assertNotIn('Move: ', txt)
                self.assertNotIn('便条: ', txt)
                self.assertNotIn('着法: ', txt)
                self.assertIn('"note"', txt)
                if lang == 'en':
                    self.assertNotIn('thinking', txt.lower())
                    self.assertNotIn('reasoning', txt.lower())
                else:
                    self.assertNotIn('思考', txt)
                    self.assertNotIn('思路过程', txt)
            # 非 notes 下保持简洁且不混入文本标记
            sc_sess = self._sc(lang=lang, memory='session', output_format='json')
            self.assertEqual(M.ask(sc_sess), M.ASK_REAL_EN if lang == 'en' else M.ASK_REAL)

    def test_retry_prompt_real_json_has_no_weird_none(self):
        for lang in ('en', 'zh'):
            inv = M.feedback_text(self._sc(lang=lang), 'invalid_json')
            ill = M.feedback_text(self._sc(lang=lang), 'illegal')
            # session 档 invalid_json
            sc_s = self._sc(lang=lang, memory='session', output_format='json')
            r1 = M.retry_prompt_real(sc_s, 'BASE', [('（没写）', inv)], 2)
            self.assertNotIn('(none)', r1)
            self.assertNotIn('（没写）', r1)
            self.assertIn(inv, r1)
            self.assertIn('JSON', r1)
            # session 档 illegal
            r2 = M.retry_prompt_real(sc_s, 'BASE', [('a1a8', ill)], 1)
            self.assertIn('a1a8', r2)
            self.assertIn(ill, r2)
            self.assertIn('JSON', r2)
            # stateless / notes 档混合历史
            sc_sl = self._sc(lang=lang, memory='stateless', output_format='json')
            r3 = M.retry_prompt_real(sc_sl, 'BASE', [('（没写）', inv), ('a1a8', ill)], 1)
            self.assertNotIn('(none)', r3)
            self.assertNotIn('（没写）', r3)
            self.assertIn('a1a8', r3)
            self.assertIn(inv, r3)
            self.assertIn(ill, r3)

    def test_text_prompts_unchanged(self):
        sc_en = {'protocol': 'real', 'lang': 'en', 'memory': 'session', 'reason': 'plain',
                 'selfcheck': 'off', 'max_plies': 200, 'retries': 2, 'output_format': 'text'}
        sc_old = dict(sc_en)
        sc_old.pop('output_format')
        c_en = C.system_prompt('w', sc_en, M.system_text(sc_en))
        x_en = X.system_prompt('w', sc_en, M.system_text(sc_en))
        self.assertEqual(c_en, C.system_prompt('w', sc_old, M.system_text(sc_old)))
        self.assertEqual(x_en, X.system_prompt('w', sc_old, M.system_text(sc_old)))
        self.assertEqual(M.ask(sc_en), M.ask(sc_old))
        # 固定原文基线断言（与 HEAD 34ecbdb 逐字节一致，防止 text 提示词回归）
        self.assertIn(
            'Response format: First write a brief objective note on the position (1-3 sentences, third-person summary, '
            'no bullet lists); then on a new line write "Move: " followed by your move, using UCI coordinates from '
            "origin to destination (e.g. Move: e2e4; append promotion piece letter, e.g. e7e8q; write castling as the "
            "king's move, e.g. e1g1), or SAN (e.g. Move: Nf3, Move: O-O).",
            c_en,
        )
        self.assertIn(
            'Response format: First write a brief objective note on the position (1-3 sentences, third-person summary, '
            'no bullet lists); then on a new line write "Move: " followed by your move, using ICCS coordinates '
            '(e.g. Move: h2e2).',
            x_en,
        )
        sc_zh = dict(sc_en, lang='zh')
        sc_zh_old = dict(sc_zh)
        sc_zh_old.pop('output_format')
        c_zh = C.system_prompt('w', sc_zh, M.system_text(sc_zh))
        x_zh = X.system_prompt('w', sc_zh, M.system_text(sc_zh))
        self.assertEqual(c_zh, C.system_prompt('w', sc_zh_old, M.system_text(sc_zh_old)))
        self.assertEqual(x_zh, X.system_prompt('w', sc_zh_old, M.system_text(sc_zh_old)))
        self.assertIn(
            '回答格式：先用你自己的话写出这步的理由（为什么这样走），怎么写由你定；然后另起一行写「着法: 」加着法，'
            '用 UCI 坐标写起点加终点（例如 着法: e2e4；升变在后面加棋子字母，如 e7e8q；易位写王的走法，如 e1g1），'
            '也可以用 SAN（例如 着法: Nf3、着法: O-O）。',
            c_zh,
        )
        self.assertIn(
            '回答格式：先用你自己的话写出这步的理由（为什么这样走），怎么写由你定；然后另起一行写「着法: 」加着法，'
            '用 ICCS 坐标（例如 着法: h2e2），也可以用中文记谱（例如 着法: 炮二平五）。',
            x_zh,
        )


class ParseJsonReply(unittest.TestCase):
    def test_valid_all_four_schemas_and_empty_reason_note_normalization(self):
        # S1: reason + move
        sc1 = {'output_format': 'json', 'reason': 'plain', 'memory': 'session'}
        r = M.parse_json_reply('  {"reason": "White controls the center.", "move": "e2e4"} \n', sc1)
        self.assertEqual(r, {'ok': True, 'move_text': 'e2e4', 'rationale': 'White controls the center.',
                             'note': None, 'fenced': False, 'feedback': None, 'error': None, 'channel_error': None})
        # 空理由允许且归一为 None
        r_empty = M.parse_json_reply('{"reason": "   ", "move": " e2e4 "}', sc1)
        self.assertTrue(r_empty['ok'])
        self.assertEqual((r_empty['move_text'], r_empty['rationale']), ('e2e4', None))

        # S2: move only
        sc2 = {'output_format': 'json', 'reason': 'off', 'memory': 'session'}
        r2 = M.parse_json_reply('{"move": "Nf3"}', sc2)
        self.assertTrue(r2['ok'])
        self.assertEqual((r2['move_text'], r2['rationale'], r2['note']), ('Nf3', None, None))

        # S3: reason + note + move
        sc3 = {'output_format': 'json', 'reason': 'plain', 'memory': 'notes'}
        r3 = M.parse_json_reply('{"reason": "Centralize.", "note": "Watch d5.", "move": "e2e4"}', sc3)
        self.assertTrue(r3['ok'])
        self.assertEqual((r3['move_text'], r3['rationale'], r3['note']), ('e2e4', 'Centralize.', 'Watch d5.'))
        r3_empty_note = M.parse_json_reply('{"reason": "", "note": "", "move": "e2e4"}', sc3)
        self.assertTrue(r3_empty_note['ok'])
        self.assertEqual((r3_empty_note['rationale'], r3_empty_note['note']), (None, None))

        # S4: note + move
        sc4 = {'output_format': 'json', 'reason': 'off', 'memory': 'notes'}
        r4 = M.parse_json_reply('{"note": "Castle next.", "move": "g1f3"}', sc4)
        self.assertTrue(r4['ok'])
        self.assertEqual((r4['move_text'], r4['rationale'], r4['note']), ('g1f3', None, 'Castle next.'))

    def test_fence_handling_json_vs_json_schema(self):
        sc_json = {'output_format': 'json', 'reason': 'plain', 'memory': 'session'}
        sc_schema = {'output_format': 'json-schema', 'reason': 'plain', 'memory': 'session'}
        fenced_variants = [
            '```json\n{"reason": "Center.", "move": "e2e4"}\n```',
            '  ```JSON  \r\n{"reason": "Center.", "move": "e2e4"}\r\n```  \n',
            '```\n{\n  "reason": "Center.",\n  "move": "e2e4"\n}\n```',
        ]
        for raw in fenced_variants:
            with self.subTest(raw=raw):
                rj = M.parse_json_reply(raw, sc_json)
                self.assertTrue(rj['ok'], rj)
                self.assertTrue(rj['fenced'])
                self.assertIsNone(rj['channel_error'])
                self.assertEqual((rj['move_text'], rj['rationale']), ('e2e4', 'Center.'))
                rs = M.parse_json_reply(raw, sc_schema)
                self.assertFalse(rs['ok'])
                self.assertFalse(rs['fenced'])
                self.assertIsNone(rs['move_text'])
                self.assertEqual(rs['feedback'], 'invalid_json')
                self.assertEqual(rs['channel_error'], 'fenced_json_schema')

    def test_rejects_malformed_prose_nested_dup_keys_and_bad_types(self):
        sc1 = {'output_format': 'json', 'reason': 'plain', 'memory': 'session'}
        sc2 = {'output_format': 'json', 'reason': 'off', 'memory': 'session'}
        bad_cases = [
            (sc1, None),
            (sc1, ''),
            (sc1, '   \n  '),
            # 前后散文绝不正则捞取
            (sc1, 'Here is my move:\n{"reason": "a", "move": "e2e4"}'),
            (sc1, '{"reason": "a", "move": "e2e4"}\nGood luck!'),
            (sc1, 'Sure:\n```json\n{"reason": "a", "move": "e2e4"}\n```'),
            (sc1, '```json\n{"reason": "a", "move": "e2e4"}\n```\nDone.'),
            # 嵌套围栏 / 多围栏 / 非法围栏首行
            (sc1, '```json\n```json\n{"reason": "a", "move": "e2e4"}\n```\n```'),
            (sc1, '```json\n{"reason": "a", "move": "e2e4"}\n```\n```json\n{"reason": "b", "move": "d2d4"}\n```'),
            (sc1, '```json {"reason": "a", "move": "e2e4"}```'),
            (sc1, '```python\n{"reason": "a", "move": "e2e4"}\n```'),
            (sc1, '````json\n{"reason": "a", "move": "e2e4"}\n````'),
            # 重复键
            (sc2, '{"move": "e2e4", "move": "d2d4"}'),
            (sc1, '{"reason": "a", "reason": "b", "move": "e2e4"}'),
            # 多对象
            (sc2, '{"move": "e2e4"}{"move": "d2d4"}'),
            (sc2, '{"move": "e2e4"}\n{"move": "d2d4"}'),
            # 非 dict
            (sc2, '["e2e4"]'),
            (sc2, '"e2e4"'),
            (sc2, '123'),
            (sc2, 'null'),
            # 缺键 / 多键
            (sc1, '{"move": "e2e4"}'),
            (sc2, '{"reason": "a", "move": "e2e4"}'),
            (sc1, '{"reason": "a", "note": "b", "move": "e2e4"}'),
            # 非 str 值
            (sc1, '{"reason": null, "move": "e2e4"}'),
            (sc1, '{"reason": 123, "move": "e2e4"}'),
            (sc1, '{"reason": ["a"], "move": "e2e4"}'),
            (sc1, '{"reason": true, "move": "e2e4"}'),
            (sc2, '{"move": 1234}'),
            (sc2, '{"move": null}'),
            # 空 move
            (sc1, '{"reason": "a", "move": ""}'),
            (sc1, '{"reason": "a", "move": "   \t\n  "}'),
        ]
        for sc, raw in bad_cases:
            with self.subTest(sc=sc, raw=raw):
                res = M.parse_json_reply(raw, sc)
                self.assertFalse(res['ok'])
                self.assertIsNone(res['move_text'])
                self.assertEqual(res['feedback'], 'invalid_json')
                self.assertIsNone(res['channel_error'])


class StrictMoveParsing(unittest.TestCase):
    def test_chess_strict_accepts_clean_uci_and_san(self):
        st = C.start()
        self.assertEqual(C.parse_strict(st, 'e2e4'), ('e2e4', None))
        self.assertEqual(C.parse_strict(st, '  e2e4  '), ('e2e4', None))
        self.assertEqual(C.parse_strict(st, 'Nf3'), ('g1f3', None))
        self.assertEqual(C.parse_strict(st, 'e4'), ('e2e4', None))
        # 易位与升变
        st_castle = C.start()
        for mv in ['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1c4', 'f8c5']:
            C.push(st_castle, mv)
        for text in ('e1g1', 'O-O', '0-0'):
            self.assertEqual(C.parse_strict(st_castle, text), ('e1g1', None), text)
        st_promo = mkchess('k7/4P3/8/8/8/8/8/7K w - - 0 1')
        for text in ('e7e8q', 'e8=Q', 'e8=Q+'):
            self.assertEqual(C.parse_strict(st_promo, text), ('e7e8q', None), text)

    def test_chess_strict_rejects_noise_markdown_null_moves_and_keeps_ambiguous(self):
        st_start = C.start()
        st_b = mkchess('4k3/8/5n2/8/8/8/8/3QK3 b - - 0 1')
        st_n = mkchess('4k3/8/8/4N3/8/8/8/4K3 w - - 0 1')
        st_promo = mkchess('k7/4P3/8/8/8/8/8/7K w - - 0 1')
        unreadable_cases = [
            (st_b, 'f6d5 best move?'),
            (st_n, 'e5d3now'),
            (st_start, 'e2e4 b5'),
            (st_start, 'e2-e4'),
            (st_start, 'e2 e4'),
            (st_start, 'e2e4+'),
            (st_start, 'E2E4'),
            (st_start, '**e2e4**'),
            (st_start, '`Nf3`'),
            (st_start, '"e4"'),
            (st_start, 'Nf3!'),
            (st_start, 'Nf3 best'),
            (st_start, 'Nb1-c3'),
            (st_start, '--'),
            (st_start, '0000'),
            (st_start, 'Z0'),
            (st_start, '@@@@'),
            (st_promo, 'e7e8=q'),
            (st_promo, 'e7e8Q'),
            (st_promo, 'e7e8 q'),
            (st_promo, 'e8=q'),
        ]
        for st, text in unreadable_cases:
            with self.subTest(text=text):
                mv, why = C.parse_strict(st, text)
                self.assertIsNone(mv)
                self.assertEqual(C.feedback(text, why), 'unreadable')
        # 歧义保留 ambiguous
        st_amb = mkchess('4k3/8/8/8/8/2N3N1/8/4K3 w - - 0 1')
        mv, why = C.parse_strict(st_amb, 'Ne4')
        self.assertIsNone(mv)
        self.assertEqual(C.feedback('Ne4', why), 'ambiguous')
        # 合法格式但棋规非法保留 illegal
        st_pin = mkchess('4r1k1/8/8/8/8/8/4B3/4K3 w - - 0 1')
        mv, why = C.parse_strict(st_pin, 'e2d3')
        self.assertEqual(mv, 'e2d3')
        self.assertEqual(C.feedback('e2d3', why), 'illegal')
        mv2, why2 = C.parse_strict(st_pin, 'Bd3+')
        self.assertIsNone(mv2)
        self.assertEqual(C.feedback('Bd3+', why2), 'illegal')
        # 老 text 模式 parse 行为不变
        self.assertEqual(C.parse(st_b, 'f6d5 best move?'), ('f6d5', None))
        self.assertEqual(C.parse(st_n, 'e5d3now'), ('e5d3', None))

    def test_xiangqi_strict_iccs_and_zh_exact_cn(self):
        st = X.start()
        sc_en = {'lang': 'en', 'output_format': 'json'}
        sc_zh = {'lang': 'zh', 'output_format': 'json'}
        self.assertEqual(X.parse_strict(st, 'h2e2', sc_en), ('h2e2', None))
        self.assertEqual(X.parse_strict(st, ' h2e2 ', sc_zh), ('h2e2', None))
        self.assertEqual(X.parse_strict(st, '炮二平五', sc_zh), ('h2e2', None))
        # 黑方半角/全角/繁体
        st2 = X.start()
        X.push(st2, 'h2e2')
        for cn in ('马8进7', '马８进７', '馬８進７'):
            self.assertEqual(X.parse_strict(st2, cn, sc_zh), ('h9g7', None), cn)
        # en 下拒绝中文记谱
        mv, why = X.parse_strict(st, '炮二平五', sc_en)
        self.assertIsNone(mv)
        self.assertEqual(X.feedback('炮二平五', why), 'unreadable')
        # 拒绝尾噪、截断、分隔符、markdown、前缀匹配
        for bad in ('h2e20', 'e2xe6', 'h2e2 (炮二平五)', 'h2-e2', 'h2 e2', 'H2E2', '**h2e2**', '`h2e2`',
                    '炮二平五 架中炮', '炮二平五(h2e2)', '**炮二平五**', '「炮二平五」', '炮 二 平 五'):
            with self.subTest(bad=bad):
                mv, why = X.parse_strict(st, bad, sc_zh)
                self.assertIsNone(mv)
                self.assertEqual(X.feedback(bad, why), 'unreadable')
        # 合法 ICCS 但棋规非法保留 illegal
        st_leg = mkxq({'d0': 'K', 'f9': 'k', 'e4': 'N', 'e5': 'P'}, 'w')
        mv, why = X.parse_strict(st_leg, 'e4f6', sc_en)
        self.assertEqual(mv, 'e4f6')
        self.assertEqual(X.feedback('e4f6', why), 'illegal')
        # 老 text 模式 resolve 行为不变（前缀匹配照旧）
        self.assertEqual(X.parse(st, 'h2e2 (炮二平五)'), ('h2e2', None))
        self.assertEqual(X.parse(st, '炮二平五 架中炮'), ('h2e2', None))


class CliBatchPreflightValidation(unittest.TestCase):
    def test_cli_side_keys_legacy_recite_and_dry_run_asymmetric(self):
        self.assertIn('output_format', cli.SIDE_KEYS)
        # legacy 拒绝 --output-format 与 --w/--b output_format=... 且不写入 sides
        for extra in (['--output-format', 'json'], ['--output-format', 'text'], ['--w', 'output_format=json']):
            with self.assertRaises(SystemExit):
                with contextlib.redirect_stdout(io.StringIO()):
                    cli.main(['play', '--game', 'chess', '--protocol', 'legacy', '--dry-run'] + extra)
        a = mock.Mock(protocol='legacy', **{k: None for k in cli.SIDE_KEYS})
        a.configure_mock(effort='medium', memory=None, history=-1, legal='none', selfcheck='off', recite='off',
                         notes_keep=1, session_view='full', retries=3)
        self.assertNotIn('output_format', cli.side_cfg(a, C, None, 200))

        # JSON 下禁止 recite=on
        for fmt in ('json', 'json-schema'):
            with self.assertRaises(SystemExit):
                with contextlib.redirect_stdout(io.StringIO()):
                    cli.main(['play', '--game', 'xiangqi', '--lang', 'zh', '--recite', 'on',
                              '--white', 'responses:gpt-6.3-astra', '--black', 'random',
                              '--output-format', fmt, '--dry-run'])

        # 非 responses: 棋手禁用 json-schema（--dry-run 与 preflight 均报错退出 2，绝不静默降级）
        for spec in ('claude:opus', 'codex:gpt-6-sol', 'agy:gemini-3.8-flash-medium',
                     'openrouter:openai/gpt-5', 'deepseek:deepseek-v4-pro'):
            with self.subTest(spec=spec):
                with contextlib.redirect_stderr(io.StringIO()) as err:
                    rc = cli.main(['play', '--game', 'chess', '--white', spec, '--black', 'random',
                                   '--effort', 'high' if spec.startswith('deepseek:') else 'medium',
                                   '--output-format', 'json-schema', '--dry-run'])
                self.assertEqual(rc, 2)
                self.assertIn('json-schema', err.getvalue())
                with self.assertRaises(chat.ConfigError):
                    chat.preflight({'w': spec, 'b': 'random'},
                                   sides={'w': {'output_format': 'json-schema'}, 'b': {'output_format': 'text'}})

        # responses: + random 全局 json-schema 在 --dry-run 通过
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc = cli.main(['play', '--game', 'chess', '--white', 'responses:gpt-6.3-astra',
                           '--black', 'random', '--output-format', 'json-schema', '--dry-run'])
        self.assertEqual(rc, 0)
        self.assertIn('Example: {"reason": "...", "move": "e2e4"}', out.getvalue())

        # 单侧显式空值 --w / --b output_format= 拒绝（绝不静默降级为 text）
        for argv in (
            ['play', '--game', 'chess', '--white', 'responses:gpt-6.3-astra', '--black', 'random',
             '--output-format', 'json-schema', '--w', 'output_format=', '--dry-run'],
            ['play', '--game', 'chess', '--b', 'output_format=', '--dry-run'],
        ):
            with self.subTest(argv=argv):
                with self.assertRaises(SystemExit):
                    with contextlib.redirect_stdout(io.StringIO()):
                        cli.main(argv)

        # --dry-run 双方 sides 不同时同时打印双方用户提示，且另一方明确标注为同当前局面格式预览
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc = cli.main(['play', '--game', 'chess', '--memory', 'notes', '--output-format', 'text',
                           '--b', 'output_format=json', '--dry-run'])
        self.assertEqual(rc, 0)
        txt = out.getvalue()
        self.assertIn('白方第一步的用户提示', txt)
        self.assertIn('黑方用户提示格式预览（同当前白方局面', txt)
        self.assertIn('write a short note starting with "Note: "', txt)
        self.assertIn('In the "note" field of the JSON object', txt)

    def test_batch_meta_play_cmd_and_validations(self):
        def make_ns(**kw):
            base = dict(game='chess', player='responses:gpt-6.3-astra', opp=['responses:gpt-6.3-astra'],
                        effort='max', memory='session', set=None, opening='random:8', max_plies=200,
                        retries=2, protocol='real', lang=None, output_format=None, timeout=None, on_limit='wait')
            base.update(kw)
            return argparse.Namespace(**base)

        # 默认 text 不写入 output_format，与旧 batch.json 零变动
        m_default = B.batch_meta(make_ns())
        self.assertNotIn('output_format', m_default)
        self.assertEqual(m_default, B.batch_meta(make_ns(output_format='text')))
        # 全局 json / json-schema 写入 output_format；单侧 --set output_format=... 留在 set
        m_global_json = B.batch_meta(make_ns(output_format='json'))
        self.assertEqual(m_global_json['output_format'], 'json')
        m_ab = B.batch_meta(make_ns(output_format='text', set=['output_format=json-schema']))
        self.assertNotIn('output_format', m_ab)
        self.assertEqual(m_ab['set'], ['output_format=json-schema'])
        self.assertNotEqual(m_ab, m_default)
        self.assertNotEqual(m_ab, B.batch_meta(make_ns(output_format='json-schema')))

        with tempfile.TemporaryDirectory(prefix='agi-chess-bmeta-') as tmp:
            B.check_meta(tmp, m_ab)
            with self.assertRaises(SystemExit):
                B.check_meta(tmp, m_default)
            with self.assertRaises(SystemExit):
                B.check_meta(tmp, B.batch_meta(make_ns(output_format='json-schema')))

        # play_cmd 对称换边透传 --output-format 与 --w/--b output_format=...
        a_ab = make_ns(output_format='text', set=['output_format=json-schema'])
        cmd_w = B.play_cmd(a_ab, 'runs/ab/opp-s1-w', 'responses:gpt-6.3-astra', 1, 'w')
        cmd_b = B.play_cmd(a_ab, 'runs/ab/opp-s1-b', 'responses:gpt-6.3-astra', 1, 'b')
        self.assertEqual(cmd_w[cmd_w.index('--output-format') + 1], 'text')
        self.assertIn('output_format=json-schema', cmd_w[cmd_w.index('--w') + 1])
        self.assertNotIn('--b', cmd_w)
        self.assertEqual(cmd_b[cmd_b.index('--output-format') + 1], 'text')
        self.assertIn('output_format=json-schema', cmd_b[cmd_b.index('--b') + 1])
        self.assertNotIn('--w', cmd_b)
        # 拼出的命令能被 cli 完整解析并产出对称的 sides
        seen = {}
        def capture(args):
            args.dry_run = True
            seen[args.tag] = cli.build_cfg(args)[1]['sides']
            return 0
        with mock.patch.object(cli, 'cmd_play', capture):
            self.assertEqual(cli.main(cmd_w[3:]), 0)
            self.assertEqual(cli.main(cmd_b[3:]), 0)
        self.assertEqual((seen['opp-s1-w']['w']['output_format'], seen['opp-s1-w']['b']['output_format']),
                         ('json-schema', 'text'))
        self.assertEqual((seen['opp-s1-b']['w']['output_format'], seen['opp-s1-b']['b']['output_format']),
                         ('text', 'json-schema'))

        # batch run 校验：legacy 拒 output_format，重复 --set output_format=... 拒绝，recite=on 拒 json，非 responses 拒 json-schema
        with tempfile.TemporaryDirectory(prefix='agi-chess-bval-') as tmp:
            with self.assertRaises(SystemExit):
                B.main(['run', '--game', 'chess', '--batch', 'b1', '--out', tmp, '--protocol', 'legacy',
                        '--player', 'random', '--opp', 'random', '--seeds', '1', '--output-format', 'json'])
            for dup_sets in (
                ['--set', 'output_format=text', '--set', 'output_format=json'],
                ['--set', 'output_format=json', '--set', 'output_format=text'],
                ['--set', 'output_format=json', '--set', 'output_format=json'],
            ):
                with self.subTest(dup_sets=dup_sets):
                    with self.assertRaises(SystemExit):
                        B.main(['run', '--game', 'chess', '--batch', 'bdup', '--out', tmp,
                                '--player', 'random', '--opp', 'random', '--seeds', '1'] + dup_sets)
            with self.assertRaises(SystemExit):
                B.main(['run', '--game', 'xiangqi', '--batch', 'b2', '--out', tmp, '--lang', 'zh',
                        '--player', 'random', '--opp', 'random', '--seeds', '1',
                        '--output-format', 'json', '--set', 'recite=on'])
            with contextlib.redirect_stderr(io.StringIO()) as err:
                rc = B.main(['run', '--game', 'chess', '--batch', 'b3', '--out', tmp,
                             '--player', 'claude:opus', '--opp', 'random', '--seeds', '1',
                             '--output-format', 'json-schema'])
            self.assertEqual(rc, 2)
            self.assertIn('json-schema', err.getvalue())
            with contextlib.redirect_stderr(io.StringIO()) as err2:
                rc2 = B.main(['run', '--game', 'chess', '--batch', 'b4', '--out', tmp,
                              '--player', 'codex:gpt-6-sol', '--opp', 'claude:opus', '--seeds', '1',
                              '--output-format', 'text', '--set', 'output_format=json-schema'])
            self.assertEqual(rc2, 2)
            self.assertIn('json-schema', err2.getvalue())


class EndToEndFakeChatJson(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='agi-chess-json-test-')
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.fake = os.path.join(self.tmp, 'fake_llm_chat.py')
        with open(self.fake, 'w', encoding='utf-8') as f:
            f.write(FAKE_CHAT)
        p1 = mock.patch.object(chat, 'SCRIPT', self.fake)
        p2 = mock.patch.dict(os.environ, {'FAKE_CHAT_DIR': self.tmp, 'XDG_STATE_HOME': os.path.join(self.tmp, 'state')})
        p1.start()
        p2.start()
        self.addCleanup(p1.stop)
        self.addCleanup(p2.stop)

    def plan(self, steps):
        calls_p = os.path.join(self.tmp, 'calls.jsonl')
        if os.path.exists(calls_p):
            os.remove(calls_p)
        with open(os.path.join(self.tmp, 'plan.json'), 'w', encoding='utf-8') as f:
            json.dump(steps, f, ensure_ascii=False)

    def calls(self):
        with open(os.path.join(self.tmp, 'calls.jsonl'), encoding='utf-8') as f:
            return [json.loads(x) for x in f]

    def play(self, argv):
        with contextlib.redirect_stdout(io.StringIO()):
            return cli.main(['play', '--out', self.tmp] + argv)

    def recs(self, tag):
        return records.read(os.path.join(self.tmp, tag, 'game.jsonl'))

    def test_heterogeneous_text_vs_json_ab_selfplay_retries_fenced_and_pgn(self):
        # 白方 text，黑方 json：
        # ply 1 (w, text): 合法 e2e4（含理由）
        # ply 2 (b, json): 第1次非 JSON 散文 → invalid_json (noparse+=1)；第2次尾噪 move "e7e5 best" → unreadable (noparse+=0)；
        #                  第3次单层围栏合法 JSON（理由含 {} 和 %）→ fenced=True，合法 e7e5！
        # ply 3 (w, text): 合法 g1f3
        # ply 4 (b, json): 合法纯 JSON b8c6（空理由归一 None）
        self.plan([
            {'text': 'White claims central space.\n\nMove: e2e4'},
            {'text': 'I think e7e5 is best here.'},
            {'text': json.dumps({'reason': 'Black contests center.', 'move': 'e7e5 best'})},
            {'text': '```json\n' + json.dumps({'reason': 'Black meets {e4} with 100% symmetry.', 'move': 'e7e5'}) + '\n```'},
            {'text': 'White develops the knight.\n\nMove: g1f3'},
            {'text': json.dumps({'reason': '   ', 'move': 'b8c6'})},
        ])
        rc = self.play(['--game', 'chess', '--tag', 'ab1', '--white', 'claude:opus', '--black', 'claude:opus',
                        '--output-format', 'text', '--b', 'output_format=json', '--max-plies', '4'])
        self.assertEqual(rc, 0)
        recs = self.recs('ab1')
        atts = [r for r in recs if r['type'] == 'attempt']
        self.assertEqual(len(atts), 6)
        # 白方 text 尝试不含 rationale / fenced
        self.assertNotIn('rationale', atts[0])
        self.assertNotIn('fenced', atts[0])
        # 黑方第 1 次：invalid_json
        self.assertEqual((atts[1]['legal'], atts[1]['move_text'], atts[1]['feedback'], atts[1]['rationale']),
                         (False, None, 'invalid_json', None))
        self.assertIsNotNone(atts[1]['reason'])
        # 黑方第 2 次：合法 JSON 但 move 带尾噪 → unreadable，保留 move_text，attempt.reason 存非法原因，rationale 存棋手理由
        self.assertEqual((atts[2]['legal'], atts[2]['move_text'], atts[2]['move'], atts[2]['feedback'],
                          atts[2]['rationale']),
                         (False, 'e7e5 best', None, 'unreadable', 'Black contests center.'))
        self.assertIn('既不是 UCI', atts[2]['reason'])
        # 黑方第 3 次：围栏 JSON 成功，fenced=True，attempt.reason=None，attempt.rationale 存纯文本理由
        self.assertEqual((atts[3]['legal'], atts[3]['move'], atts[3]['reason'], atts[3]['fenced']),
                         (True, 'e7e5', None, True))
        self.assertEqual(atts[3]['rationale'], 'Black meets {e4} with 100% symmetry.')
        # 黑方第 4 步（ply 4）：空理由归一为 None，无 fenced
        self.assertIsNone(atts[5]['rationale'])
        self.assertNotIn('fenced', atts[5])

        # 重试提示不含 "(none)"
        calls = self.calls()
        self.assertIn('not a valid JSON object', calls[2]['stdin'])
        self.assertNotIn('(none)', calls[2]['stdin'])
        self.assertIn('"e7e5 best"', calls[3]['stdin'])

        # 统计口径：黑方 illegal=2，noparse=1（仅第 1 次 invalid_json 计 noparse）
        end = next(r for r in recs if r['type'] == 'end')
        self.assertEqual((end['summary']['b']['illegal'], end['summary']['b']['noparse']), (2, 1))
        self.assertEqual((end['summary']['w']['illegal'], end['summary']['w']['noparse']), (0, 0))

        # PGN 标签：仅黑方写 BlackOutputFormat "json"，白方不写 WhiteOutputFormat
        pgn_text = Path(self.tmp, 'ab1', 'game.pgn').read_text(encoding='utf-8')
        self.assertNotIn('WhiteOutputFormat', pgn_text)
        self.assertIn('[BlackOutputFormat "json"]', pgn_text)
        g = chess.pgn.read_game(io.StringIO(pgn_text))
        self.assertEqual(g.errors, [])
        self.assertEqual(g.headers['BlackOutputFormat'], 'json')
        nodes = list(g.mainline())
        self.assertEqual([n.san() for n in nodes], ['e4', 'e5', 'Nf3', 'Nc6'])
        self.assertIn('White claims central space.', nodes[0].comment)
        self.assertIn('Black meets ｛e4｝ with 100％ symmetry.', nodes[1].comment)
        self.assertNotIn('"reason"', nodes[1].comment)
        # 空理由不把原始 JSON 塞进评注
        self.assertNotIn('"move"', nodes[3].comment)
        self.assertNotIn('{', nodes[3].comment)

        # 用 viewer/lib/pgn.js 核验无损往返
        node_bin = shutil.which('node')
        if node_bin:
            script = (
                "import { readFileSync } from 'node:fs';"
                "import { parsePgn, moveNote } from './viewer/lib/pgn.js';"
                "import { replay } from './viewer/lib/replay.js';"
                "const [g] = parsePgn(readFileSync(process.argv[1], 'utf8'));"
                "const r = replay(g);"
                "console.log(JSON.stringify({errors: g.errors, tags: g.tags, err: r.error, "
                "moves: r.steps.map(s => s.move), notes: g.moves.map(m => moveNote(m))}));"
            )
            p = subprocess.run([node_bin, '--input-type=module', '-e', script,
                                os.path.join(self.tmp, 'ab1', 'game.pgn')],
                               cwd=str(cli.ROOT), capture_output=True, text=True, check=True)
            parsed_js = json.loads(p.stdout)
            self.assertEqual(parsed_js['errors'], [])
            self.assertIsNone(parsed_js['err'])
            self.assertEqual(parsed_js['tags'].get('BlackOutputFormat'), 'json')
            self.assertNotIn('WhiteOutputFormat', parsed_js['tags'])
            self.assertEqual(parsed_js['moves'], ['e2e4', 'e7e5', 'g1f3', 'b8c6'])
            self.assertEqual(parsed_js['notes'][1]['text'], 'Black meets ｛e4｝ with 100％ symmetry.')
            self.assertEqual(parsed_js['notes'][3]['text'], '')

    def test_xiangqi_zh_json_pgn_tags_and_move_meta_fallback(self):
        self.plan([
            {'text': json.dumps({'reason': '先架中炮控制中路。', 'move': '炮二平五'}, ensure_ascii=False)},
            {'text': json.dumps({'reason': '跳马保护中卒。', 'move': '马８进７'}, ensure_ascii=False)},
        ])
        rc = self.play(['--game', 'xiangqi', '--lang', 'zh', '--tag', 'xq-json',
                        '--red', 'claude:opus', '--black', 'claude:opus',
                        '--output-format', 'json', '--max-plies', '2'])
        self.assertEqual(rc, 0)
        pgn_text = Path(self.tmp, 'xq-json', 'game.pgn').read_text(encoding='utf-8')
        self.assertIn('[RedOutputFormat "json"]', pgn_text)
        self.assertIn('[BlackOutputFormat "json"]', pgn_text)
        self.assertIn('先架中炮控制中路。', pgn_text)
        self.assertIn('跳马保护中卒。', pgn_text)
        # 若手工删除 attempt.rationale，records.move_meta 仍可依据 cfg.sides 的 output_format=json 兜底提取纯文本理由
        recs = self.recs('xq-json')
        for r in recs:
            if r.get('type') == 'attempt':
                r.pop('rationale', None)
        meta = records.move_meta(recs)
        self.assertEqual(meta[1]['why'], '先架中炮控制中路。')
        self.assertEqual(meta[2]['why'], '跳马保护中卒。')

    def test_json_notes_cross_turn_pause_resume_and_pending_invalid_json(self):
        # 第 1 步写便条 "Plan A"；第 2 步 random；暂停；续跑后第 3 步应收到 "Plan A" 且回复空便条 "" 归一为 None
        self.plan([
            {'text': json.dumps({'reason': 'Open center.', 'note': 'Plan A', 'move': 'e2e4'})},
        ])
        tag = 'json-notes'
        self.assertEqual(self.play(['--game', 'chess', '--tag', tag, '--white', 'claude:opus', '--black', 'random',
                                    '--memory', 'notes', '--output-format', 'json', '--seed', '3',
                                    '--max-plies', '4', '--stop-after', '2']), 3)
        self.plan([
            {'text': 'not json at all'},                                      # 故意先 invalid_json 一次
            {'text': json.dumps({'reason': 'Develop.', 'note': '', 'move': 'g1f3'})},
        ])
        with contextlib.redirect_stdout(io.StringIO()):
            rc = cli.main(['resume', os.path.join(self.tmp, tag)])
        self.assertEqual(rc, 0)
        calls = self.calls()
        self.assertIn('Your note from the previous turn:\nPlan A', calls[0]['stdin'])
        self.assertIn('In the "note" field of the JSON object', calls[0]['stdin'])
        self.assertNotIn('Note: ', calls[0]['stdin'])
        self.assertIn('not a valid JSON object', calls[1]['stdin'])
        self.assertNotIn('(none)', calls[1]['stdin'])
        moves = [r for r in self.recs(tag) if r['type'] == 'move' and r['side'] == 'w']
        self.assertEqual([m['note'] for m in moves], ['Plan A', None])

        # pending_ply 含 invalid_json 时暂停续跑：保留重试计数、noparse 与干净重试提示
        self.plan([{'text': 'broken json'}])
        tag2 = 'json-pending'
        with mock.patch.object(runner.claude_cli, '_wait', lambda s: True):
            rc = self.play(['--game', 'chess', '--tag', tag2, '--white', 'claude:opus', '--black', 'random',
                            '--output-format', 'json', '--max-plies', '2'])
        self.assertEqual(rc, 3)
        self.plan([{'text': json.dumps({'reason': 'Push e4.', 'move': 'e2e4'})}])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['resume', os.path.join(self.tmp, tag2)]), 0)
        c = self.calls()
        self.assertIn('2 retries remaining on this turn before forfeit.', c[0]['stdin'])
        self.assertNotIn('(none)', c[0]['stdin'])
        end = next(r for r in self.recs(tag2) if r['type'] == 'end')
        self.assertEqual((end['summary']['w']['illegal'], end['summary']['w']['noparse']), (1, 1))

    def test_agy_recovered_truncated_json_triggers_pause_not_illegal(self):
        rec = {'status': 'ERROR', 'error': 'The stream was interrupted.'}
        self.plan([{'text': '{"reason": "White pushes central pawn", "mo', 'extra_meta': {'recovered': rec}}])
        with mock.patch.object(runner.claude_cli, '_wait') as wait:
            rc = self.play(['--game', 'chess', '--tag', 'agy-cut-json', '--white', 'agy:gemini-4-carbon',
                            '--black', 'random', '--effort', 'high', '--output-format', 'json', '--max-plies', '1'])
        self.assertEqual(rc, 3)
        wait.assert_not_called()
        recs = self.recs('agy-cut-json')
        self.assertFalse(any(r['type'] in ('attempt', 'forfeit', 'move') for r in recs))
        fail = next(r for r in recs if r['type'] == 'call_fail')
        self.assertEqual(fail['outcome'], 'uncertain')
        self.assertEqual(fail['failure_class'], 'transport')
        self.assertEqual(fail['recovered_reply'], '{"reason": "White pushes central pawn", "mo')


class EndToEndResponsesJsonSchema(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='agi-chess-resp-schema-'))
        self.addCleanup(shutil.rmtree, str(self.tmp), ignore_errors=True)
        self.exec_path = self.tmp / 'mock_responses_exec.py'
        self.exec_path.write_text('#!%s\n%s' % (sys.executable, FAKE_RESPONSES_EXEC), encoding='utf-8')
        os.chmod(self.exec_path, os.stat(self.exec_path).st_mode | stat.S_IXUSR)
        self.state_home = self.tmp / 'xdg_state'
        self.state_home.mkdir()
        self.env = dict(
            os.environ,
            LLM_CHAT_RESPONSES_EXECUTABLE=str(self.exec_path),
            XDG_STATE_HOME=str(self.state_home),
        )
        self.env.pop('AGI_CHESS_LLM_CHAT', None)
        self.env.pop('AGICHESS_LLM_CHAT', None)
        self.env.pop('LLMCHESS_LLM_CHAT', None)

    def write_plan(self, steps):
        for p in (self.tmp / 'calls.jsonl', self.tmp / 'call_idx'):
            if p.exists():
                p.unlink()
        (self.tmp / 'plan.json').write_text(json.dumps(steps, ensure_ascii=False), encoding='utf-8')

    def exec_calls(self):
        return [json.loads(l) for l in (self.tmp / 'calls.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]

    def test_text_vs_json_schema_ab_passthrough_resume_and_analyze_table(self):
        # 白方 responses (text)，黑方 responses (json-schema)：
        # ply 1 (w, text): e2e4
        # ply 2 (b, json-schema): 第1次合法 JSON 但 move 带尾噪 → unreadable！第2次合法纯 JSON e7e5
        # 暂停 → resume
        # ply 3 (w, text): g1f3
        # ply 4 (b, json-schema): 续接轮仍显式传 json_schema，返回 b8c6
        self.write_plan([
            {'text': 'White claims the center.\n\nMove: e2e4'},
            {'text': json.dumps({'reason': 'Trailing noise fails strict move parse.', 'move': 'e7e5 best'})},
            {'text': json.dumps({'reason': 'Black responds symmetrically.', 'move': 'e7e5'})},
            {'text': 'White develops the kingside knight.\n\nMove: g1f3'},
            {'text': json.dumps({'reason': 'Black develops the queenside knight.', 'move': 'b8c6'})},
        ])
        with mock.patch.object(chat, 'SCRIPT', str(chat._REPO_SCRIPT)), \
                mock.patch.dict(os.environ, self.env, clear=True):
            with contextlib.redirect_stdout(io.StringIO()):
                rc1 = cli.main(['play', '--out', str(self.tmp), '--game', 'chess', '--tag', 'ab-schema',
                                '--white', 'responses:gpt-6.3-astra', '--black', 'responses:gpt-6.3-astra',
                                '--effort', 'medium', '--output-format', 'text',
                                '--b', 'output_format=json-schema', '--max-plies', '4', '--stop-after', '2'])
            self.assertEqual(rc1, 3)
            with contextlib.redirect_stdout(io.StringIO()):
                rc2 = cli.main(['resume', str(self.tmp / 'ab-schema')])
            self.assertEqual(rc2, 0)

        call_reqs = [c for c in self.exec_calls() if c.get('action') == 'call']
        self.assertEqual(len(call_reqs), 5)
        want_schema = M.json_schema_for({'reason': 'plain', 'memory': 'session'})
        # 白方（第 0、3 次 call）：json_schema 为 None
        self.assertIsNone(call_reqs[0]['json_schema'])
        self.assertIsNone(call_reqs[3]['json_schema'])
        # 黑方（第 1、2、4 次 call，含续接与 resume 后）：每轮均显式传 strict schema
        self.assertEqual(call_reqs[1]['json_schema'], want_schema)
        self.assertEqual(call_reqs[2]['json_schema'], want_schema)
        self.assertEqual(call_reqs[4]['json_schema'], want_schema)
        self.assertTrue(call_reqs[4]['resume'])

        recs = records.read(str(self.tmp / 'ab-schema' / 'game.jsonl'))
        b_atts = [r for r in recs if r['type'] == 'attempt' and r['side'] == 'b']
        self.assertEqual([a['legal'] for a in b_atts], [False, True, True])
        self.assertEqual(b_atts[0]['feedback'], 'unreadable')
        self.assertEqual(b_atts[0]['move_text'], 'e7e5 best')
        self.assertNotIn('fenced', b_atts[0])

        pgn_text = (self.tmp / 'ab-schema' / 'game.pgn').read_text(encoding='utf-8')
        self.assertNotIn('WhiteOutputFormat', pgn_text)
        self.assertIn('[BlackOutputFormat "json-schema"]', pgn_text)
        g = chess.pgn.read_game(io.StringIO(pgn_text))
        self.assertEqual(g.errors, [])
        self.assertEqual(g.headers['BlackOutputFormat'], 'json-schema')
        self.assertIn('Black responds symmetrically.', ' '.join(list(g.mainline())[1].comment.split()))

        # 全局 json-schema 搭配非 responses: 对手（claude:opus）在 batch run 开盘前报错退出 2，绝不静默降级
        with mock.patch.object(chat, 'SCRIPT', str(chat._REPO_SCRIPT)), \
                mock.patch.dict(os.environ, self.env, clear=True), \
                contextlib.redirect_stderr(io.StringIO()) as err_mix:
            rc_mix = B.main(['run', '--game', 'chess', '--batch', 'mix-reject', '--out', str(self.tmp),
                             '--player', 'responses:gpt-6.3-astra', '--opp', 'claude:opus', '--seeds', '1',
                             '--output-format', 'json-schema'])
        self.assertEqual(rc_mix, 2)
        self.assertIn('json-schema', err_mix.getvalue())

        # analyze.table_rows 放开非 claude 棋手并输出 output_format 列
        if not STOCKFISH_MISSING:
            rows = A.table_rows([str(self.tmp / 'ab-schema')], depth=6, log=lambda *a: None)
            self.assertEqual(len(rows), 2)
            by_side = {r['side']: r for r in rows}
            self.assertEqual((by_side['w']['player'], by_side['w']['output_format']),
                             ('responses:gpt-6.3-astra', 'text'))
            self.assertEqual((by_side['b']['player'], by_side['b']['output_format']),
                             ('responses:gpt-6.3-astra', 'json-schema'))
            self.assertEqual((by_side['b']['illegal'], by_side['b']['noparse']), (1, 0))
            md = A.markdown(rows)
            self.assertIn('| output_format |', md)
            self.assertIn('json-schema', md)

    def test_responses_json_schema_fenced_reply_pauses_as_channel_failure(self):
        # json-schema 下若底层返回 markdown 代码围栏，属于通道契约异常：单次即刻 Paused 停盘，
        # 调用仅 1 次，不记 attempt(legal=False)、不扣重试、不判负（illegal=0, noparse=0），call_fail 保留原始回复证据。
        fenced_reply = '```json\n{"reason": "Fenced violates json-schema channel.", "move": "e2e4"}\n```'
        self.write_plan([
            {'text': fenced_reply},
            {'text': fenced_reply},
            {'text': fenced_reply},
        ])
        with mock.patch.object(chat, 'SCRIPT', str(chat._REPO_SCRIPT)), \
                mock.patch.dict(os.environ, self.env, clear=True):
            with contextlib.redirect_stdout(io.StringIO()):
                rc = cli.main(['play', '--out', str(self.tmp), '--game', 'chess', '--tag', 'schema-fenced',
                               '--white', 'responses:gpt-6.3-astra', '--black', 'random',
                               '--effort', 'medium', '--output-format', 'json-schema', '--max-plies', '2'])
        self.assertEqual(rc, 3)
        call_reqs = [c for c in self.exec_calls() if c.get('action') == 'call']
        self.assertEqual(len(call_reqs), 1)
        recs = records.read(str(self.tmp / 'schema-fenced' / 'game.jsonl'))
        self.assertFalse(any(r['type'] in ('attempt', 'move', 'forfeit', 'end') for r in recs))
        fail = next(r for r in recs if r['type'] == 'call_fail')
        self.assertEqual(fail['outcome'], 'uncertain')
        self.assertEqual(fail['failure_class'], 'schema_violation')
        self.assertEqual(fail['channel_error'], 'fenced_json_schema')
        self.assertEqual(fail['reply'], fenced_reply)
        self.assertIs(fail['session_committed'], True)
        self.assertEqual(fail['committed_turn'], 1)
        self.assertEqual(recs[-1]['type'], 'pause')

        ctx = runner.load(C, str(self.tmp / 'schema-fenced'))
        self.assertEqual((ctx['pending']['stat']['illegal'], ctx['pending']['stat']['noparse']), (0, 0))
        self.assertIsNotNone(ctx['uncertain'])

        # 停盘后普通 resume 与 --retry-uncertain 均被拒绝且不再派发新 call
        with mock.patch.object(chat, 'SCRIPT', str(chat._REPO_SCRIPT)), \
                mock.patch.dict(os.environ, self.env, clear=True):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(['resume', str(self.tmp / 'schema-fenced')]), 3)
                self.assertEqual(cli.main(['resume', str(self.tmp / 'schema-fenced'), '--retry-uncertain']), 3)
        self.assertEqual(len([c for c in self.exec_calls() if c.get('action') == 'call']), 1)

    def test_responses_json_schema_prefixed_fenced_reply_pauses_as_channel_failure(self):
        # 带前置说明的围栏（如 Sure:\n```json\n...\n```）在 json-schema 下同样归类为通道契约异常，
        # 覆盖 session / notes / stateless 三种记忆模式：单次即 Paused 停盘、调用仅 1 次、illegal=0/noparse=0、拒 --retry-uncertain。
        for mem in ('session', 'notes', 'stateless'):
            with self.subTest(memory=mem):
                payload = {'reason': 'Fenced after prefix.', 'move': 'e2e4'}
                if mem == 'notes':
                    payload = {'reason': 'Fenced after prefix.', 'note': 'Plan A', 'move': 'e2e4'}
                prefixed_fenced = 'Sure:\n```json\n%s\n```' % json.dumps(payload)
                sc = {'output_format': 'json-schema', 'reason': 'plain', 'memory': mem}
                parsed = M.parse_json_reply(prefixed_fenced, sc)
                self.assertFalse(parsed['ok'])
                self.assertEqual(parsed['channel_error'], 'fenced_json_schema')
                self.assertEqual(parsed['feedback'], 'invalid_json')

                tag = 'schema-prefixed-%s' % mem
                self.write_plan([{'text': prefixed_fenced}] * 3)
                with mock.patch.object(chat, 'SCRIPT', str(chat._REPO_SCRIPT)), \
                        mock.patch.dict(os.environ, self.env, clear=True):
                    with contextlib.redirect_stdout(io.StringIO()):
                        rc = cli.main(['play', '--out', str(self.tmp), '--game', 'chess', '--tag', tag,
                                       '--white', 'responses:gpt-6.3-astra', '--black', 'random',
                                       '--effort', 'medium', '--memory', mem,
                                       '--output-format', 'json-schema', '--max-plies', '2'])
                self.assertEqual(rc, 3)
                call_reqs = [c for c in self.exec_calls() if c.get('action') == 'call']
                self.assertEqual(len(call_reqs), 1)
                recs = records.read(str(self.tmp / tag / 'game.jsonl'))
                self.assertFalse(any(r['type'] in ('attempt', 'move', 'forfeit', 'end') for r in recs))
                fail = next(r for r in recs if r['type'] == 'call_fail')
                self.assertEqual(fail['outcome'], 'uncertain')
                self.assertEqual(fail['failure_class'], 'schema_violation')
                self.assertEqual(fail['channel_error'], 'fenced_json_schema')
                self.assertEqual(fail['reply'], prefixed_fenced)
                self.assertEqual(recs[-1]['type'], 'pause')

                ctx = runner.load(C, str(self.tmp / tag))
                self.assertEqual((ctx['pending']['stat']['illegal'], ctx['pending']['stat']['noparse']), (0, 0))
                self.assertIsNotNone(ctx['uncertain'])

                with mock.patch.object(chat, 'SCRIPT', str(chat._REPO_SCRIPT)), \
                        mock.patch.dict(os.environ, self.env, clear=True):
                    with contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(cli.main(['resume', str(self.tmp / tag)]), 3)
                        self.assertEqual(cli.main(['resume', str(self.tmp / tag), '--retry-uncertain']), 3)
                self.assertEqual(len([c for c in self.exec_calls() if c.get('action') == 'call']), 1)

    def test_responses_json_schema_valid_json_with_backticks_in_reason_succeeds(self):
        # json-schema 下合法 JSON 的 reason 字段内含反引号（含 ```）应先严格解析通过，绝不误判为围栏通道异常。
        reason_text = 'line1\n```note```'
        raw_reply = json.dumps({'reason': reason_text, 'move': 'e2e4'})
        sc = {'output_format': 'json-schema', 'reason': 'plain', 'memory': 'session'}
        for sample in (
            raw_reply,
            json.dumps({'reason': reason_text, 'move': 'e2e4'}, indent=2),
            json.dumps({'reason': '```leading fences```', 'move': 'e2e4'}),
        ):
            parsed = M.parse_json_reply(sample, sc)
            self.assertTrue(parsed['ok'], parsed)
            self.assertIsNone(parsed['channel_error'])
            self.assertEqual(parsed['move_text'], 'e2e4')

        self.write_plan([{'text': raw_reply}])
        with mock.patch.object(chat, 'SCRIPT', str(chat._REPO_SCRIPT)), \
                mock.patch.dict(os.environ, self.env, clear=True):
            with contextlib.redirect_stdout(io.StringIO()):
                rc = cli.main(['play', '--out', str(self.tmp), '--game', 'chess', '--tag', 'schema-backticks',
                               '--white', 'responses:gpt-6.3-astra', '--black', 'random',
                               '--effort', 'medium', '--output-format', 'json-schema', '--max-plies', '1'])
        self.assertEqual(rc, 0)
        recs = records.read(str(self.tmp / 'schema-backticks' / 'game.jsonl'))
        self.assertFalse(any(r['type'] == 'call_fail' for r in recs))
        atts = [r for r in recs if r['type'] == 'attempt']
        self.assertEqual(len(atts), 1)
        self.assertTrue(atts[0]['legal'])
        self.assertEqual(atts[0]['move'], 'e2e4')
        self.assertEqual(atts[0]['rationale'], reason_text)
        end = next(r for r in recs if r['type'] == 'end')
        self.assertEqual((end['summary']['w']['illegal'], end['summary']['w']['noparse']), (0, 0))

    def test_responses_schema_error_pauses_as_channel_failure_not_illegal(self):
        self.write_plan([
            {'error_kind': 'schema_error', 'message': 'server returned invalid structured output payload'},
        ])
        with mock.patch.object(chat, 'SCRIPT', str(chat._REPO_SCRIPT)), \
                mock.patch.dict(os.environ, self.env, clear=True):
            with contextlib.redirect_stdout(io.StringIO()):
                rc = cli.main(['play', '--out', str(self.tmp), '--game', 'chess', '--tag', 'schema-err',
                               '--white', 'responses:gpt-6.3-astra', '--black', 'random',
                               '--effort', 'medium', '--output-format', 'json-schema', '--max-plies', '2'])
        self.assertEqual(rc, 3)
        recs = records.read(str(self.tmp / 'schema-err' / 'game.jsonl'))
        self.assertFalse(any(r['type'] in ('attempt', 'move', 'forfeit', 'end') for r in recs))
        fail = next(r for r in recs if r['type'] == 'call_fail')
        self.assertEqual(fail['outcome'], 'uncertain')
        self.assertEqual(fail['error_meta']['kind'], 'schema_error')
        self.assertEqual(recs[-1]['type'], 'pause')


if __name__ == '__main__':
    unittest.main()
