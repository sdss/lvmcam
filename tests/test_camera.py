#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# @Author: José Sánchez-Gallego (gallegoj@uw.edu)
# @Date: 2026-12-27
# @Filename: test_camera.py
# @License: BSD 3-clause (http://www.opensource.org/licenses/BSD-3-Clause)

"""Tests for the camera class using a simulated Aravis camera."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import numpy
import pytest

from basecam import CameraError, ExposureError

from lvmcam import __version__
from lvmcam.actor.commands.reconnect import reconnect
from lvmcam.camera import BlackflyCamera, BlackflyCameraSystem

from .markers import bug
from .simulator import HEIGHT, WIDTH, FakeAravisCamera, Network, get_connection


if TYPE_CHECKING:
    from pytest_mock import MockerFixture


async def test_expose(camera, network: Network):
    exposure = await camera.expose(0.1)

    assert exposure.data.shape == (HEIGHT, WIDTH)
    assert (exposure.data.flatten()[1:] == 7).all()
    assert camera.temperature == 21.5
    assert camera.camera_state == "idle"
    assert len(network.connections) == 2  # One per camera


async def test_expose_retry(camera, network: Network):
    """If the exposure fails it reconnects, and returns the new image."""

    connection = camera.cam
    network.fail_acquisitions = 1

    exposure = await camera.expose(0.1)

    assert camera.cam is not connection
    assert exposure.data.shape == (HEIGHT, WIDTH)
    assert (exposure.data.flatten()[1:] == 7).all()
    assert camera.camera_state == "idle"


async def test_expose_retry_fails(camera, network: Network):
    network.fail_acquisitions = 2

    with pytest.raises(ExposureError, match="Camera failed to expose with error"):
        await camera.expose(0.1)

    assert camera.camera_state == "idle"


async def test_expose_after_failed_reconnection(camera, network: Network):
    """A camera that could not be reconnected is tried again in the next exposure."""

    camera.cam.alive = False
    network.down = True
    with pytest.raises(ExposureError, match="Camera failed to expose with error"):
        await camera.expose(0.1)
    assert camera.connected  # Otherwise the actor rejects the next command.

    network.down = False
    exposure = await camera.expose(0.1)
    assert (exposure.data.flatten()[1:] == 7).all()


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
    assert reconnect.callback
    await reconnect.callback(command)

    command.error.assert_not_called()
    command.finish.assert_called_once()

    assert len(network.connections) == 4
    for name in ["east", "west"]:
        assert camera_system.get_camera(name).cam in network.connections[2:]


async def test_connect_configures_camera(camera: BlackflyCamera):
    """The values sent to the camera when it connects, and their order."""

    assert camera.cam_type == "Blackfly"
    assert camera.detector_size == (WIDTH, HEIGHT)
    assert camera.image_area == (0, 0, WIDTH, HEIGHT)

    assert get_connection(camera).calls == [
        ("binning", 1, 1),
        ("region", 0, 0, WIDTH, HEIGHT),
        ("gain_auto", 1),
        ("binning", 1, 1),
        ("region", 0, 0, WIDTH, HEIGHT),
        ("pixel_format", 0x01100007),  # Mono16
    ]


async def add_camera(system: BlackflyCameraSystem, **params: Any) -> BlackflyCamera:
    """Adds another camera to the camera system."""

    default: dict[str, Any]
    default = {
        "uid": "center",
        "ip": "127.0.0.3",
        "pixsize": 9.0,
        "flen": 1839.8,
    }
    camera = await system.add_camera(name="center", **{**default, **params})

    assert isinstance(camera, BlackflyCamera)
    return camera


async def test_connect_genicam_params(camera_system: BlackflyCameraSystem):
    camera = await add_camera(
        camera_system,
        genicam_params={
            "bool": {"ReverseX": False, "ReverseY": True},
            "int": {"BinningHorizontalMode": 1},
            "float": None,
            "string": {"PixelFormat": "Mono16"},
        },
    )

    # ReverseX already has that value, so it is not set.
    params = {"ReverseY": 1, "BinningHorizontalMode": 1, "PixelFormat": "Mono16"}
    assert get_connection(camera).params == params


async def test_connect_genicam_float(camera_system: BlackflyCameraSystem):
    camera = await add_camera(camera_system, genicam_params={"float": {"Gamma": 0.8}})
    assert get_connection(camera).params == {"Gamma": 0.8}


async def test_connect_genicam_param_fails(
    camera_system: BlackflyCameraSystem,
    network: Network,
):
    """A parameter that cannot be set does not affect the others."""

    names = {"bool": "B1", "int": "I1", "float": "F1", "string": "S1"}
    network.fail_settings = set(names.values())
    camera = await add_camera(
        camera_system,
        genicam_params={typ: {name: 1, "OK" + typ: 2} for typ, name in names.items()},
    )

    assert camera.connected
    assert set(get_connection(camera).params) == {"OK" + typ for typ in names}


async def test_connect_fails(camera_system: BlackflyCameraSystem, network: Network):
    network.offline = {"127.0.0.3"}

    with pytest.raises(Exception, match="Can't connect to device"):
        await add_camera(camera_system)

    assert camera_system.get_camera("center") is False


async def test_connect_retries_binning(
    camera_system: BlackflyCameraSystem,
    network: Network,
    sleeps: list[float],
    mocker: MockerFixture,
):
    """The camera may not accept the binning immediately after connecting."""

    set_region = FakeAravisCamera.set_region
    errors: list[Exception | None] = [RuntimeError("busy"), None, None]

    def fail_once(self: FakeAravisCamera, *args: int):
        if error := errors.pop(0):
            raise error
        set_region(self, *args)

    mocker.patch.object(FakeAravisCamera, "set_region", fail_once)

    camera = await add_camera(camera_system)
    assert camera.connected
    assert sleeps == [5.0]


@pytest.mark.parametrize("setting", ["binning", "gain"])
async def test_connect_setting_rejected(
    camera_system: BlackflyCameraSystem,
    network: Network,
    sleeps: list[float],
    setting: str,
):
    """A camera that rejects a setting is connected, without waiting."""

    network.fail_settings = {setting}
    camera = await add_camera(camera_system)
    assert camera.connected
    assert sleeps == []


async def test_reconnect_retries_binning(camera: BlackflyCamera, mocker: MockerFixture):
    set_region = FakeAravisCamera.set_region
    errors: list[Exception | None] = [RuntimeError("busy"), None, None]

    def fail_once(self: FakeAravisCamera, *args: int):
        if error := errors.pop(0):
            raise error
        set_region(self, *args)

    mocker.patch.object(FakeAravisCamera, "set_region", fail_once)

    await camera.reconnect()
    assert errors == []


@bug("The default value of the focal length causes a division by zero")
async def test_focal_length_not_defined(camera_system: BlackflyCameraSystem):
    params: dict[str, Any] = {"uid": "center", "ip": "127.0.0.3"}
    assert await camera_system.add_camera(name="center", **params)


async def test_pixel_scale(camera: BlackflyCamera):
    # 9 um at 1839.8 mm.
    assert camera.arcsec_per_pix == pytest.approx(0.009 / 1839.8 * 206264.806)
    assert camera.degperpix == pytest.approx(camera.arcsec_per_pix / 3600)


async def test_disconnect(camera: BlackflyCamera):
    """The acquisition is stopped, or the camera could be locked."""

    connection = get_connection(camera)
    await camera.disconnect()

    assert connection.stopped
    assert camera.cam is None
    assert not camera.connected


@pytest.mark.parametrize(
    "exptime, exptime_us, timeout_us",
    [(0.0, 0, 5000000), (0.1, 100000, 5200000), (5.0, 5000000, 15000000)],
)
async def test_expose_times(
    camera: BlackflyCamera,
    exptime: float,
    exptime_us: int,
    timeout_us: int,
):
    """Aravis uses microseconds."""

    connection = get_connection(camera)
    connection.calls.clear()

    exposure = await camera.expose(exptime)
    assert exposure.exptime == exptime
    assert connection.calls == [
        ("exposure_time_auto", 0),
        ("exposure_time", exptime_us),
        ("acquisition", timeout_us),
    ]


async def test_expose_data(camera: BlackflyCamera):
    """The data is stored in the order in which it is read, without flips."""

    exposure = await camera.expose(0.1)

    assert exposure.data is not None
    assert exposure.data.dtype == numpy.uint16
    assert exposure.data[0, 0] == 1
    assert (exposure.data == 7).sum() == WIDTH * HEIGHT - 1


async def test_expose_binning(camera: BlackflyCamera):
    await camera.set_binning(2, 1)
    assert camera.binning == [2, 1]
    assert await camera.get_binning() == [2, 1]
    assert await camera.get_image_area() == (1, WIDTH // 2, 1, HEIGHT)

    exposure = await camera.expose(0.1)
    assert exposure.data is not None
    assert exposure.data.shape == (HEIGHT, WIDTH // 2)


async def test_expose_state(camera: BlackflyCamera, mocker: MockerFixture):
    """The state is reported while exposing. lvmgort uses it before reconnecting."""

    states: list[str] = []
    acquisition = FakeAravisCamera.acquisition

    def _acquisition(self: FakeAravisCamera, timeout: int):
        states.append(camera.get_status(update=True)["camera_state"])
        return acquisition(self, timeout)

    mocker.patch.object(FakeAravisCamera, "acquisition", _acquisition)

    await camera.expose(0.1)
    assert states == ["exposing"]
    assert camera.get_status(update=True)["camera_state"] == "idle"


async def test_expose_state_write_fails(camera: BlackflyCamera, mocker: MockerFixture):
    mocker.patch("basecam.exposure.Exposure.write", side_effect=OSError("Disk full"))

    with pytest.raises(ExposureError, match="Disk full"):
        await camera.expose(0.1, write=True)

    assert camera.camera_state == "idle"


async def test_expose_empty_buffer(
    camera: BlackflyCamera,
    network: Network,
    sleeps: list[float],
):
    """Tries again without reconnecting the camera if the buffer is empty."""

    connection = get_connection(camera)
    network.empty_buffers = 3

    exposure = await camera.expose(0.1)
    assert exposure.data is not None
    assert len(network.acquisitions) == 4
    assert get_connection(camera) is connection
    assert sleeps.count(1) == 3


async def test_expose_empty_buffer_reconnects(camera: BlackflyCamera, network: Network):
    connection = get_connection(camera)
    network.empty_buffers = 4

    await camera.expose(0.1)
    assert len(network.acquisitions) == 5
    assert get_connection(camera) is not connection


async def test_expose_empty_buffer_fails(camera: BlackflyCamera, network: Network):
    network.empty_buffers = 100

    with pytest.raises(ExposureError, match="returned an empty buffer"):
        await camera.expose(0.1)
    assert len(network.acquisitions) == 8


@pytest.mark.parametrize("failure", [None, "empty_buffers", "fail_acquisitions"])
async def test_expose_obstime(
    camera: BlackflyCamera,
    network: Network,
    failure: str | None,
):
    """The time is that of the acquisition that returned the image."""

    if failure:
        setattr(network, failure, 1)

    exposure = await camera.expose(0.1)

    *failed, last = network.acquisitions
    assert len(failed) == (1 if failure else 0)
    assert all(time < exposure.obstime for time in failed)
    assert exposure.obstime <= last


async def test_expose_timeout(camera: BlackflyCamera, network: Network):
    network.timeouts = 1
    assert (await camera.expose(0.1)).data is not None

    network.timeouts = 2
    with pytest.raises(ExposureError, match=r"Exposing for 0.1 s failed. Timed out 5"):
        await camera.expose(0.1)


async def test_expose_without_temperature(camera: BlackflyCamera, network: Network):
    """The image is discarded and repeated if the temperature cannot be read."""

    get_connection(camera).get_float = lambda name: 1 / 0
    await camera.expose(0.1)
    assert len(network.acquisitions) == 2


async def test_reconnect_keeps_connected(camera: BlackflyCamera, network: Network):
    network.down = True
    with pytest.raises(Exception, match="Can't connect to device"):
        await camera.reconnect()
    assert camera.connected


async def test_set_gain(camera: BlackflyCamera):
    connection = get_connection(camera)
    connection.calls.clear()

    await camera.set_gain(5)
    assert connection.calls == [("gain_auto", 0), ("gain", 5)]
    assert camera.gain == 5

    connection.calls.clear()
    await camera.set_gain(0)
    assert connection.calls == [("gain_auto", 1)]


@pytest.mark.parametrize("gain, expected", [(99, 10), (-5, 0)])
async def test_set_gain_out_of_bounds(camera: BlackflyCamera, gain, expected):
    await camera.set_gain(gain)
    assert get_connection(camera).gain == expected


@bug("The gain in the header is the requested one and not the one of the camera")
async def test_set_gain_out_of_bounds_value(camera: BlackflyCamera):
    await camera.set_gain(99)
    assert camera.gain == get_connection(camera).gain


async def test_not_supported(camera: BlackflyCamera):
    with pytest.raises(CameraError, match="only full frame"):
        await camera.set_image_area((1, 5, 1, 5))
    with pytest.raises(CameraError, match="does not have a cooler"):
        await camera.set_temperature(0)


async def test_camera_system(camera_system: BlackflyCameraSystem):
    assert camera_system.__version__ == __version__


@bug("list_available_cameras() returns the camera objects")
async def test_list_available_cameras(camera_system: BlackflyCameraSystem):
    assert camera_system.list_available_cameras() == ["east", "west"]
