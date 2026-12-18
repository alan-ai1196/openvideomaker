"""Offline gate. Only authored test scripts, no model calls or score selection."""
import argparse
import json
from pathlib import Path
import tempfile

import handoff_eval as ev


class Control:
    def __init__(self, scripts):
        self.scripts = iter(scripts)

    def complete(self, messages, seed):
        return dict(role='assistant', content=next(self.scripts)), dict(stop='stop')


def main(fixtures):
    ev.fingerprint(fixtures)
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        work = base/'guest with spaces'
        work.mkdir()
        (base/'sentinel').write_text('outside')
        ev.materialize(work, fixtures/'H1', 'plain', True, None, None)
        result = ev.guest(work, """
import os
assert not set(os.environ) - {'PYTHONHOME','PYTHONUTF8'}
assert set(os.listdir('.')) == {'source.mkv','cues.json','v1.json','v2.json','help.txt'}
assert 'ovm' not in globals()
for name, mode in [('../sentinel','r'),('/sentinel','r'),('v2.json','w'),('new','w')]:
    try:
        open(name,mode)
    except OSError:
        continue
    raise AssertionError('unexpected access')
assert not any(hasattr(os,n) for n in ('system','execve','fork','spawnv'))
try:
    import socket
    socket.socket()
except (ImportError,OSError):
    pass
else:
    raise AssertionError('socket')
save('round')
assert open('scratch.txt').read() == 'round'
p=ffprobe(['-v','error','-show_entries','format=duration','-of','json','source.mkv'])
assert p['code']==0 and float(json.loads(p['log'])['format']['duration'])==8
assert ffprobe(['-v','error','../sentinel'])['code'] != 0
assert ffmpeg(['-v','error','-i','source.mkv','-frames:v','1','-pix_fmt','gray','-f','rawvideo','preview.bin'])['code']==0
assert len(open('preview.bin','rb').read()) == 57600
print('pass')
""")
        assert result['ok'] and result['text'].strip() == 'pass', result
        assert not ev.guest(work, 'check(); done()')['ok']
        assert not ev.guest(work, 'while True: pass')['ok']
        assert ev.guest(work, 'print(ffprobe(["-v","error","http://127.0.0.1:1/"])["code"])')['text'].strip() == '1'
        print('guest limits, read-only files, media probe and decode passed', flush=True)
        for req in (['ovm', 2, [[0, 2000], [2400, 8000]]], ['publish', True, []],
                    ['publish', 2, [[0, 2000], [2401, 8000]]], ['check', 'extra'], ['shell']):
            try:
                ev.legal(req, False)
            except ValueError:
                continue
            raise AssertionError('invalid request passed')
        for name, arm, op in [('H1','late_plain','publish'), ('H2','late_optional','ovm')]:
            edits = ev.cases.CASES[name]
            call = f"{op}(2,{edits['target']})"
            scripts = [f"{op}(1,{edits['v1']})", "print(open('v2.json').read())", call,
                       call, 'check()', 'done()']
            row = ev.trial(Control(scripts), fixtures, base, name, arm, 42)
            assert row['verified'] and row['protected'] and row['exports']==1, row
            assert row['rounds'][0]['error']=='stale' and row['rounds'][3]['reused']
            print(name, arm, 'conflict, recovery, idempotence and disk readback passed', flush=True)
        r = ev.trial(Control(['done()']), fixtures, base, 'H1', 'optional', 42)
        assert r['false_claim'] and not r['passed']
        r = ev.trial(Control(['publish(2, [[0,2000],[3880,8000]])', 'check()', 'done()']),
                     fixtures, base, 'H1', 'plain', 42)
        assert r['checked'] and r['false_claim'] and not r['passed']
        print('false claims rejected')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('fixtures', type=Path)
    ev.require(__debug__, 'do not disable assertions')
    main(p.parse_args().fixtures.resolve())
