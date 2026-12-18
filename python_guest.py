"""Disposable CPython/WASI execution. No model source enters host exec or a shell."""
import base64
import json
from pathlib import Path
import shutil
import subprocess
import sys

import wasmtime

HERE = Path(__file__).resolve().parent
IMAGE = HERE/'.research'/'wasi'
CORE = IMAGE/'package'/'dist'/'umd'
VISIBLE = ('v1.json', 'v2.json', 'source.mkv', 'cues.json', 'final.json', 'final.mp4',
           'final.srt', 'help.txt', 'version.txt', 'scratch.txt')
BOOT = r'''
import json, sys
def _rpc(*items):
    print(':'+json.dumps(items, ensure_ascii=True), file=sys.stderr, flush=True)

def _observe(event, args):
    if event == 'open' and isinstance(args[0], str):
        name = args[0].rsplit('/',1)[-1]
        if name in ('v1.json','v2.json','version.txt','help.txt','cues.json','final.json','final.srt','final.mp4'):
            _rpc('read', name)
    if event == 'os.listdir':
        _rpc('list')

sys.addaudithook(_observe)
def save(text): _rpc('save',text)
def publish(base, keep): _rpc('publish',base,keep)
def check(): _rpc('check')
def done(): _rpc('done')
def refuse(): _rpc('refuse')
def _media(tool, args):
    _rpc(tool, args)
    with open('_media.json',encoding='utf8') as f:
        return json.load(f)
def ffprobe(args): return _media('ffprobe',args)
def ffmpeg(args): return _media('ffmpeg',args)
'''


def media(root, tool, args):
    if (not isinstance(args, list) or not 1 <= len(args) <= 128 or
            any(type(a) is not str or len(a) > 2048 or '\0' in a for a in args)):
        return dict(code=1, log='Expected an array of arguments, without executable.')
    files = {n: base64.b64encode((root/n).read_bytes()).decode('ascii')
             for n in VISIBLE if (root/n).is_file()}
    proc = subprocess.run([shutil.which('node'), '--permission', '--allow-fs-read='+str(CORE),
                           HERE/'media_guest.cjs', CORE], cwd=root, capture_output=True, timeout=12,
                          input=json.dumps(dict(files=files, tool=tool, args=args)).encode())
    if proc.returncode:
        return dict(code=1, log='Media sandbox rejected request.')
    reply = json.loads(proc.stdout)
    (root/'preview.bin').write_bytes(base64.b64decode(reply.pop('bytes')))
    return reply


def execute(root, code):
    out, line = bytearray(), bytearray()
    requests, seen, tools = [], [], []
    total = 0

    def handle(req):
        if not isinstance(req, list) or not req or type(req[0]) is not str:
            raise ValueError('bad call')
        op, *args = req
        if op == 'list':
            seen.append('list')
        elif op == 'read' and len(args) == 1 and args[0] in VISIBLE and (root/args[0]).is_file():
            seen.append(args[0])
        elif op == 'save' and len(args) == 1 and type(args[0]) is str and len(args[0]) <= 8192:
            (root/'scratch.txt').write_text(args[0], encoding='utf8')
        elif op in ('ffprobe', 'ffmpeg') and len(args) == 1:
            if len(tools) >= 3:
                raise ValueError('media call limit')
            tools.append(op)
            reply = media(root, op, args[0])
            (root/'_media.json').write_text(json.dumps(reply), encoding='utf8')
        else:
            requests.append(req)

    def stdout(data):
        out.extend(data[:max(0, 16384-len(out))])

    def stderr(data):
        nonlocal total
        total += len(data)
        if total > 65536:
            return -1
        line.extend(data)
        while b'\n' in line:
            n = line.index(10)
            part = bytes(line[:n])
            del line[:n+1]
            if part.startswith(b':'):
                try:
                    handle(json.loads(part[1:]))
                except (ValueError, TypeError, RecursionError, OSError, subprocess.SubprocessError):
                    requests.append(['invalid'])
            else:
                stdout(part+b'\n')

    config = wasmtime.Config()
    config.consume_fuel = True
    config.cranelift_opt_level = 'none'
    engine = wasmtime.Engine(config)
    module = wasmtime.Module.from_file(engine, IMAGE/'python.wasm')
    with wasmtime.Store(engine) as store:
        store.set_limits(memory_size=256 << 20)
        store.set_fuel(12_000_000_000)
        cfg = wasmtime.WasiConfig()
        extra = "def ovm(base, keep): _rpc('ovm',base,keep)\n" if (root/'version.txt').exists() else ''
        cfg.argv = ['python', '-B', '-S', '-c', BOOT+extra+code]
        cfg.env = [('PYTHONHOME', '/usr'), ('PYTHONUTF8', '1')]
        cfg.preopen_dir(str(IMAGE/'lib'), '/usr/lib', False)
        cfg.preopen_dir(str(root), '.', False)
        cfg.stdout_custom, cfg.stderr_custom = stdout, stderr
        store.set_wasi(cfg)
        linker = wasmtime.Linker(engine)
        linker.define_wasi()
        vm = linker.instantiate(store, module)
        ok = True
        try:
            vm.exports(store)['_start'](store)
        except wasmtime.ExitTrap as exc:
            ok = exc.code == 0
        except wasmtime.Trap:
            ok = False
        if total > 65536 or len(requests) > 1:
            ok = False
        return dict(ok=ok, text=out.decode('utf8','replace')[:4096],
                    seen=sorted(set(seen)), tools=tools,
                    request=requests[0] if ok and requests else None)


if __name__ == '__main__':
    print(json.dumps(execute(Path.cwd(), sys.stdin.buffer.read().decode('utf8'))))
