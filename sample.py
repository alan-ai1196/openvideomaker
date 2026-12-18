"""Make a small, self-authored product shoot and deterministic replacement takes.
Offline Windows fixture only. IDs refer to local files, never to provider endpoints.
"""
from array import array
from pathlib import Path
import json
import math
import os
import subprocess
import tempfile
import wave

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from cut import digest
from fixture import utterances

RATE = 48000
W, H = 640, 360
COLORS = {'first': ('#172a31', '#496665', '#91b5ad'), 'last': ('#263f40', '#163335', '#59837a'),
          'source': ('#768185', '#aab7b7', '#dfe4df'), 'A': ('#99afb2', '#d5dad1', '#527984'),
          'B': ('#f5e6cc', '#ebc493', '#b3734b'), 'C': ('#bbb1ca', '#ece2ec', '#8771a0')}


def rgb(value):
    return bytes.fromhex(value[1:])


def blend(first, last, f):
    return tuple(round(a*(1-f)+b*f) for a, b in zip(first, last))


def artwork(root, kind):
    top, bottom, accent = COLORS[kind]
    bg = Image.new('RGB', (W, H))
    draw = ImageDraw.Draw(bg)
    for y in range(H):
        draw.line((0, y, W, y), blend(rgb(top), rgb(bottom), y/H))
    if kind != 'source':
        cx = 165 if kind in ('A', 'C') else 463
        draw.ellipse((cx-146, 17, cx+146, 309), fill=accent)
        for n in range(0, 46, 5):
            draw.arc((cx-154-n, 9-n, cx+154+n, 317+n), 190, 348, fill=accent, width=1)
    draw.rectangle((0, 270, W, H), fill=bottom)
    shadow = Image.new('RGBA', bg.size)
    ImageDraw.Draw(shadow).ellipse((193, 250, 462, 294), fill=(0, 0, 0, 100))
    bg.paste(shadow, (0, 0), shadow.filter(ImageFilter.GaussianBlur(13)).getchannel('A'))
    # Opaque foreground layer. Keep the exact matte to verify even the edges.
    speaker = Image.new('RGB', bg.size)
    mask = Image.new('L', bg.size)
    ImageDraw.Draw(mask).rounded_rectangle((239, 60, 401, 278), 40, fill=255)
    d = ImageDraw.Draw(speaker)
    for x in range(239, 402):
        light = 0.25 + .75 * math.sin(((x-239)/162)**.7 * math.pi)**.6
        d.line((x, 60, x, 278), blend((17, 36, 38), (85, 133, 121), light))
    d.rounded_rectangle((243, 60, 397, 103), 21, fill='#7c9e91')
    d.rounded_rectangle((247, 64, 393, 98), 17, fill='#557569')
    for x in (290, 320, 350):
        d.line((x-5, 81, x+5, 81), fill='#b8d4c9', width=2)
    d.line((350, 76, 350, 86), fill='#b8d4c9', width=2)
    d.ellipse((318, 79, 322, 83), fill='white')
    for j in range(24):
        for x in range(245 + 3*(j%2), 398, 6):
            y = 112 + j*5
            d.ellipse((x, y, x+2, y+3), fill='#1a3c37')
    d.rounded_rectangle((289, 240, 351, 260), 8, fill='#1c4540')
    font = ImageFont.truetype(str(Path(os.environ['WINDIR'])/'Fonts'/'arialbd.ttf'), 10)
    d.text((320, 250), 'N O V A', anchor='mm', font=font, fill='#dfefe4')
    if kind == 'source':
        mask.save(root/'product.png')
    bg.paste(speaker, (0, 0), mask)
    if kind in ('first', 'last'):
        if kind == 'first':
            bg = bg.crop((120, 43, 520, 268)).resize(bg.size, Image.Resampling.LANCZOS)
        else:
            bg = bg.crop((100, 0, 590, 360)).resize((490, 360))
            frame = Image.new('RGB', (640, 360), '#1a3433')
            frame.paste(bg, (0, 0))
            bg = frame
            ImageDraw.Draw(bg).text((530, 160), 'Nova Mini', anchor='mm', fill='white',
                                    font=font.font_variant(size=29))
    bg.save(root/f'{kind}.png')
    return bg


def write_wave(path, samples):
    with wave.open(str(path), 'wb') as w:
        w.setparams((1, 2, RATE, 0, 'NONE', ''))
        w.writeframes(samples.tobytes())


def read_wave(path):
    with wave.open(str(path)) as w:
        return array('h', w.readframes(w.getnframes()))


