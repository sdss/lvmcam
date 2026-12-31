#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# @Author: José Sánchez-Gallego (gallegoj@uw.edu)
# @Date: 2026-12-31
# @Filename: test_actor.py
# @License: BSD 3-clause (http://www.opensource.org/licenses/BSD-3-Clause)

"""Tests for the configuration of the actor, its commands, and the scraped data."""

from __future__ import annotations

import asyncio

from typing import TYPE_CHECKING, Any, cast

import pytest

from basecam.exceptions import CameraConnectionError

from lvmcam.actor.actor import mergedicts

from .markers import bug
from .simulator import (
    HEIGHT,
    WIDTH,
    MockedLVMCamActor,
    Network,
    expose,
    get_camera,
    get_connection,
    get_reply,
    get_values,
    run,
)


if TYPE_CHECKING:
    from pytest_mock import MockerFixture


def test_mergedicts():
    camera = {"ip": "127.0.0.1", "params": {"a": 1}}
    default = {"gain": 5.0, "params": {"b": 2}}

    expected = {"ip": "127.0.0.1", "gain": 5.0, "params": {"a": 1, "b": 2}}
    assert mergedicts(camera, default) == expected


def test_mergedicts_nested_defaults():
    default = {"genicam_params": {"int": {"BinningHorizontalMode": 1}}}
    merged = mergedicts({}, default)
    assert merged == default

    # The cameras do not share the default values.
    merged["genicam_params"]["int"]["BinningHorizontalMode"] = 0
    assert default["genicam_params"]["int"]["BinningHorizontalMode"] == 1


def test_mergedicts_camera_values():
    camera = {"gain": 1.0, "bool": {"ReverseY": False}}
    default = {"gain": 5.0, "bool": {"ReverseY": True}}
    assert mergedicts(camera, default) == {"gain": 1.0, "bool": {"ReverseY": False}}


async def test_start(actor: MockedLVMCamActor):
    assert [camera.name for camera in actor.camera_system.cameras] == ["east", "west"]

    east = get_camera(actor, "east")
    assert get_connection(east).ip == "127.0.0.1"
    assert get_connection(east).gain == 5.0  # From the default parameters.
    assert east.actor is actor


async def test_start_requests_status(actor: MockedLVMCamActor):
    """Asks for the status of the scraped actors to have the initial values."""

    send_command = cast(Any, actor.send_command)
    send_command.assert_called_once_with(
        "lvm.test.pwi",
        "status",
        internal=True,
        await_command=False,
    )


async def test_start_camera_offline(make_actor, test_config, network: Network):
    """The actor starts if a camera is offline, which can be connected later."""

    network.offline = {"127.0.0.1"}
    actor: MockedLVMCamActor = await make_actor(test_config)

    _, replies = await run(actor, "list")
    assert get_values(replies, "cameras") == [["west"]]

    command, replies = await run(actor, "reconnect")
    assert command.status.did_succeed  # See the errors to know if a camera failed.
    errors = get_values(replies, "error")
    assert len(errors) == 1
    # This text is used by lvmgort.
    assert "arv-device-error-quark" in errors[0]
    assert "Camera east failed connecting" in errors[0]

    network.offline = set()
    command, replies = await run(actor, "reconnect")
    assert command.status.did_succeed
    assert get_values(replies, "error") == []

    await expose(actor, "east west 0.1")


async def test_reconnect_offline(actor: MockedLVMCamActor, network: Network):
    """A camera that cannot be reconnected is not available until it is."""

    network.offline = {"127.0.0.1"}
    await run(actor, "reconnect")

    command, replies = await run(actor, "expose east 0.1")
    assert command.status.did_fail
    assert get_values(replies, "error") == []

    await expose(actor, "west 0.1")


