# Milestone 1 baseline preservation and cleanup report

## Scope and outcome

This was a preservation/organization task only. The accepted simulation source,
configuration, and authoritative schema fingerprints are identical before and after
cleanup. No vehicle, sensor, estimator, controller, collision, dataset-schema,
semantic-validation, or serialization implementation was changed.

The independent acceptance decision is recorded in
[the Milestone 1 acceptance record](milestone_1_acceptance.md). The complete
pre-cleanup file inventory and hash-verified external archive are described in
[the archive inventory](archive_inventory.md).

## Repository structure

Before cleanup, the repository included `.github/`, `.vscode/`, `configs/`, `data/`,
`docs/` with historical `review_logs/` and `review_artifacts/`, `notebooks/`, `paper/`,
`results/`, `ros2_ws/`, `schemas/`, `scripts/`, `src/`, `tests/`, `checkpoints/`,
`.venv/`, and `.git/`. Historical milestone reports and ZIPs also occupied the
repository root.

After cleanup, active documentation is under `docs/`, including `docs/milestones/`.
Production source, configurations, schemas, tests, scripts, CI, and VS Code files
remain in place. Historical root packages and generated review directories were
removed after archive verification. The empty research workspace directories, the
virtual environment, the Git database, and user-generated data/results were retained.
Generated editable-install metadata (`src/secure_robot_navigation.egg-info/`, six
files / 4,023 bytes) was also removed after final verification; it was untracked and
ignored by Git.

The retained source-layout directories are:

```text
.
|-- .github/workflows/
|-- .vscode/
|-- checkpoints/
|-- configs/
|-- docs/milestones/
|-- notebooks/
|-- paper/
|-- ros2_ws/src/secure_navigation_ros/
|   |-- config/
|   |-- launch/
|   |-- models/
|   |-- secure_navigation_ros/
|   `-- worlds/
|-- schemas/
|-- scripts/
|-- src/secure_robot_navigation/
|   |-- cybersecurity/
|   |-- data/
|   |-- estimation/
|   |-- evaluation/
|   |-- experiments/
|   |-- models/
|   |-- physics/
|   |-- planning/
|   |-- safety/
|   `-- simulation/sensors/
`-- tests/
    |-- integration/
    |-- regression/
    `-- unit/
```

`data/` and `results/` are retained but their generated contents are omitted from this
source-layout listing. The root files are `.gitignore`, `PROJECT_SPECIFICATION.md`,
`README.md`, and `pyproject.toml`. `.git/` and `.venv/` were also preserved, but are
environment/history rather than project source.

## File inventory and size

| Measure | Result |
|---|---:|
| Files retained in active tree, excluding `.git/` and `.venv/` | 300 |
| Historical/release files and members archived | 10,048 |
| Pre-cleanup documentation snapshots archived | 5 |
| Generated cache file-removal events | 139 (81 initial plus 58 regenerated during checks) |
| Generated editable-install metadata removed | 6 files / 4,023 bytes |
| Duplicate-content instances removed from active tree | 7,029 across 768 SHA-256 groups |
| Uncertain files retained as `REVIEW_REQUIRED` | 210 |
| Active-tree size before cleanup | 1,005,224 KiB |
| Active-tree size at final check | about 599,000 KiB (last measured: 599,044 KiB) |
| Active-tree size reduction | about 406,200 KiB (about 396.7 MiB) |
| Verified external archive regular-file bytes | 135,062,483 bytes |

The source archive includes complete historical paths, including duplicate copies
needed for provenance. “Duplicate-content instances removed” means those redundant
copies are no longer in the active tree; none were dropped from the archive.

The archive is on the same filesystem. Available disk space measured 317,321,216
bytes before archive creation and 291,770,368 bytes at the earlier post-cleanup
measurement; the final check reported 249,217,024 bytes free. These measurements
include concurrent/shared filesystem activity. Therefore no net filesystem
disk-space savings are claimed, despite the smaller active repository tree.

## Archive verification

Archive location:

```text
/Users/user_1/research_archive/pact/milestone_1/20261126T195714-0500/
```

The archive inventory records 10,439 rows. All 10,048 historical/release files and
members matched their original SHA-256 values; the five pre-cleanup documentation
snapshots were separately verified byte-for-byte. All ZIP files passed CRC checks.
The four final M1E closure deliverables were copied byte-for-byte. The fresh
post-cleanup release gate is archived at
`historical_logs/post_cleanup_release_check_20261127T012156Z.zip`. The archive is not
an independent backup; it should be copied to separate storage for disaster recovery.

Historical files were removed only after their archive entries were present and
verified. Caches were removed as reproducible build/test output. The 210
`REVIEW_REQUIRED` user/research files were left untouched.

## Fingerprints and source changes

SHA-256 fingerprints were calculated over sorted repository-relative paths and
per-file SHA-256 digests, excluding Python bytecode and caches:

| Material | Before | After | Result |
|---|---|---|---|
| 35 production Python files | `bb216222e65152a0cf2660cfdeee708af68a74811c31cf8341f3b3bcfbc2ec13` | Same | Preserved |
| 7 configuration files | `897e6d28a58c7bb1cb96ec3275c3a185c387e237f8339cb9b04ae3d90898c221` | Same | Preserved |
| 1 authoritative schema | `1a903b2649292d8d5f5f43bdc457a6dfae6a11efdff5f1d5fb92422717866f47` | Same | Preserved |
| Combined source/config/schema | `c1173ab187b7c309361f8a76ba21f25e25f80aed5c2551b57e5eaba3d4ad2638` | Same | Preserved |

No source, config, schema, or test behavior changes were made. Documentation was
updated to reflect independent acceptance and archive locations; `.gitignore` now
excludes coverage files, generated release outputs, and local-only files.

## Post-cleanup verification

| Command/check | Result |
|---|---|
| `python -m pytest -q` | Rerun passed; 156 tests |
| `python -m pytest --cov=secure_robot_navigation.simulation --cov=secure_robot_navigation.estimation.nominal --cov-fail-under=85 -q` | Passed; 90.31% combined coverage for the selected simulation/nominal scope |
| `python -m ruff check src tests scripts` | Passed |
| `python scripts/release_check.py` | Passed; fresh evidence generated without historical reuse |
| Expanded E-N01–E-N25 matrix | 25/25 cases passed |
| Retained negative/positive controls | 66/66 passed |
| CLI simulation, generation, split, exact episode plot | Passed |
| Parquet/CSV validation | 20 episodes, 80 tables, 160 artifacts, zero value/null-mask mismatches |
| Navigation regression suites | 250/250 goals; zero collisions or timeouts |
| Robustness assertions | 4/4 passed; two timeouts, one initialization timeout, one expected `ValueError` |

The first full pytest attempt after cleanup encountered `ENOSPC` while creating a
temporary test manifest after 155 tests had completed. The failing setup test passed
in isolation, and the complete test suite passed on rerun. No code change was made to
address this environmental error. Full release logs and generated evidence are in
the archive.

## Git state at final verification

The cleanup started from `main` at
`ec6c2b12885682caef063b090f8887a6d3389a41`. The current `main` HEAD is
`5e1fcfa36fbdba7efb60d0b460e643323c9cad7d` (`Milestone1 cleanup`), a direct child
of that starting point. The user confirmed the existing cleanup commit is intentional.
This final consistency pass created no commit or tag. The worktree still contains
documentation updates and the historical-file cleanup; it is not staged. The local
virtual environment and user-generated results/data remain present.
