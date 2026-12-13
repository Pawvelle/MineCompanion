"""Async application boundary shared by the CLI and the desktop worker."""

import asyncio
import sys
from collections import deque
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal

from .agent import Agent
from .bridge_resources import installed_dir
from .client import GameClient, GameError, HTTPGameClient
from .config import ROOT, Settings
from .events import EventJournal
from .memory import Memory
from .models import ModelClient, ModelError
from .paths import frozen
from .processes import bridge, model_provider
from .providers import resolve_provider_api_key
from .reflections import Journey
from .scheduler import TaskScheduler
from .schemas import SkillResult, State
from .skills.catalog import create_registry
from .survival import SurvivalConfig, SurvivalMonitor


@dataclass(frozen=True)
class ControllerStatus:
    lifecycle: Literal["idle", "starting", "running", "stopping", "error"] = "idle"
    model: Literal["idle", "loading", "configured", "ready", "error"] = "idle"
    auth: Literal["idle", "connecting", "device_login", "connected"] = "idle"
    simulated: bool = False
    game: State | None = None
    error: str | None = None


@dataclass(frozen=True)
class LogEntry:
    time: str
    kind: Literal["system", "chat", "error"]
    text: str
    player: str | None = None


async def wait_game(game: HTTPGameClient, timeout: float) -> None:
    last_error = None
    try:
        async with asyncio.timeout(timeout):
            while True:
                health = await game.request("GET", "/health")
                if health["connected"]:
                    return
                last_error = health.get("error")
                await asyncio.sleep(0.5)
    except TimeoutError as exc:
        suffix = f"（{last_error}）" if last_error else ""
        raise ValueError(f"等待 Minecraft 登录或生成超时{suffix}，请核对 LAN 配置及认证") from exc


class ObservedModel:
    """Report API readiness only after a successful, actual inference request."""

    def __init__(self, model: ModelClient, controller: "ApplicationController"):
        self.model = model
        self.controller = controller

    @property
    def last_usage(self):
        return getattr(self.model, "last_usage", None)

    async def decide(self, messages, *, tools=()):
        try:
            result = await self.model.decide(messages, tools=tools)
        except ModelError as exc:
            self.controller.update(model="error")
            self.controller.record("error", str(exc))
            raise
        self.controller.update(model="ready")
        return result


