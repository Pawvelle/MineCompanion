# Local inference engine

MineCompanion builds `llama-server` from the unmodified
[llama.cpp b13065 source](https://github.com/ggml-org/llama.cpp/tree/5bc3f57a4c96b5dc1e3537404643a969db190c2e).
Copyright © 2023–2026 The ggml authors. The engine is distributed under the
[MIT license](https://github.com/ggml-org/llama.cpp/blob/5bc3f57a4c96b5dc1e3537404643a969db190c2e/LICENSE).
Retain this document, `llama.txt` and `llama-vendors.txt` with the executable.
The latter two files contain the upstream license texts and copyright notices.

## Build identity

The [source archive](https://codeload.github.com/ggml-org/llama.cpp/tar.gz/5bc3f57a4c96b5dc1e3537404643a969db190c2e)
has SHA-256 `05f2e487780e4b02027eabe80ab4bb834ed482c989555ddfaf072868a83a96e5`.
The application resource `runtime-manifest.json` identifies the commit, target
and executable digest. Its `hash_scope` specifies when that digest was taken.

| Build | Inference components |
| --- | --- |
| Apple Silicon | ARM64 CPU, Accelerate and Metal with embedded shader source. macOS supplies the system frameworks. |
| Windows x64 | CPU with a baseline x64 instruction set. AVX2 is optional at the hardware level. |
| Windows ARM64 | Native AArch64 CPU build targeting Armv8-A. |

The build links llama.cpp, ggml and the multimodal library into the server.
Windows uses the system and Microsoft C++ runtime libraries. The engine uses
the loopback HTTP API. The desktop client handles HTTPS downloads separately.
Model weights have their own terms and are acquired separately.

## Included notices

All paths refer to the pinned source tree. The applicable MIT terms and
additional attributions are reproduced in the accompanying license files.

| Component | License or dedication | Upstream record |
| --- | --- | --- |
| llama.cpp, ggml and mtmd | MIT | `LICENSE` |
| cpp-httplib 0.70.0, Yuji Hirose | MIT | `vendor/cpp-httplib/LICENSE` and `httplib.h` |
| JSON for Modern C++ 3.12.0, Niels Lohmann and contributors | MIT | `licenses/LICENSE-jsonhpp` and the SPDX credits in `vendor/nlohmann/json.hpp` |
| xxHash 0.8.3, Copyright (C) 2012–2023 Yann Collet | BSD-2-Clause | `vendor/hash/xxhash/LICENSE` and `xxhash.c` |
| rotate-bits, William Casarin | MIT | `vendor/hash/rotate-bits/LICENSE.md` |
| SHA-1, Steve Reid, and SHA-256, Igor Pavlov and Wei Dai | Public domain | `vendor/hash/sha1/sha1.c` and `vendor/hash/sha256/sha256.c` |
| base64 and subprocess | Unlicense | `common/base64.hpp` and `vendor/sheredom/subprocess.h` |
| miniaudio 0.11.26, David Reid | MIT-0 option | `vendor/miniaudio/miniaudio.h` |
| stb_image 2.34, Sean Barrett | MIT option | `vendor/stb/stb_image.h` |
| llamafile SGEMM, Mozilla Foundation | MIT | `ggml/src/ggml-cpu/llamafile/sgemm.cpp` |
| YaRN rotary embedding, Jeffrey Quesnelle and Bowen Peng | MIT | `ggml/src/ggml-cpu/ops.cpp` and `ggml/src/ggml-metal/kernels/rope.metal` |

## Differences from the upstream binary distribution

The [upstream release workflow](https://github.com/ggml-org/llama.cpp/blob/5bc3f57a4c96b5dc1e3537404643a969db190c2e/.github/workflows/release.yml)
supplies a [prebuilt chat interface](https://github.com/ggml-org/llama.cpp/blob/5bc3f57a4c96b5dc1e3537404643a969db190c2e/.github/workflows/ui-build.yml)
and enables BoringSSL for the Apple Silicon and Windows CPU packages.
Its Windows CPU packages also contain LLVM OpenMP.

MineCompanion uses a separate build configured by `scripts/build_engine.py`.
It disables both UI build and prebuilt UI retrieval, rejects pre-existing UI
assets and verifies that the [generated asset table](https://github.com/ggml-org/llama.cpp/blob/5bc3f57a4c96b5dc1e3537404643a969db190c2e/scripts/ui-assets.cmake)
is empty. Llama Chat, its npm dependencies, branding and fonts are excluded.
The build also excludes TLS libraries, llama-connect, RPC and OpenMP.
These notices apply to the bundled server. External servers chosen by the
user and the [upstream downloads](https://github.com/ggml-org/llama.cpp/releases/tag/b13065)
have their own component sets.
