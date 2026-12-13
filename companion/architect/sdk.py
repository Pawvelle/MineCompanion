"""Building primitives shared by the desktop harness and model backends.

No model code is run by Python. sandbox.interpret lowers a limited drawing
language to existing validated parts and a final sparse detail layer.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from typing import get_args

from pydantic import ValidationError

from ..world import Cell
from .assembly import Draft
from .blueprint import MAX_CELLS, PALETTE, Blueprint
from .design import Assembly, Part
from .sandbox import interpret

SHAPES = get_args(Part.model_fields["shape"].annotation)
SDK_NOTES = {
    "language": "有界 Python 语法的绘图 DSL，不能导入模块、访问属性、文件、网络、进程或外部状态。",
    "syntax": (
        "赋值、拆包、+=、if/elif/else、三目、for i in range(start,stop,step)、"
        "短数组与下标、def 和 return。变量用 ASCII，ID 用 'pier'+str(i) 拼接，"
        "不用格式串、转义、字典、推导式、while、装饰器、类型注解和函数展开。"
    ),
    "math": (
        "pi tau sin cos tan radians atan2 hypot sqrt abs min max ceil floor int round len str，"
        "指数须为 -8..8 的整数。三角函数用弧度。生成坐标前 round 到整数。"
    ),
    "axes": "局部 XYZ 非负整数，Y 向上，正面 -Z。size 是宽高深格数，原点在左前下角，Y=0 接地。",
    "emit": (
        "part(id,shape,at,size,material,**options) 或直接用形状名，如 "
        "box('slab',[0,0,0],[13,1,9],'stone')。group(id,at,size) 不带材料。"
        "每个 ID 唯一，ASCII 字母开头，后接字母数字、_ 或 -，至多 32 位。"
    ),
    "options": (
        "按需传关键字 parent='组ID', relative_to='前面的同级ID', "
        "socket='origin|left|right|top|bottom|front|back|center', "
        "turns=0..3 (绕 Y 轴 90° 次数), mirror=True (X 轴), repeat=1..64, "
        "offset=[dx,dy,dz], when='always|even|odd', op='add|subtract|intersect', "
        "hollow=True。布尔操作仅影响此前同级。父组内用组局部坐标，先声明父组。"
    ),
    "curves": (
        "line、bezier、surface 用 points=[[x,y,z],...] 提供在 size 内的局部控制点，"
        "分别 2、3/4、3/4 个，四角面片须依周界排序。ogive、vault 可用 thickness=1..16。"
        "tracery 要求宽=高>=5，可用 spokes=3..48。上述形状和 group 均不使用 hollow。"
    ),
    "detail": (
        "put('trim',x,y,z,'gold_block') 在全部声明式构件之后叠加细节体素，可共享同一个"
        "细节 ID，不得与声明式 ID 同名。也可全用 put 建模。"
    ),
    "example": (
        "def pier(i):\n"
        "    box('pier'+str(i), [2+i*4,1,2], [1,5,1], 'stone_bricks')\n"
        "box('floor',[0,0,0],[13,1,9],'stone')\n"
        "for i in range(3):\n"
        "    pier(i)\n"
        "box('beam',[2,6,2],[9,1,1],'oak_planks')\n"
        "put('cap',6,7,2,'gold_block')"
    ),
    "shapes": SHAPES,
    "palette": sorted(PALETTE),
    "limits": (
        "48 KiB 源码、120 万步、12 层调用、4 秒绘图解释。256 个声明、6 层组、"
        "声明体积含阵列 200 万，面片投影 25 万。每轴 512，包围盒 1200 万，实体 25 万。"
    ),
}


@dataclass(frozen=True)
class Drawing:
    assembly: Assembly
    recipe: dict
    program: str = ""
    steps: int = 0
    detail_parts: tuple[dict, ...] = ()

    @property
    def blueprint(self) -> Blueprint:
        return self.assembly.blueprint


def compile_drawing(name: str, recipe: dict) -> Drawing:
    """Use Draft's exact validation, including array, hierarchy and mesh work budgets."""
    if type(recipe) is not dict or set(recipe) != {"parts"}:
        raise ValueError("配方必须只含 parts 数组")
    draft = Draft()
    draft.measure(recipe)
    plan = draft.plan
    bp = plan.blueprint
    named = Blueprint(name, bp.method, bp.blocks, bp.size)
    return Drawing(Assembly(named, plan.components, plan.work), draft.recipe)


