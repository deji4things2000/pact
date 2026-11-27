import pandas as pd
from pandas.testing import assert_frame_equal

from secure_robot_navigation.cli import load_vehicle
from secure_robot_navigation.config import load_yaml
from secure_robot_navigation.simulation.runner import run_episode
from secure_robot_navigation.simulation.scenario import straight_scenario


def test_csv_parquet_observational_exports(tmp_path):
    params = load_vehicle("configs/vehicle.yaml")
    sensors = load_yaml("configs/sensors.yaml")
    result, truth = run_episode(
        straight_scenario(42),
        params,
        42,
        duration_s=1.0,
        export_prefix=tmp_path / "episode",
        sensor_config=sensors,
    )
    observations_csv = pd.read_csv(tmp_path / "episode.observations.csv")
    observations_pq = pd.read_parquet(tmp_path / "episode.observations.parquet")
    operational_csv = pd.read_csv(tmp_path / "episode.operational.csv")
    operational_pq = pd.read_parquet(tmp_path / "episode.operational.parquet")
    observations_csv = observations_csv.astype(object).where(
        observations_csv.notna(), "<missing>"
    )
    observations_pq = observations_pq.astype(object).where(
        observations_pq.notna(), "<missing>"
    )
    assert_frame_equal(observations_csv, observations_pq, check_dtype=False)
    assert_frame_equal(operational_csv, operational_pq, check_dtype=False)
    assert truth["tick"].is_unique
    assert result.episode_id
