"""No inference. Check preservation of stopped runs and correct trial denominators."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import handoff_audit as audit
import handoff_eval as ev


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.tail = self.base/'continuation'
        self.tail.mkdir()
        self.order = [list(s) for s in ev.schedule()]
        self.assertEqual(len(set(ev.schedule())), 42)
        rows = [dict(case=n, arm=a, seed=s, passed=True, verified=True) for n,a,s in self.order]
        index = next(i for i,r in enumerate(rows) if r['arm']=='index')
        rows[index].update(missing='test', passed=False, verified=False)
        self.prefix = dict(complete=False, protocol=ev.text_hash(ev.FROZEN.read_text(encoding='utf8')),
                           code='test', runtime={}, setup_s=1, elapsed_s=9,
                           order=self.order, trials=rows[:index+1])
        ev.write(self.base/'batch.json', self.prefix)
        self.rest = dict(self.prefix, complete=True, offset=index+1, order=self.order[index+1:],
                         trials=rows[index+1:], previous=ev.local.sha256(self.base/'batch.json'))
        ev.write(self.tail/'batch.json', self.rest)

    def test_no_silent_replacement(self):
        report, tagged = audit.segments(self.base, self.tail)
        self.assertFalse(report['all_available'])
        self.assertEqual(len(tagged), 42)
        rows = [r for _,r in tagged]
        for r in rows:
            r['seconds'] = 1
        result = audit.paired(rows, 'index', 'optional')
        self.assertEqual(result['passed'], [0,5,1])
        self.assertEqual(result['observed_passed'], [0,5,0])

    def test_refuse_partial_or_wrong_tail(self):
        with self.assertRaises(ValueError):
            audit.segments(self.base, None)
        for change in (dict(order=[]), dict(complete=False), dict(previous='x'), dict(offset=0),
                       dict(trials=self.rest['trials'][1:]), dict(trials=self.rest['trials'][::-1])):
            ev.write(self.tail/'batch.json', dict(self.rest, **change))
            with self.assertRaises(ValueError):
                audit.segments(self.base, self.tail)

    def test_detect_changed_prefix(self):
        ev.write(self.base/'batch.json', dict(self.prefix, elapsed_s=50))
        with self.assertRaises(ValueError):
            audit.segments(self.base, self.tail)

    def test_protected_boundary(self):
        for c in audit.cases.CASES.values():
            self.assertFalse(audit.collateral(c['target'], c))
            self.assertFalse(audit.collateral(c['v2'], c))
            self.assertTrue(audit.collateral(c['v1'], c))