@dataclass
class _Builder:
    parts: list[dict] = field(default_factory=list)
    details: dict[Cell, str] = field(default_factory=dict)
    bounds: dict[str, tuple[Cell, Cell]] = field(default_factory=dict)
    ids: set[str] = field(default_factory=set)

    def part(
        self, id: str, shape: str, at: list, size: list, material: str = "", **options
    ) -> None:
        if len(self.parts) >= 256:
            raise ValueError("声明超过 256 项，请改用 repeat、group 或 put")
        self.check_id(id)
        if id in self.bounds or id in self.ids:
            raise ValueError(f"构件 {id} 重名")
        fields = dict(id=id, shape=shape, at=at, size=size, material=material, **options)
        try:
            model = Part.model_validate(fields)
        except ValidationError as exc:
            issue = exc.errors(include_input=False, include_context=False, include_url=False)[0]
            key = issue["loc"][0] if issue["loc"] else "geometry"
            if key not in Part.model_fields:
                key = "geometry"
            raise ValueError(f"构件 {id}.{key} · {issue['msg'][:100]}") from None
        self.parts.append(model.model_dump(exclude_unset=True))
        self.ids.add(id)

    @staticmethod
    def check_id(key: str) -> None:
        if type(key) is not str or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,31}", key):
            raise ValueError("构件 ID 必须以 ASCII 字母开头，限 32 位")

    def put(self, id: str, x: int, y: int, z: int, material: str) -> None:
        self.check_id(id)
        point = (x, y, z)
        if any(type(i) is not int or not 0 <= i < 512 for i in point):
            raise ValueError("细节体素坐标非法")
        if material not in PALETTE or id in self.ids:
            raise ValueError("细节材料不受支持或 ID 与声明冲突")
        self.details[point] = material
        if id in self.bounds:
            lo, hi = self.bounds[id]
            self.bounds[id] = tuple(map(min, lo, point)), tuple(map(max, hi, point))
        else:
            self.bounds[id] = point, point
        if len(self.bounds) > 256 or len(self.details) > MAX_CELLS:
            raise ValueError("至多 256 组细节，25 万格")

    def shape(self, kind: str, id: str, at: list, size: list, material: str = "", **opts) -> None:
        self.part(id, kind, at, size, material, **opts)

    def finish(self, name: str, source: str, steps: int) -> Drawing:
        base = compile_drawing(name, {"parts": self.parts}) if self.parts else None
        if not self.details:
            if not base:
                raise ValueError("程序未生成构件")
            return Drawing(base.assembly, base.recipe, source, steps)
        cells = dict(base.blueprint.blocks) if base else {}
        cells.update(self.details)
        bp = Blueprint(name, "程序化设计 · 细节体素", cells)
        nodes = dict(base.assembly.components) if base else {}
        for key, bounds in self.bounds.items():
            nodes[key] = dict(shape="put", parent="", copies=1, first=bounds, bounds=bounds)
        total = len(self.details) + (base.assembly.work if base else 0)
        # Export only a complete, replayable source. A partial recipe would silently
        # discard the detail layer if a later editor rebuilt it in isolation.
        return Drawing(Assembly(bp, nodes, total), {}, source, steps, tuple(self.parts))


def compile_program(
    name: str, source: str, *, cancelled: Callable[[], bool] = lambda: False
) -> Drawing:
    """Compile an untrusted drawing without granting it Python or any host authority."""
    builder = _Builder()
    primitives = {kind: partial(builder.shape, kind) for kind in SHAPES}
    primitives.update(put=builder.put, part=builder.part)
    steps = interpret(source, primitives, cancelled)
    if cancelled():
        raise ValueError("绘图已取消")
    return builder.finish(name, source, steps)
