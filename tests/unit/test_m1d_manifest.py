import json
from argparse import Namespace

import pytest

from secure_robot_navigation.cli import command_split


def write_fake_split(tmp_path, monkeypatch):
    (tmp_path / "results").mkdir()
    (tmp_path / "data/splits").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    config = tmp_path / "experiment.yaml"
    config.write_text(
        "seed: 42\noutput_dir: results\n",
        encoding="utf-8",
    )
    return config


def test_split_rejects_fake_manifest_without_hashes(tmp_path, monkeypatch):
    (tmp_path / "results").mkdir()
    monkeypatch.chdir(tmp_path)
    results = tmp_path / "results"
    (results / "generation_manifest.json").write_text(
        json.dumps([{"episode_id": "fake", "seed": 42}]),
        encoding="utf-8",
    )
    (results / "fake_manifest.json").write_text(
        json.dumps({"episode_id": "fake"}),
        encoding="utf-8",
    )
    config = {"seed": 42, "output_dir": "results"}
    try:
        from secure_robot_navigation import cli

        original = cli.load_yaml
        cli.load_yaml = lambda _p: config
        cli.command_split(Namespace(config="experiment.yaml"))
        raise AssertionError("fake manifest accepted")
    except (ValueError, FileExistsError, FileNotFoundError):
        pass
    finally:
        cli.load_yaml = original


def test_split_rejects_missing_required_artifact(tmp_path, monkeypatch):
    (tmp_path / "results").mkdir()
    monkeypatch.chdir(tmp_path)
    results = tmp_path / "results"
    manifest = {
        "episode_id": "fake",
        "schema_version": "milestone-1d/v2",
        "artifact_sha256": {},
    }
    (results / "generation_manifest.json").write_text(
        json.dumps([{"episode_id": "fake", "seed": 42}]),
        encoding="utf-8",
    )
    (results / "fake_42_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    from secure_robot_navigation import cli

    original = cli.load_yaml
    cli.load_yaml = lambda _p: {"seed": 42, "output_dir": "results"}
    try:
        with pytest.raises(ValueError):
            command_split(Namespace(config="experiment.yaml"))
    finally:
        cli.load_yaml = original


def test_split_rejects_duplicate_episode_records(tmp_path, monkeypatch):
    (tmp_path / "results").mkdir()
    monkeypatch.chdir(tmp_path)
    duplicate = {"episode_id": "same-id", "seed": 42}
    (tmp_path / "results/generation_manifest.json").write_text(
        json.dumps([duplicate, duplicate]),
        encoding="utf-8",
    )
    from secure_robot_navigation import cli

    original = cli.load_yaml
    cli.load_yaml = lambda _path: {"seed": 42, "output_dir": "results"}
    try:
        with pytest.raises(ValueError, match="duplicate"):
            command_split(Namespace(config="experiment.yaml"))
    finally:
        cli.load_yaml = original
