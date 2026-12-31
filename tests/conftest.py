# encoding: utf-8
#
# conftest.py

"""
Here you can add fixtures that will be used for all the tests in this
directory. You can also add conftest.py files in underlying subdirectories.
Those conftest.py will only be applies to the tests in that subdirectory and
underlying directories. See https://docs.pytest.org/en/2.7.3/plugins.html for
more information.
"""

import os
from types import SimpleNamespace
from unittest import mock

import gi
import gi.repository
import pytest


try:
    gi.require_version("Aravis", "0.8")
except ValueError:
    # Aravis is not installed. The tests do not connect to real cameras.
    gi.require_version = mock.MagicMock()
    setattr(gi.repository, "Aravis", mock.MagicMock())

import clu.testing
from clu.actor import AMQPBaseActor
from sdsstools import read_yaml_file

from lvmcam.actor import LVMCamActor

from .simulator import Network


# import pathlib


@pytest.fixture()
def network(monkeypatch):
    """Replaces Aravis with a simulated network of cameras."""

    network = Network()
    aravis = SimpleNamespace(Camera=SimpleNamespace(new=network.new))
    monkeypatch.setattr("lvmcam.camera.Aravis", aravis)

    return network


@pytest.fixture()
def test_config(tmp_path):
    extra = read_yaml_file(os.path.join(os.path.dirname(__file__), "config.yaml"))
    extra["dirname"] = str(tmp_path)
    yield extra


@pytest.fixture()
async def actor(test_config: dict, network: Network, mocker):
    mocker.patch.object(AMQPBaseActor, "start")

    _actor = LVMCamActor.from_config(test_config)
    await _actor.start()

    _actor = await clu.testing.setup_test_actor(_actor)

    yield _actor

    _actor.mock_replies.clear()
    await _actor.stop()
