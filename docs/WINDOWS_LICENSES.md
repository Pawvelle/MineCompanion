# Windows binary terms and Microsoft runtime

MineCompanion uses the Microsoft Visual C++ v14 runtime installed on the computer.
When it is missing or outdated, Setup offers a verified download directly from
Microsoft. Microsoft supplies and licenses this system component. Removing
MineCompanion leaves it available to other applications.

## Who can build and distribute

[Visual Studio Community](https://visualstudio.microsoft.com/vs/community/) is free
for individuals developing and testing their own applications, including paid
applications. Section 1 of the [Visual Studio 2022 Community terms](https://visualstudio.microsoft.com/license-terms/vs2022-ga-community/)
also covers unlimited organizational users in the stated contexts, including
development and testing of OSI-approved open source applications, classroom
teaching and academic research. A student can qualify through individual work or
a covered educational use. Other organizational use has separate limits.
The [English terms reviewed](https://visualstudio.microsoft.com/wp-content/uploads/2026/07/Visual-Studio-2022-Community-License-EN-3-1.docx)
have SHA-256 `41a207b10c8ab91d0d2f10a854715f73dca54509581692d2fe179aa3ffcb8540`.

Microsoft [restricts redistribution](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files?view=msvc-170)
of the runtime installer, merge modules and individual binaries to licensed
Visual Studio users. Section 4 and the [Visual Studio 2022 REDIST list](https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution#distributable-code-files-for-visual-studio-2022)
allow qualifying licensees to include unmodified release files from the covered
`VC\Redist` directories, subject to the exclusions for debug files and the
remaining conditions. These include meaningful application functionality,
protections agreed by distributors and external end users, and restrictions
on Microsoft branding and prerelease Microsoft components.

The DLL names below belong to the release CRT family. Eligibility for Community,
an MIT application license, access to a hosted runner and a copy of a wheel
establish neither the publisher's license acceptance nor the provenance of
each DLL under that grant. This release excludes app-local runtime distribution.
Anyone proposing that change must first document the distributor's applicable
license, covered files and pass-through terms.

## What the build checks

* Both official [CPython 3.13.17 embedded Windows archives](https://www.python.org/downloads/release/python-31317/)
  contain the same `LICENSE.txt`, SHA-256
  `62bec384df47b0328307db41455ff6ea2559e5546b394ac69148561b21703120`.
  The [Windows binary conditions](https://github.com/python/cpython/blob/v3.13.17/PC/crtlicense.txt)
  cover Microsoft's code linked into the Python interpreter and require
  downstream protections. Keep the complete `licenses/python.txt`, preserve
  notices and terms, and obtain the required agreement from downstream
  distributors and end users. The interactive installer displays this license.
  Those conditions do not establish an independent grant for copying loose CRT
  DLLs to Qt or llama.cpp.
* [Shiboken 6.11.1](https://pypi.org/project/shiboken6/6.11.1/#files) wheels contain
  runtime files alongside Qt code. The wheel metadata supplies no independent
  Microsoft runtime redistribution grant. `scripts/windows_runtime.py` checks
  PE architecture and file hashes of the reviewed CRT subset in the original
  wheel. The x64 CRT examined was 14.44.35211.0 and ARM64 was 14.41.34120.0.
  An unused 32-bit `vccorlib140.dll` in the ARM64 wheel is excluded.
  See [Qt's Windows deployment guidance](https://doc.qt.io/qt-6.11/windows-deployment.html).
* The [PyInstaller 6.22.3](https://pypi.org/project/pyinstaller/6.22.3/#files)
  Windows GUI bootloaders examined on both architectures import only Windows
  system libraries. CPython and the C++ dependencies still need the runtime.
  The build removes collected CRT files, the optional `opengl32sw.dll` renderer
  and any VC redistributable installer throughout the staging tree. It checks
  native PE architectures, ordinary and delayed imports, required components,
  bootloader independence and the allowed CRT names. Packaging and the
  installed smoke test each reject a reintroduced local runtime.

| Reviewed upstream archive | SHA-256 |
| --- | --- |
| [CPython embed amd64](https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip) | `9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38` |
| [CPython embed arm64](https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-arm64.zip) | `7b58787a047b400edbfcb539aa3cdb4e2ed77bf0f22cae42b7c01cedd7dd6614` |
| Shiboken cp310-abi3 win_amd64 | `c2c6863aa80ec18c0f82cea3417837b279cdc60024ac17123461dc9042577df7` |
| Shiboken cp310-abi3 win_arm64 | `7c8d9af17db4495d4fa5b1c393f218311c4855546b9dfa6a0bd21bcd66b55e9d` |

## Installing the external dependency

[Microsoft's compatibility guidance](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170)
requires a runtime at least as recent as the build tools. Setup checks the
target OS, architecture and system DLL versions before writing the client.
The current toolset baseline is v14.44. Both targets need `msvcp140.dll`,
`msvcp140_1.dll`, `msvcp140_2.dll` and `vcruntime140.dll`. Only x64 additionally
needs `vcruntime140_1.dll`. A compatible system installation works offline.

If needed, confirm the download in MineCompanion Setup. The wizard downloads
the whole Microsoft installer over HTTPS into temporary storage and checks
its pinned SHA-256 before launch. Review Microsoft's terms in its own window.
Windows may ask for administrator approval for the system component. Setup
checks the DLLs again before continuing. If Windows requires a restart,
restart and reopen Setup. Declining the prerequisite or losing network
access leaves installation incomplete. Silent installation requires a
compatible runtime to be present already.

| Microsoft Visual C++ Redistributable 14.52.37025.0 | Bytes | SHA-256 |
| --- | ---: | --- |
| [x64](https://download.visualstudio.microsoft.com/download/pr/abe25094-a33b-4d5d-8ada-f9e2e1bdd7a0/7ACA0477C32519E54D888102ECF02495C8C05F83D61858A73BF75958DDC29835/VC_redist.x64.exe) | 18,863,152 | `7aca0477c32519e54d888102ecf02495c8c05f83d61858a73bf75958ddc29835` |
| [ARM64](https://download.visualstudio.microsoft.com/download/pr/abe25094-a33b-4d5d-8ada-f9e2e1bdd7a0/D7396DB95BE3A5F0BC93E02BD915C856081DD5FED9F231A7065F26C57F60ADAC/VC_redist.arm64.exe) | 11,967,216 | `d7396db95be3a5f0bc93e02bd915c856081dd5fed9f231a7065f26c57f60adac` |

The SBOM identifies this download as an external prerequisite. Its hash
identifies the fallback installer, independent of the version already present
on any given machine. When updating, resolve the links in Microsoft's
supported downloads page, check Authenticode validity and Microsoft signer
identity on Windows, compare versions and SHA-256, review the toolset floor
and imported names, then update both pins. Keep vendor installers out of
the repository, package and release attachments.

## Verification on disposable Windows accounts

Run `python -m scripts.windows_setup --verify-redist <Setup.exe>` with the
matching native Python and no existing installation. The compiled wizard
uses its [download page](https://jrsoftware.org/inno-setup/documentation/topic_isxfunc_createdownloadpage.htm)
to fetch and verify the file. It exits before executing the prerequisite
or extracting the client. The test requires [Inno Setup exit code 7](https://jrsoftware.org/inno-setup/documentation/topic_setupexitcodes.htm),
the architecture-specific verified hash in the log and no installation.
The separate install, repair and uninstall smoke tests use a preinstalled
runtime.

On clean Windows 11 x64 and ARM64 VMs without the runtime, also test decline,
network failure and retry, the interactive Microsoft terms and any UAC or
restart prompt. Verify startup, inference and a second offline installation.
The download-only check and a hosted runner with an existing runtime cannot
establish that these interactive cases pass.
