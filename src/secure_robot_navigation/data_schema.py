"""Authoritative typed schemas for the Milestone 1D episode artifacts."""

from __future__ import annotations

from collections.abc import Mapping

import pyarrow as pa

SCHEMA_VERSION = "milestone-1d/v2"
FLOAT_TOLERANCE_ABS = 1e-12
FLOAT_TOLERANCE_REL = 1e-12

CHANNELS = ("gnss", "imu", "odometry", "lidar", "steering_feedback")

TRUTH_FIELDS = (
    "episode_id",
    "scenario_group",
    "config_fingerprint",
    "tick",
    "scheduled",
    "channel_sequence",
    "freshness_age_s",
    "timestamp_s",
    "physical_time_s",
    "dt_s",
    "x_m",
    "y_m",
    "psi_rad",
    "speed_m_s",
    "actual_steering_rad",
    "target_accel_m_s2",
    "realized_accel_m_s2",
    "terminal_reason",
)

OBSERVATION_FIELDS = (
    "episode_id",
    "tick",
    "decision_time_s",
    *(
        name
        for channel in CHANNELS
        for name in (
            f"{channel}_valid",
            f"{channel}_fresh",
            f"{channel}_sequence",
            f"{channel}_received_sequence",
            f"{channel}_measurement_time_s",
            f"{channel}_arrival_time_s",
            f"{channel}_decision_time_s",
            f"{channel}_age_s",
            f"{channel}_stale",
            f"{channel}_status",
            *(
                ("gnss_x_m", "gnss_y_m")
                if channel == "gnss"
                else ("imu_yaw_rate_rad_s", "imu_accel_m_s2")
                if channel == "imu"
                else ("wheel_speed_m_s", "wheel_distance_m")
                if channel == "odometry"
                else ("lidar_ranges",)
                if channel == "lidar"
                else ("steering_feedback_rad",)
            ),
        )
    ),
)

ACQUISITION_FIELDS = (
    "channel",
    "sequence",
    "measurement_time_s",
    "arrival_time_s",
    "valid",
    "values",
    "units",
    "scheduled",
    "dropped",
    "status",
    "episode_id",
    "tick",
)

OPERATIONAL_FIELDS = (
    "episode_id",
    "tick",
    "command_issue_time_s",
    "command_application_start_s",
    "command_application_end_s",
    "estimator_decision_time_s",
    "message_ids_used",
    "command_estimate_x_m",
    "command_estimate_y_m",
    "command_estimate_psi_rad",
    "command_estimate_v_m_s",
    "intended_accel_m_s2",
    "intended_steering_rad",
)

TABLE_FIELDS = {
    "truth": TRUTH_FIELDS,
    "observations": OBSERVATION_FIELDS,
    "acquisition": ACQUISITION_FIELDS,
    "operational": OPERATIONAL_FIELDS,
}

_VALUE_STRUCT = pa.struct(
    [
        pa.field("gnss_x_m", pa.float64()),
        pa.field("gnss_y_m", pa.float64()),
        pa.field("imu_accel_m_s2", pa.float64()),
        pa.field("imu_yaw_rate_rad_s", pa.float64()),
        pa.field("lidar_ranges", pa.list_(pa.float64())),
        pa.field("odometry_steering_rad", pa.float64()),
        pa.field("steering_feedback_rad", pa.float64()),
        pa.field("wheel_distance_m", pa.float64()),
        pa.field("wheel_speed_m_s", pa.float64()),
    ]
)
_UNIT_STRUCT = pa.struct(
    [
        pa.field(name, pa.string())
        for name in (
            "gnss_x_m",
            "gnss_y_m",
            "imu_accel_m_s2",
            "imu_yaw_rate_rad_s",
            "lidar_ranges",
            "odometry_steering_rad",
            "steering_feedback_rad",
            "wheel_distance_m",
            "wheel_speed_m_s",
        )
    ]
)


def _arrow_type(table: str, column: str) -> pa.DataType:
    if table == "acquisition":
        if column == "values":
            return _VALUE_STRUCT
        if column == "units":
            return _UNIT_STRUCT
    if (
        column in {
            "episode_id",
            "scenario_group",
            "config_fingerprint",
            "channel",
            "status",
            "terminal_reason",
            "message_ids_used",
            "lidar_ranges",
        }
        or column.endswith("_status")
    ):
        return pa.string()
    if column in {"tick", "sequence", "channel_sequence"} or column.endswith("_sequence"):
        return pa.int64()
    if column in {
        "valid",
        "fresh",
        "stale",
        "scheduled",
        "dropped",
    } or column.endswith(("_valid", "_fresh", "_stale")):
        return pa.bool_()
    return pa.float64()


def arrow_schema(table: str) -> pa.Schema:
    """Return a fresh authoritative Arrow schema with ordered nullable fields."""
    try:
        fields = TABLE_FIELDS[table]
    except KeyError as exc:
        raise ValueError(f"unknown dataset table {table!r}") from exc
    return pa.schema([pa.field(name, _arrow_type(table, name), nullable=True) for name in fields])


def schema_manifest(table: str) -> dict[str, object]:
    """Serializable authoritative schema for manifests and review evidence."""
    schema = arrow_schema(table)
    return {
        "schema_version": SCHEMA_VERSION,
        "columns": list(schema.names),
        "arrow_types": {field.name: str(field.type) for field in schema},
        "nullable": {field.name: field.nullable for field in schema},
        "dtypes": {field.name: str(field.type) for field in schema},
    }


