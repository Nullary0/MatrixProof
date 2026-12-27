# Roadmap

MatrixProof checks whether an explicit list of GitHub Actions jobs succeeded for one run, attempt and commit. A passing job can still skip test steps or run zero tests. Keep job results, step results and test reports distinct when designing new checks.

## Done

- [x] **0.1.0** Offline audit with exact job names and run identity, text and JSON reports, and separate exit codes for failed requirements and invalid input. All four Linux and Windows jobs ran 18 tests each. [Commit](https://github.com/Nullary0/MatrixProof/commit/d131bae98306fd923972a5351159f4ba8b5e37ed) · [CI](https://github.com/Nullary0/MatrixProof/actions/runs/52057576523)
- [x] **0.2.0** Accept paginated REST exports, check counts and identities across pages, and limit each input file to 16 MiB. A real two-page export passed. Tests cover missing pages and synthetic partial reruns. All four jobs ran 27 tests each. [Commit](https://github.com/Nullary0/MatrixProof/commit/cd1902999e9daf068546b8483ddc1bc7a44208bb) · [CI](https://github.com/Nullary0/MatrixProof/actions/runs/52057972079)
- [x] **0.3.0** Installable console command and Markdown step summaries with literal job names. All four Linux and Windows jobs ran 30 tests each and checked the installed command from outside the checkout with Python 3.12 and 3.13. [Commit](https://github.com/Nullary0/MatrixProof/commit/e4d68e5893d155fea0eb6009b7aea700641a665f) · [CI](https://github.com/Nullary0/MatrixProof/actions/runs/52058414039)
- [x] **0.4.0** Reuse a names-only manifest with explicit run ID, attempt and commit SHA. CLI tests compare reports with the combined config for passing and failing exports and reject mixed modes or invalid identity.

## In development

A controlled check of [dev run 52059512470](https://github.com/Nullary0/MatrixProof/actions/runs/52059512470) began with four successful jobs in attempt 1. We requested a rerun of job `160969039420` (`test (ubuntu-latest, 3.12)`) once, then fetched public REST responses:

- [Attempt 2 jobs](https://api.github.com/repos/Nullary0/MatrixProof/actions/runs/52059512470/attempts/2/jobs?per_page=100): four completed, successful jobs with new IDs and `run_attempt: 2`, all bound to the original commit. The trimmed [fixture](examples/rerun-attempt-2.json) passes.
- [All jobs](https://api.github.com/repos/Nullary0/MatrixProof/actions/runs/52059512470/jobs?filter=all&per_page=100): eight jobs, four from each attempt. The trimmed [fixture](examples/rerun-all.json) is rejected with a `run_attempt` mismatch.

After the request, the attempt-specific jobs endpoint showed a full second attempt. A run-detail request still returned attempt 1; the reason for the discrepancy is unconfirmed. The [GitHub rerun documentation](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs) describes individual job reruns, but we have yet to capture a real subset. Keep the synthetic partial-rerun test and leave the audit rules unchanged until a genuine subset is observed.

- [ ] **Review real partial-rerun evidence.** This is the next validation task. With maintainer approval, use a public test run where only a subset of jobs reruns. Save the attempt-specific responses, retain only the public fields needed for a fixture, and compare with the synthetic tests. A complete export missing required jobs should exit 1. An incomplete page or a mixed-attempt export should exit 2. If GitHub returns a different shape, document it and turn it into a regression case before changing the audit rules.

## Planned

The versions below are proposed checkpoints. Start with the first item and use the findings to decide whether the later items are worth implementing.

- [ ] **0.5 candidate · Document an optional GitHub Actions integration.** After the partial-rerun review, provide one copyable example that gathers the intended attempt's pages, runs the installed CLI and writes the summary. Document any credentials needed to fetch private evidence separately from the offline audit. Acceptance check: the example produces a summary and fails the step for a missing required job while preserving the underlying exit code.
- [ ] **Later · Refine diagnostics where real exports expose ambiguity.** Compare text, Markdown and JSON for an incomplete export, a mixed attempt and a failed job. Acceptance check: a maintainer can tell which input to fix from the report, and existing JSON consumers retain their result fields and exit codes.
- [ ] **Later · Evaluate explicit required-step evidence.** Start only if users need to catch skipped steps within successful jobs and the REST exports carry enough step identity and conclusion data. Acceptance check: a successful job with a skipped required step fails the opt-in check, and missing step data is reported as unavailable. Individual test execution still needs independent evidence such as a test report.

## Research / validation backlog

Research these before adding features. Capture reproducible fixtures, source links, tradeoffs, and a short build/drop decision in this roadmap.

- [ ] **Partial reruns in GitHub Actions.** Compare full and partial attempt exports from a public test workflow. Check which job IDs, step conclusions and attempts appear, including cancelled siblings. Build support only for identities that the API proves; otherwise document the unsupported case.
- [ ] **Easy requirements authoring.** Try a static names-only manifest against a complex include/exclude matrix, matrix expressions, and renamed jobs. Ask whether independently declaring required names is genuinely less work than reading the GitHub UI. Keep explicit configuration if derived names could hide missing work.
- [ ] **Required steps and test-count evidence.** Inspect official API step results and JUnit examples from multiple runners. Decide whether an opt-in requirement can distinguish a successful job with skipped tests from completed tests, without pretending a conclusion proves scope. Build only an evidence-bound check; reject aggregate guesses.
- [ ] **GitHub Actions integration versus existing metrics tools.** Compare `gh api`, job summaries, native required checks, self-hosted queue tools and release evidence gates. Try a copyable public fixture and measure setup effort. Prefer a short example over a custom Action unless repeat usage justifies maintenance.
- [ ] **Browser report viewer.** Test whether the current Markdown/JSON report is enough for users reviewing releases. If they need a viewer, prototype a static local-only reader with escaped job names; drop if it adds no real decision value.
- [ ] **Coverage limits and privacy.** Exercise more than 100 jobs, mixed attempts, unexpected status, oversized pages, and names containing punctuation or private identifiers. Document what the report omits; only claim coverage supported by fixtures.

### Research findings — 27 Dec 2026: real required-step evidence

**Decision: opt-in required-step checking is worth prototyping.** A public actions/checkout job returned an overall successful job conclusion, while its step `Validate runner OS` had a completed status and skipped conclusion. Even the skipped step had timestamps. This is a concrete gap for a maintainer requiring a particular step to execute successfully.

The smallest contract is an explicit step display name inside an already-required job's REST steps array; exactly one matching step must be completed and successful. Use the REST step number only for diagnostics, and distinguish skipped, missing or duplicate matches from unavailable/malformed step evidence. Retain the exact existing run/attempt/SHA and job-only semantics when no step requirement is supplied.

Acceptance: completed successful required step passes; the observed skipped step fails opt-in while existing job-only check continues passing; absent steps array is unknown evidence; duplicate names are ambiguous. A REST step conclusion is not raw outcome before continue-on-error and does not prove which tests ran or how many.

Sources: [actual public REST job](https://api.github.com/repos/actions/checkout/actions/jobs/152218017639), [run job page](https://github.com/actions/checkout/actions/runs/49449167114/job/152218017639), [workflow jobs API](https://docs.github.com/en/rest/actions/workflow-jobs#list-jobs-for-a-workflow-run-attempt), [steps context](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts#steps-context).

## Deferred / out of scope

- [ ] **macOS runner verification.** The cancelled macOS example is synthetic. Claim support after a real macOS job runs the full suite and verifies the installed console command and summary output.
- [ ] **Local browser preview.** Revisit if users need to inspect reports away from GitHub and the CLI formats prove insufficient. A prototype would need to render literal job names and open locally without a server or external requests.
- [ ] **Workflow generation and automatic test attestation.** Keep the project focused on auditing supplied evidence. A GitHub job conclusion alone cannot establish which individual tests ran.
