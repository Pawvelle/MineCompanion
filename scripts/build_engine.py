"""Build the pinned llama-server from a verified source archive, without network fetches."""

import hashlib
import os
import re
import shutil
import subprocess
import tarfile
from pathlib import Path

TAG = "b13065"
COMMIT = "5bc3f57a4c96b5dc1e3537404643a969db190c2e"
SOURCE_URL = f"https://codeload.github.com/ggml-org/llama.cpp/tar.gz/{COMMIT}"
SOURCE_SHA256 = "05f2e487780e4b02027eabe80ab4bb834ed482c989555ddfaf072868a83a96e5"
TARGETS = {
    "Darwin-arm64": "arm64-apple-darwin",
    "Windows-AMD64": "x86_64-pc-windows-msvc",
    "Windows-ARM64": "aarch64-pc-windows-msvc",
}
DISABLED = (
    "BUILD_SHARED_LIBS",
    "LLAMA_BUILD_APP",
    "LLAMA_BUILD_TESTS",
    "LLAMA_BUILD_EXAMPLES",
    "LLAMA_BUILD_UI",
    "LLAMA_USE_PREBUILT_UI",
    "LLAMA_OPENSSL",
    "LLAMA_BUILD_BORINGSSL",
    "LLAMA_BUILD_LIBRESSL",
    "LLAMA_CONNECT",
    "GGML_RPC",
    "GGML_OPENMP",
    "GGML_OPENMP_FETCH",
    "GGML_CCACHE",
    "GGML_NATIVE",
    "GGML_CPU_KLEIDIAI",
    "LLAMA_LLGUIDANCE",
)


def _source(archive: Path, source: Path) -> None:
    """Validate incremental builds too. Upstream gives local dist assets first priority."""
    with archive.open("rb") as raw:
        if hashlib.file_digest(raw, "sha256").hexdigest() != SOURCE_SHA256:
            raise ValueError("Invalid llama.cpp source SHA-256")
        raw.seek(0)
        source.mkdir(exist_ok=True)
        if source.resolve() != source:
            raise ValueError("Linked llama.cpp source tree")
        present = set()
        for path in source.rglob("*"):
            if path.is_symlink() or path.is_junction():
                raise ValueError("Unexpected link in llama.cpp source tree")
            if not path.is_dir():
                present.add(path)
        with tarfile.open(fileobj=raw, mode="r|gz") as files:
            for member in files:
                if member.isdir():
                    continue
                root, _, name = member.name.partition("/")
                path = source / name
                if (
                    not member.isfile()
                    or root != f"llama.cpp-{COMMIT}"
                    or not name
                    or "\\" in name
                    or ":" in name
                    or ".." in path.parts
                    or not path.is_relative_to(source)
                ):
                    raise ValueError(f"Unexpected llama.cpp archive entry: {name}")
                data = files.extractfile(member).read()
                if path in present:
                    if not path.is_file() or path.read_bytes() != data:
                        raise ValueError(f"Modified cached llama.cpp source: {name}")
                    present.remove(path)
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    with path.open("xb") as output:
                        output.write(data)
        if present:
            raise ValueError("Unexpected cached llama.cpp source files")


def _options(target: str, work: Path) -> list[str]:
    triple = TARGETS[target]
    # Avoid capturing local paths in assertions or an enclosing checkout's git identity.
    root = work.as_posix()
    prefix = f'-ffile-prefix-map="{root}"=.' if " " in root else f"-ffile-prefix-map={root}=."
    args = [
        "-DCMAKE_BUILD_TYPE=Release",
        f"-DLLAMA_BUILD_NUMBER={TAG[1:]}",
        f"-DLLAMA_BUILD_COMMIT={COMMIT}",
        "-DCMAKE_DISABLE_FIND_PACKAGE_Git=ON",
        "-DGIT_EXE=OFF",
        "-DFETCHCONTENT_FULLY_DISCONNECTED=ON",
        "-DLLAMA_BUILD_TOOLS=ON",
        "-DLLAMA_BUILD_SERVER=ON",
        f"-DCMAKE_C_FLAGS={prefix}",
        f"-DCMAKE_CXX_FLAGS={prefix}",
        *(f"-D{name}=OFF" for name in DISABLED),
    ]
    if target == "Darwin-arm64":
        return [
            *args,
            "-DGGML_METAL=ON",
            "-DGGML_METAL_EMBED_LIBRARY=ON",
            "-DCMAKE_OSX_ARCHITECTURES=arm64",
            "-DCMAKE_OSX_DEPLOYMENT_TARGET=15.0",
            "-DGGML_CPU_ARM_ARCH=armv8.4-a+dotprod+fp16",
        ]
    args += [
        "-DCMAKE_C_COMPILER=clang",
        "-DCMAKE_CXX_COMPILER=clang++",
        f"-DCMAKE_C_COMPILER_TARGET={triple}",
        f"-DCMAKE_CXX_COMPILER_TARGET={triple}",
        "-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreadedDLL",
        "-DGGML_METAL=OFF",
        "-DGGML_BLAS=OFF",
    ]
    if target == "Windows-ARM64":
        args.append("-DGGML_CPU_ARM_ARCH=armv8-a")
    else:
        # GGML_NATIVE=OFF alone still defaults to AVX2 on x64.
        for feature in ("AVX", "AVX2", "FMA", "F16C", "BMI2", "SSE42"):
            args.append(f"-DGGML_{feature}=OFF")
    return args


