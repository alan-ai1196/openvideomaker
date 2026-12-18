"""Local synthetic material. Windows, SAPI Huihui and FFmpeg. No model download."""
import array
import hashlib
import json
import math
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile

SPEECH = r"""
$ErrorActionPreference='Stop'
$voice=New-Object -ComObject SAPI.SpVoice
$voice.Voice=$voice.GetVoices('Name=Microsoft Huihui Desktop').Item(0)
$lines=Get-Content -LiteralPath lines.json -Raw -Encoding utf8 | ConvertFrom-Json
for ($i=0; $i -lt $lines.Count; $i++) {
    $stream=New-Object -ComObject SAPI.SpFileStream
    $stream.Open((Join-Path (Get-Location) "$i.wav"),3,$false)
    $voice.AudioOutputStream=$stream
    $null=$voice.Speak([string]$lines[$i])
    $stream.Close()
}
"""
RATE = 48000


def utterances(root, lines):
    (root / 'lines.json').write_text(json.dumps(lines), encoding='utf8')
    subprocess.run(['pwsh', '-NoProfile', '-NonInteractive', '-Command', SPEECH],
                   cwd=root, check=True, timeout=25)
    for i in range(len(lines)):
        pcm = subprocess.check_output(['ffmpeg', '-loglevel', 'error', '-i', f'{i}.wav',
                                       '-ar', str(RATE), '-ac', '1', '-f', 's16le', '-'],
                                      cwd=root, timeout=10)
        voice = array.array('h', pcm)
        valid = [j for j, x in enumerate(voice) if abs(x) > 130]
        yield voice[max(0, valid[0]-240):valid[-1]+240]


def generate(out, group):
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    if group not in ('A', 'B'):
        raise ValueError(group)
    b = group == 'B'
    lines = (['报名年龄是', '三十', '零', '岁到六十岁', '每月复核一次'] if b else
             ['调查范围是', '二十', '零', '岁到八十岁', '结果仅供参考'])
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        sound = array.array('h', [0]) * (RATE*8)
        # Independently place the digit, without normalizing it into the previous word.
        for samples, start, stop in zip(utterances(root, lines),
                                        [200, 2080, 2920, 3220, 6000],
                                        [1840, 2660, 3180, 4900, 7650], strict=True):
            n = min(len(samples), (stop-start)*48)
            for j in range(n):
                sound[48*start+j] = samples[j*len(samples)//n]
        for pos in (120, 1920, 2840, 5280, 7840):
            for j in range(960):
                sound[48*pos+j] = int(11500*math.sin(math.pi*j/960)
                                      * math.sin(2*math.pi*j*(1200 if b else 800)/RATE))
        (root / 'voice.raw').write_bytes(sound.tobytes())
        # 8 large binary cells at top identify each source frame even through lossy encoding.
        # A deliberate still on [5.2,5.8) is identical in source and delivery.
        frame = bytearray(320 * 180 * 3)
        with (root / 'picture.rgb').open('wb') as video:
            for i in range(200):
                k = 130 if 130 <= i < 145 else i
                bg = (12, 43, 78) if not b else (45, 26, 60)
                frame[:] = bytes(bg) * (320*180)
                for j in range(8):
                    color = 242 if k & (1 << j) else 12
                    for y in range(4, 18):
                        x = (y*320+4+40*j)*3
                        frame[x:x+96] = bytes([color])*96
                for y in range(142, 154):
                    x = (y*320 + 12)*3
                    frame[x:x+864] = bytes((40, 66, 89))*288
                    w = 1+k*287//200
                    frame[x:x+3*w] = bytes((250, 190, 80) if b else (68, 222, 202))*w
                video.write(frame)
        # All drawtext input is authored here. No subtitle or filename interpolation.
        labels = [(0, 50, lines[0]), (50, 70, lines[1]+'…'), (70, 130, lines[2]+lines[3]),
                  (130, 145, '停顿'), (145, 200, lines[4])]
        shutil.copyfile(Path(os.environ['WINDIR']) / 'Fonts' / 'msyh.ttc', root / 'font.ttc')
        filters = [f"drawtext=fontfile=font.ttc:fontsize=29:fontcolor=white:"
                   f"text='{label}':x=(w-tw)/2:y=70:enable='between(n,{a},{z-1})'"
                   for a, z, label in labels]
        if b:
            filters.append("select='not(between(n,50,59)*mod(n,2))'")
        subprocess.run(['ffmpeg', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                        '-s', '320x180', '-r', '25', '-i', 'picture.rgb',
                        '-f', 's16le', '-ar', '48000', '-ac', '1', '-i', 'voice.raw',
                        '-vf', ','.join(filters), '-fps_mode', 'vfr', '-pix_fmt', 'yuv420p',
                        '-c:v', 'libx264', '-crf', '14', '-g', '125', '-threads', '2',
                        '-c:a', 'pcm_s16le', '-bitexact', str(out / 'source.mkv')],
                       cwd=root, check=True, timeout=20)
    cues = [(200, 1840, lines[0]), (2080, 2660, lines[1]), (2920, 4900, lines[2]+lines[3]),
            (6000, 7650, lines[4])]
    (out / 'cues.json').write_text(json.dumps(cues, ensure_ascii=False), encoding='utf8')
    print(group, hashlib.sha256((out / 'source.mkv').read_bytes()).hexdigest())


if __name__ == '__main__':
    generate(sys.argv[1], sys.argv[2])
