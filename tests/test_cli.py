#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# @Author: José Sánchez-Gallego (gallegoj@uw.edu)
# @Date: 2026-12-31
# @Filename: test_cli.py
# @License: BSD 3-clause (http://www.opensource.org/licenses/BSD-3-Clause)

"""Tests for the command line interface."""

from __future__ import annotations

import os
from importlib.metadata import entry_points
from unittest.mock import AsyncMock

from typing import TYPE_CHECKING, Any

import pytest
from click.testing import CliRunner

import lvmcam.__main__
from lvmcam.__main__ import lvmcam as lvmcam_cli
from lvmcam.__main__ import main


if TYPE_CHECKING:
    import pathlib

    from pytest_mock import MockerFixture


@pytest.fixture()
def from_config(mocker: MockerFixture, tmp_path: pathlib.Path):
    """Mocks the actor, and does not create a daemon."""

    actor_class = mocker.patch.object(lvmcam.__main__, "LVMCamActor")
    actor_class.from_config.return_value = AsyncMock()

    daemon = lvmcam_cli.commands["actor"].daemon  # ty: ignore[missing-attribute]  # DaemonGroup
    mocker.patch.object(daemon, "pid_file", str(tmp_path / "lvmcam.pid"))

    return actor_class.from_config


def test_start(from_config: Any):
    args = ["lvm.sci.agcam.yml", "start", "--debug"]
    result = CliRunner().invoke(lvmcam_cli, args)
    assert result.exit_code == 0, result.output

    from_config.assert_called_once()
    assert from_config.call_args.args[0]["actor"]["name"] == "lvm.sci.agcam"
    assert from_config.call_args.kwargs == {"url": None, "verbose": 0}

    actor = from_config.return_value
    actor.start.assert_awaited_once()
    actor.run_forever.assert_awaited_once()


def test_start_options(from_config: Any, tmp_path: pathlib.Path):
    path = tmp_path / "test.yml"
    path.write_text("actor:\n  name: test\n")

    url = "amqp://guest:guest@localhost:5672/"
    args = ["-vv", "-r", url, str(path), "actor", "start", "--debug"]
    result = CliRunner().invoke(lvmcam_cli, args)
    assert result.exit_code == 0, result.output

    assert from_config.call_args.args[0] == {"actor": {"name": "test"}}
    assert from_config.call_args.kwargs == {"url": url, "verbose": 2}


def test_relative_path(from_config: Any, tmp_path: pathlib.Path, monkeypatch):
    """Relative paths are always relative to the ``etc`` directory of the package."""

    (tmp_path / "test.yml").write_text("actor:\n  name: test\n")
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(lvmcam_cli, ["test.yml", "start", "--debug"])
    assert isinstance(result.exception, FileNotFoundError)
    assert os.path.join("lvmcam", "etc", "test.yml") in str(result.exception)
    from_config.assert_not_called()


def run_with_url(function: Any, monkeypatch: pytest.MonkeyPatch):
    """Runs the CLI with the URL in an environment variable."""

    monkeypatch.setenv("LVMCAM_RMQ_URL", "amqp://test")
    monkeypatch.setattr("sys.argv", ["lvmcam", "lvm.sci.agcam.yml", "start", "--debug"])
    with pytest.raises(SystemExit):
        function()


def test_environment_variables(from_config: Any, monkeypatch: pytest.MonkeyPatch):
    run_with_url(main, monkeypatch)
    assert from_config.call_args.kwargs["url"] == "amqp://test"


def test_environment_script(from_config: Any, monkeypatch: pytest.MonkeyPatch):
    # Defined in the container. The file in the command line has preference.
    monkeypatch.setenv("LVMCAM_CONFIG_FILE", "lvm.spec.agcam.yml")

    (script,) = entry_points(group="console_scripts", name="lvmcam")
    run_with_url(script.load(), monkeypatch)
    assert from_config.call_args.kwargs["url"] == "amqp://test"
    assert from_config.call_args.args[0]["actor"]["name"] == "lvm.sci.agcam"
