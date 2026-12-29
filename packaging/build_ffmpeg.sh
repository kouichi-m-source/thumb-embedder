#!/usr/bin/env bash
# MSYS2 (MINGW64) で、GPL 部分を含まない FFmpeg を作る。
# 使い方: build_ffmpeg.sh <作業フォルダ>
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
source <(tr -d '\r' < "$here/versions.env")
work="$(cygpath -u "$1")"
mkdir -p "$work/sources" "$work/licenses"
cd "$work"

git clone -q --depth 1 -b "$DAV1D_TAG" https://github.com/videolan/dav1d
git clone -q --depth 1 -b "$FFMPEG_TAG" -c core.autocrlf=false https://github.com/FFmpeg/FFmpeg ffmpeg-src

meson setup dav1d/build dav1d --prefix="$work/deps" --libdir=lib --default-library=static \
  --buildtype=release -Denable_tools=false -Denable_tests=false
ninja -C dav1d/build install

cd ffmpeg-src
PKG_CONFIG_PATH="$work/deps/lib/pkgconfig:/mingw64/lib/pkgconfig" ./configure \
  --prefix="$work/ffmpeg" --arch=x86_64 --target-os=mingw32 \
  --enable-shared --disable-static --disable-autodetect --disable-network \
  --disable-doc --disable-debug --disable-ffplay \
  --enable-w32threads --enable-zlib --enable-libdav1d \
  --pkg-config=pkg-config --pkg-config-flags=--static --extra-ldflags=-static
grep -q '#define CONFIG_GPL 0' config.h
grep -q '#define CONFIG_NONFREE 0' config.h
make -j"$(nproc)"
make install
git archive --format=tar.gz -o "$work/sources/ffmpeg-$FFMPEG_TAG.tar.gz" HEAD
cp COPYING.LGPLv2.1 "$work/licenses/FFmpeg-LGPL-2.1.txt"
cp LICENSE.md "$work/licenses/FFmpeg-LICENSE.md"
cd ..

# MSVC でのリンク用 .lib は lib フォルダに置く(bin は丸ごと wheel に入る)
find ffmpeg/bin -name '*.lib' -exec mv {} ffmpeg/lib/ \;
ls ffmpeg/bin ffmpeg/lib

# MinGW や追加の DLL に依存していないことを確認する
if objdump -p ffmpeg/bin/*.dll ffmpeg/bin/*.exe | grep -iE 'DLL Name: (libgcc|libwinpthread|libstdc|libdav1d|zlib1)'; then
  echo "同梱していない DLL への依存があります" >&2
  exit 1
fi

git -C dav1d archive --format=tar.gz -o "$work/sources/dav1d-$DAV1D_TAG.tar.gz" HEAD
cp dav1d/COPYING "$work/licenses/dav1d-BSD.txt"
for name in zlib winpthreads; do
  if [ -d "/mingw64/share/licenses/$name" ]; then
    cp -r "/mingw64/share/licenses/$name" "$work/licenses/$name"
  fi
done
