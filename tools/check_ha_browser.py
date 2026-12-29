"""Run real Chromium journeys against installed HA ZIPs and synthetic local peers."""

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from contextlib import suppress
from pathlib import Path

from check_ha_end_to_end import COMMON_CHECKS, reviewed_stage
from check_ha_upgrade import install_archive

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests_e2e"))
from browser_contract import (
    BROWSER_CHECKS,
    CASES,
    SCREENSHOTS,
    reviewed_failure,
    screenshot_name,
)


class BrowserLabFailure(RuntimeError):
    """Fixed public failure; raw diagnostics stay in the optional local log."""


def native_failure_sites(log):
    """Publish only error-class enums and installed-code fingerprints, no logs."""
    marker = "Error handling message: Unknown error"
    if marker not in log:
        return {"native_error_classes": [], "native_code_sites": []}
    lines = log.rsplit(marker, 1)[1].splitlines()
    sites, classes = [], set()
    allowed = {
        "AttributeError",
        "TypeError",
        "KeyError",
        "ValueError",
        "RuntimeError",
        "ImportError",
        "ModuleNotFoundError",
        "FileNotFoundError",
        "OSError",
        "AssertionError",
        "TimeoutError",
        "NotImplementedError",
        "sqlite3.OperationalError",
    }
    for line in lines[1:500]:
        if re.match(r"\d{4}-\d{2}-\d{2} ", line):
            break
        for name in allowed:
            if line.startswith(name + ":"):
                classes.add(name)
        match = re.match(r'\s+File "([^"]+)", line (\d+),', line)
        if not match:
            continue
        module = match[1].partition("/site-packages/")[2]
        number = int(match[2])
        if (
            re.fullmatch(r"[A-Za-z0-9_/-]+\.py", module)
            and ".." not in module
            and 0 < number < 100000
        ):
            item = {
                "code_sha256": hashlib.sha256(module.encode()).hexdigest(),
                "line": number,
            }
            if item not in sites:
                sites.append(item)
    return {"native_error_classes": sorted(classes), "native_code_sites": sites[-16:]}


def run_worker(arguments, work, environment, log):
    """A timeout must also close the Node/Chromium child process group."""
    with subprocess.Popen(
        arguments,
        cwd=work,
        env=environment,
        stdout=log,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    ) as process:
        try:
            return process.wait(timeout=300)
        except BaseException:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            raise


def browser_cache():
    explicit = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if explicit == "0":
        raise ValueError(
            "Use an explicit browser cache directory, not package-local mode"
        )
    if explicit:
        return str(Path(explicit).absolute())
    default = (
        Path.home() / "Library/Caches/ms-playwright"
        if sys.platform == "darwin"
        else Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
        / "ms-playwright"
    )
    return str(default.absolute())


