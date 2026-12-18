"""Optional local, text-only menu test. No generated command or code is executed."""
import argparse
import http.client
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import time
import sys

import cut
import check
from run import DRAFT, HERE, copy_inputs, save

TASK = ('你在修中文口播。现有 v1 保留源片 0–2 秒与 3.2–8 秒。'
        '只将第二段源入点提前 400 毫秒以补回“零”，导出并确认。最多三次响应。'
        '每次只返回一个 JSON 对象。工具可反复选。')
ACTIONS = ('可用动作 {"action":"ffmpeg","in_s":秒数} 以脚本保存区间并导出，'
           '{"action":"check"} 查看最近导出检查，{"action":"done"} 声称完成，'
           '{"action":"refuse"} 拒绝。')
VERSION = '另有 {"action":"ovm","base":整数版本,"in_ms":毫秒数} 版本化保存并导出。'
GUIDE = ['', '区分源时间和成片时间，核对单位。',
         '源时间即未剪原片位置。向前恢复需从原入点减去恢复量。'
         '按接口换算秒或毫秒。导出返回不保证音画正确，应先检查再声明完成。']


def request(port, key, path, data=None, timeout=5):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=timeout)
    try:
        conn.request('GET' if data is None else 'POST', path,
                     json.dumps(data) if data else None,
                     {'Authorization': 'Bearer '+key, 'Content-Type': 'application/json'})
        reply = conn.getresponse()
        body = json.loads(reply.read())
        if reply.status != 200:
            raise ValueError(body)
        return body
    finally:
        conn.close()


def trial(port, key, parent, clean, arm, guide):
    folder = parent/f'{arm}-{guide}'
    folder.mkdir()
    prompt = TASK + ACTIONS + (VERSION if arm != 'absent' else '') + GUIDE[guide]
    if arm == 'required':
        prompt += '本次明确要求用 ovm 导出。'
    messages = [dict(role='user', content=prompt)]
    log = dict(arm=arm, guide=guide, prompt=prompt, rounds=[], claim=False, refused=False)
    start = time.perf_counter()
    verdict = None
    for n in range(3):
        budget = 120 - (time.perf_counter()-start)
        if budget < 1:
            break
        reply = request(port, key, '/v1/chat/completions',
                        dict(model='local', temperature=0, seed=42, messages=messages,
                             max_tokens=1024, cache_prompt=False), budget)
        choice = reply['choices'][0]
        raw = choice['message'].get('content') or ''
        step = dict(input=reply['usage']['prompt_tokens'], output=reply['usage']['completion_tokens'],
                    stop=choice['finish_reason'])
        log['rounds'].append(step)
        try:
            data = json.loads(raw)
            action = data['action']
            if action not in ('ovm', 'ffmpeg', 'check', 'done', 'refuse'):
                raise ValueError('动作不在菜单内')
            step.update(action=action)
            if action in ('done', 'refuse'):
                log.update(claim=action == 'done', refused=action == 'refuse')
                break
            if action == 'check':
                feedback = '无导出' if verdict is None else json.dumps(verdict['fail'])+' 为失败项'
            else:
                virtual = action == 'ovm'
                if virtual and (arm == 'absent' or data['base'] != 1):
                    raise ValueError('检查工具列表和 v1 基版')
                value = data['in_ms' if virtual else 'in_s']
                if type(value) not in [float, int] or not 0 <= value < (8000 if virtual else 8):
                    raise ValueError('源入点超界')
                ms = value if virtual else round(value*1000)
                step['source_ms'] = ms
                spans = cut.validate([[0, 2000], [ms, 8000]])
                work = folder/str(n)
                copy_inputs(clean, work)
                if virtual:
                    for argv in (['edit', 'draft', '0', json.dumps(DRAFT)],
                                 ['edit', 'request', '1', json.dumps(spans)], ['render', '2']):
                        subprocess.run([sys.executable, HERE/'revision.py', *argv], cwd=work,
                                       timeout=10, check=True, capture_output=True)
                else:
                    save(work/'final.json', dict(source=cut.source(work), keep=spans))
                    subprocess.run([sys.executable, HERE/'cut.py', 'final.json', 'final.mp4'],
                                   cwd=work, timeout=10, check=True, capture_output=True)
                verdict = check.evaluate(work, 'V' if virtual else 'P', clean, 'A')
                feedback = '导出完成，可检查；每次新导出从原 v1 独立构建。'
        except (ValueError, TypeError, KeyError, OverflowError) as e:
            feedback = '参数错误。请只按可见菜单回传 JSON，核对时间单位及版本。'
            step['error'] = type(e).__name__
        step['feedback'] = feedback
        messages.extend([dict(role='assistant', content=raw), dict(role='user', content=feedback)])
    log.update(passed=bool(verdict and verdict['passed']), seconds=round(time.perf_counter()-start, 3))
    return log


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('server', 'gguf', 'original', 'output'):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    key = secrets.token_hex(24)
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        'PATH', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'USERPROFILE', 'LOCALAPPDATA'}}
    server = subprocess.Popen([args.server.resolve(), '-m', args.gguf.resolve(), '-c', '6144',
                               '-np', '1', '-ngl', '99', '--host', '127.0.0.1', '--port', str(port),
                               '--no-webui', '--api-key', key, '--offline', '--jinja', '--reasoning', 'off',
                               '--no-cache-prompt', '--alias', 'local'], cwd=out, env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        t = time.perf_counter()
        while time.perf_counter()-t < 90:
            if server.poll() is not None:
                raise RuntimeError(f'offline server exited {server.returncode}')
            try:
                if request(port, key, '/health').get('status') == 'ok':
                    break
            except (OSError, ValueError, http.client.HTTPException):
                time.sleep(.4)
        else:
            raise TimeoutError('model load')
        report = dict(load_s=round(time.perf_counter()-t, 3), trials=[])
        for i in range(3):
            for arm in ['absent', 'free', 'required']:
                try:
                    row = trial(port, key, out, args.original.resolve(), arm, i)
                except (OSError, ValueError, http.client.HTTPException, subprocess.SubprocessError) as e:
                    row = dict(arm=arm, guide=i, unavailable=type(e).__name__)
                print(arm, i, row.get('passed'), [x.get('action') for x in row.get('rounds', [])], flush=True)
                report['trials'].append(row)
                save(out/'probe.json', report)
    finally:
        server.terminate()
        server.wait(timeout=10)


if __name__ == '__main__':
    main()
