# MineCompanion distribution notices

MineCompanion uses Qt, PySide6 and Shiboken under the GNU Lesser General Public
License version 3. You may replace these shared libraries with compatible
modified versions and reverse engineer the application to debug your changes.

See `REVIEW.txt` and the accompanying notices for the components in this build.
This personal, noncommercial course project uses the permissions of each component.
Its MIT license applies only to the project's own work.

## Finding the notices

On macOS use Show Package Contents and open `Contents/Resources/licenses`.
On Windows use `_internal/licenses` in the installation directory. The adjacent
`sbom.json` is a CycloneDX 1.6 package inventory. `inventory.tsv` lists the
versions, licenses and optional model. It includes the PyInstaller bootloader
and the packages pinned for the runtime. It cannot identify every statically
linked library or prove which code paths are reachable.

- `LICENSE` applies to MineCompanion's own work, including the companion Mod.
  `THIRD_PARTY_NOTICES.md` preserves the original notices for adapted code.
  The project documents the artwork and both independently drawn default skins
  in its [brand notes](https://github.com/Pawvelle/MineCompanion/blob/main/brand/README.md).
  The desktop uses system fonts. No player skin or game screenshot is required.
- `python.txt` and `python-packages.txt` include the interpreter and package
  notices, including the [PyInstaller exception](https://pyinstaller.org/en/stable/license.html).
  The [CPython 3.13.17 license](https://github.com/python/cpython/blob/v3.13.17/LICENSE)
  covers the interpreter. PyInstaller selects modules, compiles Python bytecode
  and relocates native libraries. MineCompanion does not patch CPython source.
  For the unmodified MPL-covered certificate bundle see the
  [certifi 2026.11.20 source distribution](https://pypi.org/project/certifi/2026.11.20/#files)
  and [MPL 2.0 section 3.2](https://www.mozilla.org/en-US/MPL/2.0/#distribution-of-executable-form).
  `native-*.txt` documents extra shared libraries supplied by Conda where applicable.
  For python-build-standalone builds, set `MC_PYTHON_LICENSES` to the absolute
  directory containing the verified matching archive's `PYTHON.json` and
  `LICENSE.*.txt` files. `portable-python.txt` preserves the full notice set,
  including credits for optional modules. `cpython-static.tsv` lists the static
  libraries linked into the interpreter's built-in modules. Multiple modules
  can use the same library. The full build metadata stays outside the app.
- Windows uses the installed Microsoft Visual C++ runtime. Where necessary
  Setup offers Microsoft's original installer directly from Microsoft. See
  [Windows notices](WINDOWS_LICENSES.md) and `windows-python.txt` for the
  interpreter's dependency notices. MineCompanion ships no app-local CRT.
- `node.txt` includes [Node.js 22.23.5](https://github.com/nodejs/node/blob/v22.23.5/LICENSE) and its embedded dependencies. `npm.txt`
  covers the installed production dependency tree, including nested versions.
  `llama.txt` covers [llama.cpp b13065](https://github.com/ggml-org/llama.cpp/releases/tag/b13065).
  `llama-vendors.txt` preserves the license files from the corresponding
  [source tree](https://github.com/ggml-org/llama.cpp/tree/5bc3f57a4c96b5dc1e3537404643a969db190c2e),
  including embedded notices in base64, llamafile, cpp-httplib, SHA,
  miniaudio, nlohmann/json, subprocess and stb_image. The [build record](ENGINE_LICENSES.md) documents the reduced build. Retain all of these alongside the
  [upstream MIT notice](https://github.com/ggml-org/llama.cpp/blob/5bc3f57a4c96b5dc1e3537404643a969db190c2e/LICENSE).
- `fabric-api.txt` contains Apache 2.0 from the unmodified Fabric API
  [0.145.1+26.1 JAR](https://maven.fabricmc.net/net/fabricmc/fabric-api/fabric-api/0.145.1%2B26.1/).
  Its 42 nested JARs declare Apache-2.0. The inventory records their versions
  and SHA-256 digests. Preserve their license files and any NOTICE material
  under [Apache 2.0 section 4](https://www.apache.org/licenses/LICENSE-2.0#redistribution). The game,
  account, Fabric Loader and Java runtime are supplied separately by the user
  or launcher. This application has no affiliation with Mojang or Microsoft.
- [Qwen3.5-4B Q4_K_M](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/tree/8d43d974efc48399cb58957ad49c8b26bf5a109c)
  is a separate optional download. Its [model card](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/blob/8d43d974efc48399cb58957ad49c8b26bf5a109c/README.md)
  specifies Apache 2.0. See `models/manifest.json` for the exact revision and
  digest and the [Apache 2.0 text](https://www.apache.org/licenses/LICENSE-2.0).

## Qt 6.11.1 and Qt for Python

Read `LGPL-3.0-only.txt` together with `GPL-3.0-only.txt`. The files
`qtbase.txt`, `qtsvg.txt`, `qtimageformats.txt`, `qttranslations.txt` and `pyside-setup.txt`
collect attribution records and license texts from the corresponding source
archives. This includes acknowledgements for optional features in the source
tree. See also the [Qt notices index](https://doc.qt.io/qt-6.11/licenses-used-in-qt.html).

The exact upstream source links and SHA-256 digests are in `qt-sources.sha256`.
The archives come from [Qt](https://download.qt.io/archive/qt/6.11/6.11.1/submodules/)
and [Qt for Python](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.11.1-src/).
The [PySide6 Essentials](https://pypi.org/project/PySide6-Essentials/6.11.1/)
and [Shiboken](https://pypi.org/project/shiboken6/6.11.1/) wheels offer LGPLv3.
The build links their libraries dynamically.
The bundler adjusts library locations and signatures. To test a modified build,
make a private copy, quit the app and replace the matching architecture and ABI
in `Contents/Frameworks/PySide6` and `Contents/Frameworks/shiboken6` on macOS
or `_internal/PySide6` and `_internal/shiboken6` on Windows. Preserve relative
library paths, plugins and framework symlinks. When needed, re-sign your local
macOS copy from the innermost libraries out with your own identity. You may
also rebuild from the published application source with compatible modified
wheels. No publisher signing key is required for a local build.

## Corresponding source and replacement

After `python -m scripts.release` on each native builder, run
`python -m scripts.license_archive` from the same checkout. This offline
command reads the assembled application and writes the platform's
`*-notices.zip`, `*.review.txt` and SHA-256 sidecars in `dist/release`.
The macOS builder also creates `MineCompanion-0.2.0-qt-sources.zip` from
the five pinned archives in `build/distribution/downloads/qt-sources`,
with `SHA256SUMS` for the original filenames. Use a fresh output directory
for every candidate. Do not mix archives and binaries from different commits.

The [preview release](https://github.com/Pawvelle/MineCompanion/releases/tag/v0.2.0-preview.1)
provides the five archives at no extra charge alongside the installers and the
matching application source, build scripts and pins. There are no Qt source patches. Follow the
[Qt LGPL obligations](https://www.qt.io/development/open-source-lgpl-obligations).
Keep the sources available as long as the binaries remain available.

1. Compare `qt-deployed.txt` for each build against the source archives.
   Qt Core, DBus, GUI, Network, Widgets and the native platform plugins are
   from qtbase. SVG, extra image formats, compiled translations and Python
   bindings are covered by the other four archives. Review additional plugins
   and DLLs on every target. Add missing sources before distribution.
2. Verify all five SHA-256 values. Build Qt 6.11.1 shared libraries in a
   separate prefix for the target architecture using the
   [Qt build guide](https://doc.qt.io/qt-6/build-sources.html). Build qtbase
   first, then qtsvg and qtimageformats with that prefix's `qt-configure-module`.
   Use Qt Linguist's `lrelease` for modified translations. Build matching
   PySide6 and Shiboken from pyside-setup using the
   [Qt for Python instructions](https://doc.qt.io/qtforpython-6/building_from_source/index.html).
3. Replace the shared libraries as described above, or rebuild the desktop
   client against the local wheels. Start a private test copy and verify the
   changed library loads. Check the settings pages and SVG icons. Retain the
   per-platform results with the exact candidate. Archive generation alone
   does not verify replacement or platform compatibility.

## Direct upstream downloads

[Bridge package records](BRIDGE_LICENSES.md) distinguish the two BSD declarations
with no variant from the MIT wrapper and the separately sourced game data.
The installer contains only our forwarding modules for these three dependencies.
The client requests the original npm archives over HTTPS on first game use,
verifies the pinned SHA-512 before extraction and checks each installed tree
before starting Node. No npm script is run. The SBOM includes these required
downloads with the property `minecompanion:delivery=user-download`.
Neither the application license nor a local installation grants permission
to redistribute an installed cache.

## npm attribution records

The 13 MIT packages below have no separate license files in their npm
archives or corresponding Git trees. The build includes the MIT terms,
published author credit and links to each revision's `package.json` in
`npm.txt`. It also records the authors, revision links and locked npm archive SHA-512 values in the SBOM. The author
names come from the upstream metadata. No copyright dates are inferred.

| Published author | Packages |
| --- | --- |
| Romain Beaumont | minecraft-data, mojangson, prismarine-biome, prismarine-block, prismarine-entity, prismarine-item, prismarine-recipe, prismarine-windows, protodef-validator |
| roblabla | prismarine-nbt |
| Will Franzen | prismarine-world, uint4 |
| Sebastian Mayr | tr46 |

When updating these entries, match the version's npm registry
`dist.integrity` to the lockfile. Use the registry's `gitHead` to check the
author, license, README and notices in the original repository. Record any
new notices and check whether the credited authors have supplied additional
copyright statements. The build uses these records offline.
