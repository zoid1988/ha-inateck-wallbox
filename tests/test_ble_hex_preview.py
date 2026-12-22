"""Compile the example's actual display filter against HA state boundaries."""

import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def preview_binary(tmp_path_factory):
    root = Path(__file__).resolve().parents[1]
    example = (root / "examples/ble_receiver.yaml").read_text()
    body = textwrap.dedent(example.split("      - lambda: |-\n", 1)[1])
    directory = tmp_path_factory.mktemp("ble-hex-preview")
    source = directory / "preview.cpp"
    binary = directory / "preview"
    source.write_text(
        "#include <cstdint>\n#include <iostream>\n#include <string>\n"
        "std::string render(const std::string &x) {\n" + body + "\n}\n"
        "int main(int argc, char **argv) {\n"
        "  if (argc != 3) return 2;\n"
        "  std::string bytes(std::stoul(argv[1]), char(0));\n"
        "  const size_t offset = std::stoul(argv[2]);\n"
        "  for (size_t i = 0; i < bytes.size(); ++i) bytes[i] = char((i + offset) & 255);\n"
        "  std::cout << render(bytes);\n"
        "}\n"
    )
    compiler = shutil.which("c++")
    assert compiler, "A C++17 compiler is required"
    subprocess.run(
        [
            compiler,
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            str(source),
            "-o",
            str(binary),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return binary


@pytest.mark.parametrize(
    ("size", "offset"),
    [(size, 0) for size in (0, 1, 63, 64, 65, 85, 86, 193, 256, 8192)]
    + [(1, 128), (64, 240)],
)
def test_preview_is_bounded_and_truncation_is_explicit(preview_binary, size, offset):
    result = subprocess.run(
        [str(preview_binary), str(size), str(offset)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    prefix = " ".join(f"{(byte + offset) & 255:02X}" for byte in range(min(size, 64)))
    if size > 64:
        assert result == prefix + f" ... [{size} bytes; truncated]"
    else:
        assert result == prefix
    assert len(result) <= 255


def test_observation_example_disables_timeout_reboots():
    root = Path(__file__).resolve().parents[1]
    example = (root / "examples/ble_receiver.yaml").read_text()
    # Both network watchdogs are explicit; these are observation defaults.
    assert example.count("  reboot_timeout: 0s\n") == 2
