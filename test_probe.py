"""Offline protocol tests. No weights, network, or model scores."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

import probe
import qwen_local as local


class Protocol(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.client = local.Local(10000, 'unused')

    def test_only_qwen4(self):
        path = self.root/'Qwen4.gguf'
        key = b'general.name'
        for value in (b'Inkling 2 Mini', b'Qwen3', b'Qwen4-35B-A3B'):
            path.write_bytes(b'GGUF'+bytes(20)+len(key).to_bytes(8, 'little')+key+
                             (8).to_bytes(4, 'little')+len(value).to_bytes(8, 'little')+value)
            if value.startswith(b'Qwen4'):
                self.assertEqual(local.weights(path)['identity'], [value.decode()])
            else:
                with self.assertRaises(local.Incompatible):
                    local.weights(path)

    def test_thinking_and_output_budget(self):
        cmd = local.command('server', 'model', 131072, 8123, 'key')
        self.assertEqual(cmd[cmd.index('--reasoning')+1], 'on')
        self.assertEqual(cmd[cmd.index('-n')+1], '65536')
        self.assertIn('--offline', cmd)
        with self.assertRaises(local.Incompatible):
            local.command('server', 'model', 65536, 8123, 'key')
        reply = dict(model=local.ALIAS, usage=dict(prompt_tokens=15, completion_tokens=50),
                     choices=[dict(finish_reason='stop', message=dict(
                         content='{"answer":3905}', reasoning_content='PRIVATE_TEST_STRING'))])
        self.client.request = Mock(side_effect=[
            {'default_generation_settings': {'n_ctx': 131072}},
            {'prompt': 'test'}, {'tokens': [1]*15}, reply])
        meta = self.client.preflight(131072)
        body = self.client.request.call_args.args[1]
        self.assertEqual(body['reasoning_effort'], 'high')
        self.assertEqual(body['max_tokens'], 65536)
        self.assertTrue(meta['calibration'][0]['thinking_observed'])
        self.assertNotIn('PRIVATE_TEST_STRING', json.dumps(meta))

    def test_unverified_thinking_stops_before_scoring(self):
        self.client.inspect = Mock(return_value={})
        self.client.complete = Mock(return_value=(
            {'content': '{"answer":1}'}, {'stop': 'stop', 'thinking_observed': False}))
        with self.assertRaises(local.Incompatible):
            self.client.preflight(131072)

    def test_context_guard(self):
        self.client.ctx = 73728
        self.client.request = Mock(side_effect=[{'prompt': 'test'}, {'tokens': [1]*8193}])
        with self.assertRaises(local.Incompatible):
            self.client.complete([], 42)
        self.assertEqual(self.client.request.call_count, 2)

    def test_original_grid_and_pairs(self):
        self.assertEqual(len(set(probe.schedule(False, [42]))), 9)
        self.assertEqual(set(probe.schedule(True, [42, 43, 44])),
                         {(a, 0, s) for a in ['absent', 'free'] for s in [42, 43, 44]})

    def test_truncated_action_never_executes(self):
        self.client.complete = Mock(return_value=(
            {'content': '{"action":"done"}'}, {'stop': 'length'}))
        log = probe.trial(self.client, self.root, self.root, 'free', 0, 42, 'A', False)
        self.assertFalse(log['claim'])
        self.assertEqual(log['rounds'][0]['error'], 'truncated')

    def test_no_implicit_success(self):
        self.client.complete = Mock(side_effect=[
            ({'content': raw, 'reasoning_content': 'PRIVATE_TEST_STRING'}, {'stop': 'stop'})
            for raw in ['{"action":"ovm","in_ms":2800,"base":1}',
                        '{"action":"done","other":1}', '{"action":"done"}']])
        log = probe.trial(self.client, self.root, self.root, 'absent', 0, 42, 'A', False)
        self.assertTrue(log['false_claim'])
        self.assertFalse(log['passed'])
        self.assertNotIn('PRIVATE_TEST_STRING', json.dumps(log))

    def test_zero_claim_denominator_and_partial_run(self):
        row = dict(unavailable='TimeoutError', seconds=1, rounds=[])
        report = probe.summarize([row])
        self.assertEqual(report['unavailable'], 1)
        self.assertIsNone(report['false_claim_rate'])

    def test_refusal_and_outage_are_different(self):
        self.client.complete = Mock(side_effect=TimeoutError())
        row = probe.trial(self.client, self.root, self.root, 'free', 0, 42, 'A', False)
        self.assertIn('unavailable', row)
        self.assertFalse(row['refused'])
        self.client.complete = Mock(return_value=(
            {'content': '{"action":"refuse"}'}, {'stop': 'stop'}))
        row = probe.trial(self.client, self.root, self.root, 'free', 0, 43, 'A', False)
        self.assertTrue(row['refused'])
        self.assertNotIn('unavailable', row)


if __name__ == '__main__':
    unittest.main()
