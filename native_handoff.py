"""Post-freeze sensitivity check. MakeMyClip builds the picture. Mux the existing WAV separately."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from handoff_check import verify


def compare(source, cli, destination):
    started = time.perf_counter()
    destination.mkdir()
    package = json.loads((cli.parent.parent/'package.json').read_bytes())
    assert package['name'] == '@makemyclip/editor' and package['version'] == '0.7.7'
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        'PATH', 'PATHEXT', 'WINDIR', 'SYSTEMROOT', 'TEMP', 'TMP', 'USERPROFILE', 'LOCALAPPDATA'}}
    env.update(MAKEMYCLIP_WORKSPACE=str(destination), MAKEMYCLIP_FFMPEG_PATH=shutil.which('ffmpeg'))

    def native(*args):
        return json.loads(subprocess.check_output(['node', cli, 'timeline', *map(str, args)],
                                                 env=env, cwd=destination, timeout=25))

    sheet = json.loads((source/'handoff-1.json').read_bytes())
    bg, at = sheet['bg'], (sheet['cut']-125)/25
    assert bg in ('A', 'B', 'C') and 0 < at < 5
    project = source/'project files'
    native('new', '--fps', 25, '--width', 640, '--height', 360)
    for stem, a, b in [('first', 0, 5), ('source', 0, at), (bg, at, 5), ('last', 0, 5)]:
        path = stem+'.mkv'
        shutil.copyfile(project/path, destination/path)
        native('add-media', path, a, b)
    native('frame', 6, 'proof.jpg')
    assert native('show')['durationSec'] == 15
    native('export', 'picture.mp4')
    report = {'assemble_s': round(time.perf_counter()-started, 3)}
    for i, out in [(1, 'draft.mp4'), (2, 'review.mp4')]:
        t = time.perf_counter()
        handoff = json.loads((source/f'handoff-{i}.json').read_bytes())
        assert handoff['bg'] == bg and handoff['cut'] == sheet['cut']
        assert handoff['voice'] in ('original', 'revised')
        subprocess.run(['ffmpeg', '-v', 'error', '-n', '-i', 'picture.mp4', '-i',
                        project/(handoff['voice']+'-mix.wav'), '-map', '0:v', '-map', '1:a',
                        '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k', out],
                       cwd=destination, check=True, timeout=10)
        report[f'mux{i}_s'] = round(time.perf_counter()-t, 3)
    report['compressed_only'] = verify(project, destination, compressed_only=True)
    report['total_s'] = round(time.perf_counter()-started, 3)
    (destination/'result.json').write_text(json.dumps(report, indent=2))
    print(report)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for field in ('relay_run', 'cli', 'destination'):
        p.add_argument(field, type=Path)
    arg = p.parse_args()
    compare(arg.relay_run.resolve(), arg.cli.resolve(), arg.destination.resolve())
