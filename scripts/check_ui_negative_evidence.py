#!/usr/bin/env python3
"""Check actual Playwright popup-hit observations from the isolated form fixture.

A failed process alone is not a successful negative case. Missing browser output,
skips, retries, wrong viewports and unrelated assertion failures are rejected.
This reads the existing Playwright JSON report; it does not run a browser or
establish authenticated-host or business acceptance.
"""
import argparse
import base64
import binascii
import json
import math
from pathlib import Path
import sys
import zipfile

VIEWPORTS = {(1280, 800), (390, 844)}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def specs(suite):
    require(isinstance(suite, dict), "invalid suite")
    own, children = suite.get("specs", []), suite.get("suites", [])
    require(isinstance(own, list) and isinstance(children, list), "invalid suite lists")
    yield from own
    for child in children:
        yield from specs(child)


def check_full(report, exit_code):
    require(exit_code == 0, "full browser suite did not succeed")
    require(isinstance(report, dict) and report.get("errors") == [], "runner errors or missing result")
    statistics = report.get("stats", {})
    expected = {"expected": 13, "unexpected": 0, "skipped": 0, "flaky": 0}
    require(isinstance(statistics, dict) and all(type(statistics.get(k)) is int
            and statistics[k] == value for k, value in expected.items()), "full suite must pass 13 tests without skips")
    suites = report.get("suites")
    require(isinstance(suites, list), "missing suites")
    cases = [item for suite in suites for item in specs(suite)]
    require(len(cases) == 13, "full suite must contain 13 test cases")
    sources = {"before.spec.cjs": 0, "list.spec.cjs": 0, "retrofit.spec.cjs": 0}
    for spec in cases:
        require(isinstance(spec, dict) and isinstance(spec.get("file"), str)
                and spec["file"] in sources, "unexpected full-suite source")
        sources[spec["file"]] += 1
        tests = spec.get("tests")
        require(isinstance(tests, list) and len(tests) == 1, "unexpected project/test count")
        test = tests[0]
        require(isinstance(test, dict) and test.get("expectedStatus") == "passed"
                and test.get("status") == "expected", "full-suite test did not pass")
        results = test.get("results")
        require(isinstance(results, list) and len(results) == 1, "missing full-suite result or retries")
        result = results[0]
        require(isinstance(result, dict) and result.get("status") == "passed" and result.get("errors") == []
                and type(result.get("retry")) is int and result["retry"] == 0, "full-suite result did not pass")
    require(sources == {"before.spec.cjs": 2, "list.spec.cjs": 9, "retrofit.spec.cjs": 2},
            "full-suite source coverage changed")
    return {"status": "PASS", "case": "full", "browser_exit_code": exit_code,
            "tests_passed": 13, "tests_skipped": 0, "scope": "isolated browser fixture, not authenticated-host acceptance"}


def readable_trace(report, test, attachments, report_path):
    require(isinstance(report_path, Path), "report location required for trace verification")
    traces = [a for a in attachments if a.get("name") == "trace"]
    require(len(traces) == 1 and traces[0].get("contentType") == "application/zip"
            and isinstance(traces[0].get("path"), str), "one trace.zip attachment is required per viewport")
    config = report.get("config", {})
    require(isinstance(config, dict), "missing trace output configuration")
    projects = config.get("projects")
    require(isinstance(projects, list) and len(projects) == 1 and isinstance(projects[0], dict),
            "one trace output project is required")
    project = projects[0]
    require(isinstance(project.get("outputDir"), str) and isinstance(project.get("id"), str)
            and test.get("projectId") == project["id"], "trace project binding mismatch")
    original_root, original_trace = Path(project["outputDir"]), Path(traces[0]["path"])
    require(original_root.is_absolute() and original_trace.is_absolute()
            and ".." not in original_root.parts and ".." not in original_trace.parts,
            "invalid trace path")
    # CI moves the complete test-results directory beside its archived results.json.
    relative = original_trace.relative_to(original_root)
    require(relative.name == "trace.zip" and len(relative.parts) >= 2, "invalid trace output path")
    archived_root = report_path.parent.resolve(strict=True)
    trace = (archived_root / relative).resolve(strict=True)
    require(trace.is_relative_to(archived_root) and trace.is_file(), "trace is outside the archived case")
    with zipfile.ZipFile(trace) as archive:
        require(any(item.filename.endswith(".trace") and item.file_size > 0 for item in archive.infolist()),
                "trace archive contains no trace events")
        require(archive.testzip() is None, "trace archive is corrupt")
    return trace


