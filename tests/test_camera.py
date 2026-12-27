#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# @Author: José Sánchez-Gallego (gallegoj@uw.edu)
# @Date: 2026-12-27
# @Filename: test_camera.py
# @License: BSD 3-clause (http://www.opensource.org/licenses/BSD-3-Clause)

"""Tests for the camera class using a simulated Aravis camera."""

from __future__ import annotations

from types import SimpleNamespace

import numpy
import pytest
from lvmcam.actor.commands.reconnect import reconnect
from lvmcam.camera import BlackflyCamera, BlackflyCameraSystem

from basecam import ExposureError


WIDTH, HEIGHT = 16, 10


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


@pytest.fixture()
def network():
    return Network()


@pytest.fixture()
async def camera_system(monkeypatch, network: Network):
    aravis = SimpleNamespace(Camera=SimpleNamespace(new=network.new))
    monkeypatch.setattr("lvmcam.camera.Aravis", aravis)

    params = {"ip": "127.0.0.1", "pixsize": 9.0, "flen": 1839.8}
    config = {name: {"name": name, "uid": name, **params} for name in ["east", "west"]}

    system = BlackflyCameraSystem(
        camera_class=BlackflyCamera,
        camera_config=config,
    )
    for name in config:
        await system.add_camera(name=name)

    return system


@pytest.fixture()
async def camera(camera_system):
    return camera_system.get_camera("east")


async def test_expose(camera, network: Network):
    exposure = await camera.expose(0.1)

    assert exposure.data.shape == (HEIGHT, WIDTH)
    assert (exposure.data == 7).all()
    assert camera.temperature == 21.5
    assert camera.camera_state == "idle"
    assert len(network.connections) == 2  # One per camera


async def test_expose_retry(camera, network: Network):
    """If the exposure fails it reconnects, and returns the new image."""

    connection = camera.cam
    network.fail_acquisitions = 1

    obstimes = []
    grab_frame = camera._expose_grabFrame

    async def _expose_grabFrame(exposure, **kwargs):
        obstimes.append(exposure.obstime)
        return await grab_frame(exposure, **kwargs)

    camera._expose_grabFrame = _expose_grabFrame
    exposure = await camera.expose(0.1)

    assert camera.cam is not connection
    assert exposure.data.shape == (HEIGHT, WIDTH)
    assert (exposure.data == 7).all()
    assert camera.camera_state == "idle"

    # The time is that of the exposure that was read, not the one that failed.
    assert len(obstimes) == 2
    assert exposure.obstime == obstimes[1] > obstimes[0]


async def test_expose_retry_fails(camera, network: Network):
    network.fail_acquisitions = 2

    with pytest.raises(ExposureError, match="Camera failed to expose with error"):
        await camera.expose(0.1)

    assert camera.camera_state == "idle"


async def test_disconnect_not_responding(camera):
    """A camera that is not on the network can be disconnected."""

    camera.cam.alive = False
    assert await camera.disconnect()
    assert camera.cam is None


async def test_reconnect_command(camera_system, network: Network, mocker):
    """All the cameras are reconnected even if one was not responding."""

    camera_system.get_camera("east").cam.alive = False
    mocker.patch.object(BlackflyCamera, "fits_model", mocker.MagicMock())

    command = mocker.MagicMock()
    command.actor.camera_system = camera_system
    await reconnect.callback(command)

    command.error.assert_not_called()
    command.finish.assert_called_once()

    assert len(network.connections) == 4
    for name in ["east", "west"]:
        assert camera_system.get_camera(name).cam in network.connections[2:]
