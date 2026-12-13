"""Select short, local design notes. Text can select topics but cannot add instructions.

Independent interpretation of Workbench 3fda2cbe, skills/minecraft-architecture/
SKILL.md and references/{site-survey,aesthetic-review,floors,lighting,deployment}.md.
"""

import re

_LIMIT = 7
_CONTEXT = {
    "landmark": (
        "复刻依据",
        "优先保留有据可查的原始比例、轮廓和历史特征。审美建议不得改动这些特征。",
        "内部缺乏资料时留空，或把推测性设计单独标注，不得当作真实还原。",
    ),
    "design": (
        "设计范围",
        "先定用途、正面和视觉焦点。只用允许的材料与声明式构件表达，按局部坐标组合。",
    ),
    "import": (
        "导入依据",
        "核对来源、许可和原始尺度，保留原件。预览时标明重建方法和不能落地的材料。",
    ),
}

# Keep shared methods separate from mode restrictions and named style preferences.
# Each entry contains synonyms and one actionable check, all written for the local pipeline.
_TOPICS = {
    "场地勘测": (
        "场地 勘察 现场 复勘 选址 地形 site survey",
        "记录世界、维度、版本和观测时间。标出未知列、保护对象和高差，接触面变化后复勘。",
    ),
    "地形适应": (
        "场地 地形 山地 岸线 坡地 水边 斜坡 terrain slope",
        "用占地四角及中部核对地基标高。遇坡地或水域先缩尺或换址，保留原地貌。",
    ),
    "建筑选址": (
        "场地 选址 地基 朝向 site location",
        "在连续已加载平地上试放包围盒，核对限高、入口退距和玩家位置，避开保护范围。",
    ),
    "轮廓与体量": (
        "轮廓 体量 天际线 塔 立面 silhouette massing tower",
        "把主体、裙房和顶部拆成体块。从正侧远景看主次，先保住标志性开口与负空间。",
    ),
    "比例与尺度": (
        "比例 尺度 缩放 高度 尺寸 scale height proportions",
        "按已知总高定每格长度，三轴等比换算。先取整关键标高，再分配层间余量，避免累积偏差。",
    ),
    "结构连接": (
        "承重 梁柱 支撑 屋檐 悬挑 拱 support joints",
        "从悬挑末端沿梁、托架、柱墙追到地基。仅角点相碰时补实连接或缩短跨度。",
    ),
    "材料搭配": (
        "材料 材质 配色 调色板 palette material materials",
        "用主材统一大面，次材勾边，强调色留给入口和节点。先试一跨，再按节奏重复。",
    ),
    "入口设计": (
        "入口 门厅 大门 门廊 entrance foyer",
        "从到达方向以玩家眼高检查门洞可见性。用退台或门廊强调入口，门前留出平整落脚处。",
    ),
    "空间动线": (
        "动线 通道 走廊 通行 过道 入口 circulation corridor",
        "从入口逐段走到各功能区和楼梯。检查转角与家具间隙，通路至少预留两格垂直净空。",
    ),
    "楼层功能": (
        "楼层 分层 多层 二层 二楼 复式 storey stories floor floors",
        "逐层列出用途、层高和上下联系。将公共活动靠近入口，安静空间避开穿行路线。",
    ),
    "室内布局": (
        "室内 内部 内饰 房间 卧室 客厅 interior room",
        "先画门、窗和固定柱位，再划活动区与交通带，核对开门范围和窗前视线。",
    ),
    "地板铺装": (
        "地板 铺装 地砖 地毯 拼花 铺地 flooring paving",
        "入口中心对齐图案原点，走廊顺行进方向排缝。余宽放在收边，避开柱脚和梯井。",
    ),
    "楼梯": (
        "台阶 梯井 楼层 阶梯 stair stairs staircase",
        "按层高排梯段，在楼板预留洞口。逐级核对头顶净空、栏边、转台和到达层出口。",
    ),
    "门窗": (
        "窗户 窗洞 玻璃 门扇 房门 window windows door doors",
        "按柱距排列洞口。检查门扇上下半、朝向和开合空间，窗台避开梁和高柜。",
    ),
    "屋檐": (
        "挑檐 飞檐 檐口 斗拱 中式 日式 eave eaves",
        "由墙顶逐层外挑，转角用连续角梁接回支座。沿檐底检查断线、悬角和挡窗处。",
    ),
    "屋顶": (
        "屋面 屋脊 瓦顶 坡顶 殿堂 尖顶 roof roofing",
        "先定檐口和屋脊标高，用同一截面重复排坡。剖开检查脊线、山墙交接和角部缺口。",
    ),
    "景观": (
        "庭院 花园 园林 广场 水景 公园 landscape garden",
        "从入口、窗内和远处各选一条视线。近处用低矮植栽过渡，把远景焦点留给主体。",
    ),
    "庭院": (
        "中庭 院落 四合院 天井 院子 courtyard patio",
        "在院心保留开敞面，沿边组织廊道。对齐出入口，检查环路和屋檐下的有效宽度。",
    ),
    "道路": (
        "路径 小径 道路 步道 街道 road path walkway",
        "先连通到达点、入口和各支路，再向两侧扩宽。转角留转身空间，接缝与门槛齐平。",
    ),
    "水景": (
        "水池 池塘 河岸 湖边 喷泉 水边 pond water fountain",
        "按岸线和深浅分区，逐层查底面和侧壁是否封闭。水流仅作预览，静态检查不能证明不漏。",
    ),
    "植被": (
        "树木 树冠 绿化 植栽 花坛 花园 garden plant plants trees vegetation",
        "按乔木、灌丛和低草分层布置。给树冠留生长空间，保持窗前、路口和灯槽开敞。",
    ),
    "家具": (
        "室内 桌椅 书架 床铺 沙发 陈设 furniture",
        "按用途标出占地和使用面。椅后留通道，柜前留操作位，避免遮住窗洞或梯口。",
    ),
    "隐藏式照明": (
        "照明 灯光 灯带 暗藏 隐藏灯 夜景 lighting light",
        "把光源退入顶槽或台阶侧面，给光线留出口。站在通路眼高检查遮挡，避免用实墙封死。",
    ),
    "夜景构图": (
        "灯光 照明 夜景 夜间 夜晚 lighting night",
        "沿路径导向、入口提亮、背景收暗。分层实测眼高方块光，天空光另记，单查转角暗点。",
    ),
    "多角度审美评价": (
        "审美 评价 远景 多角度 构图 美化 review aesthetics",
        "比较远景轮廓、入口眼高、室内、剖面和夜景。八项各评 0 至 3 分，低于 2 分写明改法。",
    ),
    "结构检查": (
        "检查 验收 预检 断裂 悬空 重力 施工 inspect inspection",
        "查六面连通、重力块支撑、梯口净空和门窗配对。未读取的格子保持未知，现场再核验。",
    ),
    "施工预检": (
        "施工 部署 授权 预检 落地 回滚 preflight deploy build",
        "预览不授权施工。核对世界、维度、版本、范围和审批，逐格确认原态，仅向未受保护的空气写入。",
    ),
    "局部修复": (
        "修复 返工 修补 偏差 验收 冲突 repair fix",
        "记录不符坐标和原因，只改相关构件。新版本重新授权，修正一次后复测，仍有偏差则停止并报告。",
    ),
    "建筑回滚": (
        "回滚 还原现场 撤销 撤回 施工 备份 rollback undo",
        "施工前独立备份。撤回须另行授权，核对签名记录与当前状态，自上而下撤回本计划落块，冲突即停。",
    ),
    "东亚木构": (
        "日式 和风 中式 古建 木构 斗拱 japanese chinese",
        "先排柱网，按开间接梁和檐下托架。角部逐层抬升，屋面接缝跟随柱跨。",
    ),
    "现代立面": (
        "现代 极简 modern minimalist",
        "用少量大面确定主次，窗带沿柱网分段。通过凹入和接缝分层，转角保持线条连续。",
    ),
    "哥特立面": (
        "哥特 尖拱 gothic",
        "沿长轴重复尖拱与扶壁，竖向分格贯通窗带。检查塔身、尖顶和后立面是否连续。",
    ),
}

