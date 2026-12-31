# Changelog

## Next release

### 💥 Breaking changes

- [#83](https://github.com/sdss/lvmcam/pull/83): Require Python 3.12+.

### ✨ Improved

- [#85](https://github.com/sdss/lvmcam/pull/85): Compress the images with `GZIP_2` instead of `RICE_1`, which reduces their size by about 46%. The compression is lossless and the images are read in the same way, but writing them needs more CPU (about 0.5 seconds per image). The CPU limit of the containers must be increased before deploying this version.

### 🔧 Fixed

- Report the camera as `idle` if an exposure fails after reading the camera, for example because the image cannot be written.
- Write the image if another actor reports a null value. The header uses the default value of the keyword, instead of the last value received.
- Wait up to 10 seconds, instead of 3, for a camera to reconnect after a failed exposure. Previously it timed out before trying to set the binning for a second time.
- Set `DATE-OBS` immediately before each acquisition. Previously it was the time of the first attempt if the camera returned an empty buffer and the exposure was repeated. In the other images it is about 0.1 seconds later than before.
- Read the temperature and humidity of `skyw` from `lvm.skyw.telemetry`. Previously the headers had the values of `skye`.
- Do not include a K-mirror in the initial WCS of the `spec` telescope, which does not have one. Previously the parity and the rotation were wrong.
- Merge the default parameters of the cameras correctly (see [#81](https://github.com/sdss/lvmcam/issues/81)). The values in the configuration of a camera are not replaced with the defaults, and the default binning modes and `PixelFormat` are now sent to the cameras. This must be tested with the real cameras before deploying this version.
- Reconnect a camera with `reconnect` also if it fails to disconnect. Previously it was reported as connected but it was not reconnected.
- Fail the `binning` and `gain` commands if a camera rejects the new value.
- Report the gain read from the camera in the `gain` command, instead of the value in the configuration.
- Set the automatic gain with `gain <camera> 0`, which was ignored. The `GAIN` keyword is then -1, since the value is not known.
- Read the gain of a single camera with `gain <camera>`, which failed.
- Fail the `gain` command if there is an unexpected error. Previously it did not finish and the client waited forever.
- Return the names of the cameras that are connected in `list --available`, which was not a valid reply.
- Use the gain set in the camera in the `GAIN` keyword, instead of the one requested, if it is outside the limits of the camera.
- Set `AIRMASS` to -999 if the altitude of the telescope is not known, or is not above the horizon. Previously it was 1.6e16 or a negative value.
- Allow cameras without `flen` in the configuration, which failed with a division by zero. `PIXSCALE` is then -999.
- Read the options from the `LVMCAM_*` environment variables (for example, `LVMCAM_RMQ_URL`) also when using the `lvmcam` script, and not only with `python -m lvmcam`.
- Set `DEC`, `ALT`, and `AZ` to -999 if they are not known. Previously they were 90, 0, and 90, which could be real values.
- Calculate the initial WCS for the time of the start of the exposure, instead of the time when the image is written.
- Keep the image if the temperature of the camera cannot be read. `CAMTEMP` is then -999. Previously the image was discarded, and the exposure repeated after reconnecting the camera.
- Set `$OBSERVATORY` to `LCO` in the Docker image. If it was not defined in the deployment, the directory of the images was the MJD and not the SJD.

### ⚙️ Engineering

- [#83](https://github.com/sdss/lvmcam/pull/83):
  - Add `AGENTS.md` with instructions for AI agents and developers.
  - Use Python 3.14 in the Docker image. The versions of Debian and Aravis do not change.
  - Require `astropy` 8.0.3 or newer and `numpy` 2 or newer, which is not pinned any more. The Docker image uses `astropy` 8.0.3 and `numpy` 2.6.0.
  - Allow any version of `pygobject` older than 3.52, which is not compatible with Debian Bookworm.
  - Check the types with `ty`, and run the tests in CI in Python 3.12 to 3.15.
  - Add tests for the actor, the cameras, the headers, the configuration files, and the CLI. The known bugs are marked as expected failures.
  - Update the workflows. The Docker image is also built for branches with a `/` in the name.
  - Fix the documentation build, and update the installation and development instructions.
  - Use the same format for all the releases in the changelog.


## 1.2.0 - December 27, 2026

### 🚀 New

- [#82](https://github.com/sdss/lvmcam/pull/82): Add the `basecam` commands `temperature`, `binning`, and `area`. The temperature and the image area can be read but not set.

### ✨ Improved

- [#82](https://github.com/sdss/lvmcam/pull/82): Use `basecam` 1.0.0, which prepares the images locally before copying them to `/data`, without blocking the actor, and does not wait 0.5 seconds at the end of each exposure (see [sdss/basecam#46](https://github.com/sdss/basecam/pull/46)).

### 🔧 Fixed

- [#82](https://github.com/sdss/lvmcam/pull/82):
  - Write the image when an exposure is repeated after reconnecting the camera. Previously it failed because the `LMST` could not be calculated.
  - `gain` without a value does not set the gain of the first camera in the others.
  - From `basecam` 1.0.0 (see [sdss/basecam#48](https://github.com/sdss/basecam/issues/48)):
    - `CAMUID` is always a string in the header. Previously it was an integer.
    - The `RAW` extension includes `CHECKSUM` and `DATASUM`.
    - Images are written if a header value is NaN or infinite. The value is stored as a string.
    - The sequence number of the images of each camera is independent.
    - `status` fails, after reporting the status of the other cameras, if a camera does not respond.

### ⚙️ Engineering

- Fix the actor test, which now runs the actor commands with simulated cameras.


## 1.1.4 - December 27, 2026

### 🔧 Fixed

- [#70](https://github.com/sdss/lvmcam/pull/70):
  - Return the image when an exposure fails and is repeated after reconnecting the camera. Previously the image was discarded and the exposure failed with `data was not taken`.
  - Allow to disconnect, and then reconnect, a camera that is not responding.
- Stop acquisition before disconnecting the camera to avoid lockout errors.
- Bump RTD OS to Ubuntu 24.04.

### ⚙️ Engineering

- [#70](https://github.com/sdss/lvmcam/pull/70): Add tests for the camera class, which do not require Aravis to be installed.


## 1.1.3 - October 6, 2025

### ⚙️ Engineering

- Pin `pygobject` to 3.48.2 and `numpy` to 1.26.4.
- Revert to using `aravis` from apt repository.


## 1.1.2 - August 10, 2025

### ✨ Improved

- Bump `sdss-basecam` to 0.8.2.


## 1.1.1 - April 1, 2025

### 🔧 Fixed

- Fix a regression in setting the correct umask for new images.


## 1.1.0 - March 18, 2025

### 💥 Breaking changes

- Require Python 3.10+.

### ✨ Improved

- Update `astropy-iers-data` when the Docker container starts.

### 🔧 Fixed

- Avoid errors while saving images if the IERS tables are not up to date.
- Pin `pygobject==3.50.0` as 3.52 requires `girepository-2.0` which is not provided by Debian Bookworm.


## 1.0.0 - February 27, 2025

### 💥 Breaking changes

- Removed `araviscam` dependency and move the camera code to `lvmcam`.

### 🔧 Fixed

- Add camera module to documentation and fix actor commands.


## 0.5.0 - January 24, 2025

### 🔧 Fixed

- Use umask 0022 in the container image.

### ⚙️ Engineering

- Use `uv` for dependency management and update the workflows.


## 0.4.14 - September 7, 2024

### 🔧 Fixed

- Fix `additionalProperties: true` not having effect.


## 0.4.13 - July 23, 2024

### ✨ Improved

- [#66](https://github.com/sdss/lvmcam/pull/66): Ensure group write permissions for new files in Docker container.

### 🔧 Fixed

- Fix comment for keyword `REFFILE` being too long when the keyword is populated by `lvmguider`.

### ⚙️ Engineering

- Format and lint using `ruff`.


## 0.4.12 - February 7, 2024

### ✨ Improved

- Added `ISFSWEEP` header keywords to `PROC` extension.


## 0.4.11 - February 4, 2024

### ✨ Improved

- Added `RA`, `DEC`, and `FWHM` header keywords to `PROC` extension.


## 0.4.10 - February 4, 2024

### ✨ Improved

- Add PWI axis keywords.


## 0.4.9 - January 16, 2024

### ✨ Improved

- Support Python 3.12.
- Bump `sdss-basecam` to 0.8.0.

### ⚙️ Engineering

- Update workflow version.


## 0.4.8 - November 5, 2023

### ✨ Improved

- Added `AIRMASS` header keyword.


## 0.4.7 - September 14, 2023

### 🔧 Fixed

- Prevent `PROC` extension header `WCSMODE` default value `none` from being changed to `None`.


## 0.4.6 - September 12, 2023

### ✨ Improved

- Added stub of `PROC` extension to make data model more consistent.


## 0.4.5 - September 10, 2023

### ✨ Improved

- Bumped `araviscam` to 0.2.4.


## 0.4.4 - September 6, 2023

### ✨ Improved

- Bumped `araviscam` to 0.2.3 with a potential fix for the cameras getting into read-only mode.
- Use `umask 0002` in Docker image.


## 0.4.3 - August 31, 2023

### ✨ Improved

- Updated `sdss-araviscam` to 0.2.2.


## 0.4.2 - August 20, 2023

### ✨ Improved

- Added local mean sidereal time header keyword ``LMST``. Note that the value is computed without updated ``IERS-B`` tables so it may be slightly off.
- Reduce the polling of the MoCon.

### ⚙️ Engineering

- Do not add ``skymakercam`` to docker image.


## 0.4.1 - August 13, 2023

### ✨ Improved

- Upgraded `araviscam` to 0.2.1 with workarounds for exposures with empty buffers.


## 0.4.0 - August 11, 2023

### 💥 Breaking changes

- This version drops support for `skymakercam`. Use the `0.3.x` tags if necessary.

### ✨ Improved

- [#56](https://github.com/sdss/lvmcam/pull/56): Serious rewrite of the codebase with relatively limited changes in behaviour. A lot of code that overrode the default behaviour in `basecam` has been removed.
- Added a custom `reconnect` command that will reconnect both cameras even if they were not present when the actor started.


## 0.3.5 - July 9, 2023

### ✨ Improved

- Use `basecam 0.7.2` with `CLU 2.1.0`. Adds the `get-command-model` command.
- Build docker image using `python:3.9-bookworm` base image. This installs a more recent version of the Aravis libraries and seems to solve several camera communication issues.
- Fixed East cameras flips.


## 0.3.1 - March 10, 2023

### ✨ Improved

- Change image destination to `/data/agcam/<SJD>/<CAMERA>_<SEQ_NO>.fits`.


## 0.3.0 - March 10, 2023

### ✨ Improved

- Move [lvmtel](http://github.com/sdss/lvmtel) to its own repo.
- Linting and some code cleaning.
- Update Dockerfile to deploy at LCO.


## 0.2.4 - January 24, 2022

### ✨ Improved

- Add [cluplus](https://github.com/sdss/cluplus)


## 0.2.3 - December 23, 2021

### ✨ Improved

- Add Docker


## 0.2.2 - December 13, 2021

### ✨ Improved

- [#49](https://github.com/sdss/lvmcam/issues/49) (Add support for virtual cameras)
  - Delete `-t`, `-i` option in `connect` command.
  - Add `camtype.yaml` in `python/lvmcam/etc` for selecting between real(araviscam) and virtual(skymakercam) camera.
  - Put `type` property in `cameras.yaml`


## 0.2.1 - December 12, 2021

### ✨ Improved

- [#44](https://github.com/sdss/lvmcam/issues/44) (Add actor command for extra fits header parameters)
  - Add `-h` or `--header` option similar to [archon](https://github.com/sdss/archon/blob/c28080d145072dc80dedff111d6d589a7fd195ff/archon/actor/commands/expose.py#L145)


## 0.2.0 - December 3, 2021

### 🚀 New

- [#44](https://github.com/sdss/lvmcam/issues/44) (Add actor command for extra fits header parameters)
  - Add `-eh` or `--extraheader` option for making extra fits header.
  - Put `extrahdr` property in `cameras.yaml`

### ✨ Improved

- [#41](https://github.com/sdss/lvmcam/issues/41) (Use the basecam.Actor)
  - `LvmcamBaseActor(BaseActor)` -> `LvmcamBaseActor(BaseCameraActor)`
- [#42](https://github.com/sdss/lvmcam/issues/42) (Use basecam.Imagenamer)
  - Remove `--filepath` or `-p` option in `expose` command.
  - Put `path` property in `cameras.yaml`.
  - Change how to make image name.
- [#43](https://github.com/sdss/lvmcam/issues/43) (Use basecam fits compression through model)
  - Remove fpack in source code.
  - Change lists of `-c` option to same lists in astropy’s [CompImageHDU](https://docs.astropy.org/en/latest/io/fits/api/images.html#astropy.io.fits.CompImageHDU).
- [#45](https://github.com/sdss/lvmcam/issues/45) (Return of expose)
  - Put `PATH=path_dict` in `command.finish()` instead of `command.info()`
- [#46](https://github.com/sdss/lvmcam/issues/46) (Indexing for expose testshot mode)
  - Fix it by using basecam.Imagenamer ([#42](https://github.com/sdss/lvmcam/issues/42))
- [#47](https://github.com/sdss/lvmcam/issues/47) (File saving of multiple images)
  - Remove `make_file` function and Write images to disk immediately.


## 0.1.4 - November 15, 2021

### ✨ Improved

- Add `-c` option in expose command to compress fits file. For more detail, visit [fpack & funpack](https://heasarc.gsfc.nasa.gov/fitsio/fpack/).


## 0.1.3 - November 2, 2021

### ✨ Improved

- Change log when `-v` option is provided.


## 0.1.2 - November 1, 2021

### ✨ Improved

- Reflect update of [sdss/araviscam](https://github.com/sdss/araviscam) version 0.0.301.


## 0.1.1 - October 25, 2021

### 🚀 New

- Restore returned values of actor commands similar to before 0.1.0 version.
  - Add JSON schema

### ✨ Improved

- Change unit testing code so that JSONActor is not used.


## 0.1.0 - October 11, 2021

### 🚀 New

- Change returned values of actor commands because of update of [sdss-clu 1.3.0](https://clu.readthedocs.io/en/latest/changelog.html#september-17-2021)

### ✨ Improved

- Code Refactoring


## 0.0.5 - October 5, 2021

### ✨ Improved

- First unit testing
- Delete unnecessary directories and files(filr/\*, comutest/) in python/lvmcam/


## 0.0.4 - September 29, 2021

### 🚀 New

- Reflect update of sdss/araviscam on Sep 28, 2021.
  - Add properties such as pixsize and pixcal in cameras.yaml
  - Add headers such as CRPIX1, CRPIX2, CUNIT1, CUNIT2, CTYPE1, CTYPE2, CRVAL1, CRVAL2, CD1_1, CD2_2, CD1_2, and CD2_1.
  - Add options in `lvmcam expose` such as `-r`, `-d`, `-K`. This options are respectively RA J2000 (deg), Dec J2000 (deg), and K-mirror angle (deg).
- Rename versions.


## 0.0.3 - September 24, 2021

### 🔧 Fixed

- Fix errors that occurs when `lvmcam start` runs without `--debug` option.


## 0.0.2 - September 13, 2021

### 🚀 New

- Add options for test.
  - `lvmcam connect --test`: add virtual camera
  - `expose --testshot EXPTIME NUM CAMNAME`: Test shot


## 0.0.1 - September 6, 2021

### 🚀 New

- Initial version of lvmcam.
- Basic features.
  - Show status of cameras.
  - Connect/Disconnect cameras.
  - Take exposure pictures by using custom parameters.
  - Save fits files and return absolute file paths in list type.
