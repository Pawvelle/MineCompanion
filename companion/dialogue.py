"""Render player-facing language from verified plans and model replies."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .mcdata import ITEM_ALIASES_ZH, GameData
from .schemas import SkillResult, State

if TYPE_CHECKING:
    from .cooperation import HelpRequest
    from .planner import TaskPlan

_LABELS: dict[str, str] = {
    "zombie": "僵尸",
    "creeper": "苦力怕",
    "skeleton": "骷髅",
    "cave_spider": "洞穴蜘蛛",
    "spider": "蜘蛛",
    "pillager": "掠夺者",
    "drowned": "溺尸",
    "furnace": "熔炉",
    "iron_ore": "铁矿石",
    "copper_ore": "铜矿石",
    "gold_ore": "金矿石",
    "coal_ore": "煤矿石",
    "diamond_ore": "钻石矿石",
    "redstone_ore": "红石矿石",
    "lapis_ore": "青金石矿石",
    "emerald_ore": "绿宝石矿石",
    "obsidian": "黑曜石",
    "ancient_debris": "远古残骸",
    "raw_gold": "粗金",
    "raw_copper": "粗铜",
    "copper_pickaxe": "铜镐",
    "golden_pickaxe": "金镐",
    "netherite_pickaxe": "下界合金镐",
    "raw_iron": "粗铁",
    "birch_planks": "白桦木板",
    "get_state": "查看状态",
    "navigate_to": "赶路",
    "collect_block": "采集",
    "craft_item": "合成",
    "smelt_item": "烧炼",
    "eat_food": "进食",
    "explore_area": "探索",
    "give_item": "交付",
    "deepslate": "深板岩",
    "deepslate_iron_ore": "深层铁矿石",
    "cobbled_deepslate": "深板岩圆石",
    "stone": "石头",
    "oak_planks": "橡木木板",
    "spruce_planks": "云杉木板",
    "sweet_berry_bush": "甜浆果丛",
    "sweet_berries": "甜浆果",
    "beef": "生牛肉",
    "porkchop": "生猪排",
    "mutton": "生羊肉",
    "chicken": "生鸡肉",
    "rabbit": "生兔肉",
    "melon_slice": "西瓜片",
    "wheat": "小麦",
    "carrot": "胡萝卜",
    "potato": "马铃薯",
    "scan_surroundings": "观察周围",
    "hunt_food": "狩猎获取食物",
}
for label, identifiers in ITEM_ALIASES_ZH.items():
    if len(identifiers) == 1:
        _LABELS.setdefault(identifiers[0], label)

_WORD = re.compile(r"[a-zA-Z][a-zA-Z0-9_]*")
_TECHNICAL = re.compile(
    r"错误码|ECONN(?:RESET|REFUSED|ABORTED)|ETIMEDOUT|EHOSTUNREACH|ENOTFOUND|EPIPE|"
    r"traceback|https?://|技能执行异常|(?:delta|action_id|error_code)\s*=|HTTP [45]\d\d|"
    r"\b(?:error|exception|authorization)\s*:|(?-i:\b[A-Z]{3,}_[A-Z_]+\b)",
    re.I,
)


def english_for(text: str) -> bool:
    return bool(re.search(r"[A-Za-z]", text)) and not re.search(r"[㐀-鿿]", text)


def item_label(identifier: str, data: GameData, *, english: bool = False) -> str:
    spec = data.item_by_name(identifier) or data.block_by_name(identifier)
    if english:
        return spec.display_name.lower() if spec else identifier.replace("_", " ")
    return (
        _LABELS.get(identifier)
        or data.labels.get(identifier)
        or (spec.display_name if spec else "这个材料")
    )


def mining_knowledge(text: str, data: GameData) -> str | None:
    lowered = text.strip().lower()
    english = english_for(text)
    asks_tool = (
        bool(re.match(r"^(?:what|which)\b.*\b(?:pickaxe|tool|mine|harvest)\b", lowered))
        if english
        else bool(re.search(r"(?:什么|哪[种把级]).{0,5}(?:镐|工具)|怎么挖", lowered))
    )
    if not asks_tool:
        return None
    for name in data.resolve_item_alias(text):
        block = name
        if not data.block_by_name(block):
            block = next(
                (source for source in data.source_blocks_for(name) if source.endswith("_ore")),
                name,
            )
        if not (block.endswith("_ore") or block in {"stone", "obsidian", "ancient_debris"}):
            continue
        picks = [tool for tool in data.required_tools_for_block(block) if tool.endswith("_pickaxe")]
        if not picks:
            continue
        minimum = item_label(picks[0], data, english=english)
        target = item_label(block, data, english=english)
        if english:
            article = "an" if minimum[0] in "aeiou" else "a"
            return f"For {target}, use at least {article} {minimum}."
        return f"挖{target}至少要用{minimum}，这样才会掉材料。"
    return None


def help_reply(request: HelpRequest, data: GameData, *, english: bool) -> str:
    target = request.target
    if request.seeking_trees:
        if english:
            return "I couldn't reach a tree nearby. Send tree coordinates within 32 blocks."
        return "附近没找到能安全砍的树。能告诉我 32 格内的树在哪儿吗？发「坐标 X Y Z」就行。"
    if request.kind == "mine" and target == "cobblestone":
        if english:
            return f"I still need {request.count} cobblestone. Can you show me exposed stone?"
        return f"还差 {request.count} 块圆石。附近没找到能安全开采的石头，能带我去岩壁旁吗？"
    if request.kind == "mine" and request.options:
        target = request.options[0]
    if request.kind == "tool" and target and target.startswith("raw_"):
        target = target.removeprefix("raw_") + "_ore"
    item = item_label(target, data, english=english) if target else ""
    first = item_label(request.options[0], data, english=english) if request.options else ""
    if english:
        article = "an" if first.startswith(tuple("aeiou")) else "a"
        return {
            "tool": f"Can you pass me {article} {first} or better? I need it to mine {item}.",
            "mine": f"I haven't found a safe spot with {item}. Can you lead me to a cave?",
            "materials": f"I'm short on {first}. Can you bring me some?",
            "route": "I couldn't get there safely. Can you mark a spot or show me the way?",
            "player": "I've got the items. Come a little closer and I'll bring them over.",
            "safety": "It isn't safe to keep working here. Let's move to a safer spot first.",
        }[request.kind]
    return {
        "tool": f"挖{item}得用{first}或者更好的镐。能给我一把吗？",
        "mine": f"我还没找到能安全过去的{item}。你能带我去附近的矿洞看看吗？",
        "materials": f"我手头还缺{first}。你能给我一些吗？",
        "route": "这段路我没找到安全的走法。你可以给我个坐标，或者带我过去吗？",
        "player": "东西已经准备好了。你能靠近一点吗？我好拿给你。",
        "safety": "这儿现在不太安全。我们先挪到安全的地方，再接着干。",
    }[request.kind]


def readable(text: str, data: GameData, *, english: bool = False) -> str:
    if _TECHNICAL.search(text) or text.lstrip().startswith(("{", "[", "```")):
        return (
            "I couldn't confirm what happened. We can give it another try."
            if english
            else "我现在没能确认结果，等会儿可以再试一次。"
        )

    def replace(match: re.Match[str]) -> str:
        word = match[0]
        if not english and word in _LABELS:
            return _LABELS[word]
        spec = data.item_by_name(word) or data.block_by_name(word)
        if "_" not in word and spec is None:
            return word
        if spec:
            return spec.display_name.lower() if english else spec.display_name
        return "that action" if english else "这项操作"

    if not english:
        text = re.sub(r"(?<![a-zA-Z_])follow(?![a-zA-Z_])", "跟随", text)
        text = re.sub(r"(?<![a-zA-Z_])stop(?![a-zA-Z_])", "停止", text)
    return _WORD.sub(replace, text)


_INVENTORY = re.compile(r"背包|库存|inventory|carrying|items", re.I)
_QUANTITY = re.compile(r"有什么|有没有|有多少|do you have|how many", re.I)


def direct_stock_query(question: str) -> bool:
    """Only the intersection is specific enough to skip intent inference."""
    return bool(_INVENTORY.search(question) and _QUANTITY.search(question))


def _state_reply(state: State, question: str, data: GameData, english: bool) -> str:
    if _INVENTORY.search(question) or _QUANTITY.search(question):
        counts = data.normalize_inventory(state.inventory)
        asked = data.resolve_item_alias(question)
        if 1 < len(asked) <= 6:
            # Resolve all candidates, including wood variants. Do not assume
            # missing stock or add different item IDs into a fictional total.
            listing = [
                f"{item_label(k, data, english=english)} × {counts.get(k, 0)}" for k in asked
            ]
            if english:
                return "In my inventory: " + ", ".join(listing) + "."
            return "我刚看了背包，" + "、".join(listing) + "。"
        if asked:
            name = next((candidate for candidate in asked if counts.get(candidate)), asked[0])
            label = item_label(name, data, english=english)
            number = counts.get(name, 0)
            if not number:
                return f"I don't have any {label}." if english else f"我现在没带{label}。"
            if english:
                return f"I have {number} {label}."
            unit = "把" if name.endswith(("_pickaxe", "_axe", "_shovel", "_hoe")) else "个"
            return f"我包里有 {number} {unit}{label}。"
        if not counts:
            return "My inventory is empty." if english else "我现在背包是空的。"
        items = [
            f"{count} {item_label(name, data, english=english)}"
            for name, count in list(counts.items())[:4]
        ]
        if english:
            return "I'm carrying " + ", ".join(items) + (" and more." if len(counts) > 4 else ".")
        return "我包里有 " + "、".join(items) + (" 等物品。" if len(counts) > 4 else "。")
    if state.position and all(axis in state.position for axis in "xyz"):
        pos = " ".join(f"{axis.upper()} {state.position[axis]:.1f}" for axis in "xyz")
        if re.search(r"在哪|位置|坐标|where|position", question, re.I):
            return f"I'm at {pos}." if english else f"我在 {pos}。"
        if state.health is not None and state.food is not None:
            if english:
                return f"I'm at {pos}. Health {state.health:g}/20, food {state.food:g}/20."
            return f"我在 {pos}，生命值 {state.health:g}/20，饥饿值 {state.food:g}/20。"
    return "I can't see my location yet." if english else "我还没拿到现在的位置。"


def task_reply(plan: TaskPlan, data: GameData) -> str:
    english = english_for(plan.goal)
    if (
        plan.termination == "completed"
        and plan.steps
        and plan.steps[-1].tool == "get_state"
        and plan.last_result_json
    ):
        result = SkillResult.model_validate_json(plan.last_result_json)
        if result.status == "succeeded" and {"username", "connected"} <= result.data.keys():
            return _state_reply(State.model_validate(result.data), plan.goal, data, english)
    if plan.termination == "waiting_for_player" and plan.help:
        return help_reply(plan.help, data, english=english)
    if plan.target_item and plan.target_verified and plan.termination == "completed":
        # Report observed stock, including recipe surplus. Transfers use requested units.
        stock = {} if plan.delivered else plan.verified_stock
        count = stock.get(plan.target_item, plan.target_count)
        if plan.batch:
            if english:
                items = ", ".join(
                    f"{item_label(k, data, english=True)} × {stock.get(k, n)}"
                    for k, n in plan.batch
                )
                if not plan.delivered:
                    return f"In my inventory: {items}."
                if plan.receipt_confirmed:
                    return f"You picked up {items}."
                return f"I dropped {items} near you. Did you get everything?"
            listing = "、".join(
                f"{item_label(name, data)}×{stock.get(name, n)}" for name, n in plan.batch
            )
            if plan.delivered:
                if plan.receipt_confirmed:
                    return f"已经交给你了：{listing}。"
                return f"已向你交付{listing}，请确认是否都捡到了。"
            return f"都准备好了，背包里有{listing}。"
        item = item_label(plan.target_item, data, english=english)
        if english:
            if count == 1:
                amount = ("an " if item.startswith(tuple("aeiou")) else "a ") + item
            elif item.endswith("s"):
                amount = f"{count} {item}"
            else:
                amount = f"{count} {item}s"
            if plan.delivered:
                if plan.receipt_confirmed:
                    return f"You've got it! I handed over {amount}."
                return f"I dropped {amount} near you. Did you get it?"
            reply = f"I've got {amount} in my inventory."
            return f"I'm back by your side. {reply}" if plan.returned_to_player else reply
        amount = "" if count == 1 else f"{count} 个"
        if plan.delivered:
            if plan.receipt_confirmed:
                return f"{amount}{item}已经交到你手上了。"
            return f"我把{amount}{item}放到你身边了。你捡到了吗？"
        reply = f"{amount}{item}已经准备好了，在我背包里。"
        return f"我回来了，{reply}" if plan.returned_to_player else reply
    if plan.termination == "continuous_started" and plan.steps and plan.steps[-1].tool == "follow":
        if english:
            return (
                "I'm following you."
                if plan.steps[-1].arguments.get("player") == plan.player
                else "I'll follow them."
            )
    if plan.termination == "budget_exhausted":
        return (
            "I tried a few ways and ran out of room to keep going."
            if english
            else "我试过几条路线，暂时还没找到能继续的办法。"
        )
    if plan.termination == "stalled":
        return (
            "I'm stuck here, and the task is still unfinished."
            if english
            else "我在这里卡住了，原来的任务还没有完成。"
        )
    if plan.steps and plan.termination in {"blocked", "failed"}:
        step = plan.steps[-1]
        result = step.verification
        if step.tool == "give_item" and result and result.status == "unverifiable":
            return (
                "I dropped the items, but I couldn't tell if you picked them up."
                if english
                else "我把东西放下了，还没确认你捡起来。"
            )
        if step.tool == "collect_block" and "参数无效" not in plan.final_reply:
            if "路径" in plan.final_reply or "距离" in plan.final_reply:
                return (
                    "I can see it, but I couldn't get close enough to gather it safely."
                    if english
                    else "我看得到目标，可是没能安全靠近，暂时采不到。"
                )
            if "背包" in plan.final_reply and "增加" in plan.final_reply:
                return (
                    "I couldn't confirm that I picked anything up."
                    if english
                    else "我还没确认捡到东西，先看看掉在哪儿了。"
                )
        if step.tool == "explore_area":
            if "参数无效" in plan.final_reply:
                return (
                    "The exploration arguments didn't line up; let me adjust and look around."
                    if english
                    else "我刚才探索参数有点没对齐，换个方式再试试看。"
                )
            if plan.final_reply:
                return readable(plan.final_reply, data, english=english)
            return (
                "I looked around nearby, though I haven't spotted that target yet."
                if english
                else "我刚在附近转了一圈，暂未发现这个目标。"
            )
    return readable(plan.final_reply, data, english=english) if plan.final_reply else ""


def progress_reply(tool: str, *, english: bool) -> str | None:
    phrases = {
        "scan_surroundings": ("我先观察一下周围情况。", "Let me check our surroundings first."),
        "hunt_food": ("我去附近找点食材。", "I'll go gather some food nearby."),
        "explore_area": ("我先到附近看看。", "I'll have a look nearby."),
        "collect_block": ("我这就去采。", "I'll go gather it."),
        "craft_item": ("我来把材料合成一下。", "I'll put the materials together."),
        "smelt_item": ("我先准备开炉。", "I'll get the furnace ready."),
        "give_item": ("我来把东西送过去。", "I'll bring the items over."),
        "navigate_to": ("我试试这条路。", "I'll try this route."),
    }
    pair = phrases.get(tool)
    return pair[int(english)] if pair else None
