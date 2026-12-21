from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CONTRACTS = ROOT / "data" / "contracts"


@pytest.fixture
def root() -> Path:
    return ROOT


@pytest.fixture
def contracts() -> Path:
    return CONTRACTS
