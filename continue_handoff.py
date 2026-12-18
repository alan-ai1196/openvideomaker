"""Continue only never-started slots of a stopped, immutable NEXT.md run."""
import argparse
import json
from pathlib import Path
import time

import handoff_eval as ev
import qwen_local as local
from handoff_eval import require


def checked_prefix(d):
    require(d['complete'] is False and d['protocol']==ev.text_hash(ev.FROZEN.read_text(encoding='utf8')),
            'expected partial report under frozen protocol')
    require(d['order']==[list(key) for key in ev.schedule()], 'order changed')
    n = len(d['trials'])
    require(n and n < len(d['order']) and 'missing' in d['trials'][-1], 'not a stopped run')
    require([[r['case'],r['arm'],r['seed']] for r in d['trials']]==d['order'][:n], 'prefix changed')
    return n


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('fixtures','previous','out','server','gguf'):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    previous = args.previous.resolve()/'batch.json'
    d = json.loads(previous.read_bytes())
    n = checked_prefix(d)
    require(json.loads(json.dumps(ev.fingerprint(args.fixtures)))==json.loads(ev.FROZEN.read_bytes()),
            'runtime changed')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    # Old rows and outputs remain in their original directory.
    tail = dict(previous=local.sha256(previous), protocol=d['protocol'], offset=n,
                order=d['order'][n:], trials=[], complete=False)
    dest = out/'batch.json'
    ev.write(dest, tail)
    start = time.perf_counter()
    with local.launch(args.server.resolve(), args.gguf.resolve(), local.DEFAULT_CTX, out) as (client, meta):
        require(all(meta[k]==v for k,v in d['runtime'].items() if k not in ('calibration','load_s')),
                'model/runtime changed')
        tail['runtime'] = meta
        tail['setup_s'] = round(time.perf_counter()-start, 3)
        ev.write(dest, tail)
        print('recalibrated', n, tail['setup_s'], flush=True)
        for name, arm, seed in tail['order']:
            row = ev.trial(client, args.fixtures.resolve(), out, name, arm, seed)
            tail['trials'].append(row)
            tail['elapsed_s'] = round(time.perf_counter()-start, 3)
            ev.write(dest, tail)
            print(n+len(tail['trials']), name, seed, arm, len(row['rounds']), row['seconds'], flush=True)
            if 'missing' in row:
                raise SystemExit('backend missing, preserve tail')
    tail['complete'] = True
    tail['wall_s'] = round(time.perf_counter()-start, 3)
    ev.write(dest, tail)


if __name__ == '__main__':
    main()
