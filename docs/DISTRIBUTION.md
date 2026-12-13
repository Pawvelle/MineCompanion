# 构建与验收桌面客户端

从仓库根目录运行。源码调试见[开发环境](DEVELOPMENT.md)，最终用户操作见[安装与使用](../README.zh-CN.md)。本流程只生成候选安装包和校验资料。不会建立 GitHub Release，也不会请求付费服务。

## 构建输入

| 类别 | 内容与边界 |
| --- | --- |
| 开发和测试 | Git、可选 Conda、pytest、pytest-asyncio、coverage、Ruff、开发版 Swift 快捷入口。分发程序不会调用这些工具。 |
| 通用构建 | 原生 CPython 3.13.17、pip、PyInstaller 6.22.3、Node 22.23.5 与 npm、JDK 25、Gradle Wrapper 9.8.2、Loom 1.19.7。 |
| 各平台构建 | macOS Apple Silicon 上使用 clang、codesign、ditto、hdiutil，公证时需要 Xcode 的 notarytool 和 stapler。Windows 11 x64 或 ARM64 使用原生 Python 与 Node、Inno Setup 7.1.1。 |
| 产品进程 | CPython 与运行库、PySide6 Essentials / Qt / Shiboken 6.11.1、Agent 和桌面界面、Node 22.23.5、Bridge、Mineflayer 4.39.0、Pathfinder 2.4.5 和生产依赖。 |
| 推理 | llama.cpp b13065 的 llama-server、依赖库和 CPU 后端。Mac 带 Metal，Windows 使用 CPU 构建。可按需选择外部引擎。 |
| 只读资源 | 配置、模型及引擎清单、图标和皮肤、Mod 0.1.14、Fabric API 0.145.1+26.1、许可证、组件清单。 |
| 由用户选择 | 默认 GGUF 另行下载，已有模型直接引用。在线服务取决于用户授权与费用。 |
| 由游戏启动器提供 | Minecraft Java 版 26.1、账号登录、Java 25、Fabric Loader 和游戏目录。客户端不下载游戏或 JVM，不改玩家存档。 |

客户端版本在 [pyproject.toml](../pyproject.toml) 中维护。Bridge、Mod、引擎和模型单独编号。升级任何一方时分别核对接口和资源清单。开发依赖在 `requirements.txt`，构建工具在 `requirements-build.txt`，产品依赖由 `requirements-runtime.txt` 和 `desktop/requirements.txt` 固定。Python 采用二进制 wheel，首次安装工具需可信软件仓库。版本固定不能保证逐字节重现签名、时间戳、归档或安装映像。

选用 PyInstaller onedir 与 Qt 动态库，保持窗口程序冷启动时无需展开临时运行环境，便于逐文件验证、签名和替换 Qt。Nuitka 和 pyside6-deploy 也能部署桌面程序，但在这里仍需自行处理 Node、JAR、推理服务和两套安装器，同时增加 Python 到原生代码的编译步骤。保留原来的 Controller、Agent、LocalProvider 和回环协议，目录约定见[架构](ARCHITECTURE.md)。

## 本机构建

在支持的平台、可丢弃的构建目录和测试账号中执行。不要复用有用户安装的 Windows 账号，安装测试会实际安装和卸载此程序。设置 JAVA_HOME 指向 JDK 25，确保构建环境能执行 npm。推荐使用新的虚拟环境。

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install --only-binary=:all: -r requirements.txt -r requirements-build.txt
python -m scripts.release
```

Windows PowerShell 使用对应原生架构的 Python，ARM64 构建须通过 IsWow64Process2 检查。安装器自身使用 [x64 向导](https://jrsoftware.org/ishelp/topic_setup_setuparchitecture.htm)，在 Windows on Arm 由系统仿真。ISCC 路径按实际安装位置设置。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --only-binary=:all: -r requirements.txt -r requirements-build.txt
$env:ISCC = (Get-Command ISCC.exe).Source
python -m scripts.release
```

可传 `--model` 和一个外部 GGUF 绝对路径，让安装后的第二次启动做真实推理。该文件只用于验收。Windows 上将 `MC_PREVIOUS_SETUP` 设为同架构、不同版本的可信旧安装程序可测跨版本升级。缺少旧安装包时测同版覆盖修复。仅需检查展开内容时运行 `python -m scripts.freeze`。此命令会重新生成 `dist/MineCompanion` 和 Mac 应用，不能在其中存放个人文件。

### 本次本地 macOS 构建的独立解释器

