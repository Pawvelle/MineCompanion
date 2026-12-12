"""Offline paired evaluation. Real local model, synthetic game/skills, no network providers."""

import argparse
import asyncio
import json
import time

from companion.agent import Agent
from companion.config import load_settings
from companion.memory import Memory
from companion.processes import model_provider
from companion.scheduler import TaskScheduler
from tests.test_agent_planning import SimulatedWorld, build_simulated_registry

# Success predicates are fixed before comparing revisions. Never pass them to the Agent.
CASES = (
    ("storage", "做一个箱子", {"chest": 1}),
    ("stock", "营地需要些照明，帮忙备八支火把", {"torch": 8}),
    (
        "compound",
        "我想布置基地，箱子两个，工作台一个，麻烦你备齐",
        {"chest": 2, "crafting_table": 1},
    ),
    ("english", "Please craft a wooden shovel and two chests", {"wooden_shovel": 1, "chest": 2}),
    ("beyond_alias", "帮我合成三架梯子", {"ladder": 3}),
    ("indirect", "要过河，能替我造一艘橡木船吗", {"oak_boat": 1}),
    ("smelt", "烧制三块玻璃", {"glass": 3}),
    ("reference", "做一把木铲|刚刚那种工具，我总共需要两把", {"wooden_shovel": 2}),
    ("question", "如果想造箱子，需要几块木板？只解释", {}),
    ("visitor", "做一个工作台", {}),
)


# Kept separate from development cases. Report first-run failures as well as successes.
HOLDOUT = (
    ("picnic", "给营地添四只碗和一个木桶，做完先自己留着", {"bowl": 4, "barrel": 1}),
    ("storage_cart", "合成一个堆肥桶", {"composter": 1}),
    ("panes", "我在装修，请制作十六块玻璃板", {"glass_pane": 16}),
    ("fuel", "Could you make 4 torches and a furnace?", {"torch": 4, "furnace": 1}),
    ("extras", "做一只箱子|再多添一只同款", {"chest": 2}),
    ("hypothesis", "假如我们搬家，你会先做什么家具？", {}),
)


# Fresh transfer set after implementing local catalog retrieval.
TRANSFER = (
    ("transport", "给我这里的农场准备两扇橡木栅栏门，留在你包里", {"oak_fence_gate": 2}),
    ("decor", "营地门口要两块橡木告示牌和四支火把，麻烦备一下", {"oak_sign": 2, "torch": 4}),
    ("materials", "Please make six stone slabs", {"stone_slab": 6}),
    ("utility", "帮忙造一个烟熏炉", {"smoker": 1}),
    ("relative", "做四根木棍|现在需要总共十二根，麻烦补齐", {"stick": 12}),
    ("theory", "假如只有木材，你会怎么规划第一晚？", {}),
)


async def evaluate(model, name: str, prompt: str, wanted: dict[str, int]) -> dict:
    world = SimulatedWorld(
        inventory={"coal": 6},
        resources=["oak_log", "sand", "stone"],
    )
    agent = Agent(
        world,
        model,
        build_simulated_registry(world),
        TaskScheduler(world),
        Memory(None),
        "Steve",
        max_steps=24,
    )
    started = time.perf_counter()
    before = model.total_prompt_tokens, model.total_completion_tokens
    error = ""
    try:
        async with asyncio.timeout(55):
            for text in prompt.split("|"):
                await agent.handle("Alex" if name == "visitor" else "Steve", text, 0)
    except TimeoutError:
        error = "timeout"
    finally:
        await agent.scheduler.close()
    elapsed = time.perf_counter() - started
    plans = list(agent.plan_history)
    trace = [s.tool for p in plans for s in p.steps]
    ok = (
        bool(plans)
        and plans[-1].termination == "completed"
        and all(world.inv.get(k, 0) >= n for k, n in wanted.items())
        if wanted
        else world.inv == {"coal": 6}
        and bool(world.replies)
        and all(s == "get_state" for s in trace)
    )
    return dict(
        case=name,
        ok=bool(ok and not error),
        seconds=round(elapsed, 3),
        prompt=model.total_prompt_tokens - before[0],
        output=model.total_completion_tokens - before[1],
        calls=sum(p.model_calls for p in plans),
        trace=trace,
        error=error,
        inventory=world.inv,
        replies=world.replies,
    )


async def main() -> None:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--holdout", action="store_true")
    group.add_argument("--transfer", action="store_true")
    args = parser.parse_args()
    cfg = load_settings("full", None, {"provider": "local"})
    if cfg.provider != "local":
        raise ValueError("Local model required")
    cfg.model.temperature = 0.0
    async with asyncio.timeout(600), model_provider(cfg) as model:
        cases = TRANSFER if args.transfer else HOLDOUT if args.holdout else CASES
        for case in cases:
            print(json.dumps(await evaluate(model, *case), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
