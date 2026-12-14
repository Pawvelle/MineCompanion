<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
    <img src="docs/assets/banner-light.svg" width="100%" alt="MineCompanion">
  </picture>
</p>

<p align="center">
  <strong>Someone else in your single-player world remembers where home is.</strong><br>
  MineCompanion brings an AI companion and a 3D design studio to Minecraft Java Edition.
</p>

<p align="center">
  <b>English</b> · <a href="README.zh-CN.md">简体中文</a><br>
  <a href="#download">Download</a> · <a href="#quick-start">Quick start</a> · <a href="#architecture-showcase">Visit the gallery</a> · <a href="#troubleshooting">Troubleshooting</a> · <a href="docs/README.md">Docs</a>
</p>

<p align="center">
  <a href="#set-up-minecraft"><img src="docs/assets/minecraft.svg" alt="Minecraft Java 26.1 · Fabric"></a>
  <a href="https://github.com/Pawvelle/MineCompanion/releases/tag/v0.3.0"><img src="docs/assets/version.svg" alt="MineCompanion v0.3.0"></a>
  <a href="LICENSE"><img src="docs/assets/license.svg" alt="MIT License"></a>
</p>

<p align="center">
  <a href="#survival-companion"><img src="docs/assets/meadow.webp" width="49%" alt="Player and companion in a meadow"></a>
  <a href="#creative-architect"><img src="showcase/architecture/images/03-1.jpg" width="49%" alt="Terraces of Malibu Residence overlooking the coast at sunset"></a>
  <br>
  <sub>Captured in Minecraft · <a href="docs/README.md#screenshots">Meeting in the meadow</a> · <a href="showcase/architecture/malibu-residence/headland/">Sunset on the Malibu headland</a></sub>
</p>

You went out for wood. One river, two hills and a surprisingly deep cave later, you're down to three torches. Which way was home again?

