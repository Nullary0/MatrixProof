import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import matrixproof as mp

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def example(name):
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.config = example("required.json")
        self.export = example("passing.json")
        self.job = self.export["jobs"][0]

    def test_exact_names_including_case_and_spaces(self):
        for name in (self.job["name"].upper(), self.job["name"] + " "):
            self.job["name"] = name
            report = mp.audit(self.config, self.export)
            self.assertEqual(report["required"][0]["result"], "missing")
            self.assertEqual(report["extra_jobs"], [name])

    def test_valid_extra_does_not_change_required_outcome(self):
        report = mp.audit(self.config, example("cancelled.json"))
        self.assertEqual(report["result"], "pass")
        self.assertEqual(report["extra_jobs"], ["test (macos-latest, 3.13)"])

    def test_empty_export_is_missing_all(self):
        report = mp.audit(self.config, {"total_count": 0, "jobs": []})
        self.assertEqual(report["result"], "fail")
        self.assertEqual([r["result"] for r in report["required"]], ["missing"] * 4)

    def test_completed_conclusions(self):
        for value in ("skipped", "cancelled", "failure", "timed_out", "neutral",
                      "action_required", "stale", "startup_failure"):
            with self.subTest(value=value):
                self.job["conclusion"] = value
                report = mp.audit(self.config, self.export)
                self.assertEqual(report["result"], "fail")
                self.assertEqual(report["required"][0]["result"], value)

    def test_incomplete(self):
        for status in ("queued", "in_progress", "waiting", "pending", "requested"):
            self.job.update(status=status, conclusion=None)
            report = mp.audit(self.config, self.export)
            self.assertEqual(report["result"], "fail")
            self.assertEqual(report["required"][0]["result"], "incomplete")
            self.assertIn(status, mp.render(report))

    def test_duplicates_cannot_pass_even_if_both_successful(self):
        self.export["jobs"].append(dict(self.job, id=1))
        self.export["total_count"] += 1
        report = mp.audit(self.config, self.export)
        self.assertEqual(report["result"], "fail")
        first = report["required"][0]
        self.assertEqual(first["result"], "duplicate")
        self.assertEqual([job["id"] for job in first["matches"]], [1, 9001])

    def test_same_id_cannot_cover_two_names(self):
        self.job["id"] = self.export["jobs"][1]["id"]
        with self.assertRaisesRegex(mp.InputError, "repeats job id"):
            mp.audit(self.config, self.export)

    def test_mixed_evidence_even_in_extra_jobs(self):
        for key, value in (("run_id", 9), ("run_attempt", 1), ("head_sha", "a" * 40),
                           ("run_id", 4242.0), ("run_attempt", "2")):
            with self.subTest(key=key, value=value):
                export = example("cancelled.json")
                export["jobs"][-1][key] = value
                with self.assertRaisesRegex(mp.InputError, key):
                    mp.audit(self.config, export)

    def test_every_field_is_required(self):
        for key in self.job:
            export = example("passing.json")
            del export["jobs"][0][key]
            with self.subTest(key=key), self.assertRaises(mp.InputError):
                mp.audit(self.config, export)

    def test_unsupported_or_contradictory_evidence(self):
        for update in ({"status": "in_progress"}, {"status": "done"},
                       {"conclusion": None}, {"conclusion": "unknown"},
                       {"id": True}, {"name": "a\nb"}, {"name": []},
                       {"status": {}}, {"conclusion": []}):
            self.export["jobs"][0] = dict(self.job, **update)
            with self.subTest(update=update), self.assertRaises(mp.InputError):
                mp.audit(self.config, self.export)

    def test_incomplete_and_malformed_exports(self):
        for export in ([], {}, {"jobs": []}, {"total_count": False, "jobs": []},
                       {"jobs": [None], "total_count": 1}, {"jobs": {}, "total_count": 0},
                       dict(self.export, total_count=5), dict(self.export, total_count=3)):
            with self.assertRaises(mp.InputError):
                mp.audit(self.config, export)

    def test_config_cannot_be_vacuous_or_ambiguous(self):
        for values in ({"required_jobs": names} for names in
                       ([], "test", [" "], [1], ["test", "test"], ["\x1b"])):
            with self.assertRaises(mp.InputError):
                mp.audit({**self.config, **values}, self.export)
        for values in ({"run_id": False}, {"run_attempt": 0}, {"head_sha": "abcdef"},
                       {"head_sha": "z" * 40}, {"optional_jobs": ["test"]}):
            with self.assertRaises(mp.InputError):
                mp.audit({**self.config, **values}, self.export)

    def test_report_independent_of_api_order(self):
        export = example("gaps.json")
        before = mp.audit(self.config, export)
        export["jobs"].reverse()
        after = mp.audit(self.config, export)
        self.assertEqual(before, after)
        self.assertEqual(mp.render(before), mp.render(after))


