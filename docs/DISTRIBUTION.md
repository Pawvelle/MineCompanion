# 构建与验收桌面客户端

从仓库根目录运行。源码调试见[开发环境](DEVELOPMENT.md)，最终用户操作见[安装与使用](../README.zh-CN.md)。当前版本为 [v0.2.0-preview.1](release-0.2.0-preview.1.md#简体中文)。本流程只生成候选安装包和校验资料。公开发布由维护者复核后单独进行。

## 构建输入

| 类别 | 内容与边界 |
| --- | --- |
| 开发和测试 | Git、可选 Conda、pytest、pytest-asyncio、coverage、Ruff、开发版 Swift 快捷入口。分发程序不会调用这些工具。 |
| 通用构建 | CMake 3.24+、Ninja、原生 CPython 3.13.17、pip、PyInstaller 6.22.3、Node 22.23.5 与 npm、JDK 25、Gradle Wrapper 9.8.2、Loom 1.19.7。 |
| 各平台构建 | macOS Apple Silicon 上使用 clang、codesign、ditto、hdiutil，公证时需要 Xcode 的 notarytool 和 stapler。Windows 11 x64 或 ARM64 使用原生 Python 与 Node、Inno Setup 7.1.1、LLVM clang、MSVC 14.44 C++ 目标架构开发环境和 Windows SDK。 |
| 产品进程 | CPython 与运行库、PySide6 Essentials / Qt / Shiboken 6.11.1、Agent 和桌面界面、Node 22.23.5、Bridge、Mineflayer 4.39.0、Pathfinder 2.4.5 和生产依赖。首次连接由客户端直接从 npm 获取 [三个固定版本的包](BRIDGE_LICENSES.md)，约 27 MB，校验后在用户数据目录展开，需预留 600 MB。 |
| 推理 | llama.cpp b13065 的 llama-server、依赖库和 CPU 后端。Mac 实机优先使用 Metal，检测到虚拟 Mac 时内置引擎选用 CPU。Windows 使用 CPU 构建。可按需选择外部引擎。 |
| 只读资源 | 配置、模型及引擎清单、图标和皮肤、Mod 0.1.14、Fabric API 0.145.1+26.1、许可证、组件清单。 |
| 由用户选择 | 默认 GGUF 另行下载，已有模型直接引用。在线服务取决于用户授权与费用。 |
| 由游戏启动器提供 | Minecraft Java 版 26.1、账号登录、Java 25、Fabric Loader 和游戏目录。客户端不下载游戏或 JVM，不改玩家存档。 |

[pyproject.toml](../pyproject.toml) 的 `project.version` 为安装版本 `0.2.0`，`tool.minecompanion.channel` 为 `preview.1`。[版本模块](../companion/version.py) 据此生成标识 `v0.2.0-preview.1`。安装包文件名只含数字版本。Bridge、Mod、引擎和模型单独编号。升级任何一方时分别核对接口和资源清单。开发依赖在 `requirements.txt`，构建工具在 `requirements-build.txt`，产品依赖由 `requirements-runtime.txt` 和 `desktop/requirements.txt` 固定。Python 采用二进制 wheel，首次安装工具需可信软件仓库。版本固定不能保证逐字节重现签名、时间戳、归档或安装映像。

选用 PyInstaller onedir 与 Qt 动态库，保持窗口程序冷启动时无需展开临时运行环境，便于逐文件验证、签名和替换 Qt。Nuitka 和 pyside6-deploy 也能部署桌面程序，但在这里仍需自行处理 Node、JAR、推理服务和两套安装器，同时增加 Python 到原生代码的编译步骤。保留原来的 Controller、Agent、LocalProvider 和回环协议，目录约定见[架构](ARCHITECTURE.md)。

## 本机构建

在目标架构上使用干净的 Git 检出和独立测试账号，每次构建使用空的 `dist/release/`。Windows 测试实际安装、覆盖并卸载程序，检测到已有安装会中止。设置 `JAVA_HOME` 指向 JDK 25，确认可执行 Git 和 npm。Windows 在 Visual Studio 的 MSVC 14.44 目标架构开发者命令行中执行，先确认 clang、clang++、ninja、cmake、rc.exe 与链接工具可用。运行 Mod 安装测试前退出游戏及其他 Java 进程。在 macOS 上执行下列命令。

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install --only-binary=:all: -r requirements.txt -r requirements-build.txt
python -m scripts.release --exercise-ui
python -m scripts.license_archive
```

Windows PowerShell 使用对应原生架构的 Python，ARM64 构建须通过 IsWow64Process2 检查。安装器自身使用 [x64 向导](https://jrsoftware.org/ishelp/topic_setup_setuparchitecture.htm)，在 Windows on Arm 由系统仿真。ISCC 路径按实际安装位置设置。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --only-binary=:all: -r requirements.txt -r requirements-build.txt
$env:ISCC = (Get-Command ISCC.exe).Source
python -m scripts.release --exercise-ui
python -m scripts.license_archive
```

### 安装后测试选项

| 命令 | 作用 |
| --- | --- |
| `python -m scripts.release` | 构建并安装当前平台的客户端，无模型启动，检查版本、引擎、Bridge 和退出行为。 |
| `python -m scripts.release --exercise-ui` | 额外在隔离实例中安装两个真实 JAR，验证更新、第二份 JAR 写入失败后的回滚、修复和备份。 |
| `python -m scripts.release --download` | 包含上项。通过已安装的 Qt 界面取消下载、暂停、退出、重新启动并续传完整模型，校验后立即推理。再次安装或替换应用后检查复用，并在另一个配置中导入同一外部文件。每个平台会下载约 3.03 GB。 |
| `python -m scripts.release --model "/absolute/path/to/model.gguf"` | 用已有外部模型在移动或覆盖安装后测试真实推理。模型不进入安装包。 |
| `python -m scripts.freeze` | 只生成展开的应用，重建 `dist/MineCompanion` 或 Mac 应用。勿在这些目录保留个人文件。 |

如需在 Windows 上单独重测已生成的唯一安装包，运行 `python -m scripts.check_windows_model --download`。此命令先核对安装包的 SHA-256，再执行完整下载测试。跨版本升级测试须单独运行，在测试账号中将 `MC_PREVIOUS_SETUP` 指向同架构的可信旧安装程序后执行 `python -m scripts.release`，不要与 `--exercise-ui` 或 `--download` 同用。未指定旧版本时执行同版覆盖修复。

### macOS 独立解释器选项

本地验收使用 [python-build-standalone 20261021](https://github.com/astral-sh/python-build-standalone/releases/tag/20261021) 的 Apple Silicon CPython 3.13.17。CI 使用 actions/setup-python 提供的同版本解释器，两类构建校验值会不同。校验压缩包后，将 install_only 版本解压到构建区，用其 `python/bin/python3.13` 创建 venv。将 full 版本中的 `python/PYTHON.json` 和 `python/licenses/LICENSE.*.txt` 放入同一独立目录，设置环境变量 `MC_PYTHON_LICENSES` 为该目录的绝对路径。仅导入许可文本和内置模块静态依赖索引。

| 归档 | SHA-256 |
| --- | --- |
| cpython-3.13.17+20261021-aarch64-apple-darwin-install_only.tar.gz | `9c985cbf327425873469896ce748c7134b6deca8edb81e93c589ad2fc5aff445` |
| cpython-3.13.17+20261021-aarch64-apple-darwin-pgo+lto-full.tar.zst | `3ccb423f96990a6ac6a10e23052ba6c70144117559af097cd0c0305939dc015b` |

## 从编译到安装

1. Gradle 编译并测试 Mod。指定 `--jar` 时仅使用受信任的同一提交产物。构建将版本标识、Git 提交和工作区状态写入只读资源的 `build-info.json`，安装后再次比对。CI 拒绝脏工作区或与 `GITHUB_SHA` 不符的提交。
2. 冻结应用并按允许清单复制资源，生产目录独立执行 `npm ci --omit=dev --ignore-scripts --no-bin-links`。Node、llama.cpp、Fabric API 源码和相关声明的 HTTPS 下载及缓存均验证固定 SHA-256，见 [stage_runtime.py](../scripts/stage_runtime.py)、[固定引擎源码和编译选项](../scripts/build_engine.py)与 [notices.py](../scripts/notices.py)。
3. 拒绝目录外符号链接、模型文件名、GGUF 文件头、超大单文件、下载残片和典型私人文件。检查 Mach-O 架构、最低系统、动态链接与 Cocoa 插件，或检查 PE、DLL、Qt 插件，排除应用本地 VC++ 库，另由安装程序检测[系统运行库](WINDOWS_LICENSES.md)。输出独立应用、组件清单和声明。
4. macOS 完成签名、DMG 封装、校验、只读挂载和复制，验证 Applications 链接。移动至带中文与空格的临时目录后再次启动。Windows 以当前用户权限安装到临时目录，检查卸载注册，验证修复安装、启动和卸载。测试使用隔离用户目录、模型和记忆占位文件，PATH 仅保留 System32 或指向空位置。
5. 检查 Qt 窗口和设置、引擎版本、真实 Bridge 的未连接状态及退出行为。`scripts.release` 在 `dist/release/` 中生成安装包、CycloneDX 1.6 清单 `*.cdx.json` 及校验文件。只有带有真实模型的测试才覆盖推理。
6. 在同一检出中运行 `python -m scripts.license_archive`，从展开的应用生成各平台的 `*-notices.zip`、`*.review.txt` 及校验文件。macOS 构建还从 `build/distribution/downloads/qt-sources/` 核验并归档 Qt 6.11.1 的 `qtbase`、`qtsvg`、`qtimageformats`、`qttranslations` 和 `pyside-setup` 五份源码，输出 `MineCompanion-0.2.0-qt-sources.zip`，内含 `SHA256SUMS`。
7. 每个附件必须大于 0 且小于 2 GiB。macOS 在输出目录运行 `shasum -a 256 -c *.sha256`，Windows 用 `Get-FileHash -Algorithm SHA256` 逐项核对。核对三个平台的 `build-info.json` 和同次构建的安装测试结果，不能混用不同提交或历史校验文件。

## GitHub Actions

[桌面工作流](../.github/workflows/distribution.yml) 使用 GitHub 标准托管运行器。日常回归与制作候选安装包分开执行。

| 触发方式 | 范围 |
| --- | --- |
| 向 `main` 推送或向 `main` 提交 Pull Request | 运行代码回归，默认不下载模型。 |
| 手动 `workflow_dispatch`、推送 `v*` 标签，或推送的末次提交消息明确含 `[preview-build]` | 对同一提交构建 macOS ARM64、Windows x64 和 Windows ARM64 三种安装包并进行安装验证。标签必须与版本模块生成的标识相同。 |
| 手动构建勾选 `real_model`，或在 `[preview-build]` 旁加上 `[real-model]` | 在打包任务中另行执行安装后真实下载和推理。检查该步骤的结果，跳过时不得计为通过。 |

打包时，Gradle 单独生成的项目 Mod JAR 通过 `fabric-client` 在任务间传递，保留 1 天。三种安装包均执行 `--exercise-ui` 对应检查。每个目标额外执行一次完整模型测试时，三个任务合计下载约 9.1 GB 模型数据。

仓库变量 `MC_PREVIEW_RECIPIENT` 只填写 age 收件人公钥。配置后，[加密脚本](../scripts/seal_candidate.py) 核对归档文件清单、构建身份、大小和 SHA-256，安装包及配套资料仅以 `dist/private/*.zip.age` 上传，保留 1 天。未配置公钥时不上传候选安装包。受控本机解密后，先核对 `*.build.json` 中的 `tag`、`commit`、`clean` 与所有校验文件，再用于内部验收。

解密私钥留在受控本机，不能写入仓库、工作流或日志。模型、账号、存档、密钥和个人配置均不进入候选归档。工作流不会创建标签或发布 GitHub Release。

## 签名与发布边界

- macOS 默认 ad hoc 签名仅校验本地代码完整性。配置构建账号钥匙串的 `MAC_SIGN_IDENTITY` 后按嵌套组件、应用、映像顺序使用 Developer ID。启用 Hardened Runtime，Node 单独取得 JIT 权限。设置 `MAC_NOTARY_PROFILE` 后提交 Apple 公证、装订并校验票据。需要有效 Developer ID 和预先配置的 notarytool 钥匙串项目。不要关闭 Gatekeeper。
- Windows 设置 `WINDOWS_CERT_SHA1` 指向当前用户证书库中的合法签名证书，`SIGNTOOL` 指向 Windows SDK 的 signtool.exe。使用 SHA-256 摘要及时间戳，签署客户端和安装、卸载程序。未配置时保持未签名。签名本身不保证 SmartScreen 信誉。
- 对外分发前逐项处理[第三方授权要求](DISTRIBUTION_LICENSES.md)和内置 `licenses/REVIEW.txt`，核实 vec3、minecraft-data、Visual C++ 运行库等组件的授权与声明。生成归档不代表已取得许可。公开分发时需随二进制提供匹配的 Qt 源码和构建、替换说明，临时 CI 附件无法满足长期获取要求。

## 负责人验收步骤

1. 在全新 Apple Silicon macOS 15、Windows 11 x64 和 ARM64 机器上使用普通账号，确认没有开发工具、旧安装或模型。校验候选包来源、架构与 SHA-256。保持系统保护开启，若被拦截，记录提示并停止安装。
2. 选择带中文和空格的路径或拖入 Applications。断网双击，打开各页面，检查无额外终端或 Python 图标。在 100%、150%、200% 缩放和深浅主题下检查模型按钮、目录、系统图标和快捷方式。移动 Mac 应用或重启系统后再试。
3. 联网点击下载，确认实际速度、进度、暂停、退出续传和取消。下载中断网再恢复，检查只有一个任务持有同一目录锁。在校验后立即测试模型，断网重复测试。导入另一份兼容 GGUF，切换模型目录，确认原件保留。用不合规文件检查错误提示。旧版在线密钥需在核对服务地址后重新输入，使用自有获授权测试服务验证切换和凭据隔离。
4. 使用独立 26.1 测试实例和合法账号。在游戏运行中尝试更新应被拦截。退出后安装，确认 Mod 和 Fabric API 的版本。备份旧 JAR 后进行覆盖、失败恢复和重复文件测试。只在自行创建的测试存档中进行联网操作。按[真人清单](client/acceptance.md)验证 G/Y、聊天、跟随、导航、采集、合成、停止、恢复、退出、重进同一存档后记忆和另一个存档的隔离。仅使用允许伙伴加入的网络和独立授权身份。
5. 退出或模拟应用异常结束，确认当前会话的 Node、llama-server 和本机端口释放。保留配置、模型、记忆和备份的校验值，重复覆盖安装、跨版本更新、安装取消和卸载。默认卸载保留数据。Windows 非静默卸载若明确同意清理，只删除启动器配置、基础记忆、推理日志和冒烟报告。托管模型请先在模型页确认删除。外部模型、分世界记忆、备份、凭据和游戏目录均保留。
