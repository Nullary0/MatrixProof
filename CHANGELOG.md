# Changelog

## 0.6.0 (development)

Reuse job and step requirements in a manifest object with explicit run identity flags. The array manifest and combined config still work. The inactive Actions example accepts either manifest format.

## 0.5.0 (development)

Require exact step names inside selected required jobs through the optional combined config field `required_steps`. The audit fails when a required step is missing, duplicate, skipped, incomplete or unsuccessful. Unavailable or malformed step evidence produces an input error. Job-only reports keep their existing shape.

## 0.4.1 (development)

Fix an argument-order error when an output flag appears between the config and jobs paths. Add real rerun fixtures showing that an attempt-specific export passes while a mixed-attempt export is rejected.

## 0.4.0 (development)

Reuse a JSON array of required job names with explicit run ID, attempt and commit SHA flags. The existing combined config format remains supported.

## 0.3.0 (development)

Install the console command with `python -m pip install .`. Use `--markdown` to write a GitHub Actions step summary with job names shown as literal text. The existing report formats and exit codes still work.

## 0.2.0 (development)

MatrixProof accepts a JSON array from `gh api --paginate --slurp` as well as a single REST response. It checks totals and job IDs across pages and rejects mixed attempts. Each input file has a 16 MiB limit. Syntax errors include a line and column.

## 0.1.0 (development)

The first offline prototype checks named GitHub Actions jobs for one run attempt and commit. It writes text or JSON and uses separate exit codes for failed requirements and unusable input.

The examples cover four successful jobs, a cancelled macOS job and a matrix with skipped, duplicate and missing jobs.
