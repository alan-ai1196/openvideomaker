"""Local, zero-credit relay fixture. The browser and CLI share the same decisions."""
import argparse
from contextlib import closing
import http.server
import json
from pathlib import Path
import re
import secrets
import sqlite3
import subprocess
import tempfile
import threading

from cut import digest
from sample import compose, prepare

ENGINE = 'offline-fixture-v1'
CACHE = threading.Lock()
INITIAL = dict(version=0, bg='source', cut=125, voice='original', external=0,
               jobs={}, decisions=[], favorites=[], source_id='', remaining_usd=0)
CAPS = dict(provider='offline', account='local-only', entry='fixture', model=ENGINE,
            native=['prebuilt takes'], composited=['product mask', 'timing', 'music', 'room', 'outside line'],
            review=['pronunciation', 'naturalness'], unsupported=['open image editing', 'cloud billing'],
            estimate_usd=0, limit_usd=0, prompt_rewrite=False, simulated=True)


def init(root):
    prepare(root)
    state = {**INITIAL, 'source_id': digest(root/'media.json')}
    with closing(sqlite3.connect(root/'relay.sqlite')) as db, db:
        db.executescript('CREATE TABLE state(data TEXT);'
                         'CREATE TABLE requests(id TEXT PRIMARY KEY, payload TEXT, result TEXT);')
        db.execute('INSERT INTO state VALUES (?)', (json.dumps(state),))


def resolve(root, state, names):
    if digest(root/'media.json') != state['source_id']:
        raise ValueError('asset manifest changed')
    hashes = json.loads((root/'media.json').read_bytes())['hashes']
    for name in names:
        path = root/name
        if path.is_symlink() or not path.is_file() or digest(path) != hashes[name]:
            raise ValueError('asset missing or changed, reconcile '+name)


def decision(s, event, actor, **patch):
    before = {field: s[field] for field in patch}
    s.update(patch)
    s['version'] += 1
    s['decisions'].append(dict(actor=actor, action=event, before=before, after=patch,
                               version=s['version']))


def transition(root, s, cmd):
    op, actor = cmd['op'], cmd['actor']
    if actor not in ('human', 'script', 'external', 'fixture'):
        raise ValueError('unknown actor')
    job_id = cmd.get('job', '')
    job = s['jobs'].get(job_id)
    if op not in ('receive', 'cancel', 'unknown', 'reconcile') and cmd.get('base') != s['version']:
        raise ValueError('stale version, reload decisions')
    if op == 'request':
        target = cmd['target']
        if (target not in ('shot-2', 'line-2') or cmd['model'] != ENGINE
                or type(cmd['cap_usd']) is not int or cmd['cap_usd'] != 0):
            raise ValueError('unsupported model, target or cost; no fallback')
        picture = target == 'shot-2'
        if picture and 'line' in cmd:
            raise ValueError('voice parameter cannot be used for picture requests')
        if not re.fullmatch('[a-zA-Z0-9_-]{1,48}', job_id) or job:
            raise ValueError('reconcile existing job or intentionally request a new take ID')
        if any(j['status'] == 'unknown' for j in s['jobs'].values()):
            raise ValueError('billing unknown; reconcile first')
        if not picture and s['bg'] == 'source':
            raise ValueError('choose a background before line-2')
        if cmd['scope'] != ('background' if picture else 'speech'):
            raise ValueError('unsupported edit scope; preserve the original')
        if not picture and cmd['line'] != 'Nova Mini，续航十八小时。':
            raise ValueError('no matching voice fixture; keep original or record a fitting take')
        s['jobs'][job_id] = dict(target=target, actor=actor, base=s['version'],
            source=s['source_id'], status='queued', settings=CAPS, submissions=1,
            count=3 if picture else 1, received=[], external=s['external'],
            role='reference: source + product matte' if picture else 'context: original dialogue',
            intent='替换背景，保留产品、原声和时长' if picture else cmd['line'],
            write_ms=[5000, 10000] if picture else [6000, 9000],
            locked=['product', 'audio', 'duration'] if picture else ['picture', 'other lines', 'beat', 'room'],
            map_ms=[0, 5000, 5000] if picture else [6000, 9000, 6000])
    elif op in ('receive', 'unknown', 'reconcile', 'cancel'):
        if not job:
            raise ValueError('unknown job')
        if op == 'receive':
            if job['status'] == 'cancelled':
                return
            if job['status'] == 'unknown':
                raise ValueError('reconcile before accepting a callback')
            name = cmd['take']
            picture = job['target'] == 'shot-2'
            if name not in (['A', 'B', 'C'] if picture else ['revised']):
                raise ValueError('unexpected callback')
            path = name + ('.mkv' if picture else '.wav')
            resolve(root, s, [path])
            if not any(r['name'] == name for r in job['received']):
                job['received'].append(dict(name=name, asset=path, sha256=digest(root/path),
                                           arrived_at_version=s['version']))
            if len(job['received']) == job['count']:
                job['status'] = 'received'
        elif op == 'cancel' and job['status'] == 'queued':
            job['status'] = 'cancelled'
        elif op == 'unknown' and job['status'] == 'queued':
            job['status'] = 'unknown'
        elif op == 'reconcile' and job['status'] == 'unknown':
            job['status'] = 'queued'  # simulated provider lookup, no new submission
        else:
            raise ValueError('invalid job transition')
    elif op in ('adopt', 'favorite'):
        name = cmd['take']
        if not job or job['status'] not in ('received', 'queued') or not any(
                r['name'] == name for r in job['received']):
            raise ValueError('candidate not available')
        if actor != 'human':
            raise ValueError('adoption requires a human decision in this demo')
        if op == 'favorite':
            if name in s['favorites']:
                s['favorites'].remove(name)
            else:
                s['favorites'].append(name)
            return
        if job['external'] != s['external']:
            raise ValueError('external edit detected, rebase and review')
        target = 'voice' if name == 'revised' else 'bg'
        decision(s, job_id, actor, **{target: name})
    elif op == 'trim' or op == 'external':
        if actor != ('external' if op == 'external' else 'human'):
            raise ValueError('cut is human-controlled')
        if type(cmd['frame']) is not int or not 125 <= cmd['frame'] <= 150:
            raise ValueError('only the head of shot 2 can move, frame 125..150')
        patch = {'cut': cmd['frame']}
        if op == 'external':
            patch['external'] = s['external']+1
        decision(s, op, actor, **patch)
    elif op == 'undo' and actor == 'human' and s['decisions']:
        prev = s['decisions'][-1]
        if prev['action'] in ('external', 'undo'):
            raise ValueError('review external changes or reselect the desired take')
        decision(s, 'undo', actor, **prev['before'])
    else:
        raise ValueError('unknown operation or nothing to undo')


