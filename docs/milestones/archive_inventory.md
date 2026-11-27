# Milestone 1 historical archive

Historical Milestone 1 review documents, correction specifications, ZIP packages,
execution logs, coverage outputs, validation datasets, manifests, and visualizations
were archived outside the repository:

```text
/Users/user_1/research_archive/pact/milestone_1/20261126T195714-0500/
```

The archive contains milestone-specific folders (`milestone_1a` through
`milestone_1e`, `final_acceptance`, and `correction_specifications`) plus
`historical_logs/review_logs.zip` and
`historical_datasets/review_artifacts.zip`. The complete pre-cleanup file inventory,
including retained, archived, removable-cache, and review-required entries, is
`archive_inventory.csv` in the archive. `SHA256SUMS.txt` records the archived logical
content hashes and evidence-container hashes.

Archive verification before active cleanup:

- 8,806 archived source files/members verified against their original SHA-256 values.
- All included ZIP files passed CRC/integrity checks.
- Every archive inventory row and evidence bundle member was readable.
- The four final M1E closure deliverables were copied byte-for-byte; their hashes are
  recorded in [the acceptance record](milestone_1_acceptance.md).
- The inventory contains 9,192 rows, including the initial project-file classification
  and aggregate entries for `.git/` and the preserved `.venv/`.
- The source material represented by archived copies totals 394,991,433 bytes. The
  compressed archive directory occupied 125,518,143 bytes at initial creation.

The archive resides outside the Git working tree but on the same local filesystem. It
is therefore not an independent backup; copy it to separate storage for disaster
recovery. Historical files were removed from the active repository only after the
copy and integrity checks succeeded.
