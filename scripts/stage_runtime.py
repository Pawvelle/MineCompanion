"""Stage verified redistributable runtime files for a native desktop build."""

import hashlib
import json
import os
import platform
import re
import shutil
import sysconfig
import tarfile
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile

import httpx

ROOT = Path(__file__).resolve().parents[1]
NODE_VERSION = "22.23.5"
# https://nodejs.org/dist/v22.23.5/SHASUMS256.txt
NODE_ASSETS = {
    "Darwin-arm64": (
        "darwin-arm64.tar.gz",
        "e7131995759b61a0170b646010d2ad35a5d37b4cb0d471f3e8317eac6f742f3d",
    ),
    "Windows-AMD64": (
        "win-x64.zip",
        "4a191082e9706866830379d577d2cc8a50c776fcd9436a8d061b063ed0d9a0e3",
    ),
    "Windows-ARM64": (
        "win-arm64.zip",
        "c1856817f611738c77534efbff8a5a17990593eab24046bc8d2c23a77a160d13",
    ),
}
FABRIC_VERSION = "0.145.1+26.1"
FABRIC_SHA256 = "f80ee0909d820649d5b1b31c74f2ebd503530a0ed163447a4a5779b9fbe8716e"
# b13065 Windows archives include LLVM's notice but omit the project's MIT license.
LLAMA_LICENSE_SHA256 = "94f29bbed6a22c35b992c5c6ebf0e7c92f13b836b90f36f461c9cf2f0f1d010d"


def _sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _https_only(request: httpx.Request) -> None:
    if request.url.scheme != "https":
        raise ValueError("Runtime downloads require HTTPS")


def _fetch(url: str, path: Path, expected: str) -> Path:
    """Never trust an existing cache entry or publish a partially verified download."""
    if not path.is_symlink() and path.is_file() and _sha256(path) == expected:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        pending = Path(temp.name)
    try:
        with (
            httpx.Client(
                follow_redirects=True, timeout=60, event_hooks={"request": [_https_only]}
            ) as client,
            client.stream("GET", url) as response,
        ):
            response.raise_for_status()
            with pending.open("wb") as stream:
                for chunk in response.iter_bytes(1024**2):
                    stream.write(chunk)
        if _sha256(pending) != expected:
            raise ValueError(f"SHA-256 mismatch for {path.name}")
        pending.replace(path)
        return path
    finally:
        pending.unlink(missing_ok=True)


def _verify_machine(path: Path, target: str) -> None:
    """Reject mixed native architectures, including dynamically loaded CPU plugins."""
    with path.open("rb") as stream:
        if target == "Darwin-arm64":
            # Mach-O 64 (little endian), CPU_TYPE_ARM64
            if stream.read(8) == bytes.fromhex("cffaedfe 0c000001"):
                return
        elif stream.read(2) == b"MZ":
            stream.seek(0x3C)
            stream.seek(int.from_bytes(stream.read(4), "little"))
            if stream.read(4) == b"PE\0\0":
                machines = {"Windows-AMD64": 0x8664, "Windows-ARM64": 0xAA64}
                if int.from_bytes(stream.read(2), "little") == machines[target]:
                    return
    raise ValueError(f"Expected a {target} binary: {path.name}")


def _stage_node(runtime: Path, notices: Path, cache: Path, target: str) -> None:
    suffix, digest = NODE_ASSETS[target]
    archive = f"node-v{NODE_VERSION}-{suffix}"
    source = _fetch(f"https://nodejs.org/dist/v{NODE_VERSION}/{archive}", cache / archive, digest)
    notice = notices / "node.txt"
    if archive.endswith(".zip"):
        node = runtime / "node.exe"
        with ZipFile(source) as files:
            notice.write_bytes(files.read(f"{source.stem}/LICENSE"))
            with files.open(f"{source.stem}/node.exe") as src, node.open("xb") as dst:
                shutil.copyfileobj(src, dst)
    else:
        node = runtime / "node"
        prefix = archive.removesuffix(".tar.gz")
        with tarfile.open(source) as files:
            for name, out in (("LICENSE", notice), ("bin/node", node)):
                with files.extractfile(f"{prefix}/{name}") as src, out.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
        node.chmod(0o755)
    _verify_machine(node, target)


def _mac_engine(source: Path, tag: str, engine: Path, notices: Path) -> None:
    # Mach-O uses @loader_path. Preserve the original sibling symlink chains.
    library = re.compile(r"lib(ggml(-[a-z]+)?|llama(-common)?|mtmd)(\.\d+)*\.dylib")
    required = {"llama-server", "libllama-server-impl.dylib"}
    links = {}
    with tarfile.open(source) as files:
        for member in files:
            name = member.name.removeprefix(f"llama-{tag}/")
            if name == "LICENSE":
                out = notices / "llama.txt"
            elif name in required or library.fullmatch(name):
                out = engine / name
            else:
                continue
            if member.issym() and library.fullmatch(name) and library.fullmatch(member.linkname):
                links[out] = member.linkname
            elif member.isfile():
                with files.extractfile(member) as src, out.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
                if out.parent == engine:
                    out.chmod(0o755)
            else:
                raise ValueError(f"Unexpected archive member: {name}")
    for link, name in links.items():
        link.symlink_to(name)
    required |= {"libggml-cpu.1.dylib", "libggml-metal.1.dylib", "libllama.1.dylib"}
    if not all((engine / name).is_file() for name in required):
        raise ValueError("Incomplete macOS llama.cpp archive")


