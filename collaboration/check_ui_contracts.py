#!/usr/bin/env python3
"""Bind registered pages to test evidence; derive a read-only before-change card."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True
import project_context

REGISTRY = "schema/ui/pages.json"
LIST_POLICY = "schema/ui/list-page.json"
LIST_SKILL = ".agents/skills/frontend-list-contract/SKILL.md"
LIST_CHECKS = {"layout", "tail-columns", "search-behavior", "pagination-behavior"}
MAX_CARD_BYTES = 32 * 1024
FACTS = ("theme", "components", "formContainer", "portal", "themeInheritance",
         "scrollClip", "stacking")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def text(value):
    return isinstance(value, str) and bool(value.strip())


def text_list(value):
    return isinstance(value, list) and bool(value) and all(text(item) for item in value)


def checks_for(page):
    if page.get("contract", "list") == "list":
        extra = page.get("acceptanceChecks", [])
        require(extra == [] or text_list(extra), "invalid additional list checks")
        return LIST_CHECKS.union(extra)
    require(page["contract"] == "page" and text_list(page.get("acceptanceChecks")),
            "non-list page needs project acceptanceChecks")
    return set(page["acceptanceChecks"])


def inspect(root):
    policy = load(root / LIST_POLICY)
    require(policy["tailColumns"] == ["createdBy", "updatedAt", "actions"] and
            policy["search"] == "above-table" and policy["pagination"] == "below-table",
            "list contract changed; requires approval")
    entries = load(root / REGISTRY)["pages"]
    require(isinstance(entries, list) and entries, "No registered pages: acceptance is not established")
    files = {REGISTRY, LIST_POLICY, LIST_SKILL}
    pages = {}
    for page in entries:
        require(isinstance(page, dict) and text(page.get("id")) and page["id"] not in pages, "invalid/duplicate page")
        require(text(page.get("route")) and text_list(page.get("sources")) and text_list(page.get("tests")),
                "missing route/source/tests")
        checks_for(page)
        if page.get("contract", "list") == "list":
            require(all(text(page.get("fieldMapping", {}).get(k)) for k in ("createdBy", "updatedAt")),
                    "audit mapping missing")
        pages[page["id"]] = page
        files.update(page["sources"] + page["tests"])
    hashes = {}
    for name in sorted(files):
        path = (root / name).resolve()
        require(path.is_relative_to(root) and path.is_file(), "missing or escaping file: " + name)
        hashes[name] = digest(path)
    return hashes, pages


def binding(root, report_path):
    hashes, pages = inspect(root)
    report = load(report_path)
    require(type(report["exitCode"]) is int and report["exitCode"] == 0 and
            type(report["testsPassed"]) is int and report["testsPassed"] > 0 and
            type(report["testsSkipped"]) is int and report["testsSkipped"] == 0,
            "expected passing browser run without skips")
    require(report.get("status", "passed") == "passed" and report.get("testsFailed", 0) == 0
            and report.get("testsTotal", report["testsPassed"]) == report["testsPassed"],
            "inconsistent browser run status/counts")
    if "tests" in report:
        rows = report["tests"]
        require(isinstance(rows, list) and len(rows) == report["testsPassed"] and
                all(isinstance(row, dict) and row.get("status") == "passed" for row in rows),
                "inconsistent individual test results")
    require(report["browser"] and report["viewport"] and report["command"], "missing browser run metadata")
    require(isinstance(report["pageIds"], list) and set(report["pageIds"]) == set(pages),
            "report must cover every registered page")
    required = set().union(*(checks_for(page) for page in pages.values()))
    require(text_list(report.get("checks")) and set(report["checks"]) >= required, "missing contract checks")

    # A runner can bind what it actually tested. A fresh snapshot cannot repair an
    # old run's claim about the route/source/tests. Legacy list reports are still
    # readable by snapshot/verify, but cannot establish a before-change baseline.
    if any("acceptanceChecks" in page for page in pages.values()):
        require("pageBindings" in report, "page-specific checks require per-page observations")
    if "pageBindings" in report:
        observed = report["pageBindings"]
        require(isinstance(observed, dict) and set(observed) == set(pages), "report page bindings mismatch")
        for key, page in pages.items():
            actual = observed[key]
            expected = {name: hashes[name] for name in page["sources"] + page["tests"]}
            require(isinstance(actual, dict) and actual.get("route") == page["route"],
                    "reported route mismatch: " + key)
            require(actual.get("files") == expected, "reported source/test hashes mismatch: " + key)
            require(text_list(actual.get("checks")) and set(actual["checks"]) >= checks_for(page),
                    "missing checks on route: " + key)
    return {"files": hashes, "reportSha256": digest(report_path)}, pages, report


def grounded_fact(item, anchored, observed_paths, root):
    require(isinstance(item, dict) and text(item.get("value")), "missing observation")
    if "status" in item:
        require(item["status"] in ("observed", "verified"), "observation is not verified")
    placeholders = {"unknown", "unverified", "not_run", "blocked", "todo", "tbd", "?", "n/a", "未知", "待确认", "未核实"}
    require(item["value"].strip().casefold() not in placeholders, "unverified observation")
    refs = item.get("refs")
    require(isinstance(refs, list) and refs, "missing source citation")
    for citation in refs:
        require(isinstance(citation, dict) and text(citation.get("path")) and text(citation.get("quote")),
                "citation needs path and quote")
        path, quote = citation["path"], citation["quote"]
        require(path in anchored, "source absent from Context Pack: " + path)
        source = project_context.safe_path(root, path)
        require(quote in source.read_text(encoding="utf-8"), "source quote not found: " + path)
    require(any(c["path"] in observed_paths for c in refs),
            "cite a browser-bound page source/test or the before-change browser report")
    return {"value": item["value"], "refs": [{"path": c["path"], "quote": c["quote"]} for c in refs]}


def preflight(root, page_id, task_ref, pack_ref, facts_ref, report_ref, evidence_ref):
    """Return a stable derived card (including partial findings) without writing any project file."""
    root = Path(root).resolve()
    card = {"schema": "existing-page-context/v1", "status": "BLOCKED", "pageId": page_id,
            "taskRef": task_ref, "inputs": {}, "facts": {}, "missing": []}
    field = "contextPack"
    try:
        for key, field, name in (("pack", "contextPack", pack_ref), ("facts", "facts", facts_ref),
                                 ("report", "beforeEvidence", report_ref), ("evidence", "beforeEvidence", evidence_ref)):
            path = project_context.safe_path(root, name)
            card["inputs"][key] = {"path": name, "sha256": digest(path)}
        field = "contextPack"
        pack = load(root / pack_ref)
        result = project_context.validate(root, pack)
        require(result["current"], "stale Context Pack: " + ", ".join(result["changed_refs"]))
        require(pack["task_ref"] == task_ref, "Context Pack task mismatch")
        card["goalRef"] = pack["goal_ref"]
        anchored = {entry["ref"] for rows in pack["sources"].values() for entry in rows}
        require({facts_ref, REGISTRY} <= anchored, "Context Pack must include page facts and page registry")
        field = "beforeEvidence"
        current, pages, report = binding(root, root / report_ref)
        require(load(root / evidence_ref) == current, "stale evidence")
        require(report.get("phase") == "before-change" and "pageBindings" in report,
                "before-change browser report with pageBindings required")
        field = "page"
        facts = load(root / facts_ref)
        page = pages.get(page_id)
        require(isinstance(facts, dict) and page and facts.get("pageId") == page_id and
                facts.get("route") == page["route"], "facts/registry page or route mismatch")
        card["route"] = page["route"]
        field = "referencePage"
        ref_id = facts.get("referencePageId")
        ref = pages.get(ref_id)
        require(ref and ref_id != page_id and ref["route"] != page["route"],
                "distinct registered, browser-tested reference route required")
        layout = page.get("layout")
        require(text(layout) and layout == ref.get("layout") and layout in page["sources"] and
                layout in ref["sources"], "shared registered layout source required")
        selection = facts.get("referenceAcceptance")
        requirements = {entry["ref"] for entry in pack["sources"]["requirements"]}
        excluded = {facts_ref, REGISTRY, pack_ref, evidence_ref, report_ref, *pack["dependencies"]}
        require(isinstance(selection, dict) and text(selection.get("path")) and
                selection["path"] in requirements - excluded and text(selection.get("quote")),
                "cite the existing project record selecting the accepted reference")
        quote = selection["quote"]
        require(ref["route"] in quote and
                quote in project_context.safe_path(root, selection["path"]).read_text(encoding="utf-8"),
                "reference selection does not cite this route in the current project record")
        card["referencePage"] = {"id": ref_id, "route": ref["route"], "layout": layout,
                                 "selection": {"path": selection["path"], "quote": quote},
                                 "reportRef": report_ref, "passingChecks": sorted(checks_for(ref))}
        field = "sources"
        paths = set(page["sources"] + page["tests"] + ref["sources"] + ref["tests"])
        require(paths <= anchored, "Context Pack missing: " + ", ".join(sorted(paths - anchored)))
        # A facts sheet cannot authenticate its own assertions, even when hashed by
        # the Pack. Each fact needs an independently bound source or observation.
        anchored = anchored - {facts_ref, REGISTRY, pack_ref, evidence_ref, *pack["dependencies"]}
        observed_paths = paths | {report_ref}
        anchored.add(report_ref)  # independently bound by the verified UI snapshot
        card["sources"] = {name: current["files"][name] for name in sorted(paths)}
        field = "facts"
        observations = facts.get("facts")
        require(isinstance(observations, dict), "missing facts object")
        for field in FACTS:
            try:
                item = observations.get(field)
                if field == "components":
                    require(isinstance(item, list) and item, "missing reusable component/source list")
                    card["facts"][field] = [grounded_fact(component, anchored, observed_paths, root) for component in item]
                else:
                    card["facts"][field] = grounded_fact(item, anchored, observed_paths, root)
            except (KeyError, OSError, ValueError, TypeError) as exc:
                card["missing"].append({"field": field, "reason": str(exc)})
    except (KeyError, OSError, ValueError, TypeError, AttributeError) as exc:
        card["missing"].append({"field": field, "reason": str(exc)})
    if len(json.dumps(card, ensure_ascii=False).encode("utf-8")) > MAX_CARD_BYTES:
        card.pop("sources", None)
        card.pop("referencePage", None)
        card["facts"] = {}
        card["missing"] = [{"field": "size", "reason": "summarize observations and quotations to fit a 32 KiB card"}]
    if not card["missing"]:
        card["status"] = "PASS"
    return card


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["snapshot", "verify", "preflight"])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--report", required=True)
    parser.add_argument("--evidence", required=True)
    parser.add_argument("--page", help="registered target page id (preflight)")
    parser.add_argument("--task", help="current project task path (preflight)")
    parser.add_argument("--pack", help="current Project Context Pack path (preflight)")
    parser.add_argument("--facts", help="project's task-specific page facts path (preflight)")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if args.mode == "preflight":
        if not all((args.page, args.task, args.pack, args.facts)):
            parser.error("preflight needs --page, --task, --pack and --facts")
        card = preflight(root, args.page, args.task, args.pack, args.facts, args.report, args.evidence)
        print(json.dumps(card, ensure_ascii=False, indent=2))
        return 0 if card["status"] == "PASS" else 1
    try:
        # Relative CLI paths use the selected project root in every mode. Existing
        # snapshot/verify callers can still pass absolute CI artifact locations.
        current, _, _ = binding(root, root / args.report)
        evidence = root / args.evidence
        if args.mode == "snapshot":
            evidence.parent.mkdir(parents=True, exist_ok=True)
            evidence.write_text(json.dumps(current, indent=2) + "\n")
        else:
            require(load(evidence) == current, "stale evidence")
        print("UI evidence binding passed; browser execution must be verified by CI")
        return 0
    except (KeyError, OSError, ValueError, TypeError, AttributeError) as exc:
        parser.exit(1, str(exc) + "\n")


if __name__ == "__main__":
    sys.exit(main())
