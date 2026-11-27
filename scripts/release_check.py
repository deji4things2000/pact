from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def _run_step(name: str, command: list[str], log_dir: Path, cwd: Path = ROOT) -> None:
    log_path = log_dir / f"{name}.log"
    with log_path.open("w", encoding="utf-8") as log:
        log.write(f"$ {' '.join(command)}\n")
        log.flush()
        completed = subprocess.run(
            command,
            cwd=cwd,
            env={
                **os.environ,
                "COVERAGE_FILE": str(log_dir / ".coverage"),
                "PYTHONPATH": str(ROOT / "src"),
            },
            stdout=log,
            stderr=subprocess.STDOUT,
            check=False,
        )
    if completed.returncode:
        raise RuntimeError(
            f"Release step {name!r} failed with exit code {completed.returncode}; "
            f"see {log_path}"
        )
    print(f"PASS {name}: {log_path}")


def _write_config(path: Path, *, output_dir: Path, split_path: Path, seed: int = 700) -> None:
    config = yaml.safe_load((ROOT / "configs/experiment.yaml").read_text(encoding="utf-8"))
    config.update(
        {
            "seed": seed,
            "episodes": 10,
            "episode_duration_s": 0.1,
            "output_dir": str(output_dir),
            "split_manifest": str(split_path),
        }
    )
    path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")


def _validate_expanded_negative_matrix(path: Path) -> None:
    with path.open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    expected_ids = {f"E-N{index:02d}" for index in range(1, 26)}
    matrix_rows = [row for row in rows if row["id"].startswith("E-N")]
    actual_ids = {row["id"] for row in matrix_rows}
    if actual_ids != expected_ids:
        missing = sorted(expected_ids - actual_ids)
        unexpected = sorted(actual_ids - expected_ids)
        raise RuntimeError(
            f"Expanded negative matrix IDs are incomplete; missing={missing}, "
            f"unexpected={unexpected}"
        )
    if len(matrix_rows) != 47:
        raise RuntimeError(
            f"Expanded negative matrix must contain 47 executed evidence rows, "
            f"found {len(matrix_rows)}"
        )
    split_cases = {"E-N19", "E-N20", "E-N21"}
    for case_id in sorted(expected_ids):
        case_rows = [row for row in matrix_rows if row["id"] == case_id]
        paths = {row["validation_path"] for row in case_rows}
        expected_paths = (
            (
                {"CLI split subprocess and group-isolation assertion"}
                if case_id == "E-N21"
                else {"CLI split subprocess"}
            )
            if case_id in split_cases
            else {
                "production_episode_validator",
                "standalone_parquet_validator",
            }
        )
        expected_count = 1 if case_id in split_cases else 2
        if (
            paths != expected_paths
            or len(case_rows) != expected_count
            or any(row["status"] != "passed" for row in case_rows)
        ):
            raise RuntimeError(
                f"Expanded negative matrix {case_id} failed or omitted a required "
                f"validation path: paths={sorted(paths)}"
            )
        if any(not row["actual_reason"] for row in case_rows):
            raise RuntimeError(
                f"Expanded negative matrix {case_id} lacks an actual rejection/result"
            )
        if any("run_matrix[" not in row["test_function"] for row in case_rows):
            raise RuntimeError(
                f"Expanded negative matrix {case_id} lacks its exact harness case"
            )
    for control_id in ("POSITIVE_LATENCY", "POSITIVE_DROPOUT", "POSITIVE_STALE"):
        controls = [row for row in rows if row["id"] == control_id]
        if (
            {row["validation_path"] for row in controls}
            != {"production_episode_validator", "standalone_parquet_validator"}
            or any(row["status"] != "passed" for row in controls)
        ):
            raise RuntimeError(
                f"Receiver-history positive control {control_id} is missing or failed"
            )


