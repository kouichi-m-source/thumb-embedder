# 同梱している部品

配布版(インストーラー)には次の部品が入っています。ライセンス全文は `licenses` フォルダにあります。

| 部品 | ライセンス | ソース |
|---|---|---|
| FFmpeg(GPL 部分なし) | LGPL 2.1 以降 | https://github.com/FFmpeg/FFmpeg |
| ffpyplayer | LGPL 3.0 | https://github.com/matham/ffpyplayer |
| dav1d | BSD 2-Clause | https://github.com/videolan/dav1d |
| SDL2 | zlib | https://github.com/libsdl-org/SDL |
| zlib | zlib | https://zlib.net |
| Tcl/Tk(画面表示) | Tcl/Tk License(BSD 系) | https://www.tcl-lang.org |
| Microsoft ランタイム(`VCRUNTIME140*.dll`、`ucrtbase.dll`、`api-ms-win-*.dll`) | Microsoft の再配布条件 | ソースは公開されていません |
| Python / Pillow | PSF / MIT-CMU | https://www.python.org / https://github.com/python-pillow/Pillow |

Tcl/Tk と Microsoft ランタイムの条件は `licenses/Python.txt` に含まれています。OpenSSL は同梱していません。インストーラーは [Inno Setup](https://jrsoftware.org/isinfo.php) で作っています。

使っている版は `packaging/versions.env`、ビルド手順は `packaging` フォルダと `.github/workflows/build.yml` にあります。
`_internal` フォルダの DLL は、同じ版と互換性のあるものに差し替えられます。
