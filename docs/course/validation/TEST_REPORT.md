# MineCompanion 课程测试报告

- 日期：2026-12-13
- 分支：`test/course-validation`
- 源码提交：`7793e3fbf1848845a3e51e3f95db368e252a6517`
- 公开发行物：`v0.2.0-preview.1` 的 `MineCompanion-0.2.0-macOS-arm64.dmg`
- 安装包内嵌构建：`91f2a8cb05700aa4fa01525e001a303d01ff209e`，干净工作区
- 测试人：课程测试与验收负责人
- 结论范围：只覆盖本机实际跑过的 macOS 安装、桌面客户端、本地模型和源码回归。Windows 安装包与真实 Minecraft 游戏未测。

公开安装包比当前分支早 3 个提交。这 3 个提交是文档和链接检查，不改变已发布的二进制。源码回归对应当前分支；安装和推理对应已发布的 DMG。

## 1. 环境

| 项目 | 实测 |
| --- | --- |
| 电脑 | Apple M4，24 GB 内存，macOS 15.7.1（24G231），arm64 |
| Gatekeeper | `spctl --status` 为 assessments enabled，测试中保持开启 |
| 系统 Python | 3.9.6，不满足项目要求，未用于测试 |
| 测试 Python | python-build-standalone CPython 3.13.17，校验值 `9c985cbf327425873469896ce748c7134b6deca8edb81e93c589ad2fc5aff445` |
| Node.js / npm | 22.23.5 / 10.9.9，校验值 `e7131995759b61a0170b646010d2ad35a5d37b4cb0d471f3e8317eac6f742f3d` |
| Java | 仅有 JDK 21.0.10。没有 JDK 25，因此没有运行 Gradle |
| Minecraft | `/Applications` 中没有 Minecraft 或 Prism Launcher，也没有游戏数据目录 |
| 付费 API | 未配置，未调用 |

源码依赖安装在仓库外的虚拟环境中。Bridge 依赖通过 `python scripts/setup.py` 执行 `npm ci`，安装 92 个锁定包。没有下载第二份模型到源码目录。

## 2. 公开发行版安装与启动

按 [课程验收指南](../../COURSE_ACCEPTANCE.md) 的 macOS 路径操作。

1. 从 Release 下载 `MineCompanion-0.2.0-macOS-arm64.dmg`，大小 97.4 MB。
2. SHA-256 为 `aa3d43e2800c973cf9d59c77fbccf6b932c5126ba2f90512b4bddbf23d4b7896`，与 Release 的 `SHA256SUMS` 一致。
3. 只读挂载磁盘映像。映像内有 `MineCompanion.app` 和指向 `/Applications` 的链接。
4. 用 `ditto` 复制到 `/Applications/MineCompanion.app`。
5. `codesign --verify --strict` 通过。签名为 ad hoc，`TeamIdentifier=not set`。
6. `spctl --assess --type execute` 结果为 **rejected**。这次安装包由 curl 取得，没有浏览器隔离属性，随后 `open -a` 仍启动了进程。
7. 进程为 `/Applications/MineCompanion.app/Contents/MacOS/MineCompanion`。收到焦点信号后，主窗口几何尺寸为 830×656。模型页可见「本地 llama.cpp」和「Q4_K_M · 3.03 GB」。

安装包内没有 `.gguf` 权重。内置资源为：

- Fabric API `fabric-api-0.145.1+26.1.jar`
- 伙伴 Mod `minecompanion-client-0.1.14.jar`
- llama.cpp `b13065`，提交 `5bc3f57a4c96b5dc1e3537404643a969db190c2e`
- `Info.plist` 中 `CFBundleShortVersionString` 为 `0.2.0`，`MineCompanionRelease` 为 `v0.2.0-preview.1`

首次启动时控制台出现 `IMKCFRunLoopWakeUpReliable` 消息。窗口和后续自检都继续完成，未把它记为功能失败。

## 3. 已安装客户端自检

在隔离目录 `MC-验收-公开版` 中运行已安装程序的 `--smoke-test`。设置 `MINECOMPANION_NO_KEYRING=1`，不写入真实钥匙串，也不连接游戏。

| 阶段 | 结果 | 证据 |
| --- | --- | --- |
| `--ui-mods` | 通过 | 版本 `0.2.0`，标识 `v0.2.0-preview.1`，Qt `6.11.1`，Mod `0.1.14`，引擎可执行。临时实例完成安装、校验、第二份 JAR 写入失败后的回滚、修复和备份核对 |
| `--ui-begin` | 通过 | 取消后不保留残片；暂停后保留 4,039,572 字节。在线配置使用无效地址和随机测试密钥，密钥没有写入配置文件 |
| `--ui-resume` | 通过 | 从暂停点续传到 3,032,091,584 字节。独立 SHA-256 为 `217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14`，与 `models/manifest.json` 一致。下载完成后立即推理，耗时 16.03 秒 |
| 断网推理 | 通过 | 用 `sandbox-exec` 禁止访问远程网络，只允许本机回环。对已校验的 GGUF 再次执行 `--smoke-test`，`inference` 为 true |

