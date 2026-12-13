import os
from pathlib import Path
import shutil
import subprocess


def test_portable_cpp_guards_and_counter(tmp_path):
    compiler = os.environ.get("CXX") or shutil.which("c++")
    assert compiler, "A C++17 compiler is required for the full test suite"
    root = Path(__file__).resolve().parents[1]
    binary = tmp_path / "verify"
    subprocess.run([compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O1",
                    "-I", str(root / "include"), str(root / "tests/native/verify.cpp"),
                    "-o", str(binary)], check=True, capture_output=True, text=True)
    result = subprocess.run([str(binary)], check=True, capture_output=True, text=True)
    assert "guard_cases=16384" in result.stdout
    assert "device_transport=none" in result.stdout
