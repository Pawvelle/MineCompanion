# 建筑模型与单次任务预算

## 模型设置

建筑工作台独立使用 `companion/architect/model.py`。地标参数化重建、场地计算、逐格验收和施工都可在不调用模型时运行。现有生存模式的模型和环境变量不参与建筑授权。

1. 在建筑工作台打开模型设置。默认服务为 [DeepSeek](https://api-docs.deepseek.com/)，地址为 `https://api.deepseek.com`，协议为 Responses，模型 ID 为 `deepseek-flash`，推理强度为 `none`。复杂设计可主动选择 `deepseek-v4-pro`。不会自动升级或切换模型。
2. 填写本服务的专用密钥。桌面用 `desktop/secrets.py` 的系统凭据库或进程内回退，按建筑用途、供应商与规范化地址分开。密钥只通过明确参数传入，配置对象和档案不持有它。修改服务地址后应重新检查目标与凭据。
3. 「检测模型」仅请求 [GET /models](https://api-docs.deepseek.com/api/list-models/)。结果显示账户列出的 ID、图片输入信息与推理等级。元数据和文档提示不能证明结构化输出或推理调用一定成功。每次生成前复查所选 ID，服务未列出时停止。
4. 单次预算默认为 0，禁止生成。设置正数美元预算后，在自由设计中选择在线模型并确认本次目标、发送内容和费用。模拟模式禁用在线生成。模型批准与施工批准分别进行。
5. 其他 OpenAI 或兼容服务可填写自定义地址、ID 和输入输出单价。必须支持所选协议和模型列表。远程地址要求 HTTPS，仅本机允许明文 HTTP。调用不使用系统代理，不跟随重定向。请只向可信服务提交有权使用的内容。Claude、Gemini 等既有生存模式适配器未接入此建筑配方协议。

## 协议和边界

- [Responses API](https://api-docs.deepseek.com/guides/responses_api/) 采用无状态多轮输入。使用 [text.format JSON Schema](https://api-docs.deepseek.com/api/create-response/) 指定与 `design.Recipe` 一致的结构，按调用 ID 回送函数与结果。没有依赖服务端历史、文件、搜索或后台任务。
- [Chat Completions](https://api-docs.deepseek.com/guides/tool_calls/) 使用 JSON Object 模式和函数声明。DeepSeek 依照[推理模式文档](https://api-docs.deepseek.com/guides/thinking_mode/)显式启停推理，启用时可选 low、high、max。工具轮次将服务所需的 `reasoning_content` 原样交回同一服务，只保留在当前内存请求链。档案、统计和错误消息不含该字段。
- 工具只有 `palette` 与 `measure`。前者返回允许材料与近似颜色。后者在本机编译声明式草稿，只反馈边界、材料和数量。模型不能请求文件路径、外部网址、脚本执行、游戏操作或授权。返回的最终对象须经严格参数和材料验证及本地编译。
- [图片输入](https://api-docs.deepseek.com/guides/vision/) 仅允许主动提供的单张 PNG、JPEG、GIF 或 WebP，检查格式签名及 4 MiB 字节上限。底层接口发送传入数据的 Base64。桌面仅接收 JPEG 和 PNG，缩小后将像素绘到新画布，再编码为 JPEG，移除原始文本元数据。请勿提交含敏感内容的画面。使用低细节选项，不提供远程图片链接。官方 Flash 支持图片，Pro 不支持，其他服务需明确声明。未确认图片支持时停止发送，可继续使用离线预览。
- 每次生成最多 4096 字符需求，默认最多 4 次推理请求，每次最多 4096 输出 Token，单请求超时 60 秒。每轮至多 4 次本地工具调用，任务累计至多 6 次。模型响应限 1 MiB，拒绝压缩响应、重复 JSON 键、重复调用 ID、未注册工具和超界配方。取消通过 asyncio 传播。请求已到达服务时，中断本地等待不能保证取消服务商计费。
- 进程内请求间隔至少 250 毫秒。HTTP 429、502、503、504 在预算和次数允许时最多重试一次，保留上次未确认的费用预留。超时、连接失败、模型不匹配、缺失用量与错误输出均停止。重新生成是一项新的付费授权。

## 费用估算

2026-12-13 核对了[模型与价格](https://api-docs.deepseek.com/quick_start/pricing/)。默认按峰值美元单价估算，实际扣款可能随时段、变价、缓存和服务端处理变化。

| 模型 | 输入未命中 / 百万 Token | 输入命中 / 百万 Token | 输出 / 百万 Token |
|---|---:|---:|---:|
| deepseek-flash | 0.30 | 0.006 | 1.20 |
| deepseek-v4-pro | 1.32 | 0.044 | 3.96 |

两项单价留空或为零时，官方地址与上述模型使用内置表。自定义模型或第三方地址须同时填写正数输入和输出单价。手动填写两项会覆盖内置表，并按输入全价计入缓存命中。请按对应服务的最高适用单价填写。

每次发送前以序列化请求的 UTF-8 字节量加 2048 余量近似输入，图片替换为 1024 Token 预留，再计入输出上限。预算不足即暂停。成功返回后按服务报告用量结算估值。此方法是本地预算控制，无法替代供应商端硬性费用限额。特别是第三方模型的图片计数和附加费用可能不同。

`generate` 返回配方和统计字典，含请求次数、重试、工具次数、输入、输出、缓存、总 Token、估算美元费用及未确认费用预留。模型列表请求不计为推理。部分失败通过 `DesignError.stats` 保留已知统计，未确认费用不能当作零。没有获得正式密钥和明确预算时只用 Mock 数据。

## 验证范围

运行 `python -m pytest -q tests/test_architect_model.py tests/test_models.py tests/test_providers_v3.py`。Architect 测试只通过 `httpx.MockTransport` 使用合成响应，覆盖模型元数据、两种协议的工具回传、图片格式、超时、限流、费用估计、预算耗尽、无效或越权数据和取消。旧模型回归使用本机回环或替身。没有发出真实 DeepSeek 推理、账户或模型列表请求，没有实付模型费用，未验证实际服务返回质量、账单或账户可用性。