class ApplicationController:
    def __init__(self, *, simulated: bool = False):
        self.status = ControllerStatus(simulated=simulated)
        self.device_prompt: Callable[[str], None] | None = None
        self.logs: deque[LogEntry] = deque(maxlen=200)
        self.registry = create_registry()
        self.scheduler: TaskScheduler | None = None
        self.runner: asyncio.Task | None = None
        self.ready = asyncio.Event()
        self._ready_timeout = 1.0
        self._secret = ""
        self.events = EventJournal(self._redact)
        self.agent: Agent | None = None
        self.native_chat = True
        self._client_max_steps = 28
        self._client_eat_threshold = 12.0

    def update(self, **values) -> None:
        previous = self.status
        self.status = replace(previous, **values)
        before = self._client_status(previous)
        after = self._client_status(self.status)
        for kind, fields in (
            ("agent.status", ("lifecycle", "model", "auth", "connected", "position", "dimension")),
            ("agent.health", ("health", "food")),
            ("agent.inventory", ("inventory", "inventory_slots")),
            ("agent.equipment", ("equipment",)),
        ):
            if any(before[key] != after[key] for key in fields):
                self.events.publish(kind, {key: after[key] for key in fields})

    def record(
        self, kind: Literal["system", "chat", "error"], text: str, player: str | None = None
    ) -> None:
        self.logs.append(
            LogEntry(
                datetime.now().astimezone().isoformat(), kind, self._redact(text)[:600], player
            )
        )

    def _redact(self, text: str) -> str:
        return text.replace(self._secret, "[已隐藏]") if self._secret else text

    @asynccontextmanager
    async def architect_session(self, game: GameClient) -> AsyncIterator[TaskScheduler]:
        """Lend the controller's single scheduler slot to a local build transaction."""
        if self.status.simulated or self.scheduler or (self.runner and not self.runner.done()):
            raise GameError("施工需要真实单人世界，请先停止生存伙伴。")
        self.scheduler = TaskScheduler(game)
        try:
            yield self.scheduler
        finally:
            try:
                await self.scheduler.close()
            finally:
                self.scheduler = None

    async def start(self, config: Settings, *, connect_timeout: float = 180) -> None:
        if self.scheduler and not self.agent:
            raise ValueError("建筑任务正在占用游戏连接。")
        if self.runner and not self.runner.done():
            raise ValueError("Agent 已在启动或运行。")
        if config.game.port is None or not config.game.owner_username:
            raise ValueError("请配置端口和授权玩家。")
        if config.game.bot_username.casefold() == config.game.owner_username.casefold():
            raise ValueError("机器人与授权玩家必须使用独立身份。")
        self._secret = resolve_provider_api_key(config.provider, config.model)
        self._client_max_steps = config.agent.max_steps
        self._client_eat_threshold = config.agent.eat_threshold
        self.native_chat = config.agent.native_chat
        # Allow for model load, Node startup, the LAN connection and cleanup.
        self._ready_timeout = connect_timeout + 180
        self.ready.clear()
        self.update(lifecycle="starting", model="loading", auth="idle", game=None, error=None)
        self.runner = asyncio.create_task(self._run(config.model_copy(deep=True), connect_timeout))

    async def wait_until_ready(self) -> ControllerStatus:
        await asyncio.wait_for(self.ready.wait(), self._ready_timeout)
        return self.get_status()

    async def wait(self) -> ControllerStatus:
        if self.runner:
            await asyncio.shield(self.runner)
        return self.get_status()

    async def stop_agent(self) -> None:
        if self.runner and not self.runner.done():
            self.update(lifecycle="stopping")
            if not self.runner.cancelling():
                self.runner.cancel()
            _, pending = await asyncio.wait({self.runner}, timeout=30)
            if pending:
                raise TimeoutError("后端仍在清理资源，请检查运行日志。")
        self.update(lifecycle="idle", model="idle", auth="idle", game=None, error=None)
        self.ready.set()

    async def cancel_task(self) -> SkillResult:
        if not self.scheduler:
            return SkillResult(status="failed", message="Agent 尚未运行。")
        try:
            result = await (self.agent.pause_task() if self.agent else self.scheduler.stop())
        except GameError:
            result = SkillResult(status="failed", message="游戏未确认取消。")
        self.record("system", result.message)
        return result

    @staticmethod
    def _client_status(status: ControllerStatus) -> dict:
        game = status.game
        return {
            "lifecycle": status.lifecycle,
            "model": status.model,
            "auth": status.auth,
            "simulated": status.simulated,
            "connected": game.connected if game else False,
            "position": game.position if game else None,
            "dimension": game.dimension if game else None,
            "health": game.health if game else None,
            "food": game.food if game else None,
            "inventory": game.inventory if game else [],
            "inventory_slots": game.inventory_slots if game else [],
            "equipment": game.equipment if game else {},
        }

    def client_snapshot(self) -> dict:
        agent = self.agent
        task = None
        if agent is not None and agent.active_plan is not None and agent.active_plan.event_started:
            plan = agent.active_plan
            task = {
                "id": plan.goal_id,
                "status": plan.phase,
                "steps": len(plan.steps),
                "goal": plan.goal,
                "skill": plan.active_skill_name,
            }
        elif agent is not None and agent.paused_task is not None:
            plan = agent.paused_task.plan
            task = {"id": plan.goal_id if plan else None, "status": "paused"}
            if plan:
                task.update(goal=plan.goal, steps=len(plan.steps))
            if agent.help_needed:
                task.update(status="waiting_for_player", help=agent.help_needed.public())
                if (
                    self.scheduler
                    and self.scheduler.active
                    and (self.scheduler.active[0] == agent.paused_task.guide_action_id)
                ):
                    task["skill"] = "follow"
        elif self.scheduler and self.scheduler.active:
            task = {"status": "running", "skill": self.scheduler.active[1]}
        if (
            task
            and agent
            and agent.last_plan
            and agent.last_plan.termination == "continuous_started"
        ):
            continuous = agent.last_plan
            if task.get("status") == "running" or (
                task.get("status") == "paused"
                and agent.paused_task
                and agent.paused_task.kind == "continuous"
            ):
                task.update(
                    id=continuous.goal_id, goal=continuous.goal, steps=len(continuous.steps)
                )
        return {**self._client_status(self.status), "task": task}

    def client_config(self) -> dict:
        return {
            "native_chat": self.native_chat,
            "max_steps": self._client_max_steps,
            "eat_threshold": self._client_eat_threshold,
        }

    def update_client_config(self, values: object) -> dict:
        if not isinstance(values, dict) or not values or set(values) - self.client_config().keys():
            raise ValueError("invalid config keys")
        updated = {**self.client_config(), **values}
        native_chat, max_steps, eat_threshold = (
            updated["native_chat"],
            updated["max_steps"],
            updated["eat_threshold"],
        )
        if (
            type(native_chat) is not bool
            or type(max_steps) is not int
            or not 1 <= max_steps <= 30
            or type(eat_threshold) not in {int, float}
            or not 1 <= eat_threshold <= 19
        ):
            raise ValueError("invalid config values")
        self.native_chat = native_chat
        self._client_max_steps = max_steps
        self._client_eat_threshold = eat_threshold
        if self.agent is not None:
            self.agent.native_chat = native_chat
            self.agent.max_steps = max_steps
            self.agent.survival.config = replace(
                self.agent.survival.config, eat_threshold=eat_threshold
            )
        self.events.publish("config.updated", updated)
        return updated

    def get_status(self) -> ControllerStatus:
        snapshot = self.status.game
        return replace(self.status, game=snapshot.model_copy(deep=True) if snapshot else None)

    def get_inventory(self) -> list[dict]:
        snapshot = self.get_status().game
        return snapshot.inventory if snapshot else []

    def get_logs(self) -> list[LogEntry]:
        return list(self.logs)

    def get_skills(self) -> list[dict]:
        return self.registry.catalog()

    def _device_login(self, code: str = "") -> None:
        self.update(auth="device_login")
        self.record("system", "请完成 Microsoft 设备登录。")
        if code and self.device_prompt:
            self.device_prompt(code)
        elif code and sys.stderr and sys.stderr.isatty():
            print(f"https://www.microsoft.com/link  {code}", file=sys.stderr, flush=True)

    @asynccontextmanager
    async def _session(
        self, config: Settings, timeout: float
    ) -> AsyncIterator[tuple[GameClient, ModelClient]]:
        async with model_provider(config) as model:
            self.update(model="ready" if config.provider == "local" else "configured")
            self.update(auth="connecting")
            if frozen() and not installed_dir().is_dir():
                self.record(
                    "system",
                    "首次连接正在从 npm 获取游戏组件 · Installing game components (27 MB)…",
                )
            async with bridge(
                config.game, config.model.api_key_env, on_device_login=self._device_login
            ) as game:
                await wait_game(game, timeout)
                yield game, ObservedModel(model, self)

    async def _poll(self, game: GameClient) -> None:
        journey = Journey()
        while True:
            try:
                snapshot = await game.state()
            except GameError:
                journey = Journey()
                self.update(game=None, auth="connecting")
            else:
                self.update(game=snapshot, auth="connected" if snapshot.connected else "connecting")
                agent = self.agent
                if not agent or not agent.memory.automatic or self.status.simulated:
                    journey = Journey()
                elif moment := journey.observe(
                    snapshot, agent.owner, asyncio.get_running_loop().time()
                ):
                    try:
                        agent.memory.observe_scope(snapshot.game_session, snapshot.dimension)
                        agent.memory.learn(agent.owner, moment)
                    except OSError:
                        self.record("error", "无法保存本地同行记忆。")
            await asyncio.sleep(0.5)

    async def _run(self, config: Settings, timeout: float) -> None:
        try:
            async with self._session(config, timeout) as (game, model):
                self.scheduler = TaskScheduler(game)
                agent = Agent(
                    game,
                    model,
                    self.registry,
                    self.scheduler,
                    Memory.for_session(
                        None if self.status.simulated else ROOT / config.memory_path,
                        config.game.owner_username,
                        config.game.bot_username,
                        config._save_key,
                    ),
                    config.game.owner_username,
                    max_steps=config.agent.max_steps,
                    on_chat=lambda player, text: self.record("chat", text, player),
                    context_max_chars=config.agent.context_max_chars,
                    persona=config.agent.persona,
                    events=self.events,
                    native_chat=self.native_chat,
                    auto_follow=config.agent.auto_follow,
                    cognitive_mode=config.agent.cognitive_mode,
                    on_error=lambda message: self.record("error", message),
                    survival=SurvivalMonitor(
                        SurvivalConfig(eat_threshold=config.agent.eat_threshold)
                    ),
                )
                self.agent = agent
                snapshot = await game.state()
                self.update(lifecycle="running", auth="connected", game=snapshot)
                self.record(
                    "system", "已启动模拟会话。" if self.status.simulated else "已连接世界。"
                )
                self.ready.set()
                polling = asyncio.create_task(self._poll(game))
                try:
                    await agent.run()
                finally:
                    polling.cancel()
                    await asyncio.gather(polling, return_exceptions=True)
        except (ValueError, GameError, ModelError, TimeoutError, OSError) as exc:
            message = (
                str(exc)
                if isinstance(exc, (ValueError, GameError, ModelError))
                else ("启动或运行失败，请检查本地运行环境。")
            )
            message = self._redact(message)
            self.update(
                lifecycle="error",
                model="error" if self.status.model == "loading" else self.status.model,
                auth="idle",
                game=None,
                error=message,
            )
            self.record("error", message)
        except Exception:
            message = "Agent 遇到意外错误。"
            self.update(lifecycle="error", auth="idle", game=None, error=message)
            self.record("error", message)
        finally:
            self.scheduler = None
            self.agent = None
            self.ready.set()
