# Roadmap

MatrixProof checks whether an explicit list of GitHub Actions jobs succeeded for one run, attempt and commit. A passing job can still skip test steps or run zero tests. Keep job results, step results and test reports distinct when designing new checks.

## Done

- [x] **0.1.0** Offline audit with exact job names and run identity, text and JSON reports, and separate exit codes for failed requirements and invalid input. All four Linux and Windows jobs ran 18 tests each. [Commit](https://github.com/Nullary0/MatrixProof/commit/d131bae98306fd923972a5351159f4ba8b5e37ed) · [CI](https://github.com/Nullary0/MatrixProof/actions/runs/52057576523)
- [x] **0.2.0** Accept paginated REST exports, check counts and identities across pages, and limit each input file to 16 MiB. A real two-page export passed. Tests cover missing pages and synthetic partial reruns. All four jobs ran 27 tests each. [Commit](https://github.com/Nullary0/MatrixProof/commit/cd1902999e9daf068546b8483ddc1bc7a44208bb) · [CI](https://github.com/Nullary0/MatrixProof/actions/runs/52057972079)
- [x] **0.3.0** Installable console command and Markdown step summaries with literal job names. All four Linux and Windows jobs ran 30 tests each and checked the installed command from outside the checkout with Python 3.12 and 3.13. [Commit](https://github.com/Nullary0/MatrixProof/commit/e4d68e5893d155fea0eb6009b7aea700641a665f) · [CI](https://github.com/Nullary0/MatrixProof/actions/runs/52058414039)

## In development

- [ ] **Review real partial-rerun evidence.** This is the next validation task. With maintainer approval, use a public test run where only a subset of jobs reruns. Save the attempt-specific responses, retain only the public fields needed for a fixture, and compare with the synthetic tests. A complete export missing required jobs should exit 1. An incomplete page or a mixed-attempt export should exit 2. If GitHub returns a different shape, document it and turn it into a regression case before changing the audit rules.

## Planned

The versions below are proposed checkpoints. Start with the first item and use the findings to decide whether the later items are worth implementing.

- [ ] **0.4 candidate · Make requirements easier to write.** Work through one example with exact matrix display names and separate trusted run identity values. Keep the existing JSON config usable. Consider a reusable names-only manifest if updating run metadata for every audit proves awkward. Acceptance check: a maintainer can set up the example without copying names from the observed jobs, and removing a required job from the export still fails the audit.
- [ ] **0.5 candidate · Document an optional GitHub Actions integration.** After the partial-rerun review, provide one copyable example that gathers the intended attempt's pages, runs the installed CLI and writes the summary. Document any credentials needed to fetch private evidence separately from the offline audit. Acceptance check: the example produces a summary and fails the step for a missing required job while preserving the underlying exit code.
- [ ] **Later · Refine diagnostics where real exports expose ambiguity.** Compare text, Markdown and JSON for an incomplete export, a mixed attempt and a failed job. Acceptance check: a maintainer can tell which input to fix from the report, and existing JSON consumers retain their result fields and exit codes.
- [ ] **Later · Evaluate explicit required-step evidence.** Start only if users need to catch skipped steps within successful jobs and the REST exports carry enough step identity and conclusion data. Acceptance check: a successful job with a skipped required step fails the opt-in check, and missing step data is reported as unavailable. Individual test execution still needs independent evidence such as a test report.

## Deferred / out of scope

- [ ] **macOS runner verification.** The cancelled macOS example is synthetic. Claim support after a real macOS job runs the full suite and verifies the installed console command and summary output.
- [ ] **Local browser preview.** Revisit if users need to inspect reports away from GitHub and the CLI formats prove insufficient. A prototype would need to render literal job names and open locally without a server or external requests.
- [ ] **Workflow generation and automatic test attestation.** Keep the project focused on auditing supplied evidence. A GitHub job conclusion alone cannot establish which individual tests ran.