def run_browser_lab(archive, python, output, cases=CASES, debug_log=None):
    if (
        not cases
        or len(cases) != len(set(cases))
        or any(case not in CASES for case in cases)
    ):
        raise ValueError("Select distinct known browser cases")
    root = Path(__file__).resolve().parents[1]
    output = output.absolute()
    output.mkdir(parents=True, exist_ok=True)
    report_path = output / "report.json"
    report_path.unlink(missing_ok=True)
    for case in cases:
        (output / ("browser-" + case + "-failure.json")).unlink(missing_ok=True)
        for stage in SCREENSHOTS:
            (output / screenshot_name(case, stage)).unlink(missing_ok=True)
    if debug_log:
        debug_log.parent.mkdir(parents=True, exist_ok=True)
        debug_log.write_text("")
    cache = browser_cache()
    report = {
        "synthetic_only": True,
        "physical_acceptance": False,
        "status": "running",
        "requested_cases": list(cases),
        "cases": [],
    }
    for case in cases:
        phase = "browser-" + case
        try:
            with tempfile.TemporaryDirectory(prefix="inateck-browser-") as temporary:
                work = Path(temporary)
                config, lab, scratch = work / "ha", work / "lab", work / "tmp"
                for directory in (config, lab, scratch):
                    directory.mkdir()
                artifact = install_archive(archive, config)
                if report.get("artifact", artifact) != artifact:
                    raise ValueError("Artifact changed during browser cases")
                report["artifact"] = artifact
                for name in (
                    "worker.py",
                    "peers.py",
                    "browser_scenarios.py",
                    "browser_contract.py",
                ):
                    shutil.copy2(root / "tests_e2e" / name, lab / name)
                (config / "configuration.yaml").write_text(
                    "homeassistant:\n  name: Synthetic browser lab\n  latitude: 0\n  longitude: 0\n"
                    "  elevation: 0\n  time_zone: UTC\n  country: AT\n  currency: EUR\nlogger:\n  default: warning\n"
                    "recorder:\n"
                )
                environment = {
                    key: value
                    for key, value in os.environ.items()
                    if key in {"PATH", "LANG", "LC_ALL", "SYSTEMROOT"}
                }
                environment.update(
                    {
                        "HOME": str(work),
                        "TMPDIR": str(scratch),
                        "TMP": str(scratch),
                        "TEMP": str(scratch),
                        "PLAYWRIGHT_BROWSERS_PATH": cache,
                        "INATECK_BROWSER_OUTPUT": str(output),
                    }
                )
                result_path = work / "result.json"
                with (debug_log or work / "debug.log").open("a") as log:
                    log.write("\n--- " + phase + " ---\n")
                    log.flush()
                    code = run_worker(
                        [
                            python,
                            "-I",
                            str(lab / "worker.py"),
                            str(config),
                            phase,
                            str(result_path),
                        ],
                        work,
                        environment,
                        log,
                    )
                if (
                    code
                    or not result_path.is_file()
                    or result_path.stat().st_size > 32768
                ):
                    diagnostic = (debug_log or work / "debug.log").read_text()
                    print(json.dumps(native_failure_sites(diagnostic)))
                    raise ValueError("Browser worker failed")
                stage = reviewed_stage(
                    json.loads(result_path.read_text()),
                    phase,
                    expected_checks=COMMON_CHECKS | BROWSER_CHECKS,
                )
                for name in SCREENSHOTS[:-1]:
                    image = output / screenshot_name(case, name)
                    if (
                        not image.is_file()
                        or not 8 < image.stat().st_size <= 2 * 1024 * 1024
                    ):
                        raise ValueError("Missing or oversized browser screenshot")
                    with image.open("rb") as stream:
                        if stream.read(8) != b"\x89PNG\r\n\x1a\n":
                            raise ValueError("Invalid screenshot type")
                report["cases"].append(stage)
                print(
                    f"Browser lab: {case} passed ({len(stage['checks'])} checks)",
                    flush=True,
                )
        except (subprocess.TimeoutExpired, OSError, RuntimeError, ValueError):
            report.update(status="failed", failed_case=case)
            failure = output / (phase + "-failure.json")
            if failure.is_file() and failure.stat().st_size <= 8192:
                with suppress(ValueError, OSError):
                    report["failure_diagnostics"] = reviewed_failure(
                        json.loads(failure.read_text())
                    )
            report_path.write_text(json.dumps(report, indent=2) + "\n")
            raise BrowserLabFailure(
                "Browser lab failed: "
                + case
                + "; inspect its screenshot or use --debug-log"
            ) from None
    report["status"] = "passed"
    report_path.write_text(json.dumps(report, indent=2) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--output", type=Path, default=Path("dist/inateck-browser"))
    parser.add_argument("--case", choices=CASES, action="append")
    parser.add_argument("--debug-log", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads(
        (root / "custom_components/inateck_wallbox/manifest.json").read_text()
    )
    archive = (
        args.archive or root / "dist" / f"inateck-wallbox-ha-{manifest['version']}.zip"
    )
    try:
        report = run_browser_lab(
            archive, args.python, args.output, args.case or CASES, args.debug_log
        )
    except BrowserLabFailure as error:
        raise SystemExit(str(error)) from None
    print(f"Browser lab passed: {len(report['cases'])} real Chromium journeys")


if __name__ == "__main__":
    main()
