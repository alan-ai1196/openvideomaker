"""Local Qwen4 only. No remote URL, model hub, or fallback route."""
import hashlib
import http.client
import json
import os
import re
import secrets
import socket
import subprocess
import time
from contextlib import contextmanager

MAX_OUTPUT = 65_536
DEFAULT_CTX = 131_072
ALIAS = 'ovm-local-qwen4'
# Qwen4 thinking recipe. llama.cpp calls repetition_penalty repeat_penalty.
SAMPLING = dict(temperature=1.0, top_p=0.95, top_k=20, min_p=0.0,
                presence_penalty=0.0, repeat_penalty=1.0, reasoning_effort='high',
                max_tokens=MAX_OUTPUT, cache_prompt=False)
TIMEOUT = 21_600  # per inference, not per trial
TEMPLATE = dict(reasoning_effort='high', preserve_thinking=True)


class Incompatible(RuntimeError):
    """Stop rather than silently evaluating another configuration."""


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def weights(path):
    # Read only the leading GGUF metadata (before tokenizer and tensor data).
    # Never infer identity from the user-supplied filename or server alias.
    with path.open('rb') as stream:
        if stream.read(4) != b'GGUF':
            raise Incompatible('expected local GGUF')
        header = stream.read(2**20)
    ids = []
    for field in (b'general.architecture', b'general.name', b'general.basename'):
        tag = len(field).to_bytes(8, 'little') + field + (8).to_bytes(4, 'little')
        pos = header.find(tag)
        if pos != -1:
            start = pos + len(tag)
            size = int.from_bytes(header[start:start+8], 'little')
            if 0 < size <= 256:
                ids.append(header[start+8:start+8+size].decode('utf8'))
    family = ' '.join(ids).lower()
    if (not re.search(r'qwen[ _.-]*4(?![0-9])', family)
            or re.search(r'inkling|ink2|mmproj|projector', family)):
        raise Incompatible('Qwen4 identity not established from GGUF metadata')
    split = re.fullmatch(r'(.+)-(\d{5})-of-(\d{5})(\.gguf)', path.name, re.I)
    parts = [path]
    if split:
        prefix, first, total, ext = split.groups()
        if first != '00001' or not 1 <= int(total) <= 1024:
            raise Incompatible('supply first GGUF shard')
        parts = [path.with_name(f'{prefix}-{i:05}-of-{total}{ext}')
                 for i in range(1, int(total)+1)]
    return dict(identity=ids, sha256=[sha256(p) for p in parts])


def command(server, path, ctx, port, key):
    if ctx < MAX_OUTPUT + 8192:
        raise Incompatible('insufficient input headroom')
    return [str(server), '-m', str(path), '-c', str(ctx), '-np', '1',
            '-n', str(MAX_OUTPUT), '--timeout', str(TIMEOUT),
            '--host', '127.0.0.1', '--port', str(port), '--no-webui', '--api-key', key,
            '--offline', '--jinja', '--reasoning', 'on', '--reasoning-effort', 'high',
            '--reasoning-format', 'deepseek', '--no-context-shift',
            '--no-cache-prompt', '--alias', ALIAS]