FIELDS = dict(request='job target model cap_usd scope line', receive='job take', cancel='job',
              unknown='job', reconcile='job', adopt='job take', favorite='job take',
              trim='frame', external='frame', undo='')


def apply(root, cmd=None):
    path = root/'relay.sqlite'
    if not path.is_file() or path.is_symlink():
        raise ValueError('open a prepared project')
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        s = json.loads(db.execute('SELECT data FROM state').fetchone()[0])
        if cmd is None:
            return s
        if not isinstance(cmd, dict) or not re.fullmatch('[a-zA-Z0-9_-]{1,80}', cmd['id']):
            raise ValueError('request id required')
        if type(cmd['base']) is not int or cmd['base'] < 0:
            raise ValueError('expected integer base version')
        if cmd['op'] not in FIELDS or cmd.keys() - {'id', 'op', 'base', 'actor'} - set(FIELDS[cmd['op']].split()):
            raise ValueError('unsupported option; no settings dropped')
        payload = json.dumps(cmd, sort_keys=True)
        record = db.execute('SELECT payload,result FROM requests WHERE id=?', (cmd['id'],)).fetchone()
        if record:
            if record[0] != payload:
                raise ValueError('request id conflict')
            return dict(state=s, replay=True, applied_at=record[1])
        transition(root, s, cmd)
        db.execute('UPDATE state SET data=?', (json.dumps(s),))
        db.execute('INSERT INTO requests VALUES(?,?,?)', (cmd['id'], payload, s['version']))
        return dict(state=s, replay=False, applied_at=s['version'])


