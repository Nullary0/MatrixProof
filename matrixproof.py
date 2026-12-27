"""Audit one GitHub Actions job export against explicit requirements."""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

VERSION = "0.4.1"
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


def read_json(path, label):
    try:
        with path.open("rb") as stream:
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
    if not isinstance(config, dict) or set(config) != {*BINDING, "required_jobs"}:
        raise InputError("config needs exactly run_id, run_attempt, head_sha and required_jobs")
    for key in ("run_id", "run_attempt"):
        if type(config[key]) is not int or config[key] < 1:
            raise InputError(f"config {key} must be a positive integer")
    sha = config["head_sha"]
    if not isinstance(sha, str) or not re.fullmatch("[0-9a-f]{40}", sha):
        raise InputError("config head_sha must be 40 lowercase hex digits")
    names = config["required_jobs"]
    if not isinstance(names, list) or not names or not all(map(valid_name, names)):
        raise InputError("required_jobs must be a nonempty array of printable job names")
    if len(set(names)) != len(names):
        raise InputError("duplicate name in required_jobs")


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

        status = job.get("status")
        if not isinstance(status, str) or (status != "completed" and status not in ACTIVE):
            raise InputError(f"{row} missing or unsupported status")
        if "conclusion" not in job:
            raise InputError(f"{row} missing conclusion")
        conclusion = job["conclusion"]
        if status == "completed":
            if not isinstance(conclusion, str) or conclusion not in CONCLUSIONS:
                raise InputError(f"{row} missing or unsupported completed conclusion")
        elif conclusion is not None:
            raise InputError(f"{row} unfinished job has a conclusion")
        groups[job["name"]].append(
            {"id": job_id, "status": status, "conclusion": conclusion}
        )
    return groups


def audit(config, export):
    check_config(config)
    groups = index_jobs(export, config)
    results = []
    for name in config["required_jobs"]:
        matches = sorted(groups.pop(name, []), key=lambda job: job["id"])
        if not matches:
            result = "missing"
        elif len(matches) > 1:
            result = "duplicate"
        elif matches[0]["status"] != "completed":
            result = "incomplete"
        else:
            result = matches[0]["conclusion"]
        results.append({"name": name, "result": result, "matches": matches})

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
    for name in report["extra_jobs"]:
        lines.append(f"{'extra':16} {json.dumps(name)}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("config", nargs="?", type=Path, help="expected run and required job names (JSON)")
    parser.add_argument("jobs", type=Path, help="REST jobs object or array of pages (JSON)")
    parser.add_argument("--manifest", type=Path, help="JSON array of required job names")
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
            config = {**identity, "required_jobs": read_json(args.manifest, "manifest")}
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
