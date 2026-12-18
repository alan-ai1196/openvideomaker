// Only this fixed bootstrap runs in Node. FFmpeg receives argv and a private MEMFS.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const core = process.argv[2];
globalThis.fetch = globalThis.WebSocket = globalThis.XMLHttpRequest = undefined;
globalThis.self = {location: {href: 'file:///guest/ffmpeg-core.js'}};
const init = require(path.join(core, 'ffmpeg-core.js'));

async function run() {
  const {tool, args, files} = JSON.parse(fs.readFileSync(0, 'utf8'));
  const wasmBinary = fs.readFileSync(path.join(core, 'ffmpeg-core.wasm'));
  const engine = await init({wasmBinary, locateFile: n => n});
  for (const [name, data] of Object.entries(files)) {
    engine.FS.writeFile(name, Buffer.from(data, 'base64'));
  }
  let log = '';
  engine.setLogger(({message}) => {
    if (log.length < 16000) log += message.slice(0, 16000 - log.length) + '\n';
  });
  engine.setTimeout(8000);
  // 0.12.10 discards the return value of ffprobe's main when it does not call exit().
  const main = engine._ffprobe;
  let status;
  engine._ffprobe = (...argv) => (status = main(...argv));
  const ret = tool === 'ffprobe' ? engine.ffprobe(...args) : engine.exec(...args);
  const code = ret === -1 && Number.isInteger(status) ? status : ret;
  if (code === 0) log = log.replace(/Aborted\(\)\n$/, '');
  let bytes = '';
  if (engine.FS.analyzePath('preview.bin').exists && engine.FS.stat('preview.bin').size <= 2097152) {
    bytes = Buffer.from(engine.FS.readFile('preview.bin')).toString('base64');
  }
  process.stdout.write(JSON.stringify({code, log, bytes}));
}
run().catch(() => { process.exitCode = 1; });