async def test_reconnect_replies(actor: MockedLVMCamActor):
    _, replies = await run(actor, "reconnect")

    text = [value for value in get_values(replies, "text") if "'east'" in value]
    assert text == [
        "reconnecting camera 'east'",
        "camera 'east' was disconnected.",
    ]
    assert "Camera east connected" in get_values(replies, "text")


@pytest.mark.parametrize(
    "error, text",
    [
        (CameraConnectionError("busy"), "failed to disconnect"),
        (asyncio.TimeoutError(), "timed out"),
    ],
)
async def test_reconnect_disconnect_fails_warning(
    actor: MockedLVMCamActor,
    mocker: MockerFixture,
    error: Exception,
    text: str,
):
    east = get_camera(actor, "east")
    mocker.patch.object(east, "_disconnect_internal", side_effect=error)

    _, replies = await run(actor, "reconnect")
    assert any(text in value for value in get_values(replies, "text"))


@bug("The camera is not reconnected if it fails to disconnect, but it is reported so")
async def test_reconnect_disconnect_fails(
    actor: MockedLVMCamActor,
    mocker: MockerFixture,
):
    east = get_camera(actor, "east")
    connection = get_connection(east)
    error = CameraConnectionError("busy")
    mocker.patch.object(east, "_disconnect_internal", side_effect=error)

    await run(actor, "reconnect")
    assert get_connection(get_camera(actor, "east")) is not connection


async def test_gain_set(actor: MockedLVMCamActor):
    command, replies = await run(actor, "gain east 3")
    assert command.status.did_succeed
    assert {"east": {"gain": 3}} in replies
    assert get_connection(get_camera(actor, "east")).gain == 3
    assert get_connection(get_camera(actor, "west")).gain == 5

    command, _ = await run(actor, "gain 4")
    assert command.status.did_succeed
    assert get_connection(get_camera(actor, "east")).gain == 4
    assert get_connection(get_camera(actor, "west")).gain == 4


async def test_gain_bad_camera(actor: MockedLVMCamActor):
    command, _ = await run(actor, "gain center 3")
    assert command.status.did_fail


async def test_gain_fails(actor: MockedLVMCamActor, mocker: MockerFixture):
    """The errors in a camera do not affect the other one."""

    east = get_camera(actor, "east")
    mocker.patch.object(east, "set_gain", side_effect=AssertionError("bad gain"))

    command, replies = await run(actor, "gain 3")
    assert command.status.did_fail
    assert "failed to set gain for one or more cameras." in get_values(replies, "error")
    assert get_connection(get_camera(actor, "west")).gain == 3


@bug("The gain that is reported is always the one in the configuration")
async def test_gain_get_after_set(actor: MockedLVMCamActor):
    await run(actor, "gain 3")
    _, replies = await run(actor, "gain")
    assert {"east": {"gain": 3}, "west": {"gain": 3}} in replies


@bug("A gain of zero, automatic gain, is ignored")
async def test_gain_zero(actor: MockedLVMCamActor):
    command, _ = await run(actor, "gain east 0")
    assert command.status.did_succeed
    assert get_connection(get_camera(actor, "east")).calls[-1] == ("gain_auto", 1)


@bug("The gain of a single camera cannot be read, its name is taken as the gain")
async def test_gain_get_one_camera(actor: MockedLVMCamActor):
    command, replies = await run(actor, "gain east")
    assert command.status.did_succeed
    assert {"east": {"gain": 5.0}} in replies


@bug("The command succeeds, with the new gain, if the camera rejects it")
async def test_gain_rejected(actor: MockedLVMCamActor, network: Network):
    network.fail_settings = {"gain"}
    command, _ = await run(actor, "gain east 3")
    assert command.status.did_fail


@bug("The command never finishes if there is an unexpected error")
async def test_gain_unexpected_error(actor: MockedLVMCamActor, mocker: MockerFixture):
    east = get_camera(actor, "east")
    mocker.patch.object(east, "get_gain", side_effect=RuntimeError("no response"))

    command = await actor.invoke_mock_command("gain")
    for _ in range(20):
        await asyncio.sleep(0)
    assert command.done()


