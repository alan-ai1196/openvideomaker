# Only the preparation step needs network access. Run from PowerShell 7.
$ErrorActionPreference = "Stop"
$python = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '.venv/Scripts/python.exe')).Path
$base = Join-Path $PSScriptRoot '.research/wasi'
New-Item -ItemType Directory -Force -Path $base | Out-Null

function Get-VerifiedHandoffArchive([string]$File, [string]$Url, [string]$Digest) {
    $path = Join-Path $base $File
    if (!(Test-Path -LiteralPath $path)) {
        Invoke-WebRequest -Uri $Url -OutFile $path -TimeoutSec 180
    }
    if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $Digest) {
        throw "Unexpected checksum for $File"
    }
}

Get-VerifiedHandoffArchive 'python.zip' `
    'https://github.com/brettcannon/cpython-wasi-build/releases/download/v3.15.3/python-3.15.3-wasi_sdk-33.zip' `
    '5c16423350e8ea3fc91d197ba17a3bff79e3ff17e4378c8e47f8f69be277ae09'
Get-VerifiedHandoffArchive 'core.tgz' `
    'https://registry.npmjs.org/@ffmpeg/core/-/core-0.12.10.tgz' `
    'd00089ce82e1bdf637ddbe42e0c3d41a1ba8cf4c9e825e7fa4d0bb970e844bd4'

Push-Location -LiteralPath $base
try {
    if (!(Test-Path -LiteralPath 'python.wasm')) {
        tar -xf python.zip lib python.wasm LICENSE
        if ($LASTEXITCODE) { throw 'CPython extraction failed' }
    }
    if (!(Test-Path -LiteralPath 'package/dist/umd/ffmpeg-core.wasm')) {
        tar -xf core.tgz package/dist/umd/ffmpeg-core.js package/dist/umd/ffmpeg-core.wasm
        if ($LASTEXITCODE) { throw 'Media extraction failed' }
    }
    uv pip install --python $python --only-binary :all: 'wasmtime==51.0.0'
    if ($LASTEXITCODE) { throw 'Wasmtime installation failed' }
} finally {
    Pop-Location
}
