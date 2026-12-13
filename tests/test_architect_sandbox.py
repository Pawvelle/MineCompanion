"""Tests of the data interpreter. No real model, shell or game client is invoked."""

import builtins

import pytest

from companion.architect import sandbox
from companion.architect.sdk import SDK_NOTES, compile_program


@pytest.mark.parametrize(
    "source",
    [
        "import os",
        "from os import environ",
        "__import__('os')",
        "secret = globals()",
        "x = (1).__class__",
        "x = put.__globals__",
        "x = getattr(put, 'abc')",
        "open('/etc/passwd')",
        "eval('1+1')",
        "exec('1+1')",
        "print('test')",
        "with open('abc') as f:\n    x = 1",
        "while True:\n    x = 1",
        "x = [i for i in range(10)]",
        "x = ('a' for i in range(10))",
        "a = [1]\na[0] = a",
        "f = lambda: 1",
        "x = f'{pi}'",
        "x = '%90000000s' % 'a'",
        "x = 'x' * 999999",
        "x = [1] * 999999",
        "x = 2**99999999",
        "x = round(1,-99999999)",
        "x = 1e500",
        "x = 9j",
        "x = 1/0",
        "x = 10 << 1024",
        "x = 'a'\nfor i in range(100):\n    x += x",
        "a = [1]\nfor i in range(100):\n    a = [a,a]",
        "for i in range(99999999):\n    x = 1",
        "def loop():\n    loop()\nloop()",
        "def loop(x=loop()):\n    return x\na=loop()",
        "x = " + "-" * 3500 + "1",
        "a = " + "(" * 25 + "2" + ")" * 25,
        "a = " + "0x" + "f" * 256,
        "a = " + "0" * (48 * 1024),
    ],
)
def test_reject_unsupported_or_unbounded(source):
    with pytest.raises(ValueError):
        compile_program("试验", source + "\nput('test',0,0,0,'stone')")


def test_no_python_execution_or_inherited_secrets(monkeypatch, tmp_path):
    marker = tmp_path / "marker"
    monkeypatch.setenv("BUILDING_SECRET", "TEST_SECRET_VALUE")

    def forbidden(*args, **kwargs):
        pytest.fail("drawing reached a Python execution primitive")

    with monkeypatch.context() as patch:
        patch.setattr(builtins, "exec", forbidden)
        patch.setattr(builtins, "eval", forbidden)
        assert compile_program("台座", "put('pad',0,0,0,'stone')").blueprint.size == (1, 1, 1)
        with pytest.raises(ValueError) as error:
            compile_program("设备", f"open('{marker}','w').write(BUILDING_SECRET)")
        assert "TEST_SECRET_VALUE" not in str(error.value)
    assert not marker.exists()


def test_operation_time_and_cancellation_limits(monkeypatch):
    with pytest.raises(ValueError, match="取消"):
        compile_program("台座", SDK_NOTES["example"], cancelled=lambda: True)
    monkeypatch.setattr(sandbox, "MAX_SECONDS", 0)
    with pytest.raises(ValueError, match="超时"):
        compile_program("台座", SDK_NOTES["example"])
    monkeypatch.setattr(sandbox, "MAX_SECONDS", 10)
    monkeypatch.setattr(sandbox, "MAX_STEPS", 300)
    with pytest.raises(ValueError, match="运算预算"):
        compile_program("台座", "for i in range(60000):\n    a = i")
