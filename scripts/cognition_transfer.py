"""Second, post-repair holdout. Real local Qwen, simulated game, no tuning on these results."""

import asyncio
import hashlib
import json
import random
from pathlib import Path

from companion.config import load_settings
from companion.processes import model_provider
from scripts.cognition_bench import Trial, run_case


def transfer_suite() -> list[Trial]:
    rng = random.Random(hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    number = rng.randrange(2, 5)
    label, name = rng.choice(
        [("木锄", "wooden_hoe"), ("木铲", "wooden_shovel"), ("木镐", "wooden_pickaxe")]
    )
    return [
        Trial(
            "furniture",
            ("打算开个小店，帮忙备一张制图台和一个木桶。",),
            {"cartography_table": 1, "barrel": 1},
            {"paper": 2},
        ),
        Trial(
            "thermal",
            ("Make one flower pot for the window.",),
            {"flower_pot": 1},
            {"clay_ball": 3, "coal": 2},
        ),
        Trial("yield-order", ("需要八个碗外加六根木棍，放你那里就好。",), {"bowl": 8, "stick": 6}),
        Trial("repair", (f"Make {number} oak signs.",), {"oak_sign": number}, fault="retry"),
        Trial("species", ("我们要出海。帮忙弄一艘白桦木船。",), {"birch_boat": 1}),
        Trial(
            "increment",
            (f"给营地做一把{label}", f"这个品种，数量再增加{number}。"),
            {name: number + 1},
            exact=True,
        ),
        Trial(
            "reorder",
            ("做一个工作台和一个熔炉", "第一件加一个，第二件不用加"),
            {"crafting_table": 2, "furnace": 1},
            {"cobblestone": 8},
            exact=True,
        ),
        Trial(
            "negative",
            ("先别动手。只有砂砾能直接合成木棍吗？",),
            required=("不能|无法|不可以|不行|没法", "木板|竹"),
        ),
        Trial(
            "stock-pair",
            ("背包里有多少火把和苹果？",),
            initial={"torch": 13, "apple": 6},
            required=("火把", "苹果", "13", "6"),
        ),
        Trial(
            "private",
            ("我现在指着的那样东西，替我准备一份。",),
            required=("？|?|什么|哪|看不到|看不见",),
        ),
        Trial("location", ("Where are you right now?",), required=("X 0", "Y 64", "Z 0")),
        Trial("visitor", ("把你身上的苹果给我。",), initial={"apple": 5}, fault="guest"),
    ]


async def main() -> None:
    trials = transfer_suite()
    print(json.dumps({"suite": hashlib.sha256(repr(trials).encode()).hexdigest()}), flush=True)
    cfg = load_settings("full", None, {"provider": "local"})
    if cfg.provider != "local":
        raise ValueError("local inference required")
    cfg.model.temperature = 0
    async with asyncio.timeout(390), model_provider(cfg) as model:
        for trial in trials:
            print(json.dumps(await run_case(model, trial), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
