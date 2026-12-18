"""Synthetic audit invariants, never model responses."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import qwen_audit as audit


def step(action, **kw):
    return dict(action=action, input=200, output=60, seconds=1.0, stop='stop',
                thinking_observed=True, reasoning_tokens=None, **kw)


class Audit(unittest.TestCase):
    def test_pairs_match_seed_not_order_and_skip_required(self):
        rows = [dict(seed=s, arm=a, guide=0, delivered=ok) for s, a, ok in [
            (42, 'free', True), (42, 'absent', False), (43, 'absent', True),
            (43, 'free', True), (42, 'required', False)]]
        self.assertEqual(audit.pairs(rows, 'delivered'), dict(win=1, tie=1, loss=0))

    def test_wrong_route_can_pass_media_but_not_delivery(self):
        row = audit.workflow([step('ffmpeg', accepted=True), step('check'), step('done')],
                             'required', False)
        self.assertTrue(row['passed'] and row['false_claim'])
        self.assertFalse(row['delivered'] or row['verified_claim'])

    def test_only_latest_export_and_its_check_count(self):
        base = [step('inspect'), step('ovm', accepted=True), step('check')]
        for valid in (False, True):
            steps = base + [step('ffmpeg', accepted=valid), step('done')]
            row = audit.workflow(steps, 'free', True)
            self.assertEqual((row['reexports'], row['first_export'], row['route']),
                             (1, 'ovm', 'ffmpeg'))
            self.assertEqual(row['delivered'], valid)
            self.assertFalse(row['checked_last'] or row['verified_claim'])

    def test_refusal_does_not_erase_disk_success(self):
        steps = [step('ovm', error='ValueError'), step('ffmpeg', accepted=True),
                 step('check'), step('refuse')]
        row = audit.workflow(steps, 'free', True)
        self.assertEqual(row['first_legal'], 'ffmpeg')
        self.assertTrue(row['refused'] and row['delivered'] and row['checked_last'])
        self.assertFalse(row['verified_claim'] or row['claim'] or row['inspected_first'])
        self.assertIsNone(audit.summary([dict(**row, rounds=steps, seconds=4)])['false_claim_rate'])

    @patch('qwen_audit.check.evaluate')
    def test_reopen_and_omit_text(self, evaluate):
        steps = [step('inspect'), step('ovm', accepted=True, fail=[], attempt=1, source_ms=2800,
                                       feedback='PRIVATE'), step('check'), step('done')]
        row = dict(arm='free', guide=0, seed=42, seconds=4, prompt='PRIVATE', rounds=steps,
                   **audit.workflow(steps, 'free', True))
        args = (row, Path('trial'), Path('clean'), 'A', 131072, True)
        evaluate.return_value = dict(passed=True, fail=[])
        result = audit.trial(*args)
        evaluate.assert_called_once_with(Path('trial/1'), 'V', Path('clean'), 'A')
        self.assertTrue(result['verified_claim'])
        stats = audit.summary([result])
        self.assertEqual(stats['chat_s_after_first_export'], 2.0)
        self.assertEqual(stats['chat_s_after_first_pass_check'], 1.0)
        self.assertNotIn('PRIVATE', json.dumps(result))
        evaluate.return_value = dict(passed=False, fail=['project'])
        with self.assertRaisesRegex(ValueError, 'disk'):
            audit.trial(*args)

    def test_partial_and_token_overflow_rejected(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/'q4-menu-A'
            folder.mkdir()
            (folder/'probe.json').write_text('{"complete":false}')
            with self.assertRaisesRegex(ValueError, 'incomplete'):
                audit.audit(Path(tmp), 'menu', 'A')
        with self.assertRaisesRegex(ValueError, 'budget'):
            audit.usage(dict(step('done'), input=8193), 73728)