def _rebase_reused_manifests(source: Path, destination: Path) -> None:
    for manifest_path in sorted(destination.rglob("*_manifest.json")):
        if manifest_path.name == "split_manifest.json":
            continue
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        roles = manifest.get("artifact_roles")
        hashes = manifest.get("artifact_sha256")
        if not isinstance(roles, dict) or not isinstance(hashes, dict):
            raise TypeError(f"Reused episode manifest is malformed: {manifest_path}")
        path_map = {}
        for role, source_text in roles.items():
            source_path = Path(source_text)
            try:
                relative_path = source_path.relative_to(source)
            except ValueError:
                parts = source_path.parts
                try:
                    anchor = parts.index("representative-artifacts")
                except ValueError as exc:
                    raise ValueError(
                        f"Cannot rebase reused artifact path {source_path}"
                    ) from exc
                relative_path = Path(*parts[anchor + 1 :])
            destination_path = (destination / relative_path).resolve()
            if not destination_path.is_file():
                raise FileNotFoundError(
                    f"Copied reused artifact is missing: {destination_path}"
                )
            expected_hash = hashes.get(source_text)
            actual_hash = hashlib.sha256(destination_path.read_bytes()).hexdigest()
            if expected_hash != actual_hash:
                raise ValueError(
                    f"Copied reused artifact hash differs for role {role}: "
                    f"{destination_path}"
                )
            path_map[source_text] = str(destination_path)
        manifest["artifact_roles"] = {
            role: path_map[source_text] for role, source_text in roles.items()
        }
        manifest["artifact_paths"] = [
            path_map[source_text] for source_text in manifest["artifact_paths"]
        ]
        manifest["artifact_sha256"] = {
            path_map[source_text]: digest for source_text, digest in hashes.items()
        }
        manifest_path.write_text(
            json.dumps(manifest, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )


def run_release_gate(log_root: Path, reuse_evidence_dir: Path | None = None) -> Path:
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    log_dir = log_root / f"m1e-final-{run_id}"
    log_dir.mkdir(parents=True, exist_ok=False)

    try:
        with tempfile.TemporaryDirectory(prefix="m1e-release-"):
            _run_step(
                "pytest-coverage",
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "--cov=secure_robot_navigation.simulation",
                    "--cov=secure_robot_navigation.estimation.nominal",
                    "--cov=secure_robot_navigation.semantic_validation",
                    "--cov-report=term-missing",
                    f"--cov-report=xml:{log_dir / 'coverage.xml'}",
                    f"--cov-report=html:{log_dir / 'coverage-html'}",
                    "--cov-fail-under=85",
                ],
                log_dir,
            )
            _run_step(
                "simulation-core-coverage",
                [
                    sys.executable,
                    "-m",
                    "coverage",
                    "report",
                    "--fail-under=85",
                    "--include=*/secure_robot_navigation/simulation/*,*/secure_robot_navigation/estimation/nominal.py",
                ],
                log_dir,
            )
            _run_step("ruff", [sys.executable, "-m", "ruff", "check", "src", "tests", "scripts"], log_dir)
            _run_step(
                "manifest-negative-tests",
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "tests/unit/test_m1d_manifest.py",
                    "tests/integration/test_m1d_negative_matrix.py",
                    "tests/integration/test_m1d_parquet_validation.py",
                    "tests/integration/test_m1d_remaining_runtime_fixes.py",
                    "tests/integration/test_m1e_semantic_validation.py",
                    "tests/unit/test_split_manifest.py",
                    "-q",
                ],
                log_dir,
            )
            _run_step(
                "m1e-negative-evidence",
                [
                    sys.executable,
                    "scripts/m1e_negative_evidence.py",
                    "--output",
                    str(log_dir / "parquet_negative_test_results.csv"),
                ],
                log_dir,
            )
            expanded_matrix_path = log_dir / "expanded_negative_matrix_traceability.csv"
            _run_step(
                "m1e-expanded-negative-matrix",
                [
                    sys.executable,
                    "scripts/m1e_expanded_negative_matrix.py",
                    "--output",
                    str(expanded_matrix_path),
                    "--evidence-dir",
                    str(log_dir / "expanded-negative-matrix"),
                ],
                log_dir,
            )
            _validate_expanded_negative_matrix(expanded_matrix_path)
            _run_step(
                "cli-help",
                [sys.executable, "-m", "secure_robot_navigation.cli", "--help"],
                log_dir,
            )

            cli_output = log_dir / "cli-output"
            cli_output.mkdir()
            cli_config = log_dir / "release_experiment.yaml"
            split_manifest = log_dir / "split_manifest.json"
            _write_config(
                cli_config,
                output_dir=cli_output,
                split_path=split_manifest,
            )
            _run_step(
                "cli-simulate",
                [
                    sys.executable,
                    "-m",
                    "secure_robot_navigation.cli",
                    "simulate",
                    "--config",
                    str(cli_config),
                    "--seed",
                    "701",
                ],
                log_dir,
            )
            _run_step(
                "cli-generate",
                [
                    sys.executable,
                    "-m",
                    "secure_robot_navigation.cli",
                    "generate",
                    "--config",
                    str(cli_config),
                    "--episodes",
                    "10",
                ],
                log_dir,
            )
            _run_step(
                "cli-split",
                [
                    sys.executable,
                    "-m",
                    "secure_robot_navigation.cli",
                    "split",
                    "--config",
                    str(cli_config),
                ],
                log_dir,
            )
            generated = json.loads(
                (cli_output / "generation_manifest.json").read_text(encoding="utf-8")
            )
            if not generated:
                raise RuntimeError("CLI generate produced no episodes")
            parquet_validation = [
                sys.executable,
                "scripts/validate_parquet_integrity.py",
            ]
            for episode in generated:
                parquet_validation.extend(
                    ["--manifest", str(episode["manifest_path"])]
                )
            parquet_validation.extend(
                [
                    "--output-dir",
                    str(log_dir / "parquet-validation"),
                    "--negative-tests-csv",
                    str(log_dir / "parquet_negative_test_results.csv"),
                ]
            )
            _run_step(
                "parquet-integrity",
                parquet_validation,
                log_dir,
            )
            episode_id = str(generated[0]["episode_id"])
            _run_step(
                "cli-plot",
                [
                    sys.executable,
                    "-m",
                    "secure_robot_navigation.cli",
                    "plot",
                    "--config",
                    str(cli_config),
                    "--episode-id",
                    episode_id,
                ],
                log_dir,
            )
            plot_path = cli_output / f"trajectory_{episode_id}.png"
            if not plot_path.is_file():
                raise RuntimeError("CLI plot did not create the requested trajectory image")

            if reuse_evidence_dir is None:
                _run_step(
                    "m1e-representative-and-robustness-artifacts",
                    [
                        sys.executable,
                        "scripts/m1e_generate_evidence.py",
                        "--output-dir",
                        str(log_dir / "representative-artifacts"),
                    ],
                    log_dir,
                )
            else:
                source_evidence = reuse_evidence_dir.resolve()
                if not source_evidence.is_dir():
                    raise FileNotFoundError(
                        f"reuse evidence directory does not exist: {source_evidence}"
                    )
                shutil.copytree(
                    source_evidence, log_dir / "representative-artifacts"
                )
                _rebase_reused_manifests(
                    source_evidence.resolve(),
                    (log_dir / "representative-artifacts").resolve(),
                )
                (log_dir / "m1e-representative-and-robustness-artifacts.log").write_text(
                    f"Reused previously generated evidence without rerunning seeds: "
                    f"{source_evidence}\n",
                    encoding="utf-8",
                )
            evidence_manifests = sorted(
                path
                for path in (log_dir / "representative-artifacts").rglob(
                    "*_manifest.json"
                )
                if path.name != "split_manifest.json"
            )
            if len(evidence_manifests) != 10:
                raise RuntimeError(
                    "M1E evidence generation must produce five representative and "
                    "five robustness episode manifests"
                )
            artifact_validation = [
                sys.executable,
                "scripts/validate_parquet_integrity.py",
            ]
            for manifest_path in evidence_manifests:
                artifact_validation.extend(["--manifest", str(manifest_path)])
            artifact_validation.extend(
                [
                    "--output-dir",
                    str(log_dir / "representative-artifacts/parquet-validation"),
                    "--negative-tests-csv",
                    str(log_dir / "parquet_negative_test_results.csv"),
                ]
            )
            _run_step("m1e-artifact-validation", artifact_validation, log_dir)

            _run_step(
                "robustness",
                [
                    sys.executable,
                    "scripts/robustness_validation.py",
                    "--output",
                    str(log_dir / "robustness.csv"),
                ],
                log_dir,
            )
            for suite, start_seed, mode in (
                ("historical-operational", 200, "operational"),
                ("heldout-operational", 500, "operational"),
                ("heldout-ideal-state-diagnostic", 500, "ideal-state-diagnostic"),
                ("m1e-heldout-operational", 900, "operational"),
                ("m1e-heldout-ideal-state-diagnostic", 900, "ideal-state-diagnostic"),
            ):
                _run_step(
                    suite,
                    [
                        sys.executable,
                        "scripts/nominal_validation.py",
                        "--start-seed",
                        str(start_seed),
                        "--output",
                        str(log_dir / f"{suite}.csv"),
                        "--mode",
                        mode,
                    ],
                    log_dir,
                )

            split = json.loads(split_manifest.read_text(encoding="utf-8"))
            from secure_robot_navigation.cli import _validate_split_manifest

            _validate_split_manifest(split)
            if not all(
                split.get(key)
                for key in ("train", "val", "test", "pairwise_disjoint", "group_disjoint")
            ):
                raise RuntimeError("CLI split did not produce nonempty, disjoint partitions")

        (log_dir / "release_gate.json").write_text(
            json.dumps(
                {
                    "schema_version": "m1e-release-gate/v1",
                    "run_id": run_id,
                    "status": "passed",
                    "log_directory": str(log_dir.resolve()),
                },
                indent=2,
                allow_nan=False,
            )
            + "\n",
            encoding="utf-8",
        )
    except Exception as exc:
        (log_dir / "release_gate.json").write_text(
            json.dumps(
                {
                    "schema_version": "m1e-release-gate/v1",
                    "run_id": run_id,
                    "status": "failed",
                    "error": str(exc),
                    "log_directory": str(log_dir.resolve()),
                },
                indent=2,
                allow_nan=False,
            )
            + "\n",
            encoding="utf-8",
        )
        raise
    return log_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Milestone 1E release gate.")
    parser.add_argument(
        "--log-root",
        type=Path,
        default=ROOT / "docs" / "review_logs",
        help="Persistent directory for actual command logs and validation CSVs.",
    )
    parser.add_argument(
        "--reuse-evidence-dir",
        type=Path,
        help="Reuse validated, previously generated episode artifacts without rerunning their seeds.",
    )
    args = parser.parse_args()
    try:
        log_dir = run_release_gate(
            args.log_root.resolve(),
            args.reuse_evidence_dir.resolve() if args.reuse_evidence_dir else None,
        )
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
        print(f"Release gate failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    print(f"Release gate passed. Evidence: {log_dir}")


if __name__ == "__main__":
    main()