_FALLBACK = {
    "landmark": ("比例与尺度", "轮廓与体量", "多角度审美评价"),
    "design": ("轮廓与体量", "材料搭配", "入口设计", "空间动线", "隐藏式照明"),
    "import": ("比例与尺度", "结构检查", "建筑选址"),
}


def _source(name: str) -> str:
    if name.endswith((".nbt", ".schem")):
        return "标为已有蓝图适配。核对数据版本和旋转后的方块属性，省略格保持原状。"
    if name.endswith(".geojson"):
        return "标为地理轮廓拉伸。核对米制高度和内庭边界，楼层与屋面推演须注明。"
    if name.endswith((".obj", ".stl", ".ply", ".glb", ".gltf")):
        return "标为网格体素化。核对竖轴与细部厚度，仅对闭合网格考虑填充。"
    return "先区分已有蓝图、三维网格和地理轮廓，再选择对应导入方法。"


def guides(mode: str, text: str) -> dict[str, list[str]]:
    """Return bounded advice for a design brief, public name or local filename.

    No prompt, path or site data is copied into results. Files are never opened.
    Explicit topic names precede keyword matches, then mode defaults fill a short list.
    """
    if not isinstance(mode, str) or mode not in _CONTEXT:
        raise ValueError("建筑指南模式无效")
    if not isinstance(text, str) or len(text) > 8192:
        raise ValueError("建筑指南需求限 8192 字符")
    query = text.strip().casefold()
    if mode == "import":
        query = query.replace("\\", "/").rsplit("/", 1)[-1]
    title, *rules = _CONTEXT[mode]
    if mode == "import":
        rules.append(_source(query))
    result = {title: rules}
    words = set(re.findall("[a-z]+", query))
    direct = [key for key in _TOPICS if key in query]
    related = [
        key
        for key, (terms, _) in _TOPICS.items()
        if any(term in (words if term.isascii() else query) for term in terms.split())
    ]
    for topic in direct + related + list(_FALLBACK[mode]):
        result[topic] = [_TOPICS[topic][1]]
        if len(result) == _LIMIT:
            break
    return result
