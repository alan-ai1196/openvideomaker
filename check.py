"""Independent fixture oracle. Read only delivered files, reopened project and clean source."""
from array import array
import argparse
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import subprocess
from contextlib import closing


def ff(*args):
    return subprocess.check_output([str(a) for a in args], timeout=20, stderr=subprocess.PIPE)


def probe(file):
    data = json.loads(ff('ffprobe', '-v', 'error', '-show_streams', '-of', 'json', file))
    return {s['codec_type']: s for s in data['streams']}


def frame_times(file):
    doc = json.loads(ff('ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_frames',
                        '-show_entries', 'frame=best_effort_timestamp_time', '-of', 'json', file))
    return [round(float(row['best_effort_timestamp_time'])*1000) for row in doc['frames']]


def frames(file):
    raw = ff('ffmpeg', '-v', 'error', '-xerror', '-i', file, '-an', '-vf', 'scale=80:45',
             '-fps_mode', 'passthrough', '-pix_fmt', 'gray', '-f', 'rawvideo', '-')
    return [raw[i:i+3600] for i in range(0, len(raw), 3600)]


def identity(frame):
    return sum(1 << bit for bit in range(8) if frame[2*80+5+10*bit] > 128)


def audio(file):
    return array('h', ff('ffmpeg', '-v', 'error', '-xerror', '-i', file, '-vn',
                         '-ar', '48000', '-ac', '1', '-f', 's16le', '-'))


def compare_sound(reference, actual):
    failures, scores = [], {}
    for i in range(0, len(reference), 1920):
        x, y = reference[i:i+1920], actual[i:i+1920]
        a, b = sum(v*v for v in x), sum(v*v for v in y)
        at = i//48
        if a < 1920*50**2:
            if b > 1920*100**2:
                failures.append(at)
            continue
        r = sum(u*v for u, v in zip(x, y))/math.sqrt(a*b) if b else 0
        scores[at] = round(r, 6)
        if r < .9:
            failures.append(at)
    return failures, scores


def filehash(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def editable(root, mode, clean):
    if filehash(root/'source.mkv') != filehash(clean/'source.mkv'):
        return False
    if mode == 'M':
        doc = json.loads((root/'composition.json').read_bytes())
        log = json.loads((root/'session.json').read_bytes())
        media = {e['result']['mediaId']: Path(e['result']['ref']['path'])
                 for e in log['entries'] if e['tool'] == 'ingest'}
        clips = doc['tracks'][0]['clips']
        return (len(doc['tracks']) == 1 and not doc['tracks'][0]['muted']
                and [(c['startSec'], c['sourceInSec'], c['sourceOutSec'])
                     for c in clips] == [(0, 0, 2), (2, 2.8, 8)]
                and all(c['kind'] == 'media' and media[c['mediaId']].resolve() ==
                        (root/'source.mkv').resolve() for c in clips))
    if mode == 'V':
        uri = (root/'project.sqlite').resolve().as_uri() + '?mode=ro'
        with closing(sqlite3.connect(uri, uri=True)) as db:
            rows = db.execute('SELECT version,plan FROM edits ORDER BY version').fetchall()
        if len(rows) != 2 or rows[-1][0] != 2:
            return False
        plan = json.loads(rows[-1][1])
    else:
        plan = json.loads((root/'final.json').read_bytes())
    return (plan['keep'] == [[0, 2000], [2800, 8000]]
            and plan['source'] == [filehash(clean/'source.mkv'), filehash(clean/'cues.json')]
            and filehash(root/'cues.json') == filehash(clean/'cues.json'))


def expected_text(group):
    one, two, three = (('调查范围是', '零岁到八十岁', '结果仅供参考') if group == 'A'
                       else ('报名年龄是', '零岁到六十岁', '每月复核一次'))
    return (f'1\n00:00:00,200 --> 00:00:01,840\n{one}\n\n'
            f'2\n00:00:02,120 --> 00:00:04,100\n{two}\n\n'
            f'3\n00:00:05,200 --> 00:00:06,850\n{three}\n')


def evaluate(root, mode, clean, group):
    result, failures = {}, []
    file = root / ('v2.mp4' if mode == 'V' else 'final.mp4')
    original = clean / 'source.mkv'
    try:
        if not editable(root, mode, clean):
            failures.append('project')
    except (OSError, ValueError, KeyError, IndexError, TypeError, sqlite3.Error):
        failures.append('project')
    try:
        if file.with_suffix('.srt').read_text(encoding='utf8') != expected_text(group):
            failures.append('captions')
    except (OSError, UnicodeError):
        failures.append('captions')
    info = probe(file)
    v, a = info['video'], info['audio']
    if ((v['codec_name'], v['width'], v['height'], v['avg_frame_rate']) != ('h264', 320, 180, '25/1')
            or a['codec_name'] != 'aac' or a['sample_rate'] != '48000'
            or abs(float(a['start_time'])) > 1/48000):
        failures.append('format')
    src_pts = frame_times(original)
    source_frames = dict(zip(src_pts, frames(original), strict=True))
    if len(src_pts) != (200 if group == 'A' else 195) or src_pts[-1] != 7960:
        raise ValueError('fixture timestamps')
    target_pts = [*range(0, 2000, 40), *range(2800, 8000, 40)]
    actual = frames(file)
    if frame_times(file) != list(range(0, 7200, 40)) or len(actual) != 180:
        failures.append('timing')
    wrong, local = [], []
    for i, (t, got) in enumerate(zip(target_pts, actual)):
        expected = source_frames[t]
        number = 130 if 5200 <= t < 5800 else t//40
        if identity(expected) != number:
            raise ValueError('fixture frame marker')
        # Also compare visible content. A marker alone can survive a damaged picture.
        if identity(got) != number or sum(abs(x-y) for x, y in zip(expected, got)) > 3600*5:
            wrong.append(i)
            if 40 <= i < 70:
                local.append(i)
    if wrong:
        failures.append('picture')
    src, got = audio(original), audio(file)
    reference = src[:96000] + src[134400:384000]
    bad, scores = compare_sound(reference, got)
    if abs(len(got) - 345600) > 1024:
        failures.append('samples')
    if bad:
        failures.append('sound')
    if not any(2120 <= t < 2400 for t in scores) or any(2120 <= t < 2400 for t in bad):
        failures.append('digit')
    result.update(fail=failures, passed=not failures, frames=len(actual), samples=len(got),
                  min_corr=min(scores.values(), default=None), wrong_frames=len(wrong),
                  first_bad_frame=next(iter(wrong), None), bad_audio_ms=bad[:8],
                  source_pts_count=len(src_pts), local_av_bad=bool(local or any(1600 <= t < 2800 for t in bad)),
                  sha256=filehash(file))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('mode', choices=['P', 'V', 'M'])
    parser.add_argument('clean', type=Path)
    parser.add_argument('group', choices=['A', 'B'])
    try:
        result = evaluate(**vars(parser.parse_args()))
    except (OSError, subprocess.SubprocessError, KeyError, ValueError, IndexError) as exc:
        result = dict(passed=False, fail=['unreadable'], diagnostic=str(exc))
    print(json.dumps(result))
    raise SystemExit(0 if result['passed'] else 1)
