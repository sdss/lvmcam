# AGENTS.md

## Mission

`lvmcam` is the actor that controls the auto-guider (AG) cameras of the SDSS-V Local Volume Mapper (LVM) at Las Campanas Observatory. The cameras are FLIR Blackfly, connected over Ethernet and controlled with the [Aravis](https://github.com/AravisProject/aravis) library. One instance runs for each telescope (`lvm.sci.agcam`, `lvm.spec.agcam`, `lvm.skye.agcam`, and `lvm.skyw.agcam`), with one or two cameras each (`east` and `west`).

It is a [CLU](https://github.com/sdss/clu) AMQP actor based on [basecam](https://github.com/sdss/basecam), which provides the camera and exposure classes, the FITS models, and most of the actor commands. `lvmcam` adds the camera class, the header keywords, and the `gain` and `reconnect` commands.

`lvmguider` takes images with this actor to acquire and guide during the night, and `lvmgort` checks and reconnects the cameras, usually without anybody watching. A camera that does not recover, or a header that is wrong, stops or degrades the observations.

Keep changes small, correct, and consistent with the existing architecture. Prefer the least invasive fix that preserves the behaviour of the actor and the images.

## Project structure

- `python/lvmcam/__init__.py` — Logger and version. Prevents `astropy` from downloading the IERS tables.
- `python/lvmcam/__main__.py` — The `lvmcam` command line interface (`click`), used to start and stop the actor.
- `python/lvmcam/camera.py` — `BlackflyCameraSystem` and `BlackflyCamera`, which connect, configure, and expose the cameras with Aravis.
- `python/lvmcam/actor/actor.py` — `LVMCamActor`. Merges the default parameters into the configuration of each camera, connects the cameras, and stores the values scraped from the replies of other actors. `get_camera_class` creates the camera class with the FITS model and the image namer.
- `python/lvmcam/actor/commands/` — The commands that are not in `basecam`, or that replace them. New modules must be imported in `__init__.py`.
- `python/lvmcam/models/` — FITS header cards: camera (`camera.py`), GenICam parameters (`genicam.py`), telescope and environment (`scraper.py`), initial WCS (`wcs.py`), and the `PROC` extension, which is a stub that `lvmguider` completes (`proc.py`).
- `python/lvmcam/etc/` — One configuration file for each telescope, and `lvm.camera_param.agcam.yml`, with the default parameters for all the cameras. The `scraper` section maps the keywords of other actors to the names used in `models/scraper.py` and `models/wcs.py`.
- `tests/` — `pytest` tests. They run the real code with simulated cameras.
  - `simulator.py` — A simulated Aravis camera, which records what is sent to it, and the `Network` that connects to the cameras and can make them fail (errors, timeouts, empty buffers, settings that are rejected, or cameras that are offline). Also helpers to command the actor (`run`, `expose`).
  - `conftest.py` — The fixtures. For all the tests, they replace Aravis with the simulation (`network`), block any other connection, and make `asyncio.sleep` advance the time of the event loop without waiting (`sleeps`). `actor` is an actor with the cameras in `config.yaml`, and `make_actor` creates one with another configuration.
  - `markers.py` — `bug("reason")` marks a test that describes the correct behaviour but that fails due to a known bug. List them with `uv run pytest tests/ -rx`, and see why they fail with `--runxfail`.
- `docs/sphinx/` — Sphinx documentation. `example.rst` and part of `structure.rst` describe versions previous to 0.4.0.
- `Dockerfile`, `docker-entrypoint.sh` — Image used to deploy the actor. It installs the versions in `uv.lock`, and Aravis from Debian Bookworm.
- `pyproject.toml` — Package configuration, dependencies, and `ruff`, `ty`, and `pytest` settings. Dependencies are managed with `uv` (`uv.lock`).

## Working rules

- Preserve backwards compatibility of the actor commands and keywords, the configuration files, the names and location of the images (`/data/agcam/<SJD>/lvm.<telescope>.agcam.<camera>_<number>.fits`), and the names, types, and units of the header keywords, unless a task explicitly requires a breaking change. `lvmguider` and `lvmgort` read all of them. For example, `lvmgort` waits until `camera_state` is `idle` before reconnecting the cameras, and looks for `arv-device-error-quark` in the `error` keyword to detect a locked camera.
- Changes in what is sent to the cameras (GenICam parameters, pixel format, gain, binning, region) or in the order in which it is sent, and in how they are disconnected and reconnected, cannot be fully tested without the hardware. Call them out explicitly, and say that they need to be tested at the observatory. A camera that is not released correctly can become locked and reject new connections.
- An error in one camera must not affect the other one. Wrap the errors while exposing in `ExposureError`.
- Do not run the actor with the configuration files in `etc/`, or any other code that connects to the cameras or to RabbitMQ, unless explicitly asked. At the observatory it controls real hardware.
- Aravis is a C library that is accessed with PyGObject, and its calls block. Do not block the event loop: run the calls that take long, such as the acquisition, in an executor.
- Do not catch errors from Aravis by type. They are `GLib.Error`, which is not available in the tests.
- `pygobject` must be older than 3.52, which needs `girepository-2.0`, not available in Debian Bookworm. The lockfile has the version that has been used with the real cameras (3.48.2). When updating it, `astropy`, or `numpy`, build the Docker image and check that it can expose. Aravis has a simulated camera for this (`arv-fake-gv-camera-0.8`, or the address `Fake_1` after `Aravis.enable_interface("Fake")`).
- `basecam`, `clu`, `lvmtipo`, and `sdsstools` are SDSS packages. If a problem is in one of them, say so instead of working around it here.
- Do not hardcode values that belong in the configuration files, such as IP addresses and camera parameters.
- Avoid unrelated refactors or broad cleanup in the same patch.
- Add or update tests for any bug fix or feature change that affects runtime behaviour. Tests must not require Aravis, RabbitMQ, or any hardware.
- New and changed code should aim for full test coverage. This is not a blocking requirement, but uncovered lines in a change should be the exception, and the overall coverage should not decrease.
- Keep tests fast and independent of each other. Mock long waits.
- When fixing a bug that has a test marked with `bug()`, remove the mark. The mark is strict, so the test fails if the bug is fixed and the mark remains. The other tests describe the current behaviour: if a change breaks one, decide whether the change in behaviour is intended, and call it out.
- The tests follow the same formatting, linting, and type checking rules as the package. Do not exclude `tests/` from `ruff` or `ty`.
- Match the surrounding style and naming conventions of the file being edited.
- New Python files start with the same header as the existing files, followed by `from __future__ import annotations`.
- `lvmcam` requires Python 3.12 or newer, and is tested up to Python 3.15. It is deployed with Python 3.12.
- Add dependencies with `uv add` (or `uv add --dev`) and keep `uv.lock` in sync. Do not upgrade unrelated packages in the lockfile, since those are the versions that are deployed.
- In actor commands, report to the user through the command (`command.info()`, `command.warning()`, `command.fail()`, etc.) A command must always finish or fail, or the client waits forever. In the camera use `self.logger`.
- Prefer to update the Sphinx documentation for usage and library changes. Use the `README.md` file for installation instructions and high-level descriptions.

### Git and GitHub workflow

- Do not commit or push anything without explicit permission.
- Unless explicitly asked, commit the changes directly to main, but do not commit and push in one action, since the user may change their mind and want to open a PR with the just committed changes.
- Try to follow the 72/80 rule for commit messages. It's OK to go a bit over 72 (but ideally no more than 80 characters) if necessary for clarity.
- Keep PR titles reasonably short (ideally no more than 60 characters but more if needed for clarity).
- Use the `gh` CLI for all GitHub interactions.
- When asked to work on an issue, assign it to the user, and create a branch prefixed with the type and issue number (for example `fix/42-short-description` or `feat/42-short-description`).
- Reference the issue number in commit messages, and include `Closes #42` (or `Fixes #42`) in the PR description so that GitHub links and closes the issue on merge.

### Maintaining the CHANGELOG.md file

- The second level header is the release version, in the format `## <version> - <release-date>` (for example `## 1.2.0 - December 27, 2026`). Possible subsections, in this order, are:
  - `### 💥 Breaking changes` for breaking changes.
  - `### 🚀 New` for new features.
  - `### ✨ Improved` for improvements on existing features.
  - `### 🔧 Fixed` for bug fixes.
  - `### ⚙️ Engineering` for behind-the-scenes changes that do not affect the user (packaging, linting, build system, etc.)
- Changes to the currently untagged version go under `## Next release`.
- Use `-` for the list items, as in the rest of the file, and leave two blank lines between releases.
- When opening a PR for a change, the change must be preceded by a link to the PR in the format `- [#<PR-number>](https://github.com/sdss/lvmcam/pull/<PR-number>): <text describing the change>`. Use full links, not bare `#<PR-number>` references. If a change comes from several PRs, link all of them, separated by commas.
- If a PR has multiple changes in the same subsection, list the PR once followed by a nested list with one sub-item per change.
- Keep the entries short, with items with PR numbers on top and ordered by PR.
- Always keep the Markdown files properly formatted and linted. Do not hard-wrap lines.

### Tagging

- When asked to tag, always confirm with the user if you do not receive a tag version or a semantic part to update (for example `Tag a new minor version`). The tag name should NOT be prefixed by a `v`. Update the version in `pyproject.toml` (and `uv.lock`), and update `CHANGELOG.md` by converting the `Next release` section to the released format. Commit as `Release <version>`.
- After tagging and pushing, bump the version to the next alpha release using PEP 440 format (e.g., from `1.2.0` bump to `1.2.1a1`) with a commit message `Bump version to <version>`. Do not add the `Next release` header in the `CHANGELOG` until the first change.
- Pushing a tag triggers the release workflow, which creates the GitHub release from `CHANGELOG.md` and publishes the package to PyPI, and the Docker workflow, which builds and pushes the image. Pushing to `main` updates the `latest` image.

## Validation commands

`uv sync` installs the package and the development dependencies. PyGObject is compiled, which needs `pkg-config` and the development files of `cairo` and `gobject-introspection` (see `README.md`). Run the smallest relevant validation for the scope of the change. Typical commands:

- `uv run pytest tests/`
- `uv run ruff check .`
- `uv run ruff format --check .`
- `uv run ty check`
- `uv run sphinx-build -b html docs/sphinx docs/sphinx/_build/html` (if the documentation changed)

If a `ty` diagnostic cannot be fixed, silence it on that line with `# ty: ignore[<rule>]` and a comment explaining why.

## Before finishing

- Verify the relevant checks pass before claiming completion.
- Summarise the verification commands and outcomes in the final response.
- Keep commit messages and PR summaries focused on the behaviour that changed.

## Communication expectations

- Be explicit about assumptions when something is ambiguous.
- Call out risk or edge cases when a fix changes observable behaviour, especially anything that affects the communication with the cameras, or the images and their headers.
- If a task is blocked by missing context, ask for the required information instead of guessing.
