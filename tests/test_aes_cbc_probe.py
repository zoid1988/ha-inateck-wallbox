"""Validate public NIST data independently and exercise the real C++ probe."""

import os
import shutil
import subprocess
from pathlib import Path

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


def test_known_answer_data_and_native_probe_contract(tmp_path):
    key = bytes.fromhex("2b7e151628aed2a6abf7158809cf4f3c")
    iv = bytes(range(16))
    plain = bytes.fromhex("6bc1bee22e409f96e93d7e117393172a")
    cipher = bytes.fromhex("7649abac8119b246cee98e9b12e9197d")
    encrypt = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    assert encrypt.update(plain) + encrypt.finalize() == cipher
    decrypt = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    assert decrypt.update(cipher) + decrypt.finalize() == plain
    root = Path(__file__).resolve().parents[1]
    compiler = os.environ.get("CXX") or shutil.which("c++")
    assert compiler, "A C++17 compiler is required"
    binary = tmp_path / "aes-cbc-probe"
    subprocess.run(
        [
            compiler,
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-O1",
            "-I",
            str(root / "include"),
            str(root / "tests/native/aes_cbc_probe.cpp"),
            "-o",
            str(binary),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    result = subprocess.run([str(binary)], check=True, capture_output=True, text=True)
    assert result.stdout == "known_answer_contract=passed hardware=not_used\n"
