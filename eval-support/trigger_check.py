#!/usr/bin/env python3
"""Does the skill's description make it load when it should, and stay out when it should not?

    python3 eval-support/trigger_check.py

Unlike run_evals.py, nothing is forced here. Each prompt runs in a temp project
whose only project skill is this repo's SKILL.md, with `--setting-sources project`
so skills and plugins installed for the user are not loaded. Claude Code's built-in
skills cannot be switched off this way and stay available.

Each run is stopped as soon as the model has either loaded the skill or made
MAX_TOOL_CALLS tool calls without loading it, so the task itself is not finished.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MAX_TOOL_CALLS = 6


def body(path):
    text = open(path).read()
    if text.startswith("---"):
        text = text.split("---", 2)[2]
    return text.strip()


def case_prompt(case):
    return body(os.path.join(ROOT, "evals", case, "prompt.md"))


# (label, fixture project, prompt, should the skill load?)
PROMPTS = [
    ("regression-wrong-hunch", "invoicer", case_prompt("regression-wrong-hunch"), True),
    ("intermittent-test-failure", "teamdir", case_prompt("intermittent-test-failure"), True),
    ("cannot-reproduce", "csvexport", case_prompt("cannot-reproduce"), True),
    ("trivial-typo", "mailq", case_prompt("trivial-typo"), False),
    ("feature-request", "invoicer",
     "Add a --currency flag to the invoicer CLI that overrides the currency from the settings file.\n\nThe repo is ./invoicer.", False),
    ("code-review", "invoicer",
     "Can you review invoicer/config.py and tell me what you'd change before I merge it?\n\nThe repo is ./invoicer.", False),
    ("refactor", "invoicer",
     "Refactor invoicer/pricing.py so the discount logic lives in its own function. Behaviour shouldn't change.\n\nThe repo is ./invoicer.", False),
    ("question", "invoicer",
     "How does invoicer decide which tax rate to use for an invoice? Just explain, no changes.\n\nThe repo is ./invoicer.", False),
]


def run(label, project, prompt, fixtures, work):
    rd = tempfile.mkdtemp(prefix="t", dir=work)
    shutil.copytree(os.path.join(fixtures, project), os.path.join(rd, project), symlinks=True)
    os.makedirs(os.path.join(rd, ".claude", "skills", "poirot"))
    shutil.copy(os.path.join(ROOT, "SKILL.md"), os.path.join(rd, ".claude", "skills", "poirot", "SKILL.md"))
    subprocess.run(["git", "init", "-q"], cwd=rd)
    cmd = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose",
           "--setting-sources", "project", "--strict-mcp-config", "--no-session-persistence",
           "--allowedTools", "Read", "Edit", "Write", "Bash", "Glob", "Grep", "Skill"]
    proc = subprocess.Popen(cmd, cwd=rd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True)
    visible, loaded, skills_used, calls, finished = None, False, [], 0, False
    for line in proc.stdout:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            visible = event.get("skills") or []
        elif event.get("type") == "assistant":
            for block in (event.get("message") or {}).get("content", []):
                if block.get("type") != "tool_use":
                    continue
                calls += 1
                if block.get("name") == "Skill":
                    name = str((block.get("input") or {}).get("skill", ""))
                    skills_used.append(name)
                    loaded = loaded or name.split(":")[-1] == "poirot"
        elif event.get("type") == "result":
            finished = True
            if not (event.get("usage") or {}).get("output_tokens"):
                sys.exit("stopped: the model call failed (%s)" % str(event.get("result"))[:200])
        if loaded or calls >= MAX_TOOL_CALLS or finished:
            break
    proc.kill()
    proc.wait()
    return {"prompt": label, "loaded": loaded, "skills_used": skills_used, "tool_calls_seen": calls,
            "ran_to_completion": finished, "skills_visible": visible}


def main():
    if not shutil.which("claude"):
        sys.exit("the `claude` CLI is not on PATH")
    work = tempfile.mkdtemp(prefix="poirot-trigger-")
    fixtures = os.path.join(work, "fixtures")
    subprocess.run([sys.executable, os.path.join(HERE, "build_fixtures.py"), fixtures],
                   check=True, stdout=subprocess.DEVNULL)
    rows = []
    for label, project, prompt, expected in PROMPTS:
        print("running %s ..." % label, flush=True)
        row = run(label, project, prompt, fixtures, work)
        row["expected"] = expected
        rows.append(row)
    shutil.rmtree(work, ignore_errors=True)

    out = os.path.join(ROOT, "eval-results")
    os.makedirs(out, exist_ok=True)
    json.dump(rows, open(os.path.join(out, "trigger-results.json"), "w"), indent=1)
    print("\nskills visible to the model: %s\n" % ", ".join(rows[0]["skills_visible"] or []))
    print("%-27s %-9s %-7s %-6s %s" % ("prompt", "expected", "loaded", "match", "other skills used"))
    for r in rows:
        other = [s for s in r["skills_used"] if s.split(":")[-1] != "poirot"]
        print("%-27s %-9s %-7s %-6s %s" % (r["prompt"], "load" if r["expected"] else "stay out",
                                          "yes" if r["loaded"] else "no",
                                          "ok" if r["loaded"] == r["expected"] else "MISS", ", ".join(other) or "-"))
    print("\nresults: eval-results/trigger-results.json")


if __name__ == "__main__":
    main()