def _windows_engine(source: Path, tag: str, engine: Path, notices: Path, cache: Path) -> None:
    license_file = _fetch(
        f"https://raw.githubusercontent.com/ggml-org/llama.cpp/{tag}/LICENSE",
        cache / f"llama-{tag}-LICENSE",
        LLAMA_LICENSE_SHA256,
    )
    shutil.copyfile(license_file, notices / "llama.txt")
    with ZipFile(source) as files:
        (notices / "llvm-openmp.txt").write_bytes(files.read("LICENSE-LLVM-OpenMP"))
        names = {
            "llama-server.exe",
            "llama-server-impl.dll",
            "llama.dll",
            "llama-common.dll",
            "ggml.dll",
            "ggml-base.dll",
            "ggml-rpc.dll",
            "mtmd.dll",
            "libomp.dll",
            "ggml-cpu.dll" if source.name.endswith("arm64.zip") else "ggml-cpu-x64.dll",
        }
        names.update(n for n in files.namelist() if re.fullmatch(r"ggml-cpu-[a-z0-9]+\.dll", n))
        for name in sorted(names):
            with files.open(name) as src, (engine / name).open("xb") as dst:
                shutil.copyfileobj(src, dst)


def _stage_engine(runtime: Path, notices: Path, cache: Path, target: str) -> None:
    manifest = json.loads((ROOT / "runtime/manifest.json").read_bytes())
    tag = manifest["tag"]
    suffix, digest = manifest["assets"][target]
    archive = f"llama-{tag}-bin-{suffix}"
    url = f"https://github.com/ggml-org/llama.cpp/releases/download/{tag}/{archive}"
    source = _fetch(url, cache / archive, digest)
    engine = runtime / "llama"
    engine.mkdir()
    if target == "Darwin-arm64":
        _mac_engine(source, tag, engine, notices)
    else:
        _windows_engine(source, tag, engine, notices, cache)
    if _sha256(notices / "llama.txt") != LLAMA_LICENSE_SHA256:
        raise ValueError("Review the new llama.cpp license before distribution")
    for binary in engine.iterdir():
        _verify_machine(binary, target)


def _stage_fabric(destination: Path, notices: Path, cache: Path) -> None:
    filename = f"fabric-api-{FABRIC_VERSION}.jar"
    gradle = Path(os.environ.get("GRADLE_USER_HOME", Path.home() / ".gradle"))
    artifacts = gradle / "caches/modules-2/files-2.1/net.fabricmc.fabric-api/fabric-api"
    target = destination / "client-mod/build/libs" / filename
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink() or target.exists():
        raise FileExistsError(target)
    for candidate in (artifacts / FABRIC_VERSION).glob(f"*/{filename}"):
        if candidate.is_file() and _sha256(candidate) == FABRIC_SHA256:
            shutil.copyfile(candidate, target)
            break
    else:
        base = "https://maven.fabricmc.net/net/fabricmc/fabric-api/fabric-api"
        source = _fetch(f"{base}/{FABRIC_VERSION}/{filename}", cache / filename, FABRIC_SHA256)
        shutil.copyfile(source, target)
    if _sha256(target) != FABRIC_SHA256:
        raise ValueError("Fabric API SHA-256 mismatch")
    with ZipFile(target) as jar:
        (notices / "fabric-api.txt").write_bytes(jar.read("LICENSE-fabric-api"))


def stage_runtime(destination: Path, cache: Path) -> None:
    """Add runtimes to a fresh PyInstaller build. Keep archives outside the payload."""
    target = f"{platform.system()}-{platform.machine()}"
    if target not in NODE_ASSETS:
        raise ValueError(f"Unsupported native build target: {target}")
    python_target = target.lower().replace("windows-", "win-")
    if target.startswith("Windows-") and sysconfig.get_platform() != python_target:
        raise ValueError("Windows Python architecture differs from the target")
    destination.mkdir(parents=True, exist_ok=True)
    for name in ("runtime", "licenses", "client-mod", "client-mod/build", "client-mod/build/libs"):
        if (destination / name).is_symlink():
            raise ValueError(f"Unexpected symlink in staging path: {name}")
    if cache.resolve().is_relative_to(destination.resolve()):
        raise ValueError("Keep the runtime download cache outside the payload")
    notices = destination / "licenses"
    runtime = destination / "runtime"
    notices.mkdir(exist_ok=True)
    for component in ("node", "llama", "llvm-openmp", "fabric-api"):
        if (notices / f"{component}.txt").is_symlink():
            raise ValueError(f"Unexpected symlink in licenses: {component}")
    runtime.mkdir()
    _stage_node(runtime, notices, cache, target)
    _stage_engine(runtime, notices, cache, target)
    _stage_fabric(destination, notices, cache)
