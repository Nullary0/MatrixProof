"""Audit one GitHub Actions job export against explicit requirements."""

import argparse
import json
import os
import re
import stat
from collections import defaultdict
from pathlib import Path

VERSION = "0.6.0"
MAX_BYTES = 16 * 1024 * 1024
BINDING = ("run_id", "run_attempt", "head_sha")
ACTIVE = {"queued", "in_progress", "waiting", "pending", "requested"}
CONCLUSIONS = {
    "success", "failure", "skipped", "cancelled", "timed_out", "neutral",
    "action_required", "stale", "startup_failure",
}


class InputError(ValueError):
    """The input cannot support a reliable comparison."""


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InputError("duplicate JSON key")
        result[key] = value
    return result


def reject_constant(_):
    raise InputError("non-finite JSON number")


def open_without_waiting(path, flags):
    # On POSIX, a file replaced by a FIFO between stat and open must not block.
    return os.open(path, flags | getattr(os, "O_NONBLOCK", 0))


def read_json(path, label):
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            raise InputError("expected a regular JSON file")
        with open(path, "rb", opener=open_without_waiting) as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise InputError("expected a regular JSON file")
            data = stream.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise InputError(f"exceeds the {MAX_BYTES}-byte limit")
        return json.loads(
            data.decode("utf-8-sig"),
            object_pairs_hook=unique_object,
            parse_constant=reject_constant,
        )
    except OSError as exc:
        raise InputError(f"cannot read {label}") from exc
    except InputError as exc:
        raise InputError(f"{label}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise InputError(f"{label}: invalid JSON at line {exc.lineno}, column {exc.colno}") from exc
    except (ValueError, RecursionError) as exc:
        raise InputError(f"{label} must contain valid UTF-8 JSON") from exc


def valid_name(value):
    return isinstance(value, str) and value.strip() and value.isprintable()


def check_config(config):
    fields = {*BINDING, "required_jobs"}
    if not isinstance(config, dict) or set(config) - {"required_steps"} != fields:
        raise InputError("config needs run_id, run_attempt, head_sha and required_jobs")
    for key in ("run_id", "run_attempt"):
        if type(config[key]) is not int or config[key] < 1:
            raise InputError(f"config {key} must be a positive integer")
    sha = config["head_sha"]
    if not isinstance(sha, str) or not re.fullmatch("[0-9a-f]{40}", sha):
        raise InputError("config head_sha must be 40 lowercase hex digits")
    names = config["required_jobs"]
    if not valid_names(names):
        raise InputError("required_jobs must be a nonempty array of printable job names")
    if len(set(names)) != len(names):
        raise InputError("duplicate name in required_jobs")
    steps = config.get("required_steps", {})
    if not isinstance(steps, dict) or not steps.keys() <= set(names):
        raise InputError("required_steps must map required job names to step names")
    for step_names in steps.values():
        if not valid_names(step_names) or len(set(step_names)) != len(step_names):
            raise InputError("each required_steps list needs nonempty, printable, unique step names")


def valid_names(names):
    return isinstance(names, list) and bool(names) and all(map(valid_name, names))


def collect_jobs(export):
    pages = export if isinstance(export, list) else [export]
    if not pages:
        raise InputError("expected at least one REST page")
    jobs = []
    total = None
    for number, page in enumerate(pages, 1):
        if not isinstance(page, dict) or not isinstance(page.get("jobs"), list):
            raise InputError(f"page {number} needs a jobs array")
        count = page.get("total_count")
        if type(count) is not int or count < 0:
            raise InputError(f"page {number} needs a nonnegative integer total_count")
        if total is not None and count != total:
            raise InputError(f"page {number} total_count differs from page 1")
        total = count
        if len(pages) > 1 and not page["jobs"]:
            raise InputError(f"unexpected empty page {number}")
        jobs.extend(page["jobs"])
    if total != len(jobs):
        raise InputError(f"incomplete or inconsistent export ({len(jobs)} of {total} jobs)")
    return jobs


def index_jobs(export, config):
    groups = defaultdict(list)
    seen = set()
    for i, job in enumerate(collect_jobs(export)):
        row = f"jobs[{i}]"
        if not isinstance(job, dict) or not valid_name(job.get("name")):
            raise InputError(f"{row} needs a printable job name")
        job_id = job.get("id")
        if type(job_id) is not int or job_id < 1:
            raise InputError(f"{row} needs a positive integer id")
        if job_id in seen:
            raise InputError(f"{row} repeats job id {job_id}")
        seen.add(job_id)
        for key in BINDING:
            if key not in job:
                raise InputError(f"{row} missing {key}")
            if type(job[key]) is not type(config[key]) or job[key] != config[key]:
                raise InputError(f"{row} {key} does not match config")

        check_state(job, row)
        groups[job["name"]].append(job)
    return groups


def check_state(record, label):
    status = record.get("status")
    if not isinstance(status, str) or (status != "completed" and status not in ACTIVE):
        raise InputError(f"{label} missing or unsupported status")
    if "conclusion" not in record:
        raise InputError(f"{label} missing conclusion")
    conclusion = record["conclusion"]
    if status == "completed":
        if not isinstance(conclusion, str) or conclusion not in CONCLUSIONS:
            raise InputError(f"{label} missing or unsupported completed conclusion")
    elif conclusion is not None:
        raise InputError(f"{label} unfinished record has a conclusion")


def match_result(matches):
    if not matches:
        return "missing"
    if len(matches) > 1:
        return "duplicate"
    if matches[0]["status"] != "completed":
        return "incomplete"
    return matches[0]["conclusion"]


def audit_steps(job, names):
    steps = job.get("steps")
    label = f"job #{job['id']}"
    if not isinstance(steps, list):
        raise InputError(f"{label} needs a steps array for required step evidence")

    groups = defaultdict(list)
    seen = set()
    for i, step in enumerate(steps):
        row = f"{label} steps[{i}]"
        if not isinstance(step, dict) or not valid_name(step.get("name")):
            raise InputError(f"{row} needs a printable step name")
        number = step.get("number")
        if type(number) is not int or number < 1 or number in seen:
            raise InputError(f"{row} needs a unique positive integer step number")
        seen.add(number)
        check_state(step, row)
        groups[step["name"]].append(
            {key: step[key] for key in ("number", "status", "conclusion")}
        )

    results = []
    for name in names:
        matches = sorted(groups.get(name, []), key=lambda step: step["number"])
        results.append({"name": name, "result": match_result(matches), "matches": matches})
    return results


def audit(config, export):
    check_config(config)
    groups = index_jobs(export, config)
    results = []
    for name in config["required_jobs"]:
        matches = sorted(groups.pop(name, []), key=lambda job: job["id"])
        result = match_result(matches)
        item = {
            "name": name,
            "result": result,
            "matches": [{key: job[key] for key in ("id", "status", "conclusion")} for job in matches],
        }
        step_names = config.get("required_steps", {}).get(name)
        if result == "success" and step_names:
            item["required_steps"] = audit_steps(matches[0], step_names)
            if any(step["result"] != "success" for step in item["required_steps"]):
                item["result"] = "step_failed"
        results.append(item)

    passed = sum(item["result"] == "success" for item in results)
    return {
        "result": "pass" if passed == len(results) else "fail",
        "expected": {key: config[key] for key in BINDING},
        "passed": passed,
        "required": results,
        "extra_jobs": sorted(name for name, jobs in groups.items() for _ in jobs),
    }


def render(report):
    if report["result"] == "error":
        return f"ERROR  {report['error']}"
    expected = report["expected"]
    lines = [
        f"{report['result'].upper()}  {report['passed']}/{len(report['required'])} required jobs",
        f"Run {expected['run_id']}  attempt {expected['run_attempt']}  {expected['head_sha']}",
    ]
    for item in report["required"]:
        details = ", ".join(
            f"#{job['id']} {job['conclusion'] or job['status']}" for job in item["matches"]
        )
        suffix = f"  ({details})" if details else ""
        lines.append(f"{item['result']:16} {json.dumps(item['name'])}{suffix}")
        for step in item.get("required_steps", []):
            details = ", ".join(
                f"#{match['number']} {match['conclusion'] or match['status']}"
                for match in step["matches"]
            )
            suffix = f"  ({details})" if details else ""
            lines.append(f"  step {step['result']:12} {json.dumps(step['name'])}{suffix}")
    for name in report["extra_jobs"]:
        lines.append(f"{'extra':16} {json.dumps(name)}")
    return "\n".join(lines)


def manifest_config(path, identity):
    requirements = read_json(path, "manifest")
    if isinstance(requirements, list):
        requirements = {"required_jobs": requirements}
    if (not isinstance(requirements, dict) or "required_jobs" not in requirements
            or requirements.keys() - {"required_jobs", "required_steps"}):
        raise InputError("manifest needs a job-name array or an object with required_jobs and optional required_steps")
    return {**identity, **requirements}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("config", nargs="?", type=Path, help="expected run and required job names (JSON)")
    parser.add_argument("jobs", type=Path, help="REST jobs object or array of pages (JSON)")
    parser.add_argument("--manifest", type=Path, help="JSON array of job names or object with job and step requirements")
    parser.add_argument("--run-id", type=int, help="expected run ID for --manifest")
    parser.add_argument("--run-attempt", type=int, help="expected attempt for --manifest")
    parser.add_argument("--head-sha", help="expected commit SHA for --manifest")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", help="write a JSON report")
    output.add_argument("--markdown", action="store_true", help="write a Markdown step summary")
    parser.add_argument("--version", action="version", version=f"MatrixProof {VERSION}")
    args = parser.parse_intermixed_args()
    identity = {key: getattr(args, key) for key in BINDING}
    if args.manifest is not None:
        if args.config is not None:
            parser.error("use a config or --manifest, not both")
        if any(value is None for value in identity.values()):
            parser.error("--manifest requires --run-id, --run-attempt and --head-sha")
    elif args.config is None or any(value is not None for value in identity.values()):
        parser.error("provide a config, or use --manifest with all three identity options")

    try:
        if args.manifest is not None:
            config = manifest_config(args.manifest, identity)
        else:
            config = read_json(args.config, "config")
        report = audit(config, read_json(args.jobs, "jobs export"))
    except InputError as exc:
        report = {"result": "error", "error": str(exc)}
    if args.json:
        print(json.dumps(report, sort_keys=True, indent=2))
    elif args.markdown:
        # Indented code keeps job names literal even when they contain Markdown fences.
        print("## MatrixProof\n")
        for line in render(report).splitlines():
            print(f"    {line}")
    else:
        print(render(report))
    return {"pass": 0, "fail": 1, "error": 2}[report["result"]]


if __name__ == "__main__":
    raise SystemExit(main())
