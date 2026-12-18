"""Tests run only the statistical models unless a test asks for others explicitly.

The foundation models need ~1.3 GB of weights and the neural models take minutes to train, so
they are exercised by their own tests (``test_dfl.py``, ``test_deep_models.py``).
"""

import pytest


@pytest.fixture(autouse=True)
def _statistical_models_only(monkeypatch):
    monkeypatch.setenv("AINV_MODELS", "statistical")
