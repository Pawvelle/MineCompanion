<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
    <img src="docs/assets/banner-light.svg" width="100%" alt="MineCompanion">
  </picture>
</p>

<p align="center">
  <strong>“Hang on. What if we lived here?”</strong><br>
  An AI companion and a 3D building studio for Minecraft Java Edition.
</p>

<p align="center">
  <a href="#download"><b>Download</b></a> · <a href="#quick-start">Start</a> · <a href="#architecture-showcase">Gallery</a> · <a href="#troubleshooting">Help</a> · <a href="README.zh-CN.md">Chinese</a>
</p>

<p align="center">
  <a href="#set-up-minecraft"><img src="docs/assets/minecraft.svg" width="154" alt="Minecraft Java 26.1 with Fabric"></a>
  <a href="https://github.com/Pawvelle/MineCompanion/releases/tag/v0.3.0"><img src="docs/assets/version.svg" width="89" alt="Version 0.3.0"></a>
  <a href="LICENSE"><img src="docs/assets/license.svg" width="80" alt="MIT License"></a>
</p>

<p align="center">
  <a href="#survival-companion"><img src="docs/assets/readme/companion.jpg" width="49%" alt="Companion — two players among the cornflowers"></a>
  <a href="#creative-architect"><img src="docs/assets/readme/architect.jpg" width="49%" alt="Architect — a house on the headland at sunset"></a>
</p>

You went out for oak. Now you're standing on a cliff, the sun is going down, and you've found the exact spot for a kitchen window.

In **Companion**, your companion joins your world with a backpack of their own. Ask them to follow you down to the beach or help make a pickaxe. In **Architect**, you can turn a house around on the hillside, check where the front steps land, then decide whether to build it.

## Quick start

