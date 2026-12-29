# Windows x64. Optional per-user install, no administrator rights or permanent service.
param([switch]$HuggingFace)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$root = Join-Path $env:LOCALAPPDATA "RoundScope\Coach"
New-Item -ItemType Directory -Force -Path $root | Out-Null

function Get-VerifiedCoachFile([string]$Name, [string]$Source, [string]$Digest) {
    $dest = Join-Path $root $Name
    if (Test-Path -LiteralPath $dest) {
        if ((Get-FileHash -LiteralPath $dest -Algorithm SHA256).Hash -ne $Digest) {
            throw "Unrecognized file at $dest. Move it aside before reinstalling."
        }
        return $dest
    }
    $part = "$dest.download"
    if (!(Test-Path -LiteralPath $part) -or (Get-FileHash -LiteralPath $part -Algorithm SHA256).Hash -ne $Digest) {
        Write-Host "Downloading $Name ..."
        Invoke-WebRequest -UseBasicParsing -Uri $Source -OutFile $part
        if ((Get-FileHash -LiteralPath $part -Algorithm SHA256).Hash -ne $Digest) {
            throw "SHA-256 mismatch for $Name. The download was not installed."
        }
    }
    Move-Item -LiteralPath $part -Destination $dest
    return $dest
}

$zip = Get-VerifiedCoachFile 'vulkan.zip' `
    'https://github.com/ggml-org/llama.cpp/releases/download/b13801/llama-b13801-bin-win-vulkan-x64.zip' `
    '302b14a070213d5d51ffa39feb1ca55e1036f3a86ca02278d364af42b5b481a1'
$model = 'Qwen3.5-9B-Q4_K_M.gguf'
$source = 'https://modelscope.cn/models/unsloth/Qwen3.5-9B-GGUF/resolve/master/Qwen3.5-9B-Q4_K_M.gguf'
if ($HuggingFace) {
    $source = 'https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/resolve/3885219b6810b007914f3a7950a8d1b469d598a5/Qwen3.5-9B-Q4_K_M.gguf'
}
Get-VerifiedCoachFile $model $source '03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8' | Out-Null
$bin = Join-Path $root "llama-b13801"
Expand-Archive -LiteralPath $zip -DestinationPath $bin -Force
if (!(Test-Path -LiteralPath (Join-Path $bin "llama-server.exe"))) { throw 'Missing llama-server' }
Write-Host "RoundScope AI coach is installed in $root. Open a replay and select AI coach."