推理日志中有 `load_tensors`、`model loaded`、`prompt eval time`，并记录 `offloaded 33/33 layers`。没有内存分配失败。Bridge 在没有游戏监听时返回 `disconnected`，符合「不能把发现或面板打开推断为伙伴已加入」的边界。

首次 Bridge 自检已从 npm 取得锁定的连接组件，并展开到隔离目录。没有把这些文件提交到仓库。

## 4. 模拟测试

环境补齐后，在仓库根目录执行：

```sh
python -m ruff check .
MC_TEST_BRIDGE=1 python -m pytest -q -ra --tb=line
node --test --test-timeout=15000 tests/node/*.test.cjs
```

| 检查 | 结果 |
| --- | --- |
| Ruff | 通过 |
| pytest | **547 passed，4 skipped**，34.60 秒。跳过项都标注 `requires native Windows` |
| Node 语法检查 | `bridge/index.js`、`bridge/perception.js`、`bridge/actions/*.js` 通过 |
| Node 测试 | **40 passed**，约 6.4 秒 |

第一次 pytest 在尚未执行 `python scripts/setup.py` 时得到 61 failed、485 passed、5 skipped。失败集中在缺少 `minecraft-data` 和 Bridge 模块，例如版本落到 `fallback`、`缺少游戏连接组件`。安装锁定依赖后，这 61 项全部通过，完整回归为 547 passed。因此这 61 项是环境未准备完，不是产品缺陷。

模拟层覆盖了这些边界，且本次全部通过：

- 不兼容 GGUF、错误文件头、损坏文件和过大文件被拒绝。
- 下载取消只删除残片；暂停后可续传；错误的 HTTP Range 不会拼接进文件。
- 密钥按服务地址隔离，不写入配置文件。
- 停止、恢复、权限、记忆按玩家和存档隔离，以及手动连接不持久化未绑定世界。
- 采集、合成、烧炼、交付、进食和探索技能在替身世界中的参数与失败返回。

这些结果不能代替真实模型和真实游戏。

## 5. 真实模型

只使用本地 Qwen3.5-4B Q4_K_M 和安装包内的 llama.cpp。未调用 OpenAI、Anthropic、Gemini、DeepSeek 或其他付费接口。

| 检查 | 结果 |
| --- | --- |
| 按需下载 | 通过。取消与暂停后，续传得到清单中的大小和 SHA-256 |
| 安装后立即推理 | 通过。16.03 秒，Metal 卸载 33/33 层 |
| 禁止远程网络后再次推理 | 通过。`inference: true` |
| 源码 `scripts/check_local_model` 的多场景提示词 | 未执行。安装包路径已经覆盖真实权重和真实引擎，没有再跑一套源码提示词场景 |

## 6. 真实 Minecraft

本机不具备验收指南要求的条件，以下全部 **未执行**：

- 新建 Minecraft Java 26.1 实例，Fabric Loader 0.20.1，Java 25
- 把 Mod 安装进真实游戏目录并在游戏中加载
- 对局域网开放、发现玩家和端口
- 游戏内按 G、Y 打开面板
- 第二个微软账号加入世界
- 自然语言对话、跟随、采集、合成、停止、恢复和跨存档长期记忆

没有游戏客户端，也没有绕过账号认证。面板或端口发现均未在真实游戏中检查。历史文档里的 LAN 记录不属于本次测试。

Gradle 与 Fabric 单元测试同样未执行，因为本机只有 JDK 21。

## 7. 缺陷与限制

本次已执行范围内没有确认的功能缺陷。Gatekeeper 拒绝 ad hoc 签名是发行说明已经写明的状态。详见 [BUGS.md](BUGS.md)。

未覆盖：

- Windows 11 x64 与 ARM64 安装包
- 浏览器下载后的隔离属性是否弹出系统拦截
- 物理键盘、中文输入法和长时间游玩
- 真实游戏中的对话、跟随、采集、合成、停止、恢复和记忆
- JDK 25 下的 Mod 构建测试

## 8. 结论

公开发行的 macOS arm64 预览版可以安装并启动。默认模型可以暂停、取消、续传，校验后能在本机完成推理，断网后仍可推理。源码模拟回归和 Node 动作测试通过。真实 Minecraft 玩法没有测试，不能写成通过。
