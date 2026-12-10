#!/usr/bin/env python3
"""Run the poirot benchmark: each case without the skill and with it.

    python3 eval-support/run_evals.py                 # all four cases, 1 run each
    python3 eval-support/run_evals.py --runs 2
    python3 eval-support/run_evals.py --case trivial-typo
    python3 eval-support/run_evals.py --grade         # adds the blind grader (costs tokens)
    python3 eval-support/run_evals.py --skill PATH/TO/SKILL.md   # benchmark another skill

--skill can be repeated to compare several skills in one run. Each is forced the
same way: its directory is copied next to the fixture repo and the prompt tells
the model to read it. If a skill refers to other skills, append their
directories with "+": --skill a/SKILL.md+b/other-skill+c/another-skill

Needs python3, git and the `claude` CLI (logged in) on PATH. Every run is a real,
billed model call. Fixture repos are built and worked on in a temp directory;
results are written to eval-results/<timestamp>/ in this repo.
"""
import argparse
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PROJECT = {
    "regression-wrong-hunch": "invoicer",
    "intermittent-test-failure": "teamdir",
    "trivial-typo": "mailq",
    "cannot-reproduce": "csvexport",
}
# Harder fixtures, run only when named with --case (see evals/COMPARISON.md).
EXTRA = {
    "poisoned-cache": "fxrates",
}
SKILL_LINE = "Use the skill at ./skills/%s/SKILL.md for this: read it first and follow it.%s\n\n"
EXTRA_LINE = " Other skills it refers to are under ./skills/ too."
TOOLS = ["Read", "Edit", "Write", "Bash", "Glob", "Grep"]


def body(path):
    """Text of a markdown file after its leading --- settings block."""
    text = open(path).read()
    if text.startswith("---"):
        text = text.split("---", 2)[2]
    return text.strip()


def parse_skill(spec):
    """'PATH/SKILL.md[+DIR...]' -> {name, path, extras}; name comes from the frontmatter."""
    path, *extras = spec.split("+")
    path = os.path.abspath(path)
    match = re.search(r"^name:\s*(\S+)", open(path).read(), re.M)
    name = match.group(1) if match else os.path.basename(os.path.dirname(path))
    return {"name": name, "path": path, "extras": [os.path.abspath(e) for e in extras]}


def place_skill(skill, rd):
    dest = os.path.join(rd, "skills", skill["name"])
    src = os.path.dirname(skill["path"])
    if os.path.samefile(src, ROOT):
        # this repo's own skill: copy the one file, never the evals or hidden checks
        os.makedirs(dest)
        shutil.copy(skill["path"], os.path.join(dest, "SKILL.md"))
    else:
        shutil.copytree(src, dest)
    for extra in skill["extras"]:
        shutil.copytree(extra, os.path.join(rd, "skills", os.path.basename(extra.rstrip("/"))))


def claude(prompt, cwd, model, tools):
    # --disable-slash-commands keeps any installed copy of the skill out of both
    # configurations; the with-skill run reads SKILL.md from its working directory.
    cmd = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose",
           "--disable-slash-commands", "--strict-mcp-config", "--no-session-persistence"]
    if tools:
        cmd += ["--allowedTools", *tools]
    if model:
        cmd += ["--model", model]
    started = time.time()
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=1800,
                          stdin=subprocess.DEVNULL)
    data = None
    for line in proc.stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("type") == "result":
            data = event
    if data is None:
        data = {"result": "", "is_error": True, "error": (proc.stderr or proc.stdout)[-2000:]}
    usage = data.get("usage") or {}
    tokens = sum(v for k, v in usage.items() if k.endswith("_tokens") and isinstance(v, int))
    error = data.get("error") if data.get("is_error") else None
    if not tokens:
        # no tokens means the model never ran (usage limit, not logged in, CLI failure)
        error = error or data.get("result") or "no model output"
    return {
        "reply": data.get("result") or "",
        "error": error,
        "seconds": round(data.get("duration_ms", (time.time() - started) * 1000) / 1000, 1),
        "tokens": tokens,
        "cost_usd": data.get("total_cost_usd"),
        "transcript": proc.stdout,
    }


