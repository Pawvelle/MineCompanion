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
  <a href="CHANGELOG.md"><img src="docs/assets/version.svg" alt="v0.1.0"></a>
  <a href="client-mod/README.md"><img src="docs/assets/minecraft.svg" alt="Minecraft Java 26.1 · Fabric"></a>
  <a href="LICENSE"><img src="docs/assets/license.svg" alt="MIT License"></a>
</p>

<p align="center">
  <b>English</b> · <a href="README.zh-CN.md">简体中文</a>
  <br><br>
  <a href="#quick-start">Quick start</a>　·　<a href="#playing-together">Play guide</a>　·　<a href="#architecture">Architecture</a>　·　<a href="docs/README.md">Docs</a>　·　<a href="CONTRIBUTING.md">Contribute</a>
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

## Quick start

**Already set up?** Open a world to LAN, open MineCompanion, select **启动伙伴** and press **G** in the game. [Jump to the controls](#playing-together).

This is a **source release**. Build the client mod and launcher below. There is no packaged installer. The current UI and most tested prompts are in Simplified Chinese.

### 1. Check your setup

| Component | What you need |
| --- | --- |
| Platform | Apple Silicon macOS is the tested path. Windows x64 and ARM64 have runtime downloads but lack end-to-end verification. Linux and Intel Macs require a separate local runtime or an online model. |
| Game | Minecraft Java **26.1**, Fabric Loader **0.20.1** (minimum **0.18.4**), Fabric API **0.145.1+26.1**. Use **JDK 25** to build the mod. |
| Tools | Git, curl and Conda (Miniconda, Miniforge or Anaconda). [environment.yml](environment.yml) pins Python **3.12.16** and Node.js **22.23.5**. The macOS app also needs Xcode Command Line Tools. |
| Local model | Tested on an M4 with **16 GB** unified memory. Allow **4 GB** for the model and runtime alone, plus room for Minecraft, Conda and Gradle caches. Smaller machines may benefit from Lite with an online model. |

### 2. Install the app dependencies

Use a Conda-enabled terminal. On Windows, use an initialized PowerShell session. On macOS, run `xcode-select --install` if the command line tools are missing. Keep this environment active for the remaining steps.

```sh
git clone https://github.com/Pawvelle/MineCompanion.git
cd MineCompanion
conda env create -f environment.yml
conda activate minecompanion
python -m pip install -r desktop/requirements.txt
```

Already have the project environment? Skip creation. To refresh the pinned dependencies, run `conda env update -f environment.yml` and repeat the desktop install.

**Pick one setup command.** Both install the Node bridge with `npm ci` and use the same agent.

**Full** · Local play on Apple Silicon or Windows. Downloads [Qwen3.5-4B Q4_K_M](models/manifest.json) (3.03 GB) and [llama.cpp b13065](runtime/manifest.json). Existing valid weights are reused.

```sh
python scripts/setup.py --edition full
```

**Lite** · Bring your own GGUF and `llama-server`, or use an online provider. No model or inference binary is downloaded.

```sh
python scripts/setup.py --edition lite
```

### 3. Install the Fabric client

Use [Prism Launcher](https://prismlauncher.org/) or a compatible launcher. Create a **26.1** instance, select Fabric Loader **0.20.1** and Java **25**, then launch once and exit Minecraft. Build the mod for your platform.

**macOS**

```sh
export JAVA_HOME="$(/usr/libexec/java_home -v 25)"
(cd client-mod && ./gradlew --no-daemon build)
```

**Windows PowerShell** · Set `JAVA_HOME` to JDK 25 first.

```powershell
cd client-mod
.\gradlew.bat --no-daemon build
cd ..
```

On Linux, set `JAVA_HOME` to JDK 25 and run `(cd client-mod && ./gradlew --no-daemon build)`. The first build needs internet access.

In Prism, open **Edit → Mods → Add file** for the instance. Add both files below, or copy them into the instance’s `minecraft/mods/` directory. Only the player’s client needs the mod.

- [Fabric API](https://modrinth.com/mod/fabric-api/versions?g=26.1) `0.145.1+26.1`
- `client-mod/build/libs/minecompanion-client-0.1.14.jar`

Keep a single MineCompanion JAR and skip `-sources.jar`. For an existing `MineCompanion-Fabric-26.1` Prism instance, close the game and use **设置 → 客户端 Mod → 备份并更新** after building. [Mod guide](client-mod/README.md)

### 4. Open MineCompanion

On macOS, generate the app once, then double-click **MineCompanion.app** in the project directory. Keep the checkout and environment in place. Rebuild after moving them.

```sh
python scripts/build_app.py
```

For Windows, Linux or direct startup on macOS, run the launcher from the activated environment.

```sh
python -m desktop.app
```

### 5. Choose a model

Open **设置 → 模型** (Settings → Model). Select **保存并返回** to save your choices for the next session.

**Local.** Select **本地 llama.cpp**. Full normally fills in both paths. The launcher uses a saved path first, then looks for a single `.gguf` in `models/` and for `llama-server` under `runtime/` or on `PATH`. To use another compatible model, select its GGUF file and the executable (`llama-server.exe` on Windows) directly. Choose a model that follows structured instructions. Readiness is checked during startup, so a separate test is optional.

**Online.** Choose OpenAI, Anthropic Claude, Gemini, DeepSeek or OpenAI-compatible. Check the **model ID** (模型名称), enter the **API key** and confirm the provider’s **Base URL**. For a compatible service use its API root, such as `https://api.example.com/v1`. Only use an endpoint you trust.

> Online tests and play may cost money and send conversation, game context and relevant memories to the provider. The launcher uses macOS Keychain when available. Without a working keyring, the key may last only for this session. Keep credentials out of Git.

### 6. Join your first world

1. Enter a single-player world in the modded instance. Press **Esc → Open to LAN → Start LAN World**. Use a trusted network. Cheats are unnecessary. Repeat when you reopen the world.
2. Open the launcher. Check the player and model. The mod reports the local integrated server’s LAN port and player name automatically.
3. Select **启动伙伴** (Start). Wait for **伙伴已加入世界** (Joined). Look for the companion in the world, close other menus and press **G**. The panel connects locally without asking for a token.

**Identity.** The owner is your exact in-game name. The companion needs a distinct identity. The desktop defaults to offline LAN, which only works where that identity is explicitly allowed. For authenticated play, use a separate licensed account on a server that permits bots. Complete the first Microsoft device sign-in through the [CLI](#command-line), then select **微软账号** under **设置 → 游戏连接**.

**Manual connection.** For multiple worlds, a remote server or failed discovery, open **设置 → 游戏连接**, enable **手动填写服务器和玩家信息** and enter host (`127.0.0.1` for this computer), current port and owner name. Save and restart the companion. Uncheck the option to restore discovery.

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

### Command line

<details>
<summary>Run the agent without the launcher</summary>

Activate `minecompanion` in the project root. Replace `51234` with the current port and `AlexSnow` with your in-game name. Microsoft is the CLI default. Follow the device sign-in instructions if prompted. Add `--auth offline` only where offline identities are allowed.

```sh
python main.py --edition full --provider local --host 127.0.0.1 --port 51234 --owner AlexSnow --client-port 0 --no-native-chat
```

For an OpenAI-compatible endpoint, copy [.env.example](.env.example) to `.env` locally, set `MINECOMPANION_API_KEY` and replace the example URL and `MODEL_ID`.

```sh
python main.py --edition lite --provider openai_compatible --base-url https://api.example.com/v1 --model MODEL_ID --host 127.0.0.1 --port 51234 --owner AlexSnow --client-port 0 --no-native-chat
```

`--client-port 0` selects a free local panel port. Omit both `--client-port 0` and `--no-native-chat` for vanilla chat without the mod. Press **Ctrl+C** to end the session.
</details>

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| The model will not load | Check both paths, available memory and the executable’s platform. Run `python scripts/download_model.py` to verify or resume the default GGUF. See **日志 → 高级诊断** for details. |
| The launcher is waiting for a world | Enter a single-player world, open LAN again and turn off manual mode. Close other instances or use manual connection. |
| The companion cannot join | Check the port shown in this session, the server’s account requirements and whether it allows bots. The companion must have a different name. |
| Fabric fails or G does nothing | Check the instance, Minecraft, Loader and API versions. Remove duplicate client JARs with the game closed. Check key conflicts and close other menus before pressing G. |

**Limits.** Terrain, missing resources and long interruptions can defeat a plan. A small model may misremember events or give an inaccurate answer. Check the status panel for live values. [Validation scope](docs/release-0.1.0.md) · [Report a problem](https://github.com/Pawvelle/MineCompanion/issues)

Keep `.local/` and `~/.minecompanion/` private. Back up your settings and plaintext memories before moving the project. Redact logs and never share credentials, world files or personal memories in an issue.

## Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-dark.svg">
  <img src="docs/assets/architecture-light.svg" width="100%" alt="Desktop and Fabric connect to Python, which calls models and controls the companion through Mineflayer">
</picture>

The [launcher](desktop/) reads local world information from the [Fabric client](client-mod/) and starts the session. The [Python runtime](companion/) combines observations, memory and model decisions, checks permissions and verifies results. The [Node bridge](bridge/) connects the companion to the game and reports what happened.

[Architecture](docs/ARCHITECTURE.md) · [API contracts](contracts/) · [Research and benchmarks](docs/README.md#research) · [Development](docs/DEVELOPMENT.md) · [Contributing](CONTRIBUTING.md)

## Acknowledgements

**Runtime.** [Mineflayer](https://github.com/PrismarineJS/mineflayer) and [Pathfinder](https://github.com/PrismarineJS/mineflayer-pathfinder) connect and move the companion. [minecraft-data](https://github.com/PrismarineJS/minecraft-data) supplies items and recipes. [Fabric API](https://github.com/FabricMC/fabric-api) and [Qt for Python](https://doc.qt.io/qtforpython-6/) power the interfaces. [llama.cpp](https://github.com/ggml-org/llama.cpp) runs [Qwen](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF) locally.

**Adaptations.** [Mindcraft](https://github.com/mindcraft-bots/mindcraft) and [Mindcraft CE](https://github.com/mindcraft-ce/mindcraft-ce) informed ports of resource planning, memory and task controls. [Voyager](https://github.com/MineDojo/Voyager) and [MineDojo](https://github.com/MineDojo/MineDojo) informed adaptations of context handling, observations and verification. [Source mapping](docs/REFERENCES.md) · [Notices](docs/THIRD_PARTY_NOTICES.md)

**Research.** We studied [Numen AI](https://github.com/Dwinovo/minecraft-numen) and [Baritone](https://github.com/cabaletta/baritone) for interaction and navigation. The runtime design draws on research into [LangChain](https://github.com/langchain-ai/langchain), [LangGraph](https://github.com/langchain-ai/langgraph), [OpenAI Agents SDK](https://github.com/openai/openai-agents-python), [AutoGen](https://github.com/microsoft/autogen), [CrewAI](https://github.com/crewAIInc/crewAI), [Pydantic AI](https://github.com/pydantic/pydantic-ai) and [Google ADK](https://github.com/google/adk-python). These projects are research references only. [Papers and design notes](docs/agent-v3/situated-research.md)

## License

MineCompanion is released under the [MIT License](LICENSE). Third-party components retain their own licenses. This unofficial project is independent of Mojang and Microsoft and is neither sponsored nor endorsed by them.
