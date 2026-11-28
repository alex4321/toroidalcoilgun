import copy
import json
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def toy_dict():
    """The 2-coil toy configuration as a plain dict (a fresh copy per test)."""
    with open(os.path.join(ROOT, "configs", "toy2.json")) as f:
        return copy.deepcopy(json.load(f))
