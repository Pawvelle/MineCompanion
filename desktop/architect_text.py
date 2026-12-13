"""English display text for Architect domain events. The persisted data stays canonical.

Only match system messages at the display boundary. Unknown strings, user content
embedded in known messages, and raw diagnostic records keep their original values.
"""

import re

from .i18n import is_english

_LANDMARKS = {
    "埃菲尔铁塔": "Eiffel Tower",
    "胡夫金字塔": "Great Pyramid of Giza",
    "卡夫拉金字塔": "Pyramid of Khafre",
    "天坛祈年殿": "Hall of Prayer for Good Harvests",
    "比萨斜塔": "Leaning Tower of Pisa",
    "伊丽莎白塔": "Elizabeth Tower",
    "泰姬陵": "Taj Mahal",
    "古罗马斗兽场": "Colosseum",
    "巴黎圣母院": "Notre-Dame de Paris",
    "悉尼歌剧院": "Sydney Opera House",
}
_CANONICAL = {name.casefold(): key for key, name in _LANDMARKS.items()}
_SHAPES = {"pyramid": "金字塔", "square tower": "方塔", "round tower": "圆塔", "dome": "穹顶"}
_SIZE = r"[0-9]{1,4}(?:\.[0-9]{1,4})?"
_DIMENSIONS = re.compile(
    r"(.{1,80}?)\s+(" + "|".join(_SHAPES) + r")\s+(" + r"\s*[x×*]\s*".join([_SIZE] * 3) + ")",
    re.IGNORECASE | re.ASCII,
)


def landmark(name: str) -> str:
    """Localize only built-in landmark names. Preserve custom project names."""
    return _LANDMARKS.get(name, name) if is_english() else name


def canonical_landmark(name: str) -> str:
    """Normalize catalogue names and explicit dimensions for the landmark parser only."""
    cleaned = name.strip()
    if len(cleaned) <= 512 and (match := _DIMENSIONS.fullmatch(cleaned)):
        label, kind, dimensions = match.groups()
        return f"{label} {_SHAPES[kind.lower()]} {dimensions}"
    return _CANONICAL.get(cleaned.casefold(), name)


