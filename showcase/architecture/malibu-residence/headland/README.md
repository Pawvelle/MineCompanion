# 03 · Malibu Residence / 马里布海景别墅

![Malibu Residence · 实机摄影](../../images/03-1.jpg)

Sponge v3　[body](blueprints/body.schem)　·　[材料](blueprints/materials.json)　·　[竣工验收](acceptance.json)　·　[重放与影集](../../README.md)

## Caldera · 岬湾

西向暖海岬角的单户住宅。三片不同标高的薄壳围着一座临海挑高厅展开。由陆路穿过低矮的双车位展示廊与工作室，过两级台阶看见天窗，再绕过壁炉看海。北面一道六级楼梯只通向书房、主卧和石浴室。南侧的月牙池沿露台绕过起居厅，保留中央海平线。开放滑门用通行缺口表现，车与设备为陈设。无边池以有色玻璃与埋灯表现水面，不含可游泳水体。

本方案由 Codex 开发会话编写参数化 Python 程序，使用 MineCompanion 的 Blueprint、格式转换、工作台归档及 Fabric 实测。没有调用 App 内的其他模型、收费 API 或使用第三方模型资产。用户已认可并授权岬湾 R3，工作台分 106 批写入 26,901 格，逐格回读无差异。独立恢复副本通过相同回读及 12 个检查点实走。[验收记录](acceptance.json)与照片分开保存。[研究记录](REFERENCES.md)只保存出处和观察。

| 版本 | 主体格数 | 设计决策 |
| --- | ---: | --- |
| 岬湾 R1 | 20,175 | 新岬角的独立首稿。车道边缘两格与实地重叠，树冠和灯具有悬空体素。仅供设计复盘。 |
| 岬湾 R2 | 20,281 | 入口收边，车道接缝、庭树、悬灯和玻璃交接修正。清除通行净高冲突。 |
| 岬湾 R3 | 21,634 | 收进悬挑底面和池缘，整理开口与玻璃、庭园及地灯。新岬角实建、回读与恢复验证均通过。 |

R3 主体宽 99、高 24、深 101 格。按真实岬顶宽度取值，避免把客厅或卧室伸到深谷上。20 组构件共用一个坐标系。局部 +Z 对海，+X 沿岸向南。程序的 78、80、82、88 是车道、展厅、客厅、私翼的分层基准，导出时减去 78。曲面由分段三次贝塞尔线和半砖采样构造。石英、暖砂岩与云杉檐底设定明暗关系，结构边框使用灰色混凝土。基础点在 bearings.json 中，维持退入式砂岩基座。地形匹配、预读和批准记录均与具体世界绑定。

## 在仓库根目录重放

使用项目的 Python 环境和配套代码。输入数字 1 到 3 对应上述版本。请输出至新目录。

```sh
destination="$(mktemp -d)"
for revision in 1 2 3; do
  PYTHONPATH="$PWD:$PWD/showcase/architecture" python \
    showcase/architecture/malibu-residence/headland/home.py \
    "$destination/R$revision" "$revision"
done
```

每版输出 blueprint.json、model.nbt、model.schem、components.json、bearings.json、stats.json。重放只生成文件。与 [verification.json](verification.json) 核对原生摘要后，在 Architect 工作台导入主体。新地点应重新勘测并审核台阶和地基。任何旧计划均不可移植。完整场地数据、合成蓝图与原始照片仅在本地保存。旧 Tidal Arc 及其选址已被否决，保留全部历史文件用于比较。
