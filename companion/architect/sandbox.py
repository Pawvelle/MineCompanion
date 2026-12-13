"""A small, bounded drawing language, parsed with Python syntax.

There is deliberately no Python execution environment. Only data flows between the
interpreter and the trusted drawing primitives. The model cannot name a host object,
retrieve a callable, select an attribute, import a module, or request I/O.
"""

import ast
import io
import math
import operator
import time
import tokenize
from collections.abc import Callable, Mapping
from typing import Any

MAX_SOURCE = 48 * 1024
MAX_STEPS = 1_200_000
MAX_SECONDS = 4.0
_NUMERIC = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_COMPARE = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.GtE: operator.ge,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.Lt: operator.lt,
}
_FUNCTIONS = {
    "abs": abs,
    "min": min,
    "max": max,
    "round": round,
    "int": int,
    "ceil": math.ceil,
    "floor": math.floor,
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "atan2": math.atan2,
    "radians": math.radians,
    "hypot": math.hypot,
}


def _parse(source: str) -> ast.Module:
    if type(source) is not str or not 0 < len(source.encode()) <= MAX_SOURCE:
        raise ValueError("建筑程序限 48 KiB")
    # Bound parser work *before* parsing. In particular, short source can contain
    # thousands of nested unary operators or long left-associative expressions.
    count = depth = 0
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.NEWLINE:
                count = 0
            count += 1
            if token.type == tokenize.OP:
                depth += int(token.string in "([{") - int(token.string in ")]}")
            if count > 160 or depth > 24 or token.start[1] > 2048:
                raise ValueError("表达式过长或嵌套过深")
            if token.type in (tokenize.NAME, tokenize.NUMBER) and (
                not token.string.isascii() or len(token.string) > 48
            ):
                raise ValueError("变量名和数字限 48 位 ASCII 字符")
            if token.type == tokenize.FSTRING_START or (
                token.type == tokenize.STRING and (len(token.string) > 132 or "\\" in token.string)
            ):
                raise ValueError("请用短字符串和 str(i) 拼接名称，禁止转义与格式字符串")
        tree = ast.parse(source, filename="<drawing>")
    except (SyntaxError, tokenize.TokenError, RecursionError, OverflowError) as exc:
        raise ValueError(f"建筑程序语法错误，行 {getattr(exc, 'lineno', None) or '?'}") from None
    if sum(1 for _ in ast.walk(tree)) > 12_000:
        raise ValueError("建筑程序节点过多")
    return tree


def _number(value: Any) -> int | float:
    if type(value) not in (int, float) or not -1e9 <= value <= 1e9:
        raise ValueError("数字须有限且绝对值至多十亿")
    return value


def _scalar(value: Any) -> Any:
    if type(value) is bool or type(value) is str and len(value) <= 128:
        return value
    return _number(value)


def _vector(values: list) -> list:
    # A list is a vector or a small array of vectors. No cyclic references,
    # mutation or recursive concatenation is possible, even through user functions.
    if len(values) > 32 or sum(len(v) if type(v) is list else 1 for v in values) > 64:
        raise ValueError("数组最多 32 项、64 个标量")
    for value in values:
        if type(value) is list:
            for item in value:
                _scalar(item)
        else:
            _scalar(value)
    return values


class _Return(Exception):
    """An internal control-flow signal. Programs cannot catch or create exceptions."""