class Local:
    def __init__(self, port, key):
        self.port, self.key = port, key

    def request(self, path, data=None, timeout=120):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=timeout)
        try:
            conn.request('GET' if data is None else 'POST', path,
                         json.dumps(data) if data is not None else None,
                         {'Authorization': 'Bearer '+self.key, 'Content-Type': 'application/json'})
            reply = conn.getresponse()
            if reply.status != 200:
                raise Incompatible(f'{path} HTTP {reply.status}')
            return json.loads(reply.read())
        finally:
            conn.close()

    def inspect(self, ctx):
        props = self.request('/props')
        settings = props['default_generation_settings']
        self.ctx = settings['n_ctx']
        if self.ctx < ctx:
            raise Incompatible('context smaller than requested')
        params = settings.get('params', settings)
        for name in ('n_predict', 'max_tokens'):
            limit = params.get(name)
            if limit is not None and 0 <= limit < MAX_OUTPUT:
                raise Incompatible('output capped by server')
        caps = props.get('chat_template_caps', {})
        if 'high' in caps.get('reasoning_effort_rejected', []):
            raise Incompatible('template rejects high effort')
        template = props.get('chat_template') or ''
        return dict(context=self.ctx, template_sha256=hashlib.sha256(template.encode()).hexdigest(),
                    effort_levels=caps.get('reasoning_effort_levels'), build=props.get('build_info'))

    def complete(self, messages, seed):
        # Count the rendered conversation, including any preserved reasoning.
        body = dict(model=ALIAS, messages=messages, seed=seed, chat_template_kwargs=TEMPLATE,
                    **SAMPLING)
        prompt = self.request('/apply-template', body)['prompt']
        count = len(self.request('/tokenize', dict(content=prompt, add_special=True,
                                                  parse_special=True))['tokens'])
        if count + MAX_OUTPUT > self.ctx:
            raise Incompatible('context budget exhausted before request')
        start = time.perf_counter()
        reply = self.request('/v1/chat/completions', body, TIMEOUT)
        if reply.get('model') != ALIAS:
            raise Incompatible('unexpected model alias')
        choice = reply['choices'][0]
        msg, usage = choice['message'], reply['usage']
        reasoning = msg.get('reasoning_content') or msg.get('reasoning')
        details = usage.get('completion_tokens_details') or {}
        if usage['prompt_tokens'] + MAX_OUTPUT > self.ctx or usage['completion_tokens'] > MAX_OUTPUT:
            raise Incompatible('actual token budget mismatch')
        content = msg.get('content') or ''
        if not isinstance(content, str) or '<think>' in content or '</think>' in content:
            raise Incompatible('reasoning parser mismatch')
        step = dict(input=usage['prompt_tokens'], output=usage['completion_tokens'],
                    stop=choice['finish_reason'], reasoning_tokens=details.get('reasoning_tokens'),
                    thinking_observed=bool(reasoning or details.get('reasoning_tokens')),
                    seconds=round(time.perf_counter()-start, 3))
        # Only transient history goes back to the local server. Never log the message.
        history = dict(role='assistant', content=content)
        if reasoning:
            history['reasoning_content'] = reasoning
        return history, step

    def preflight(self, ctx):
        info = self.inspect(ctx)
        # Simple turns can skip thinking even at high effort. Use two independent,
        # unscored controls before calling the backend unverified.
        controls = ['计算 137 × 29 − 816 ÷ 12 的结果。',
                    '将 1 到 145 中所有能被 3 或 7 整除但不能同时整除的整数相加。']
        checks = []
        for prompt in controls:
            msg, stats = self.complete([dict(role='user', content=prompt +
                                       '最终只返回一个 JSON 对象，唯一字段 answer 为整数。')], 42)
            try:
                obj = json.loads(msg['content'])
                stats['valid_output'] = (stats['stop'] == 'stop' and type(obj) is dict
                                         and set(obj) == {'answer'} and type(obj['answer']) is int)
            except ValueError:
                stats['valid_output'] = False
            checks.append(stats)
            if stats['thinking_observed'] and stats['valid_output']:
                return dict(**info, calibration=checks)
        raise Incompatible('no verified thinking + final JSON on calibration, inspect runtime')


@contextmanager
def launch(server, path, ctx, out):
    meta = dict(model=weights(path), server_sha256=sha256(server), sampling=SAMPLING,
                template_kwargs=TEMPLATE, timeout_s=TIMEOUT)
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    key = secrets.token_hex(24)
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        'PATH', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'USERPROFILE', 'LOCALAPPDATA'}}
    proc = subprocess.Popen(command(server, path, ctx, port, key), cwd=out, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    client = Local(port, key)
    try:
        start = time.perf_counter()
        while time.perf_counter()-start < 600:
            if proc.poll() is not None:
                raise Incompatible(f'offline server exited {proc.returncode}')
            try:
                if client.request('/health', timeout=3).get('status') == 'ok':
                    break
            except (OSError, ValueError, http.client.HTTPException, Incompatible):
                time.sleep(.5)
        else:
            raise TimeoutError('model load')
        meta['load_s'] = round(time.perf_counter()-start, 3)
        meta.update(client.preflight(ctx))
        yield client, meta
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
