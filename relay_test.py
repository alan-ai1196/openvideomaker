"""Run a real browser + fresh CLI processes, a file-only comparison, and adverse callbacks."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time

from playwright.sync_api import sync_playwright

import handoff
from cut import digest

HERE = Path(__file__).resolve().parent


def cli(script, *args):
    return subprocess.check_output([sys.executable, HERE/script, *map(str, args)], timeout=45)


def command(op, key, base, actor='fixture', **kw):
    return dict(op=op, id=key, base=base, actor=actor, **kw)


def request(job, version, actor='script'):
    return command('request', job, version, actor, job=job, target='line-2', scope='speech',
                   line='Nova Mini，续航十八小时。', model='offline-fixture-v1', cap_usd=0)


def fault_tests(project, work):
    work.mkdir()
    for name in ('relay.sqlite', 'media.json', 'revised.wav'):
        shutil.copyfile(project/name, work/name)
    log = {}

    def send(cmd):
        return handoff.apply(work, cmd)

    def reject(key, cmd):
        try:
            send(cmd)
        except ValueError as e:
            log[key] = str(e)
            return
        raise AssertionError('unexpected acceptance '+key)

    before = handoff.apply(work)
    base = before['version']
    delayed = request('delayed', base)
    send(delayed)  # process loses the acknowledgement
    replay = send(delayed)
    assert replay['replay'] and replay['state']['jobs']['delayed']['submissions'] == 1
    log['lost_ack_submits'] = 1
    reject('rebound', dict(delayed, target='shot-2'))
    reject('missing_model', dict(request('unsupported', base), model='full-video-only'))
    reject('no_local_edit', dict(request('scope', base), scope='full'))
    reject('unknown_control', dict(request('control', base), newVoice='other'))
    reject('over_budget', dict(request('expensive', base), cap_usd=1))
    send(command('unknown', 'unknown', base, job='delayed'))
    reject('unknown_bill', request('retry', base))
    send(command('reconcile', 'look-up', base, job='delayed'))
    send(request('stop', base))
    send(command('cancel', 'cancel', base, job='stop'))
    send(command('receive', 'late-cancel', base, job='stop', take='revised'))
    assert not handoff.apply(work)['jobs']['stop']['received']
    log['cancelled'] = True
    send(command('external', 'nle', base, 'external', frame=134))
    reply = command('receive', 'late', base, job='delayed', take='revised')
    send(reply)
    assert send(reply)['replay']
    send(dict(reply, id='duplicate-delivery'))
    reject('stale', command('trim', 'old-trim', base, 'human', frame=125))
    reject('late_adoption', command('adopt', 'old-job', base+1, 'human', job='delayed', take='revised'))
    final = handoff.apply(work)
    assert final['version'] == base+1 and final['cut'] == 134 and final['bg'] == 'B'
    assert len(final['jobs']['delayed']['received']) == 1
    log.update(external_cut=final['cut'], delayed_count=1, project_changes=final['version']-base)
    return log


def browser_test(root, report):
    with handoff.panel(root) as server, sync_playwright() as pw:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(channel='chrome', headless=True)
        page = browser.new_page(viewport={'width': 1440, 'height': 960})
        errors, trace = [], []
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        page.on('response', lambda r: errors.append(str(r.status)) if r.status >= 400 else None)
        started = time.perf_counter()

        def ready():
            page.wait_for_function('!pending && player.readyState>=2', timeout=15000)
            msg = page.locator('#note').inner_text()
            if '未能完成' in msg:
                raise AssertionError(msg)

        def step(selector):
            t = time.perf_counter()
            page.locator('#'+selector).click(timeout=5000)
            ready()
            trace.append([selector, round(time.perf_counter()-t, 4)])

        page.goto(f'http://127.0.0.1:{server.server_port}/')
        ready()
        report['open_s'] = round(time.perf_counter()-started, 3)
        for action in ['make', 'pickC', 'pickB', 'fav', 'adopt']:
            step(action)
        bar = page.locator('#inpoint').bounding_box()
        # Chrome's thumb has an 8 px radius.
        t = time.perf_counter()
        page.mouse.click(bar['x']+8+(bar['width']-16)*.20, bar['y']+bar['height']/2)
        ready()
        trace.append(['cut', round(time.perf_counter()-t, 3)])
        report['first_round_s'] = round(time.perf_counter()-started, 3)
        state = json.loads(cli('handoff.py', root, 'status'))['state']
        assert (state['bg'], state['cut'], state['version'], state['voice']) == ('B', 130, 2, 'original')
        assert state['favorites'] == ['B'] and state['jobs']['scenes']['count'] == 3
        before = digest(root/'B-130-original'/'master.mkv')
        t = time.perf_counter()
        for cmd in [request('words', 2), command('receive', 'returned', 2, job='words', take='revised')]:
            cli('handoff.py', root, 'act', json.dumps(cmd))
        assert handoff.apply(root)['voice'] == 'original'
        report['cli_s'] = round(time.perf_counter()-t, 3)
        t = time.perf_counter()
        step('refresh')
        step('old')
        page.wait_for_function('player.currentTime>6.12 && !player.paused')
        step('new')
        page.wait_for_function('player.currentTime>6.12 && !player.paused')
        step('mix')
        page.wait_for_function('!solo.paused && player.muted')
        step('mix')
        step('useVoice')
        assert handoff.apply(root)['voice'] == 'revised'
        step('undo')
        assert handoff.apply(root)['voice'] == 'original'
        assert digest(root/'B-130-original'/'master.mkv') == before
        step('new')
        step('useVoice')
        page.evaluate('player.pause()')
        page.reload()
        ready()
        page.wait_for_function('!player.seeking')
        assert page.locator('#version').inner_text() == 'v5'
        page.locator('#play').click()
        page.wait_for_function('!player.paused && player.currentTime>6.12')
        page.locator('#play').click()
        page.wait_for_function('player.paused')
        page.mouse.move(2, 2)
        step('export')
        report['revision_s'] = round(time.perf_counter()-t, 3)
        page.mouse.move(2, 2)
        page.wait_for_timeout(850)
        report['contrast'] = page.evaluate("""() => {
          const l = s => getComputedStyle(document.querySelector(s));
          function lum(c) {
            const [r,g,b] = c.match(/\\d+/g).slice(0,3).map(x => x/255).map(x => x<=.04045 ? x/12.92 : ((x+.055)/1.055)**2.4);
            return .2126*r+.7152*g+.0722*b
          }
          return ['body','#export'].map(s=>{
            const a=lum(l(s).color), b=lum(l(s).backgroundColor);
            return Math.round(100*(Math.max(a,b)+.05)/(Math.min(a,b)+.05))/100
          })
        }""")
        assert min(report['contrast']) >= 4.5 and not page.evaluate("player.seeking")
        page.locator('#export').hover()
        assert page.locator('#export').evaluate("e=>getComputedStyle(e).backgroundColor") == 'rgb(156, 61, 32)'
        page.mouse.move(2, 2)
        for width, height in [(1440, 960), (390, 844)]:
            page.set_viewport_size(dict(width=width, height=height))
            assert page.evaluate('document.body.scrollWidth<=innerWidth')
            assert page.locator('.brand').evaluate("""img =>
                img.complete && img.naturalWidth === 1182 && img.naturalHeight === 260 &&
                Math.abs(img.width * 260 / 1182 - img.height) < 1""")
            page.screenshot(path=str(root.parent/f'panel-{width}.png'), full_page=True)
        report.update(browser=browser.version, actions=trace, errors=errors)
        browser.close()
        server.shutdown()
        assert not errors, errors


def main(out):
    begin = time.perf_counter()
    out.mkdir(parents=True, exist_ok=False)
    root = out/'project files'
    handoff.init(root)
    report = dict(prep_s=round(time.perf_counter()-begin, 4))
    # Off-the-shelf handoff baseline, no database, app, or API consumed.
    t = time.perf_counter()
    for version, voice in enumerate(('original', 'revised'), 1):
        sheet = out/f'handoff-{version}.json'
        sheet.write_text(json.dumps(dict(bg='B', cut=130, voice=voice)))
        cli('sample.py', root, sheet, out/f'plain-{version}')
        report[f'file_v{version}_s'] = round(time.perf_counter()-t, 3)
        t = time.perf_counter()
    report['plain'] = json.loads(cli('handoff_check.py', root, out/'plain-2'))
    browser_test(root, report)
    # Close the entire UI process boundary. Re-open and export in a fresh process.
    export = json.loads(cli('handoff.py', root, 'export'))
    report['relay'] = json.loads(cli('handoff_check.py', root))
    assert report['relay']['mp4'] == report['plain']['mp4'] == export['sha256']
    report['faults'] = fault_tests(root, out/'fault copy')
    report['total_s'] = round(time.perf_counter()-begin, 3)
    assert report['total_s'] < 120
    (out/'relay.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    main(p.parse_args().directory.resolve())