class CommandTests(unittest.TestCase):
    def invoke(self, code, *args):
        process = subprocess.run(
            [sys.executable, str(ROOT / "matrixproof.py"), *args],
            cwd=EXAMPLES, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(process.returncode, code, process.stderr or process.stdout)
        self.assertEqual(process.stderr, "")
        return process.stdout

    def manifest_args(self):
        config = example("required.json")
        return ["--manifest", "job-names.json", "--run-id", str(config["run_id"]),
                "--run-attempt", str(config["run_attempt"]), "--head-sha", config["head_sha"]]

    def test_manifest_matches_config_output(self):
        for export, code in (("passing.json", 0), ("gaps.json", 1)):
            expected = self.invoke(code, "required.json", export, "--json")
            self.assertEqual(self.invoke(code, export, *self.manifest_args(), "--json"), expected)

    def test_manifest_invalid_binding_or_names(self):
        for index, value in ((1, "required.json"), (3, "0"), (5, "1"), (7, "bad-sha")):
            flags = self.manifest_args()
            flags[index] = value
            result = self.invoke(2, "passing.json", *flags, "--json")
            self.assertEqual(json.loads(result)["result"], "error")

    def test_manifest_usage_errors(self):
        flags = self.manifest_args()
        cases = [(*flags[:i], *flags[i + 2:]) for i in (2, 4, 6)]
        cases.extend([("required.json", *flags), ("required.json", *flags[2:]), ()])
        for options in cases:
            result = subprocess.run(
                [sys.executable, str(ROOT / "matrixproof.py"), "passing.json", *options],
                cwd=EXAMPLES, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("usage:", result.stderr)

    def test_output_flag_between_config_and_jobs(self):
        for flag in ("--json", "--markdown"):
            with self.subTest(flag=flag):
                expected = self.invoke(0, "required.json", "passing.json", flag)
                self.assertEqual(self.invoke(0, "required.json", flag, "passing.json"), expected)

    def test_public_skip_fixture_fails_step_gate(self):
        args = ("step-skip-config.json", "step-skip-reduced.json")
        report = json.loads(self.invoke(1, *args, "--json"))
        self.assertEqual(report["passed"], 0)
        job, = report["required"]
        self.assertEqual(job["matches"][0]["conclusion"], "success")
        self.assertEqual(job["result"], "step_failed")
        self.assertEqual([step["result"] for step in job["required_steps"]], ["success", "skipped"])
        self.assertIn('step skipped', self.invoke(1, *args, "--markdown"))

    def test_manifest_object_matches_combined_reports(self):
        cases = [
            ("required.json", "passing.json", 0),
            ("step-skip-config.json", "step-skip-reduced.json", 1),
        ]
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "manifest.json"
            jobs = Path(directory) / "jobs.json"
            for config_file, export_file, code in cases:
                config = example(config_file)
                manifest.write_text(json.dumps({
                    key: value for key, value in config.items() if key.startswith("required_")
                }), encoding="utf-8")
                flags = ["--manifest", manifest, "--run-id", str(config["run_id"]),
                         "--run-attempt", str(config["run_attempt"]), "--head-sha", config["head_sha"]]
                for output in ((), ("--json",), ("--markdown",)):
                    expected = self.invoke(code, config_file, export_file, *output)
                    self.assertEqual(self.invoke(code, export_file, *flags, *output), expected)
                if code == 1:
                    export = example(export_file)
                    export["jobs"][0]["steps"][1]["conclusion"] = "success"
                    jobs.write_text(json.dumps(export), encoding="utf-8")
                    self.assertEqual(self.invoke(0, config_file, jobs), self.invoke(0, jobs, *flags))
                    del export["jobs"][0]["steps"]
                    jobs.write_text(json.dumps(export), encoding="utf-8")
                    self.assertEqual(self.invoke(2, config_file, jobs), self.invoke(2, jobs, *flags))

    def test_manifest_object_rejects_identity_or_invalid_requirements(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "manifest.json"
            flags = self.manifest_args()
            flags[1] = manifest
            config = example("required.json")
            for requirements in (config, {"required_steps": {}},
                                 {"required_jobs": config["required_jobs"], "required_steps": {"wrong": ["step"]}}):
                manifest.write_text(json.dumps(requirements), encoding="utf-8")
                report = json.loads(self.invoke(2, "passing.json", *flags, "--json"))
                self.assertEqual(report["result"], "error")

    def test_version(self):
        self.assertEqual(self.invoke(0, "--version").strip(), "MatrixProof " + mp.VERSION)

    def test_four_jobs(self):
        output = self.invoke(0, "required.json", "passing.json")
        self.assertIn("PASS  4/4 required jobs", output)
        for os in ("ubuntu-latest", "windows-latest"):
            for version in ("3.12", "3.13"):
                self.assertIn(f"test ({os}, {version})", output)

    def test_mac_cancelled(self):
        output = self.invoke(1, "with-macos.json", "cancelled.json", "--json")
        report = json.loads(output)
        self.assertEqual(report["passed"], 4)
        self.assertEqual(report["required"][-1]["result"], "cancelled")

    def test_gaps(self):
        args = ("required.json", "gaps.json", "--json")
        output = self.invoke(1, *args)
        self.assertEqual(output, self.invoke(1, *args))
        results = [r["result"] for r in json.loads(output)["required"]]
        self.assertEqual(results, ["success", "skipped", "duplicate", "missing"])

    def test_input_errors_do_not_echo_file_contents(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "jobs.json"
            for data in (b'{"jobs":[],"jobs":[],"total_count":0}', b'{"value":NaN}',
                         b"\xff", b"private text", b"[" * 2000, b"{}"):
                path.write_bytes(data)
                report = json.loads(self.invoke(2, "required.json", path, "--json"))
                self.assertEqual(report["result"], "error")
                self.assertNotIn("private", report["error"])
        self.assertIn("cannot read", self.invoke(2, "required.json", path))

    def test_public_run_pages(self):
        output = self.invoke(0, "run-52057576523.json", "pages.json", "--json")
        report = json.loads(output)
        self.assertEqual(report["passed"], 4)
        self.assertEqual(report["expected"]["run_id"], 52057576523)

    def test_public_rerun_attempt_only_passes(self):
        output = self.invoke(0, "run-52059512470-attempt-2.json", "rerun-attempt-2.json", "--json")
        report = json.loads(output)
        self.assertEqual(report["passed"], 4)
        self.assertEqual(report["expected"]["run_attempt"], 2)
        output = self.invoke(2, "run-52059512470-attempt-2.json", "rerun-all.json", "--json")
        self.assertIn("run_attempt does not match config", json.loads(output)["error"])

    def test_oversize_and_malformed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "jobs.json"
            with path.open("wb") as stream:
                stream.truncate(mp.MAX_BYTES + 1)
            self.assertIn("byte limit", self.invoke(2, "required.json", path))
            path.write_text("[{")
            self.assertIn("line 1, column 3", self.invoke(2, "required.json", path))


    def test_markdown_keeps_hostile_names_literal(self):
        name = chr(96) * 5 + ' <img src="https://example.invalid"> [x](https://example.invalid) @owner'
        config = example("required.json")
        jobs = example("passing.json")
        config["required_jobs"][0] = name
        jobs["jobs"][0]["name"] = name
        extra = "~~~ <details> #123 | ![x](https://example.invalid)"
        jobs["jobs"].append(dict(jobs["jobs"][0], id=9999, name=extra))
        jobs["total_count"] += 1
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "config.json"
            jobs_path = Path(directory) / "jobs.json"
            config_path.write_text(json.dumps(config), encoding="utf-8")
            jobs_path.write_text(json.dumps(jobs), encoding="utf-8")
            args = (config_path, jobs_path)
            literal = self.invoke(0, *args)
            summary = self.invoke(0, *args, "--markdown")
        expected = ["## MatrixProof", "", *("    " + line for line in literal.splitlines())]
        self.assertEqual(summary.splitlines(), expected)
        self.assertIn(json.dumps(name), summary)
        self.assertIn(json.dumps(extra), summary)

    def test_identity_mismatch_reports_expected_and_observed_values(self):
        args = ("run-52059512470-attempt-2.json", "rerun-all.json")
        for output in ((), ("--json",), ("--markdown",)):
            report = self.invoke(2, *args, *output)
            self.assertRegex(report, r"job #\d+")
            self.assertIn("run_attempt does not match config (expected 2, found 1)", report)

    def test_invalid_identity_does_not_echo_untrusted_values(self):
        export = example("passing.json")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "jobs.json"
            for field in ("run_id", "run_attempt", "head_sha"):
                export["jobs"][0][field] = "example-invalid-value"
                path.write_text(json.dumps(export), encoding="utf-8")
                report = self.invoke(2, "required.json", path, "--json")
                self.assertIn(f"invalid {field}", report)
                self.assertNotIn("example-invalid-value", report)
                export["jobs"][0][field] = example("required.json")[field]

    def test_markdown_preserves_failure_and_error_exit_codes(self):
        failure = self.invoke(1, "with-macos.json", "cancelled.json", "--markdown")
        self.assertIn("\n    FAIL  4/5 required jobs", failure)
        error = self.invoke(2, "required.json", "required.json", "--markdown")
        self.assertIn("\n    ERROR", error)

    def test_output_formats_are_mutually_exclusive(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "matrixproof.py"),
             "required.json", "passing.json", "--json", "--markdown"],
            cwd=EXAMPLES, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")


class PageTests(unittest.TestCase):
    def setUp(self):
        self.config = example("required.json")
        self.export = example("passing.json")
        jobs = self.export["jobs"]
        self.pages = [dict(total_count=4, jobs=jobs[:2]), dict(total_count=4, jobs=jobs[2:])]

    def test_order_and_single_page_compatibility(self):
        expected = mp.audit(self.config, self.export)
        for pages in ([self.export], self.pages, self.pages[::-1]):
            self.assertEqual(mp.audit(self.config, pages), expected)

    def test_missing_page_with_all_required_jobs_visible(self):
        self.config["required_jobs"] = self.config["required_jobs"][:2]
        with self.assertRaisesRegex(mp.InputError, "2 of 4"):
            mp.audit(self.config, self.pages[:1])

    def test_malformed_and_inconsistent_pages(self):
        for second in (None, [], {}, {"jobs": []}, dict(self.pages[1], total_count=3),
                       dict(self.pages[1], total_count=4.0), dict(total_count=4, jobs=[])):
            with self.subTest(page=second), self.assertRaises(mp.InputError):
                mp.audit(self.config, [self.pages[0], second])

    def test_repeated_page(self):
        with self.assertRaisesRegex(mp.InputError, "repeats job id"):
            mp.audit(self.config, [self.pages[0]] * 2)

    def test_duplicate_name_across_pages(self):
        self.pages[1]["jobs"][0]["name"] = self.config["required_jobs"][0]
        report = mp.audit(self.config, self.pages)
        self.assertEqual(report["required"][0]["result"], "duplicate")
        self.assertEqual(report["result"], "fail")

    def test_wrong_identity_on_later_page(self):
        job = self.pages[1]["jobs"][0]
        for field, value in (("head_sha", "a" * 40), ("run_id", 1), ("run_attempt", 1)):
            original = job[field]
            job[field] = value
            with self.assertRaisesRegex(mp.InputError, field):
                mp.audit(self.config, self.pages)
            job[field] = original

    def test_partial_rerun_is_missing_other_required_jobs(self):
        rerun = {"total_count": 2, "jobs": self.pages[0]["jobs"]}
        report = mp.audit(self.config, [rerun])
        self.assertEqual(report["result"], "fail")
        self.assertEqual([r["result"] for r in report["required"]],
                         ["success", "success", "missing", "missing"])


class StepTests(unittest.TestCase):
    def setUp(self):
        self.config = example("step-skip-config.json")
        self.export = example("step-skip-reduced.json")
        self.job = self.export["jobs"][0]
        self.step = self.job["steps"][1]

    def report(self):
        return mp.audit(self.config, self.export)

    def test_two_steps_must_both_succeed(self):
        self.step["conclusion"] = "success"
        self.assertEqual(self.report()["result"], "pass")
        self.step["conclusion"] = "failure"
        report = self.report()
        self.assertEqual(report["result"], "fail")
        self.assertEqual(report["required"][0]["required_steps"][1]["result"], "failure")

    def test_renamed_step_is_missing_and_duplicates_are_ambiguous(self):
        self.step["name"] = "validate runner OS"
        self.assertEqual(self.report()["required"][0]["required_steps"][1]["result"], "missing")
        self.step.update(name="Validate runner OS", conclusion="success")
        self.job["steps"].append(dict(self.step, number=4))
        self.assertEqual(self.report()["required"][0]["required_steps"][1]["result"], "duplicate")

    def test_steps_array_must_be_available_when_required(self):
        del self.job["steps"]
        with self.assertRaisesRegex(mp.InputError, "needs a steps array"):
            self.report()
        self.job["steps"] = []
        report = self.report()
        self.assertEqual([row["result"] for row in report["required"][0]["required_steps"]],
                         ["missing", "missing"])
        self.job["steps"] = {}
        with self.assertRaises(mp.InputError):
            self.report()

    def test_malformed_step_evidence(self):
        for change in ({"status": "bogus"}, {"status": "queued"}, {"conclusion": None},
                       {"conclusion": []}, {"number": 2}, {"name": ""}):
            with self.subTest(change=change):
                self.job["steps"][1] = dict(self.step, **change)
                with self.assertRaises(mp.InputError):
                    self.report()

    def test_required_steps_must_reference_required_jobs(self):
        name = self.job["name"]
        for requirements in (None, {"other": ["test"]}, {name: []}, {name: ["test", "test"]}):
            with self.subTest(requirements=requirements):
                self.config["required_steps"] = requirements
                with self.assertRaises(mp.InputError):
                    self.report()

    def test_job_only_ignores_steps_and_keeps_report_shape(self):
        del self.config["required_steps"]
        before = self.report()
        self.assertEqual(before["result"], "pass")
        self.assertNotIn("required_steps", before["required"][0])
        self.job["steps"] = None
        self.assertEqual(self.report(), before)

    def test_unsuccessful_job_keeps_its_job_result(self):
        self.job["conclusion"] = "failure"
        del self.job["steps"]
        job, = self.report()["required"]
        self.assertEqual(job["result"], "failure")
        self.assertNotIn("required_steps", job)
