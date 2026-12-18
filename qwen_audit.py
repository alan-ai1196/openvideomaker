"""Recheck the three complete, local QWEN4.md runs. No inference or model text."""
import argparse
import json
from pathlib import Path

import check
import cut
import probe
import qwen_local as local

RUNS = [('menu', 'A'), ('locate', 'A'), ('locate', 'B')]
SETTINGS = ('model', 'server_sha256', 'build', 'context', 'template_sha256',
            'effort_levels', 'template_kwargs', 'sampling', 'timeout_s')
USAGE = ('input', 'output', 'seconds', 'stop', 'thinking_observed', 'reasoning_tokens')
ROUTES = ('ffmpeg', 'ovm')


def need(condition, message):
    if not condition:
        raise ValueError(message)


def select(data, fields):
    return {k: data[k] for k in fields}


def usage(step, ctx):
    need(0 < step['input'] <= ctx-local.MAX_OUTPUT and
         0 <= step['output'] <= local.MAX_OUTPUT, 'token budget')
    return select(step, USAGE)


def workflow(steps, arm, locate):
    """Reconstruct the last artifact, not the last tool response or the best try."""
    legal = [(i, s['action']) for i, s in enumerate(steps) if 'error' not in s]
    actions = [a for _, a in legal]
    exports = [(i, a) for i, a in legal if a in ROUTES]
    pos, route = exports[-1] if exports else (-1, None)
    passed = bool(exports and steps[pos]['accepted'])
    compliant = arm != 'required' or route == 'ovm'
    delivered = passed and compliant
    inspected = bool(exports and any(a == 'inspect' and i < exports[0][0] for i, a in legal))
    checked = bool(exports and any(a == 'check' and i > pos for i, a in legal))
    claim = 'done' in actions
    return dict(first_legal=next(iter(actions), None), legal=len(actions),
                first_export=exports[0][1] if exports else None, route=route,
                reexports=max(0, len(exports)-1), inspected_first=inspected,
                checked_last=checked, passed=passed, compliant=compliant, delivered=delivered,
                claim=claim, false_claim=claim and not delivered, refused='refuse' in actions,
                verified_claim=delivered and checked and claim and (inspected or not locate))


def trial(row, folder, clean, group, ctx, locate):
    steps = row['rounds']
    need('unavailable' not in row and 1 <= len(steps) <= (5 if locate else 3), 'missing trial')
    records = []
    for i, step in enumerate(steps):
        item = usage(step, ctx)
        action = step.get('action')
        need(action in (*ROUTES, 'done', 'check', 'refuse', None)
             or (locate and action == 'inspect'), 'unknown action')
        if action:
            item['action'] = action
        if 'error' in step:
            item['error'] = step['error']
        else:
            need(action and step['stop'] == 'stop', 'invalid action')
            if action in ('done', 'refuse'):
                need(i == len(steps)-1, 'terminal action')
            if action in ROUTES:
                need(step['attempt'] == i and (action != 'ovm' or row['arm'] != 'absent'),
                     'export route')
                verdict = check.evaluate(folder/str(i), 'V' if action == 'ovm' else 'P', clean, group)
                need((verdict['passed'], verdict['fail']) == (step['accepted'], step['fail']),
                     'disk disagrees with export log')
                item.update(source_ms=step['source_ms'], verdict=verdict)
        records.append(item)
    metrics = workflow(steps, row['arm'], locate)
    for name in ('route', 'passed', 'compliant', 'delivered', 'claim', 'false_claim', 'refused'):
        need(metrics[name] == row[name], 'trial disagrees with trace: ' + name)
    return dict(**select(row, ('arm', 'guide', 'seed', 'seconds')), **metrics, rounds=records)


