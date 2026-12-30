# 自分で作った FFmpeg を使って ffpyplayer をソースからビルドし、インストールする。
param([Parameter(Mandatory)][string]$Work)
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $true
$v = @{}
Get-Content "$PSScriptRoot/versions.env" | ForEach-Object { $k, $val = $_ -split "=", 2; $v[$k] = $val }
$root = (Resolve-Path .).Path

Set-Location $Work
curl.exe -sSfLO "https://github.com/libsdl-org/SDL/releases/download/release-$($v.SDL_VERSION)/SDL2-devel-$($v.SDL_VERSION)-VC.zip"
7z x -y "SDL2-devel-$($v.SDL_VERSION)-VC.zip" | Out-Null
Rename-Item "SDL2-$($v.SDL_VERSION)" SDL2
New-Item -ItemType Directory SDL2/bin, SDL2/include/SDL2 | Out-Null
Copy-Item SDL2/lib/x64/*.dll SDL2/bin
Copy-Item SDL2/lib/x64/*.lib SDL2/lib
Copy-Item SDL2/include/*.h SDL2/include/SDL2
Copy-Item SDL2/LICENSE.txt licenses/SDL2-zlib.txt

git clone -q --depth 1 -b $v.FFPYPLAYER_TAG -c core.autocrlf=false https://github.com/matham/ffpyplayer
git -C ffpyplayer archive --format=tar.gz -o "$Work/sources/ffpyplayer-$($v.FFPYPLAYER_TAG).tar.gz" HEAD
Copy-Item ffpyplayer/COPYING licenses/ffpyplayer-LGPL-3.txt

$env:FFMPEG_ROOT = "$Work/ffmpeg"
$env:SDL_ROOT = "$Work/SDL2"
$env:USE_SDL2_MIXER = "0"
$env:CONFIG_POSTPROC = "0"
$pillow = Get-Content "$root/requirements.txt" | Where-Object { $_ -like "Pillow==*" }
python -m pip install $pillow "cython~=3.0.11" setuptools wheel pyinstaller==6.22.3
python -m pip wheel ./ffpyplayer --no-deps --no-build-isolation -w wheels
python -m pip install (Get-ChildItem wheels/*.whl).FullName --no-deps

Copy-Item (python -c "import sys, pathlib; print(pathlib.Path(sys.base_prefix, 'LICENSE.txt'))") licenses/Python.txt
# Windows 版 Python の LICENSE.txt には Tcl/Tk と Microsoft ランタイムの条件も含まれる。欠けたら止める
foreach ($word in "Microsoft Distributable Code", "Tcl", "Tk") {
    if (-not (Select-String -Path licenses/Python.txt -SimpleMatch -CaseSensitive $word -Quiet)) {
        throw "licenses/Python.txt に $word の記載がありません"
    }
}
$dist = python -c "import importlib.metadata as m; print(m.distribution('pillow').locate_file(''))"
# -File がないと dist-info/licenses フォルダ自体が選ばれ、本文が入らない
Get-ChildItem "$dist/pillow-*.dist-info" -Recurse -File -Filter LICENSE* | Select-Object -First 1 |
    Copy-Item -Destination licenses/Pillow.txt
if (-not (Test-Path licenses/Pillow.txt -PathType Leaf)) { throw "Pillow のライセンスがありません" }
Set-Location $root
