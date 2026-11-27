# Portable Parquet evidence bundle

The dataset manifests use archive-relative artifact paths. `artifact_inventory.csv` lists the 160 checked artifacts and SHA-256 values; `column_comparisons.csv` contains the 2,080 per-column comparison rows. Validation directories contain decoded-from-Parquet tables and schema/footer metadata. The `negative-matrix/` folder preserves the actual E-N01–E-N25 mutated artifacts and split-path logs. No virtual environment, Git history, or Python cache is included.
