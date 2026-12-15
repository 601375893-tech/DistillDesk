# Third-party notices

Three components in the local [Galaxy UI package](vendor/galaxy-ui) are adapted from [Uiverse Galaxy](https://github.com/uiverse-io/galaxy/tree/adbd2adde0a299a3956ea288fb444ec01891ca41). They retain the upstream [MIT license](vendor/galaxy-ui/LICENSE), copyright © 2023 Uiverse.io.

| Author | Original | Use |
| --- | --- | --- |
| AKHILJITH-VN | [curly-lionfish-0](https://uiverse.io/AKHILJITH-VN/curly-lionfish-0) | Import action |
| Ali-Tahmazi99 | [curly-insect-62](https://uiverse.io/Ali-Tahmazi99/curly-insect-62) | Card treatment |
| Cksunandh | [purple-zebra-43](https://uiverse.io/Cksunandh/purple-zebra-43) | File selection |

The colors, sizing and interactions are adapted for this project. The generated [browser stylesheet](web/galaxy.css) includes the license. No remote script loads these components.

## macOS desktop archive

The Apple Silicon 0.10.0 desktop archive bundles the following components under
`DistillDesk.app/Contents/Resources/`. The project MIT license does not replace
their licenses.

- **CPython 3.12.13** from [python-build-standalone build 20260414](https://github.com/astral-sh/python-build-standalone/releases/tag/20260414).
  The installed Python license is at `python/lib/python3.12/LICENSE.txt`.
  The app uses a reduced standard library, removes site packages, and adjusts
  the library ID and build paths in the staged runtime for relocation.
- **Runtime dependencies**. The [license files](desktop/licenses/) are also
  included under `python/licenses/`. They cover CPython, bzip2, libffi,
  libmpdec, Expat, OpenSSL, liblzma, SQLite, libuuid, and notices associated
  with the system libedit, ncurses and zlib libraries. The notices were taken
  from the full archive's `python/licenses/` using its `PYTHON.json` metadata.
  This build uses OpenSSL 3 and the system zlib. The upstream metadata also
  references the earlier OpenSSL license, included for completeness.
  The upstream metadata archive is
  `cpython-3.12.13+20260414-aarch64-apple-darwin-pgo+lto-full.tar.zst`
  (SHA-256 `612b1af85f33fe57351c0e8e40677c95d9ef63774c1f13ae8054c59c785a84ca`).
- **[pypdf 6.10.2](https://pypi.org/project/pypdf/6.10.2/)** for extracting text
  from PDFs. The BSD license is at `app/pypdf/LICENSE` in builds made with
  `--pdf`. Source users install this optional dependency separately.

The [media adapters](docs/media.md) require separate tools. No third-party
model weights or transcription credentials are bundled with the app.