Before you head out, ask your companion to remember the spot by your front door. Now you can ask for the coordinates from halfway up a mountain. [Survival Companion](#survival-companion) joins your Minecraft Java world as a second character, with its own inventory and a pair of hands to help gather materials and craft tools.

And if you find a stretch of coast on the way back that deserves a second home, open [Creative Architect](#creative-architect). Turn the terrace toward the water. See how many steps it takes to reach the front door. Check what would change on the hillside before you place a single block.

## Quick start

| What sounds fun? | Start here |
| --- | --- |
| Take a companion along | [Install the app](#download) → [Choose a model](#choose-a-model) → [Install the mods](#set-up-minecraft) → [Meet in game](#survival-companion) |
| Peek inside an observatory | [Install the app](#download) → [Download the blueprint](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/observatory.nbt) → [Open it offline](#a-tour-of-the-observatory). No game, model or account needed. |
| Build in your own world | [Install the app](#download) → [Set up Minecraft](#set-up-minecraft) → [Pick a blueprint](#creative-architect) → [Survey and build](#build-in-your-world) |

> [!TIP]
> **Upgrading from the 0.2.0 preview?** Quit the old app and Minecraft first. After installing v0.3.0, open **Settings → Client mod** and [install or repair](#set-up-minecraft) the mod for your existing instance before you play. The old mod lacks the Architect service.

## Download

[MineCompanion v0.3.0](https://github.com/Pawvelle/MineCompanion/releases/tag/v0.3.0) brings **Survival Companion** and **Creative Architect** together in one app. All three installers include the local inference engine, MineCompanion client mod **0.1.15** and Fabric API. You can skip Python and Node.js. Use your game launcher to set up Minecraft, Java and Fabric Loader. Only local inference needs a model download.

| Platform | Direct download |
| --- | --- |
| Windows 11 · Intel or AMD | [Windows x64 installer](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/MineCompanion-0.3.0-Windows-x64-Setup.exe) |
| Windows 11 · Arm | [Windows ARM64 installer](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/MineCompanion-0.3.0-Windows-arm64-Setup.exe) |
| macOS 15 or later · Apple silicon | [Mac ARM64 disk image](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/MineCompanion-0.3.0-macOS-arm64.dmg) |
| Linux or Intel Mac | [Experimental source setup](#run-both-modes-from-source) only. Unverified on hardware. |

<details>
<summary><b>Check your download before installing</b></summary>

Download [SHA256SUMS](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/SHA256SUMS) from the same release. Open a terminal in your download folder. Compare all 64 characters of the result with the entry for your file, ignoring letter case. If they differ, stop and download a fresh copy from the release page.

On Windows, run the PowerShell command for your processor.

```powershell
Get-FileHash .\MineCompanion-0.3.0-Windows-x64-Setup.exe -Algorithm SHA256
Get-FileHash .\MineCompanion-0.3.0-Windows-arm64-Setup.exe -Algorithm SHA256
```

On macOS, use Terminal.

```sh
shasum -a 256 MineCompanion-0.3.0-macOS-arm64.dmg
```

</details>

Windows installers are unsigned. The Mac build has an ad hoc signature and is unnotarized. If your system blocks installation, leave its protections on and check the [release notes](https://github.com/Pawvelle/MineCompanion/releases/tag/v0.3.0).

### Windows 11

1. Press <kbd>Win</kbd> + <kbd>I</kbd>. Open **System → About** and check **System type**. Choose **x64** for an x64-based processor or **ARM64** for an Arm-based processor. On Arm, only the installer runs under x64 emulation.
2. Run the verified `.exe` and install for your user account. If prompted, let Setup download the Visual C++ runtime from Microsoft, review its terms and install it. If a restart is required, reopen Setup afterwards.
3. Open **MineCompanion** from Start and [pick a mode](#choose-a-model).

### macOS

1. Open **Apple menu → About This Mac**. Check for an Apple M-series chip and macOS 15 or later.
2. Double-click the verified `.dmg`, drag **MineCompanion.app** into **Applications**, then eject the disk image.
3. Open **MineCompanion** from Applications and [pick a mode](#choose-a-model).

<sub>The dual-mode development build has been <a href="docs/architect/END_TO_END_VALIDATION.md">tested in Minecraft on Apple silicon</a>. Full playthroughs on Windows x64 and ARM64 hardware and multiplayer with two licensed accounts still need testing.</sub>

<details>
<summary>See both home screens</summary>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/app/dark-en-companion.png">
    <img src="docs/assets/app/light-en-companion.png" width="49%" alt="Companion home with model, world and player status">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/app/dark-en-entry.png">
    <img src="docs/assets/app/light-en-entry.png" width="49%" alt="Architect home with the landmark picker, import and library">
  </picture>
</p>

</details>

## Choose a model

Look for **Companion** and **Architect** at the top of the home screen. Switch between English and 简体中文 under **Settings → Appearance → Language** (设置 → 界面设置 → 界面语言). You can also change the theme there.

**Here to build?** Go straight to [the observatory](#a-tour-of-the-observatory). For a companion, open **Settings → Companion model** and choose how to run it.

- **On your computer.** Choose **Local llama.cpp** (本地 llama.cpp) and **Download model** (下载默认模型), or **Import** (导入…) a compatible GGUF. The default [Qwen3.5-4B Q4_K_M](models/manifest.json) is 3.03 GB. Allow 4 GB of free disk space and preferably 16 GB of RAM. Downloads can resume. Check that the model is selected after verification. In the packaged app, leave the external engine field blank.
- **Through a provider.** Choose OpenAI, Claude, Gemini, DeepSeek or an OpenAI-compatible service. Check the base URL and enter the model ID and API key. The provider may receive conversation history and relevant memories. Even a connection test can incur charges.

Click **Test connection** (测试模型连接), then **Save and return** (保存并返回). You can test a verified local model offline. Reconnect before starting your companion for the first time.

<a name="connect-minecraft"></a>

## Set up Minecraft

1. **Create a separate instance.** Sign into the [game launcher](https://www.minecraft.net/en-us/download) with a licensed account. Use **Java Edition 26.1** and **Java 25**. Prism and Modrinth can create a Fabric instance. With the official launcher, run vanilla 26.1 once and quit. Open the [Fabric installer](https://fabricmc.net/use/installer/), select Client, 26.1 and Loader **0.20.1** (minimum 0.18.4), install and select the new Fabric profile. Bedrock is unsupported.
2. **Run that Fabric profile once.** At the main menu, quit Minecraft and all other Java apps. In MineCompanion, open **Settings → Client mod** (设置 → 客户端 Mod). Choose the root of your Prism or Modrinth instance, or the game folder containing `versions/`. Selecting `mods/` directly won't work.
3. **Install both JARs.** Verify the destination. Click **Install or repair** (安装或修复), confirm, then **Check again** (重新检查). The desktop app installs client mod 0.1.15 and Fabric API 0.145.1+26.1 together. With the source build, also put [Fabric API 0.145.1+26.1](https://modrinth.com/mod/fabric-api/version/0.145.1%2B26.1) in that instance's game folder under `mods/`.
4. **Restart the same profile** and create a single-player test world. Only [Survival Companion](#survival-companion) needs LAN. [Creative Architect](#creative-architect) connects directly to the local single-player world.

<details>
<summary>Instance missing? Find your game folder manually</summary>

Click **Select instance folder** (选择实例目录…). The official launcher uses these defaults. If you chose a custom game directory, check the profile settings and confirm the target `mods/` belongs to the instance you actually play.

| System | Default game folder | How to find it |
| --- | --- | --- |
| Windows | `%APPDATA%\.minecraft` | Press <kbd>Win</kbd> + <kbd>R</kbd>, paste the path and press Enter |
| macOS | `~/Library/Application Support/minecraft` | In Finder, press <kbd>⌘</kbd> + <kbd>⇧</kbd> + <kbd>G</kbd> and paste the path |
| Linux | `~/.minecraft` | Show hidden files in your file manager |

For Prism or Modrinth, open the instance folder from the launcher. Look for the directory containing `mmc-pack.json` (Prism) or `profile.json` (Modrinth).

</details>

> [!TIP]
> The updater can keep the old JAR filename. Use **Check again** to confirm the installed mod version is **0.1.15**. For manual installation from source, back up and move the old JAR out first. Take the JAR without `-sources` from `client-mod/build/libs/` and keep one copy of each mod. [Mod installation guide](client-mod/README.md)

## Survival Companion

1. On a trusted network, use **Esc → Open to LAN → Start LAN World**. Repeat each time you reopen the save. Check the detected player and port in the desktop app.
2. If the world requires authentication, go to **Settings → Game connection → Authentication** (设置 → 游戏连接 → 账号认证), pick **Microsoft account** (微软账号) and save. The companion needs a **second licensed account**. Use an offline identity only where allowed.
3. Click **Start companion** (启动伙伴). The packaged app [downloads and verifies its connection components](docs/BRIDGE_LICENSES.md) from npm on first use. Allow about 27 MB of downloads and 600 MB of free space. If prompted, complete Microsoft's sign-in using the displayed code. Wait for **Companion joined** (伙伴已加入世界) and keep the desktop app open.
4. Press <kbd>G</kbd> in game to chat. Open **资料** for tasks, health and inventory. Use <kbd>Y</kbd> for quick chat on the move. Other players may see vanilla chat sent with <kbd>T</kbd>.

**Try a short trip first.** The built-in place commands recognize Chinese, so you can paste the examples below.

| Try saying | What to look for |
| --- | --- |
| `跟着我` · Follow me | Walk a few blocks, stop and look back. |
| `帮我做一把石镐` · Make me a stone pickaxe | Check your companion's inventory for sticks and cobblestone. Success depends on available resources and a path to them. |
| `记住这里是基地` · Remember this as home, then `基地在哪？` · Where's home? | Mark your location while your companion can see you. With automatic save detection, you can ask again next time you visit this world. |

![The in-game chat records a base and recalls the same coordinates](docs/assets/chat.webp)

<kbd>Esc</kbd> closes the panel while the task continues. Send `停止` to stop the task and wait for confirmation. To leave the world, choose **Stop companion** (停止伙伴) in the desktop app.

<details>
<summary>What carries over between worlds? Can I change the skin?</summary>

Try `我每次出门都带一张床` (“I always pack a bed”). Preferences follow the player and companion name pair. Places and shared experiences belong to a save. On manual connections, places last only for that session. Use `查看自动记忆` to review impressions or `关闭自动记忆` to pause them. Memory is stored locally in plain text. Keep secrets out of chat. [Memory and privacy](docs/client/memory.md)

Change the tone under **Settings → Personality**. Under **Companion skin**, preview a 64 × 64 PNG in Classic or Slim format. The skin is rendered locally for the paired offline companion. [Appearance and controls](docs/client/client-refresh.md)

<img src="docs/assets/status.webp" width="49%" alt="Health and current task"> <img src="docs/assets/inventory.webp" width="49%" alt="Companion inventory and equipment">

</details>

## Creative Architect

### A tour of the observatory

We gave Codex one round of feedback on this design. Keep the dome and the arcade, but give the entrance a little blue and gold. Can you spot the star above the door?

<p align="center">
  <img src="docs/architect/showcase/draft.png" width="49%" alt="First draft with the dome and arcade">
  <img src="docs/architect/showcase/observatory.png" width="49%" alt="Revised entrance with a blue and gold star">
  <br>
  <sub>First draft on the left, revision on the right · <a href="docs/architect/SHOWCASE.md">How it was designed in Architect</a></sub>
</p>

1. Open **Architect → Offline** in the dual-mode app. In **Options**, switch off **Auto-survey** and **Online research**.
2. [Download observatory.nbt](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/observatory.nbt). Click **Import** and choose the file you just saved. Look for **4,368 blocks** in the preview. If you cloned the repository, you can also use [the included copy](docs/architect/showcase/observatory.nbt).
3. Drag to orbit, scroll to zoom, right-drag or Shift-drag to pan and double-click to reset. Lower the layer slider a little at a time to see what's under the dome.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/app/dark-en-preview.png">
    <img src="docs/assets/app/light-en-preview.png" width="100%" alt="Observatory preview with a layer selector and structure checks">
  </picture>
</p>

Starting from scratch? Pick a [Landmark](docs/architect/LANDMARKS.md), or select **Custom → Modern museum** and click **Create blueprint** for a built-in offline design. With [Codex or an API](#models-and-costs), describe the small things that matter to you. Try *a hillside library with a downhill entrance and a porch deep enough to sit outside in the rain*.

### Build in your world

1. **Back up your save and start in a test world.** Stop the companion before building or rolling back. Switching tabs keeps tasks running. The local world owner needs Creative mode, build permission and server administrator privileges. Remote servers are unsupported.
2. **Find a site.** Wait for chunks to load, then open **Survey → Compare sites**. Where does the door lead? How high will the foundations be? Which trees would come down? If nothing fits, move into open ground or scale down and survey again.
3. **Review the changes.** Select **Review build**. Check the world, dimension, blueprint version, bounds, removals and total edits. Tick the confirmation and choose **Approve build**. Changing the design or placement requires another review.
4. **Take a walk inside.** Architect builds in batches and reads back the blocks. You can pause or cancel between batches. Blocks already placed stay in the world. Try the stairs, walk through the front door and see if the view from the window is what you had in mind.

After a disconnect, go back to the same save and reopen the original build record in **Library**. Review **Roll back** separately. Only recorded edits that can still be verified safely are eligible. Grass growth, other players and mods can leave changes behind. [Building and recovery](docs/architect/ACCEPTANCE.md)

Use **More** to export a Java structure `.nbt`, Sponge v3 `.schem` or PNG view. Imported blueprints carry geometry and materials. To keep working with the original model, reopen an eligible session in **Task history** and use **Feedback**. [Reusing designs](docs/architect/SHOWCASE_HANDOFF.md) · [3D meshes](docs/architect/VOXEL.md)

## Architecture Showcase

[![In-game views of Notre-Dame, the Bank of China Tower, Malibu Residence and Nocturne Citadel](showcase/architecture/images/cover.jpg)](showcase/architecture/README.md)

Every building here comes with a blueprint, right up to the half-million-block skyline of Nocturne Citadel. Open `showcase/architecture/index.html` locally in your browser, click a photograph and use the arrow keys to walk through the gallery.

| Project | Width × height × depth | Blueprint blocks | Try it |
| --- | --- | ---: | --- |
| [Notre-Dame de Paris](showcase/architecture/notre-dame/) | 72 × 144 × 190 | 130,722 | [Blueprint](showcase/architecture/notre-dame/blueprints/body.schem) |
| [Bank of China Tower](showcase/architecture/bank-of-china-tower/) | 53 × 233 × 57 | 47,730 | [Blueprint](showcase/architecture/bank-of-china-tower/blueprints/body.schem) |
| [Malibu Residence](showcase/architecture/malibu-residence/headland/) | 99 × 24 × 101 | 21,634 | [Blueprint](showcase/architecture/malibu-residence/headland/blueprints/body.schem) |
| [Nocturne Citadel](showcase/architecture/nocturne-citadel-r5/) | 298 × 251 × 262 | 489,643 | [Seven-part assembly](showcase/architecture/README.md#reproduce-the-blueprints--离线重放) |

These four designs came from programs written with Codex during development. MineCompanion imported the blueprints, surveyed natural terrain, built in batches with player approval and checked each target block in game. Your world gets its own survey and approval. [Build records](showcase/architecture/manifest.json)

## Models and costs

Architect has its own settings, separate from the [companion model](#choose-a-model). **Offline** supports imports, local edits and built-in designs. Leave **Online research** off for local-only use. Enabling it fetches public images and may send unfamiliar landmark names to Wikidata.

<a name="connect-codex"></a>

<details>
<summary><b>Design and revise with Codex</b></summary>

1. Install the [official CLI](https://developers.openai.com/codex/cli/) separately. The adapter currently accepts **0.177.x** and checks capabilities. **0.177.4** was tested on Apple silicon.
2. Choose **Codex → Connect → Check connection**. If detection fails, select the official native executable under **Advanced settings → Choose CLI**. Click **Sign in to ChatGPT** and authorize Architect in your browser. Keep tokens and the callback URL private.
3. Choose a model, adjust reasoning effort and tool limits in **Advanced settings**, then **Save settings**. Review usage and outgoing data each round. Access depends on your plan and workspace. Architect pauses if it cannot confirm included usage. [Setup and limits](docs/architect/CODEX_INTEGRATION.md)

</details>

<details>
<summary><b>Design with DeepSeek or a compatible API</b></summary>

Choose **API → Set budget**. Enter the endpoint, a dedicated key and model ID. Click **Check models**, set a positive USD budget for the run and save. Custom endpoints also need input and output rates. A zero budget blocks generation. Your provider determines the actual charge. [Cost controls](docs/architect/DEEPSEEK.md)

</details>

Online design may send your brief, approved reference image, terrain summary and design data. Share only material you have permission to send. Building in your world always needs separate approval.

## Troubleshooting

| What happened? | What to check |
| --- | --- |
| Architect is missing | Quit the old preview and open [v0.3.0](#download). If blueprints open but surveys fail, [check for client mod 0.1.15](#set-up-minecraft) in that instance. |
| G opens the panel but nobody joins | The panel can open before the companion connects. Reopen the world to LAN, confirm the port and account, then check for **Companion joined** on the desktop. |
| Missing connection components | The packaged app needs access to npm on first use. From source, check that `node -v` reports 22.x and rerun `scripts/setup.py` with your virtual environment's Python from the project root. |
| No site fits | Let the surrounding chunks load, move to open ground, turn the building or try a smaller design. [Site selection](docs/architect/SITE_SELECTION.md) |

Still stuck? [Open an issue](https://github.com/Pawvelle/MineCompanion/issues) with your OS, CPU architecture, install method, steps and a redacted error message. Keep account details, keys, raw logs and saves private.

## Run both modes from source

**Optional.** You can skip this section if you installed the desktop app. For Conda, see the [development guide](docs/DEVELOPMENT.md).

Install [Git](https://git-scm.com/downloads/) and [Python 3.13](https://www.python.org/downloads/) (3.12 also works). To play in game, install [JDK 25](https://adoptium.net/temurin/releases/?version=25) and point `JAVA_HOME` to it. Survival Companion also needs [Node.js 22.23.5 with npm](https://nodejs.org/en/download/archive/v22.23.5). Match your CPU architecture and reopen your terminal.

Choose one set of commands below. **Just exploring blueprints?** After the Python dependencies install, jump to the last line. Companion may show “Setup incomplete”. You can still switch to Architect. The first full build downloads dependencies using the included Gradle Wrapper.

<details>
<summary><b>Windows x64 / ARM64 · PowerShell</b></summary>

```powershell
git clone --depth 1 --branch main https://github.com/Pawvelle/MineCompanion.git
cd MineCompanion
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r desktop/requirements.txt
.\.venv\Scripts\python.exe scripts/setup.py
$env:MINECOMPANION_PYTHON = (Resolve-Path .\.venv\Scripts\python.exe).Path
Push-Location client-mod
try { .\gradlew.bat --no-daemon build } finally { Pop-Location }
.\.venv\Scripts\python.exe -m desktop.app
```

For Python 3.12, substitute `py -3.12` for `py -3.13`. Next time, run just the last line from the project root.

</details>

<details>
<summary><b>macOS / Linux · Terminal</b></summary>

```sh
git clone --depth 1 --branch main https://github.com/Pawvelle/MineCompanion.git
cd MineCompanion
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -r desktop/requirements.txt
python scripts/setup.py
(cd client-mod && ./gradlew --no-daemon build)
python -m desktop.app
```

For Python 3.12, substitute `python3.12` for `python3.13`. Linux needs a graphical desktop and Python's `venv` module. Next time, run `.venv/bin/python -m desktop.app` from the project root.

</details>

**Running the companion locally from source?** Before testing your model, close the desktop app, set up the engine below and reopen the app. Run download commands from the project root with `curl` available. Skip this step with the packaged app or an online model.

- Windows x64 / ARM64 — `.\.venv\Scripts\python.exe scripts/setup.py --runtime-only`
- Apple silicon — `.venv/bin/python scripts/setup.py --runtime-only`
- Linux / Intel Mac — Supply a compatible [llama-server](https://github.com/ggml-org/llama.cpp/releases) under **Settings → Companion model → Engine (optional)**. On Linux, companion API keys last only for the current session.

## Architecture

The [PySide6 desktop](desktop/) handles previews and approvals. The [Python core](companion/) manages memory, planning and scheduling. The [Mineflayer bridge](bridge/) drives the companion in game. [Architect](companion/architect/) turns designs into blocks and the [Fabric client](client-mod/) applies approved changes on the local integrated server.

[Docs](docs/README.md) · [Development and tests](docs/DEVELOPMENT.md) · [Agent harness](docs/architect/AGENT_HARNESS.md) · [Building SDK](docs/architect/BUILDING_SDK.md) · [In-game verification](docs/architect/END_TO_END_VALIDATION.md) · [Contributing](CONTRIBUTING.md)

## Acknowledgements

[Minecraft Architecture Workbench](https://github.com/richard20061103-gif/minecraft-architecture-workbench) inspired the design, preview and review workflow. Thanks to the [landmark photographers](docs/architect/LANDMARKS.md) and the authors of the [building and geometry tools we studied](docs/architect/UPSTREAM_SOURCE_MAP.md).

MineCompanion uses [Mineflayer](https://github.com/PrismarineJS/mineflayer), [Pathfinder](https://github.com/PrismarineJS/mineflayer-pathfinder), [Fabric API](https://github.com/FabricMC/fabric-api), [Qt for Python](https://doc.qt.io/qtforpython-6/) and [llama.cpp](https://github.com/ggml-org/llama.cpp). Our [source map](docs/REFERENCES.md) credits adaptations from Mindcraft, Mindcraft CE, Voyager and MineDojo. [Research](docs/README.md#research) · [Third-party notices](docs/THIRD_PARTY_NOTICES.md)

## License

MineCompanion is available under the [MIT License](LICENSE). Third-party components retain their own licenses. Qt, PySide6 and Shiboken 6.11.1 are distributed under LGPLv3. You may replace these shared libraries with compatible modified versions and reverse engineer the application to debug those changes. [Licenses and corresponding sources](docs/DISTRIBUTION_LICENSES.md)

An unofficial project, independent of and unaffiliated with Mojang and Microsoft.