class _Drawing:
    def __init__(self, primitives: Mapping[str, Callable], cancelled: Callable[[], bool]):
        self.primitives = primitives
        self.cancelled = cancelled
        self.end = time.monotonic() + MAX_SECONDS
        self.steps = 0
        self.globals: dict = {"pi": math.pi, "tau": math.tau}
        self.functions: dict[str, ast.FunctionDef] = {}
        self.depth = 0
        self.line = 1

    def tick(self, node: ast.AST) -> None:
        self.line = node.lineno
        self.steps += 1
        if self.steps > MAX_STEPS:
            raise ValueError("建筑程序超出运算预算")
        if self.steps == 1 or self.steps % 256 == 0:
            if self.cancelled() or time.monotonic() > self.end:
                raise ValueError("建筑程序已取消或超时")

    def assign(self, node: ast.expr, value: Any, scope: dict) -> None:
        if isinstance(node, ast.Name):
            if node.id not in scope and len(scope) >= 128:
                raise ValueError("当前作用域变量过多")
            scope[node.id] = value
        elif isinstance(node, (ast.List, ast.Tuple)) and type(value) is list:
            for target, item in zip(node.elts, value, strict=True):
                self.assign(target, item, scope)
        else:
            raise ValueError("仅支持普通变量或等长拆包赋值")

    def statements(self, nodes: list[ast.stmt], scope: dict) -> None:
        for node in nodes:
            self.tick(node)
            if isinstance(node, ast.Assign) and len(node.targets) == 1:
                self.assign(node.targets[0], self.expr(node.value, scope), scope)
            elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
                self.assign(node.target, self.binary(node.target, node, scope), scope)
            elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
                self.invoke(node.value, scope)
            elif isinstance(node, ast.If):
                self.statements(node.body if self.expr(node.test, scope) else node.orelse, scope)
            elif isinstance(node, ast.For) and not node.orelse:
                seq = node.iter
                if (
                    isinstance(seq, ast.Call)
                    and isinstance(seq.func, ast.Name)
                    and (seq.func.id == "range" and not seq.keywords and 1 <= len(seq.args) <= 3)
                ):
                    items = range(*(self.expr(a, scope) for a in seq.args))
                else:
                    items = self.expr(seq, scope)
                if type(items) not in (range, list) or len(items) > 65536:
                    raise ValueError("for 仅接受长度不超过 65536 的 range 或短数组")
                for item in items:
                    self.assign(node.target, item, scope)
                    self.statements(node.body, scope)
            elif isinstance(node, ast.FunctionDef) and scope is self.globals:
                args = node.args
                names = [p.arg for p in args.args]
                if (
                    node.decorator_list
                    or node.type_params
                    or node.returns
                    or args.posonlyargs
                    or args.vararg
                    or args.kwarg
                    or args.kwonlyargs
                    or len(names) > 16
                    or len(names) != len(set(names))
                    or any(p.annotation for p in args.args)
                ):
                    raise ValueError("构件函数最多 16 个普通参数，禁止装饰器和注解")
                self.functions[node.name] = node
            elif isinstance(node, ast.Return) and self.depth:
                raise _Return(self.expr(node.value, scope) if node.value else None)
            else:
                raise ValueError("只支持赋值、函数、if、for 和绘制调用")

    def binary(self, left: ast.expr, node: ast.BinOp | ast.AugAssign, scope: dict) -> Any:
        a, b = (
            self.expr(left, scope),
            self.expr(node.value if isinstance(node, ast.AugAssign) else node.right, scope),
        )
        op = type(node.op)
        if op is ast.Add and type(a) is str and type(b) is str:
            return _scalar(a + b)
        a, b = _number(a), _number(b)
        if op not in _NUMERIC or op is ast.Pow and (type(b) is not int or abs(b) > 8):
            raise ValueError("不支持该运算，幂指数须为 -8 至 8 的整数")
        return _number(_NUMERIC[op](a, b))

    def expr(self, node: ast.expr, scope: dict) -> Any:
        self.tick(node)
        if isinstance(node, ast.Constant):
            return _scalar(node.value)
        if isinstance(node, ast.Name):
            if node.id not in scope and node.id not in self.globals:
                raise ValueError(f"变量 {node.id} 未定义")
            return scope.get(node.id, self.globals.get(node.id))
        if isinstance(node, (ast.List, ast.Tuple)):
            return _vector([self.expr(v, scope) for v in node.elts])
        if isinstance(node, ast.Subscript):
            value = self.expr(node.value, scope)
            index = self.expr(node.slice, scope)
            if type(value) is list and type(index) is int:
                return value[index]
        if isinstance(node, ast.UnaryOp):
            value = self.expr(node.operand, scope)
            if isinstance(node.op, ast.Not):
                return not value
            if isinstance(node.op, (ast.UAdd, ast.USub)):
                return _number(value) * (-1 if isinstance(node.op, ast.USub) else 1)
        if isinstance(node, ast.BinOp):
            return self.binary(node.left, node, scope)
        if isinstance(node, ast.IfExp):
            return self.expr(node.body if self.expr(node.test, scope) else node.orelse, scope)
        if isinstance(node, ast.BoolOp):
            for child in node.values:
                value = self.expr(child, scope)
                if bool(value) == isinstance(node.op, ast.Or):
                    return value
            return value
        if isinstance(node, ast.Compare):
            a = _scalar(self.expr(node.left, scope))
            for op, other in zip(node.ops, node.comparators, strict=True):
                b = _scalar(self.expr(other, scope))
                if type(op) not in _COMPARE:
                    raise ValueError("仅支持标量大小及相等比较")
                if not _COMPARE[type(op)](a, b):
                    return False
                a = b
            return True
        if isinstance(node, ast.Call):
            value = self.invoke(node, scope)
            if value is not None:
                return value
        raise ValueError("不支持该表达式，禁止属性访问和动态函数")

    def invoke(self, node: ast.Call, scope: dict) -> Any:
        if not isinstance(node.func, ast.Name) or len(node.args) + len(node.keywords) > 24:
            raise ValueError("只支持直接调用 SDK 或构件函数，最多 24 个参数")
        name = node.func.id
        args = [self.expr(a, scope) for a in node.args]
        kwargs = {k.arg: self.expr(k.value, scope) for k in node.keywords}
        if None in kwargs or len(kwargs) != len(node.keywords):
            raise ValueError("禁止参数展开或重复关键字")
        if name in self.primitives:
            self.primitives[name](*args, **kwargs)
            return None
        if name in _FUNCTIONS and not kwargs:
            if name == "round" and len(args) == 2 and abs(_number(args[1])) > 8:
                raise ValueError("round 精度限 -8 至 8 位")
            return _number(_FUNCTIONS[name](*map(_number, args)))
        if name == "str" and len(args) == 1 and not kwargs:
            return str(_scalar(args[0]))
        if name == "len" and len(args) == 1 and type(args[0]) is list and not kwargs:
            return len(args[0])
        fn = self.functions.get(name)
        if not fn or self.depth >= 12:
            raise ValueError(f"函数 {name} 未开放或超过 12 层调用限制")
        names = [p.arg for p in fn.args.args]
        if len(args) > len(names) or kwargs.keys() - set(names[len(args) :]):
            raise ValueError("构件函数参数不匹配")
        local = dict(zip(names, args, strict=False)) | kwargs
        self.depth += 1
        try:
            for key, value in zip(reversed(names), reversed(fn.args.defaults), strict=False):
                if key not in local:
                    local[key] = self.expr(value, self.globals)
            if len(local) != len(names):
                raise ValueError("缺少构件函数参数")
            self.statements(fn.body, local)
        except _Return as done:
            return done.args[0]
        finally:
            self.depth -= 1
        return None


def interpret(
    source: str, primitives: Mapping[str, Callable], cancelled: Callable[[], bool]
) -> int:
    """Dispatch only statically supplied, write-only drawing primitives."""
    machine = _Drawing(primitives, cancelled)
    tree = _parse(source)
    try:
        machine.statements(tree.body, machine.globals)
    except ValueError as exc:
        raise ValueError(f"第 {machine.line} 行 · {str(exc)[:150]}") from None
    except (TypeError, IndexError, ArithmeticError, RecursionError):
        raise ValueError(f"第 {machine.line} 行 · 参数、索引、数值或嵌套深度无效") from None
    return machine.steps
