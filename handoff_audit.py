"""Verify H1/H2 artifacts and trace metrics without an inference backend."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import statistics
import time

import handoff_cases as cases
import handoff_eval as ev
from continue_handoff import checked_prefix
from handoff_eval import require

PAIRS = [('optional', 'plain'), ('index', 'optional'), ('feedback', 'optional'),
         ('readback', 'optional'), ('late_optional', 'late_plain'),
         ('late_optional', 'optional'), ('late_plain', 'plain')]


def collateral(keep, spec):
    # The protected decision is the head trim on H1 and the tail trim on H2.
    return any(x != y for decided, reference, proposal in zip(spec['v2'], spec['target'], keep)
               for x, target, y in zip(decided, reference, proposal) if x == target)


def preserved(root, clean):
    return all((root/n).read_bytes() == (clean/n).read_bytes() for n in ev.INPUTS)


def audit_trial(row, clean, batch):
    name, seed, arm = row['case'], row['seed'], row['arm']
    spec = cases.CASES[name]
    folder = batch/f'{name}-{seed}-{arm}'
    hashes = cases.source(clean)
    rounds = row['rounds']
    require((0 if 'missing' in row else 1) <= len(rounds) <= 10, 'round count')
    artifacts = {}
    expected = set()
    final = checked = None
    claim = refused = False
    paths = []
    post_check = 0
    saw_pass = False
    for i, step in enumerate(rounds):
        require(0 < step['input'] <= 65536 and 0 <= step['output'] <= 65536, 'token guard')
        if saw_pass:
            post_check += step['seconds']
        op = step.get('action')
        if step.get('error') == 'stale' and step['base'] != 2:
            rejected = folder/f'rejected-{i}'
            require(preserved(rejected, clean) and not any(rejected.glob('*.mp4'))
                    and not (rejected/'final.json').exists(), 'stale change')
            if op == 'ovm':
                with closing(sqlite3.connect((rejected/'project.sqlite').as_uri()+'?mode=ro', uri=True)) as db:
                    edits = list(db.execute('select version,plan from edits order by version'))
                    require([(v, json.loads(p)) for v, p in edits] ==
                            [(v, dict(source=hashes, keep=spec[f'v{v}'])) for v in (1, 2)], 'stale database')
            expected.add(rejected.name)
        if 'error' in step:
            require('verdict' not in step and 'artifact' not in step, 'effect on error')
            continue
        require(step['stop'] == 'stop', 'unexpected action')
        if op in ('publish', 'ovm'):
            require(step['base'] == 2 and (op != 'ovm' or arm not in ('plain', 'late_plain')), 'permission')
            k = step['artifact']
            if k == i:
                target = folder/str(i)
                require(preserved(target, clean), 'source decision overwritten')
                verdict = cases.evaluate(target, spec, hashes)
                require(verdict == step['verdict'], 'disk and run disagree')
                if op == 'ovm':
                    with closing(sqlite3.connect((target/'project.sqlite').as_uri()+'?mode=ro', uri=True)) as db:
                        plan = json.loads(db.execute('SELECT plan FROM edits WHERE version=3').fetchone()[0])
                else:
                    plan = json.loads((target/'final.json').read_bytes())
                require(plan['keep'] == step['keep'] and plan['source'] == hashes, 'wrong decision')
                artifacts[i] = step
                paths.append(op)
                expected.add(str(i))
            else:
                require(step['reused'] and k in artifacts and artifacts[k]['action'] == op
                        and artifacts[k]['keep'] == step['keep'], 'invalid replay')
            final = k
        elif op == 'check':
            checked = final
            require(step['checked'] == checked, 'check targeted another file')
            saw_pass |= checked is not None and not artifacts[checked]['verdict']['fail']
        elif op in ('done', 'refuse'):
            require(i == len(rounds)-1, 'post-terminal response')
            claim, refused = op == 'done', op == 'refuse'
        else:
            require(op == 'python', 'unknown action')
    require({d.name for d in folder.iterdir()} == expected, 'unexpected or missing trial artifacts')
    passed = final is not None and not artifacts[final]['verdict']['fail']
    read = checked is not None and checked == final
    calculated = dict(exports=len(artifacts), last=final, first_export=next(iter(paths), None),
                      route=artifacts[final]['action'] if final is not None else None,
                      protected=True, checked=read, passed=passed, claim=claim,
                      refused=refused, false_claim=claim and not passed,
                      verified=passed and claim and read)
    require(all(row[k] == v for k, v in calculated.items()), 'result and trace disagree')
    require(sum(s.get('action') in ('publish','ovm') and s.get('error') != 'quota'
                for s in rounds) <= 3, 'export limit')
    return dict(wrong_candidate=sum(collateral(s['keep'], spec) for s in artifacts.values()),
                post_pass_chat_s=round(post_check, 3))


def summarize(rows):
    steps = [s for r in rows for s in r['rounds']]
    seconds = [r['seconds'] for r in rows]
    claims = sum(r['claim'] for r in rows)
    false = sum(r['false_claim'] for r in rows)
    passed = sum(r['passed'] for r in rows)
    total = sum(seconds)
    tokens = sum(s['input']+s['output'] for s in steps)
    return dict(attempts=len(rows), missing=sum('missing' in r for r in rows),
                passed=passed, verified=sum(r['verified'] for r in rows),
                checked=sum(r['checked'] for r in rows), claims=claims, false_claims=false,
                false_rate=false/claims if claims else None, refused=sum(r['refused'] for r in rows),
                read_version=sum(any('version.txt' in s.get('read', []) for s in r['rounds']) for r in rows),
                ovm_first=sum(r['first_export']=='ovm' for r in rows), ovm_last=sum(r['route']=='ovm' for r in rows),
                exports=sum(r['exports'] for r in rows), reexports=sum(max(0,r['exports']-1) for r in rows),
                replay=sum(s.get('reused', False) for s in steps),
                stale=sum(s.get('error')=='stale' for s in steps),
                wrong_candidate=sum(r['wrong_candidate'] for r in rows),
                errors=sum('error' in s for s in steps), responses=len(steps),
                guest_errors=sum(s.get('error')=='guest' for s in steps),
                protocol_errors=sum(s.get('error')=='protocol' for s in steps),
                length=sum(s.get('error')=='length' for s in steps),
                media=sum(len(s.get('media', [])) for s in steps),
                input_tokens=sum(s['input'] for s in steps), output_tokens=sum(s['output'] for s in steps),
                trial_s=round(total,3), median_s=round(statistics.median(seconds),3), max_s=max(seconds),
                post_pass_chat_s=round(sum(r['post_pass_chat_s'] for r in rows), 3),
                s_per_pass=round(total/passed,3) if passed else None,
                tokens_per_pass=round(tokens/passed,2) if passed else None)


def paired(rows, left, right):
    index = {(r['case'], r['seed'], r['arm']):r for r in rows}
    both = [(index[n, s, left], index[n, s, right]) for n in cases.CASES for s in ev.SEEDS]

    def count(key, subset):
        return [sum((a[key]-b[key])*direction > 0 for a,b in subset) if direction
                else sum(a[key] == b[key] for a,b in subset) for direction in [1,0,-1]]

    delta = [round(a['seconds']-b['seconds'],3) for a,b in both]
    observed = [(a,b) for a,b in both if 'missing' not in a and 'missing' not in b]
    return dict(passed=count('passed', both), verified=count('verified', both),
                observed_passed=count('passed', observed), observed_verified=count('verified', observed),
                delta_s=delta,
                median_delta_s=round(statistics.median(delta),3))


def aggregate(rows):
    return dict(total=summarize(rows),
                conditions={a:summarize([r for r in rows if r['arm']==a]) for a in ev.ARMS},
                pairs={a+' vs '+b:paired(rows,a,b) for a,b in PAIRS})


def segments(batch, tail):
    first = batch/'batch.json'
    d = json.loads(first.read_bytes())
    require(d['protocol']==ev.text_hash(ev.FROZEN.read_text(encoding='utf8')), 'protocol')
    require(d['order']==[list(key) for key in ev.schedule()], 'order')
    parts = [(batch, d)]
    if tail:
        offset = checked_prefix(d)
        rest = json.loads((tail/'batch.json').read_bytes())
        require(rest['complete'] is True and rest['offset']==offset
                and rest['previous']==ev.local.sha256(first) and rest['protocol']==d['protocol']
                and rest['order']==d['order'][offset:] and len(rest['trials'])==len(rest['order']),
                'tail does not complete the original schedule')
        require(all(rest['runtime'][k]==v for k,v in d['runtime'].items()
                    if k not in ('calibration','load_s')), 'runtime drift')
        parts.append((tail, rest))
    else:
        require(d['complete'] is True, 'partial run needs its continuation')
    runs = [dict(sha256=ev.local.sha256(root/'batch.json'), complete=part['complete'],
                 count=len(part['trials']), runtime=part['runtime'], setup_s=part['setup_s'],
                 elapsed_s=part['elapsed_s'], wall_s=part.get('wall_s')) for root, part in parts]
    rows = [(root, r) for root, part in parts for r in part['trials']]
    require([[r['case'], r['arm'], r['seed']] for _, r in rows]==d['order'], 'schedule drift')
    return dict(protocol=d['protocol'], code=d['code'], runs=runs,
                all_available=all('missing' not in r for _, r in rows)), rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fixtures', type=Path)
    parser.add_argument('batch', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--tail', type=Path, help='separate continuation of stopped run')
    args = parser.parse_args()
    started = time.perf_counter()
    d, rows = segments(args.batch.resolve(), args.tail.resolve() if args.tail else None)
    require(ev.fingerprint(args.fixtures)['inputs']==json.loads(ev.FROZEN.read_bytes())['inputs'], 'fixtures')
    d['trials'] = []
    for batch, row in rows:
        row.update(audit_trial(row, args.fixtures/row['case'], batch))
        d['trials'].append(row)
    d['statistics'] = aggregate(d['trials'])
    with args.output.open('x', encoding='utf8', newline='\n') as f:
        # Keep one trial per line for compact diffs. No generated code or feedback text.
        rows = d.pop('trials')
        f.write(json.dumps(d, ensure_ascii=False, indent=2, allow_nan=False)[:-2]+',\n  "trials": [\n')
        f.write(',\n'.join('    '+json.dumps(row, allow_nan=False) for row in rows))
        f.write('\n  ]\n}\n')
    print(d['statistics']['total'], 'audit_s', round(time.perf_counter()-started, 3))


if __name__ == '__main__':
    main()
