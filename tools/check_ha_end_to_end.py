"""Run the trusted component ZIP in three real HA processes, on loopback only."""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from check_ha_upgrade import install_archive

COMMON_CHECKS = {
    "native_loopback_environment",
    "untrusted_tls_rejected",
    "trusted_https_verified",
    "no_control_or_topic_violations",
    "no_external_connections",
    "peer_cleanup",
}
RESTART_CHECKS = {
    "native_saved_entry_loaded",
    "registry_identity_persisted",
    "journal_and_tariff_persisted",
    "shutdown_segment_uncertain",
    "no_cached_charging_after_restart",
    "restart_no_cloud_requests",
}
PHASE_CHECKS = {
    "setup": COMMON_CHECKS
    | {
        "empty_native_storage",
        "explicit_consent_required",
        "cancelled_setup_no_cache",
        "pinned_synthetic_bootstrap",
        "wrong_password_rejected",
        "unsupported_device_rejected",
        "native_setup_https_mqtt",
        "password_not_stored",
        "retained_unavailable",
        "retained_rejected",
        "delayed_unavailable",
        "delayed_rejected",
        "malformed_unavailable",
        "malformed_rejected",
        "missing_unavailable",
        "broker_outage_unavailable",
        "broker_reconnect_real_client",
        "cloud_energy_never_inferred",
        "local_preferred_closes_cloud",
        "local_energy_and_cost",
        "native_csv_export",
        "csv_has_no_account_data",
        "local_data_gap_uncertain",
    },
    "restart": COMMON_CHECKS
    | RESTART_CHECKS
    | {
        "expired_auth_no_measurements",
        "reauth_preserves_identity",
        "restart_uses_cached_bootstrap",
    },
    "final": COMMON_CHECKS
    | RESTART_CHECKS
    | {
        "no_phantom_journal_session",
        "native_journal_store_exists",
        "removal_cleans_journal_store",
        "removal_preserves_source",
    },
}
COUNTERS = {
    "http_counts": {"app", "login", "profile", "devices"},
    "mqtt_counts": {"connections", "reads", "server_reads", "replies", "violations"},
}


class LabFailure(RuntimeError):
    """Fixed failure summary plus already-reviewed stages, never raw logs."""

    def __init__(self, report):
        self.report = report
        super().__init__(
            f"Native HA lab failed in {report['failed_phase']}; rerun with --debug-log for synthetic-only diagnostics"
        )


def run_stage(python, lab, config, phase, output, work, environment, log):
    with log.open("a") as stream:
        stream.write(f"\n--- {phase} ---\n")
        stream.flush()
        result = subprocess.run(
            [python, "-I", str(lab / "worker.py"), str(config), phase, str(output)],
            cwd=work,
            env=environment,
            stdout=stream,
            stderr=subprocess.STDOUT,
            timeout=240,
            check=False,
        )
    if result.returncode or not output.is_file():
        raise RuntimeError("Native process failed")
    if output.stat().st_size > 32768:
        raise ValueError("Lab report size limit")
    return reviewed_stage(json.loads(output.read_text()), phase)


def reviewed_stage(stage, phase, *, expected_checks=None):
    """Allow only fixed check names, bounded counters and HA version in reports."""
    if (
        not isinstance(stage, dict)
        or set(stage) != {"phase", "ha_version", "checks", *COUNTERS}
        or stage["phase"] != phase
        or not isinstance(stage["ha_version"], str)
        or re.fullmatch(r"\d{4}\.\d{1,2}\.\d{1,3}", stage["ha_version"]) is None
        or not isinstance(stage["checks"], dict)
        or set(stage["checks"])
        != (PHASE_CHECKS[phase] if expected_checks is None else expected_checks)
        or not all(value is True for value in stage["checks"].values())
    ):
        raise ValueError("Invalid lab report structure")
    for key, names in COUNTERS.items():
        if (
            not isinstance(stage[key], dict)
            or set(stage[key]) != names
            or not all(type(v) is int and 0 <= v <= 100000 for v in stage[key].values())
        ):
            raise ValueError("Invalid lab counters")
    return stage


def run_lab(archive: Path, python: str, *, debug_log: Path | None = None):
    root = Path(__file__).resolve().parents[1]
    report = {
        "synthetic_only": True,
        "physical_acceptance": False,
        "status": "running",
        "phases": [],
    }
    with tempfile.TemporaryDirectory(prefix="inateck-e2e-") as temporary:
        work = Path(temporary)
        config, lab = work / "ha", work / "lab"
        config.mkdir()
        lab.mkdir()
        scratch = work / "tmp"
        scratch.mkdir()
        report["artifact"] = install_archive(archive, config)
        for name in ("worker.py", "peers.py"):
            shutil.copy2(root / "tests_e2e" / name, lab / name)
        (config / "configuration.yaml").write_text(
            "homeassistant:\n  name: Synthetic lab\n  latitude: 0\n  longitude: 0\n"
            "  elevation: 0\n  time_zone: UTC\n  country: AT\n  currency: EUR\n"
            "logger:\n  default: warning\n"
        )
        environment = {
            key: value
            for key, value in os.environ.items()
            if key in {"PATH", "LANG", "LC_ALL", "SYSTEMROOT", "TMPDIR", "TMP", "TEMP"}
        }
        environment["HOME"] = str(work)
        environment.update({key: str(scratch) for key in ("TMPDIR", "TMP", "TEMP")})
        if debug_log:
            debug_log.parent.mkdir(parents=True, exist_ok=True)
            debug_log.write_text("")
        for phase in ("setup", "restart", "final"):
            output = work / (phase + ".json")
            try:
                stage = run_stage(
                    python,
                    lab,
                    config,
                    phase,
                    output,
                    work,
                    environment,
                    debug_log or work / "diagnostics.log",
                )
            except (subprocess.TimeoutExpired, OSError, RuntimeError, ValueError):
                report.update(status="failed", failed_phase=phase)
                raise LabFailure(report) from None
            report["phases"].append(stage)
            print(
                f"Native HA lab: {phase} passed ({len(stage['checks'])} checks)",
                flush=True,
            )
    report["status"] = "passed"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument(
        "--report", type=Path, default=Path("dist/inateck-end-to-end.json")
    )
    parser.add_argument(
        "--debug-log",
        type=Path,
        help="Optional raw log, synthetic lab only; not a CI artifact",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    archive = args.archive
    if archive is None:
        manifest = json.loads(
            (root / "custom_components/inateck_wallbox/manifest.json").read_text()
        )
        archive = root / "dist" / f"inateck-wallbox-ha-{manifest['version']}.zip"
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.unlink(missing_ok=True)
    try:
        report = run_lab(archive.resolve(), args.python, debug_log=args.debug_log)
    except LabFailure as error:
        args.report.write_text(json.dumps(error.report, indent=2) + "\n")
        raise SystemExit(str(error)) from None
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    print(
        f"Native HA lab passed: {sum(len(p['checks']) for p in report['phases'])} checks across 3 fresh processes"
    )


if __name__ == "__main__":
    main()
