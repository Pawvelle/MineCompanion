<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
    <img src="docs/assets/banner-light.svg" width="100%" alt="MineCompanion">
  </picture>
</p>

<p align="center">
  <strong>Explore together in Survival. Design and build in Creative.</strong><br>
  One AI desktop app for Minecraft Java Edition, with local models, online models and offline building tools.
</p>

<p align="center">
  <b>English</b> · <a href="README.zh-CN.md">简体中文</a>
  <br><br>
  <a href="#quick-start">Quick start</a> · <a href="#download">Download</a> · <a href="#survival-companion">Survival Companion</a> · <a href="#creative-architect">Creative Architect</a> · <a href="#models-and-costs">Models and costs</a> · <a href="docs/README.md">Docs</a>
</p>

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

**Survival Companion** joins your world as a separate character. Ask for a stone pickaxe and your companion can check its inventory, work through the recipe and look for missing materials. **Creative Architect** starts with a 3D blueprint. Try different sites in your own world, inspect the entrance and foundations, then decide whether to approve construction.

<p align="center">
  <a href="docs/assets/meadow.webp"><img width="49%" src="docs/assets/meadow.webp" alt="Player and companion in a meadow"></a>
  <a href="docs/architect/showcase/cathedral.png"><img width="49%" src="docs/architect/showcase/cathedral.png" alt="Notre-Dame built on uneven ground"></a>
  <br>
  <sub>Captured in Minecraft Java 26.1 · <a href="docs/README.md#screenshots">Companion session</a> · <a href="docs/architect/SHOWCASE.md">Notre-Dame and the observatory</a></sub>
</p>

## Quick start

**Try Architect in under a minute once the app is open.** Choose **Architect → Offline**, open **Options** and turn off **Auto-survey** and **Online research**. Click **Import** and choose [observatory.nbt](docs/architect/showcase/observatory.nbt) from your checkout. Rotate the 4,368-block observatory and move the layer slider to look inside. This works without Minecraft, model weights or an account.

### Run both modes from source

Use Git, Conda and a JDK 25 installation. The environment includes Python 3.12 and Node.js 22. Run these commands from a terminal with Conda enabled.

```sh
git clone https://github.com/Pawvelle/MineCompanion.git
cd MineCompanion
conda env create -f environment.yml
conda activate minecompanion
python -m pip install -r desktop/requirements.txt
python scripts/setup.py
(cd client-mod && ./gradlew --no-daemon build)
python -m desktop.app
```

On Windows, run `.\gradlew.bat --no-daemon build` inside `client-mod`, then return to the project root. The Gradle step builds the matching Minecraft mod. You can skip it for desktop previews. For local companion inference from source, also run `python scripts/setup.py --runtime-only` on a [supported host](docs/DEVELOPMENT.md) or configure your own compatible engine. Switch the desktop language or theme under **Settings → Appearance**.

## Download

