# MatrixProof

Check whether every required GitHub Actions job succeeded on the commit and run attempt you meant to test. MatrixProof compares two local JSON files. It runs offline with Python's standard library and needs no GitHub token.

This is the development preview on `dev`, not a tagged release. The `beta` branch holds reviewed candidates; `main` is reserved for stable versions.

## Try it

Use Python 3.12 or 3.13. Download the [dev ZIP](https://github.com/Nullary0/MatrixProof/archive/refs/heads/dev.zip), unzip it and open a terminal in the folder containing `matrixproof.py`. If your computer calls Python `py` or `python3`, use that command in place of `python`.

Run the four-job example.

```sh
python matrixproof.py examples/required.json examples/passing.json
```

You should see `PASS  4/4 required jobs`. Now try a matrix that also requires macOS.

```sh
python matrixproof.py examples/with-macos.json examples/cancelled.json
```

The report starts with `FAIL  4/5 required jobs`. The last line tells you why.

```text
cancelled        "test (macos-latest, 3.13)"  (#9005 cancelled)
```

Both examples use synthetic data. The four Linux and Windows names match [this project's test workflow](.github/workflows/test.yml). The macOS job exists only in the example.

## Install the command

From the project folder, run this in your Python environment.

```sh
python -m pip install .
matrixproof --version
matrixproof examples/required.json examples/passing.json
```

The command installs from this folder. Building it may download setuptools, but the installed command has no runtime dependencies. The direct `matrixproof.py` command needs no installation.

## What a pass means

GitHub [can show a skipped check as successful](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-jobs-with-conditions). MatrixProof requires exactly one job for each name in your list. Each must have `status: completed` and `conclusion: success` in the export.

A successful job can still skip a test step or run zero tests. Check the test logs or test reports for that evidence. MatrixProof trusts the files you give it. It cannot authenticate an export, inspect which code a step checked out, or tell you whether your list covers every intended combination.

## Check your own run

1. Decide which jobs the run must include. Use the exact display names from your workflow design, including case, spaces and matrix values. Building this list from the jobs you received would hide missing jobs.
2. Copy [examples/required.json](examples/required.json) to `local-config.json`. Set the intended run ID, attempt number and full commit SHA independently of the jobs export. GitHub's [run attempt record](https://docs.github.com/en/rest/actions/workflow-runs#get-a-workflow-run-attempt) provides `id`, `run_attempt` and `head_sha`. Use the run ID (the number in `/actions/runs/ID`), not the workflow run number. For pull requests, check which SHA you intend to verify. Use positive integers for the IDs and 40 lowercase hex digits for the SHA.
3. Save the complete [GitHub REST jobs response for that attempt](https://docs.github.com/en/rest/actions/workflow-jobs#list-jobs-for-a-workflow-run-attempt) as `jobs.json`. Work with a finished run when possible.

For example, a config for a single required job looks like this.

```json
{
  "run_id": 4242,
  "run_attempt": 2,
  "head_sha": "0123456789abcdef0123456789abcdef01234567",
  "required_jobs": ["test (ubuntu-latest, 3.12)"]
}
```

To download public evidence, replace `OWNER` and `REPO` with the repository owner and name. Replace `RUN_ID` and `ATTEMPT` with the run ID and attempt number from your config. Use `curl.exe` in Windows PowerShell. This download needs internet access. You can also use an existing export.

```sh
curl -fL "https://api.github.com/repos/OWNER/REPO/actions/runs/RUN_ID/attempts/ATTEMPT/jobs?per_page=100" -o jobs.json
```

For runs with more than 100 jobs, use a signed-in [GitHub CLI](https://cli.github.com/manual/gh_api) that supports `--slurp`. The two flags together save all the response objects in one JSON array. Without `--slurp`, successive JSON objects won't form a valid input file.

```sh
gh api --paginate --slurp "repos/OWNER/REPO/actions/runs/RUN_ID/attempts/ATTEMPT/jobs?per_page=100" > jobs.json
```

Run the check locally. Add `--json` for machine-readable output.

```sh
python matrixproof.py local-config.json jobs.json
python matrixproof.py local-config.json jobs.json --json
```

## Add a GitHub Actions step summary

Once `local-config.json` and `jobs.json` are ready, use this step in a job that has installed MatrixProof.

```yaml
- name: Audit required jobs
  shell: bash
  run: matrixproof local-config.json jobs.json --markdown >> "$GITHUB_STEP_SUMMARY"
```

`--markdown` writes a heading and a literal report to standard output. The shell appends it to the [GitHub step summary](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands#adding-a-job-summary). You can also redirect it to a local Markdown file. The audit's exit code is the same in each format. Choose either `--markdown` or `--json` if you need a specific format.

Job names appear as text in a code block. Anyone with access to the run summary can read them. Use this option only when those names are appropriate for that audience. GitHub limits each step summary to 1 MiB.

### Audit an earlier run on demand

The [inactive workflow example](examples/audit-attempt.yml) downloads all jobs for one attempt in the same repository. It audits the export against the checked-in list and appends the report to the run summary. To use it in a MatrixProof checkout, copy it into `.github/workflows/` and adapt [the job list](examples/job-names.json) to your workflow. The example uses the runner's built-in token with read permissions. It needs a version of GitHub CLI that supports `--slurp` and no custom secret.

Choose a completed run and enter its run ID, exact attempt and full head SHA as workflow inputs. Use the SHA you intended to audit from a trusted run record. Set `AUDIT_MANIFEST` in the example to use a checked-in manifest with job names and optional step requirements. If the download fails, the step stops before auditing. Once the download succeeds, the audit's exit code determines the step result.

## Read the result

| Exit | Result | Meaning |
| --- | --- | --- |
| 0 | `pass` | Each required job and any configured required steps have exactly one completed, successful match. |
| 1 | `fail` | At least one required job or configured required step is missing, duplicated, unfinished or unsuccessful. |
| 2 | `error` | Input is invalid, unsupported, incomplete or from a different run, attempt or commit. Unavailable or malformed required-step evidence and CLI usage errors also exit 2. |

Try `python matrixproof.py examples/required.json examples/gaps.json --json` to see skipped, duplicate and missing jobs together. The report follows config order. Each entry includes the matched job IDs, statuses and conclusions. Duplicate matches appear in job ID order. Unfinished jobs show `incomplete`. Completed jobs keep GitHub's conclusion, including `cancelled`, `failure`, `neutral` and `timed_out`.

Extra jobs appear separately and cannot satisfy a requirement. A failed extra job leaves the required-job result unchanged. Invalid evidence anywhere in the export stops the check.

## Reuse a list of required jobs

Save the exact job names in a JSON array, as shown in [examples/job-names.json](examples/job-names.json). Keep the file across runs and supply the run identity separately. This command uses the synthetic example's values.

```sh
python matrixproof.py examples/passing.json --manifest examples/job-names.json --run-id 4242 --run-attempt 2 --head-sha 0123456789abcdef0123456789abcdef01234567
```

Expect `PASS  4/4 required jobs`. For your own audit, replace the synthetic run ID, attempt and SHA with those from the intended run record. Use the manifest flags with the jobs export as the sole positional file. The two-file config command above still works.

## Require steps inside a job

Add an optional `required_steps` object to the combined config. Each key must be an exact name already in `required_jobs`. Each value is a nonempty list of unique, exact step display names from that job. To reuse the same requirements across runs, put `required_jobs` and `required_steps` in a [manifest object](examples/step-manifest.json) and pass the run ID, attempt, and SHA as flags. The manifest object accepts only those two keys, with `required_steps` optional. A JSON array still works for job-only checks.

```json
"required_steps": {
  "copilot-pull-request-reviewer": ["Initialize", "Validate runner OS"]
}
```

Try the [reduced fixture](examples/step-skip-reduced.json), modeled on a [public job response](https://api.github.com/repos/actions/checkout/actions/jobs/152218017639). It retains selected evidence from one job for demonstration.

```sh
python matrixproof.py examples/step-skip-config.json examples/step-skip-reduced.json --json
```

The equivalent manifest command produces the same report and exit code.

```sh
python matrixproof.py examples/step-skip-reduced.json --manifest examples/step-manifest.json --run-id 49449167114 --run-attempt 1 --head-sha f548e57e544e1ff5a4c46bf1e1b8685f8e4a348a --json
```

The job concluded `success`, but `Validate runner OS` was `skipped`, so the audit exits 1 and the job result becomes `step_failed`. The JSON report adds `required_steps` within that job's result. Each step result includes the matched step numbers, statuses and conclusions.

For each uniquely matched successful job with step requirements, MatrixProof expects a REST `steps` array. Each row needs a printable name, unique positive integer number, supported status and consistent conclusion. Missing or malformed step evidence exits 2. A valid array with a missing, duplicate, skipped, incomplete or unsuccessful required step exits 1. An unsuccessful or ambiguous job already fails the job check.

REST step conclusions can reflect [continue-on-error](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts#steps-context). They cannot establish the raw step outcome or which tests ran.

## Check a paginated export

Try the saved pages from [our four-job run](https://github.com/Nullary0/MatrixProof/actions/runs/52057576523). We requested two jobs per page and retained only the fields MatrixProof reads.

```sh
python matrixproof.py examples/run-52057576523.json examples/pages.json
```

Expect `PASS  4/4 required jobs`. Each page reports `total_count` of 4. If you supply only the first page, MatrixProof reports an incomplete export and exits 2.

A partial rerun is different. If the selected attempt includes just two jobs and its export accounts for both, the other two required jobs are missing (exit 1). This case is covered by synthetic tests.

Our [rerun validation](ROADMAP.md#in-development) recorded four successful jobs in attempt 2. A separate export from the `filter=all` endpoint contained eight jobs across attempts 1 and 2. The first command passes. The second exits 2 and reports the job ID and the expected and observed attempt numbers. Export jobs for the intended attempt to resolve the mismatch.

```sh
python matrixproof.py examples/run-52059512470-attempt-2.json examples/rerun-attempt-2.json
python matrixproof.py examples/run-52059512470-attempt-2.json examples/rerun-all.json
```

Audit each attempt separately. Avoid the `filter=all` endpoint for an attempt-specific audit.

## Input limits

- Each file must be UTF-8 JSON up to 16 MiB. Use one REST response object or a nonempty array of pages. All pages must agree on `total_count`, and the combined number of jobs must match it. Job IDs must be unique across pages. An empty result is valid as one page with zero jobs. `gh run view --json jobs` lacks required fields.
- Each job needs a positive unique integer `id`, a printable `name`, `run_id`, `run_attempt`, `head_sha`, `status` and `conclusion`. All rows must match the configured identity. If the export omits the attempt, obtain a more complete export. MatrixProof never infers it.
- An unfinished job must have a null conclusion. Unknown statuses or conclusions produce an input error. A repeated job ID also produces an input error. Two different IDs with the same required name count as a duplicate.
- The tool reads job metadata only. It doesn't execute workflows, parse YAML, merge reruns or inspect artifacts.

## Project

[Contributing](CONTRIBUTING.md) · [Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md) · [Security](SECURITY.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [MIT license](LICENSE)
