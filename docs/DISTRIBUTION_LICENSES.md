# MineCompanion distribution notices

MineCompanion uses Qt, PySide6 and Shiboken under the GNU Lesser General Public
License version 3. You may replace these shared libraries with compatible
modified versions and reverse engineer the application to debug your changes.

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
  `native-*.txt` documents extra shared libraries supplied by Conda where applicable.
  For python-build-standalone builds, set `MC_PYTHON_LICENSES` to the absolute
  directory containing the verified matching archive's `PYTHON.json` and
  `LICENSE.*.txt` files. `portable-python.txt` preserves the full notice set,
  including credits for optional modules. `cpython-static.tsv` lists the static
  libraries linked into the interpreter's built-in modules. Multiple modules
  can use the same library. The full build metadata stays outside the app.
- Windows builds use unmodified Microsoft Visual C++ release libraries from
  the [Shiboken 6.11.1 wheels](https://pypi.org/project/shiboken6/6.11.1/#files).
  The app and inference service use app-local copies. The package inventory
  records each file and version, and the SBOM includes SHA-256 hashes. The
  x64 files are version 14.44.35211.0 and the ARM64 files are 14.41.34120.0.
  These libraries remain subject to [Microsoft's redistribution terms](https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution).
  Verify Visual Studio licensing and the permitted list before distributing.
  Monitor [supported redistributables](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist)
  and rebuild the app when security updates require newer DLLs.
- `node.txt` includes Node.js 22.23.5 and its embedded dependencies. `npm.txt`
  covers the installed production dependency tree, including nested versions.
  `llama.txt` covers [llama.cpp b13065](https://github.com/ggml-org/llama.cpp/releases/tag/b13065).
  `llama-vendors.txt` preserves the license files from the corresponding
  source tree. Its Windows CPU builds also supply `llvm-openmp.txt`.
- `fabric-api.txt` contains Apache 2.0 from the unmodified Fabric API
  0.145.1+26.1 JAR. Keep its nested JARs and their notices intact. The game,
  account, Fabric Loader and Java runtime are supplied separately by the user
  or launcher. This application has no affiliation with Mojang or Microsoft.
- [Qwen3.5-4B Q4_K_M](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/tree/8d43d974efc48399cb58957ad49c8b26bf5a109c)
  is a separate optional download. Its [model card](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/blob/8d43d974efc48399cb58957ad49c8b26bf5a109c/README.md)
  specifies Apache 2.0. See `models/manifest.json` for the exact revision and
  digest and the [Apache 2.0 text](https://www.apache.org/licenses/LICENSE-2.0).

## Qt 6.11.1 and Qt for Python

Read `LGPL-3.0-only.txt` together with `GPL-3.0-only.txt`. The files
`qtbase.txt`, `qtsvg.txt`, `qtimageformats.txt` and `pyside-setup.txt`
collect attribution records and license texts from the corresponding source
archives. This includes acknowledgements for optional features in the source
tree. See also the [Qt notices index](https://doc.qt.io/qt-6.11/licenses-used-in-qt.html).

The exact upstream source links and SHA-256 digests are in `qt-sources.sha256`.
The archives come from [Qt](https://download.qt.io/archive/qt/6.11/6.11.1/submodules/)
and [Qt for Python](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.11.1-src/).
The build uses dynamically linked libraries from the unmodified Python wheels.
The bundler adjusts library locations and signatures. To test a modified build,
make a private copy, quit the app and replace the matching architecture and ABI
in `Contents/Frameworks/PySide6` and `Contents/Frameworks/shiboken6` on macOS
or `_internal/PySide6` and `_internal/shiboken6` on Windows. Preserve relative
library paths, plugins and framework symlinks. When needed, re-sign your local
macOS copy from the innermost libraries out with your own identity. You may
also rebuild from the published application source with compatible modified
wheels. No publisher signing key is required for a local build.

## Before public redistribution

1. Supply the complete matching Qt and Qt for Python sources and build
   instructions alongside the binaries, including any changes. The build
   caches the four checked archives under `build/distribution/downloads/qt-sources`.
   Retain that set, verify the deployed modules and test replacement on each
   platform. Upstream links alone do not establish that a distributor has met
   the [LGPL obligations](https://www.qt.io/development/open-source-lgpl-obligations).
2. Resolve `REVIEW.txt` before publishing. Both
   [vec3 0.1.10](https://github.com/PrismarineJS/node-vec3/tree/0e571deb0d892d0ddc9f4612ec937ae113c343be)
   and [vec3 0.2.0](https://github.com/PrismarineJS/node-vec3/tree/3d6b2dc99b78b7c6280ff13f8067bb2ccda7c4e2)
   credit Andrew Kelley and declare only BSD. Obtain the exact terms and
   copyright notices before distribution. The
   [minecraft-data submodule](https://github.com/PrismarineJS/minecraft-data/blob/bd8b5c6048e5af9694374b83f25f5b4aade619cc/README.md#license)
   declares MIT and identifies wiki.vg and minecraft.gamepedia.com as data
   sources. Check those source terms as well.
3. Review the final native dependency lists, including redistributable VC++
   libraries on Windows, PyInstaller hooks and embedded third-party code in
   inference binaries. Check any newly added plugins for different licensing
   terms. Retain all applicable upstream notices. A local build does not certify
   redistribution rights.

## npm attribution records

The 13 MIT packages below have no separate license files in their npm
archives or corresponding Git trees. The build includes the MIT terms,
published author credit and links to each revision's `package.json` in
`npm.txt`. It also records the authors and links in the SBOM. The author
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
