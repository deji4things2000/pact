import math
from dataclasses import dataclass

from ..simulation.ackermann import State, wrap_angle


@dataclass
class NominalObservationEstimator:
    """Causal predictor-corrector driven only by measured observations."""

    x: float = 0.0
    y: float = 0.0
    psi: float = 0.0
    v: float = 0.0
    initialized: bool = False
    last_time_s: float | None = None
    _last_imu_yaw_rate: float = 0.0
    _last_gnss_measurement_time_s: float | None = None
    _last_odometry_measurement_time_s: float | None = None
    _last_imu_measurement_time_s: float | None = None
    gnss_gain: float = 0.35
    velocity_gain: float = 0.5
    heading_prior_rad: float = 0.0
    max_imu_age_s: float | None = 0.5
    max_speed_m_s: float = 1.0
    wheelbase_m: float = 0.26

    def initialize_pose(
        self,
        measured_x_m: float,
        measured_y_m: float,
        measured_psi_rad: float,
        time_s: float,
        measured_v_m_s: float = 0.0,
    ) -> State:
        self.x = measured_x_m
        self.y = measured_y_m
        self.psi = wrap_angle(measured_psi_rad)
        self.v = max(0.0, measured_v_m_s)
        self.initialized = True
        self.last_time_s = time_s
        return self.state

    @property
    def state(self) -> State:
        return State(x=self.x, y=self.y, psi=wrap_angle(self.psi), v=max(0.0, self.v))

    def update(
        self,
        measurement_time_s: float,
        gnss_valid: bool,
        gnss_x_m: float | None,
        gnss_y_m: float | None,
        odometry_valid: bool,
        wheel_speed_m_s: float | None,
        imu_valid: bool,
        imu_yaw_rate_rad_s: float | None,
        measurement_age_s: float = 0.0,
        gnss_measurement_time_s: float | None = None,
        odometry_measurement_time_s: float | None = None,
        imu_measurement_time_s: float | None = None,
        issued_accel_m_s2: float = 0.0,
        issued_steering_rad: float = 0.0,
    ) -> State:
        decision_time_s = measurement_time_s
        if self.last_time_s is not None and decision_time_s < self.last_time_s:
            return self.state
        gnss_time = (
            decision_time_s if gnss_measurement_time_s is None else gnss_measurement_time_s
        )
        odometry_time = (
            decision_time_s
            if odometry_measurement_time_s is None
            else odometry_measurement_time_s
        )
        imu_time = decision_time_s if imu_measurement_time_s is None else imu_measurement_time_s
        if any(
            not math.isfinite(value) or value < 0 or value > decision_time_s + 1e-12
            for value in (gnss_time, odometry_time, imu_time)
        ):
            raise ValueError("measurement timestamps must be finite, nonnegative and causal")
        fresh_gnss = (
            gnss_valid
            and gnss_x_m is not None
            and gnss_y_m is not None
            and (
                self._last_gnss_measurement_time_s is None
                or gnss_time > self._last_gnss_measurement_time_s
            )
        )
        fresh_odometry = (
            odometry_valid
            and wheel_speed_m_s is not None
            and (
                self._last_odometry_measurement_time_s is None
                or odometry_time > self._last_odometry_measurement_time_s
            )
        )
        fresh_imu = (
            imu_valid
            and imu_yaw_rate_rad_s is not None
            and (
                self._last_imu_measurement_time_s is None
                or imu_time > self._last_imu_measurement_time_s
            )
        )
        if not self.initialized:
            if fresh_gnss:
                self.initialize_pose(
                    gnss_x_m,
                    gnss_y_m,
                    measured_psi_rad=self.heading_prior_rad,
                    time_s=decision_time_s,
                    measured_v_m_s=wheel_speed_m_s
                    if fresh_odometry
                    else 0.0,
                )
                self._last_gnss_measurement_time_s = gnss_time
                if fresh_odometry:
                    self._last_odometry_measurement_time_s = odometry_time
                if fresh_imu:
                    self._last_imu_yaw_rate = imu_yaw_rate_rad_s
                    self._last_imu_measurement_time_s = imu_time
            return self.state

        if not math.isfinite(issued_accel_m_s2) or not math.isfinite(issued_steering_rad):
            raise ValueError("issued commands must be finite")
        dt = 0.0 if self.last_time_s is None else decision_time_s - self.last_time_s
        yaw_rate = self._last_imu_yaw_rate
        imu_expired = (
            self._last_imu_measurement_time_s is not None
            and self.max_imu_age_s is not None
            and decision_time_s - self._last_imu_measurement_time_s > self.max_imu_age_s
        )
        if self._last_imu_measurement_time_s is None or imu_expired:
            yaw_rate = self.v / self.wheelbase_m * math.tan(issued_steering_rad)
        if dt > 0:
            previous_speed = self.v
            predicted_speed = max(
                0.0,
                min(self.max_speed_m_s, previous_speed + issued_accel_m_s2 * dt),
            )
            psi_mid = wrap_angle(self.psi + 0.5 * yaw_rate * dt)
            average_speed = 0.5 * (previous_speed + predicted_speed)
            self.x += average_speed * math.cos(psi_mid) * dt
            self.y += average_speed * math.sin(psi_mid) * dt
            self.psi = wrap_angle(self.psi + yaw_rate * dt)
            self.v = predicted_speed

        if fresh_odometry:
            age_s = decision_time_s - odometry_time
            if age_s <= max(dt, measurement_age_s) + 1e-9:
                self.v = (1.0 - self.velocity_gain) * self.v + self.velocity_gain * wheel_speed_m_s
            self._last_odometry_measurement_time_s = odometry_time
            self.v = max(0.0, self.v)

        if fresh_gnss:
            innovation_x = gnss_x_m - self.x
            innovation_y = gnss_y_m - self.y
            self.x += self.gnss_gain * innovation_x
            self.y += self.gnss_gain * innovation_y
            self._last_gnss_measurement_time_s = gnss_time

        if fresh_imu:
            self._last_imu_yaw_rate = imu_yaw_rate_rad_s
            self._last_imu_measurement_time_s = imu_time

        self.last_time_s = decision_time_s
        return self.state
