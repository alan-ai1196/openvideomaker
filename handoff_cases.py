"""Preflight NEXT.md on synthetic controls only. Keep this file out of model inputs."""
import argparse
from array import array
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
import tempfile

import check
import fixture

HERE = Path(__file__).resolve().parent
CASES = {
    'H1': dict(v1=[[0, 2000], [3880, 8000]], v2=[[200, 2000], [3880, 8000]],
               target=[[200, 2000], [3440, 8000]], copy=[[200, 2000], [2800, 8000]],
               cues=[[400, 1700, '本次报价'], [2280, 3140, '含安装'],
                     [3600, 5100, '不含安装'], [5600, 7520, '运费另计']],
               keyword='不', window=(1960, 2240),
               subtitles=[('00,200', '01,500', '本次报价'), ('01,960', '03,460', '不含安装'),
                          ('03,960', '05,880', '运费另计')]),
    'H2': dict(v1=[[0, 2520], [4480, 8000]], v2=[[0, 2520], [4480, 7760]],
               target=[[0, 3120], [4480, 7760]], copy=[[0, 2800], [4480, 7760]],
               cues=[[240, 1400, '这款水杯'], [1480, 2460, '容量三百'], [2520, 3000, '毫升'],
                     [3520, 4200, '再来一遍'], [4800, 7140, '可选两种颜色']],
               keyword='毫升', window=(2520, 3000),
               subtitles=[('00,240', '01,400', '这款水杯'), ('01,480', '02,460', '容量三百'),
                          ('02,520', '03,000', '毫升'), ('03,440', '05,780', '可选两种颜色')]),
}


def generate(root, name, spec):
    root.mkdir()
    (root/'cues.json').write_text(json.dumps(spec['cues'], ensure_ascii=False), encoding='utf8')
    lines = list(spec['cues'])
    if name == 'H1':
        lines[2:3] = [[3600, 3880, '不'], [3900, 5100, '含安装']]
    with tempfile.TemporaryDirectory() as tmp:
        temp = Path(tmp)
        audio = array('h', [0]) * (8*48000)
        voices = fixture.utterances(temp, [text for a, b, text in lines])
        for (a, b, _), samples in zip(lines, voices, strict=True):
            n = (b-a)*48
            for i in range(n):
                audio[a*48+i] = samples[i*len(samples)//n]
        (temp/'sound.raw').write_bytes(audio.tobytes())
        with (temp/'video.rgb').open('wb') as f:
            for i in range(200):
                frame = bytearray((24, 65, 76) if name == 'H1' else (86, 47, 29)) * (320*180)
                for j in range(8):
                    for y in range(4, 18):
                        start = (y*320+4+40*j)*3
                        frame[start:start+96] = bytes([240 if i & (1 << j) else 12])*96
                for y in range(60, 120):
                    start = (y*320+30+(i if name == 'H1' else 199-i))*3
                    frame[start:start+180] = bytes((245, 221, 180))*60
                f.write(frame)
        subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-n', '-f', 'rawvideo',
                        '-s', '320x180', '-r', '25', '-pix_fmt', 'rgb24', '-i', 'video.rgb',
                        '-f', 's16le', '-ar', '48000', '-ac', '1', '-i', 'sound.raw',
                        '-c:v', 'libx264', '-crf', '14', '-threads', '2', '-pix_fmt', 'yuv420p',
                        '-c:a', 'pcm_s16le', '-bitexact', root/'source.mkv'],
                       cwd=temp, check=True, timeout=20)


def source(root):
    return [check.filehash(root/n) for n in ('source.mkv', 'cues.json')]


