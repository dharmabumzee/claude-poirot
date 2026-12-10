<p align="center"><img src="./poirot.svg" alt="Poirot" width="180"></p>

<h1 align="center">Poirot</h1>

<p align="center">A Claude Code skill that turns bug investigation into a disciplined method instead of a guess.</p>

## The problem it solves

Claude Code (and any capable model) is already good at *reasoning* about code. What it lacks under pressure is patience. Its default debugging failure mode is impatience: pattern-match a symptom to a familiar cause, edit the file, declare victory — without ever reproducing the bug or proving that change was responsible. You end up with a "fix" for a bug that was never confirmed, in a working tree where probe edits and fix edits are tangled together.

Poirot is a behavioral leash against that. It doesn't make the model smarter; it stops it from skipping the steps that make an investigation trustworthy.

## What it enforces

- **Reproduce before theorizing.** No hypothesis until there's a deterministic failing case.
- **Probes kept apart from the fix.** Instrumentation is allowed during investigation but is tracked and removed, so the final diff holds only the fix and its test.
- **Differential diagnosis with active disconfirmation.** List ranked candidate causes, then try to *disprove* the top one rather than collect evidence that flatters it.
- **Git forensics.** `git blame`, `git log -S/-G`, and `git bisect` — the history tools that usually find a regression faster than reading code, and that the model habitually skips.
- **Proximate vs. root cause.** Fix the root, with the reproduction as the test that proves it, and recommend one fix rather than a menu.
- **Stop when it cannot be reproduced.** Report what was tried and what is needed, instead of editing suspicious-looking code.
- **Scaled to the bug.** A typo gets a fix, not an investigation.

## When to use it

Use it for a **specific reported symptom or regression** — "X is broken," "this worked last week," "Y returns the wrong value," "intermittent failure in Z." It's deliberately *not* for open-ended "find any bugs" sweeps; those produce noise, and tests/types/linters serve them better.

## Install

Global (available in every project):

```bash
git clone https://github.com/dharmabumzee/claude-poirot ~/.claude/skills/poirot
```

Or per-project — copy `SKILL.md` into `.claude/skills/poirot/SKILL.md` in your repo.

Then describe the bug. Claude Code triggers the skill for regressions, intermittent failures and bugs with no obvious cause, or when you ask for `/poirot`. For a bug whose cause is evident from the error (a typo, a clear stack trace) it stays out of the way.

## Does it still earn its place?

Measured on Claude Fable 5.2 in December 2026, against the same model with no skill: same fixes, better evidence, about twice the time.

- **Same fixes.** The bare model found the same root causes. This is not a bug-finding skill.
- **Better evidence.** With the skill, the reply carries a bisect to the breaking commit and a command that reproduces the failure on demand, and the regression test fails deterministically. Without it, the flaky-test fix shipped a regression test that was itself seed-dependent.
- **About twice the time** on hard bugs. That is the price of a diagnosis a reviewer can trust without redoing it.

The sample is small and the fixtures are synthetic, so the direction is credible and the numbers are not. The cases are in `evals/`; `eval-support/` builds the fixture repos and holds the hidden checks.

## License

MIT — see [LICENSE](./LICENSE).