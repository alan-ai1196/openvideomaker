"""Independent 15 s oracle. No import of project, UI, sample or renderer code."""
from array import array
from contextlib import closing
from hashlib import sha256
import json
import math
from pathlib import Path
import sqlite3
import subprocess
import sys
import wave

from PIL import Image, ImageChops, ImageStat


def require(ok, what):
    if not ok:
        raise ValueError(what)


def pixels(path):
    args = ['ffmpeg', '-loglevel', 'error', '-xerror', '-threads', '2', '-i', str(path),
            '-map', '0:v:0', '-fps_mode', 'passthrough', '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-']
    with subprocess.Popen(args, stdout=subprocess.PIPE) as child:
        size = 640*360*3
        try:
            while frame := child.stdout.read(size):
                require(len(frame) == size, 'partial frame')
                yield Image.frombytes('RGB', (640, 360), frame)
            require(child.wait(timeout=15) == 0, 'decoder error')
        finally:
            if child.poll() is None:
                child.kill()


def samples(path):
    return array('h', subprocess.check_output(['ffmpeg', '-v', 'error', '-xerror', '-i', str(path),
                                               '-map', '0:a:0', '-f', 's16le', '-'], timeout=15))


def wav(path):
    with wave.open(str(path)) as w:
        require((w.getnchannels(), w.getframerate(), w.getsampwidth()) == (1, 48000, 2), 'stem format')
        return array('h', w.readframes(w.getnframes()))


def reference(root):
    for index, name in enumerate(('first', 'source', 'last')):
        for i, original in enumerate(pixels(root/(name+'.mkv'))):
            yield index*125+i, original


def verify(root, folder, *, compressed_only=False):
    meta = json.loads(subprocess.check_output(
        ['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', folder/'review.mp4'], timeout=8))
    v, a = meta['streams']
    require((v['codec_name'], v['avg_frame_rate'], int(v['nb_frames']), float(v['duration']),
             a['codec_name'], a['sample_rate'], float(a['start_time'])) ==
            ('h264', '25/1', 375, 15, 'aac', '48000', 0), 'container')
    mask = Image.open(root/'product.png').convert('L')
    require(mask.getbbox() == (239, 60, 402, 279), 'product mask')
    candidate = list(pixels(root/'B.mkv'))
    require(len(candidate) == 125, 'shot B')
    worst = 0
    changed = 0
    master_frames = [None]*375 if compressed_only else pixels(folder/'master.mkv')
    for n, ((position, src), master, mp4) in enumerate(zip(
            reference(root), master_frames, pixels(folder/'review.mp4'), strict=True)):
        require(n == position, 'source identity')
        want = candidate[n-125] if 130 <= n < 250 else src
        if not compressed_only:
            require(not ImageChops.difference(master, want).getbbox(), f'unexpected master frame {n}')
        if 125 <= n < 250:
            diff = ImageChops.difference(mp4.convert('L'), src.convert('L'))
            require(ImageStat.Stat(diff, mask).mean[0] <= 5, f'compressed product {n}')
            if not compressed_only:
                exact = ImageChops.difference(master, src)
                require(not ImageChops.multiply(exact, mask.convert('RGB')).getbbox(), f'product changed {n}')
            changed += int(ImageStat.Stat(diff).mean[0] > 5)
        err = ImageStat.Stat(ImageChops.difference(mp4.convert('L'), want.convert('L'))).mean[0]
        worst = max(err, worst)
        require(err <= 5, f'compressed frame {n}')
    require(n == 374 and changed == 120, 'cut frame or shot length')
    old, new = [wav(root/(name+'.wav')) for name in ('original', 'revised')]
    room, music = wav(root/'room.wav'), wav(root/'music.wav')
    require(len(old) == len(new) == len(room) == len(music) == 720000, 'track duration')
    require(old[:288000] == new[:288000] and old[432000:] == new[432000:], 'voice outside slot')
    require(old[288000:432000] != new[288000:432000], 'voice not replaced')
    master_pcm = (array('h', (v+a+m for v, a, m in zip(new, room, music))) if compressed_only
                  else samples(folder/'master.mkv'))
    released = samples(folder/'review.mp4')
    require(len(master_pcm) == 720000 and 720000 <= len(released) <= 721024, 'samples')
    # Removing the approved line and room sound must recover the music at every sample.
    recovered = array('h', (s-v-r for s, v, r in zip(master_pcm, new, room, strict=True)))
    require(recovered == music, 'protected mix')
    beats = [max(range(x, x+2400), key=lambda j: abs(recovered[j])) for x in range(0, 720000, 24000)]
    scores = []
    for i in range(0, 720000, 48000):
        x, y = master_pcm[i:i+48000], released[i:i+48000]
        score = sum(a*b for a, b in zip(x, y)) / math.sqrt(sum(a*a for a in x)*sum(b*b for b in y))
        require(score >= .98, f'audio {i}')
        scores.append(score)
    return dict(frames=n+1, replaced_frames=changed, protected_frames=n+1-changed,
                product_checks=125, max_luma_mae=round(worst, 5), min_mixed_corr=round(min(scores), 6),
                protected_audio_samples=None if compressed_only else 576000,
                beat_count=None if compressed_only else len(beats), exact_mix=None if compressed_only else True,
                mp4=sha256((folder/'review.mp4').read_bytes()).hexdigest())


def reopen(root):
    uri = (root/'relay.sqlite').resolve().as_uri()+'?mode=ro'
    with closing(sqlite3.connect(uri, uri=True)) as db:
        state = json.loads(db.execute('SELECT data FROM state').fetchone()[0])
    require([state[k] for k in ('bg', 'cut', 'voice')] == ['B', 130, 'revised'], 'wrong project')
    manifest = json.loads((root/'media.json').read_bytes())
    for name, h in manifest['hashes'].items():
        require(Path(name).name == name and sha256((root/name).read_bytes()).hexdigest() == h, 'asset')
    require(manifest['lines'][2] == 'Nova Mini，续航十八小时。', 'script')
    require([d['after'] for d in state['decisions']][-3:] ==
            [{'voice': 'revised'}, {'voice': 'original'}, {'voice': 'revised'}], 'rollback history')
    require(state['jobs']['words']['base'] == 2 and state['jobs']['words']['actor'] == 'script', 'handoff')
    delivery = json.loads((root/f"delivery-{state['version']}.json").read_bytes())
    require(delivery['folder'] == 'B-130-revised', 'wrong delivery')
    data = verify(root, root/delivery['folder'])
    require(data['mp4'] == delivery['sha256'], 'delivery digest')
    return data


if __name__ == '__main__':
    root = Path(sys.argv[1]).resolve()
    print(json.dumps(reopen(root) if len(sys.argv) == 2 else verify(root, Path(sys.argv[2]))))
