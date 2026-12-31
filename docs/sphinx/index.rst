
lvmcam's documentation
======================
This is the documentation for the SDSS Python product lvmcam. The current version is |lvmcam_version|.

.. image:: https://img.shields.io/badge/python-%3E=3.12-blue
    :alt: Versions

.. image:: https://github.com/sdss/lvmcam/actions/workflows/test.yml/badge.svg
    :target: https://github.com/sdss/lvmcam/actions/workflows/test.yml
    :alt: Test

.. image:: https://readthedocs.org/projects/sdss-lvmcam/badge/?version=latest
    :target: https://sdss-lvmcam.readthedocs.io/en/latest/?badge=latest
    :alt: Documentation Status

Quick Start
-----------

``lvmcam`` uses the `Aravis <https://github.com/AravisProject/aravis>`__ 0.8 library to communicate with the cameras. In Debian or Ubuntu, install it with

.. code-block:: console

  $ sudo apt install pkg-config python3-dev libcairo2-dev libgirepository1.0-dev gir1.2-aravis-0.8

Clone the repository and install the package with `uv <https://docs.astral.sh/uv/>`__.

.. code-block:: console

  $ git clone https://github.com/sdss/lvmcam
  $ cd lvmcam
  $ uv sync

Start the actor with one of the configuration files in ``python/lvmcam/etc``, or the absolute path to another one. This connects to the cameras and to the RabbitMQ server defined in the file.

.. code-block:: console

  $ uv run lvmcam lvm.sci.agcam.yml start --debug

In another terminal, use ``clu`` to send commands to the actor.

.. code-block:: console

  $ clu
  lvm.sci.agcam ping
  lvm.sci.agcam expose east west 5

See :ref:`actor-commands` for the list of commands.

.. toctree::
  :caption: Reference
  :maxdepth: 3
  :hidden:

  api
  actor-commands

.. toctree::
  :caption: Development
  :maxdepth: 3
  :hidden:

  example
  structure
  Changelog <changelog>
  GitHub Repository <https://github.com/sdss/lvmcam>
  Issues  <https://github.com/sdss/lvmcam/issues>
