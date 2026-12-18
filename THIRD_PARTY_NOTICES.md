# External tools

This branch contains original experiment code and no bundled runtimes, models, fonts or media. The code is Apache-2.0, see LICENSE. The experiments use separately installed Python (PSF), PowerShell (MIT), Windows speech and fonts (Microsoft system components), FFmpeg and FFprobe (licensing depends on build, including GPL components such as x264). Nothing here grants redistribution rights to those tools or their outputs.

Optional independent comparisons use MakeMyClip/editor 0.7.7 (MIT). The first-round report records a local Inkling 2 Mini run. That model is retired. The current probe uses a separately installed Qwen4 checkpoint and a compatible local llama.cpp runtime. Check the actual checkpoint and runtime notices for their terms. No model weights are distributed here. Source links in the research notes do not incorporate third-party code.

The isolated handoff experiment uses separately installed [CPython for WASI](https://github.com/brettcannon/cpython-wasi-build), [Wasmtime](https://github.com/bytecodealliance/wasmtime-py), [Node.js](https://nodejs.org/) and [ffmpeg.wasm](https://github.com/ffmpegwasm/ffmpeg.wasm). Its media core includes third-party codecs. Consult the build and upstream notices before redistribution. The setup script leaves the downloaded runtimes outside Git.