def check(report, case, exit_code, report_path=None, require_traces=False):
    if case == "full":
        require(not require_traces, "per-viewport trace checks apply to clip, mask and fixed")
        return check_full(report, exit_code)
    negative = case != "fixed"
    require(exit_code == (1 if negative else 0), "unexpected browser command exit code")
    require(isinstance(report, dict) and report.get("errors") == [], "runner errors or missing result")
    statistics = report.get("stats", {})
    expected = {"expected": 0 if negative else 2, "unexpected": 2 if negative else 0,
                "skipped": 0, "flaky": 0}
    require(isinstance(statistics, dict) and all(type(statistics.get(k)) is int
            and statistics[k] == value for k, value in expected.items()), "unexpected test totals")
    suites = report.get("suites")
    require(isinstance(suites, list), "missing suites")
    cases = [item for suite in suites for item in specs(suite)]
    require(len(cases) == 2, "exactly two viewport tests are required")
    seen, trace_paths, observed = set(), set(), []
    for spec in cases:
        require(isinstance(spec, dict) and spec.get("file") == "retrofit.spec.cjs", "wrong test source")
        tests = spec.get("tests")
        require(isinstance(tests, list) and len(tests) == 1, "unexpected project/test count")
        test = tests[0]
        require(isinstance(test, dict) and test.get("expectedStatus") == "passed"
                and test.get("status") == ("unexpected" if negative else "expected"), "wrong test outcome")
        results = test.get("results")
        require(isinstance(results, list) and len(results) == 1, "missing result or retries")
        result = results[0]
        require(isinstance(result, dict) and result.get("status") == ("failed" if negative else "passed")
                and type(result.get("retry")) is int and result["retry"] == 0, "wrong browser result")
        errors = result.get("errors")
        require(isinstance(errors, list) and len(errors) == (1 if negative else 0), "unexpected errors")
        if negative:
            require(isinstance(errors[0], dict) and isinstance(errors[0].get("message"), str)
                    and errors[0]["message"].startswith("Error: Actual pointer click at displayed option: "),
                    "failure was not the actual pointer assertion")
        attachments = result.get("attachments")
        require(isinstance(attachments, list) and all(isinstance(a, dict) for a in attachments),
                "missing attachments")
        if require_traces:
            trace = readable_trace(report, test, attachments, report_path)
            require(trace not in trace_paths, "viewports must have distinct traces")
            trace_paths.add(trace)
        hits = [a for a in attachments if a.get("name") == "popup-hit"]
        require(len(hits) == 1 and hits[0].get("contentType") == "application/json"
                and isinstance(hits[0].get("body"), str) and len(hits[0]["body"]) <= 8192,
                "one inline popup-hit observation is required")
        hit = json.loads(base64.b64decode(hits[0]["body"], validate=True))
        require(isinstance(hit, dict), "invalid pointer observation")
        viewport = hit.get("viewport")
        require(isinstance(viewport, dict) and set(viewport) == {"width", "height"}
                and all(type(v) is int for v in viewport.values()), "invalid viewport")
        size = (viewport["width"], viewport["height"])
        require(size in VIEWPORTS and size not in seen, "wrong or duplicate viewport")
        require(spec.get("title") == "existing list with form at " + str(size[0]), "viewport/title mismatch")
        seen.add(size)
        for field in ("x", "y", "scrollBottom", "dialogBottom"):
            require(type(hit.get(field)) in (int, float) and math.isfinite(hit[field]), "invalid geometry")
        require(0 < hit["x"] < size[0] and 0 < hit["y"] < size[1]
                and 0 < hit["scrollBottom"] < hit["dialogBottom"] < size[1], "offscreen pointer or boundary")
        require(hit.get("theme") == "#2563eb", "fixture theme missing")
        if negative:
            require(hit.get("receivesPointer") is False and hit.get("selected") == "请选择"
                    and hit.get("hit") == "report-dialog", "expected blocked ordinary click was not observed")
        else:
            require(hit.get("receivesPointer") is True and hit.get("selected") == "归档"
                    and hit.get("hit") == "BUTTON", "corrected option click did not succeed")
        host, overflow, modal = {
            "clip": ("dialog-scroll", "auto", True),
            "mask": ("MAIN", "visible", False),
            "fixed": ("dialog-portal", "visible", True),
        }[case]
        require(hit.get("host") == host and hit.get("parentOverflow") == overflow
                and hit.get("modal") is modal, "wrong Portal/scroll/modal boundary")
        if case == "clip":
            require(hit["y"] > hit["scrollBottom"], "pointer is not beyond the clipping boundary")
        observed.append(hit)
    require(seen == VIEWPORTS, "both desktop and narrow viewport observations are required")
    return {"status": "PASS", "case": case, "browser_exit_code": exit_code,
            "scope": "isolated browser fixture, not authenticated-host acceptance", "observations": observed,
            "traces_checked": len(trace_paths) if require_traces else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=("clip", "mask", "fixed", "full"), required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--exit-code", type=int, required=True)
    parser.add_argument("--require-traces", action="store_true",
                        help="Require two readable, distinct archived trace.zip files for the viewport cases")
    args = parser.parse_args()
    try:
        result = check(json.loads(args.report.read_text(encoding="utf-8")), args.case, args.exit_code,
                       args.report, args.require_traces)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, TypeError, KeyError, binascii.Error, zipfile.BadZipFile, RuntimeError) as error:
        print("FAIL browser evidence: " + str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