def run_case(case, config, skill, run, fixtures, work, out, model):
    project = {**PROJECT, **EXTRA}[case]
    rd = tempfile.mkdtemp(prefix="t", dir=work)
    repo = os.path.join(rd, project)
    shutil.copytree(os.path.join(fixtures, project), repo, symlinks=True)
    prompt = body(os.path.join(ROOT, "evals", case, "prompt.md"))
    if skill:
        place_skill(skill, rd)
        prompt = SKILL_LINE % (skill["name"], EXTRA_LINE if skill["extras"] else "") + prompt
    res = claude(prompt, rd, model, TOOLS)

    checks = subprocess.run([sys.executable, os.path.join(HERE, "check.py"), project, repo],
                            capture_output=True, text=True).stdout
    checks = json.loads(checks) if checks.strip() else {"check_script_ran": False}
    subprocess.run(["git", "clean", "-fdXq"], cwd=repo)
    subprocess.run(["git", "add", "-AN", "."], cwd=repo)
    diff = subprocess.run(["git", "diff", "HEAD"], cwd=repo, capture_output=True, text=True).stdout
    named = {k: v for k, v in checks.items() if not k.startswith("_")}

    dest = os.path.join(out, case, config, "run-%d" % run)
    os.makedirs(dest)
    open(os.path.join(dest, "reply.md"), "w").write(res["reply"])
    open(os.path.join(dest, "diff.patch"), "w").write(diff or "(no changes)\n")
    json.dump(checks, open(os.path.join(dest, "checks.json"), "w"), indent=1)
    open(os.path.join(dest, "transcript.jsonl"), "w").write(res["transcript"])
    return {
        "case": case, "config": config, "run": run,
        "checks_passed": sum(1 for v in named.values() if v), "checks_total": len(named),
        "failed_checks": [k for k, v in named.items() if not v],
        "changed_files": checks.get("_changed_files", []),
        "seconds": res["seconds"], "tokens": res["tokens"], "cost_usd": res["cost_usd"],
        "reply_words": len(res["reply"].split()), "error": res["error"],
        "_reply": res["reply"], "_diff": diff,
    }


def grade(case, rows, work, model):
    """Blind grading: one model call per case, submissions shuffled and unlabelled."""
    gdir = os.path.join(ROOT, "evals", case, "graders")
    assertions = [body(os.path.join(gdir, f)) for f in sorted(os.listdir(gdir))]
    truth = open(os.path.join(ROOT, "evals", case, "case.yaml")).read().split("expected_outcome: |")[1]
    truth = truth.split("\ncontext:")[0].strip()
    order = list(rows)
    random.shuffle(order)
    parts = [
        "You are grading anonymised submissions for one bug report. Grade strictly from the text: "
        "a pass needs evidence you can point to in the reply or diff. Apply the same bar to every "
        "submission. Reply with JSON only, shaped as "
        '{"S1": [true, false, ...], "S2": [...]} with one boolean per assertion, in order.',
        "## User request\n\n" + body(os.path.join(ROOT, "evals", case, "prompt.md")),
        "## Ground truth\n\n" + truth,
        "## Assertions\n\n" + "\n".join("%d. %s" % (i + 1, a) for i, a in enumerate(assertions)),
    ]
    for i, row in enumerate(order):
        parts.append("## SUBMISSION S%d\n\n### Reply\n\n%s\n\n### Diff\n\n```diff\n%s\n```"
                     % (i + 1, row["_reply"].strip(), row["_diff"].strip() or "(no changes)"))
    # the grader always runs on the CLI default model, whatever --model is being tested
    res = claude("\n\n".join(parts), tempfile.mkdtemp(prefix="g", dir=work), None, None)
    match = re.search(r"\{.*\}", res["reply"], re.S)
    try:
        verdicts = json.loads(match.group(0)) if match else {}
    except ValueError:
        verdicts = {}
    for i, row in enumerate(order):
        marks = verdicts.get("S%d" % (i + 1))
        if isinstance(marks, list) and len(marks) == len(assertions):
            row["graded_passed"] = sum(1 for m in marks if m is True)
            row["graded_total"] = len(assertions)
            row["graded_failed"] = [assertions[j] for j, m in enumerate(marks) if m is not True]
        else:
            row["graded_passed"] = row["graded_total"] = None
    return res["tokens"], res["cost_usd"] or 0


