# 同梱している部品

配布版(zip)には次の部品が入っています。ライセンス全文は `licenses` フォルダにあります。

| 部品 | ライセンス | ソース |
|---|---|---|
| FFmpeg(GPL 部分なし) | LGPL 2.1 以降 | https://github.com/FFmpeg/FFmpeg |
| ffpyplayer | LGPL 3.0 | https://github.com/matham/ffpyplayer |
| dav1d | BSD 2-Clause | https://github.com/videolan/dav1d |
| SDL2 | zlib | https://github.com/libsdl-org/SDL |
| zlib | zlib | https://zlib.net |
| Python / Pillow | PSF / MIT-CMU | https://www.python.org / https://github.com/python-pillow/Pillow |

使っている版は `packaging/versions.env`、ビルド手順は `packaging` フォルダと `.github/workflows/build.yml` にあります。
`_internal` フォルダの DLL は、同じ版と互換性のあるものに差し替えられます。
