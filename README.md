<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
    <img src="docs/assets/banner-light.svg" width="100%" alt="MineCompanion">
  </picture>
</p>

<p align="center">
  <strong>An AI companion who joins your Minecraft world.</strong><br>
  Talk in chat, explore together, and pick up where you left off.
</p>

<p align="center">
  <a href="#download"><img src="docs/assets/version.svg" alt="v0.2.0-preview.1"></a>
  <a href="client-mod/README.md"><img src="docs/assets/minecraft.svg" alt="Minecraft Java 26.1 · Fabric"></a>
  <a href="LICENSE"><img src="docs/assets/license.svg" alt="MIT License"></a>
</p>

<p align="center">
  <b>English</b> · <a href="README.zh-CN.md">简体中文</a>
  <br><br>
  <a href="#download"><strong>Download</strong></a>　·　<a href="#playing-together">Play guide</a>　·　<a href="#architecture">Architecture</a>　·　<a href="docs/README.md">Docs</a>　·　<a href="CONTRIBUTING.md">Contribute</a>
</p>

<p align="center">
  <a href="docs/assets/launcher.webp"><img src="docs/assets/launcher.webp" width="41%" alt="macOS launcher connected to the world"></a>
  <a href="docs/assets/meadow.webp"><img src="docs/assets/meadow.webp" width="55%" alt="Alex and MineCompanion in a meadow by the water"></a>
</p>

MineCompanion plays alongside you as a separate character in **Minecraft Java Edition**. Ask her to make a stone pickaxe and she can check her inventory, work out which tools are missing, and look for materials. Ask her to remember your base and she can recall its coordinates when you return to the same save.

![Ask MineCompanion to remember the base and recall its coordinates in chat](docs/assets/chat.webp)

<details>
<summary>See the status panel, inventory and default skin</summary>

<p align="center">
  <a href="docs/assets/status.webp"><img src="docs/assets/status.webp" width="49%" alt="Task, health, hunger, dimension and position"></a>
  <a href="docs/assets/inventory.webp"><img src="docs/assets/inventory.webp" width="49%" alt="Empty equipment and inventory slots alongside a recalled habit"></a>
</p>

![The bundled Slim skin in daylight](docs/assets/companion.webp)

