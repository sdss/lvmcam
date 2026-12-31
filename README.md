# lvmcam

![Versions](https://img.shields.io/badge/python-%3E=3.12-blue)
[![Lint](https://github.com/sdss/lvmcam/actions/workflows/lint.yml/badge.svg)](https://github.com/sdss/lvmcam/actions/workflows/lint.yml)
[![Test](https://github.com/sdss/lvmcam/actions/workflows/test.yml/badge.svg)](https://github.com/sdss/lvmcam/actions/workflows/test.yml)
[![Documentation Status](https://readthedocs.org/projects/sdss-lvmcam/badge/?version=latest)](https://sdss-lvmcam.readthedocs.io/en/latest/?badge=latest)

Auto-guider (AG) camera control actor for the SDSS-V Local Volume Mapper (LVM).

## Installation

`lvmcam` uses the [Aravis](https://github.com/AravisProject/aravis) 0.8 library, with its GObject introspection data, to communicate with the cameras. In Debian or Ubuntu

```console
sudo apt install pkg-config python3-dev libcairo2-dev libgirepository1.0-dev gir1.2-aravis-0.8
pip install sdss-lvmcam
```

Then run the actor with one of the configuration files in `python/lvmcam/etc`, or the absolute path to another one

```console
lvmcam lvm.sci.agcam.yml start --debug
```

The actor is deployed with the Docker image `ghcr.io/sdss/lvmcam`, which starts the actor with the configuration file in `$LVMCAM_CONFIG_FILE`.

## Development

The project is managed with [uv](https://docs.astral.sh/uv/). Aravis is not necessary to run the tests, which use simulated cameras.

```console
git clone https://github.com/sdss/lvmcam
cd lvmcam
uv sync
uv run pytest tests/
```

See [AGENTS.md](AGENTS.md) for the structure of the code, the working rules, and the validation commands.
