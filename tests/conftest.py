from __future__ import annotations

import pytest

from planner.ai import reset_ai_state
from main import reset_catalogue_runtime_state


@pytest.fixture(autouse=True)
def reset_ai_runtime_state():
    reset_ai_state()
    yield
    reset_ai_state()


@pytest.fixture(autouse=True)
def reset_catalogue_cache():
    reset_catalogue_runtime_state()
    yield
    reset_catalogue_runtime_state()
