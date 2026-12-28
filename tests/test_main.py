from __future__ import annotations

import pathlib

from astropy.io import fits
from lvmcam import __version__
from lvmcam.actor import LVMCamActor

from .simulator import HEIGHT, WIDTH, Network


async def run(actor: LVMCamActor, command_string: str):
    """Runs a command and returns it with the bodies of its replies."""

    actor.mock_replies.clear()

    command = await actor.invoke_mock_command(command_string)
    await command

    return command, [dict(reply) for reply in actor.mock_replies]


async def test_actor(actor: LVMCamActor, network: Network, tmp_path: pathlib.Path):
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
        assert hdus["RAW"].header["TELESCOP"] == "test"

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
