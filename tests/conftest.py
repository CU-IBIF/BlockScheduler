import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from blocksched.rules import load_rules  # noqa: E402


@pytest.fixture
def rules():
    return load_rules()
