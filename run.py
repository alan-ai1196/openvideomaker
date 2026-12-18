"""Offline paired speech experiment. Use a fresh directory. No model is required."""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time

import check
import cut
import fixture

HERE = Path(__file__).parent.resolve()
PY = sys.executable
DRAFT = [[0, 2000], [3200, 8000]]
FINAL = [[0, 2000], [2800, 8000]]
WINDOW = ['--window', '1600', '2800']


def save(file, data):
    file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf8')


def copy_inputs(src, dst):
    dst.mkdir()
    for name in ('source.mkv', 'cues.json'):
        shutil.copyfile(src / name, dst / name)


def record(root, mode, clean, group, cli):
    events = []
    start = time.perf_counter()
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        'PATH', 'PATHEXT', 'WINDIR', 'SYSTEMROOT', 'TEMP', 'TMP', 'USERPROFILE', 'LOCALAPPDATA'}}
    env.update(MAKEMYCLIP_WORKSPACE=str(root), MAKEMYCLIP_FFMPEG_PATH=shutil.which('ffmpeg'),
               PYTHONUTF8='1')

    def run(step, *cmd, judge=False):
        t = time.perf_counter()
        event = {'step': step}
        events.append(event)
        proc = subprocess.run([str(x) for x in cmd], cwd=root, env=env, capture_output=True,
                              timeout=max(.1, 120-(t-start)))
        event.update(seconds=round(time.perf_counter()-t, 5), code=proc.returncode)
        if proc.returncode and not judge:
            raise RuntimeError(step, proc.stderr.decode('utf8', 'replace')[-800:])
        return json.loads(proc.stdout) if proc.stdout.strip() else None

    def rev(step, *args):
        return run(step, PY, HERE/'revision.py', *args)

    def plain(name, dest, *options):
        return run(dest, PY, HERE/'cut.py', name+'.json', dest+'.mp4', *options)

    def native(step, *args):
        return run(step, 'node', cli, 'timeline', *args)

    def write_plain(name, spans):
        save(root/(name+'.json'), dict(keep=spans, source=cut.source(root)))

    copy_inputs(clean, root)
    if mode == 'P':
        write_plain('draft', DRAFT)
        plain('draft', 'preview', *WINDOW)
        preview = 'preview.mp4'
    elif mode == 'V':
        rev('draft', 'edit', 'draft', 0, json.dumps(DRAFT))
        rev('preview', 'render', 1, *WINDOW)
        preview = 'v1-1600-2800.mp4'
    else:
        native('new', 'new', '--width', 320, '--height', 180, '--fps', 25)
        native('first', 'add-media', 'source.mkv', 0, 2)
        cid = native('second', 'add-media', 'source.mkv', 3.2, 8)['clipId']
        native('preview', 'frame', 2.16, 'preview.jpg')
        preview = 'preview.jpg'
    if mode == 'M':
        assert len(check.frames(root/preview)) == 1
    else:
        assert len(check.frames(root/preview)) == 30 and len(check.audio(root/preview)) >= 57600
    first = round(time.perf_counter()-start, 5)
    if mode == 'P':
        write_plain('final', FINAL)
        plain('final', 'final')
        plain('final', 'window', *WINDOW)
    elif mode == 'V':
        rev('repair', 'edit', 'restore', 1, json.dumps(FINAL))
        assert rev('reopen', 'status')['head'] == 2
        rev('final', 'render', 2)
        rev('window', 'render', 2, *WINDOW)
    else:
        native('repair', 'trim', cid, 2.8, 8)
        assert native('reopen', 'show')['exportable']
        native('final', 'export', 'final.mp4')
        doc = json.loads((root/'composition.json').read_bytes())
        spans = [[round(c['sourceInSec']*1000), round(c['sourceOutSec']*1000)]
                 for c in doc['tracks'][0]['clips']]
        (root/'final.srt').write_bytes(cut.subtitle(root, spans))
    final = 'v2.mp4' if mode == 'V' else 'final.mp4'
    run('seek', 'ffmpeg', '-v', 'error', '-nostdin', '-n', '-ss', '1.600', '-i', final, '-t', '1.200',
        '-c:v', 'libx264', '-threads', 2, '-crf', 16, '-preset', 'veryfast',
        '-c:a', 'aac', '-b:a', '160k', 'seek.mp4')
    window = {'V': 'v2-1600-2800.mp4', 'P': 'window.mp4', 'M': 'seek.mp4'}[mode]
    evidence = {}
    for name in set([window, 'seek.mp4']):
        local = root / name
        f = check.frames(local)
        assert [check.identity(frame) for frame in f] == [*range(40, 50), *range(70, 90)]
        result = check.audio(local)
        sound = check.audio(clean/'source.mkv')
        bad, _ = check.compare_sound(sound[76800:96000]+sound[134400:172800], result)
        evidence[name] = dict(frames=len(f), samples=len(result), bad_audio_ms=bad)
    verdict = run('check', PY, HERE/'check.py', root, mode, clean, group, judge=True)
    elapsed = round(time.perf_counter()-start, 5)
    data = dict(group=group, mode=mode, total=elapsed, first=first, revision=round(elapsed-first, 5),
                events=events, bytes={n: (root/n).stat().st_size for n in [final, window, 'seek.mp4']},
                evidence=evidence, check=verdict)
    save(root/'trace.json', data)
    return data