def _audit_build(output: Path, target: str) -> None:
    cache = (output / "CMakeCache.txt").read_text(encoding="utf-8")
    values = dict(re.findall(r"^(\w+):\w+=(.*)$", cache, re.MULTILINE))
    for option in DISABLED:
        if values.get(option) != "OFF":
            raise ValueError(f"Unexpected llama.cpp build option: {option}")
    header = (output / "ui/apps/chat/ui.h").read_text(encoding="utf-8")
    if "#undef LLAMA_UI_HAS_ASSETS" not in header or "array<llama_ui_asset, 0>" not in header:
        raise ValueError("Unexpected embedded llama.cpp web assets")
    if target == "Darwin-arm64":
        for option in ("GGML_METAL", "GGML_METAL_EMBED_LIBRARY", "GGML_ACCELERATE"):
            if values.get(option) != "ON":
                raise ValueError(f"Missing llama.cpp acceleration: {option}")


def _audit_windows(binary: Path, target: str) -> None:
    from scripts.windows_runtime import CRT, _imports

    system = {
        "advapi32",
        "bcrypt",
        "comdlg32",
        "crypt32",
        "dbghelp",
        "dnsapi",
        "gdi32",
        "iphlpapi",
        "kernel32",
        "ntdll",
        "ole32",
        "oleaut32",
        "psapi",
        "rpcrt4",
        "secur32",
        "setupapi",
        "shell32",
        "shlwapi",
        "ucrtbase",
        "user32",
        "userenv",
        "version",
        "winmm",
        "ws2_32",
    }
    for name in _imports(binary):
        if name in CRT[target] or name in {f"{lib}.dll" for lib in system}:
            continue
        if not name.startswith(("api-ms-win-", "ext-ms-win-")):
            raise ValueError(f"Unexpected llama-server runtime dependency: {name}")


def build(archive: Path, work: Path, target: str) -> tuple[Path, Path]:
    """Return the native server and its upstream license. Never stage other tools."""
    cmake = shutil.which("cmake")
    if not cmake or not shutil.which("ninja"):
        raise RuntimeError("Building llama-server requires CMake 3.24+ and Ninja")
    work.mkdir(parents=True, exist_ok=True)
    source, output = work / "src", work / "out"
    _source(archive, source)
    if output.resolve() != output or any(
        (base / "ui/apps/chat/dist").exists() for base in (source, output)
    ):
        raise ValueError("Use a clean llama.cpp build directory without prebuilt assets")
    configure = [cmake, "--fresh", "-G", "Ninja", "-S", "src", "-B", "out", *_options(target, work)]
    subprocess.run(configure, cwd=work, check=True, timeout=300)
    jobs = str(min(8, os.cpu_count() or 2))
    subprocess.run(
        [cmake, "--build", "out", "--target", "llama-server", "--parallel", jobs],
        cwd=work,
        check=True,
        timeout=2400,
    )
    _audit_build(output, target)
    name = "llama-server" if target == "Darwin-arm64" else "llama-server.exe"
    binary = output / "bin" / name
    if not binary.is_file() or binary.resolve() != binary or binary.stat().st_nlink != 1:
        raise ValueError("Invalid llama-server build output")
    if target.startswith("Windows-"):
        _audit_windows(binary, target)
    return binary, source / "LICENSE"
