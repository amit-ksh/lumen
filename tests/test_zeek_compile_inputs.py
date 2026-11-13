import subprocess
import sys
from pathlib import Path

import pytest

from scripts import collect_zeek_compile_inputs as collector
from scripts.app_e2e import browser_environment


def test_collection_rejects_optimization_before_accessing_image_files():
    script = Path(collector.__file__)
    result = subprocess.run(
        [sys.executable, "-O", str(script)],
        env=browser_environment(),
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode != 0
    assert "requires assertions enabled" in result.stderr
    assert not result.stdout


def test_collection_requires_the_qualified_source_files(tmp_path, monkeypatch):
    monkeypatch.setattr(collector, "SOURCE_LOCK", tmp_path / "missing-lock.json")
    with pytest.raises(RuntimeError, match="qualified Zeek source image"):
        collector.collect()