# Progress is emitted by Harness for actual starts, failed checks and completions.
_OPERATIONS = {
    "核对任务版本与工具预算": "Checking the task version and tool budget",
    "查阅绘图语法与材料": "Looking up drawing syntax and materials",
    "读取建筑资料与设计知识": "Reading references and design guidance",
    "读取地形摘要": "Reading the terrain summary",
    "核对局部地形": "Checking local terrain",
    "编译建筑程序": "Compiling the design program",
    "编译构件配方": "Compiling the component recipe",
    "读取当前设计": "Reading the current design",
    "局部修订建筑程序": "Revising part of the design program",
    "修改指定构件": "Editing the selected components",
    "检查结构与投影": "Checking structure and projections",
    "比较场地与地基方案": "Comparing sites and foundations",
    "渲染蓝图": "Rendering the blueprint",
    "提交蓝图供独立校验": "Submitting the blueprint for independent checks",
    "查询材料": "Looking up materials",
    "测量尺寸与构件": "Measuring dimensions and components",
    "提议候选场地": "Proposing sites",
    "建筑工具": "Running a design tool",
}
_MESSAGES = {
    "无法读写本地文件，请检查文件位置和访问权限。": (
        "Cannot access the file. Check its location and permissions."
    ),
    "Codex 响应超时，请检查连接。": "Codex timed out. Check the connection.",
    "Codex 请求未完成，请检查连接和程序版本。": (
        "Codex couldn't complete the request. Check the connection and CLI version."
    ),
    "Codex 安全设置未生效，已停止本次操作。": (
        "Stopped because the Codex safety settings did not take effect."
    ),
    "无法读取模型服务的响应，请检查服务地址和模型配置。": (
        "Could not read the provider response. Check the service URL and model settings."
    ),
    "目标方块已变化，请重新检查场地。": "Target blocks changed. Check the site again.",
    "目标区域包含受保护的方块，请更换场地。": "Protected blocks here. Choose another site.",
    "游戏拒绝了本次操作，请检查世界状态和诊断记录。": (
        "The game declined this action. Check the world and diagnostics."
    ),
    **{"正在" + key: value + "…" for key, value in _OPERATIONS.items()},
    **{key + "未通过": value + " · Failed" for key, value in _OPERATIONS.items()},
    **{"已" + key: value + " · Done" for key, value in _OPERATIONS.items()},
    "需求": "Design brief",
    "检索建筑资料": "Researching the building",
    "只读勘测": "Read-only survey",
    "规划尺度与构件": "Planning scale and components",
    "生成建筑": "Designing the building",
    "场地与地基": "Site and foundation",
    "生成预览": "Generating preview",
    "校验蓝图": "Checking the blueprint",
    "待玩家授权": "Awaiting player approval",
    "施工预检": "Pre-build checks",
    "分批施工": "Building in batches",
    "世界回读": "Reading blocks back from the world",
    "归档": "Archiving",
    "等待预检": "Waiting for preflight checks",
    "预检": "Preflight checks",
    "施工": "Building",
    "回滚": "Rolling back",
    "回读验收": "Verifying blocks in the world",
    "已暂停": "Paused",
    "已回滚": "Rolled back",
    "已验收": "Verified",
    "已取消": "Cancelled",
    "已中止": "Stopped",
    "规划场地与编译蓝图": "Planning the site and compiling the blueprint",
    "检查结构与资料": "Checking the structure and references",
    "等待授权": "Awaiting approval",
    "仅预览": "Preview only",
    "已读取本版相同视角的预览": "Reused this version’s preview from the same angle.",
    "Codex 会话已连接": "Codex session connected.",
    "Codex 正在设计": "Codex is working on the design.",
    "Codex 回合完成，正在核对交付": "Codex finished its turn. Checking the submission.",
    "已收到模型结果，正在核对配方": "Model response received. Checking the recipe.",
    "当前模型不支持图片，已改用文字与几何检查": (
        "This model cannot use images. Using text and geometry checks."
    ),
    "已压缩会话上下文": "Session context compacted.",
    "已更新设计计划": "Design plan updated.",
    "Codex 正在重试连接": "Codex is reconnecting.",
    "设计已取消": "Design cancelled.",
    "设计未交付": "No design was delivered.",
    "使用用户提供的尺寸": "Using the dimensions you provided.",
    "联网资料未取得，仅使用本地证据": "Online references unavailable. Using local evidence only.",
    "未取得地形，继续生成离线预览": "No terrain data. Continuing with an offline preview.",
    "等待审核施工计划": "Build plan ready for review.",
    "蓝图仅供预览": "Blueprint for preview only.",
    "重新选址，原审批失效": "Site changed. Previous approval expired.",
    "玩家批准回滚": "Player approved rollback.",
    "玩家批准当前计划": "Player approved the current plan.",
    "重编译最近完整草稿，仅供检查和续改": (
        "Recompiling the last complete draft for review and editing only."
    ),
    # Design, history and recovery.
    "阶段的前置任务尚未完成": "Complete the prerequisites for this stage first.",
    "任务编号无效": "Invalid task ID.",
    "拒绝链接工作区": "Linked workspaces are not allowed.",
    "任务摘要超限": "Task summary exceeds the size limit.",
    "拒绝异常检查点": "Invalid checkpoint rejected.",
    "检查点损坏或版本不兼容，请从建筑档案打开保存的蓝图": (
        "Checkpoint damaged or incompatible. Open the saved blueprint in the Library."
    ),
    "检查点与任务不匹配，请改从建筑档案打开保存的蓝图": (
        "This checkpoint belongs to another task. Open the saved blueprint in the Library."
    ),
    "已有建筑任务正在执行": "Another Architect task is running.",
    "草稿文件缺失、损坏或版本不兼容，已保留原文件": (
        "Draft missing, damaged or incompatible. Original files left unchanged."
    ),
    "最近草稿无法核验，已打开上次交付版。请保留草稿并另行设计。": (
        "Latest draft could not be verified. Opened the last submission. Keep the draft "
        "and start a separate design."
    ),
    "没有可恢复的设计": "No design to recover.",
    "拒绝异常文件": "Invalid file rejected.",
    "草稿超限": "Draft exceeds the size limit.",
    "无效草稿编号": "Invalid draft ID.",
    "草稿摘要已改变": "Draft checksum changed.",
    "草稿源码已改变": "Draft source changed.",
    "草稿与原程序不一致": "Draft does not match the original program.",
    "未提交草稿 · 只读预览，请用反馈继续原会话": (
        "Unsubmitted draft · Read-only preview. Use Feedback to continue the session."
    ),
    "请输入有效的建筑需求": "Enter a valid design brief.",
    "请输入有效的建筑名称或需求": "Enter a valid building name or design brief.",
    "未知建筑任务类型": "Unknown design task type.",
    "未知建筑模式": "Unknown design mode.",
    "建筑目标高度无效": "Invalid target height.",
    "本地文件仅供离线导入": "Local files can only be imported offline.",
    "请先完成或回滚该施工计划，再续改": "Finish or roll back this build before editing.",
    "任务或版本已变，请先打开最新设计": "Task or version changed. Open the latest design.",
    "未提交草稿只可预览和续改": "Unsubmitted drafts can only be previewed or revised.",
    "请先完成或回滚已有施工计划": "Finish or roll back the current build first.",
    "施工授权已失效或任务繁忙": "Build approval expired or the task is busy.",
    "设计版本或场地已变，请重新勘测并审批": (
        "Design version or site changed. Survey again and review the new plan."
    ),
    "回读凭据不完整，请核对施工档案": "Incomplete verification receipt. Check the build record.",
    "模拟模式仅供离线预览": "Mock mode supports offline previews only.",
    "变换后蓝图没有变化，保留当前方案。": "No change to the blueprint. Current design kept.",
    "方案已更新，请重新勘测并授权": "Design updated. Survey again and approve the new plan.",
    "局部材料已调整，请重新勘测并授权": "Materials changed. Survey again and approve the new plan.",
    "当前蓝图不含可编辑配方": "This blueprint has no editable recipe.",
    "需要可编辑的原始配方": "The original editable recipe is required.",
    "修订没有改变蓝图": "The revision did not change the blueprint.",
    "配方已调整，请检查版本差异并重新勘测": "Recipe updated. Compare versions and survey again.",
    "原配方与蓝图不匹配，已停用该配方的续改。": (
        "The original recipe does not match the blueprint. Editing this recipe is disabled."
    ),
    "档案与当前设计任务不符": "This record belongs to a different design task.",
    "本地档案 · 请勘测后重新审批": "Local record · Survey again and review the plan.",
    "已恢复施工记录，执行前须重新审批": "Build record restored. New approval required.",
    "没有可用的真实世界施工计划": "No build plan is available for the current world.",
    "无法施工，请检查权限、材料及几何报告": (
        "Cannot build. Check permissions, materials and geometry."
    ),
    "未找到本地蓝图": "Local blueprint not found.",
    "档案摘要不匹配": "Record checksum mismatch.",
    "无法核对该任务的蓝图来源": "Could not verify the source of this task’s blueprint.",
    "施工档案不存在或已损坏，请重新生成并核对蓝图": (
        "Build record missing or damaged. Regenerate and review the blueprint."
    ),
    # Survey and site selection.
    "高度图步幅越界": "Heightmap sampling step out of range.",
    "未知高度图": "Unknown heightmap.",
    "未知勘测格式": "Unknown survey format.",
    "无效勘测列": "Invalid survey column.",
    "无效地表状态": "Invalid surface block state.",
    "勘测半径越界": "Survey radius out of range.",
    "勘测期间场地已变化，请重新勘测": "The site changed during the survey. Survey again.",
    "勘测坐标越界或重复": "Survey coordinates out of range or duplicated.",
    "场地未加载": "Site not loaded.",
    "朝向越界": "Orientation out of range.",
    "地形适配与原建筑重叠": "Terrain edits overlap the original structure.",
    "原状态超出批准目标": "Original block states exceed the approved scope.",
    "世界或蓝图已变，请重新勘测": "World or blueprint changed. Survey again.",
    "占地过大，请降低复刻高度": "Footprint too large. Reduce the replica height.",
    "底层没有可接地的建筑构件": "No component on the bottom layer can rest on the ground.",
    "未找到连续平坦且无保护对象的场地，请换位置或减小高度": (
        "No flat, continuous site clear of protected objects. Move or reduce the height."
    ),
    "指定入口不在建筑前沿": "The selected entrance is not on the front edge.",
    "悬空地表过多，无法安全落地": "Too much unsupported terrain for safe placement.",
    "横跨无支撑区域过宽": "The unsupported span is too wide.",
    "地基体积超出施工预算": "The foundation exceeds the build limit.",
    "入口净高超出世界高度": "Entrance clearance exceeds the world height limit.",
    "地形适配超出施工预算": "Terrain edits exceed the build limit.",
    "当前世界无施工权限，可先预览原建筑": (
        "No build permission in this world. You can preview the original design."
    ),
    "候选数量、地势或朝向越界": "Site count, elevation range or orientation out of bounds.",
    "地基须使用稳定石材": "Use a stable stone material for the foundation.",
    "勘测后世界已改变": "The world changed after the survey.",
    "当前世界没有施工权限，请检查服务端权限后重新勘测": (
        "No build permission in this world. Check server permissions and survey again."
    ),
    "游戏材料或地形接口已改变，请重新勘测": (
        "Available materials or the terrain interface changed. Survey again."
    ),
    "候选场地有实体或障碍，请换位置重新勘测": (
        "Entities or obstacles at the proposed site. Move and survey again."
    ),
    "候选与蓝图不匹配，须重新勘测": "Site does not match the blueprint. Survey again.",
    "场地与勘测不匹配，请重新勘测": "Site does not match the survey. Survey again.",
    "测量与交付的方块不一致，已停止选址": (
        "Measured and submitted blocks differ. Site selection stopped."
    ),
    "当前世界无施工权限。请更换世界或关闭自动勘测后预览": (
        "No build permission. Switch worlds or turn off automatic surveys to preview."
    ),
    # Game connection, checks and execution.
    "无法确认 Fabric 响应，请恢复连接后重新预检": (
        "Fabric response unconfirmed. Reconnect and repeat preflight checks."
    ),
    "游戏身份、版本或维度发生变化": "Game identity, version or dimension changed.",
    "不完整的现场状态": "Incomplete site data.",
    "区块未知、未加载或读数不完整": "Unknown or unloaded chunks, or incomplete readings.",
    "建筑会话禁止其他动作": "Other actions are disabled during a build session.",
    "未确认完整批次": "The full batch was not confirmed.",
    "等待当前批次确认": "Waiting for batch confirmation.",
    "请只打开一个带 Architect Mod 的 26.1 单人世界，保持游戏运行": (
        "Keep exactly one 26.1 single-player world open with the Architect mod installed."
    ),
    "存档身份不一致": "World save ID mismatch.",
    "尚未批准当前蓝图、世界和范围": "This blueprint, world and edit area still need approval.",
    "世界、维度或服务端权限不符": "World, dimension or server permissions do not match.",
    "施工目标超出预算": "The planned edits exceed the build limit.",
    "原始地形状态不可安全恢复": "The original terrain cannot be safely restored.",
    "已完成回滚，原计划已关闭": "Rollback complete. Original plan closed.",
    "已启动回滚，请重新勘测并审批新计划": "Rollback started. Survey again and approve a new plan.",
    "已完成验收，请重新勘测并审批新计划": (
        "Build already verified. Survey again and approve a new plan."
    ),
    "没有本次施工写入记录": "No block edits recorded for this build.",
    "地基状态或保护范围已变化": "Foundation state or protected area changed.",
    "入口净高或悬空区域发生变化，请重新勘测": (
        "Entrance clearance or unsupported areas changed. Survey again."
    ),
    "未确认任何可撤回的施工方块": "No build edits confirmed as safe to roll back.",
    "未找到服务器签名施工记录": "No server-signed build record found.",
    "服务器未授权此计划": "Server did not authorize this plan.",
    "批次中止，需重新预检": "Batch stopped. Repeat preflight checks.",
    # Official Codex session, model selection, approval and usage.
    "未找到官方 Codex，请在专业模式设置中选择程序": (
        "Codex not found. Select the official executable in Codex settings."
    ),
    "此档案没有可续改的程序或配方，请保留原稿并新建设计": (
        "No editable program or recipe in this record. Keep the original and start a new design."
    ),
    "Codex 已结束，但没有提交通过检查的蓝图。可恢复任务继续修订。": (
        "Codex finished without a validated blueprint. Resume the task to revise it."
    ),
    "本次提交未改变方块，已保留旧版": "No blocks changed. Previous version kept.",
    "请在 Codex 设置中选择并核对官方可执行文件": (
        "Select and verify the official executable in Codex settings."
    ),
    "Codex 需要独立的本机绝对目录": "Codex requires an absolute path to a separate local folder.",
    "Codex 目录权限不安全": "Unsafe permissions on the Codex folder.",
    "独立 Codex 目录含额外配置，请使用干净的专用目录": (
        "Extra configuration detected. Use a clean, dedicated Codex folder."
    ),
    "检测到额外的 Codex 工具或网络配置": "Unexpected Codex tools or network settings detected.",
    "无法使用系统钥匙串，请先检查默认钥匙串并解锁": (
        "Keychain unavailable. Check and unlock your default keychain."
    ),
    "Codex 额度或速率已达上限": "Codex usage or rate limit reached.",
    "Codex 登录已过期，请重新授权": "Codex session expired. Sign in again.",
    "当前账号没有访问权限": "This account does not have access.",
    "Codex 网络连接异常": "Codex network connection failed.",
    "当前账号或版本无法使用所选模型": "This account or version cannot use the selected model.",
    "无法恢复原会话，请核对账号和本地会话记录": (
        "Cannot resume the session. Check your account and local session history."
    ),
    "未检测到本地官方 Codex 可执行文件": "Official Codex executable not found on this device.",
    "请选择具有 OpenAI 签名的官方原生 Codex 程序": (
        "Select the official native Codex executable signed by OpenAI."
    ),
    "Codex 签名校验超时，请检查安装后重试": (
        "Codex signature check timed out. Check the installation and retry."
    ),
    "Codex App Server 已退出，请检查安装、版本和钥匙串": (
        "Codex App Server exited. Check the installation, version and keychain."
    ),
    "Codex 返回了无法处理的协议数据": "Unsupported Codex protocol data.",
    "Codex 连接不可用": "Codex connection unavailable.",
    "Codex 请求超出大小限制": "Codex request exceeds the size limit.",
    "Codex 连接已断开": "Codex disconnected.",
    "无法读取本次订阅窗口，已暂停设计": "Cannot read the subscription usage window. Design paused.",
    "订阅窗口数据异常，已暂停设计": "Invalid subscription usage window. Design paused.",
    "请将任务、Codex 配置和源码仓库分别放在独立目录": (
        "Use separate folders for tasks, Codex configuration and source code."
    ),
    "请使用 Codex CLI 0.177.x，本机验证版本为 0.177.4": (
        "Use Codex CLI 0.177.x. Version 0.177.4 was tested locally."
    ),
    "无法验证独立 Codex 目录": "Cannot verify the dedicated Codex folder.",
    "账号状态无法识别，请重新检测连接": "Unknown account status. Check the connection again.",
    "Codex 模型目录格式不兼容，请核对程序版本": (
        "Incompatible Codex model list. Check your CLI version."
    ),
    "模型目录分页异常，请重新检测连接": "Model list pagination failed. Check the connection again.",
    "Codex 模型目录超出范围": "Codex model list exceeds the limit.",
    "已登录或正在登录，请先取消或退出": (
        "Already signed in or signing in. Cancel or sign out first."
    ),
    "无法验证官方登录地址": "Cannot verify the official sign-in URL.",
    "请先启动官方登录": "Start the official sign-in process first.",
    "登录超时，请重新登录": "Sign-in timed out. Sign in again.",
    "Codex 服务请求过多": "Too many Codex service requests.",
    "本次请求未获授权": "This request was not authorized.",
    "建筑设计已中断": "Design interrupted.",
    "请先在工作台登录官方 Codex 账号": "Sign in to Codex in Architect first.",
    "无法确认订阅额度，请检查网络和账号授权": (
        "Cannot verify subscription limits. Check your connection and account access."
    ),
    "无法确认仅使用订阅额度，请检查用量和额外付费设置": (
        "Cannot confirm subscription-only usage. Check usage and extra spending settings."
    ),
    "所选模型或推理强度不可用，请刷新模型列表": (
        "Model or reasoning effort unavailable. Refresh the model list."
    ),
    "账号已变化或无法核对，请确认登录状态后重新授权": (
        "Account changed or could not be verified. Check your sign-in and authorize again."
    ),
    "Codex 会话正在使用中": "Codex session in use.",
    "请设置合理的时间和工具调用上限": "Choose valid time and tool call limits.",
    "建筑需求为空或过长": "Design brief is empty or too long.",
    "Codex 建筑设计超时，已中断": "Codex design timed out and was interrupted.",
    "Codex 返回的回合数据不兼容，请检查程序版本": (
        "Incompatible Codex turn data. Check your CLI version."
    ),
    "参考图仅支持不超过 3 MiB 的 PNG、JPEG 或 WebP": (
        "Use a PNG, JPEG or WebP reference image up to 3 MiB."
    ),
    "建筑工具定义未获准或名称重复": "Unapproved tools or duplicate tool names.",
    "本次会话没有可用的建筑工具": "No design tools available for this session.",
    "本轮已触及额度边界，已中断": "Usage limit reached. Turn interrupted.",
    "账号状态已变化": "Account status changed.",
    "已拒绝回合开始前的工具请求": "Tool request rejected before the turn started.",
    "Codex 事件过多，已中断": "Too many Codex events. Turn interrupted.",
    "原会话与当前建筑任务、工具或账号不匹配": (
        "Original session does not match the current task, tools or account."
    ),
    "会话权限、工作目录或模型发生变化": "Session permissions, working folder or model changed.",
    "检测到未获准的 MCP 连接": "Unapproved MCP connection detected.",
    "已达到本轮建筑工具调用上限": "Reached this turn’s design tool call limit.",
    "已拒绝无效、重复或跨任务的工具请求": "Invalid, duplicate or cross-task tool request rejected.",
    "建筑工具调用超时": "Design tool call timed out.",
    "建筑工具已停止，本轮已中断。请从任务记录检查最近成功编译的草稿。": (
        "Tool stopped and turn interrupted. Check the last compiled draft in Task history."
    ),
    "Codex 返回了无效回合编号，已关闭连接": "Invalid turn ID from Codex. Connection closed.",
    "拒绝使用环境、外部网络或文件工具": "Environment, external network or file tools denied.",
    "本轮已中断": "Turn interrupted.",
    "检测到文件变更，已中断": "File changes detected. Turn interrupted.",
    # Economy mode configuration and budget checks.
    "model.base_url 不是有效的 API 地址": "Invalid API base URL.",
    "model.base_url 必须是 HTTP(S) API 地址": "Use an HTTP or HTTPS API base URL.",
    "远程 API 地址需要 HTTPS": "Remote API URLs require HTTPS.",
    "请填写服务地址": "Enter the service URL.",
    "请填写建筑模型地址": "Enter the design model’s service URL.",
    "请选择支持 Responses 或 Chat Completions 的服务": (
        "Choose a service that supports Responses or Chat Completions."
    ),
    "建筑模型协议或推理强度无效": "Invalid protocol or reasoning effort for the design model.",
    "请填写有效的模型 ID": "Enter a valid model ID.",
    "调用次数、输出长度、超时或预算无效": "Invalid call limit, output length, timeout or budget.",
    "请同时填写输入和输出单价，或均留零使用内置估算": (
        "Enter both input and output rates, or leave both at zero for built-in estimates."
    ),
    "请先设置自定义服务的每百万输入与输出 Token 美元单价": (
        "Set the custom service’s input and output rates in USD per million tokens."
    ),
    "请为建筑工作台单独提供有效的 API Key": "Provide a valid API key for Architect.",
    "重复字段": "Duplicate field.",
    "服务返回了无效 JSON": "Service returned invalid JSON.",
    "需要 JSON 对象": "Expected a JSON object.",
    "服务响应压缩格式不受支持": "Unsupported response compression.",
    "服务响应过大": "Service response too large.",
    "建筑模型响应超时，已停止，未确认用量请核对账单": (
        "Model response timed out. Stopped. Usage unconfirmed. Check your bill."
    ),
    "建筑模型连接失败，已停止，未确认用量请核对账单": (
        "Could not connect to the model. Stopped. Usage unconfirmed. Check your bill."
    ),
    "服务没有提供模型列表": "Service did not return a model list.",
    "图片应为不超过 4 MiB 的 PNG、JPEG、GIF 或 WebP": (
        "Use a PNG, JPEG, GIF or WebP image up to 4 MiB."
    ),
    "图片类型不受支持": "Unsupported image type.",
    "建筑模型上下文超限，已停止": "Design context limit exceeded. Stopped.",
    "剩余预算不足，已暂停后续建筑模型请求": "Insufficient budget. Further model requests paused.",
    "已达到本次设计调用上限": "Request limit reached for this design.",
    "模型用量异常，已停止": "Unexpected model usage. Stopped.",
    "模型报告的用量超过预算，已停止，请核对服务商账单": (
        "Reported usage exceeds the budget. Stopped. Check your provider’s bill."
    ),
    "工具参数过大": "Tool arguments too large.",
    "未批准该版本或场地索引": "Version or site index not approved.",
    "续改现有配方需要当前 revision": "Editing an existing recipe requires its current revision.",
    "拒绝未注册的建筑工具或非法参数": "Unregistered tool or invalid arguments rejected.",
    "建筑模型输出不完整": "Incomplete design model output.",
    "拒绝非声明式建筑工具": "Only declarative design tools are allowed.",
    "工具调用消息格式无效": "Invalid tool call message format.",
    "推理模式未返回工具调用所需的上下文": "Missing reasoning context for the tool call.",
    "已达到建筑工具调用上限": "Design tool call limit reached.",
    "无效工具调用 ID": "Invalid tool call ID.",
    "工具参数无效": "Invalid tool arguments.",
    "模型重复提交相同的无效参数，已停止后续请求": (
        "Model repeated the same invalid arguments. Further requests stopped."
    ),
    "请先明确授权本次建筑模型预算": "Approve the model budget for this design first.",
    "建筑需求应为 1 至 4096 个字符": "Enter a design brief of 1–4,096 characters.",
    "参考资料或继续设计的配方无效，未发送": "Invalid reference or previous recipe. Nothing sent.",
    "服务未列出所选模型，已停止，不自动切换模型": (
        "Selected model not listed. Stopped without switching models."
    ),
    "当前模型未确认图片能力，已停止发送图片": "Image support unconfirmed. Image uploads stopped.",
    "账户未列出所选的推理强度": "Your account does not list this reasoning effort.",
    "已超出模型输出上限": "Model output limit exceeded.",
    "服务未确认本次模型用量，已暂停，请核对账单": (
        "Service did not confirm usage. Paused. Check your bill."
    ),
    "服务返回的模型与所选模型不符，已停止并等待核对账单": (
        "Returned model differs from your selection. Stopped. Check your bill."
    ),
    "续改结果必须引用当前草稿版本": "Revisions must refer to the current draft version.",
    "场地绑定需要已测量版本": "Measure the version before assigning a site.",
    "模型返回的配方或使用量无效，已暂停，请核对服务商账单": (
        "Invalid recipe or usage data. Paused. Check your provider’s bill."
    ),
    # References, dimensions, and geometry.
    "请选择 NBT、Sponge v3 或支持的模型": "Choose NBT, Sponge v3 or a supported 3D model.",
    "导入文件类型或大小不符合要求": "Unsupported file type or size.",
    "高精度教堂支持 120–192 格，建议使用 144 格": (
        "Detailed cathedral height must be 120–192 blocks. Try 144."
    ),
    "需复核 · 整体需对齐原点，高度至少 12 格。": (
        "Review needed. Align the design to the origin and use a height of at least 12 blocks."
    ),
    "当前草稿缺少完整参照面，仅供预览和修订。": (
        "Incomplete reference surfaces. Preview and editing only."
    ),
    "请输入 1–512 个字符的建筑名称。": "Enter a building name of 1–512 characters.",
    "尺寸必须大于零。": "Dimensions must be positive.",
    "匹配多个对象，请只指定一个建筑。": "Multiple matches. Specify one building.",
    "未确定建筑。请补充资料或输入「名称 金字塔 230.37×146.5×230.37」等宽高深。": (
        "Unknown building. Add details or enter a name, shape and dimensions, e.g. “Giza"
        " pyramid 230.37×146.5×230.37” (W × H × D)."
    ),
    "蓝图高度应为 12–384 格的整数。": "Enter a whole number from 12 to 384 for blueprint height.",
    "真实尺寸无效。": "Invalid real-world dimensions.",
    "建筑占地超过 512 格，请降低复刻高度。": "Footprint exceeds 512 blocks. Reduce replica height.",
    "比例过小，宽度和深度各需至少三格。": (
        "Scale too small. Width and depth must each be at least 3 blocks."
    ),
    "档案的标高或倾角无效。": "Invalid elevation or tilt in this record.",
    "钟塔需要表盘中心高度。": "Provide the elevation of the clock face center.",
    "蓝图超过 250000 格，请缩小复刻比例。": "Blueprint exceeds 250,000 blocks. Reduce the scale.",
    "未知的建筑构件族。": "Unknown component family.",
    "格构塔至少需要 24 格高度和三层平台。": (
        "A lattice tower requires 24 blocks of height and 3 platforms."
    ),
    "平台高度超出范围。": "Platform height out of range.",
    "格构塔截面无有效边界。": "Invalid lattice tower cross section.",
    "祈年殿至少需要 24 格高度。": "The Hall of Prayer must be at least 24 blocks tall.",
    "殿体尺寸无效。": "Invalid hall dimensions.",
    "斜塔高度至少 32 格，倾斜度上限为 10°。": (
        "The leaning tower needs at least 32 blocks of height and a tilt of at most 10°."
    ),
    "钟塔比例过小，请用至少 48 格高度。": "Use a clock tower at least 48 blocks tall.",
    "陵墓至少需要 32 格高度。": "The mausoleum must be at least 32 blocks tall.",
    "陵墓标高不符合结构。": "Invalid elevations for this mausoleum.",
    "拱廊至少需要 24 格高度。": "The arcade must be at least 24 blocks tall.",
    "双塔教堂至少需要 40 格高度。": "The twin-tower cathedral must be at least 40 blocks tall.",
    "教堂标高无效。": "Invalid cathedral elevations.",
    "帆壳屋面至少需要 32 格高度。": "Sail-shaped shells need at least 32 blocks of height.",
    "未授权的资料地址。": "Reference URL not approved.",
    "公开资料暂不可用或格式不受支持。": "Public source unavailable or format unsupported.",
    "公开资料超出时间或大小限制。": "Public reference exceeded the time or size limit.",
    "无法连接公开资料服务。": "Could not reach the reference service.",
    "参考图片校验失败，已拒绝显示。": "Reference image failed verification and was withheld.",
    "暂无经审核的参考图片。": "No approved reference image available.",
    "资料响应无效。": "Invalid reference response.",
    "公开资料服务没有返回有效记录。": "Reference service returned no valid records.",
    "请输入公开建筑名称，勿输入网址、完整对话或私人信息。": (
        "Enter a public building name only. Omit URLs, conversations and private details."
    ),
    "资料字段无效。": "Invalid reference field.",
    "巴黎，1889 年建成。采用含天线的现状外形，四座弧形桁架塔脚支撑三层平台。": (
        "Paris, completed in 1889. The present-day outline includes the antenna and four"
        " curved lattice legs supporting three platforms."
    ),
    "埃及吉萨，约公元前 26 世纪。按完工时期的石灰岩外壳复原，照片为现存遗迹。": (
        "Giza, Egypt, c. 26th century BCE. The model restores the original limestone "
        "casing. The photo shows the surviving structure."
    ),
    "埃及吉萨，胡夫之后的卡夫拉王陵。按历史原貌复原外壳。": (
        "Giza, Egypt. The tomb of Khafre, who ruled after Khufu, with its original casing restored."
    ),
    "北京天坛祈谷坛与祈年殿现状。含三层坛，综合估高 38.9 米，檐口及彩画简化。": (
        "Beijing’s Temple of Heaven, present day. Estimated height including the "
        "three-tiered altar is 38.9 m. Eaves and painted decoration are simplified."
    ),
    "意大利比萨，1173 年始建的八层钟塔。按地表塔径计宽，倾斜后总占地更宽。": (
        "Pisa, Italy. Work on the eight-story bell tower began in 1173. Width is "
        "measured at ground level. The lean increases the total footprint."
    ),
    "伦敦议会大厦。大本钟指塔内的大钟，本方案复原塔体外观和四面钟盘。": (
        "Houses of Parliament, London. Big Ben is the bell inside. The model recreates "
        "the tower exterior and four clock faces."
    ),
    "印度阿格拉。复原大理石主陵、方台与四座角塔，不含河岸、清真寺和花园。": (
        "Agra, India. Includes the marble mausoleum, square platform and four minarets. "
        "The riverbank, mosque and gardens are omitted."
    ),
    "意大利罗马。按四层完整外墙的历史形制复原，参考图为残存遗迹。": (
        "Rome, Italy. The model restores the complete four-story exterior. The reference"
        " photo shows the surviving ruins."
    ),
    "巴黎哥特式教堂。按 2019 年火灾前的历史外观复原中央尖顶、西立面双塔及飞扶壁。": (
        "Gothic cathedral in Paris. The model recreates the central spire, twin west "
        "towers and flying buttresses as they appeared before the 2019 fire."
    ),
    "澳大利亚悉尼，1973 年启用。以海平面为底，近似重建三组帆状屋顶和基座。": (
        "Sydney, Australia, opened in 1973. The model approximates three groups of "
        "sail-shaped roofs and their podium, measured from sea level."
    ),
    # Review criteria and constraints.
    "建筑轮廓": "Silhouette",
    "比较远景正面、侧面和顶部轮廓": "Compare distant front, side and overhead silhouettes.",
    "入口体验": "Entrance",
    "从玩家视线检查入口识别和接近路径": (
        "Check entrance visibility and access from the player’s viewpoint."
    ),
    "地形融合": "Terrain fit",
    "检查坡面、岸线及地基接触": "Check slopes, shorelines and foundation contact.",
    "结构连接": "Structural joints",
    "追踪檐口、梁、柱和墙的连接": "Trace the joints between eaves, beams, columns and walls.",
    "空间动线": "Circulation",
    "检查楼梯净空、落脚点及房间通路": "Check stair clearance, landings and routes between rooms.",
    "室内功能": "Interior function",
    "逐层确认用途、家具和活动空间": "Check the use, furniture and open space on each floor.",
    "材料控制": "Materials",
    "核对主材、边界、重复图案及点缀": "Check main materials, edges, patterns and accents.",
    "夜景构图": "Night view",
    "核对灯具遮挡、导向和实测暗点": "Check blocked lights, wayfinding and measured dark spots.",
    "八项均需 0–3 分，最多可复审一次": (
        "Score all eight criteria from 0 to 3. One reassessment allowed."
    ),
    "三门可达，仍需对照实景。": (
        "All three entrances are accessible. Compare with the real building."
    ),
    "尺寸比例": "Proportions",
    "每层非空": "Nonempty layers",
    "镜像对称": "Mirror symmetry",
    "面连通": "Face connectivity",
    "三门通向交叉厅": "Routes from three portals to the crossing",
    "唱诗席与后回廊通行": "Choir and rear ambulatory access",
    "独立参考": "Independent reference",
    "闭合底边": "Closed base perimeter",
    "中央尖顶": "Central apex",
    "正侧面三角轮廓": "Triangular front and side profiles",
    "格构分辨率": "Lattice resolution",
    "四方基脚": "Four footings",
    "贯通拱洞": "Open arches",
    "拱顶横梁": "Crossbeam over the arch",
    "三层平台": "Three platforms",
    "塔颈收分": "Tower taper",
    "白石圆坛": "Circular white stone altar",
    "朱红柱廊": "Vermilion colonnade",
    "三重蓝檐": "Three tiers of blue eaves",
    "金色宝顶": "Gold finial",
    "八层分隔": "Eight stories",
    "塔轴倾斜": "Tower tilt",
    "四面表盘": "Four clock faces",
    "尖顶": "Spire",
    "四角塔": "Four corner minarets",
    "四面拱门": "Arched portals on four sides",
    "葱形穹顶": "Onion dome",
    "鎏金尖顶": "Gilded finial",
    "椭圆轮廓": "Elliptical outline",
    "三层拱廊": "Three arcade levels",
    "顶层窗洞": "Upper-level windows",
    "露天场心": "Open arena",
    "西面双塔": "Twin west towers",
    "中轴尖顶": "Central spire",
    "西玫瑰窗": "West rose window",
    "三座入口": "Three entrances",
    "三组壳顶": "Three groups of roof shells",
    "主厅帆形轮廓": "Sail-shaped main hall profiles",
    "玻璃幕墙": "Glass curtain wall",
    # Cathedral component labels from the built-in layout.
    "五廊地面": "Nave and aisle floors",
    "中殿与双侧廊": "Nave and double aisles",
    "柱列与六分肋架": "Piers and sexpartite vault ribs",
    "侧墙飞扶壁": "Side flying buttresses",
    "后殿与双回廊": "Apse and double ambulatory",
    "放射式飞扶壁": "Radial flying buttresses",
    "横厅山墙与花窗": "Transept gables and tracery",
    "交叉屋面": "Crossing roof",
    "八角尖塔": "Octagonal spire",
    "双塔与钟楼开口": "Twin towers and belfry openings",
    "三座门廊": "Three portals",
    "王廊与栏杆": "Gallery of Kings and balustrade",
    "西玫瑰窗与侧窗": "West rose and side windows",
    "镂空上廊": "Openwork upper gallery",
    "缺少哥特教堂的测量标高": "Missing measured cathedral elevations.",
    "细部重建需要 120–192 格高度，建议 144 格": (
        "Detailed reconstruction requires a height of 120–192 blocks. Try 144."
    ),
    "测量值必须是有限正数": "Measurements must be finite, positive numbers.",
    "交叉口、开间、屋顶或回廊约束不相容": (
        "Incompatible crossing, bay, roof or ambulatory constraints."
    ),
    "无效构件选择": "Invalid component selection.",
    "构件索引无效": "Invalid component index.",
    # Local imports and design options.
    "蓝图无可对齐的非空气体素。": "No non-air voxels to align.",
    "参考模型旋转次数须为顺时针 0 至 3 个直角。": (
        "Rotate the reference 0–3 quarter turns clockwise."
    ),
    "对比需要候选蓝图与参考蓝图。": "Provide a candidate blueprint and a reference blueprint.",
    "蓝图版本相同，仅供自检。": "Identical versions. Self-check only.",
    "对齐后占用体积相同，需核实参考来源独立性。": (
        "Identical occupancy after alignment. Verify the reference is independent."
    ),
    "须另核参考资料的来源和独立性。": (
        "Verify the source and independence of the reference separately."
    ),
    "模型格式有误或超出支持范围": "Invalid or unsupported model format.",
    "仅支持凸四边形": "Quadrilaterals must be convex.",
    "材质名需是建筑调色板的方块名": "Use block names from the Architect palette as materials.",
    "OBJ 仅支持三角面与凸四边面": "OBJ supports triangles and convex quadrilaterals only.",
    "不支持 STL 附加属性": "Additional STL attributes are not supported.",
    "不支持半透明材质": "Translucent materials are not supported.",
    "拒绝外部引用、扩展、附加数据或重复键": (
        "External references, extensions, extra data or duplicate keys rejected."
    ),
    "只读取内嵌的二进制缓冲区": "Only embedded binary buffers are supported.",
    "仅支持无外链、无纹理的静态 glTF 2.0": (
        "Use static glTF 2.0 without external links or textures."
    ),
    "网格细节超出计算预算，请缩小或简化模型": (
        "Mesh exceeds the compute budget. Reduce or simplify the model."
    ),
    "模型超过 250000 格": "Model exceeds 250,000 blocks.",
    "实心计算范围过大，请缩小比例或选择表面": (
        "Model too large to fill. Reduce the scale or use surface mode."
    ),
    "实心模型超过 250000 格": "Filled model exceeds 250,000 blocks.",
    "三维模型需小于等于 8 MiB": "3D models must be 8 MiB or smaller.",
    "请选择 OBJ、STL、PLY、GLTF 或 GLB": "Choose OBJ, STL, PLY, GLTF or GLB.",
    "向上轴应为 Y 或 Z": "Use Y or Z as the up axis.",
    "模型超过 60000 个三角面": "Model exceeds 60,000 triangles.",
    "模型没有有效三角面": "No valid triangles found.",
    "模型无有效高度，请检查向上轴": "Invalid model height. Check the up axis.",
    "实心模式要求网格封闭且无非流形边": (
        "Solid mode requires a closed mesh without non-manifold edges."
    ),
    "蓝图文件超过 24 MiB": "Blueprint file exceeds 24 MiB.",
    "压缩数据超限或损坏": "Compressed data too large or damaged.",
    "NBT 长度无效": "Invalid NBT length.",
    "NBT 复杂度超限": "NBT complexity limit exceeded.",
    "重复或过多 NBT 字段": "Duplicate or excessive NBT fields.",
    "NBT 列表长度越界": "NBT list length out of range.",
    "非法 NBT 标签": "Invalid NBT tag.",
    "非法 VarInt": "Invalid VarInt.",
    "方块数量与尺寸不符": "Block count does not match the dimensions.",
    "需要 Java NBT Compound": "Expected a Java NBT compound.",
    "NBT 含尾随数据": "Unexpected trailing NBT data.",
    "仅支持无实体的 Java 1.21.8 与 26.1 结构": (
        "Use a Java 1.21.8 or 26.1 structure without entities."
    ),
    "仅支持无方块实体的 Sponge v3": "Use a Sponge v3 schematic without block entities.",
    "调色板索引冲突": "Conflicting palette indices.",
    "蓝图含过多显式格子": "Too many explicitly specified blocks in the blueprint.",
    "重复坐标、方块实体或索引错误": "Duplicate coordinates, block entities or invalid indices.",
    "无法解析此结构文件": "Cannot parse this structure file.",
    "非法方块状态": "Invalid block state.",
    "方块属性不符合 26.1 注册表": "Block properties do not match the 26.1 registry.",
    "尺寸越界，单边限 512，包围盒最多 1200 万格": (
        "Limit each side to 512 blocks and the bounding box to 12 million blocks."
    ),
    "蓝图需包含 1 至 250000 格和有效名称": "Use a valid name and 1–250,000 blocks.",
    "蓝图坐标越界": "Blueprint coordinates out of range.",
    "蓝图没有实体方块": "Blueprint contains no solid blocks.",
    "蓝图数据版本不符": "Incompatible blueprint data version.",
    "蓝图分块损坏": "Damaged blueprint section.",
    "此方块朝向需要额外转换": "This block orientation requires further conversion.",
    "拒绝外部材质、脚本或未知 OBJ 指令": (
        "External materials, scripts or unknown OBJ commands rejected."
    ),
    "STL 结构不完整": "Incomplete STL structure.",
    "模型结构损坏或不兼容": "Damaged or incompatible model structure.",
    "GeoJSON 限 1 MiB。": "GeoJSON file limit is 1 MiB.",
    "GeoJSON 无效、嵌套过深或有重复字段。": (
        "Invalid GeoJSON, excessive nesting or duplicate fields."
    ),
    "请使用 WGS84 经纬度坐标。": "Use WGS84 longitude and latitude coordinates.",
    "每次只导入一座建筑的轮廓。": "Import one building footprint at a time.",
    "需要带资料来源的 GeoJSON Feature。": "Provide a GeoJSON Feature with a source.",
    "仅支持带 properties 的 Polygon。": "Only Polygon features with properties are supported.",
    "请在 source 中注明公开来源或自有测绘的作者。": (
        "In source, identify the public source or the author of your survey."
    ),
    "请提供已核实的 license，如 CC0-1.0、ODbL-1.0 或 user-owned。": (
        "Provide a verified license, e.g. CC0-1.0, ODbL-1.0 or user-owned."
    ),
    "地理轮廓必须首尾闭合。": "Footprint rings must be closed.",
    "缺少 height 或 building:levels。": "Provide height or building:levels.",
    "GeoJSON 拉伸高度限 4 至 384 格。": "GeoJSON extrusion height must be 4–384 blocks.",
    "离线设计可指定日式别墅、现代博物馆或哥特教堂，也可输入 JSON 配方": (
        "Offline, try Japanese villa, modern museum or Gothic church, or enter a JSON recipe."
    ),
    "建议大厅尺寸为宽 13–96、高 5–32、深 11–96": (
        "Use a hall 13–96 blocks wide, 5–32 tall and 11–96 deep."
    ),
    "建筑配方不符合声明式规范": "The design recipe does not meet the declarative schema.",
    "构件超出局部组或蓝图范围": "Component extends beyond its group or the blueprint.",
    "修订参数无效": "Invalid revision settings.",
    "修订需要唯一的已有构件 ID": "Provide the unique ID of an existing component.",
    "构件或视角无效": "Invalid component or view.",
    "此方案没有该构件": "This design has no such component.",
    "构件所在区域没有可见方块": "No visible blocks in the component area.",
    "请选择有效构件和不同的可用材料": (
        "Select a valid component and a different available material."
    ),
    "此构件不含该材料": "The component does not contain that material.",
    "没有可确认的候选": "No candidates could be confirmed.",
    "手工尺寸，缺少独立来源。": "Manual dimensions. No independent source.",
    "需人工对照参考图。": "Compare with the reference image manually.",
    "请尝试自动朝向或移到开阔地": "Try automatic orientation or move to open ground",
    "请移到开阔地，避开建筑和实体": "Move to open ground away from structures and entities",
    "入口前方缺少连续落脚点，请调整朝向或移到开阔地": (
        "No continuous approach to the entrance. Rotate the building or move to open ground"
    ),
    "相邻地面高差超过 6 格，请寻找更平缓的区域": (
        "Adjacent ground levels differ by over 6 blocks. Find flatter ground"
    ),
    "承重面下方空洞过多，请移到坚实地面": (
        "Too many cavities under the supports. Move to solid ground"
    ),
    "扩大半径或调整尺度": "Increase the radius or adjust the scale",
    "手动调整建筑尺度": "Adjust the building scale manually",
}

