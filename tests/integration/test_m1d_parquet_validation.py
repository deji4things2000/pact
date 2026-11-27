import hashlib
import json
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))

from validate_parquet_integrity import main as parquet_validator_main
from validate_parquet_integrity import validate_episode

from secure_robot_navigation.cli import load_nominal_vehicle, load_vehicle
from secure_robot_navigation.data_schema import authoritative_schema_document
from secure_robot_navigation.simulation.runner import run_episode
from secure_robot_navigation.simulation.scenario import straight_scenario


@pytest.fixture
def exported_episode(tmp_path):
    prefix = tmp_path / "episode"
    run_episode(
        straight_scenario(42),
        load_vehicle(),
        seed=42,
        duration_s=0.1,
        export_prefix=prefix,
        nominal_config=load_nominal_vehicle(),
    )
    manifest_path = prefix.with_name(f"{prefix.name}_manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    return manifest_path, manifest


def _write_manifest(path: Path, manifest: dict) -> None:
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def _refresh_hash(manifest: dict, role: str) -> None:
    artifact_path = Path(manifest["artifact_roles"][role])
    manifest["artifact_sha256"][str(artifact_path)] = hashlib.sha256(
        artifact_path.read_bytes()
    ).hexdigest()


def test_standalone_validator_decodes_all_typed_tables(
    exported_episode, tmp_path, monkeypatch
):
    manifest_path, _ = exported_episode
    output = tmp_path / "decoded"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "validate_parquet_integrity.py",
            "--manifest",
            str(manifest_path),
            "--output-dir",
            str(output),
        ],
    )
    assert parquet_validator_main() == 0
    result = json.loads((output / "parquet_validation_report.json").read_text())

    assert result["status"] == "passed"
    assert set(result["results"][0]["rows"]) == {
        "truth",
        "observations",
        "acquisition",
        "operational",
    }
    for table in result["results"][0]["rows"]:
        assert (output / f"{manifest_path.stem}.{table}.decoded.csv").is_file()
        assert (output / f"{manifest_path.stem}.{table}.decoded.jsonl").is_file()
        assert (
            output / f"{manifest_path.stem}.{table}.decoded_from_parquet.csv"
        ).is_file()
        assert (
            output / f"{manifest_path.stem}.{table}.decoded_from_parquet.jsonl"
        ).is_file()
    assert (output / "PARQUET_VALIDATION_REPORT.md").is_file()
    assert json.loads(
        (Path(__file__).parents[2] / "schemas/authoritative_dataset_schemas.json").read_text()
    ) == authoritative_schema_document()


def test_standalone_validator_rejects_hash_correct_invalid_schema(
    exported_episode, tmp_path
):
    manifest_path, manifest = exported_episode
    parquet_path = Path(manifest["artifact_roles"]["truth_parquet"])
    table = pq.read_table(parquet_path)
    invalid = table.set_column(
        table.schema.get_field_index("tick"),
        "tick",
        table.column("tick").cast(pa.float64()),
    )
    pq.write_table(invalid, parquet_path)
    _refresh_hash(manifest, "truth_parquet")
    _write_manifest(manifest_path, manifest)

    with pytest.raises(ValueError, match="schema"):
        validate_episode(manifest_path, tmp_path / "decoded")


def test_standalone_validator_rejects_hash_correct_csv_parquet_mismatch(
    exported_episode, tmp_path
):
    manifest_path, manifest = exported_episode
    truth_csv = Path(manifest["artifact_roles"]["truth_csv"])
    lines = truth_csv.read_text(encoding="utf-8").splitlines()
    cells = lines[1].split(",")
    cells[10] = "123.456"
    lines[1] = ",".join(cells)
    truth_csv.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _refresh_hash(manifest, "truth_csv")
    _write_manifest(manifest_path, manifest)

    with pytest.raises(ValueError, match="mismatch"):
        validate_episode(manifest_path, tmp_path / "decoded")


def test_standalone_validator_rejects_manifest_schema_tampering(
    exported_episode, tmp_path
):
    manifest_path, manifest = exported_episode
    manifest["table_schemas"]["truth"]["dtypes"]["tick"] = "double"
    _write_manifest(manifest_path, manifest)

    with pytest.raises(ValueError, match="types"):
        validate_episode(manifest_path, tmp_path / "decoded")
