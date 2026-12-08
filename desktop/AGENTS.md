# 桌面模块

从已有 Controller 和 MockController 开发 PySide6 界面。读取根规则和 `contracts/frontend-api.md`，保持 Mock 标记。Qt 主线程只画界面和消费完成的 Future，经已有 worker 调用后端。负责人维护 `worker.py` 和依赖。

仅修改获准的 `desktop/` 界面、资源及对应前端测试。Agent、模型、调度器、GameClient、Controller 公共接口和 Bridge 由负责人维护。缺接口时报告方法、输入输出和用途。