async def test_binning(actor: MockedLVMCamActor):
    command, replies = await run(actor, "binning east 2 2")
    assert command.status.did_succeed

    connection = get_connection(get_camera(actor, "east"))
    assert connection.binning == (2, 2)
    assert connection.calls[-1] == ("region", 0, 0, WIDTH // 2, HEIGHT // 2)

    _, replies = await run(actor, "binning")
    assert [value["horizontal"] for value in get_values(replies, "binning")] == [2, 1]


@bug("The command succeeds, with the new binning, if the camera rejects it")
async def test_binning_rejected(actor: MockedLVMCamActor, network: Network):
    network.fail_settings = {"binning"}
    command, _ = await run(actor, "binning east 2 2")
    assert command.status.did_fail


@bug("list --available returns the camera objects, which is not a valid reply")
async def test_list_available(actor: MockedLVMCamActor):
    _, replies = await run(actor, "list --available")
    assert get_values(replies, "error") == []


async def test_expose_keywords(actor: MockedLVMCamActor):
    """The keywords used by lvmguider to know the state and get the images."""

    _, replies = await run(actor, "expose east 0.5 --dark --num 12")

    states = get_values(replies, "exposure_state")
    assert [state["state"] for state in states][-1] == "idle"
    assert states[0]["state"] == "integrating"
    assert states[0]["image_type"] == "dark"
    assert states[0]["exposure_time"] == 0.5

    filename = get_values(replies, "filename")[0]
    assert filename["camera"] == "east"
    assert filename["filename"].endswith("/lvm.test.agcam.east_00000012.fits")


async def test_scraper(actor: MockedLVMCamActor):
    actor.config["scraper"] = {
        "lvm.test.pwi": {"ra": "ra_h", "axis0.position.degs": "axis0_position_d"},
        "lvm.test.foc": {"Position": "foc_dt"},
        "lvm.test.km": {"Position": "km_d"},
    }

    body = {"ra": 1.5, "axis0": {"position": {"degs": 3}, "other": 1}, "other": 1}
    reply = get_reply("lvm.test.pwi", **body)
    await actor.parse_actor_reply(reply)
    assert actor.scraper_data == {"ra_h": 1.5, "axis0_position_d": 3}
    assert reply.body == body  # Other callbacks receive the same reply.

    # The same keyword in different actors.
    await actor.parse_actor_reply(get_reply("lvm.test.foc", Position=10))
    await actor.parse_actor_reply(get_reply("lvm.test.km", Position=20))
    assert actor.scraper_data["foc_dt"] == 10
    assert actor.scraper_data["km_d"] == 20

    # Only the values in the reply are updated.
    await actor.parse_actor_reply(get_reply("lvm.test.pwi", ra=2))
    assert actor.scraper_data["ra_h"] == 2
    assert actor.scraper_data["axis0_position_d"] == 3


async def test_scraper_null_value(actor: MockedLVMCamActor):
    """The previous value is discarded. The other values do not change."""

    actor.scraper_data["km_d"] = 20

    await actor.parse_actor_reply(get_reply("lvm.test.pwi", ra_j2000_hours=1.5))
    assert actor.scraper_data == {"ra_h": 1.5, "km_d": 20}

    for _ in range(2):  # It may not have a previous value.
        await actor.parse_actor_reply(get_reply("lvm.test.pwi", ra_j2000_hours=None))
        assert actor.scraper_data == {"km_d": 20}


async def test_scraper_ignored(actor: MockedLVMCamActor):
    await actor.parse_actor_reply(get_reply("lvm.other.pwi", ra_j2000_hours=1))
    await actor.parse_actor_reply(get_reply(None, ra_j2000_hours=1))
    await actor.parse_actor_reply(get_reply("lvm.test.pwi"))
    assert actor.scraper_data == {}
