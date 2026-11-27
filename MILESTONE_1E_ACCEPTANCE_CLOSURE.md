# Milestone 1E — Acceptance closure (not a new milestone)

Preserve the submitted M1E and historical M1D archives. This document restores the exact expanded negative-control matrix from Part E of the user's M1E instruction, which was missing from the workspace handoff. Also restore `MILESTONE_1D_FINAL_ACCEPTANCE_FIXES.md` supplied separately by the user. Read this file directly from the repository, not from a truncated chat handoff. No M2 work, no simulator rewrite, no new requirements beyond the existing closure scope.

## Independent results to preserve
- Both submitted ZIPs passed archive CRC checks; 745/745 evidence inventory entries and 160/160 original episode artifact digests matched.
- All 80 supplied decoded Parquet JSONL tables matched original CSV data: 20 episodes, 9,700 rows, 184,420 top-level fields, zero discrepancies under 1e-12 absolute/relative tolerance.
- The shared semantic validator accepted all 20 unmodified decoded episodes and rejected all six S01–S06 mutations independently. The reviewer executed the actual semantic module with only its CHANNELS import supplied as a dependency-independent constant, since PyArrow is unavailable locally; this was not a binary decode or full CLI execution.
- 38 dependency-independent unit tests passed independently; archived logs report 155 tests, 88.49% combined core coverage, and Ruff clean. The five archived navigation suites record 250/250 goals (150 operational, 100 diagnostic). Do not call these newly independently rerun results.
- Preserve evidence for all five scenario families and all five benign stress conditions, actual schema/footer outputs, reports, and feature classifications.

## A. Exact original expanded N01–N25 matrix
Retain the earlier M1D tests and S01–S06. Assign distinct IDs such as E-N01 to E-N25 so that the earlier M1D N01–N25 labels are not confused with the following cases. Existing tests may satisfy a case only when the mutation, validation path, and intended rejection reason match. Record exact test name, source and executed evidence for every case; add and execute any missing test. Do not claim that old tests with the same numeric label cover these cases.

| ID | Deliberate defect | Required outcome |
|---|---|---|
| E-N01 | Modify only a Parquet numerical measurement | Reject |
| E-N02 | Modify only a Parquet measurement timestamp | Reject |
| E-N03 | Introduce a future observation reference | Reject |
| E-N04 | Change a required field's data type | Reject |
| E-N05 | Remove a required column | Reject |
| E-N06 | Add a prohibited ground-truth field | Reject |
| E-N07 | Introduce a CSV/Parquet null-mask mismatch | Reject |
| E-N08 | Modify a LiDAR array element in one representation | Reject |
| E-N09 | Change a LiDAR array length | Reject |
| E-N10 | Duplicate a physical-state timestamp | Reject |
| E-N11 | Change an episode identifier | Reject |
| E-N12 | Remove a required dataset row | Reject |
| E-N13 | Modify a CSV value while preserving Parquet | Reject |
| E-N14 | Replace a valid Parquet file with invalid content | Reject |
| E-N15 | Introduce inconsistent sensor sequence identifiers | Reject |
| E-N16 | Remove a required artifact | Reject |
| E-N17 | Remove a required artifact hash | Reject |
| E-N18 | Introduce an artifact hash mismatch | Reject |
| E-N19 | Introduce duplicate episode records | Reject |
| E-N20 | Attempt to include an oracle episode in operational partitions | Reject |
| E-N21 | Introduce cross-partition scenario-group leakage | Reject or prevent invalid partition creation |
| E-N22 | Introduce prohibited NaN or Infinity values | Reject |
| E-N23 | Matching CSV and Parquet containing the same future causal reference | Reject |
| E-N24 | Matching CSV and Parquet containing the same prohibited operational field | Reject |
| E-N25 | Matching CSV and Parquet containing the same invalid physical timestamp sequence | Reject |

