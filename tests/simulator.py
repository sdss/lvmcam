#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# @Author: José Sánchez-Gallego (gallegoj@uw.edu)
# @Date: 2026-12-27
# @Filename: simulator.py
# @License: BSD 3-clause (http://www.opensource.org/licenses/BSD-3-Clause)

"""Simulated Aravis cameras, and helpers to command the actor."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from typing import TYPE_CHECKING, Any, cast

import numpy
from astropy.time import Time

from lvmcam.actor import LVMCamActor
from lvmcam.camera import BlackflyCamera


if TYPE_CHECKING:
    from clu import Command
    from clu.client import AMQPReply
    from clu.testing import MockReplyList


WIDTH, HEIGHT = 16, 10


class MockedLVMCamActor(LVMCamActor):
    """The type of the actor after calling `clu.testing.setup_test_actor`."""

    invoke_mock_command: Any
    mock_replies: MockReplyList


def get_camera(actor: LVMCamActor, name: str) -> BlackflyCamera:
    """Returns a camera of the actor."""

    return cast(BlackflyCamera, actor.camera_system.get_camera(name))


async def run(
    actor: MockedLVMCamActor,
    command_string: str,
) -> tuple[Command, list[dict[str, Any]]]:
    """Runs a command and returns it with the bodies of its replies."""

    actor.mock_replies.clear()

    command = await actor.invoke_mock_command(command_string)
    # A command that never finishes must fail the test and not block it.
    await asyncio.wait_for(command, timeout=30)

    return command, [dict(reply) for reply in actor.mock_replies]


def get_values(replies: list[dict[str, Any]], keyword: str) -> list[Any]:
    """Returns all the values of a keyword."""

    return [reply[keyword] for reply in replies if keyword in reply]


def get_reply(sender: str | None, **body: Any) -> AMQPReply:
    """Returns a reply from another actor."""

    return cast("AMQPReply", SimpleNamespace(sender=sender, body=body))


async def expose(actor: MockedLVMCamActor, args: str = "east 0.1") -> str:
    """Exposes a camera and returns the path to the image."""

    command, replies = await run(actor, f"expose {args}")
    assert command.status.did_succeed, replies

    return get_values(replies, "filename")[0]["filename"]


class FakeAravisCamera:
    """The part of ``Aravis.Camera`` that is used by ``BlackflyCamera``.

    The errors are not of the same type as those of Aravis, ``GLib.Error``.
    """

    def __init__(self, network: Network, ip: str):
        self.network = network
        self.ip = ip
        self.alive = True

        #: Value of each parameter, and all the calls that changed one, in order.
        self.params: dict[str, Any] = {}
        self.calls: list[tuple[Any, ...]] = []

        self.binning = (1, 1)
        self.gain = 0.0
        self.stopped = False

    def _check(self):
        if not self.alive:
            raise RuntimeError("arv-device-error-quark: write_register timeout (5)")

    def _set(self, name: str, *args: Any):
        self._check()
        if {name, args[0]} & self.network.fail_settings:
            raise RuntimeError(f"arv-device-error-quark: {name} not writable (3)")

        self.calls.append((name, *args))

    @property
    def size(self) -> tuple[int, int]:
        """The width and height of the image."""

        return WIDTH // self.binning[0], HEIGHT // self.binning[1]

    def acquisition(self, timeout: int):
        self._check()
        self.network.acquisitions.append(Time.now())
        self.calls.append(("acquisition", timeout))

        if self.network.fail_acquisitions > 0:
            self.network.fail_acquisitions -= 1
            self.alive = False  # This connection does not work any more.
            self._check()

        if self.network.timeouts > 0:
            self.network.timeouts -= 1
            return None

        width, height = self.size
        data = numpy.full(width * height, 7, dtype=numpy.uint16)
        data[0] = 1  # First pixel of the first row, to check the orientation.

        region = SimpleNamespace(width=width, height=height)
        if self.network.empty_buffers > 0:
            self.network.empty_buffers -= 1
            region = SimpleNamespace(width=0, height=0)

        return SimpleNamespace(
            get_image_region=lambda: region,
            get_data=lambda: data.tobytes(),
        )

    def stop_acquisition(self):
        self._check()
        self.stopped = True

    def get_float(self, name: str) -> float:
        self._check()
        assert name == "DeviceTemperature"
        return 21.5

    def get_boolean(self, name: str) -> bool:
        self._check()
        return self.params.get(name, False)

    def get_model_name(self) -> str:
        return "Blackfly"

    def get_binning(self) -> tuple[int, int]:
        self._check()
        return self.binning

    def get_width_bounds(self):
        self._check()
        return SimpleNamespace(min=1, max=self.size[0])

    def get_height_bounds(self):
        self._check()
        return SimpleNamespace(min=1, max=self.size[1])

    def get_gain(self) -> float:
        self._check()
        return self.gain

    def get_gain_bounds(self) -> tuple[float, float]:
        return (0, 10)

    def set_binning(self, hbin: int, vbin: int):
        self._set("binning", hbin, vbin)
        self.binning = (hbin, vbin)

    def set_gain(self, gain: float):
        self._set("gain", gain)
        self.gain = gain

    def set_gain_auto(self, auto: int):
        self._set("gain_auto", auto)

    def set_exposure_time(self, exposure_time: int):
        self._set("exposure_time", exposure_time)

    def set_exposure_time_auto(self, auto: int):
        self._set("exposure_time_auto", auto)

    def set_pixel_format(self, pixel_format: int):
        self._set("pixel_format", pixel_format)

    def set_region(self, x0: int, y0: int, width: int, height: int):
        self._set("region", x0, y0, width, height)

    def _set_param(self, name: str, value: Any):
        self._set("param", name, value)
        self.params[name] = value

    set_boolean = set_integer = set_float = set_string = _set_param


class Network:
    """The connections to the cameras."""

    def __init__(self):
        self.connections: list[FakeAravisCamera] = []

        #: Time at which each acquisition began.
        self.acquisitions: list[Time] = []

        #: Number of acquisitions that raise an error, time out, or are empty.
        self.fail_acquisitions: int = 0
        self.timeouts: int = 0
        self.empty_buffers: int = 0

        #: Names of the settings, or GenICam parameters, that cannot be changed.
        self.fail_settings: set[Any] = set()

        #: Addresses that do not respond, or all of them if the network is down.
        self.offline: set[str] = set()
        self.down: bool = False

    def new(self, ip: str) -> FakeAravisCamera:
        if self.down or ip in self.offline:
            raise RuntimeError("arv-device-error-quark: Can't connect to device (6)")

        self.connections.append(FakeAravisCamera(self, ip))
        return self.connections[-1]


def get_connection(camera: BlackflyCamera) -> FakeAravisCamera:
    """Returns the simulated Aravis camera that a camera is using."""

    assert isinstance(camera.cam, FakeAravisCamera)
    return camera.cam