# The backend uses fixed Chinese strings for durable events and typed parameters.
# Match the complete event, preserving numeric formatting and identifiers verbatim.
_TEMPLATES = (
    (r"已编译草稿，共 ([\d,]+) 格", "Draft compiled · {} blocks"),
    (r"已生成蓝图，共 ([\d,]+) 格", "Blueprint ready · {} blocks"),
    (r"勘测已完成，读取 ([\d,]+) 列地形", "Survey complete · {} terrain columns read"),
    (r"与上版相比改变了 ([\d,]+) 格。", "Blocks changed since the previous version · {}"),
    (r"有 ([\d,]+) 格与目标不同", "Blocks differing from target · {}"),
    (r"当前仅支持预览这些材料 (.+)", "Preview-only materials · {}"),
    (r"受保护位置或方块实体 (.+)", "Protected position or block entity at {}."),
    (r"现场冲突 (.+)，已停止", "Site conflict at {}. Stopped."),
    (r"已放置方块被外部移除 (.+)", "A placed block was removed externally at {}."),
    (r"已完成区域发生变化 (.+)", "The completed area changed at {}."),
    (r"Fabric 拒绝请求 \((.+)\)", "Fabric rejected the request ({})."),
    (r"26\.1 注册表中找不到方块 (.+)", "Unknown block in the 26.1 registry · {}"),
    (r"Codex 安全设置未生效（(.+)）", "Codex safety setting not applied ({})."),
    (r"Codex 请求失败（(.+)）", "Codex request failed ({})."),
    (r"Codex 超时（(.+)）", "Codex timed out ({})."),
    (r"无法识别 Codex 响应（(.+)）", "Unknown Codex response ({})."),
    (
        r"编译、检查和交付至少需要 (\d+) 次工具，请调整上限",
        "Allow at least {} tool calls for compilation, review and submission.",
    ),
    (r"模型列表请求失败 \(HTTP (\d+)\)", "Model list request failed (HTTP {})."),
    (r"建筑模型请求失败 \(HTTP (\d+)\)", "Design model request failed (HTTP {})."),
    (r"已保存 (.+)", "Saved {}"),
    (r"建筑配方不符合声明式规范 \((parts\[\d+\](?:\.\w+)?)\)", "Invalid recipe at {}."),
    (
        r"蓝图共 (\d+) 个面连通部分，(\d+) 格未连接最低实体层。门 (\d+) 扇，"
        r"梯块 (\d+) 格，玻璃 (\d+) 格，常用灯具 (\d+) 格，待复核 (\d+) 处。",
        "{} face-connected groups, {} blocks disconnected from the lowest solid layer. "
        "Doors {} · Stairs {} · Glass {} · Lights {} · Review items {}.",
    ),
)


