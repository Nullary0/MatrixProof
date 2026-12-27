# Changelog

## 0.2.0 (development)

MatrixProof accepts a JSON array from `gh api --paginate --slurp` as well as a single REST response. It checks totals and job IDs across pages and rejects mixed attempts. Each input file has a 16 MiB limit. Syntax errors include a line and column.

## 0.1.0 (development)

The first offline prototype checks named GitHub Actions jobs for one run attempt and commit. It writes text or JSON and uses separate exit codes for failed requirements and unusable input.

The examples cover four successful jobs, a cancelled macOS job and a matrix with skipped, duplicate and missing jobs.
