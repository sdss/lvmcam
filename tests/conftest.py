# encoding: utf-8
#
# conftest.py

"""Fixtures to run the actor and the cameras without any hardware or network."""

from __future__ import annotations

import asyncio
import os
import socket
from types import SimpleNamespace
from unittest import mock

from typing import TYPE_CHECKING, Any

import gi
import gi.repository
import pytest


try:
    gi.require_version("Aravis", "0.8")
except ValueError:
    # Aravis is not installed. The tests do not connect to real cameras.
    gi.require_version = mock.MagicMock()
    setattr(gi.repository, "Aravis", mock.MagicMock())

import clu.testing
from clu.actor import AMQPBaseActor
from sdsstools import read_yaml_file

from lvmcam.actor import LVMCamActor
from lvmcam.camera import BlackflyCamera, BlackflyCameraSystem

from .simulator import Network


if TYPE_CHECKING:
    import pathlib


@pytest.fixture(autouse=True)
def block_network(monkeypatch: pytest.MonkeyPatch):
    """Fails if a test tries to connect to anything outside this process."""

    def fail(self: socket.socket, address: Any):
        raise RuntimeError(f"Tried to connect to {address} during the tests.")

    monkeypatch.setattr(socket.socket, "connect", fail)
    monkeypatch.setattr(socket.socket, "connect_ex", fail)


@pytest.fixture(autouse=True)
def network(monkeypatch: pytest.MonkeyPatch) -> Network:
    """Replaces Aravis with a simulated network of cameras."""

    network = Network()
    aravis = SimpleNamespace(Camera=SimpleNamespace(new=network.new))
    monkeypatch.setattr("lvmcam.camera.Aravis", aravis)

    return network


@pytest.fixture(autouse=True)
def sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Makes `asyncio.sleep` advance the time of the event loop without waiting.

    The timeouts (e.g., ``asyncio.wait_for``) expire as they would in real time.
    Returns the list of times that have been waited.
    """

    sleeps: list[float] = []
    real_sleep = asyncio.sleep

    async def sleep(delay: float, result: Any = None) -> Any:
        if delay > 0:
            sleeps.append(delay)
            loop = asyncio.get_running_loop()
            now = loop.time
            monkeypatch.setattr(loop, "time", lambda: now() + delay)

        # Allow the timers that have expired to run.
        for _ in range(3):
            await real_sleep(0)
        return result

    monkeypatch.setattr(asyncio, "sleep", sleep)

    return sleeps


@pytest.fixture()
def test_config(tmp_path: pathlib.Path) -> dict[str, Any]:
    config = read_yaml_file(os.path.join(os.path.dirname(__file__), "config.yaml"))
    config["dirname"] = str(tmp_path)

    return config


@pytest.fixture()
async def make_actor(monkeypatch: pytest.MonkeyPatch, mocker):
    """Returns a function to start an actor with a given configuration."""

    mocker.patch.object(AMQPBaseActor, "start")

    actors: list[Any] = []

    async def make_actor(config: dict[str, Any]):
        actor = LVMCamActor.from_config(config)
        mocker.patch.object(actor, "send_command")
        await actor.start()

        actors.append(await clu.testing.setup_test_actor(actor))
        return actors[-1]

    yield make_actor

    for actor in actors:
        actor.mock_replies.clear()
        await actor.stop()


@pytest.fixture()
async def actor(make_actor, test_config: dict[str, Any]):
    return await make_actor(test_config)


@pytest.fixture()
async def camera_system() -> BlackflyCameraSystem:
    """A camera system with two cameras, without an actor."""

    params = {"ip": "127.0.0.1", "pixsize": 9.0, "flen": 1839.8}
    config = {name: {"name": name, "uid": name, **params} for name in ["east", "west"]}

    system = BlackflyCameraSystem(camera_class=BlackflyCamera, camera_config=config)
    for name in config:
        await system.add_camera(name=name)

    return system


@pytest.fixture()
async def camera(camera_system: BlackflyCameraSystem):
    return camera_system.get_camera("east")