def _site(text: str) -> str:
    match = re.fullmatch(
        r"占地超出 (\d+ × \d+) 格勘测范围，请(扩大半径或调整尺度|手动调整建筑尺度)后重新勘测",
        text,
    )
    if match:
        span, hint = match.groups()
        return f"Footprint exceeds the {span} survey area. {_MESSAGES[hint]} and survey again."

    prefix = "未找到合适场地。"
    suffix = "后重新勘测"
    if not (text.startswith(prefix) and text.endswith(suffix)):
        return text
    detail = text[len(prefix) : -len(suffix)]
    if match := re.fullmatch(
        r"缺少可容纳 (\d+ × \d+) 格轮廓的连续空地。区域内未知 ([\d,]+) 列、"
        r"保护 ([\d,]+) 列、水域 ([\d,]+) 列、树木 ([\d,]+) 列。"
        r"(请尝试自动朝向或移到开阔地|请移到开阔地，避开建筑和实体)",
        detail,
    ):
        size, unknown, protected, water, trees, hint = match.groups()
        reason = (
            f"No clear {size} footprint. Columns · unknown {unknown}, protected {protected}, "
            f"water {water}, trees {trees}. {_MESSAGES[hint]}"
        )
    elif match := re.fullmatch(r"占地高差超过 (\d+) 格，请换到缓坡(或调整高差上限)?", detail):
        reason = f"Elevation range exceeds {match[1]} blocks. Move to gentler terrain"
        if match[2]:
            reason += " or adjust the limit"
    elif match := re.fullmatch(r"建筑高 (\d+) 格，超出世界上限，请移到低处或手动减小比例", detail):
        reason = (
            f"At {match[1]} blocks tall, the design exceeds the world height limit. "
            "Move to lower ground or reduce the scale"
        )
    elif detail.endswith("，请换到更平缓的区域或手动减小比例"):
        base = detail.removesuffix("，请换到更平缓的区域或手动减小比例")
        reason = _MESSAGES.get(base, base) + " Move to flatter ground or reduce the scale"
    else:
        reason = _MESSAGES.get(detail, detail)
    return f"No suitable site. {reason}, then survey again."


