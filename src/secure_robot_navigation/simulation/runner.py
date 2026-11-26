import math
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .ackermann import Control, State, VehicleParams, bounded_control, rk4_step
from .collision import swept_collision
from .scenario import Scenario
from .tracking import pure_pursuit_control


@dataclass(frozen=True)
class EpisodeResult:
    episode_id: str
    map_id: str
    seed: int
    collision: bool
    goal_reached: bool
    timeout: bool
    steps: int
    final_distance_m: float


@dataclass(frozen=True)
class Termination:
    collision: bool
    goal: bool
    timeout: bool


def run_episode(
    scenario: Scenario,
    params: VehicleParams,
    seed: int,
    duration_s: float = 20.0,
    goal_tolerance_m: float = 0.20,
    export_prefix: str | Path | None = None,
) -> tuple[EpisodeResult, pd.DataFrame]:
    state = State(*scenario.start)
    current_steering = 0.0
    rows: list[dict[str, float | str | int | bool]] = []
    collision = False
    goal_reached = False
    timeout = True
    steps = int(duration_s / params.dt_s)
    distance_traveled = 0.0

    for i in range(steps):
        t = i * params.dt_s
        distance = math.hypot(state.x - scenario.goal[0], state.y - scenario.goal[1])
        if distance <= goal_tolerance_m:
            goal_reached = True
            timeout = False
            break
        intended = pure_pursuit_control(
            state,
            list(scenario.waypoints),
            params.wheelbase_m,
            max_speed=params.max_speed_m_s,
            max_steering=params.max_steering_rad,
        )
        bounded, current_steering = bounded_control(intended, state, params, current_steering)
        if params.actuator_tau_s > 0:
            # First-order steering actuator: separate actual feedback from command.
            current_steering += (
                (bounded.steering - current_steering) * params.dt_s / params.actuator_tau_s
            )
            bounded = bounded_control(
                Control(bounded.acceleration, current_steering), state, params, current_steering
            )
        previous = state
        state = rk4_step(state, bounded, params)
        distance_traveled += math.hypot(state.x - previous.x, state.y - previous.y)
        if swept_collision(previous, state, params, scenario.map_data):
            collision = True
            timeout = False
            break
        rows.append(
            {
                "episode_id": f"{seed:08d}",
                "map_id": scenario.map_id,
                "seed": seed,
                "timestamp_s": t,
                "dt_s": params.dt_s,
                "x_m": state.x,
                "y_m": state.y,
                "psi_rad": state.psi,
                "speed_m_s": state.v,
                "intended_accel_m_s2": intended.acceleration,
                "intended_steering_rad": intended.steering,
                "applied_accel_m_s2": bounded.acceleration,
                "applied_steering_rad": current_steering,
            }
        )
    else:
        timeout = not goal_reached
    final_distance = math.hypot(state.x - scenario.goal[0], state.y - scenario.goal[1])
    result = EpisodeResult(
        episode_id=f"{seed:08d}",
        map_id=scenario.map_id,
        seed=seed,
        collision=collision,
        goal_reached=goal_reached,
        timeout=timeout,
        steps=len(rows),
        final_distance_m=final_distance,
    )
    frame = pd.DataFrame(rows)
    if export_prefix:
        prefix = Path(export_prefix)
        prefix.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(str(prefix) + ".csv", index=False)
        frame.to_parquet(str(prefix) + ".parquet", index=False)
    return result, frame
