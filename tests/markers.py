#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# @Author: José Sánchez-Gallego (gallegoj@uw.edu)
# @Date: 2026-12-31
# @Filename: markers.py
# @License: BSD 3-clause (http://www.opensource.org/licenses/BSD-3-Clause)

from __future__ import annotations

import pytest


def bug(reason: str) -> pytest.MarkDecorator:
    """Marks a test that describes the correct behaviour, but that fails due to a bug.

    The test must start passing when the bug is fixed; then the mark is removed.

    """

    return pytest.mark.xfail(strict=True, reason=f"BUG: {reason}")
