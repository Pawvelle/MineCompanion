# Bridge dependencies downloaded on first use

The desktop installer excludes the three npm packages below. Starting the companion
for the first time requires internet access to fetch them directly from the npm
registry. The client verifies the [locked SHA-512 values](../bridge/package-lock.json)
and reuses a local installation. The other production dependencies ship with the
Bridge. Keep the downloaded packages out of installers, release archives, public
caches and course handouts.

## Verified package identities

The registry metadata, original archives and lockfile agree on all three SHA-512
values. Every regular file in each archive matched the installed development copy.
None contained a standalone license or notice file.

| npm metadata | Original archive | Source at publication | Use |
| --- | --- | --- | --- |
| [vec3 0.1.10](https://registry.npmjs.org/vec3/0.1.10) | [8,320 bytes](https://registry.npmjs.org/vec3/-/vec3-0.1.10.tgz) | [0e571de](https://github.com/PrismarineJS/node-vec3/blob/0e571deb0d892d0ddc9f4612ec937ae113c343be/package.json) | Bridge, Mineflayer and pathfinding |
| [vec3 0.2.0](https://registry.npmjs.org/vec3/0.2.0) | [8,845 bytes](https://registry.npmjs.org/vec3/-/vec3-0.2.0.tgz) | [3d6b2dc](https://github.com/PrismarineJS/node-vec3/blob/3d6b2dc99b78b7c6280ff13f8067bb2ccda7c4e2/package.json) | Nested under `prismarine-physics` |
| [minecraft-data 3.119.0](https://registry.npmjs.org/minecraft-data/3.119.0) | [26,833,549 bytes](https://registry.npmjs.org/minecraft-data/-/minecraft-data-3.119.0.tgz) | [1cdd2d1](https://github.com/PrismarineJS/node-minecraft-data/tree/1cdd2d17afbb3f03d97767611a22edb2c1ee6ff6) | Node protocol and registry data, Python game queries |

## Incomplete terms for vec3

Andrew Kelley's [initial manifest](https://github.com/PrismarineJS/node-vec3/blob/1a8ec6b39d1cc3066817ebadceeedad723e2c40f/package.json)
and all 20 [published versions reviewed](https://registry.npmjs.org/vec3) declare
only `BSD`. The [upstream history reviewed](https://github.com/PrismarineJS/node-vec3/commits/98d0b86df0db97942d86f0fa54c8ae5cbd83dfb2/)
did not identify a variant or complete notice. This is an evidence gap. We found
no explicit prohibition on redistribution. Before bundling either copy, obtain
the applicable grant, copyright notices, conditions and disclaimer for both
revisions, or replace both implementations and retest their callers.

## Separate rights in minecraft-data

- **Software obligations.** Romain Beaumont's [JavaScript wrapper](https://github.com/PrismarineJS/node-minecraft-data/blob/1cdd2d17afbb3f03d97767611a22edb2c1ee6ff6/package.json)
  declares MIT. Preserve copyright and [MIT permission notices](https://opensource.org/license/MIT)
  in copies or substantial portions. The [pinned data repository](https://github.com/PrismarineJS/minecraft-data/blob/bd8b5c6048e5af9694374b83f25f5b4aade619cc/README.md#license)
  also says MIT and flags material from wiki.vg and Gamepedia.
  [Maintainer discussion](https://github.com/PrismarineJS/minecraft-data/issues/111)
  leaves third-party rights unresolved.
- **Technical facts and possible database rights.** Java and Bedrock tables
  contain identifiers, packet layouts, collision shapes, loot and recipes.
  [US copyright guidance](https://www.copyright.gov/help/faq/faq-protect.html)
  distinguishes facts from creative expression. Selection, arrangement and
  database rights can require separate review by jurisdiction. A Wiki link
  alone does not establish that a particular table contains adapted text.
- **Wiki material.** The archive includes explanatory prose such as
  [protocol comments](https://github.com/PrismarineJS/minecraft-data/blob/bd8b5c6048e5af9694374b83f25f5b4aade619cc/data/pc/1.11.2/protocolComments.json).
  The [Wiki's licensing page](https://minecraft.wiki/w/Minecraft_Wiki%3AAbout)
  identifies [wiki.vg imports](https://minecraft.wiki/w/Java_Edition_protocol)
  as [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) and most
  other Wiki material as [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/).
  Verify each historical revision and any exceptions before reuse. For covered
  material, credit the contributors and designated parties, retain notices,
  link the title, source and license, identify changes and share adaptations
  under permitted terms. Respect the noncommercial condition where applicable.
- **Game content.** All 7,886 key-value pairs in
  [26.1 language.json](https://github.com/PrismarineJS/minecraft-data/blob/bd8b5c6048e5af9694374b83f25f5b4aade619cc/data/pc/26.1/language.json)
  matched `assets/minecraft/lang/en_us.json` in the local Java client verified
  against [Mojang's 26.1 client hash](https://piston-meta.mojang.com/v1/packages/fd586a6602775d7cfa68bfddc6047a2b0868ef6a/26.1.json).
  This includes original game text. No separate image, audio or game JAR files
  appeared in the npm archive.

## Course use and distribution limits

The [Minecraft EULA](https://www.minecraft.net/en-us/eula) allows qualifying
original mods and tools. It prohibits distributing the game, modified clients
or servers, or Mojang content without applicable permission. The
[Usage Guidelines](https://www.minecraft.net/en-us/usage-guidelines) include
free sharing of the name, brand or assets in their definition of commercial use.
That definition is separate from Creative Commons' noncommercial condition.

This noncommercial university project has no automatic educational exemption.
Minecraft Education has separate terms. Direct registry retrieval avoids hosting
these archives ourselves. Integrity checks establish identity only. Before
redistribution, document permissions or applicable exceptions for the exact
material, or remove and replace any uncleared content.

## UUID compatibility pin

The [Bridge manifest](../bridge/package.json) selects [uuid 11.1.1](https://github.com/uuidjs/uuid/releases/tag/v11.1.1)
for the two consumers affected by [GHSA-w5hq-g745-h8pq](https://github.com/advisories/GHSA-w5hq-g745-h8pq).
The dependency previously resolved to 8.3.2 for `@azure/msal-node` 2.16.3 and 10.0.0 for
`yggdrasil` 1.8.0. Both use the CommonJS `v4()` interface, outside the reported buffer issue.
The [lockfile](../bridge/package-lock.json) pins the unmodified MIT package and integrity hash.
Its license travels with the bundled Bridge notices. Recheck the scoped overrides when
updating either parent. [Offline compatibility tests](../tests/node/auth_dependencies.test.cjs)
exercise both ID generators without signing in.
