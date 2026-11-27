from secure_robot_navigation.simulation.scenario import (
    SCENARIO_FACTORIES,
    corridor_scenario,
    curved_scenario,
)


def test_scenario_families_are_distinct_and_seeded():
    assert set(SCENARIO_FACTORIES) == {"straight", "curved", "intersection", "corridor", "obstacle"}
    first = curved_scenario(1)
    second = curved_scenario(2)
    assert first.map_id != second.map_id
    assert first.waypoints != second.waypoints


def test_corridor_is_feasible_and_seed_changes_width():
    narrow = corridor_scenario(1)
    wide = corridor_scenario(20)
    assert narrow.start[0] == 0.0
    assert narrow.goal[0] > narrow.start[0]
    assert narrow.map_id != wide.map_id