本地验收使用 [python-build-standalone 20261021](https://github.com/astral-sh/python-build-standalone/releases/tag/20261021) 的 Apple Silicon CPython 3.13.17。CI 使用 actions/setup-python 提供的同版本解释器，两类构建校验值会不同。校验压缩包后，将 install_only 版本解压到构建区，用其 `python/bin/python3.13` 创建 venv。将 full 版本中的 `python/PYTHON.json` 和 `python/licenses/LICENSE.*.txt` 放入同一独立目录，设置环境变量 `MC_PYTHON_LICENSES` 为该目录的绝对路径。仅导入许可文本和内置模块静态依赖索引。

| 归档 | SHA-256 |
| --- | --- |
| cpython-3.13.17+20261021-aarch64-apple-darwin-install_only.tar.gz | `9c985cbf327425873469896ce748c7134b6deca8edb81e93c589ad2fc5aff445` |
| cpython-3.13.17+20261021-aarch64-apple-darwin-pgo+lto-full.tar.zst | `3ccb423f96990a6ac6a10e23052ba6c70144117559af097cd0c0305939dc015b` |

## 从编译到安装

1. Gradle 编译并测试 Mod。CI 只构建一次 JAR，分发给三个原生任务。本地指定 `--jar` 时仅使用受信任的同一提交产物。
2. 冻结应用并按允许清单复制资源，生产目录独立执行 `npm ci --omit=dev --ignore-scripts --no-bin-links`。Node、llama.cpp、Fabric API 和相关源码声明的 HTTPS 下载及缓存均验证固定 SHA-256，见 [stage_runtime.py](../scripts/stage_runtime.py)、[运行清单](../runtime/manifest.json)与 [notices.py](../scripts/notices.py)。
3. 拒绝目录外符号链接、模型文件名、GGUF 文件头、超大单文件、下载残片和典型私人文件。检查 Mach-O 架构、最低系统、动态链接与 Cocoa 插件，或检查 PE、DLL、Qt 插件及应用本地 VC++ 库。输出独立应用、组件清单和声明。
4. macOS 完成签名、DMG 封装、校验、只读挂载和复制，验证 Applications 链接。移动至带中文与空格的临时目录后再次启动。Windows 以当前用户权限安装到临时目录，检查卸载注册，验证修复安装、启动和卸载。测试使用隔离用户目录、模型和记忆占位文件，PATH 仅保留 System32 或指向空位置。
5. 实际打开窗口和设置，检测引擎、启动真实 Bridge 并确认未接入游戏，验证退出。每个附件必须大于 0 且小于 2 GiB。成功时在 `dist/release/` 生成安装包、CycloneDX 1.6 JSON 和各自的 `.sha256`。macOS 在输出目录运行 `shasum -a 256 -c *.sha256`，Windows 用 `Get-FileHash -Algorithm SHA256` 逐项核对。

[GitHub Actions](../.github/workflows/distribution.yml) 只使用标准托管运行器。功能分支的代码推送触发矩阵，纯文档变化跳过。工作流进入默认分支后可手动触发。测试附件仅保留 3 天，长期留存需另存。选中 `windows_model` 或在该功能分支的推送末次提交消息中显式包含 `[windows-model]` 才会在两个 Windows 任务中分别再下载约 3.03 GB，在临时目录校验模型后用已生成的安装程序测试 CPU 推理。此步骤在上传候选包之后执行，查看任务最终结论才能判断推理是否通过。GGUF 不在缓存或上传路径内。

## 签名与发布边界

- macOS 默认 ad hoc 签名仅校验本地代码完整性。配置构建账号钥匙串的 `MAC_SIGN_IDENTITY` 后按嵌套组件、应用、映像顺序使用 Developer ID。启用 Hardened Runtime，Node 单独取得 JIT 权限。设置 `MAC_NOTARY_PROFILE` 后提交 Apple 公证、装订并校验票据。需要有效 Developer ID 和预先配置的 notarytool 钥匙串项目。不要关闭 Gatekeeper。
- Windows 设置 `WINDOWS_CERT_SHA1` 指向当前用户证书库中的合法签名证书，`SIGNTOOL` 指向 Windows SDK 的 signtool.exe。使用 SHA-256 摘要及时间戳，签署客户端和安装、卸载程序。未配置时保持未签名。签名本身不保证 SmartScreen 信誉。
- 只读公共 CI 不接触发布密钥。正式对外分发前逐项处理[第三方许可清单](DISTRIBUTION_LICENSES.md)和内置 `licenses/REVIEW.txt`，随二进制提供匹配的 Qt 源码及构建说明。不要将 CI 临时附件作为长期源码供应。检查最终签名、校验文件和分发授权后再由负责人决定是否发布。

## 负责人验收步骤

1. 在全新 Apple Silicon macOS 15、Windows 11 x64 和 ARM64 机器上使用普通账号，确认没有开发工具、旧安装或模型。校验候选包来源、架构与 SHA-256。保持系统保护开启，若被拦截，记录提示并等待签名构建。
2. 选择带中文和空格的路径或拖入 Applications。断网双击，打开各页面，检查无额外终端或 Python 图标。在 100%、150%、200% 缩放和深浅主题下检查模型按钮、目录、系统图标和快捷方式。移动 Mac 应用或重启系统后再试。
3. 联网点击下载，确认实际速度、进度、暂停、退出续传和取消。下载中断网再恢复，检查只有一个任务持有同一目录锁。在校验后立即测试模型，断网重复测试。导入另一份兼容 GGUF，切换模型目录，确认原件保留。用不合规文件检查错误提示。旧版在线密钥需在核对服务地址后重新输入，使用自有获授权测试服务验证切换和凭据隔离。
4. 使用独立 26.1 测试实例和合法账号。在游戏运行中尝试更新应被拦截。退出后安装，确认 Mod 和 Fabric API 的版本。备份旧 JAR 后进行覆盖、失败恢复和重复文件测试。只在自行创建的测试存档中进行联网操作。按[真人清单](client/acceptance.md)验证 G/Y、聊天、跟随、导航、采集、合成、停止、恢复、退出、重进同一存档后记忆和另一个存档的隔离。仅使用允许伙伴加入的网络和独立授权身份。
5. 退出或模拟应用异常结束，确认当前会话的 Node、llama-server 和本机端口释放。保留配置、模型、记忆和备份的校验值，重复覆盖安装、跨版本更新、安装取消和卸载。默认卸载保留数据。Windows 非静默卸载若明确同意清理，只删除启动器配置、基础记忆、推理日志和冒烟报告。托管模型请先在模型页确认删除。外部模型、分世界记忆、备份、凭据和游戏目录均保留。