def _review(text: str) -> str:
    if match := re.fullmatch(r"通过 (\d+) 项几何检查。", text):
        return f"Passed {match[1]} geometry checks."
    for ending in ("需人工对照参考图。", "手工尺寸，缺少独立来源。"):
        if text.endswith(" " + ending):
            raw = text.removesuffix(" " + ending)
            if raw.startswith("未通过："):
                failed = raw.removeprefix("未通过：").split("、")
                summary = "Failed checks · " + ", ".join(_MESSAGES.get(k, k) for k in failed)
            elif match := re.fullmatch(r"通过 (\d+) 项几何检查。", raw):
                summary = f"Passed {match[1]} geometry checks."
            else:
                return text
            return summary + " " + _MESSAGES[ending]
    if match := re.fullmatch(r"参照探针 (\d+/\d+) · (.+)", text):
        count, result = match.groups()
        if result.startswith("需复核 "):
            keys = result.removeprefix("需复核 ").split("、")
            result = "Review needed · " + ", ".join(_MESSAGES.get(k, k) for k in keys)
        return f"Reference checks {count} · {_MESSAGES.get(result, result)}"
    return text


def _comparison(text: str) -> str:
    match = re.fullmatch(
        r"参考顺时针旋转 (\d+)°，等比缩放 ([\d.e+-]+) 倍。"
        r"体素 IoU ([\d.]+%)，覆盖参考体积 ([\d.]+%)。"
        r"正、侧、顶轮廓 IoU 分别为 ([\d.]+%)、([\d.]+%)、([\d.]+%)。"
        r"宽高比误差 ([\d.]+%)，深高比误差 ([\d.]+%)。"
        r"边界体素中心采样 (\d+ / \d+) 点，双向 Chamfer ([\d.]+) 候选格。"
        r"分辨率和采样会影响距离。(.+)",
        text,
    )
    if not match:
        return text
    *metrics, caveat = match.groups()
    return (
        "Reference rotated {}° clockwise and scaled uniformly by {}×. "
        "Voxel IoU {}. Reference volume covered {}. "
        "Silhouette IoU · front {}, side {}, top {}. "
        "Aspect ratio errors · width/height {}, depth/height {}. "
        "Boundary voxel centers sampled {}. Bidirectional Chamfer distance {} "
        "in candidate blocks. Resolution and sampling affect the distance. "
    ).format(*metrics) + _MESSAGES.get(caveat, caveat)


