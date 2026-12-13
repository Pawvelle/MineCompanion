# Third-party notices

The following projects are credited in the Python modules for their adapted
logic and data representations. See [References](REFERENCES.md) for the
specific components, dependencies and research-only sources. The notices
below are from the revisions cited by the project.

- [mindcraft-bots/mindcraft](https://github.com/mindcraft-bots/mindcraft/blob/e1c1fc3ffa481506c2445fc639e16dba504b5920/LICENSE) · Copyright (c) 2024 Kolby Nottingham
- [mindcraft-ce/mindcraft-ce](https://github.com/mindcraft-ce/mindcraft-ce/blob/9da32467b2176eb2a91bdc90eca3e14f56e672b9/LICENSE) · Copyright (c) 2024 Kolby Nottingham
- [MineDojo/MineDojo](https://github.com/MineDojo/MineDojo/blob/2731bc27394269643b43828d9db8ab3a364601f0/LICENSE) · Copyright (c) 2022 MineDojo Team
- [MineDojo/Voyager](https://github.com/MineDojo/Voyager/blob/55e45a880755d0c8c66ca7fb5fe7962ac8974f89/LICENSE) · Copyright (c) 2023 MineDojo Team

The following license text applies to each notice above.

```text
MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## MineCompanion Architect

Architect is under development. The [source map](architect/UPSTREAM_SOURCE_MAP.md) identifies
the exact revisions reviewed. The [feature matrix](architect/FEATURE_PARITY.md) and
[implementation notes](REFERENCES.md) describe the local Python, Qt and Fabric implementations.
No upstream source files were modified or incorporated into the application for this feature.
The files linked below preserve upstream license and credit text verbatim. References to
bundled components or installation procedures in those notices describe the upstream projects.

| Project | License and attribution retained here | Scope |
| --- | --- | --- |
| [Minecraft Architecture Workbench](https://github.com/richard20061103-gif/minecraft-architecture-workbench/tree/3fda2cbe33108c7f6cd4567a2d7377ff5eb28e77) | [Apache License 2.0](architect/licenses/Apache-2.0.txt), [root NOTICE](architect/licenses/Workbench-NOTICE.txt) and [skill NOTICE](architect/licenses/Workbench-Skill-NOTICE.txt) | Workflow, design guidance, lighting review and deployment concepts. A single geometric example ran in an isolated test. The example and its output are excluded from the application. |
| [Minecraft Builder Skill](https://github.com/mattzh72/minecraft-builder-skill/tree/ce57d4804290d8dd2d9d4abbce564db09cd2bd92) by Matthew Zhou | [Apache License 2.0](architect/licenses/Apache-2.0.txt) and the Workbench notices above | Workbench credits this project for portions of its builder and viewer. |
| [Lodestone](https://github.com/mattzh72/lodestone/tree/66116aea2080c64ea09dd3a9f964baa8d8dfe321) | [MIT License](architect/licenses/Lodestone-MIT.txt) · Copyright (c) 2021 Misode and Copyright (c) 2026 Matthew Zhou | Reference for structure, NBT and preview behavior. No Lodestone resource pack is included. |
| [Arnis](https://github.com/louis-e/arnis/tree/225d393143698218b7597cee6c26fa7aaa0d9940) | [Apache License 2.0](architect/licenses/Apache-2.0.txt) and [NOTICE](architect/licenses/Arnis-NOTICE.txt) · Copyright (c) 2022-2026 Louis Erbkamm (louis-e) | Research into geographical reconstruction. No Arnis code, map data, structures or model assets are included. Separate [asset credits](https://github.com/louis-e/arnis/blob/225d393143698218b7597cee6c26fa7aaa0d9940/src/gui/js/license.js) apply upstream. |

The Workbench root, its skill directory, Minecraft Builder Skill and the reviewed Arnis
main revision contain byte-identical copies of the [Apache license](https://www.apache.org/licenses/LICENSE-2.0).
One copy is retained above. The [Workbench dependency inventory](architect/WORKBENCH.cdx.json)
describes the audited prototype. Architect continues to read the existing 26.1 block registry
subject to the [Bridge dependency and data notices](BRIDGE_LICENSES.md).

### Landmark data, photos and imports

The [landmark catalogue](architect/LANDMARKS.md) links to the dimensions, authors, original
file pages and individual licenses. Optional online lookup uses
[Wikidata structured data under CC0](https://www.wikidata.org/wiki/Wikidata:Licensing).
The workbench can display unedited, scaled previews from Wikimedia Commons. It shows the
credit and source link with each reference. The photographs are fetched on request.

* [Eiffel Tower](https://commons.wikimedia.org/wiki/File:Eiffel_Tower_from_the_Champ_de_Mars_under_a_clear_blue_sky%2C_Paris.jpg) by NYC-Man2026, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
* [Hall of Prayer for Good Harvests](https://commons.wikimedia.org/wiki/File:Temple_of_Heaven_-_Hall_of_Prayer_for_Good_Harvests.jpg) by xiquinhosilva, [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/).
* [Notre-Dame de Paris, west façade](https://commons.wikimedia.org/wiki/File:West_facade_of_Notre-Dame_de_Paris%2C_1_August_2014.jpg) by Glmdvd, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
* The following works carry the [CC0 1.0 dedication](https://creativecommons.org/publicdomain/zero/1.0/).
  [Great Pyramid of Khufu](https://commons.wikimedia.org/wiki/File:Giza_Great_Pyramid_of_Khufu_%289793898043%29.jpg) by Gary Todd,
  [Pyramid of Khafre](https://commons.wikimedia.org/wiki/File:Pyramid_of_Khafre_%28Cheprhen%29%2C_Giza%2C_GG%2C_EGY_%2847902721891%29.jpg) by Warren LeMay,
  [Leaning Tower of Pisa](https://commons.wikimedia.org/wiki/File:Leaning_Tower_of_Pisa_vert.jpg) by FunkUgly,
  [Elizabeth Tower](https://commons.wikimedia.org/wiki/File:Elizabeth_Tower_%28Big_Ben%29_with_The_Shard%2C_Westminster_-_October_2023.jpg) by Mellongowonderer,
  [Taj Mahal](https://commons.wikimedia.org/wiki/File:Taj_mahal_Agra.jpg) by Suresh rangi,
  [Colosseum](https://commons.wikimedia.org/wiki/File:Colosseum%2C_Rome.jpg) by Julian Lupyan and
  [Sydney Opera House](https://commons.wikimedia.org/wiki/File:The_Sydney_Opera_House._Australia.jpg) by Bernard Spragg. NZ.

MineCompanion’s MIT license covers its own code. Photographs, surveys, meshes, maps,
blueprints, game assets and user uploads retain separate rights. Check the original terms
before sharing an import or export. For OpenStreetMap-derived data, credit
[© OpenStreetMap contributors](https://www.openstreetmap.org/copyright) and follow the
applicable [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/) terms.
This source tree includes no third-party landmark models, map extracts or reference photos.