def build(root, state, bg=None, voice=None):
    bg, voice = bg or state['bg'], voice or state['voice']
    if bg not in ('source', 'A', 'B', 'C') or voice not in ('original', 'revised'):
        raise ValueError('unknown take')
    cut = state['cut']
    resolve(root, state, ['first.mkv', 'source.mkv', 'last.mkv', bg+'.mkv',
                          voice+'-mix.wav', voice+'.wav', 'music.wav', 'room.wav', 'product.png'])
    target = root/f'{bg}-{cut}-{voice}'
    with CACHE:
        if not target.exists():
            with tempfile.TemporaryDirectory(dir=root) as tmp:
                folder = Path(tmp)/'output'
                compose(root, folder, bg, cut, voice)
                receipt = {name: digest(folder/name) for name in ('master.mkv', 'review.mp4')}
                (folder/'receipt.json').write_text(json.dumps(receipt))
                folder.rename(target)
        receipt = json.loads((target/'receipt.json').read_bytes())
        if any(digest(target/name) != receipt[name] for name in ('master.mkv', 'review.mp4')):
            raise ValueError('output changed, preserve it and reconcile')
    return target


def export(root):
    s = apply(root)
    target = build(root, s)
    info = dict(version=s['version'], bg=s['bg'], cut=s['cut'], voice=s['voice'],
                source=s['source_id'], folder=target.name, sha256=digest(target/'review.mp4'),
                label='simulated, independently check before delivery')
    dest = root/f"delivery-{s['version']}.json"
    data = json.dumps(info)
    if dest.exists():
        if dest.read_text() != data:
            raise ValueError('delivery conflict')
    else:
        with dest.open('x') as f:
            f.write(data)
    return info


def panel(root, port=0):
    token = secrets.token_hex(24)

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, data, mime='application/json'):
            self.send_response(200)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Frame-Options', 'DENY')
            self.end_headers()
            self.wfile.write(data)

        def handle_request(self, post=False):
            if self.headers.get('Host') != '127.0.0.1:'+str(self.server.server_port):
                return self.send_error(403)
            try:
                if post:
                    n = int(self.headers.get('Content-Length', 0))
                    if self.headers.get('X-Relay') != token or not 0 < n <= 4096:
                        return self.send_error(403)
                    cmd = json.loads(self.rfile.read(n))
                    if self.path == '/export':
                        result = export(root)
                    elif self.path == '/act':
                        result = apply(root, cmd)
                    else:
                        return self.send_error(404)
                    return self.send(json.dumps(result).encode())
                if self.path == '/':
                    page = Path(__file__).with_name('panel.html').read_text(encoding='utf8')
                    return self.send(page.replace('__TOKEN__', token).encode(), 'text/html; charset=utf-8')
                if self.path == '/logo.svg':
                    logo = Path(__file__).parent/'assets'/'brand'/'OVM-Flow-Smooth-v2.svg'
                    return self.send(logo.read_bytes(), 'image/svg+xml')
                if self.path == '/state':
                    return self.send(json.dumps(apply(root)).encode())
                if re.fullmatch('/(first|last|source|[ABC])[.]png', self.path):
                    resolve(root, apply(root), [self.path[1:]])
                    return self.send((root/self.path[1:]).read_bytes(), 'image/png')
                if re.fullmatch('/(original|revised)[.]wav', self.path):
                    resolve(root, apply(root), [self.path[1:]])
                    return self.send((root/self.path[1:]).read_bytes(), 'audio/wav')
                match = re.fullmatch('/(source|[ABC])/(original|revised)[.]mp4', self.path)
                if match:
                    file = build(root, apply(root), *match.groups())/'review.mp4'
                    return self.send(file.read_bytes(), 'video/mp4')
                self.send_error(404)
            except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, subprocess.SubprocessError) as e:
                self.send(json.dumps(dict(error=str(e))).encode())

        def do_GET(self):
            self.handle_request()

        def do_POST(self):
            self.handle_request(True)

    return http.server.ThreadingHTTPServer(('127.0.0.1', port), Handler)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path)
    parser.add_argument('action', choices=['init', 'status', 'act', 'export', 'serve'])
    parser.add_argument('json', nargs='?')
    parser.add_argument('--port', type=int, default=0)
    args = parser.parse_args()
    root = args.project.resolve()
    try:
        if args.action == 'init':
            init(root)
        if args.action == 'serve':
            with panel(root, args.port) as srv:
                print('http://127.0.0.1:'+str(srv.server_port), flush=True)
                srv.serve_forever()
        elif args.action == 'export':
            print(json.dumps(export(root)))
        elif args.action == 'act':
            print(json.dumps(apply(root, json.loads(args.json))))
        else:
            print(json.dumps(dict(state=apply(root), capabilities=CAPS)))
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, subprocess.SubprocessError) as exc:
        print(json.dumps(dict(error=str(exc), step=args.action, next='inspect status before retry')))
        raise SystemExit(1)
