# Architect 依赖与供应链审计

核对日期为 2026-12-13。此次以现有 Python、PySide6 和 Fabric 技术栈独立实现，未安装被审项目及其依赖。下述 [CycloneDX 1.6 SBOM](WORKBENCH.cdx.json) 的对象是待评估 Workbench 及其内嵌技能，不能当作 MineCompanion 的发行清单。当前产品沿用 [scripts/notices.py](../../scripts/notices.py) 在各实际构建上生成清单。

## 清单与完整性

* Workbench 根清单无 npm 运行依赖。技能 `npm-shrinkwrap.json` 的 SHA-256 为 `7fdfcd3e7d96b48e39dd645941055b96cce42c57c3464ce50bc294e11286ff9b`。共核对 54 个固定 npm 版本，含 4 个直接依赖及各平台可选包。
* 只从 registry.npmjs.org 查询对应版本元数据。54 项的包名、版本、下载地址、SHA-512 完整性和许可字段均与锁一致。检查发布账户、仓库来源和安装钩子。54 项有签名元数据，26 项有证明字段，未做密码学签名验证或发布者身份担保。未发现锁内指向其他注册表的同名替代。直接包及递归的 md5、pako、charenc、crypt、is-buffer 和 fsevents 共 10 个归档在内存中重算 SHA-512，一致。其余 44 个仅核对注册表元数据。SBOM 的 tarball 属性记录这一区别。
* 按注册表记录，34 个 MIT、12 个 MPL-2.0、4 个 BSD-3-Clause，另各一个 Apache-2.0、MIT AND Zlib、ISC、0BSD。只有可选 fsevents 2.3.3 声明 install，调用 node-gyp。还有多平台原生绑定，不作二进制可信背书。未触发生命周期脚本。

| 直接包 | 版本 | 注册表所列发布账户 | 仓库 | 审查结论 |
| --- | --- | --- | --- | --- |
| @mattzh72/lodestone | 0.6.0 | GitHub Actions | [mattzh72/lodestone](https://github.com/mattzh72/lodestone/tree/66116aea2080c64ea09dd3a9f964baa8d8dfe321) | MIT。npm gitHead 与文档快照不同，静态比较两提交 src/ 一致。默认资源包需另核授权。 |
| gl-matrix | 3.4.4 | toji | [toji/gl-matrix](https://github.com/toji/gl-matrix) | MIT。预览计算替代，无需引入。 |
| three | 0.164.1 | mrdoob | [mrdoob/three.js](https://github.com/mrdoob/three.js) | MIT。免去嵌入浏览器与额外发行依赖。 |
| vite | 8.0.16 | GitHub Actions | [vitejs/vite](https://github.com/vitejs/vite) | MIT。以下告警阻止采用该开发服务。 |

对 Lodestone 文档另核对 `references/lodestone/.source.json`。11 项 sourceSha256 与上游 docs 匹配，但所有 vendoredSha256 对应 Builder Skill 的文件，和 Workbench 版本不匹配。对比确认 HTML 注释头后的正文与 Builder Skill 一致，注释头有改动。不可把这个来源文件当成 Workbench 文件的完整性校验。

## 实测告警

只将公开的 package.json 和锁文件分别复制到独立临时目录。在空环境中仅设置 PATH 与临时 HOME，使用 npm 10.9.9 执行下列[审计命令](https://docs.npmjs.com/cli/v10/commands/npm-audit/)。审计会把依赖名和版本发往公开注册表，不提交源码、日志、凭据、模型或世界数据。

```sh
npm audit --ignore-scripts --package-lock-only --json --registry=https://registry.npmjs.org
```

两份锁均返回告警。下表统计受影响的包名，包括沿依赖传播的上层包，不能据此断言此项目实际触发了相关风险。

| 对象 | 报告 | 处理 |
| --- | --- | --- |
| Workbench 内嵌技能 | 4 high。Vite 8.0.16 涉及编辑器调用、[中间件跨源脚本](https://github.com/advisories/GHSA-9jrq-w75r-8gcw)、[文件范围](https://github.com/advisories/GHSA-rq7h-c2jc-7f22)；PostCSS 8.5.15 的 [source map 处理](https://github.com/advisories/GHSA-fxqj-rqcc-2cmp)；[nanoid 3.3.12](https://github.com/advisories/GHSA-28wg-ghj8-5hjv) 与 [source-map-js 1.2.1](https://github.com/advisories/GHSA-68fv-2mgg-jv7q) 的拒绝服务风险。 | 不启动、不打包。未通过升级、删除锁或自动修复掩盖结果。 |
| MineCompanion 已有 Bridge | 6 moderate，共同根因为 [uuid 缓冲区检查](https://github.com/advisories/GHSA-w5hq-g745-h8pq)，影响链含 @azure/msal-node、prismarine-auth、yggdrasil、minecraft-protocol、mineflayer。基线锁 SHA-256 为 `31a2c4e8822e69d4d99420e48f5ed2946f2ea5ad1446c91c39ae601679fc96cf`。 | 既有风险，未改共享依赖。需负责人独立验证兼容的 uuid 及上游依赖更新，回归微软认证和 Java 26.1。不要使用自动降级到 mineflayer 1.4.0 的建议。 |

本地环境未发现 OSV-Scanner、Semgrep、Bandit 或 pip-audit。未安装额外扫描器。未对其余只作思路参考的仓库递归安装依赖，也未给出其依赖安全结论。SBOM 用 CycloneDX [1.6 JSON Schema](https://github.com/CycloneDX/specification/blob/1.6/schema/bom-1.6.schema.json) 做 Draft 7 校验通过。该校验仅核对结构。重新引入 npm、三维模型解析库、游戏资源或跨平台原生二进制前，需要按目标平台重新核验来源、完整性、漏洞、许可及隔离测试。
