import importlib.util
from pathlib import Path


def scanner():
    path = Path(__file__).resolve().parents[1] / "tools/check_public_tree.py"
    spec = importlib.util.spec_from_file_location("public_check", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_repository_public_tree():
    assert scanner().inspect(Path(__file__).resolve().parents[1]) == []


def test_scanner_reports_locations_without_values(tmp_path):
    fragment = "eyJ" + "synthetic_test_only"
    fake = ".".join([fragment, fragment, "x" * 24])
    (tmp_path / "sample.txt").write_text(fake)
    issues = scanner().inspect(tmp_path)
    assert len(issues) == 1 and "JWT-like" in issues[0]
    assert fake not in issues[0]
    (tmp_path / "firmware.bin").write_bytes(b"not a firmware")
    assert any("binary file type" in issue for issue in scanner().inspect(tmp_path))