def _translate(text: str) -> str:
    if text in _MESSAGES:
        return _MESSAGES[text]
    if text.startswith("参考顺时针旋转 "):
        return _comparison(text)
    if text.startswith(("占地超出 ", "未找到合适场地。")):
        return _site(text)
    if text.startswith(("参照探针 ", "未通过：", "通过 ")):
        return _review(text)
    if match := re.fullmatch(r"(已核对|找到) (\d+) 个候选场地，尚未授权", text):
        verb = "Checked" if match[1] == "已核对" else "Found"
        sites = "site" if match[2] == "1" else "sites"
        return f"{verb} {match[2]} candidate {sites}. Build not approved."
    if match := re.fullmatch(r"已核对(.+)的本地资料", text):
        return f"Checked local references for {landmark(match[1])}."
    if match := re.fullmatch(
        r"手工尺寸 · (金字塔|方塔|圆塔|穹顶)体量推演，尚无独立来源核实。", text
    ):
        shape = next(key for key, value in _SHAPES.items() if value == match[1])
        return f"Manual dimensions · Approximate {shape} form. No independent verification."
    for pattern, template in _TEMPLATES:
        if match := re.fullmatch(pattern, text):
            return template.format(*match.groups())
    return text


def error_summary(error: Exception) -> str:
    """Keep machine details in diagnostics. Return canonical text for language changes."""
    text = str(error)
    if isinstance(error, OSError) and (error.errno is not None or error.filename):
        return "无法读写本地文件，请检查文件位置和访问权限。"
    if text.startswith("Codex 超时（"):
        return "Codex 响应超时，请检查连接。"
    if text.startswith(("Codex 请求失败（", "无法识别 Codex 响应（", "Codex 返回了无法处理的协议")):
        return "Codex 请求未完成，请检查连接和程序版本。"
    if text.startswith("Codex 安全设置未生效（"):
        return "Codex 安全设置未生效，已停止本次操作。"
    if text in {"服务返回了无效 JSON", "需要 JSON 对象"}:
        return "无法读取模型服务的响应，请检查服务地址和模型配置。"
    if match := re.match(r"Fabric 拒绝请求 \(([a-z_]+)\)", text):
        return {
            "permission_denied": "当前世界没有施工权限，请检查服务端权限后重新勘测",
            "block_changed": "目标方块已变化，请重新检查场地。",
            "protected_block": "目标区域包含受保护的方块，请更换场地。",
            "unknown_block": "区块未知、未加载或读数不完整",
        }.get(match[1], "游戏拒绝了本次操作，请检查世界状态和诊断记录。")
    return text


def message(text: str) -> str:
    """Localize a single system message. Keep unknown errors intact for diagnostics."""
    if not is_english() or not text:
        return text
    if "\nWikidata CC0 · 候选尺寸未核实\n" in text:
        problem, records = text.split("\nWikidata CC0 · 候选尺寸未核实\n", 1)
        if problem in _MESSAGES:
            return (
                _MESSAGES[problem]
                + "\nWikidata CC0 · Candidate dimensions unverified\n"
                + _MESSAGES.get(records, records)
            )
    for suffix, translated in (
        ("。已保留原高度预览。", "Preview kept at the requested height."),
        (
            "。请重新勘测，或关闭自动勘测后设计。",
            "Survey again or turn off automatic surveys to design.",
        ),
    ):
        if text.endswith(suffix):
            return _translate(text.removesuffix(suffix)) + " " + translated
    return _translate(text)
