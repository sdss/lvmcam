#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# @Author: José Sánchez-Gallego (gallegoj@uw.edu)
# @Date: 2026-12-31
# @Filename: test_headers.py
# @License: BSD 3-clause (http://www.opensource.org/licenses/BSD-3-Clause)

"""Tests for the headers of the images, which are used by lvmguider."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import astropy.time
import numpy
import pytest
from astropy.coordinates import SkyCoord
from astropy.io import fits
from astropy.wcs import WCS

from lvmtipo.ambient import Ambient
from lvmtipo.kmirror import Kmirror
from lvmtipo.siderostat import Siderostat
from lvmtipo.site import Site
from lvmtipo.target import Target

from .markers import bug
from .simulator import (
    HEIGHT,
    WIDTH,
    MockedLVMCamActor,
    expose,
    get_camera,
    get_reply,
)


if TYPE_CHECKING:
    from pytest_mock import MockerFixture


RA, DEC = 75.0, -40.0
STEPS_PER_DEGREE = 18000  # Of the K-mirror
TIME = astropy.time.Time("2026-12-20T05:00:00", scale="utc")

SCRAPER_DATA: dict[str, Any] = {
    "ra_h": RA / 15,
    "dec_d": DEC,
    "alt_d": 60.0,
    "az_d": 180.1234567,
    "field_angle_d": 12.34567,
    "axis0_position_d": 1.23456789,
    "axis0_position_timestamp_s": 1000.5,
    "axis1_position_d": 2.5,
    "axis1_position_timestamp_s": 1001.5,
    "km_d": 45.67891,
    "km_s": 135 * STEPS_PER_DEGREE,
    "foc_dt": 38.123,
    "bentempi": 15.123,
    "benhumi": 30.456,
    "benpressi": 770.1,
    "bentempo": 14.123,
    "benhumo": 31.456,
    "benpresso": 771.1,
}


@pytest.fixture()
def scraper_data(actor: MockedLVMCamActor) -> dict[str, Any]:
    actor.scraper_data.update(SCRAPER_DATA)
    return actor.scraper_data


@pytest.fixture()
def fixed_time(monkeypatch: pytest.MonkeyPatch):
    """The position angle of the field depends on the time."""

    now = classmethod(lambda cls: TIME.copy())
    monkeypatch.setattr(astropy.time.Time, "now", now)


async def get_header(actor: MockedLVMCamActor, camera: str = "east") -> fits.Header:
    return fits.getheader(await expose(actor, f"{camera} 0.1"), "RAW")


async def test_camera_cards(actor: MockedLVMCamActor):
    header = await get_header(actor)

    expected = {
        "OBSERVAT": "LCO",
        "INSTRUME": "LVM",
        "TELESCOP": "test",
        "CAMNAME": "east",
        "GAIN": 5.0,
        "BINX": 1,
        "BINY": 1,
        "CAMTYPE": "Blackfly",
        "CAMTEMP": 21.5,
        "PIXSIZE": 9.0,
        "IMAGETYP": "object",
        "EXPTIME": 0.1,
    }
    assert {key: header[key] for key in expected} == expected
    assert header["PIXSCALE"] == pytest.approx(1.009, abs=1e-3)


async def test_lmst(actor: MockedLVMCamActor):
    """Compares with the approximate formula from the Astronomical Almanac."""

    header = await get_header(actor)

    assert header["TIMESYS"] == "TAI"
    jd = astropy.time.Time(header["DATE-OBS"], scale="tai").utc.jd
    gmst = 280.46061837 + 360.98564736629 * (jd - 2451545.0)
    lmst = ((gmst - 70.70166667) % 360) / 15

    # UT1 - UTC and the precession terms are smaller than a few seconds.
    assert (header["LMST"] - lmst + 12) % 24 - 12 == pytest.approx(0, abs=0.002)


async def test_lmst_after_reconnecting(actor: MockedLVMCamActor, network):
    network.fail_acquisitions = 1
    assert 0 <= (await get_header(actor))["LMST"] < 24


async def test_genicam_cards(make_actor, test_config: dict[str, Any]):
    params = {"bool": {"ReverseX": False, "ReverseY": True}}
    test_config["cameras"]["east"]["genicam_params"] = params

    header = await get_header(await make_actor(test_config))
    assert header["GENREVX"] is False
    assert header["GENREVY"] is True


async def test_scraper_cards(actor: MockedLVMCamActor, scraper_data: dict[str, Any]):
    header = await get_header(actor)

    expected = {
        "RA": 75.0,
        "DEC": -40.0,
        "ALT": 60.0,
        "AZ": 180.123457,
        "FIELDROT": 12.346,
        "AIRMASS": 1.155,
        "PWA0POS": 1.234568,
        "PWA0T": 1000.5,
        "PWA1POS": 2.5,
        "PWA1T": 1001.5,
        "KMIRDROT": 45.679,
        "KMIRSTEP": 135.0 * STEPS_PER_DEGREE,
        "FOCUSDT": 38.12,
        "BENTEMPI": 15.1,
        "BENHUMI": 30.5,
        "BENPRESI": 770.1,
        "BENTEMPO": 14.1,
        "BENHUMO": 31.5,
        "BENPRESO": 771.1,
    }
    assert {key: header[key] for key in expected} == expected


async def test_scraper_cards_defaults(actor: MockedLVMCamActor):
    """The values if the other actors have not replied."""

    header = await get_header(actor)

    # These cannot be distinguished from real values.
    assert (header["DEC"], header["ALT"], header["AZ"]) == (90.0, 0.0, 90.0)

    for key in ["RA", "FIELDROT", "KMIRDROT", "KMIRSTEP", "FOCUSDT", "BENTEMPI"]:
        assert header[key] == -999.0


@bug("The airmass is 1.6e16 if the altitude of the telescope is not known")
async def test_airmass_default(actor: MockedLVMCamActor):
    assert (await get_header(actor))["AIRMASS"] < 100


@pytest.mark.usefixtures("scraper_data")
@pytest.mark.parametrize(
    ("key", "keyword"),
    [("ra_h", "RA"), ("bentempi", "BENTEMPI")],
)
async def test_scraper_null_value(actor: MockedLVMCamActor, key: str, keyword: str):
    """The image is written, with the default value, if an actor reports a null."""

    actor.config["scraper"] = {"lvm.test.other": {"value": key}}
    await actor.parse_actor_reply(get_reply("lvm.test.other", value=None))
    assert (await get_header(actor))[keyword] == -999.0


async def test_proc_extension(actor: MockedLVMCamActor):
    """The extension is completed by lvmguider."""

    header = fits.getheader(await expose(actor), "PROC")

    assert header["TELESCOP"] == "test"
    assert header["CAMNAME"] == "east"
    assert header["GUIDERV"] == "0.0.0"
    assert header["WCSMODE"] == "none"
    for key in ["REPROC", "ISFSWEEP", "SOLVED"]:
        assert header[key] is False
    for key in ["DARKFILE", "DIRNAME", "SOURCESF", "FWHM", "RA", "DEC", "PA"]:
        assert header[key] is None or isinstance(header[key], fits.card.Undefined)
    for key in ["ZEROPT", "ORIGFILE", "REFFILE"]:
        assert key in header


async def test_stack(actor: MockedLVMCamActor):
    with fits.open(await expose(actor, "east 0.1 --stack 3")) as hdus:
        assert hdus["RAW"].header["STACK"] == 3
        assert hdus["RAW"].header["EXPTIMEN"] == pytest.approx(0.3)
        numpy.testing.assert_allclose(hdus["RAW"].data[1:], 7, atol=0.1)


async def get_wcs(actor: MockedLVMCamActor, camera: str = "east") -> WCS:
    return WCS(await get_header(actor, camera))


def get_center(wcs: WCS) -> SkyCoord:
    """Returns the coordinates of the centre of the image."""

    return wcs.pixel_to_world((WIDTH - 1) / 2, (HEIGHT - 1) / 2)


@pytest.mark.usefixtures("scraper_data")
@pytest.mark.parametrize("camera", ["east", "west"])
async def test_wcs(actor: MockedLVMCamActor, camera: str):
    """The reference is the target, and the cameras are next to the science fibres."""

    wcs = await get_wcs(actor, camera)
    assert wcs.wcs.crval == pytest.approx([RA, DEC])

    # 9 um pixels at 1839.8 mm.
    scale = 0.009 / 1839.8 * 206264.806 / 3600
    area = abs(numpy.linalg.det(wcs.pixel_scale_matrix))
    assert numpy.sqrt(area) == pytest.approx(scale, rel=1e-5)

    # The edge of the camera is at 11.14771 mm from the centre of the field.
    distance = numpy.degrees((11.14771 + HEIGHT / 2 * 0.009) / 1839.8)
    separation = get_center(wcs).separation(SkyCoord(RA, DEC, unit="deg"))
    assert separation.deg == pytest.approx(distance, rel=1e-3)


@pytest.mark.usefixtures("scraper_data", "fixed_time")
async def test_wcs_opposite_cameras(actor: MockedLVMCamActor):
    target = SkyCoord(RA, DEC, unit="deg")
    east = target.position_angle(get_center(await get_wcs(actor, "east"))).deg
    west = target.position_angle(get_center(await get_wcs(actor, "west"))).deg

    assert (east - west) % 360 == pytest.approx(180, abs=0.1)


@pytest.mark.usefixtures("fixed_time")
async def test_wcs_kmirror(actor: MockedLVMCamActor, scraper_data: dict[str, Any]):
    """The field rotates twice the angle of the K-mirror."""

    target = SkyCoord(RA, DEC, unit="deg")
    before = target.position_angle(get_center(await get_wcs(actor))).deg

    scraper_data["km_s"] += 10 * STEPS_PER_DEGREE
    after = target.position_angle(get_center(await get_wcs(actor))).deg

    rotation = (after - before + 180) % 360 - 180
    assert abs(rotation) == pytest.approx(20, abs=0.1)


def get_expected_wcs(name: str, kmirror: Kmirror | None) -> numpy.ndarray:
    """Calculates the WCS matrix of a camera directly with lvmtipo."""

    wcs = Siderostat(azang=0, medSign=-1).to_wcs(
        Site(name="LCO"),
        Target(SkyCoord(RA, DEC, unit="deg")),
        None,
        Ambient(),
        SCRAPER_DATA["km_s"],
        name,
        False,
        True,
        kmirror,
        time=TIME,
        pixsize=9.0,
        bin=1,
        wd=WIDTH,
        hd=HEIGHT,
    )
    return wcs.pixel_scale_matrix


@pytest.mark.usefixtures("fixed_time")
@pytest.mark.parametrize(
    "telescope",
    [
        "sci",
        pytest.param(
            "spec",
            marks=bug("The WCS of the spec telescope includes a K-mirror"),
        ),
    ],
)
async def test_wcs_telescope(make_actor, test_config: dict[str, Any], telescope: str):
    """The spec telescope does not have a K-mirror."""

    name = f"lvm.{telescope}.agcam"
    test_config["actor"]["name"] = name
    test_config["cameras"]["east"]["telescope"] = telescope
    params = {"bool": {"ReverseX": False, "ReverseY": True}}
    test_config["cameras"]["east"]["genicam_params"] = params

    actor = await make_actor(test_config)
    actor.scraper_data.update(SCRAPER_DATA)

    kmirror = None if telescope == "spec" else Kmirror()
    expected = get_expected_wcs(f"{name} east", kmirror)
    matrix = (await get_wcs(actor)).pixel_scale_matrix
    numpy.testing.assert_allclose(matrix, expected, atol=1e-8)


@pytest.mark.usefixtures("scraper_data")
async def test_wcs_time(actor: MockedLVMCamActor, mocker: MockerFixture):
    """The WCS is calculated for the time when the image is written."""

    to_wcs = mocker.spy(Siderostat, "to_wcs")
    await get_header(actor)
    assert to_wcs.call_args.kwargs.get("time") is None


async def test_binning(actor: MockedLVMCamActor):
    await get_camera(actor, "east").set_binning(2, 2)
    header = await get_header(actor)

    assert (header["BINX"], header["BINY"]) == (2, 2)
    assert header["PIXSCALE"] == pytest.approx(1.009, abs=1e-3)  # Unbinned


@bug("lvmtipo ignores the binning in the scale of the WCS")
async def test_wcs_binning(actor: MockedLVMCamActor):
    await get_camera(actor, "east").set_binning(2, 2)
    header = await get_header(actor)
    scale = numpy.sqrt(abs(numpy.linalg.det(WCS(header).pixel_scale_matrix)))
    assert scale * 3600 == pytest.approx(2.018, abs=1e-3)
