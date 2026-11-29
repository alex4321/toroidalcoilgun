import copy
import json
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def toy_dict():
    """The 2-coil toy configuration as a plain dict (a fresh copy per test), position-controlled
    so tests can move coils and windows freely (schedule tests set their own schedule)."""
    with open(os.path.join(ROOT, "configs", "toy2.json")) as f:
        d = copy.deepcopy(json.load(f))
    d["controller"] = {"mode": "position"}
    return d
