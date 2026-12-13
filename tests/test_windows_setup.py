"""Mock process and installer contract checks. Real install smoke runs on Windows release jobs."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import windows_setup as setup


def mock_pe(code: int) -> bytes:
    return b"MZ".ljust(60, b"\0") + b"@\0\0\0PE\0\0" + code.to_bytes(2, "little")


@pytest.mark.parametrize("arch", ["x64", "arm64"])
def test_mock_native_identity_forbids_emulation(monkeypatch, arch):
    name, machine, _ = setup.MACHINES[arch]
    mock = SimpleNamespace(wow=0)

    def native(process, process_machine, host):
        process_machine._obj.value = mock.wow
        host._obj.value = machine
        return True

    mock.IsWow64Process2 = native
    monkeypatch.setattr(setup.ctypes, "WinDLL", lambda *a, **kw: mock, raising=False)
    monkeypatch.setattr(setup.platform, "machine", lambda: name)
    monkeypatch.setattr(setup, "sys", SimpleNamespace(platform="win32"))
    setup._native(arch)
    mock.wow = 0x8664
    with pytest.raises(RuntimeError, match="Native"):
        setup._native(arch)


def test_install_template():
    source = setup.SCRIPT.read_text("utf-8")
    assert "PrivilegesRequired=lowest" in source
    assert "AppId=com.minecompanion.desktop" in source
    assert "SetupArchitecture=x64" in source
    assert "ArchitecturesAllowed={#HostArchitecture}" in source
    assert "UninstallSilent" in source and "MB_DEFBUTTON2" in source
    assert "DelTree" not in source and "[UninstallDelete]" not in source
    assert "gguf" not in source
    assert "skipifsilent" in source
    assert "SignTool=MineCompanionStore" in source
    assert r"LicenseFile={#PayloadRoot}\_internal\licenses\python.txt" in source
    assert "GetVersionComponents" in source and "IsArm64" in source and "IsX64OS" in source
    assert "PrepareToInstall" in source
    assert "RuntimeDownload.Add('{#RedistUrl}', 'VC_redist.exe', '{#RedistHash}')" in source
    assert "CompareText(GetSHA256OfFile(RuntimeFile), '{#RedistHash}')" in source
    assert "Exec(RuntimeFile, '/install /norestart'" in source
    assert "/quiet" not in source.lower() and "/passive" not in source.lower()
    assert (
        source.index("if WizardSilent then Exit;")
        < source.index("RuntimeDownload.Download")
        < source.index("if VerifyOnly then")
        < source.index("Exec(RuntimeFile")
    )


@pytest.mark.parametrize("arch", ["x64", "arm64"])
def test_mock_package_compiler_checks(tmp_path, monkeypatch, arch):
    app = tmp_path / "打包 目录"
    app.mkdir()
    (tmp_path / "MineCompanion.ico").write_bytes(b"mock")
    client = app / "MineCompanion.exe"
    monkeypatch.setattr(setup, "_native", lambda arg: None)
    monkeypatch.setattr(setup, "WORK", tmp_path)
    monkeypatch.setenv("ISCC", "fake.exe")
    monkeypatch.delenv("WINDOWS_CERT_SHA1", raising=False)
    monkeypatch.setattr(setup.subprocess, "check_output", lambda *a, **kw: b"7.1.1")
    name = f"MineCompanion-0.2.0-Windows-{arch}-Setup"
    out = tmp_path / "installers"

    def compile_mock(command, **options):
        assert f"--define=HostArchitecture={setup.MACHINES[arch][2]}" in command
        assert f"--define=PackageName={name}" in command
        assert f"--define=RedistUrl={setup.redist_url(arch)}" in command
        assert f"--define=RedistHash={setup.REDIST_HASHES[arch]}" in command
        assert f"--define=PayloadRoot={app.resolve()}" in command
        assert "--define=SignBuild" not in command
        directory = next(
            arg.split("=", 1)[1] for arg in command if str(arg).startswith("--output-dir=")
        )
        (Path(directory) / f"{name}.exe").write_bytes(b"mock setup")

    monkeypatch.setattr(setup.subprocess, "run", compile_mock)
    client.write_bytes(mock_pe(0))
    with pytest.raises(ValueError, match="binary"):
        setup.installer(app, "0.2.0", arch, out)
    client.write_bytes(mock_pe(setup.MACHINES[arch][1]))
    terms = app / "_internal/licenses/python.txt"
    terms.parent.mkdir(parents=True)
    terms.write_bytes(b"mock incomplete terms")
    with pytest.raises(ValueError, match="CPython"):
        setup.installer(app, "0.2.0", arch, out)
    terms.write_bytes(b"Additional Conditions for this Windows binary build (mock)")
    crt = app / "_internal/VCRUNTIME140.dll"
    crt.write_bytes(b"mock")
    with pytest.raises(ValueError, match="Forbidden app-local"):
        setup.installer(app, "0.2.0", arch, out)
    crt.unlink()
    artifact = setup.installer(app, "0.2.0", arch, out)
    assert artifact.name == f"{name}.exe" and artifact.read_bytes() == b"mock setup"
    (app / "unwanted.gguf").write_bytes(b"fixture")
    with pytest.raises(ValueError, match="unexpected resource"):
        setup.installer(app, "0.2.0", arch, out)


@pytest.mark.parametrize("arch", ["x64", "arm64"])
def test_mock_download_only_probe(tmp_path, monkeypatch, arch):
    exe = tmp_path / f"MineCompanion-0.2.0-Windows-{arch}-Setup.exe"
    exe.write_bytes(b"mock")
    monkeypatch.setattr(setup, "_native", lambda arg: None)
    monkeypatch.setattr(setup, "_installed", lambda: False)
    state = SimpleNamespace(returncode=7, digest=setup.REDIST_HASHES[arch])

    def run(args, **options):
        assert args[0] == exe.resolve()
        assert "/VERYSILENT" in args and "/VerifyRedistOnly=1" in args
        log = Path(next(arg[5:] for arg in args if str(arg).startswith("/LOG=")))
        log.write_text(f"MineCompanion verified Microsoft download {state.digest}", "utf-16")
        return state

    monkeypatch.setattr(setup.subprocess, "run", run)
    setup.verify_redist(exe)
    state.returncode = 0
    with pytest.raises(RuntimeError, match="validation failed"):
        setup.verify_redist(exe)
    state.returncode = 7
    state.digest = "0" * 64
    with pytest.raises(RuntimeError, match="validation failed"):
        setup.verify_redist(exe)


@pytest.mark.parametrize("upgrade", [False, True])
def test_mock_install_sequence(tmp_path, monkeypatch, upgrade):
    def fixture(version):
        path = tmp_path / f"MineCompanion-{version}-Windows-x64-Setup.exe"
        path.write_bytes(b"mock")
        return path.resolve()

    monkeypatch.setattr(setup, "validate_installed", lambda info: None)
    target = fixture("0.2.0")
    model = tmp_path / "模型 fixture.gguf" if upgrade else None
    if model:
        model.write_bytes(b"mock model")
    initial = fixture("0.1.0") if upgrade else target
    if upgrade:
        monkeypatch.setenv("MC_PREVIOUS_SETUP", str(initial))
    else:
        monkeypatch.delenv("MC_PREVIOUS_SETUP", raising=False)
    monkeypatch.setenv("SystemRoot", str(tmp_path))
    monkeypatch.setattr(setup, "_native", lambda arg: None)
    state = SimpleNamespace(installed=False)
    monkeypatch.setattr(setup, "_installed", lambda: state.installed)
    steps = []

    def run(args, **options):
        exe = args[0]
        steps.append(exe.name)
        assert options["check"] and options["timeout"]
        if exe.name == "unins000.exe":
            assert "/VERYSILENT" in args
            for path in exe.parent.rglob("MineCompanion.exe"):
                path.unlink()
            exe.unlink()
            state.installed = False
        elif exe.name == "MineCompanion.exe":
            env = options["env"]
            assert args[1:] == (["--smoke-test", model.resolve()] if model else ["--smoke-test"])
            assert "System32" in env["PATH"] and env["MINECOMPANION_NO_KEYRING"] == "1"
            report = Path(env["MINECOMPANION_HOME"]) / "cache/smoke.json"
            report.parent.mkdir(exist_ok=True)
            report.write_text(
                json.dumps(
                    dict(
                        version="0.2.0",
                        arch="AMD64",
                        engine=True,
                        inference=bool(model),
                        bridge="disconnected",
                        mod="mock",
                        qt="mock",
                    )
                ),
                "utf-8",
            )
        else:
            assert "/NOICONS" in args and "/NORESTART" in args
            folder = Path(next(arg[5:] for arg in args if str(arg).startswith("/DIR=")))
            path = folder / "versions" / (setup.DISPLAY_VERSION if exe == target else "0.1.0")
            path.mkdir(parents=True, exist_ok=True)
            (path / "MineCompanion.exe").write_bytes(mock_pe(0x8664))
            (folder / "unins000.exe").write_bytes(b"mock")
            state.installed = True

    monkeypatch.setattr(setup.subprocess, "run", run)
    setup.smoke(target, model)
    assert steps[0] == initial.name
    assert steps[-3:] == [target.name, "MineCompanion.exe", "unins000.exe"]
    assert not state.installed
    state.installed = True
    with pytest.raises(RuntimeError, match="clean Windows account"):
        setup.smoke(target)
