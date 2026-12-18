"""Unscored retry of a parser stop. Observe only flags and token counts."""
import argparse
import json
from pathlib import Path
import time
from unittest.mock import patch

import handoff_eval as ev
from continue_handoff import checked_prefix
from handoff_eval import require


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ('fixtures', 'batch', 'out', 'server', 'gguf'):
        parser.add_argument(k, type=Path)
    args = parser.parse_args()
    d = json.loads((args.batch/'batch.json').read_bytes())
    n = checked_prefix(d)
    original = d['trials'][-1]
    require(original['missing']=='reasoning parser mismatch', 'only parser errors')
    require(json.loads(json.dumps(ev.fingerprint(args.fixtures)))==json.loads(ev.FROZEN.read_bytes()),
            'environment mismatch')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    start = time.perf_counter()
    report = dict(scored=False, attempt=n, responses=[])
    with ev.local.launch(args.server.resolve(), args.gguf.resolve(), ev.local.DEFAULT_CTX, out) as (client, meta):
        require(all(meta[k]==v for k,v in d['runtime'].items() if k not in ('load_s', 'calibration')),
                'model/runtime changed')
        report['load_s'] = meta['load_s']
        report['calibration'] = meta['calibration']
        request = client.request

        def instrument(path, *a, **kw):
            reply = request(path, *a, **kw)
            if path == '/v1/chat/completions':
                choice = reply['choices'][0]
                msg = choice['message']
                value = msg.get('content') or ''
                is_text = isinstance(value, str)
                report['responses'].append(dict(
                    input=reply['usage']['prompt_tokens'], output=reply['usage']['completion_tokens'],
                    stop=choice['finish_reason'], text=is_text,
                    reasoning_separate=bool(msg.get('reasoning_content') or msg.get('reasoning')),
                    opening_tag=is_text and '<think>' in value, closing_tag=is_text and '</think>' in value))
            return reply

        with patch.object(client, 'request', instrument):
            row = ev.trial(client, args.fixtures.resolve(), out, *d['order'][n-1])
        report.update(same_prefix=[s.get('script_sha256') for s in row['rounds'][:len(original['rounds'])]]
                      == [s.get('script_sha256') for s in original['rounds']],
                      missing=row.get('missing'), exports=row['exports'], trial_s=row['seconds'])
    report['wall_s'] = round(time.perf_counter()-start,3)
    ev.write(out/'diagnostic.json', report)
    print(json.dumps(report))


if __name__ == '__main__':
    main()
