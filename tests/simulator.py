#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# @Author: José Sánchez-Gallego (gallegoj@uw.edu)
# @Date: 2026-12-27
# @Filename: simulator.py
# @License: BSD 3-clause (http://www.opensource.org/licenses/BSD-3-Clause)

"""A simulated Aravis camera."""

from __future__ import annotations

from types import SimpleNamespace

from typing import TYPE_CHECKING, Any, cast

import numpy

from lvmcam.actor import LVMCamActor
from lvmcam.camera import BlackflyCamera


if TYPE_CHECKING:
    from clu.testing import MockReplyList


WIDTH, HEIGHT = 16, 10


class MockedLVMCamActor(LVMCamActor):
    """The type of the actor after calling `clu.testing.setup_test_actor`."""

    invoke_mock_command: Any
    mock_replies: MockReplyList


def get_camera(actor: LVMCamActor, name: str) -> BlackflyCamera:
    """Returns a camera of the actor."""

    return cast(BlackflyCamera, actor.camera_system.get_camera(name))


class FakeAravisCamera:
    """The part of ``Aravis.Camera`` that is used by ``BlackflyCamera``."""

    def __init__(self, network: Network):
        self.network = network
        self.alive = True

    def _check(self):
        if not self.alive:
            raise RuntimeError("arv-device-error-quark: write_register timeout (5)")

    def acquisition(self, timeout: int):
        self._check()
        if self.network.fail_acquisitions > 0:
            self.network.fail_acquisitions -= 1
            self.alive = False  # This connection does not work any more.
            self._check()

        data = numpy.full(WIDTH * HEIGHT, 7, dtype=numpy.uint16).tobytes()
        region = SimpleNamespace(width=WIDTH, height=HEIGHT)
        return SimpleNamespace(get_image_region=lambda: region, get_data=lambda: data)

    def stop_acquisition(self):
        self._check()

    def get_float(self, name: str):
        self._check()
        return 21.5

    def get_model_name(self):
        return "Blackfly"

    def get_binning(self):
        return (1, 1)

    def get_width_bounds(self):
        return SimpleNamespace(min=1, max=WIDTH)

    def get_height_bounds(self):
        return SimpleNamespace(min=1, max=HEIGHT)

    def get_gain_bounds(self):
        return (0, 10)

    def __getattr__(self, name: str):
        if name.startswith("set_"):
            return lambda *args: self._check()
        raise AttributeError(name)


class Network:
    """The connections to the cameras."""

    def __init__(self):
        self.connections: list[FakeAravisCamera] = []
        self.fail_acquisitions: int = 0
        self.down: bool = False

    def new(self, ip: str):
        if self.down:
            raise RuntimeError("arv-device-error-quark: Can't connect to device (6)")

        self.connections.append(FakeAravisCamera(self))
        return self.connections[-1]
