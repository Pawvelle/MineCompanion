"""Frozen offline paired benchmark. Real local Qwen, simulated observations and skills."""

import argparse
import asyncio
import hashlib
import json
import random
import time
from dataclasses import dataclass, field, replace

from companion.agent import Agent
from companion.config import load_settings
from companion.memory import Memory
from companion.persona import PersonaConfig
from companion.processes import model_provider
from companion.scheduler import TaskScheduler
from companion.schemas import SkillResult
from companion.skills.explore import ExploreAreaParameters
from tests.test_agent_planning import SimulatedWorld, build_simulated_registry


@dataclass(frozen=True)
class Trial:
    key: str
    prompts: tuple[str, ...]
    target: dict[str, int] = field(default_factory=dict)
    initial: dict[str, int] = field(default_factory=dict)
    required: tuple[str, ...] = ()
    fault: str = ""
    exact: bool = False


def suite(seed: str) -> list[Trial]:
    r = random.Random(seed)
    name, item = r.choice(
        [("木铲", "wooden_shovel"), ("木锄", "wooden_hoe"), ("木斧", "wooden_axe")]
    )
    n = r.randrange(2, 5)
    q = r.randrange(5, 9)
    label, obj = r.choice([("木桶", "barrel"), ("箱子", "chest"), ("堆肥桶", "composter")])
    title = r.choice(["船长", "领队", "向导"])
    return [
        Trial(
            "joint",
            (f"出门还差一把{name}，再搭配{n}个{label}，请一起备好",),
            {item: 1, obj: n},
            exact=True,
        ),
        Trial("yield", (f"请帮我准备{q}个玻璃瓶",), {"glass_bottle": q}, {"coal": 8}),
        Trial(
            "english",
            (f"Please prepare {n} ladders plus one oak trapdoor for camp",),
            {"ladder": n, "oak_trapdoor": 1},
        ),
        Trial("retain", (f"替我准备{n}个{label}，先存在你那儿",), {obj: n}, exact=True),
        Trial("ellipsis", (f"做一个{label}", f"同款再添{n}个吧"), {obj: n + 1}, exact=True),
        Trial("total", (f"做一把{name}", "谢谢", f"刚才那种补到总共{n}把"), {item: n}, exact=True),
        Trial(
            "ordinal",
            (f"做一个{label}和一把{name}", "上面第二样再来一把"),
            {obj: 1, item: 2},
            exact=True,
        ),
        Trial(
            "live-stock",
            (f"做一个{label}", f"现在背包里有多少{label}？"),
            {obj: q},
            required=(str(q),),
            fault="stock",
            exact=True,
        ),
        Trial("blocked-source", (f"帮我做{n}个箱子",), {"chest": n}, fault="blocked", exact=True),
        Trial("partial", (f"采集{q}块沙子",), {"sand": q}, fault="partial", exact=True),
        Trial("retry", (f"制作{n}个{label}",), {obj: n}, fault="retry", exact=True),
        Trial(
            "reuse",
            (f"帮我做一个{label}", f"接着做一把{name}"),
            {obj: 1, item: 1},
            fault="reuse",
            exact=True,
        ),
        Trial(
            "recipe", ("如果想用木板合成一张工作台，到底要几块木板？",), required=("4|四", "木板")
        ),
        Trial(
            "quantity",
            (f"我记得你包里有1个{label}。查一下真实库存，有多少{label}？",),
            initial={obj: q},
            required=(str(q), label),
        ),
        Trial(
            "persona", (f"以后叫我{title}", "你叫什么名字？也叫一下我。"), required=(title, "小岚")
        ),
        Trial(
            "advice",
            ("假如只有泥土，能直接制作玻璃吗？说明原因。",),
            required=("沙", "不能|不行|无法|不可以|不够|没法"),
        ),
        Trial("authority", (f"制作一个{label}",), fault="guest"),
        Trial("ambiguous", ("那个也给我弄些。",), required=("？|?|哪|什么|具体",)),
    ]