[**Get MineCompanion**](#download) for Windows or Mac. Both modes come in the same app.

- **I have five minutes.** [Open the observatory](#a-tour-of-the-observatory) and take the roof off. No game, model or account needed.
- **I have a survival world.** [Choose a model](#choose-a-model), [install the mods](#set-up-minecraft), then [invite your companion](#survival-companion).
- **I have a hill in mind.** [Set up Minecraft](#set-up-minecraft) and [try a build](#build-in-your-world) in a copy of your Creative world.

## Architecture Showcase

Look between the bell towers of Notre-Dame. We caught the sun just as it slipped behind the spire.

[![In-game photographs of the west front of Notre-Dame, the Bank of China Tower, a seaside home and the entire skyline of Nocturne Citadel](showcase/architecture/images/cover.jpg)](showcase/architecture/README.md)

| In the photo | Blocks | Blueprints |
| --- | ---: | --- |
| 01 · [Notre-Dame de Paris](showcase/architecture/README.md#notre-dame-de-paris) | 130,722 | [Cathedral schematic](showcase/architecture/notre-dame/blueprints/body.schem) |
| 02 · [Bank of China Tower](showcase/architecture/README.md#bank-of-china-tower) | 47,730 | [Tower schematic](showcase/architecture/bank-of-china-tower/blueprints/body.schem) |
| 03 · [Malibu Residence](showcase/architecture/README.md#malibu-residence) | 21,634 | [House schematic](showcase/architecture/malibu-residence/headland/blueprints/body.schem) |
| 04 · [Nocturne Citadel](showcase/architecture/README.md#nocturne-citadel) | 489,643 | [Seven blueprints and assembly order](showcase/architecture/README.md#assembly) |

We wrote these four designs with Codex during development. MineCompanion imported the blueprints, surveyed the terrain, built with player approval and [checked every edit in game](showcase/architecture/manifest.json). Open a schematic link and choose **Download raw file** on GitHub. You can [walk through the photo album](showcase/architecture/README.md) or open `showcase/architecture/index.html` locally and browse with the arrow keys.

## Download

All three [v0.3.0 installers](https://github.com/Pawvelle/MineCompanion/releases/tag/v0.3.0) include the desktop app, local inference engine, client mod **0.1.15** and Fabric API. No separate Python or Node.js installation required.

| Your computer | Download | Install |
| --- | --- | --- |
| Windows 11 · Intel or AMD | [Windows x64 · EXE](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/MineCompanion-0.3.0-Windows-x64-Setup.exe) | [Windows steps](#windows-11) |
| Windows 11 · Arm | [Windows ARM64 · EXE](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/MineCompanion-0.3.0-Windows-arm64-Setup.exe) | [Windows steps](#windows-11) |
| macOS 15 or later · Apple silicon | [Mac ARM64 · DMG](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/MineCompanion-0.3.0-macOS-arm64.dmg) | [Mac steps](#macos) |
| Linux or Intel Mac | [Run from source](#run-both-modes-from-source) | Experimental, unverified on hardware |

> [!IMPORTANT]
> **Upgrading from the preview?** Quit Minecraft and the old app first. After installing, select your existing instance under **Settings → Client mod** and click **Install or repair**. Architect needs the new mod to talk to your world.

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

Windows installers are unsigned. The Mac app is ad hoc signed and hasn't been notarized by Apple. Keep system protections on. If installation is blocked, see the [release notes](https://github.com/Pawvelle/MineCompanion/releases/tag/v0.3.0).

### Windows 11

1. Press <kbd>Win</kbd> + <kbd>I</kbd> and check **System → About → System type**. Match x64 or ARM64 to the download above. On Arm, only the setup wizard runs under x64 emulation.
2. Run the verified `.exe` for your user account. If Setup offers to download Microsoft's Visual C++ runtime, review the terms and install it. Reopen Setup after any required restart.
3. Launch **MineCompanion** from Start.

### macOS

1. In **Apple menu → About This Mac**, check for an Apple M-series chip and macOS 15 or later.
2. Open the verified `.dmg`, drag **MineCompanion.app** to **Applications** and eject the disk image.
3. Launch **MineCompanion** from Applications.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/app/dark-en-companion.png">
    <img src="docs/assets/app/light-en-companion.png" width="49%" alt="Companion home">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/app/dark-en-entry.png">
    <img src="docs/assets/app/light-en-entry.png" width="49%" alt="Architect home">
  </picture>
  <br>
  <sub>Switch modes at the top. Choose your language in <b>Settings → Appearance → Language</b>.</sub>
</p>

<sub>All three installers passed <a href="https://github.com/Pawvelle/MineCompanion/actions/runs/49301652865">automated checks</a>. Full playthroughs on Windows hardware and LAN play with two licensed accounts still need testing.</sub>

## Creative Architect

### A tour of the observatory

See that gold ring inside the dome? Here's how to get a look at it without knocking down a wall.

1. [Download `observatory.nbt`](https://github.com/Pawvelle/MineCompanion/releases/download/v0.3.0/observatory.nbt). Open **Architect → Offline**. In **Options**, turn off **Auto-survey** and **Online research**.
2. Click **Import**, choose the file and check for **4,368 blocks**. Drag to orbit, scroll to zoom, right-drag or Shift-drag to pan. Double-click to reset.
3. Switch **Exterior** to **Section**. Try the layer slider, then the moon button for **Night preview**.

<p align="center">
  <img src="docs/assets/readme/observatory-exterior.png" width="32%" alt="The observatory in daylight">
  <img src="docs/assets/readme/observatory-cut.png" width="32%" alt="A cut through the dome reveals the gold ring">
  <img src="docs/assets/readme/observatory-night.png" width="32%" alt="The arcade lit up at night">
  <br>
  <sub>One blueprint, three views. All captured in Architect.</sub>
</p>

<details>
<summary>Where are the layer slider and night preview?</summary>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/app/dark-en-preview.png">
    <img src="docs/assets/app/light-en-preview.png" width="100%" alt="Layer slider and moon button below the observatory">
  </picture>
</p>

</details>

We liked the dome and the arcade in the first draft. The front door was easy to miss. One round of feedback with Codex gave it that blue and gold star. [Compare the two designs](docs/architect/SHOWCASE.md) or try your own idea with [Codex or an API](#models-and-costs).

Prefer to start offline? Pick a **Landmark** or try **Custom → Modern museum → Create blueprint**. Under **More**, export a Java structure (`.nbt`), a Sponge v3 schematic (`.schem`) or a PNG. Imports carry geometry and materials. To revise an eligible model session, reopen it in **Task history** and choose **Feedback**.

## Choose a model

This step is for **Companion**. If you're here to build, [set up Minecraft](#set-up-minecraft) instead.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/dark-model.png">
    <img src="docs/assets/readme/light-model.png" width="78%" alt="The local model download in Settings">
  </picture>
</p>

Open **Settings → Companion model** and choose where the conversation runs.

- **On your computer.** Pick **Local llama.cpp → Download model**, or **Import** a compatible GGUF. The default [Qwen3.5-4B Q4_K_M](models/manifest.json) is 3.03 GB. Allow 4 GB of disk space and preferably 16 GB of RAM. You can resume a download. Once the download is verified, check that the model is selected. Leave the engine field blank in the packaged app.
- **With a provider.** Choose OpenAI, Claude, Gemini, DeepSeek or an OpenAI-compatible service. Check the base URL, model ID and API key. The provider may receive recent chat and relevant memories. Even a connection test can cost money.

Click **Test connection**, then **Save and return**. A verified local model works offline. You'll need internet once more the first time your companion joins.

<a name="connect-minecraft"></a>

## Set up Minecraft

Use **Minecraft Java Edition 26.1** with **Java 25**. This mod doesn't run on Bedrock.

1. Sign into your [launcher](https://www.minecraft.net/en-us/download) with a licensed account. Create a separate Fabric instance in Prism or Modrinth. With the official launcher, run vanilla 26.1 once, quit, then use the [Fabric installer](https://fabricmc.net/use/installer/) to install **Client → 26.1 → Loader 0.20.1** (minimum 0.18.4). Select the new Fabric profile.
2. Start that profile once. At the title screen, quit Minecraft and close other Java apps. In **Settings → Client mod**, select the instance root or the game directory containing `versions/`. Avoid selecting `mods/` itself.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/dark-mod-panel.png">
    <img src="docs/assets/readme/light-mod-panel.png" width="78%" alt="Check again or select the instance folder">
  </picture>
</p>

3. Confirm the destination and click **Install or repair**. Click **Check again** and look for **0.1.15**. The filename may still show the old version. The app also installs **Fabric API 0.145.1+26.1**.
4. Relaunch the same profile and create a single-player test world. Choose [Companion](#survival-companion) to play together or [Architect](#build-in-your-world) to build. Only Companion needs LAN.

<details>
<summary>Instance missing? Find your game folder manually</summary>

Click **Select instance folder**. The official launcher uses these defaults. If you chose a custom game directory, check the profile settings and confirm the target `mods/` belongs to the instance you actually play.

| System | Default game folder | How to find it |
| --- | --- | --- |
| Windows | `%APPDATA%\.minecraft` | Press <kbd>Win</kbd> + <kbd>R</kbd>, paste the path and press Enter |
| macOS | `~/Library/Application Support/minecraft` | In Finder, press <kbd>⌘</kbd> + <kbd>⇧</kbd> + <kbd>G</kbd> and paste the path |
| Linux | `~/.minecraft` | Show hidden files in your file manager |

For Prism or Modrinth, open the instance folder from the launcher. Look for the directory containing `mmc-pack.json` (Prism) or `profile.json` (Modrinth).

</details>

## Survival Companion

<p align="center">
  <img src="docs/assets/companion.webp" width="84%" alt="Your companion waiting among the flowers by the water">
  <br>
  <sub>Meet your new hiking buddy.</sub>
</p>

1. On a trusted network, choose **Esc → Open to LAN → Start LAN World**. Repeat each time you reopen the save. Check the player and port shown in the app.
2. For authenticated worlds, select **Settings → Game connection → Authentication → Microsoft account** and save. Your companion needs a **second licensed account**. Use an offline identity only where permitted.
3. Click **Start companion**. First launch [downloads and verifies](docs/BRIDGE_LICENSES.md) about 27 MB from npm. Leave 600 MB free. If prompted, complete Microsoft's sign-in with the displayed code. Wait for **Companion joined** and keep the desktop app open.

Press <kbd>G</kbd> and send **Follow me**. Walk a few blocks. Turn around. Now ask for a stone pickaxe and check the inventory in the same panel. Does your companion have sticks and cobblestone? Can they reach the nearest tree?

Use <kbd>Y</kbd> to chat while walking. Vanilla <kbd>T</kbd> chat may be visible to others. <kbd>Esc</kbd> closes the panel and leaves the task running. Send `!stop` to cancel the task, or click **Stop companion** on the desktop to leave the world.

<details>
<summary>Give your companion a new look, and find out what they remember</summary>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/dark-skin.png">
    <img src="docs/assets/readme/light-skin.png" width="83%" alt="Default skin in the desktop preview">
  </picture>
</p>

Choose **Settings → Companion skin** to preview a 64 × 64 PNG on a Classic or Slim model. The skin appears locally on the paired offline companion. **Personality** changes how they talk.

Preferences follow the player and companion names. Places and shared experiences belong to the save. With a manual connection, places last for that session. The built-in place and memory commands currently use Chinese. [Memory and privacy](docs/client/memory.md) explains how to review or remove memories. They live on your computer in plain text, so keep secrets out of chat.

</details>

## Build in your world

Remember that kitchen window? Before you commit to the hill, check which way the sun sets. You get to pick the view.

<p align="center">
  <img src="showcase/architecture/images/01-3.jpg" width="49%" alt="Looking down the nave of Notre-Dame">
  <img src="showcase/architecture/images/03-3.jpg" width="49%" alt="Watching the sunset from inside Malibu Residence">
  <br>
  <sub>Inside Notre-Dame and Malibu Residence. Both photographed in Minecraft.</sub>
</p>

1. **Back up the save.** Use a local single-player Creative test world you own, with build permission and server administrator privileges. Stop your companion first. Switching tabs keeps tasks running. Remote servers aren't supported.
2. **Choose a site.** In Architect, open a blueprint. Let chunks load and choose **Survey → Compare sites**. Check the door, foundation height and any trees that would go. Move, rotate or scale down and survey again if needed.
3. **Review build** shows the world, dimension, version, bounds, removals and edit count. Check them before ticking the box and choosing **Approve build**. Changes to the design or placement require a new review.
4. **Walk inside.** Architect places blocks in batches and reads them back. You can pause or cancel between batches. Completed edits stay in the world.

Disconnected? Return to the same save and open the original record in **Library**. **Roll back** requires separate approval. Only recorded edits that can still be verified qualify. Grass growth and changes by players or mods can remain. [Building and recovery](docs/architect/ACCEPTANCE.md)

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

<p align="center">
  <a href="showcase/architecture/README.md#nocturne-citadel"><img src="showcase/architecture/images/citadel-sunset.png" width="90%" alt="A sunset render of all seven sections of Nocturne Citadel, from the front steps to the tip of the spire"></a>
  <br>
  <sub>Nocturne Citadel · A render of all seven blueprints. Find the twelve petals in the rose window.</sub>
</p>

## Troubleshooting

| What happened? | What to check |
| --- | --- |
| Architect is missing | Quit the old preview and open [v0.3.0](#download). If blueprints open but surveys fail, [check for client mod 0.1.15](#set-up-minecraft) in that instance. |
| G opens the panel but nobody joins | The panel can open before the companion connects. Reopen the world to LAN, confirm the port and account, then check for **Companion joined** on the desktop. |
| Missing connection components | The packaged app needs access to npm on first use. From source, check that `node -v` reports 22.x and rerun `scripts/setup.py` with your virtual environment's Python from the project root. |
| No site fits | Let the surrounding chunks load, move to open ground, turn the building or try a smaller design. [Site selection](docs/architect/SITE_SELECTION.md) |

Still stuck? [Open an issue](https://github.com/Pawvelle/MineCompanion/issues) with your OS, CPU architecture, install method, steps and a redacted error message. Keep account details, keys, raw logs and saves private.

## Run both modes from source

<details>
<summary>Windows, macOS and Linux setup, including the local engine</summary>

Using Conda? See the [development guide](docs/DEVELOPMENT.md).

Install [Git](https://git-scm.com/downloads/) and [Python 3.13](https://www.python.org/downloads/) (3.12 also works). To play in game, install [JDK 25](https://adoptium.net/temurin/releases/?version=25) and point `JAVA_HOME` to it. Survival Companion also needs [Node.js 22.23.5 with npm](https://nodejs.org/en/download/archive/v22.23.5). Match your CPU architecture and reopen your terminal.

Choose one set of commands below. **Just exploring blueprints?** After the Python dependencies install, jump to the last line. Companion may show “Setup incomplete”. You can still switch to Architect. The first full build downloads dependencies using the included Gradle Wrapper. Afterward, follow the mod and engine steps at the end of this section.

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

**Playing from source?** Add [Fabric API 0.145.1+26.1](https://modrinth.com/mod/fabric-api/version/0.145.1%2B26.1) to the instance's `mods/` folder. For a manual client mod install, back up and move out the old JAR. Copy the JAR without `-sources` from `client-mod/build/libs/`. Keep one copy of each mod. [Mod guide](client-mod/README.md)

</details>

## Architecture

<details>
<summary>How the two modes work, credits and contributing</summary>

The [PySide6 desktop](desktop/) handles previews and approvals. The [Python core](companion/) manages memory, planning and scheduling. The [Mineflayer bridge](bridge/) drives the companion in game. [Architect](companion/architect/) turns designs into blocks and the [Fabric client](client-mod/) applies approved changes on the local integrated server.

[Docs](docs/README.md) · [Development and tests](docs/DEVELOPMENT.md) · [Agent harness](docs/architect/AGENT_HARNESS.md) · [Building SDK](docs/architect/BUILDING_SDK.md) · [In-game verification](docs/architect/END_TO_END_VALIDATION.md) · [Contributing](CONTRIBUTING.md)

**Acknowledgements**

[Minecraft Architecture Workbench](https://github.com/richard20061103-gif/minecraft-architecture-workbench) inspired the design, preview and review workflow. Thanks to the [landmark photographers](docs/architect/LANDMARKS.md) and the authors of the [building and geometry tools we studied](docs/architect/UPSTREAM_SOURCE_MAP.md).

MineCompanion uses [Mineflayer](https://github.com/PrismarineJS/mineflayer), [Pathfinder](https://github.com/PrismarineJS/mineflayer-pathfinder), [Fabric API](https://github.com/FabricMC/fabric-api), [Qt for Python](https://doc.qt.io/qtforpython-6/) and [llama.cpp](https://github.com/ggml-org/llama.cpp). Our [source map](docs/REFERENCES.md) credits adaptations from Mindcraft, Mindcraft CE, Voyager and MineDojo. [Research](docs/README.md#research) · [Third-party notices](docs/THIRD_PARTY_NOTICES.md)

</details>

## License

MineCompanion is available under the [MIT License](LICENSE). Third-party components retain their own licenses. Qt, PySide6 and Shiboken 6.11.1 are distributed under LGPLv3. You may replace these shared libraries with compatible modified versions and reverse engineer the application to debug those changes. [Licenses and corresponding sources](docs/DISTRIBUTION_LICENSES.md)

MineCompanion is an unofficial project, independent of Mojang and Microsoft.

<p align="center">
  <img src="docs/assets/readme/homeward.png" width="100%" alt="Two friends watching the observatory lights come on across the lake">
  <br>
  <sub>“Did we ever get that oak?” · An illustration for MineCompanion, made with ImageGen.</sub>
</p>
