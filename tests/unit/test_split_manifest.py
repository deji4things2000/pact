import copy

import pytest

from secure_robot_navigation.cli import _validate_split_manifest


@pytest.fixture
def valid_split():
    return {
        "train": ["episode-a", "episode-b"],
        "val": ["episode-c"],
        "test": ["episode-d"],
        "scenario_groups": {
            "episode-a": "map-a",
            "episode-b": "map-a",
            "episode-c": "map-b",
            "episode-d": "map-c",
        },
        "group_partitions": {
            "train": ["map-a"],
            "val": ["map-b"],
            "test": ["map-c"],
        },
        "expected_episodes": 4,
        "partitioned_episodes": 4,
        "all_expected_partitioned": True,
        "pairwise_disjoint": True,
        "group_disjoint": True,
    }


def test_split_manifest_accepts_complete_group_isolated_partition(valid_split):
    _validate_split_manifest(valid_split)


def test_split_manifest_rejects_scenario_group_leakage(valid_split):
    invalid = copy.deepcopy(valid_split)
    invalid["group_partitions"]["val"].append("map-a")

    with pytest.raises(ValueError, match="group leakage"):
        _validate_split_manifest(invalid)


def test_split_manifest_rejects_episode_assigned_to_wrong_group_partition(valid_split):
    invalid = copy.deepcopy(valid_split)
    invalid["val"].append("episode-a")
    invalid["train"].remove("episode-a")

    with pytest.raises(ValueError, match="scenario-group assignment"):
        _validate_split_manifest(invalid)


def test_split_manifest_rejects_duplicate_episode_id(valid_split):
    invalid = copy.deepcopy(valid_split)
    invalid["train"].append("episode-a")

    with pytest.raises(ValueError, match="duplicate"):
        _validate_split_manifest(invalid)