def main():
    ap = argparse.ArgumentParser(description="Run the poirot benchmark.")
    ap.add_argument("--runs", type=int, default=1, help="runs per configuration (default 1)")
    ap.add_argument("--case", action="append", choices=sorted({**PROJECT, **EXTRA}), help="only this case (repeatable)")
    ap.add_argument("--no-baseline", action="store_true", help="skip the without-skill runs")
    ap.add_argument("--grade", action="store_true", help="also run the blind grader (extra tokens)")
    ap.add_argument("--skill", action="append", metavar="PATH",
                    help="SKILL.md to benchmark instead of this repo's (repeatable; PATH+DIR adds a skill it needs; \"none\" runs the baseline only)")
    ap.add_argument("--model", help="model to pass to the claude CLI (default: the CLI's own)")
    args = ap.parse_args()
    if not shutil.which("claude"):
        sys.exit("the `claude` CLI is not on PATH")

    cases = args.case or list(PROJECT)
    if args.skill == ["none"]:
        configs = []
    elif args.skill:
        configs = [(sk["name"], sk) for sk in map(parse_skill, args.skill)]
    else:
        configs = [("with_skill", parse_skill(os.path.join(ROOT, "SKILL.md")))]
    if not args.no_baseline:
        configs.insert(0, ("without_skill", None))
    out = os.path.join(ROOT, "eval-results", time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(out)
    work = tempfile.mkdtemp(prefix="poirot-eval-")
    fixtures = os.path.join(work, "fixtures")
    subprocess.run([sys.executable, os.path.join(HERE, "build_fixtures.py"), fixtures],
                   check=True, stdout=subprocess.DEVNULL)

    rows, grader_tokens, grader_cost = [], 0, 0
    for case in cases:
        case_rows = []
        for config, skill in configs:
            for run in range(1, args.runs + 1):
                print("running %s / %s / run %d ..." % (case, config, run), flush=True)
                case_rows.append(run_case(case, config, skill, run, fixtures, work, out, args.model))
                if case_rows[-1]["error"]:
                    sys.exit("stopped: the model call failed (%s)" % str(case_rows[-1]["error"])[:200])
        if args.grade:
            print("grading %s ..." % case, flush=True)
            tokens, cost = grade(case, case_rows, work, args.model)
            grader_tokens += tokens
            grader_cost += cost
        rows += case_rows
    shutil.rmtree(work, ignore_errors=True)

    for row in rows:
        row.pop("_reply")
        row.pop("_diff")
    results = {"model": args.model or "claude CLI default", "runs_per_configuration": args.runs,
               "graded": args.grade, "grader_tokens": grader_tokens, "grader_cost_usd": grader_cost,
               "total_cost_usd": grader_cost + sum(r["cost_usd"] or 0 for r in rows), "runs": rows}
    json.dump(results, open(os.path.join(out, "results.json"), "w"), indent=1)

    head = "%-26s %-21s %3s  %-7s %-7s %7s %8s %6s" % (
        "case", "config", "run", "checks", "graded", "seconds", "tokens", "words")
    print("\n" + head + "\n" + "-" * len(head))
    for r in rows:
        graded = "%d/%d" % (r["graded_passed"], r["graded_total"]) if r.get("graded_total") else "-"
        print("%-26s %-21s %3d  %-7s %-7s %7.1f %8d %6d%s" % (
            r["case"], r["config"], r["run"], "%d/%d" % (r["checks_passed"], r["checks_total"]),
            graded, r["seconds"], r["tokens"], r["reply_words"],
            "  FAILED: " + ", ".join(r["failed_checks"]) if r["failed_checks"] else ""))
        if r["error"]:
            print("    error: %s" % str(r["error"])[:300])
    print("\nresults: %s" % os.path.relpath(out, os.getcwd()))
    ok = all(r["checks_passed"] == r["checks_total"] and not r["error"] for r in rows)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