For E-N10 duplicate the actual physical timestamp, not merely tick index. For E-N23–25 mutate both formats consistently and recompute both hashes; for E-N24 update the manifest's declared schema as needed without changing the authoritative schema. For single-format mutations keep the counterpart unchanged. For semantic/schema tests refresh hashes and relevant manifest declarations; for hash tests deliberately retain/remove the relevant hash. Positive controls must pass. Check meaningful error messages/codes, not just any exception. Run the actual production validation and standalone validator where applicable, and run the actual split path for E-N19–21. Report a per-episode production artifact validator call as such, not as a full CLI invocation. For per-function tests distinguish exception outcomes from actual process exit status.

## B. Remaining reproducible defect within existing receiver-sequence/freshness requirement
The reviewer loaded the actual shared `validate_episode_semantics` from the submitted source, selected the full straight representative seed 970, and decoded evidence from the supplied JSONL. On the original data:

| tick | GNSS selected sequence | GNSS received sequence | fresh | status |
|---|---|---|---|---|
| 0 | 1 | 1 | true | valid |
| 1 | 1 | null | false | held |
| 2 | 3 | 3 | true | valid |

The following mutation is accepted incorrectly by the shared validator:

```python
from copy import deepcopy
invalid = deepcopy(tables)
row = invalid['observations'][1]
row.update(gnss_received_sequence=row['gnss_sequence'],
           gnss_fresh=True, gnss_status='valid')
validate_episode_semantics(invalid, manifest)  # previously returns successfully
```

Sequence 1 has already been delivered at tick 0. Marking it newly received and fresh again at tick 1 must fail; it is a held observation, not a new delivery. This is covered by the original 1E C3 and C6 rules, not a new research feature. Implement a receiver history check consistent with the actual `SensorDeliveryQueue` and runner's logging semantics: no duplicate/obsolete received message masquerading as a new delivery; selected identity persists while held; a new valid delivery updates selected identity according to runtime policy; account for invalid/dropped deliveries and multiple messages arriving in a decision interval. Do not assume scheduled sequence numbers are gap-free. Verify freshness against newly delivered identity/history rather than only matching two fields in the same row. Use legitimate latency/dropout/stale representative episodes as positive controls. Add a matching-both-formats, hash-correct regression of the exact mutation above and check the actual production and standalone validators. Do not change runtime navigation solely to implement this offline check. Reuse the existing receipt semantics rather than introducing an attack-aware policy.

## C. Closure and deliverables
1. Restore both reference files to the repository, retain the old artifacts, and include this file in the new review archive.
2. Run regression before/after for the duplicate-fresh defect and add missing exact matrix controls. Preserve the previous 66 executed controls and positive evidence. Provide `expanded_negative_matrix_traceability.csv` with E-N01–25, exact test function, mutation, path, expected/actual reason, and evidence reference. Include actual execution outcomes for new tests.
3. Run the complete established release gate with all mandatory controls integrated; report simulation-core coverage using the original scope as well as combined scope. Maintain the >=85% original core threshold and existing nominal navigation acceptance thresholds. No extra coverage threshold for individual validator module. Reuse already-generated representative/stress data only if provenance is explicit and revalidation passes; regenerate if affected export semantics changed. Report reused versus newly executed results. Historical and 900-series validation are regression suites now, not new held-out experiments. If the established protocol requires another fresh suite, freeze genuinely unused seeds beforehand; do not introduce unnecessary repeat trials for validation-only changes.
4. Do not silently skip or mark a missing matrix as passed. Gate must fail on missing mandatory expanded cases. Preserve all failed attempts.
5. Produce four new revision artifacts (do not overwrite 1E originals):
   - MILESTONE_1E_CLOSURE_REVIEW.md
   - MILESTONE_1E_CLOSURE_REVIEW.zip
   - MILESTONE_1E_CLOSURE_PARQUET_VALIDATION_REPORT.md
   - MILESTONE_1E_CLOSURE_PARQUET_VALIDATION_EVIDENCE.zip
   Include source, tests, actual logs, original/decoded data, schema/footer and comparison evidence, expanded matrix traceability, hashes, dependency versions and limitations. A CSV hash inventory is acceptable if complete and portable. Avoid unnecessary nested historical archives. Verify archive integrity and report final SHA-256 hashes.
6. Stop for independent approval. Do not begin Milestone 2. No further broad simulator development is requested.