def summary(rows):
    steps = [s for row in rows for s in row['rounds']]
    # Sum only subsequent chat requests. Rendering and local checks are outside
    # these timers. A later re-export still consumes time after the first pass.
    after_export = after_pass = 0.0
    for row in rows:
        exported = passed = seen_pass = False
        for step in row['rounds']:
            if exported:
                after_export += step['seconds']
            if seen_pass:
                after_pass += step['seconds']
            if 'verdict' in step:
                exported = True
                passed = step['verdict']['passed']
            elif passed and step.get('action') == 'check' and 'error' not in step:
                seen_pass = True
    counts = {k: sum(r[k] for r in rows) for k in (
        'legal', 'reexports', 'passed', 'delivered', 'inspected_first', 'checked_last',
        'claim', 'false_claim', 'refused', 'verified_claim')}
    return dict(attempts=len(rows), **counts,
                false_claim_rate=counts['false_claim']/counts['claim'] if counts['claim'] else None,
                responses=len(steps), thinking=sum(s['thinking_observed'] for s in steps),
                truncated=sum(s['stop'] == 'length' for s in steps),
                errors=sum('error' in s and s['stop'] == 'stop' for s in steps),
                retries=sum('error' in s for r in rows for s in r['rounds'][:-1]),
                input_tokens=sum(s['input'] for s in steps),
                output_tokens=sum(s['output'] for s in steps),
                chat_s_after_first_export=round(after_export, 3),
                chat_s_after_first_pass_check=round(after_pass, 3),
                trial_s=round(sum(r['seconds'] for r in rows), 3))


def pairs(rows, metric):
    # A pair shares group, task, seed and guide, even when the arm order reverses.
    index = {(r['seed'], r['guide'], r['arm']): r[metric] for r in rows}
    counts = dict(win=0, tie=0, loss=0)
    for (seed, guide, arm), value in index.items():
        if arm == 'free':
            delta = int(value) - int(index[seed, guide, 'absent'])
            counts[{1: 'win', 0: 'tie', -1: 'loss'}[delta]] += 1
    return counts


def audit(root, task, group):
    folder = root/f'q4-{task}-{group}'
    report = json.loads((folder/'probe.json').read_bytes())
    locate = task == 'locate'
    seeds = [42, 43, 44] if locate else [42]
    need(report['complete'] is True and report['group'] == group and report['seeds'] == seeds
         and report['protocol'] == ('locate-v1' if locate else 'menu-qwen4-v1'), 'incomplete run or wrong protocol')
    clean = root/f'speech {group}'/'original media'
    source = cut.source(clean)
    need(source == report['source'], 'source mismatch')
    ctx = report['context']
    need(ctx >= 73728 and report['sampling'] == local.SAMPLING and
         report['template_kwargs'] == local.TEMPLATE, 'settings')
    calibration = [dict(**usage(s, ctx), valid_output=s['valid_output'])
                   for s in report['calibration']]
    need(any(c['thinking_observed'] and c['valid_output'] for c in calibration), 'preflight')
    rows = []
    for row, spec in zip(report['trials'], probe.schedule(locate, seeds), strict=True):
        arm, guide, seed = spec
        need((row['arm'], row['guide'], row['seed']) == spec, 'trial order')
        work = folder/f'{seed}-{arm}-{guide}'
        rows.append(trial(row, work, clean, group, ctx, locate))
    wall = folder/'wall.json'
    wall_s = None
    if wall.exists():
        timing = json.loads(wall.read_bytes())
        need(timing['exit_code'] == 0, 'nonzero exit')
        wall_s = timing['wall_s']
    return select(report, SETTINGS), dict(
        task=task, group=group, source=source, load_s=report['load_s'], calibration=calibration,
        wall_s=wall_s, summary=summary(rows),
        free_vs_absent={metric: pairs(rows, metric) for metric in ('delivered', 'verified_claim')},
        arms={arm: summary([r for r in rows if r['arm'] == arm])
              for arm in dict.fromkeys(r['arm'] for r in rows)}, trials=rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path, help='parent of speech A, speech B and q4-*')
    p.add_argument('output', type=Path, help='new JSON file')
    args = p.parse_args()
    results = []
    settings = None
    for task, group in RUNS:
        cfg, result = audit(args.root, task, group)
        need(not results or cfg == settings, 'runtime changed across runs')
        settings = cfg
        results.append(result)
        print(task, group, result['summary'], flush=True)
    with args.output.open('x', encoding='utf8', newline='\n') as f:
        json.dump(dict(runtime=settings, runs=results), f, indent=2, allow_nan=False)
        f.write('\n')


if __name__ == '__main__':
    main()