The [published preview](https://github.com/Pawvelle/MineCompanion/releases/tag/v0.2.0-preview.1) contains **Companion only**. For **both modes**, use the source instructions above or a matching development build. Check for both tabs before installing the mod. The preview and development builds share version numbers.

<details>
<summary>Companion preview installers, checksums and platform requirements</summary>

| System | Preview installer |
| --- | --- |
| Mac with Apple silicon, macOS 15 or later | [MineCompanion-0.2.0-macOS-arm64.dmg](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/MineCompanion-0.2.0-macOS-arm64.dmg) |
| Windows 11 on Intel or AMD, x64 | [MineCompanion-0.2.0-Windows-x64-Setup.exe](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/MineCompanion-0.2.0-Windows-x64-Setup.exe) |
| Windows 11 on Arm, ARM64 | [MineCompanion-0.2.0-Windows-arm64-Setup.exe](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/MineCompanion-0.2.0-Windows-arm64-Setup.exe) |

Verify the [SHA-256 checksum](https://github.com/Pawvelle/MineCompanion/releases/download/v0.2.0-preview.1/SHA256SUMS). On Mac, drag the app from the disk image to Applications. On Windows, check **System → About** for your processor type and run the corresponding installer. Setup may offer the Microsoft Visual C++ runtime. These packages include the engine, client mod and Fabric API. Download model weights separately if needed.

The Mac build is ad hoc signed and unnotarized. Windows installers are unsigned. Keep OS security protections enabled. [Preview notes](docs/release-0.2.0-preview.1.md#english) · [Distribution and notices](docs/DISTRIBUTION_LICENSES.md)
</details>

### Connect Minecraft

1. Use a dedicated **Minecraft Java 26.1** instance with **Java 25** and **Fabric Loader 0.20.1** (minimum 0.18.4). Launch it once, then quit Minecraft and other Java apps.
2. Open **Settings → Client mod**, select the instance root, check the destination, then **Install or repair** and recheck. The desktop package supplies both JARs. For a source build, install [Fabric API](https://modrinth.com/mod/fabric-api) **0.145.1+26.1** separately. Keep a single copy of each mod. [Fabric guide](client-mod/README.md)
3. Start the same instance and enter a single-player world. **Companion** needs a LAN connection. **Architect** detects the local integrated server directly. Use a separate, backed-up world for building. Remote servers and Bedrock are outside the building workflow.

## Survival Companion

1. Pick a [companion model](#models-and-costs). In your world, use **Esc → Open to LAN → Start LAN World** on a trusted network. Repeat after reopening the world. Confirm the detected player and port in the app.
2. If the world requires authentication, choose Microsoft sign-in under **Settings → Game connection** and use a separate licensed account for the companion. Use offline identities only where allowed. Click **Start companion**. The packaged app [fetches verified bridge components](docs/BRIDGE_LICENSES.md) on first use.
3. Press <kbd>G</kbd> for chat, tasks, health and inventory, or <kbd>Y</kbd> for quick chat. Try asking the companion to follow you, gather food, craft a tool or resume a paused task. <kbd>Esc</kbd> closes the panel while work continues. Vanilla chat (<kbd>T</kbd>) may be visible to other players.

![Remembering and recalling the base in the Fabric chat panel](docs/assets/chat.webp)

<details>
<summary>Memory, personality, skins and inventory</summary>

Try `记住这里是基地` (“Remember this as home”) followed by `基地在哪？` (“Where is home?”). Locations and shared events persist for a recognized save. Manual connections lack that save identity. Adjust **Personality** in Settings. Under **Companion skin**, preview a 64×64 PNG in Classic or Slim format. The client renders it locally for the paired offline companion.

<img src="docs/assets/status.webp" width="49%" alt="Companion status and current task"> <img src="docs/assets/inventory.webp" width="49%" alt="Inventory and equipment panel">

[Memory and privacy](docs/client/memory.md) · [Skin and controls](docs/client/client-refresh.md)
</details>

## Creative Architect

Choose **Landmark** for a [documented building](docs/architect/LANDMARKS.md) or **Custom** to start a design. Try *Modern museum* offline. With Codex or API, give a more specific brief such as *a hilltop library with a sheltered entrance on the downhill side*. Pick a [design backend](#models-and-costs) and check **Options** for scale, references and site survey settings. Turn off **Auto-survey** if the game is closed. Select **Create blueprint**.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/app/dark-en-preview.png">
    <img src="docs/assets/app/light-en-preview.png" width="100%" alt="3D observatory preview and structure checks">
  </picture>
</p>

1. **Inspect.** Drag to orbit, right-drag or Shift-drag to pan, scroll to zoom and double-click to reset. Compare elevations and sections. Use **Edit** for local changes, **More** for components and diagnostics, or **Feedback** to revise a supported design with its original backend.
2. **Choose a site.** Auto-survey reads loaded terrain and ranks possible placements. Use **Survey → Compare sites** to review height changes, protected areas, orientation, entrance and foundations. If no site fits, move to open ground, wait for chunks to load or adjust the scale and survey again.
3. **Approve.** Stop the companion before building or rolling back. The local owner needs Creative mode, build permission and server administrator privileges. Open **Review build**. Check the world, dimension, design version, bounds, removals and total edits. Tick the confirmation and choose **Approve build**. Changes to the design or placement require a fresh review.
4. **Verify.** The app writes in batches and reads back the target blocks. Pause or cancel at batch boundaries. Already placed blocks remain. Inspect the result in game too. A matching block count alone cannot establish architectural fidelity.
5. **Save and reuse.** Open **Library** for saved versions and construction records, or **Task history** to resume an eligible session. **More** exports Java structure `.nbt`, Sponge v3 `.schem` or a PNG view. Imported geometry carries no design session or build approval. [Mesh formats](docs/architect/VOXEL.md) and GeoJSON footprints are also supported.

> **Keep a world backup.** After an interruption, reopen the original record in the same save. Review **Roll back** separately. Only recorded edits that can be checked safely are eligible. Grass, random ticks, other players and other mods can leave changes behind.

## Architecture Showcase

[![Four in-game builds, from Notre-Dame and the Bank of China Tower to Malibu Residence and Nocturne Citadel](showcase/architecture/images/cover.jpg)](showcase/architecture/README.md)

These in-game photographs show four builds on natural terrain in Minecraft Java 26.1. Codex development sessions produced the design programs, including the earlier Notre-Dame model. MineCompanion imported the blueprints, surveyed each site and, after player approval, built in batches and read back every target block.

| Project | Type | Size (X × Y × Z) | Blueprint blocks |
| --- | --- | ---: | ---: |
| [Notre-Dame de Paris](showcase/architecture/notre-dame/) | Landmark | 72 × 144 × 190 | 130,722 |
| [Bank of China Tower](showcase/architecture/bank-of-china-tower/) | Landmark | 53 × 233 × 57 | 47,730 |
| [Malibu Residence](showcase/architecture/malibu-residence/headland/) | Original residence | 99 × 24 × 101 | 21,634 |
| [Nocturne Citadel](showcase/architecture/nocturne-citadel-r5/) | Original Gothic complex | 298 × 251 × 262 | 489,643 |

[Gallery, build records and downloads](showcase/architecture/README.md) · [Collection manifest](showcase/architecture/manifest.json)

## Models and costs

| Mode | Setup | What runs |
| --- | --- | --- |
| Companion · Local | **Settings → Companion model → llama.cpp**. Download Qwen3.5-4B or import a compatible GGUF. | Local inference. The [recommended file](models/manifest.json) is 3.03 GB. Allow 4 GB free disk and preferably 16 GB RAM. |
| Companion · Online | Pick OpenAI, Claude, Gemini, DeepSeek or an OpenAI-compatible service. Confirm the endpoint, model ID and key. | The provider processes requests and may bill the account. |
| Architect · Offline | Select **Offline**. Leave **Online research** off for local-only use. | Built-in landmarks, rule-based designs, imports and edits. Optional research fetches public images and may send unfamiliar names to Wikidata. |
| Architect · API | Choose **API → Set budget**. Select DeepSeek or a compatible endpoint, enter a dedicated key and model ID, then **Check models**. Set a positive budget, enter input and output rates under advanced settings for custom services, then **Save**. | Structured design and revision. A zero USD budget blocks generation. Check the budget and outgoing data per run. Actual charges depend on the provider. [Cost controls](docs/architect/DEEPSEEK.md) |
| Architect · Codex | Choose **Codex**, then **Connect** or the displayed model. | The official local App Server uses the ChatGPT account you authorize for Architect. [Integration](docs/architect/CODEX_INTEGRATION.md) |

### Connect Codex

1. Install the [official CLI](https://developers.openai.com/codex/cli/) separately or let Architect detect a compatible installation. The adapter accepts **0.177.x** and checks capabilities. Version **0.177.4** was tested on Apple silicon. If detection fails, use **Advanced settings → Choose CLI** to select the official native binary. macOS checks the OpenAI signature. The latest CLI may be outside this range.
2. Use **Check connection**, then **Sign in to ChatGPT** in the official browser flow. Architect keeps its own profile. An existing desktop login may still require authorization. Never paste tokens or the callback URL into chat. [Authentication](https://developers.openai.com/codex/auth/) · [App Server](https://developers.openai.com/codex/app-server/)
3. Pick a listed model. Set reasoning effort and tool limits in **Advanced settings**, then **Save settings**. Review the usage prompt before each design or revision. Access depends on [plan limits](https://developers.openai.com/codex/pricing/) and workspace permissions. A catalogue entry does not guarantee access. Architect pauses if it cannot confirm included usage. It does not buy credits or fall back to a separately billed GPT API key.

Online design may share your brief, approved reference image, terrain summary and design data. Only provide material you have permission to share. Approving a model request grants no permission to change the world.

## Architecture

| Component | Responsibility |
| --- | --- |
| [PySide6 desktop](desktop/) | Mode switch, settings, 3D inspection and explicit approval. Switching tabs preserves work. |
| [Python core](companion/) | Context, memory, planning, task scheduling, permission checks and results. One controller arbitrates world access. |
| [Companion bridge](bridge/) | Node.js and Mineflayer drive the companion through game actions. |
| [Architect](companion/architect/) | The harness manages checkpoints and model tools. A restricted drawing language compiles parts and meshes to blocks. [Fabric](client-mod/) validates and applies approved batches on the local server. |

**Compatibility.** The dual-mode development app targets Apple silicon macOS. Windows x64 and ARM64 remain build targets. The complete dual-mode workflow has yet to be verified on Windows. For validation scope and known limits, see the [desktop checklist](docs/architect/ACCEPTANCE.md) and [Minecraft evidence](docs/architect/END_TO_END_VALIDATION.md).

[Documentation](docs/README.md) · [Agent harness](docs/architect/AGENT_HARNESS.md) · [Building SDK](docs/architect/BUILDING_SDK.md) · [Site selection](docs/architect/SITE_SELECTION.md) · [Development](docs/DEVELOPMENT.md) · [Contributing](CONTRIBUTING.md)

## Acknowledgements

[Minecraft Architecture Workbench](https://github.com/richard20061103-gif/minecraft-architecture-workbench) inspired the design, preview and review workflow. Thanks to the [landmark photographers](docs/architect/LANDMARKS.md) and the authors of the [building and geometry tools we studied](docs/architect/UPSTREAM_SOURCE_MAP.md).

MineCompanion uses [Mineflayer](https://github.com/PrismarineJS/mineflayer), [Pathfinder](https://github.com/PrismarineJS/mineflayer-pathfinder), [Fabric API](https://github.com/FabricMC/fabric-api), [Qt for Python](https://doc.qt.io/qtforpython-6/) and [llama.cpp](https://github.com/ggml-org/llama.cpp). Our [source map](docs/REFERENCES.md) credits adaptations from Mindcraft, Mindcraft CE, Voyager and MineDojo. [Research](docs/README.md#research) · [Third-party notices](docs/THIRD_PARTY_NOTICES.md)

## License

MineCompanion is available under the [MIT License](LICENSE). Third-party components retain their own licenses. Qt, PySide6 and Shiboken 6.11.1 are distributed under LGPLv3. You may replace these shared libraries with compatible modified versions and reverse engineer the application to debug those changes. [Licenses and corresponding sources](docs/DISTRIBUTION_LICENSES.md)

An unofficial project, independent of and unaffiliated with Mojang and Microsoft.
