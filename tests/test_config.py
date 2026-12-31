#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# @Author: José Sánchez-Gallego (gallegoj@uw.edu)
# @Date: 2026-12-31
# @Filename: test_config.py
# @License: BSD 3-clause (http://www.opensource.org/licenses/BSD-3-Clause)

"""Tests for the configuration files that are deployed at the observatory."""

from __future__ import annotations

import inspect
import pathlib

from typing import Any

import pytest

from sdsstools import read_yaml_file
from sdsstools.time import get_sjd

import lvmcam
from lvmcam.actor.actor import get_camera_class
from lvmcam.models import scraper, wcs

from .markers import bug
from .simulator import Network, get_camera, get_connection, run


ETC = pathlib.Path(lvmcam.__file__).parent / "etc"

CAMERAS = {
    "sci": {"east": "10.8.38.111", "west": "10.8.38.112"},
    "skye": {"east": "10.8.38.113", "west": "10.8.38.114"},
    "skyw": {"east": "10.8.38.115", "west": "10.8.38.116"},
    "spec": {"east": "10.8.38.117"},
}


def get_config(telescope: str) -> dict[str, Any]:
    return read_yaml_file(ETC / f"lvm.{telescope}.agcam.yml")


def test_files():
    files = {path.name for path in ETC.glob("*.yml")}
    assert files == {f"lvm.{name}.agcam.yml" for name in [*CAMERAS, "camera_param"]}


@pytest.mark.parametrize("telescope", CAMERAS)
def test_config(telescope: str):
    config = get_config(telescope)

    assert config["actor"]["name"] == f"lvm.{telescope}.agcam"
    cameras = {name: camera["ip"] for name, camera in config["cameras"].items()}
    assert cameras == CAMERAS[telescope]
    assert {camera["telescope"] for camera in config["cameras"].values()} == {telescope}


def test_unique_uids():
    uids = [
        camera["uid"]
        for telescope in CAMERAS
        for camera in get_config(telescope)["cameras"].values()
    ]
    assert len(uids) == len(set(uids)) == 7


@pytest.mark.parametrize("telescope", CAMERAS)
def test_filename(telescope: str, monkeypatch: pytest.MonkeyPatch):
    """The names of the images are used by lvmguider."""

    monkeypatch.setenv("OBSERVATORY", "LCO")  # Defines the SJD.

    image_namer = get_camera_class(get_config(telescope)).image_namer
    camera: Any = type("Camera", (), {"name": "east", "uid": "1"})()

    path = image_namer(camera=camera, num=12)
    directory = f"/data/agcam/{get_sjd('LCO')}"
    assert str(path) == f"{directory}/lvm.{telescope}.agcam.east_00000012.fits"


@pytest.mark.parametrize(
    "telescope",
    [
        "sci",
        "skye",
        pytest.param(
            "skyw",
            marks=bug("The telemetry of skyw is read from the sensors of skye"),
        ),
        "spec",
    ],
)
def test_scraper_actors(telescope: str):
    """The values in the header are those of the telescope of the camera."""

    actors = [f"lvm.{telescope}.{name}" for name in ["pwi", "foc", "km", "telemetry"]]
    assert list(get_config(telescope)["scraper"]) == actors


@pytest.mark.parametrize("telescope", CAMERAS)
def test_scraper_names(telescope: str):
    """All the values that are scraped are used in the headers."""

    source = inspect.getsource(scraper) + inspect.getsource(wcs)
    for keywords in get_config(telescope)["scraper"].values():
        for name in keywords.values():
            assert f'"{name}"' in source


@pytest.mark.parametrize("telescope", CAMERAS)
async def test_actor(
    make_actor,
    telescope: str,
    network: Network,
    tmp_path: pathlib.Path,
):
    """Runs the actor with the configuration file and simulated cameras."""

    config = get_config(telescope)
    config["dirname"] = str(tmp_path)
    config["actor"].pop("log_dir")

    actor = await make_actor(config)
    assert {connection.ip for connection in network.connections} == set(
        CAMERAS[telescope].values()
    )

    for name in CAMERAS[telescope]:
        connection = get_connection(get_camera(actor, name))
        assert connection.params == {"ReverseY": 1}
        assert ("pixel_format", 0x01100007) in connection.calls
        assert connection.gain == 5.0
        assert connection.binning == (1, 1)

    command, _ = await run(actor, "expose 0.1")
    assert command.status.did_succeed
    assert len(list(tmp_path.glob("*.fits"))) == len(CAMERAS[telescope])
