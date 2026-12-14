# A walk through four builds

[Back to MineCompanion](../../README.md) · [Simplified Chinese](README.zh-CN.md) · [Build records](manifest.json) · [Checksums](SHA256SUMS) · [Credits](SOURCES.md)

[![Four in-game photographs, including the full north entrance of Nocturne Citadel](images/cover.jpg)](images/cover.jpg)

Four stops, from the west steps in Paris to a city on the snow line. For the full tour, download the repository, open [index.html](index.html) locally, click a photo and use the arrow keys. The album works offline.

## Notre-Dame de Paris

Start at the rose window between the bell towers in the first photo above. Now step into the nave. Count the bays on your way down the aisle, then look for the flying buttresses that carry the vaults from outside.

<img src="images/01-3.jpg" width="49%" alt="The central aisle of the cathedral"> <img src="images/01-4.jpg" width="49%" alt="The flying buttresses outside the nave">

**72 × 144 × 190** · 130,722 blocks · [Blueprint](notre-dame/blueprints/body.schem) · [Materials](notre-dame/blueprints/materials.json) · [567 batches verified](notre-dame/acceptance.json)

## Bank of China Tower

The white diagonals are easiest to follow at dusk. Trace one down to the plaza. The banking hall is our own take on what might sit behind that wall of glass.

<img src="images/02-4.jpg" width="49%" alt="Cross braces lit after dark"> <img src="images/02-3.jpg" width="49%" alt="The imagined banking hall">

**53 × 233 × 57** · 47,730 blocks · [Blueprint](bank-of-china-tower/blueprints/body.schem) · [Materials](bank-of-china-tower/blueprints/materials.json) · [225 batches verified](bank-of-china-tower/acceptance.json)

## Malibu Residence

Swim out a little way and you can see how far the terraces reach over the cliff. By sunset the best seat in the house is the one facing the glass.

<img src="images/03-2.jpg" width="49%" alt="Terraces from sea level"> <img src="images/03-3.jpg" width="49%" alt="Sunset through the living room windows">

**99 × 24 × 101** · 21,634 blocks · [Blueprint](malibu-residence/headland/blueprints/body.schem) · [Materials](malibu-residence/headland/blueprints/materials.json) · [106 batches verified](malibu-residence/headland/acceptance.json)

## Nocturne Citadel

![Sunset render of all seven blueprints together](images/citadel-sunset.png)

*Sunset render of the seven blueprints.* Below are two photographs taken in Minecraft. The stairs at the north gate lead through the court and into the nave. Even with the lamps on, there is a dark spot near the throne room. Outside the gate, watch for a natural pit and lava.

<img src="images/04-2.jpg" width="49%" alt="The north gate in daylight"> <img src="images/04-3.jpg" width="49%" alt="The vaulted aisle and stained glass">

**298 × 251 × 262** · 489,643 blocks · [Materials](nocturne-citadel-r5/blueprints/materials.json) · [1,916 batches verified](nocturne-citadel-r5/acceptance.json)

### Assembly

Download each Sponge v3 schematic in order. On GitHub, open the file and choose **Download raw file**.

[G](nocturne-citadel-r5/blueprints/G.schem) → [B](nocturne-citadel-r5/blueprints/B.schem) → [A](nocturne-citadel-r5/blueprints/A.schem) → [W1](nocturne-citadel-r5/blueprints/W1.schem) → [W2](nocturne-citadel-r5/blueprints/W2.schem) → [E1](nocturne-citadel-r5/blueprints/E1.schem) → [E2](nocturne-citadel-r5/blueprints/E2.schem)

Keep all sections facing the same direction. Add the first three numbers of each section's `bounds` in the [assembly plan](nocturne-citadel-r5/assembly.json) to its local coordinates. The citadel includes its plinths. The other three designs leave site-specific foundations to your own survey. Every new site requires a fresh plan and player approval.

## Reproduce the blueprints

We programmed the four designs with Codex during development. The cathedral uses the B5 model with L1 lighting and the S1 entrance as built. MineCompanion imported the designs, surveyed the terrain and built in batches with player approval. All **719,203** edits matched on readback, including site work. The archive contains no worlds, private coordinates, accounts or permissions.

With the [project environment](../../README.md#run-both-modes-from-source) ready, run these commands from the repository root. They write native JSON, Java NBT and Sponge v3 to a new folder without calling a model or connecting to a game.

```sh
dst="$(mktemp -d)"
src="$PWD/showcase/architecture"
export PYTHONPATH="$PWD:$src"
python "$src/notre-dame/lighting.py" "$dst/01"
python "$src/bank-of-china-tower/design.py" "$dst/02" 2
python "$src/malibu-residence/headland/home.py" "$dst/03" 3
python "$src/nocturne-citadel-r5/nocturne.py" "$dst/04"
(cd "$src" && shasum -a 256 -c SHA256SUMS)
```

An unofficial Minecraft community project by MineCompanion Contributors. Independent of Mojang and Microsoft.
