"""Plain, editable Python + FFmpeg baseline. All intervals are half-open, in ms."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def source(root):
    # Intentionally narrow contract for the fixture, not a generic file importer.
    for name in ('source.mkv', 'cues.json'):
        file = root / name
        if file.is_symlink() or not file.is_file():
            raise ValueError('missing or linked input: ' + name)
    return [digest(root / name) for name in ('source.mkv', 'cues.json')]


def validate(ranges):
    if (type(ranges) is not list or not 1 <= len(ranges) <= 50
            or not all(type(pair) is list and len(pair) == 2
                       and all(type(x) is int and x % 40 == 0 for x in pair)
                       and 0 <= pair[0] < pair[1] <= 8000 for pair in ranges)):
        raise ValueError('supply 1..50 [start_ms,end_ms) pairs within 0..8000, step 40')
    return ranges


def segments(ranges, window=None):
    length = sum(b - a for a, b in validate(ranges))
    x, y = window or (0, length)
    if not 0 <= x < y <= length or x % 40 or y % 40:
        raise ValueError(f'output window must lie within 0..{length} ms, step 40')
    start = 0
    for a, b in ranges:
        left, right = max(x, start), min(y, start + b - a)
        if left < right:
            yield a + left - start, a + right - start, left - x
        start += b - a


def stamp(ms):
    return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'


def subtitle(root, ranges, window=None):
    cues = json.loads((root / 'cues.json').read_text(encoding='utf8'))
    lines = []
    for a, b, t in segments(ranges, window):
        for x, y, text in cues:
            if type(x) is not int or type(y) is not int or type(text) is not str or '\n' in text:
                raise ValueError('invalid cue')
            if x < b and a < y:
                lo, hi = t + max(a, x) - a, t + min(b, y) - a
                lines.append(f'{len(lines)+1}\n{stamp(lo)} --> {stamp(hi)}\n{text}\n')
    return '\n'.join(lines).encode('utf8')


def render(root, ranges, dest, window=None, *, interrupt=False):
    spans = list(segments(ranges, window))
    filters, inputs = [], []
    for i, (a, b, _) in enumerate(spans):
        filters.extend([
            f'[0:v]trim=start={a/1000:.3f}:end={b/1000:.3f},setpts=PTS-STARTPTS,fps=25[v{i}]',
            f'[0:a]atrim=start_sample={48*a}:end_sample={48*b},asetpts=PTS-STARTPTS[a{i}]',
        ])
        inputs.append(f'[v{i}][a{i}]')
    filters.append(''.join(inputs) + f'concat=n={len(spans)}:v=1:a=1[v][a]')
    args = ['ffmpeg', '-v', 'error', '-nostdin', '-n', '-threads', '2']
    if interrupt:
        args.append('-re')
    args += ['-i', str(root / 'source.mkv'), '-filter_complex', ';'.join(filters),
             '-map', '[v]', '-map', '[a]', '-c:v', 'libx264', '-threads', '2',
             '-crf', '16', '-preset', 'veryfast', '-pix_fmt', 'yuv420p',
             '-c:a', 'aac', '-b:a', '160k', '-ar', '48000', '-movflags', '+faststart', str(dest)]
    subprocess.run(args, check=True, timeout=0.75 if interrupt else 40)
    return spans


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('project', type=Path, help='JSON file next to source.mkv and cues.json')
    p.add_argument('output', type=Path)
    p.add_argument('--window', nargs=2, type=int, metavar=('IN_MS', 'OUT_MS'))
    args = p.parse_args()
    root = args.project.parent
    plan = json.loads(args.project.read_text(encoding='utf8'))
    if plan['source'] != source(root):
        raise ValueError('source changed, review and rebind before rendering')
    if args.output.suffix != '.mp4':
        raise ValueError('use a fresh .mp4 path')
    captions = subtitle(root, plan['keep'], args.window)
    srt = args.output.with_suffix('.srt')
    if srt.exists() or srt.is_symlink():
        raise FileExistsError(srt)
    spans = render(root, plan['keep'], args.output, args.window)
    with srt.open('xb') as f:
        f.write(captions)
    print(json.dumps({'rendered': str(args.output), 'spans_ms': spans, 'verified': False}))


if __name__ == '__main__':
    main()
