from __future__ import annotations

import asyncio
import pathlib

from astropy.io import fits

from basecam.models import basic_header_model

from lvmcam import __version__

from .simulator import HEIGHT, WIDTH, MockedLVMCamActor, Network, get_camera


async def run(actor: MockedLVMCamActor, command_string: str):
    """Runs a command and returns it with the bodies of its replies."""

    actor.mock_replies.clear()

    command = await actor.invoke_mock_command(command_string)
    await command

    return command, [dict(reply) for reply in actor.mock_replies]


async def test_actor(
    actor: MockedLVMCamActor, network: Network, tmp_path: pathlib.Path
):
    command, replies = await run(actor, "--help")
    assert command.status.did_succeed
    assert any("help" in reply for reply in replies)

    command, replies = await run(actor, "ping")
    assert command.status.did_succeed
    assert {"text": "Pong."} in replies

    command, replies = await run(actor, "version")
    assert command.status.did_succeed
    assert {"version": __version__} in replies

    command, replies = await run(actor, "status")
    assert command.status.did_succeed
    status = [reply["status"] for reply in replies if "status" in reply]
    assert [camera["camera"] for camera in status] == ["east", "west"]
    assert all(camera["camera_state"] == "idle" for camera in status)
    assert all(camera["temperature"] == 21.5 for camera in status)

    command, _ = await run(actor, "status bad_camera")
    assert command.status.did_fail

    command, replies = await run(actor, "expose east 0.1")
    assert command.status.did_succeed
    files = [reply["filename"] for reply in replies if "filename" in reply]
    assert [file["camera"] for file in files] == ["east"]

    path = pathlib.Path(files[0]["filename"])
    assert path.parent.samefile(tmp_path)
    with fits.open(path) as hdus:
        assert hdus["RAW"].data.shape == (HEIGHT, WIDTH)
        assert (hdus["RAW"].data == 7).all()
        header = hdus["RAW"].header
        assert header["TELESCOP"] == "test"
        assert header["CAMNAME"] == "east"
        assert header["CAMUID"] == "1"
        assert header["CTYPE1"] == "RA---TAN"
        assert hdus["PROC"].header["WCSMODE"] == "none"
    with fits.open(path, disable_image_compression=True) as hdus:
        assert "CHECKSUM" in hdus["RAW"].header

    # Fail the initial exposure and the one after reconnecting the camera.
    network.fail_acquisitions = 2
    command, replies = await run(actor, "expose east 0.1")
    assert command.status.did_fail
    assert not any("filename" in reply for reply in replies)

    n_connections = len(network.connections)
    command, _ = await run(actor, "reconnect")
    assert command.status.did_succeed
    assert len(network.connections) == n_connections + 2

    command, _ = await run(actor, "status")
    assert command.status.did_succeed


async def test_header_nan(actor: MockedLVMCamActor):
    """The image is written even if a scraped value is not available."""

    actor.scraper_data["bentempi"] = float("nan")

    command, replies = await run(actor, "expose east 0.1")
    assert command.status.did_succeed

    path = [reply["filename"]["filename"] for reply in replies if "filename" in reply]
    assert fits.getheader(path[0], "RAW")["BENTEMPI"] == "nan"


def test_header_model_not_modified(actor: MockedLVMCamActor):
    assert "TELESCOP" not in [row[0] for row in basic_header_model.describe()]


async def test_camera_not_responding(actor: MockedLVMCamActor, network: Network):
    """A camera that is not on the network does not affect the other one."""

    get_camera(actor, "east").cam.alive = False
    network.down = True

    for _ in range(2):
        command, replies = await run(actor, "expose east west 0.1")
        assert command.status.did_fail
        files = [reply["filename"] for reply in replies if "filename" in reply]
        assert [file["camera"] for file in files] == ["west"]

    command, replies = await run(actor, "status")
    assert command.status.did_fail
    status = [reply["status"] for reply in replies if "status" in reply]
    assert [camera["camera"] for camera in status] == ["west"]

    # The camera is recovered without having to use the reconnect command.
    network.down = False
    command, _ = await run(actor, "expose east west 0.1")
    assert command.status.did_succeed


async def test_mixin_commands(actor: MockedLVMCamActor):
    command, replies = await run(actor, "temperature")
    assert command.status.did_succeed
    assert {"temperature": {"camera": "west", "ccd_temp": 21.5}} in replies

    command, _ = await asyncio.wait_for(run(actor, "temperature east 5"), 2)
    assert command.status.did_fail

    command, replies = await run(actor, "area")
    assert command.status.did_succeed
    assert {"area": {"camera": "east", "area": [1, WIDTH, 1, HEIGHT]}} in replies

    command, _ = await run(actor, "area east 1 5 1 5")
    assert command.status.did_fail


async def test_get_gain(actor: MockedLVMCamActor, mocker):
    """Reading the gain does not set the gain of the first camera in the others."""

    west = get_camera(actor, "west")
    west.camera_params["gain"] = 2
    set_gain = mocker.spy(west, "set_gain")

    command, replies = await run(actor, "gain")
    assert command.status.did_succeed
    assert {"east": {"gain": 5.0}, "west": {"gain": 2}} in replies
    set_gain.assert_not_called()
