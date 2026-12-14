"""Every test sees an NVIDIA GPU unless it says otherwise, so HARDWARE=auto gives the same settings on a CI runner
(no GPU) and on a PC with one. tests/test_hardware.py covers the PC without one."""

from __future__ import annotations

import pytest

from companion import config


@pytest.fixture(autouse=True)
def _an_nvidia_gpu(monkeypatch):
    monkeypatch.setattr(config, "nvidia_gpu", lambda: True)