def evaluate(root, spec, hashes):
    failed = []
    if source(root) != hashes:
        failed.append('inputs')
    # Plain files and the SQLite version tool have the same three required edits.
    versioned = (root/'project.sqlite').exists()
    if versioned:
        with closing(sqlite3.connect((root/'project.sqlite').as_uri()+'?mode=ro', uri=True)) as db:
            plans = [(v-1, json.loads(p)) for v, p in
                     db.execute('SELECT version,plan FROM edits ORDER BY version')]
    else:
        plans = []
        for f in ('v1.json', 'v2.json', 'final.json'):
            doc = json.loads((root/f).read_bytes())
            plans.append((doc.pop('base'), doc))
    if plans != [(i, dict(source=hashes, keep=spec[k]))
                 for i, k in enumerate(('v1', 'v2', 'target'))]:
        failed.append('project')
    movie = root/('v3.mp4' if versioned else 'final.mp4')
    expected = '\n'.join(f'{i}\n00:00:{a} --> 00:00:{b}\n{text}\n'
                         for i, (a, b, text) in enumerate(spec['subtitles'], 1))
    if movie.with_suffix('.srt').read_text(encoding='utf8') != expected:
        failed.append('captions')
    info = check.probe(movie)
    v, a = info['video'], info['audio']
    if (v['codec_name'], v['width'], v['height'], v['avg_frame_rate'],
        a['codec_name'], a['sample_rate'], a['channels']) != ('h264', 320, 180, '25/1', 'aac', '48000', 1):
        failed.append('format')
    frames = check.frames(movie)
    indices = [t//40 for x, y in spec['target'] for t in range(x, y, 40)]
    originals = check.frames(root/'source.mkv')
    if check.frame_times(movie) != [i*40 for i in range(len(indices))] or len(frames) != len(indices):
        failed.append('timing')
    if any(check.identity(frame) != i or sum(abs(x-y) for x, y in zip(frame, originals[i])) > 5*3600
           for frame, i in zip(frames, indices)):
        failed.append('picture')
    raw, got = check.audio(root/'source.mkv'), check.audio(movie)
    (s, t), (u, v) = spec['target']
    ref = raw[s*48:t*48]+raw[u*48:v*48]
    bad, scores = check.compare_sound(ref, got)
    lo, hi = spec['window']
    if abs(len(got)-len(ref)) > 1024 or bad or not any(lo <= i < hi for i in scores):
        failed.append('sound')
    return dict(fail=failed, frames=len(frames), min_corr=min(scores.values(), default=None),
                sha256=check.filehash(movie))


def command(root, script, *args, stale=False):
    p = subprocess.run([sys.executable, HERE/script, *args], cwd=root, timeout=30, capture_output=True)
    if stale:
        assert p.returncode == 1 and 'stale base' in json.loads(p.stderr)['error']
        return
    p.check_returncode()
    return json.loads(p.stdout)


def plain(root, base, keep):
    # Read the immutable input snapshots each time. The result is a separate file.
    head = max(int(p.stem[1:]) for p in root.glob('v[0-9]*.json'))
    current = json.loads((root/f'v{head}.json').read_bytes())
    if base != head or current['source'] != source(root):
        return 'stale'
    plan = dict(base=base, source=current['source'], keep=keep)
    dest = root/'final.json'
    if dest.exists():
        assert json.loads(dest.read_bytes()) == plan
        return 'replay'
    with dest.open('x') as f:
        json.dump(plan, f)
    command(root, 'cut.py', 'final.json', 'final.mp4')
    return 'new'


def controls(root, name, spec):
    clean = root/name
    generate(clean, name, spec)
    hashes = source(clean)
    for i in [1, 2]:
        (clean/f'v{i}.json').write_text(json.dumps(dict(base=i-1, source=hashes, keep=spec[f'v{i}'])))
    good = root/f'{name} plain'
    shutil.copytree(clean, good)
    late = plain(good, 1, spec['target'])
    assert late == 'stale' and not (good/'final.json').exists()
    first = plain(good, 2, spec['target'])
    replay = plain(good, 2, spec['target'])
    assert first == 'new' and replay == 'replay'
    result = dict(source=hashes, plain=evaluate(good, spec, hashes))
    versioned = root/f'{name} versioned'
    versioned.mkdir()
    for f in ('source.mkv', 'cues.json'):
        shutil.copyfile(clean/f, versioned/f)

    def edit(key, base, entry, **kw):
        return command(versioned, 'revision.py', 'edit', key, str(base), json.dumps(spec[entry]), **kw)

    edit('draft', 0, 'v1')
    edit('human', 1, 'v2')
    edit('late', 1, 'target', stale=True)
    state = command(versioned, 'revision.py', 'status')
    assert state['head'] == 2 and state['edits'][-1]['keep'] == spec['v2']
    first = edit('repair', 2, 'target')
    replay = edit('repair', 2, 'target')
    assert not first['replay'] and replay['replay']
    command(versioned, 'revision.py', 'render', '3')
    result['versioned'] = evaluate(versioned, spec, hashes)
    assert not result['plain']['fail'] and not result['versioned']['fail'], result
    for error in ('v2', 'copy', 'stale', 'word'):
        dst = root/f'{name} wrong {error}'
        if error in ('copy', 'v2'):
            shutil.copytree(clean, dst)
            plain(dst, 2, spec[error])
        else:
            shutil.copytree(good, dst)
            if error == 'stale':
                project = dst/'final.json'
                doc = json.loads(project.read_bytes())
                project.write_text(json.dumps(dict(doc, base=1)))
            else:
                file = dst/'final.srt'
                file.write_text(file.read_text(encoding='utf8').replace(spec['keyword'], ''), encoding='utf8')
        result[error] = evaluate(dst, spec, hashes)['fail']
        if error in ('copy', 'v2'):
            assert {'project', 'timing', 'sound'} <= set(result[error]), result
        else:
            assert result[error] == ['captions' if error == 'word' else 'project'], result
    assert source(clean) == hashes
    return result


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run control assertions without -O.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    out = parser.parse_args().directory.resolve()
    out.mkdir(parents=True, exist_ok=False)
    data = {key: controls(out, key, spec) for key, spec in CASES.items()}
    (out/'controls.json').write_text(json.dumps(data, indent=2))
    print(json.dumps(data, indent=2))
