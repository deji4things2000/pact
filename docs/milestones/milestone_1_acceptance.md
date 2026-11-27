# Milestone 1 acceptance record

## Project

**Research title:** Transformer-Based Cyberattack Detection and Response for Secure
Motion Planning of Ackermann-Steered Mobile Robots.

**Accepted scope:** Milestone 1A–1E, a nominal, simulation-only Ackermann vehicle
foundation and its causal sensor, navigation, dataset, and validation infrastructure.
The acceptance decision was supplied by the user as the independent review outcome;
this record distinguishes that reviewer evidence from the submitted and locally
replayed execution evidence below.

## Development summary

- **1A:** seeded Python vehicle simulation, configuration, nominal route tracking,
  export, and initial tests.
- **1B:** reviewed vehicle/actuator behavior, swept collision checks, scenario
  generation, observation-based navigation, and separated truth/observation data.
- **1C:** sensor scheduling, nominal state estimation, reference-path geometry, and
  pure-pursuit corrections with an explicitly labeled ideal-state diagnostic mode.
- **1D:** independent physical and nominal configurations, physical actuator limits,
  causal acquisition/delivery, initialization and freshness handling, versioned data
  schemas, hash/manifest validation, and scenario-group splits.
- **1E:** shared semantic validation, duplicate-fresh GNSS receiver-history correction,
  and the expanded negative-test release gate.

This acceptance does not extend to attack simulation, detector training, Hybrid A*,
MPC, ROS 2/Gazebo, hardware validation, or safety certification.

## Independent reviewer results

Per the user-provided final acceptance decision, the independent reviewer established:

- The six previously reproduced semantic-validation defects and the additional
  duplicate-fresh GNSS receiver-history defect are corrected.
- All 20 submitted decoded episodes and all 80 CSV/decoded-Parquet tables pass/match;
  184,420 top-level fields match.
- All 160 original episode artifact hashes and all 745 evidence-inventory hashes
  match.
- 38 dependency-independent unit tests pass and all 25 expanded negative controls
  have successful execution evidence.
- Archived navigation evidence contains 250 successful regression episodes.
- Milestone 1 was accepted for its documented simulation scope and limitations.

These are attributed to the independent reviewer; they are not represented as a new
independent review performed during repository cleanup.

## Submitted and cleanup-run evidence

The submitted complete release gate reported 156 passing tests, 90% simulation-core
coverage, 88.19% combined coverage, clean Ruff, and 250/250 operational/diagnostic
regression goals without recorded collisions or timeouts.

After cleanup, `python scripts/release_check.py` ran without reusing archived
representative evidence. The run (`20261127T012156Z`) reported:

| Check | Actual result |
|---|---:|
| Complete pytest run | 156 passed in 35.59 s |
| Combined simulation, nominal-estimator, semantic-validator coverage | 88.19% |
| Simulation/nominal core coverage | 90.31% |
| Ruff | Passed |
| E-N01–E-N25 | 25/25 passed; 55 evidence rows including positive controls |
| Retained negative/positive controls | 66/66 passed |
| Regression navigation | 250/250 goals, zero collisions and timeouts |
| CSV/Parquet episodes / tables / artifacts | 20 / 80 / 160 |
| Top-level fields / nested array elements | 184,420 / 59,364 |
| Value and null-mask mismatches | 0 / 0 |
| CLI simulate, generate, split, exact-episode plot | Passed |
| Robustness assertions | 4/4 passed |

The 250 navigation episodes were five established 50-episode regression suites, not
new held-out trials. The four robustness assertions include two episodes terminating
in timeout, one initialization timeout, and the expected nonintegral-horizon
`ValueError`; these are not navigation successes.

One initial post-cleanup full pytest attempt reached a temporary-file
`OSError: [Errno 28] No space left on device` while writing an episode manifest. The
previously affected test passed when isolated, and a complete rerun passed. No source
or acceptance criteria were changed to resolve this transient environment failure.