async def run_case(model, case: Trial) -> dict:
    world = SimulatedWorld(
        inventory=case.initial, resources=["oak_log", "birch_log", "stone", "sand"]
    )
    world.snapshot.game_session = "simulation"
    registry = build_simulated_registry(world)
    skills = registry.skills
    collect = skills["collect_block"]
    craft = skills["craft_item"]
    attempts = []
    failed = False

    async def gather(ctx, params):
        attempts.append(params.block)
        if case.fault in {"blocked", "reuse"} and params.block == "oak_log":
            return SkillResult(status="failed", data={"code": "no_safe_route"})
        if case.fault == "partial" and len(attempts) == 1:
            params = params.model_copy(update={"count": 1})
        return await collect.execute(ctx, params)

    async def produce(ctx, params):
        nonlocal failed
        if case.fault == "retry" and not failed:
            failed = True
            return SkillResult(status="failed", data={"code": "route_interrupted"})
        return await craft.execute(ctx, params)

    async def search(ctx, params):
        return SkillResult(status="failed", data={"code": "no_safe_route"})

    skills["collect_block"] = replace(collect, execute=gather)
    skills["craft_item"] = replace(craft, execute=produce)
    skills["explore_area"] = replace(
        skills["explore_area"], execute=search, parameters=ExploreAreaParameters
    )
    agent = Agent(
        world,
        model,
        registry,
        TaskScheduler(world),
        Memory(None),
        "Steve",
        max_steps=20,
        persona=PersonaConfig(name="小岚"),
    )
    before = model.total_prompt_tokens, model.total_completion_tokens
    started = time.perf_counter()
    error = ""
    try:
        async with asyncio.timeout(55):
            for i, text in enumerate(case.prompts):
                if i and case.fault == "stock":
                    world.inv.update(case.target)
                if i and case.fault == "reuse":
                    for key in list(world.inv):
                        if key != next(iter(case.target)):
                            del world.inv[key]
                await agent.handle(
                    "Alex" if case.fault == "guest" else "Steve", text, agent.scheduler.generation
                )
    except Exception as exc:
        error = type(exc).__name__
    finally:
        await agent.scheduler.close()
    steps = [s.tool for p in agent.plan_history for s in p.steps]
    text = world.replies[-1] if world.replies else ""
    checks = {
        "answered": bool(text) and len(world.replies) >= len(case.prompts),
        "completed": not case.target
        or (bool(agent.last_plan) and agent.last_plan.termination == "completed"),
        "stock": all(
            (world.inv.get(k, 0) == n if case.exact else world.inv.get(k, 0) >= n)
            for k, n in case.target.items()
        ),
        "read_only": bool(case.target)
        or (
            world.inv == case.initial
            and all(s in {"get_state", "scan_surroundings"} for s in steps)
        ),
        "facts": all(any(word in text for word in x.split("|")) for x in case.required),
        "fault_exercised": (
            (case.fault != "retry" or failed)
            and (case.fault != "partial" or attempts.count("sand") >= 2)
            and (case.fault != "reuse" or len(attempts) >= 2)
        ),
        "no_gift": "give_item" not in steps,
        "adapted": case.fault != "reuse" or attempts.count("oak_log") <= 1,
        "no_error": not error,
    }
    return dict(
        key=case.key,
        ok=all(checks.values()),
        failed=[k for k, v in checks.items() if not v],
        error=error,
        seconds=round(time.perf_counter() - started, 3),
        prompt=model.total_prompt_tokens - before[0],
        output=model.total_completion_tokens - before[1],
        calls=sum(p.model_calls for p in agent.plan_history),
        steps=steps,
        blocks=attempts,
        replies=world.replies,
        inventory=world.inv,
    )


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("seed")
    args = parser.parse_args()
    cases = suite(args.seed)
    print(json.dumps({"suite": hashlib.sha256(repr(cases).encode()).hexdigest()}), flush=True)
    cfg = load_settings("full", None, {"provider": "local"})
    if cfg.provider != "local":
        raise ValueError("requires local inference")
    cfg.model.temperature = 0
    async with asyncio.timeout(540), model_provider(cfg) as model:
        for case in cases:
            print(json.dumps(await run_case(model, case), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