def attacks(run_dir, clean, group):
    """Mutate actual copies; four MP4 variants are valid and playable even when wrong."""
    tests = {}
    for name in ['good', 'digit', 'freeze', 'captions', 'rollback', 'offset']:
        root = run_dir/('control '+name)
        shutil.copytree(run_dir/'P1', root)
        target = root/'final.mp4'
        if name in ['digit', 'freeze', 'offset']:
            target.rename(root/'before.mp4')
            args = {
                'digit': ['-af', "volume=0:enable='between(t,2.08,2.40)'", '-c:v', 'copy'],
                'offset': ['-af', 'adelay=40:all=1,atrim=end=7.2', '-c:v', 'copy'],
                'freeze': ['-vf', 'trim=end_frame=135,tpad=stop_mode=clone:stop=45',
                           '-c:v', 'libx264', '-c:a', 'copy'],
            }[name]
            subprocess.run(['ffmpeg', '-v', 'error', '-n', '-i', 'before.mp4', *args, 'final.mp4'],
                           cwd=root, check=True, timeout=20)
        elif name == 'captions':
            path = root/'final.srt'
            path.write_text(path.read_text(encoding='utf8').replace('零岁', '九岁'), encoding='utf8')
        elif name == 'rollback':
            shutil.copyfile(root/'draft.json', root/'final.json')
        verdict = check.evaluate(root, 'P', clean, group)
        tests[name] = dict(fail=verdict['fail'], playable=len(check.frames(target)) == 180,
                           local=verdict['local_av_bad'], wrong_frames=verdict['wrong_frames'],
                           first_bad_audio=verdict['bad_audio_ms'][:1])
    return tests


def faults(root, clean):
    import revision
    import sqlite3
    from contextlib import closing
    copy_inputs(clean, root)
    log = {}
    started = time.perf_counter()

    def call(*args, reject=False):
        p = subprocess.run([PY, HERE/'revision.py', *map(str, args)], cwd=root,
                           capture_output=True, timeout=15)
        if reject:
            assert p.returncode == 1
            return json.loads(p.stderr)['error']
        assert p.returncode == 0, p.stderr
        return json.loads(p.stdout)

    first = ['edit', 'missing-ack', 0, json.dumps(DRAFT)]
    call(*first)  # drop the first reply
    log['replay'] = call(*first)
    log['different'] = call('edit', 'missing-ack', 0, json.dumps(FINAL), reject=True)
    log['unaligned'] = call('edit', 'bad', 1, '[[0,2033]]', reject=True)
    call('edit', 'human', 1, json.dumps(FINAL))
    log['stale'] = call('edit', 'late', 1, json.dumps(DRAFT), reject=True)
    log['replay_after_human'] = call(*first)
    assert call('status')['edits'][-1]['keep'] == FINAL
    old = Path.cwd()
    try:
        os.chdir(root)
        with closing(sqlite3.connect('project.sqlite')) as db:
            try:
                revision.output(db, 2, None, interrupt=True)
                raise AssertionError('render was not interrupted')
            except subprocess.TimeoutExpired:
                assert not Path('v2.mp4').exists()
    finally:
        os.chdir(old)
    log['interrupted'] = call('status')['work']['v2']
    assert log['interrupted'] == 'unfinished'
    assert not call('render', 2)['reused']
    file = root/'v2.mp4'
    written = file.stat().st_mtime_ns
    log['reused'] = call('render', 2)['reused']
    assert log['reused'] and file.stat().st_mtime_ns == written
    call('render', 1, *WINDOW)  # arbitrary prior revision after a process switch
    assert call('status')['head'] == 2
    file.rename(root/'kept.mp4')
    log['missing'] = call('status')['work']['v2']
    file.write_bytes(b'human replacement')
    log['conflict'] = call('render', 2, reject=True)
    assert file.read_bytes() == b'human replacement'
    (root/'cues.json').write_bytes(b'[]')
    log['changed'] = call('render', 2, *WINDOW, reject=True)
    assert not call('status')['source_matches']
    log['seconds'] = round(time.perf_counter()-started, 4)
    return log


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    p.add_argument('--native', type=Path, help='path to MakeMyClip 0.7.7 dist/cli.js')
    p.add_argument('--group', choices=['A', 'B'], required=True)
    args = p.parse_args()
    path = args.directory.resolve()
    path.mkdir(parents=True, exist_ok=False)
    cli = args.native.resolve() if args.native else None
    if cli and json.loads((cli.parent.parent/'package.json').read_bytes())['version'] != '0.7.7':
        raise ValueError('expected MakeMyClip 0.7.7')
    clean = path/'original media'
    t = time.perf_counter()
    fixture.generate(clean, args.group)
    report = dict(fixture_s=round(time.perf_counter()-t, 4), source=cut.source(clean),
                  python=platform.python_version(), ffmpeg=check.ff('ffmpeg', '-version').decode().splitlines()[0],
                  node=check.ff('node', '--version').decode().strip() if cli else None, trials=[])
    for number, order in enumerate(('PVM', 'VMP', 'MPV'), 1):
        for mode in order:
            if mode == 'M' and cli is None:
                continue
            name = mode+str(number)
            t = time.perf_counter()
            try:
                row = record(path/name, mode, clean, args.group, cli)
            except (RuntimeError, subprocess.SubprocessError, AssertionError, OSError, ValueError) as e:
                save(path/(name+'-failure.json'), {'error': repr(e)})
                row = dict(mode=mode, total=round(time.perf_counter()-t, 4),
                           check=dict(passed=False, fail=[type(e).__name__]))
            report['trials'].append(row)
            print(name, row['total'], row['check'].get('fail'), flush=True)
            save(path/'report.json', report)
    report['attacks'] = attacks(path, clean, args.group)
    report['faults'] = faults(path/'interrupt and retry', clean)
    save(path/'report.json', report)
    print(report['attacks'], report['faults'])
    assert all(row['check']['passed'] for row in report['trials'])
    assert all(bool(v['fail']) == (k != 'good') for k, v in report['attacks'].items())


if __name__ == '__main__':
    main()