def validate_arrow_schema(table: str, actual: pa.Schema) -> None:
    """Reject field order, type, or nullability deviations from the registry."""
    expected = arrow_schema(table)
    if not actual.equals(expected, check_metadata=False):
        raise ValueError(
            f"{table} Arrow schema differs from authoritative schema: "
            f"expected {expected}, got {actual.remove_metadata()}"
        )


def authoritative_schema_document() -> dict[str, object]:
    return {
        "schema_version": SCHEMA_VERSION,
        "float_comparison_tolerance": {
            "absolute": FLOAT_TOLERANCE_ABS,
            "relative": FLOAT_TOLERANCE_REL,
        },
        "tables": {
            name: {
                **schema_manifest(name),
                "field_metadata": {
                    field: {
                        "unit": field_unit(field),
                        "feature_class": classify_field(name, field),
                        "feature_reason": feature_class_reason(
                            name, field, classify_field(name, field)
                        ),
                    }
                    for field in TABLE_FIELDS[name]
                },
            }
            for name in TABLE_FIELDS
        },
        "serialization": {
            "csv_nested_objects": "Canonical JSON strings; lidar arrays retain order.",
            "unavailable_values": "CSV empty cell / Arrow null; NaN and Infinity are invalid.",
            "timestamps": "Seconds from episode start; measurement, arrival and decision are separate.",
        },
    }


def classify_field(table: str, field: str) -> str:
    """Classify a column for future feature isolation and offline review."""
    if table == "truth":
        return "offline_evaluation"
    if table == "acquisition":
        return "audit_only"
    if field in {"episode_id", "tick"}:
        return "operational_identifier"
    if field == "message_ids_used" or field.endswith(
        ("_sequence", "_received_sequence")
    ):
        return "operational_identifier"
    if field.endswith(("_time_s", "_age_s")) or field == "decision_time_s":
        return "operational_timing"
    if field.endswith("_status"):
        return "operational_audit_field"
    if field.endswith(("_valid", "_fresh", "_stale", "_status")):
        return "approved_operational_feature"
    if table == "observations" and field in {
        "gnss_x_m",
        "gnss_y_m",
        "imu_yaw_rate_rad_s",
        "imu_accel_m_s2",
        "wheel_speed_m_s",
        "wheel_distance_m",
        "lidar_ranges",
        "steering_feedback_rad",
    }:
        return "approved_operational_feature"
    if table == "operational" and field in {
        "command_estimate_x_m",
        "command_estimate_y_m",
        "command_estimate_psi_rad",
        "command_estimate_v_m_s",
        "intended_accel_m_s2",
        "intended_steering_rad",
    }:
        return "approved_operational_feature"
    return "prohibited_feature"


def feature_class_reason(table: str, field: str, feature_class: str) -> str:
    if feature_class == "offline_evaluation":
        return "Ground-truth state is reserved for offline evaluation and is not an operational input."
    if feature_class == "audit_only":
        return "Acquisition records are retained for audit and provenance, not direct model input."
    if feature_class == "operational_identifier":
        return "Identifiers support causal message tracing and must not be interpreted as predictive features."
    if feature_class == "operational_timing":
        return "Timestamps and ages are runtime metadata; include them only when the model design explicitly uses time."
    if feature_class == "operational_audit_field":
        return "Receiver status can reveal simulator queue/dropout state and is excluded from approved model features."
    if feature_class == "approved_operational_feature":
        return "This value is available to the operational controller or detector without simulator ground truth."
    return f"{table}.{field} has no approved operational feature policy and must be excluded."


def field_unit(field: str) -> str:
    if field.endswith(("_time_s", "_age_s", "_s")) or field in {"dt_s", "duration_s"}:
        return "s"
    if field.endswith(("_rad_s",)):
        return "rad/s"
    if field.endswith("_rad"):
        return "rad"
    if field.endswith("_m_s2"):
        return "m/s^2"
    if field.endswith("_m_s"):
        return "m/s"
    if field.endswith("_m"):
        return "m"
    if field in {"tick", "sequence", "channel_sequence"} or field.endswith("_sequence"):
        return "count"
    if field in {"valid", "fresh", "stale", "scheduled", "dropped"} or field.endswith(
        ("_valid", "_fresh", "_stale")
    ):
        return "boolean"
    if field == "lidar_ranges":
        return "list[m]"
    if field in {"values", "units"}:
        return "typed struct"
    return "dimensionless or categorical"


def validate_schema_manifest(table: str, declared: Mapping[str, object]) -> None:
    expected = schema_manifest(table)
    if set(declared) != set(expected):
        raise ValueError(f"{table} manifest schema metadata is incomplete or contains unknown keys")
    if list(declared.get("columns", [])) != expected["columns"]:
        raise ValueError(f"{table} manifest columns differ from authoritative order")
    if declared.get("dtypes") != expected["dtypes"]:
        raise ValueError(f"{table} manifest types differ from authoritative Arrow types")
    if declared.get("arrow_types") != expected["arrow_types"]:
        raise ValueError(f"{table} manifest Arrow types differ from authoritative schema")
    if declared.get("nullable") != expected["nullable"]:
        raise ValueError(f"{table} manifest nullability differs from authoritative schema")
    if declared.get("schema_version") != expected["schema_version"]:
        raise ValueError(f"{table} manifest schema version is unsupported")
