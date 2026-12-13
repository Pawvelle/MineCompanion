"""One request-local, data-only drawing board for both model protocols."""

from copy import deepcopy
from dataclasses import dataclass, field

from .blueprint import MAX_CELLS, Blueprint, digest
from .design import VIEWS, Assembly, compile_assembly, patch_recipe, projection
from .inspection import components

CONSTRAINTS = ("max_size", "max_blocks", "max_components")


def _constraints(params: dict) -> dict:
    limits = {}
    for key in CONSTRAINTS:
        if key not in params:
            continue
        v = params[key]
        if key == "max_size":
            if (
                not isinstance(v, list)
                or len(v) != 3
                or not all(type(i) is int and 1 <= i <= 512 for i in v)
            ):
                raise ValueError("max_size 需要三个 1–512 的整数")
            limits[key] = v.copy()
        elif type(v) is not int or not 1 <= v <= MAX_CELLS:
            raise ValueError("数量约束无效")
        else:
            limits[key] = v
    return limits


def _violations(bp: Blueprint, groups: int, limits: dict) -> list[str]:
    failures = []
    if "max_size" in limits and any(
        a > b for a, b in zip(bp.size, limits["max_size"], strict=True)
    ):
        failures.append("max_size")
    if len(bp.blocks) > limits.get("max_blocks", MAX_CELLS):
        failures.append("max_blocks")
    if groups > limits.get("max_components", MAX_CELLS):
        failures.append("max_components")
    return failures


def _difference(a: Blueprint, b: Blueprint) -> int:
    return sum(b.blocks.get(p) != state for p, state in a.blocks.items()) + sum(
        p not in a.blocks for p in b.blocks
    )


@dataclass
class Draft:
    """Each valid edit replaces the current snapshot. Invalid edits leave it unchanged."""

    recipe: dict = field(default_factory=dict)
    plan: Assembly | None = None
    revision: str = ""
    limits: dict = field(default_factory=dict)
    receipts: list[dict] = field(default_factory=list)

    def measure(self, params: dict) -> dict:
        fields = {"parts", "revision", "patch", "drop", "view", "focus", *CONSTRAINTS}
        if params.keys() - fields:
            raise ValueError("未知的构件检查参数")
        if "revision" in params:
            if not self.plan or params["revision"] != self.revision:
                raise ValueError("当前草稿版本不匹配")
            if any(
                k in params and not isinstance(params[k], list) for k in ("patch", "drop", "parts")
            ):
                raise ValueError("修订需要列表")
            recipe = patch_recipe(
                self.recipe,
                params.get("patch", []),
                drop=params.get("drop"),
                append=params.get("parts"),
            )
            limits = self.limits | _constraints(params)
        else:
            if "parts" not in params or "patch" in params or "drop" in params:
                raise ValueError("新建草稿需要 parts，修订需要 revision")
            recipe = {"parts": params["parts"]}
            limits = _constraints(params)
        focus = params.get("focus", "")
        view = params.get("view", "front")
        if view not in VIEWS or not isinstance(focus, str):
            raise ValueError("构件或视角无效")
        plan = (
            self.plan
            if self.plan
            and "revision" in params
            and not {"patch", "drop", "parts"}.intersection(params)
            else compile_assembly("设计草稿", recipe)
        )
        if focus and focus not in plan.components:
            raise ValueError("找不到该构件或它没有生成副本")
        bp = plan.blueprint
        groups, unsupported = components(set(bp.blocks))
        revision = digest([recipe, limits])[:24]
        stats = dict(
            revision=revision,
            size=bp.size,
            blocks=len(bp.blocks),
            components=groups,
            disconnected_cells=unsupported,
            limits=limits,
            violations=_violations(bp, groups, limits),
            changed=_difference(self.plan.blueprint, bp) if self.plan else len(bp.blocks),
        )
        # Summaries, never arrays of positions, file paths, tool arguments or user images.
        names = list(plan.components)
        details = {key: plan.components[key] for key in ([focus] if focus else names[:8])}
        result = dict(
            **stats,
            materials=bp.materials,
            work=plan.work,
            named_count=len(names),
            nodes=details,
            projection=projection(plan, view, focus),
        )
        self.recipe, self.revision = deepcopy(recipe), revision
        self.plan, self.limits = plan, limits
        self.receipts.append(deepcopy(stats))
        del self.receipts[:-6]
        return deepcopy(result)

    def resolve(self, answer: dict) -> dict:
        """A compact reference only works inside the inference that produced it."""
        if "revision" not in answer:
            return answer
        if not self.plan or set(answer) != {"revision"} or answer["revision"] != self.revision:
            raise ValueError("当前草稿版本不匹配")
        return deepcopy(self.recipe)