The fresh release-gate logs, generated datasets, manifests, and reports are preserved
in the external archive at
`historical_logs/post_cleanup_release_check_20261127T012156Z.zip`. Earlier failed
attempts and before/after regression evidence are in the same archive's
`historical_logs/review_logs.zip`.

## Source, configuration, and Git identity

Fingerprints are SHA-256 over sorted repository-relative paths, a NUL delimiter, and
the SHA-256 digest of each file. Python bytecode and caches are excluded.

| Material | Files | Before cleanup | After cleanup |
|---|---:|---|---|
| Production Python source under `src/secure_robot_navigation/` | 35 | `bb216222e65152a0cf2660cfdeee708af68a74811c31cf8341f3b3bcfbc2ec13` | Same |
| YAML configuration under `configs/` | 7 | `897e6d28a58c7bb1cb96ec3275c3a185c387e237f8339cb9b04ae3d90898c221` | Same |
| Authoritative schemas under `schemas/` | 1 | `1a903b2649292d8d5f5f43bdc457a6dfae6a11efdff5f1d5fb92422717866f47` | Same |
| Combined source, config, and schema | 43 | `c1173ab187b7c309361f8a76ba21f25e25f80aed5c2551b57e5eaba3d4ad2638` | Same |

The cleanup started from `main` at `ec6c2b12885682caef063b090f8887a6d3389a41`.
At final verification, `main` is at `5e1fcfa36fbdba7efb60d0b460e643323c9cad7d`
(`Milestone1 cleanup`), whose parent is that starting HEAD. The user confirmed this
existing cleanup commit is intentional. No additional commit or tag was created by
the final consistency pass.

## Environment

- Python 3.12.2; macOS 26.4.1, x86_64.
- Active interpreter: `/opt/anaconda3/bin/python`.
- NumPy 1.26.4; SciPy 1.13.1; Pandas 2.1.3; PyArrow 22.0.0; Matplotlib 3.8.2;
  PyYAML 6.0.1.
- pytest 8.4.2; pytest-cov 7.1.0; coverage 7.17.5; Ruff 0.17.6.
- `fastparquet` is not installed; Parquet evidence used PyArrow.
- Installation: `python -m pip install -e '.[dev]'`.

## Limitations and readiness

The implementation is a deterministic synthetic simulator with the assumptions and
limitations described in [the project specification](../../PROJECT_SPECIFICATION.md),
[the architecture](../architecture.md), and
[the experiment protocol](../experiment_protocol.md). No physical robot, external
network, hardware validation, or real-world safety certification is involved.
Reported finite simulation results do not prove general safety.

**Milestone 2 readiness:** the accepted Milestone 1 foundation is preserved and ready
to serve as a baseline for subsequent work, subject to explicit user authorization.
Milestone 2 has not been implemented.

## Historical archive and final closure hashes

The verified archive is at
`/Users/user_1/research_archive/pact/milestone_1/20261126T195714-0500/`; see
[the archive inventory](archive_inventory.md). The archive is outside the Git
repository but on the same local filesystem, so it is not an independent backup.

| Final M1E deliverable | SHA-256 |
|---|---|
| `MILESTONE_1E_CLOSURE_REVIEW.md` | `342953e88c8e2cfe3552342429f6b932b07c6d9efa4e253d40a7dbecbcb7b629` |
| `MILESTONE_1E_CLOSURE_REVIEW.zip` | `ef7608c5ddfe2edd19e31239598103fae015968f2dd522689a4cf0f0f4dc4b29` |
| `MILESTONE_1E_CLOSURE_PARQUET_VALIDATION_REPORT.md` | `3b2749d4ba39d3a7e06cae2c44ae0f7bf16ed399b36d8b3ee12184db7883b900` |
| `MILESTONE_1E_CLOSURE_PARQUET_VALIDATION_EVIDENCE.zip` | `af1f352e0f83c1aa673e6540f5a82029861c31e36e2cbec0f34c81b2348de66e` |
