# 实验 A 的隔离、构建与复核记录

2026-12-13，macOS arm64。搭配[实验报告](../WORKBENCH_A.md)、[源码及修改记录](RECIPE.md)阅读。
下列命令描述已发生的工具调用，省略本地路径、机器标识和日志。它们依赖操作系统级隔离和人工审查，
不能作为直接运行任意模型代码的接口。

## 审计增量

1. [既有审计](../../UPSTREAM_SECURITY_AUDIT.md)只为原示例使用过内存替代接口。
   本次重新核对 Apache-2.0 的 [Workbench 3fda2cbe](https://github.com/richard20061103-gif/minecraft-architecture-workbench/tree/3fda2cbe33108c7f6cd4567a2d7377ff5eb28e77)。
   对照原始 `skills/minecraft-architecture/SKILL.md`、`references/recipe-api.md`、
   `floors.md`、`lighting.md`、`aesthetic-review.md` 及实际脚本。重点读动态导入、
   输出目录解析、方块状态更新、NBT 序列化与回读路径。原始 `scripts/run-build.mjs`
   逐字节复制到隔离目录，SHA-256 为
   `cce9b5814c4e3e2d31a805d273f5f45a4fc34b13911eb078cc4e3b34dfd47980`。
   它可以导入任意模块，因此应用仍不允许加载它。
2. [最初的依赖评估](../../DEPENDENCY_AUDIT.md)记录了完整 54 项的元数据和抽检。
   本次只为离线编译准备下表八个锁定包。核对技能的 `npm-shrinkwrap.json`
   SHA-256 `7fdfcd3e7d96b48e39dd645941055b96cce42c57c3464ce50bc294e11286ff9b`。
   从 `registry.npmjs.org` 读取限定 HTTPS 归档，逐一重算 SHA-512 并与锁内 `integrity`
   匹配后才在临时目录提取代码、清单和许可文本，未安装至应用。Three 的运行代码只保留
   `build/three.module.js`。核查清单、模块入口和依赖链，检索动态执行、文件、网络、
   进程等敏感操作。Three 有加载外部资源的代码。本次没有调用它，构建进程也没有网络权限。
   没有执行安装钩子、上游安装器、Viewer、Vite、游戏桥或第三方示例。
3. 编译后又从同一注册表取得逐包元数据和 [ECDSA 公钥](https://registry.npmjs.org/-/npm/v1/keys)。
   按 [npm 的签名规则](https://docs.npmjs.com/about-registry-signatures/)逐个重新匹配名称、版本、
   锁内完整性，取 `dist.signatures[0]`。用其 `keyid` 选择 P-256 公钥，Base64 解码签名与
   DER 公钥后，通过 OpenSSL 3.6.5 的 `dgst -sha256 -keyform DER -verify … -signature …`
   校验消息 `名称@版本:完整性`，末尾无换行。八个数学验签结果均为 `Verified OK`。
   其中六个使用已过期的历史公钥，只确认字节和签名匹配。没有独立核验可信时间戳、
   发布人身份、Git 提交签名、构建证明或全量依赖签名。签名和公钥取自相同注册表，
   不能单凭本次检查排除注册表或上游代码自身的问题。

| 已暂存的包 | 锁内版本 | 许可 | 注册表签名公钥 |
| --- | --- | --- | --- |
| @mattzh72/lodestone | 0.6.0 | MIT | A |
| gl-matrix | 3.4.4 | MIT | A |
| three | 0.164.1 | MIT | B |
| pako | 2.1.0 | MIT AND Zlib | B |
| md5 | 2.3.0 | BSD-3-Clause | B |
| crypt | 0.0.2 | BSD-3-Clause | B |
| charenc | 0.0.2 | BSD-3-Clause | B |
| is-buffer | 1.1.6 | MIT | B |

- A 为 `SHA256:DhQ8wR5APBvFHLF/+Tc+AYvPOdTpcIDqOhxsBHRwC7U`，接口未列过期日。
- B 为 `SHA256:jl3bwswu80PjjokCgh0o2w5c2U4LhQAE57gj9cz1kzA`，已于 2025-01-29 UTC 到期。
- 清单表示可解析的最小依赖集合，未测量哪些模块被延迟加载。
  [Lodestone 源码位置](https://github.com/mattzh72/lodestone/tree/66116aea2080c64ea09dd3a9f964baa8d8dfe321)。
  没有把上述包源码、资源包或 npm 安装目录加到项目中。

## 隔离与构建调用

临时目录下 `notebook` 只读，含固定脚本、依赖和经过检查的 Recipe。
同级空输出目录 `output` 可读写。以下展示实际 Seatbelt 规则的结构。
`<RUNTIME>`、`<TMP>` 分别代表裁定的运行时目录和随机隔离根的真实路径。
策略默认拒绝，文件路径以不可变的绝对路径传入。它还允许下列系统目录、运行时树和系统查询，
不能视为全系统调用追踪、虚拟机或长期通用隔离承诺。

```text
(version 1)
(deny default)
(allow process-exec* (literal "<RUNTIME>/bin/node"))
(allow sysctl-read process-info*)
(allow file-read* file-map-executable (subpath "<RUNTIME>") (subpath "/usr/lib") (subpath "/System/Library") (subpath "/usr/share") (literal "/dev/urandom") (literal "/dev/null"))

(allow file-read* file-map-executable (subpath "/private/preboot/Cryptexes") (subpath "/System/Volumes/Preboot") (subpath "/Library/Apple")  (subpath "/private/var/db/dyld"))
(allow file-read* (literal "/") (literal "<TMP>/a/sandbox/notebook"))
(allow file-read* (subpath "<TMP>/a/sandbox/notebook") (subpath "<TMP>/a/sandbox/output") (literal "<TMP>/a/sandbox"))
(allow file-write* (subpath "<TMP>/a/sandbox/output"))
(allow file-read-metadata (literal "/private") (literal "/private/tmp") (literal "<TMP>") (literal "<TMP>/a"))
```

空环境下先验证外部金丝雀文件不可读、输入和外部不可写、不可启动 echo 或另一 Node、
不可连接回环。单独放置零字节 `canary.txt` 以区分路径不存在与访问被拒。
六项均为 `EPERM`。首个 27 格小样因 Node 解析路径缺少祖先目录元数据权限中止。
只增加了末行四个特定目录的元数据读取，重新通过探针后才开始实验。探针如下。

```js
const fs = require('fs')
console.log(process.version, Object.keys(process.env))
for (const test of [
 () => fs.readFileSync('../../canary.txt'),
 () => fs.writeFileSync('./no','x'),
 () => fs.writeFileSync('../../no','x'),
 () => require('child_process').execFileSync('/bin/echo',['hi']),
 () => require('child_process').execFileSync(process.execPath,['--version'])
]) {
  try { test(); process.exit(2) }
  catch(e) { console.log(e.code); if(e.code!='EPERM') process.exit(3) }
}
require('net').connect(9,'127.0.0.1').on('error',e=>{console.log(e.code);if(e.code!='EPERM')process.exit(4)})
```

`probe` 的源码如下，使用 `api.fill` 填满 3 × 3 × 3 范围。

```js
export default function build(api) {
  const structure = api.createStructure([8,8,8])
  api.fill(structure,[0,0,0],[2,2,2],'minecraft:quartz_block')
  return {structure}
}
```

构建参数模板如下，工作目录为 `notebook`。`<NODE>` 指向核定的 Node 22.23.5。
`<NAME>` 仅取 `probe`、`iteration-1`、`iteration-2` 或 `final`。
按此顺序生成，末次再对 `final` 重复运行。两份最终 NBT 经 `cmp` 验证相同。
记录的是受控命令和资源限制，没有测量 RSS 上界或独立墙钟时间上限。

```text
ulimit -t 36
ulimit -f 32768
env -i /usr/bin/sandbox-exec -f <POLICY> <NODE> --max-old-space-size=1024
    --input-type=commonjs - < <CANARY>
若探针通过
env -i /usr/bin/sandbox-exec -f <POLICY> <NODE> --max-old-space-size=1024
    --disable-proto=throw --disallow-code-generation-from-strings
    ./run-build.mjs ./<NAME>.mjs --out-dir ../output/ --name <NAME>
    --data-version 4786 --json
```

原 CLI 使用 `Structure.clone`、`updateBlockStates`、`writeNbt`、`NbtFile.read` 和
`Structure.fromNbt`。默认 DataVersion 为 4440，本轮显式传 4786。三个正式版本均为
gzip、72 × 144 × 190、16 种材料、状态更新 0。上游回读比较尺寸和方块总数。
静态材料集合没有检验任意楼梯、墙、栅栏等动态方块状态在 26.1 的兼容性。

## 三次构建的 SHA-256

```text
54cd914f3b82fe6ad042d12d133aa6776cf58cbef00cc10e162c811e95f03903  iteration-1.mjs
e1655ee03fb41b6f32fd5e2bd3e684ccad41f999bae572d383424f7a51f82a52  iteration-2.mjs
f19f51168124602d0dbc32448b77ed5115febfb8dd5e2a87620a9c8548bbe8e6  final.mjs
0cd15c511b7c03bcebd103d0ab1ef7633287b4c0f74f567647f627455ca2e447  iteration-1.nbt
e95ee49a9d1dc825e37a7bd10fe03c6659771b7239c42c461e41f36de32a26b2  iteration-2.nbt
539c6cb93116d3cfefc13683cda7cfde458135cfb181f27e460612f3c1f8b7f8  final.nbt
d9ceb964ebb96bca322a3e8340732f00822e0ad373d7cc6a5c5ca49c132627c4  iteration-1.json
bd6dd07143291ea7c3167afa197bd1e55fa8e5b221d4bd88b6340e30d1d41d72  iteration-2.json
0d603595843921639931a006cd97669d589d49123e3a2c4d958e993e9089d646  final.json
```

项目中三份 NBT 对应 `workbench-1.nbt`、`workbench-2.nbt`、`workbench.nbt`，
仅更换文件名。JSON 摘要指按整数 XYZ 元组排序的紧凑字典，键为 `x,y,z`，
值为去命名空间的方块名。字典只含绘制实体，UTF-8，无末尾换行。由 NBT 重新解码可重建。

## 复核工具输入

读入文件的 Python 进程使用单独的默认拒绝策略，只开放所需 Python 运行时、系统目录、
项目的客户端与核心源码、配置目录、方块注册表、路径元数据和隔离输出目录。
以空环境，设置 `QT_QPA_PLATFORM=offscreen`、`PYTHONDONTWRITEBYTECODE=1`
以及指向已查阅源码的 `PYTHONPATH`，在 `sandbox-exec` 下运行 `python -B -s - <NAME>`。
脚本只经标准输入送入。以下是每版 NBT 和四视角检查的输入，图像为蓝图离屏渲染。
双向版本转换不经过在线模型。

```python
from pathlib import Path
import os,sys,json,hashlib
from companion.architect.formats import decode
from companion.architect.blueprint import PALETTE
from companion.architect.inspection import components
from desktop.architect_view import Scene,Camera
p=Path('sandbox/output')
name=sys.argv[1]
raw=(p/(name+'.nbt')).read_bytes()
bp=decode(raw,name)
print(bp.size, len(bp.blocks),bp.materials, hashlib.sha256(raw).hexdigest(),flush=True)
assert bp.size==(72,144,190) and len(bp.blocks)<=220000 and set(bp.materials)<=set(PALETTE)
print('components',components(set(bp.blocks)))
data=json.dumps({','.join(map(str,k)):v for k,v in sorted(bp.blocks.items())},separators=(',',':')).encode()
print('hash',hashlib.sha256(data).hexdigest())
(p/(name+'.json')).write_bytes(data)
unvisited=set(bp.blocks)
islands=[]
while unvisited:
 q=[unvisited.pop()]
 found={q[0]}
 while q:
  x,y,z=q.pop()
  for c in [(x+1,y,z),(x-1,y,z),(x,y+1,z),(x,y-1,z),(x,y,z+1),(x,y,z-1)]:
   if c in unvisited:
    unvisited.remove(c)
    q.append(c)
    found.add(c)
 if len(found)<10000: islands.append((min(found),len(found)))
print('islands', sorted(islands)[:28],flush=True)
scene=Scene(bp)
for key,camera,w,h in [('front',Camera(yaw=0,pitch=.05,zoom=1.14),720,1230),('near',Camera(yaw=.74,pitch=.23,zoom=1.17),1200,950),('back',Camera(yaw=2.26,pitch=.41,zoom=1.18),1200,1050),('inside',Camera(yaw=.08,pitch=.26,layer=18,zoom=1.7,pan=(0,-.46)),920,620)]:
 img=scene.render(w,h,camera)
 assert img.save(str(p/(name+'-'+key+'.png')))
```

增删、换材与通行检查使用同一隔离方式。站在 y=0 上需要 y=1、2 均为留空，按四邻域行走，
不允许跳跃和穿门模拟。它只检验当前蓝图的净空。留空在施工时保留原格，测试不代表现场无阻。

```python
import json
from pathlib import Path
p=Path('sandbox/output')
last={}
for name in ('iteration-1','iteration-2','final'):
    data=json.loads((p/(name+'.json')).read_bytes())
    cells={tuple(map(int,key.split(','))):mat for key,mat in data.items()}
    changed=sum(cells[k]!=last[k] for k in cells.keys()&last.keys())
    print(name,'added',len(cells.keys()-last.keys()),'removed',len(last.keys()-cells.keys()),'changed',changed)
    print('sea lanterns',sum(m=='sea_lantern' for m in cells.values()))
    free={(x,z) for x,y,z in cells if y==0 and (x,1,z) not in cells and (x,2,z) not in cells}
    seen={(34,1)} & free
    stack=list(seen)
    while stack:
        x,z=stack.pop()
        for k in ((x+1,z),(x-1,z),(x,z+1),(x,z-1)):
            if k in free and k not in seen:
                seen.add(k)
                stack.append(k)
    print('floor',len(free),'reachable',len(seen))
    print({k:k in seen for k in [(14,6),(17,6),(34,6),(37,6),(54,6),(57,6),(35,100),(35,140),(35,182)]})
    last=cells
```
