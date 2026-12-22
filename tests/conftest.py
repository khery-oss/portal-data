import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


import pytest  # noqa: E402

import api_helper  # noqa: E402


@pytest.fixture(autouse=True)
def _cadangan_terpisah(tmp_path, monkeypatch):
    """Setiap tes memakai folder salinan cadangan sendiri dan catatan pemakaian kosong."""
    monkeypatch.setattr(api_helper, "FOLDER_CADANGAN", tmp_path / "cadangan")
    monkeypatch.setattr(api_helper, "PEMAKAIAN_CADANGAN", {})
