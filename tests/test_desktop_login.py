"""Synthetic Bridge pipe, no Microsoft sign-in or real credentials."""

import asyncio
from types import SimpleNamespace

from companion.controller import ApplicationController
from companion.processes import drain


async def test_device_code_is_transient_and_not_in_logs(capsys):
    pipe = asyncio.StreamReader()
    pipe.feed_data(b"MC_DEVICE TEST1234\nMC_DEVICE https://example.invalid\nprivate\n")
    pipe.feed_eof()
    controller = ApplicationController()
    shown = []
    controller.device_prompt = shown.append
    await drain(SimpleNamespace(stdout=pipe), controller._device_login)
    assert shown == ["TEST1234"]
    assert controller.get_status().auth == "device_login"
    assert "TEST1234" not in repr((controller.get_status(), controller.get_logs()))
    assert not capsys.readouterr().err