def tracks(root):
    lines = ['轻装出发', 'Nova Mini，续航十二小时。', 'Nova Mini，续航十八小时。', '让音乐一直相伴。']
    total = RATE*15
    with tempfile.TemporaryDirectory() as td:
        spoken = list(utterances(Path(td), lines))
    for index, tag in ((1, 'original'), (2, 'revised')):
        samples = array('h', [0]) * total
        for start, phrase in zip([1, 6, 11], [spoken[0], spoken[index], spoken[-1]]):
            if len(phrase) > 3*RATE:
                raise ValueError('voice exceeds its slot, adjust pace or pause explicitly')
            at = start*RATE + (3*RATE-len(phrase))//2
            samples[at:at+len(phrase)] = array('h', [int(x*.65) for x in phrase])
        write_wave(root/(tag+'.wav'), samples)
    def tone(f, t):
        return math.sin(math.tau*f*t)

    air = array('h', (int(150*tone(73, n/RATE)+100*tone(113, n/RATE)) for n in range(total)))
    notes = (220, 329.63, 440, 493.88, 392, 329.63, 293.66, 246.94)
    music = array('h')
    for i in range(total):
        t = (i % 24000)/RATE
        f = notes[(i//24000) % len(notes)]
        music.append(int((1700*tone(f, t)+520*tone(2*f, t))*math.exp(-9*t)
                         + 2100*tone(95, t)*math.exp(-45*t)))
    write_wave(root/'room.wav', air)
    write_wave(root/'music.wav', music)
    for name in ('original', 'revised'):
        voice = read_wave(root/(name+'.wav'))
        write_wave(root/(name+'-mix.wav'), array('h', (v+a+m for v, a, m in zip(voice, air, music))))
    return lines


def ff(root, *args):
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-nostdin', '-n', *map(str, args)],
                   cwd=root, check=True, timeout=40)


def prepare(root):
    root.mkdir(parents=True, exist_ok=False)
    lines = tracks(root)
    # Pre-bake the six reusable video inputs. The meter moves on a half-second beat.
    for name in COLORS:
        base = artwork(root, name)
        with tempfile.TemporaryDirectory(dir=root) as temp:
            raw = Path(temp)/'frames.rgb'
            with raw.open('wb') as stream:
                for i in range(125):
                    f = base.copy()
                    d = ImageDraw.Draw(f)
                    for j in range(31):
                        h = 2+int(13*abs(math.sin(i*math.pi/12.5))*math.sin(j*.61+i*.1)**2)
                        d.line((215+j*7, 320-h, 215+j*7, 320+h), fill='white', width=3)
                    stream.write(f.tobytes())
            ff(root, '-f', 'rawvideo', '-s', '640x360', '-pix_fmt', 'rgb24', '-r', 25,
               '-i', raw.resolve(), '-pix_fmt', 'bgr0', '-c:v', 'ffv1', '-threads', 3, '-bitexact', name+'.mkv')
    contents = {p.name: digest(p) for p in sorted(root.iterdir()) if p.is_file()}
    (root/'media.json').write_text(json.dumps(dict(lines=lines, hashes=contents), ensure_ascii=False),
                                  encoding='utf8')


def compose(root, folder, bg, cut, voice):
    """The plain-file comparison and the UI both use this one FFmpeg recipe."""
    if bg not in ('source', 'A', 'B', 'C') or voice not in ('original', 'revised'):
        raise ValueError('unknown take')
    if type(cut) is not int or not 125 <= cut <= 150:
        raise ValueError('cut must be frame 125..150 inside shot 2')
    prefix = cut - 125
    parts = [('first', 0, 125)]
    if prefix:
        parts.append(('source', 0, prefix))
    parts.extend([(bg, prefix, 125), ('last', 0, 125)])
    args, graph = [], []
    for i, (stem, a, b) in enumerate(parts):
        args.extend(['-threads', 2, '-i', stem+'.mkv'])
        graph.append(f'[{i}:v]trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS[v{i}]')
    n = len(parts)
    graph.append(''.join(f'[v{i}]' for i in range(n)) + f'concat=n={n}:v=1:a=0[v]')
    folder.mkdir()
    master = (folder/'master.mkv').resolve()
    ff(root, *args, '-i', voice+'-mix.wav', '-filter_complex', ';'.join(graph), '-map', '[v]',
       '-map', f'{n}:a', '-c:v', 'ffv1', '-threads', 3, '-c:a', 'pcm_s16le', master)
    ff(root, '-i', master, '-pix_fmt', 'yuv420p', '-c:v', 'libx264', '-preset', 'veryfast',
       '-crf', 14, '-threads', 3, '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart',
       (folder/'review.mp4').resolve())

if __name__ == '__main__':
    import argparse

    p = argparse.ArgumentParser(description='FFmpeg render from an ordinary handoff file')
    p.add_argument('project', type=Path)
    p.add_argument('sheet', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    sheet = json.loads(args.sheet.read_bytes())
    if set(sheet) != {'bg', 'cut', 'voice'}:
        p.error('expected bg, cut and voice')
    compose(args.project.resolve(), args.output.resolve(), **sheet)