[Capture notes](docs/README.md#screenshots) · [Launcher animation](docs/client/refresh/intro.mp4)
</details>

## What you can do together

| While you play | What your companion does |
| --- | --- |
| Explore | Follow you, scout nearby resources and keep track of places you name. |
| Gather and make things | Break recipes into prerequisites, collect materials, craft and smelt. Check the result against inventory changes. |
| Change plans | Switch tasks, pause and resume supported work, or ask you for supplies or directions when blocked. |
| Stay safe | Watch health and hunger, eat when supplies allow, and react to nearby danger. |
| Return later | Recall preferences and habits from conversation. Keep shared events and landmarks tied to the right save. |

## MineCompanion Architect

**In development on `feature/architect`.** The v0.2.0-preview.1 downloads below predate Architect. In this source build, open **建筑工作台** (Architect) and choose a landmark such as **比萨斜塔** (Leaning Tower of Pisa). Review the [reference measurements and estimates](docs/architect/LANDMARKS.md), rotate the blueprint and inspect individual floors. The built-in designs work offline without an API key. You can also import a local mesh, GeoJSON footprint or Java NBT/Sponge v3 blueprint.

Online references are optional. They fetch credited Commons thumbnails and may send an unrecognized landmark name to Wikidata. [Model-assisted design](docs/architect/DEEPSEEK.md) has a separate budget and confirmation for sharing your brief and optional image.

**Use a backed-up test world for construction.** Stop the survival companion first. Architect requires the matching development mod and a local Java 26.1 world. The owner must be in Creative mode and have server administrator permissions. Opening to LAN is unnecessary. Previewing a design never authorizes a write. Check the world, dimension and bounds before approving. Rollback can remove the plan's own blocks, but changes such as grass turning to dirt may remain.

[Architecture](docs/architect/ARCHITECTURE.md) · [In-game validation and limitations](docs/architect/VALIDATION.md) · [Feature matrix](docs/architect/FEATURE_PARITY.md)

## Download

**[Download v0.2.0-preview.1](https://github.com/Pawvelle/MineCompanion/releases/tag/v0.2.0-preview.1)** · [Course walkthrough](docs/COURSE_ACCEPTANCE.md#english-quick-check) · [Release notes](docs/release-0.2.0-preview.1.md#english) · [SHA-256 checksums](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/SHA256SUMS)

The same standalone app targets all three platforms. It includes the local inference engine, Minecraft client mod and Fabric API. **Model weights are a separate, optional download.** You can open the app offline without a model, Conda, Python, Node.js or a terminal. Minecraft and its launcher are separate.

| Computer | Preview installer |
| --- | --- |
| Mac with Apple silicon, macOS 15 or later | [MineCompanion-0.2.0-macOS-arm64.dmg](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/MineCompanion-0.2.0-macOS-arm64.dmg) |
| Windows 11 on Intel or AMD, x64 | [MineCompanion-0.2.0-Windows-x64-Setup.exe](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/MineCompanion-0.2.0-Windows-x64-Setup.exe) |
| Windows 11 on Arm, ARM64 | [MineCompanion-0.2.0-Windows-arm64-Setup.exe](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/MineCompanion-0.2.0-Windows-arm64-Setup.exe) |

### macOS

Check **Apple menu → About This Mac** for an Apple M-series chip. Open the disk image, drag **MineCompanion** to **Applications**, then launch it from there. This build has an ad hoc signature only. Without a Developer ID signature or Apple notarization, [Gatekeeper](https://support.apple.com/en-us/102445) may block the app. Keep Gatekeeper enabled.

### Windows

Check **Settings → System → About → System type**. Run the matching setup wizard for your user account, choose whether to add a desktop shortcut, then open **MineCompanion** from Start. If the system runtime is missing, Setup offers to download and verify Microsoft Visual C++ directly from Microsoft. Review its terms and follow the prompts. Windows may request administrator approval or a restart. On Arm, Windows emulates the x64 installer. The app and bundled runtimes target native ARM64.

The installers are unsigned. [Microsoft Defender SmartScreen](https://learn.microsoft.com/en-us/windows/security/operating-system-security/virus-and-threat-protection/microsoft-defender-smartscreen/) may warn about an unfamiliar app. Keep it enabled. Both architectures have been tested on hosted runners. Windows 11 consumer hardware still needs testing.

## Choose a model

You can explore the app first. When ready, open **设置 → 模型** (Settings → Model). Much of the interface is in Simplified Chinese.

<p align="center">
  <a href="docs/assets/model-manager.png"><img src="docs/assets/model-manager.png" width="680" alt="Model settings before download, showing Qwen3.5-4B, the storage folder and GGUF import"></a>
</p>

| Option | How to set it up |
| --- | --- |
| Recommended local model | Choose **本地 llama.cpp** and click **Download model**. The app downloads **Qwen3.5-4B** (Q4_K_M GGUF, 3.03 GB) only on request. It checks the file size and SHA-256 before selecting the model. You can then run inference offline without restarting the app. |
| Your own local model | Choose **本地 llama.cpp → Import…** and pick a compatible `.gguf` file. The app reads it in place. Leave **Engine (optional)** blank to use the built-in engine. |
| Online service | Choose OpenAI, Anthropic Claude, Google Gemini, DeepSeek or OpenAI-compatible. Enter the model ID and API key, then confirm the provider's Base URL. You can skip the local download entirely. |

Select **保存并返回** (Save and return). If a companion is already running, stop it and start it again to switch models.

**Pause** keeps partial downloads for **Resume**, even after closing the app. **Cancel** discards the partial download. Use **Show folder** or **Move…** to manage storage. The folder in the screenshot is an example. App upgrades normally reuse the model. [Model source on Hugging Face](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/tree/8d43d974efc48399cb58957ad49c8b26bf5a109c) · [Version, checksum and Apache-2.0 license information](models/manifest.json)

> Online tests and play may incur charges and send conversations, game context and relevant memories to your provider. Keys are stored per provider and service URL in macOS Keychain or Windows Credential Manager. When upgrading from the source version, check the URL and enter your key again. If secure storage is unavailable, you may need to enter the key again next time.

## Set up Minecraft

1. Sign in through your Minecraft launcher. Create a dedicated **Minecraft Java 26.1** instance with **Fabric Loader 0.20.1** and **Java 25**. [Prism Launcher](https://prismlauncher.org/) is one option. Launch the instance once, then quit the game and other Java applications.
2. In MineCompanion, open **设置 → 客户端 Mod** (Client mod). Pick the detected instance or use **选择实例目录…** to locate it. Check the path carefully. Profiles sharing a game folder also share installed mods.
3. Click **安装或修复** (Install or repair) if offered. MineCompanion backs up replaced files and checks the bundled client mod and Fabric API. Click **重新检查** to check again after changes.
4. Start the same instance and enter a single-player world. On a trusted network, choose **Esc → Open to LAN → Start LAN World**. Repeat each time you reopen the world. Cheats are unnecessary.
5. Check the detected player and model. If the world requires authentication, select **设置 → 游戏连接 → 微软账号** and use a separate licensed Minecraft account for your companion. Click **启动伙伴** (Start) and follow any Microsoft sign-in prompts. Once the companion joins, close the Minecraft menus and press **G**.

**Connect to the internet for first companion startup.** The app downloads and verifies [three components](docs/BRIDGE_LICENSES.md) directly from npm. Allow about 27 MB of traffic and 600 MB of free space. The app reuses this installation.

Use the default offline LAN option only where the server allows offline identities and bots. Offline model inference does not change Minecraft's account requirements.

> **Preview coverage.** On macOS, the mod loaded in Minecraft 26.1, opened both chat panels and reported the LAN port. The test world required authentication. A companion joining with a second account, live chat and in-world tasks remain unverified in this preview.

## Playing together

| Key | Action |
| --- | --- |
| <kbd>G</kbd> | Open chat. Select **资料** for tasks, health, inventory and equipment. |
| <kbd>Y</kbd> | Open quick chat without leaving the game view. Press **Enter** to send. |
| <kbd>T</kbd> | Open vanilla chat. Others may see it. The launcher keeps companion chat separate by default. |
| <kbd>Esc</kbd> | Go back or close the panel. The current task keeps running. |

Try a short request in Chinese. When a task is blocked, the chat panel can suggest ways to help. You can bring the missing item or lead the way.

- **陪我去附近探索。** Explore nearby with me.
- **帮我找点吃的。** Find us something to eat.
- **帮我制作一把石镐。** Make me a stone pickaxe.
- **先停一下，过来跟着我。** Pause and follow me.
- **继续刚才没有完成的事情。** Resume the previous task.

**Task controls.** Use **继续** when a task can resume. **停止** in chat cancels the task. **停止伙伴** in the launcher disconnects the companion and shuts down services started by the launcher.

**Memory.** Try `记住这里是基地` (mark home) and `基地在哪？` (where is home?). Use `查看自动记忆`, `关闭自动记忆` or `清空自动记忆` to review, disable or clear automatic memories. Clearing these leaves manual notes and history intact. Preferences follow the player and companion. Shared events and locations need a recognized local save to persist across sessions. Manual connections lack that save identity. [Memory and privacy](docs/client/memory.md)

**Appearance.** In **设置 → 伙伴外观**, preview a **64×64 PNG**, pick **Classic** or **Slim**, or restore the official Slim skin. Changes apply live to the paired offline companion on this client. Other players do not receive the skin. [Client guide](docs/client/client-refresh.md)

## System requirements

- Use a [listed platform](#download), Minecraft Java **26.1**, Java **25** and Fabric Loader **0.18.4** or later. The desktop app supplies Fabric API **0.145.1+26.1**. Your Minecraft launcher manages Java and Fabric Loader.
- For the recommended model, we recommend **4 GB** of extra disk space and **16 GB of RAM**. An online provider uses less local memory and needs internet access.

## Troubleshooting

| Problem | What to try |
| --- | --- |
| Download interrupted or model fails to load | Check free disk space, then select **Resume** or **Verify** in model settings. Close memory-heavy apps and try **测试模型连接** (Test connection). |
| Waiting for a world | Open the world to LAN again. To connect manually, enable **设置 → 游戏连接 → 手动填写服务器和玩家信息**. Enter the host (`127.0.0.1` on this computer), current LAN port and exact player name. Save and restart the companion. |
| The companion cannot join | Check the current port, the server's account requirements and its rules for bots. Use a different name for the companion. |
| Fabric reports an error or G does nothing | Quit Minecraft, recheck the instance and look for duplicate mod versions. Check key bindings and close other menus before pressing G. |
| Moving from a source checkout | Import the existing GGUF directly. To bring over memories, stop the companion, open **设置 → 高级选项 → Import from source…** and choose the old project folder. Keep a backup. |

Difficult terrain and missing materials can stop a task. Models can misremember events. Use the status panel for live values. [Report an issue](https://github.com/Pawvelle/MineCompanion/issues) with sensitive details removed. Keep credentials, saves and plaintext memories private.

## Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-dark.svg">
  <img src="docs/assets/architecture-light.svg" width="100%" alt="Desktop and Fabric connect to Python, which calls models and controls the companion through Mineflayer">
</picture>

The [launcher](desktop/) reads local world information from the [Fabric client](client-mod/) and starts the session. The [Python runtime](companion/) combines observations, memory and model decisions, checks permissions and verifies results. The [Node bridge](bridge/) connects the companion to the game and reports what happened.

[Architecture](docs/ARCHITECTURE.md) · [API contracts](contracts/) · [Research and benchmarks](docs/README.md#research) · [Development and testing](docs/DEVELOPMENT.md) · [Packaging and distribution](docs/DISTRIBUTION.md) · [Contributing](CONTRIBUTING.md)

## Acknowledgements

**Architect.** [Minecraft Architecture Workbench](https://github.com/richard20061103-gif/minecraft-architecture-workbench) inspired the design, preview, approval and verification workflow. We also studied [Minecraft Builder Skill](https://github.com/mattzh72/minecraft-builder-skill), [Lodestone](https://github.com/mattzh72/lodestone), [Arnis](https://github.com/louis-e/arnis), [GDPC](https://github.com/avdstaaij/gdpc) and [Trimesh](https://github.com/mikedh/trimesh). Thanks to the photographers credited in the [landmark catalogue](docs/architect/LANDMARKS.md). [Pinned sources](docs/architect/UPSTREAM_SOURCE_MAP.md) · [Notices and asset credits](docs/THIRD_PARTY_NOTICES.md#minecompanion-architect)

**Runtime.** [Mineflayer](https://github.com/PrismarineJS/mineflayer) and [Pathfinder](https://github.com/PrismarineJS/mineflayer-pathfinder) connect and move the companion. [minecraft-data](https://github.com/PrismarineJS/minecraft-data) supplies items and recipes. [Fabric API](https://github.com/FabricMC/fabric-api) and [Qt for Python](https://doc.qt.io/qtforpython-6/) power the interfaces. [llama.cpp](https://github.com/ggml-org/llama.cpp) runs [Qwen](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF) locally.

**Adaptations.** [Mindcraft](https://github.com/mindcraft-bots/mindcraft) and [Mindcraft CE](https://github.com/mindcraft-ce/mindcraft-ce) informed ports of resource planning, memory and task controls. [Voyager](https://github.com/MineDojo/Voyager) and [MineDojo](https://github.com/MineDojo/MineDojo) informed adaptations of context handling, observations and verification. [Source mapping](docs/REFERENCES.md) · [Notices](docs/THIRD_PARTY_NOTICES.md)

**Research.** We studied [Numen AI](https://github.com/Dwinovo/minecraft-numen) and [Baritone](https://github.com/cabaletta/baritone) for interaction and navigation. The runtime design draws on research into [LangChain](https://github.com/langchain-ai/langchain), [LangGraph](https://github.com/langchain-ai/langgraph), [OpenAI Agents SDK](https://github.com/openai/openai-agents-python), [AutoGen](https://github.com/microsoft/autogen), [CrewAI](https://github.com/crewAIInc/crewAI), [Pydantic AI](https://github.com/pydantic/pydantic-ai) and [Google ADK](https://github.com/google/adk-python). These projects are research references only. [Papers and design notes](docs/agent-v3/situated-research.md)

## License

This release uses Qt, PySide6 and Shiboken 6.11.1 under LGPLv3. You may replace these shared libraries with compatible modified versions and reverse engineer the application to debug your changes.

MineCompanion is released under the [MIT License](LICENSE). Third-party components retain their own licenses. See [distribution notices and source information](docs/DISTRIBUTION_LICENSES.md). This unofficial project is independent of Mojang and Microsoft and is neither sponsored nor endorsed by them.
