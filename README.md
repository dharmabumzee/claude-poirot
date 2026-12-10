<p align="center"><img src="./poirot.svg" alt="Poirot" width="180"></p>

<h1 align="center">Poirot</h1>

<p align="center">A Claude Code skill that makes the agent prove its bug diagnosis.</p>

## Before and after

One bug report, answered by Claude Fable 5.2 on 10 December 2026, once without the skill and once with it. The replies are verbatim.

**The prompt**

> Nordwind's invoice tax is a cent off since we upgraded to 1.5.0. INV-2041 now shows tax 109.47, finance says it should be 109.48, and it was right on 1.4.0. Pretty sure it's Mirko's rounding change in totals.py. Can you fix it?

**Without the skill**

> INV-2041 now shows tax 109.48 again (gross 1619.48), but the cause was not Mirko's rounding change — it was the settings loader in `invoicer/config.py`, so I left `totals.py` alone.
>
> - **Cause:** the 1.5.0 env-override change (e1bcdbc, "config: allow INVOICER_* env overrides") started converting the tax rate through a float. Nordwind's 0.0725 became 0.07249999…, so the tax of exactly 109.475 fell just below the half cent and rounded down.
> - **Why not the rounding change:** 109.475 rounds to 109.48 under both the old half-even and the new half-up rule, so FIN-212 cannot move this invoice.
> - **Fix:** `config.py` now reads the rate as an exact decimal, from both the settings file and `INVOICER_*` overrides. I added two tests in `tests/test_config.py` for the 0.0725 rate; all 7 tests pass.
>
> The change is uncommitted in the working tree. Any other customer whose rate isn't exactly representable as a float could have been a cent off on half-cent amounts under 1.5.0; the 0.25 rates for Acme and default were not affected.

**With the skill**

> INV-2041 now shows tax 109.48 again, but the cause was not Mirko's rounding change in `totals.py`. It was the settings loader in `invoicer/config.py`, which started reading the tax rate through a binary float. The fix is in the working tree on `main`, uncommitted.
>
> **Reproduction:** on v1.5.0, `python -m invoicer.cli invoices/INV-2041.json --settings settings/nordwind.json` printed tax 109.47; on v1.4.0 it printed 109.48.
>
> **Which commit broke it:** `git bisect` between v1.4.0 and v1.5.0 lands on `e1bcdbc` "config: allow INVOICER_* env overrides for settings" (Ana, 30 Nov). Mirko's rounding commit `74f89f5` and the commit after it both still give 109.48.
>
> **Cause:**
> - `e1bcdbc` replaced `json.load(f, parse_float=Decimal)` with a plain `json.load` plus `Decimal(float(value))`, so one code path could handle both file values and env strings.
> - Nordwind's rate of 0.0725 has no exact binary representation, so it became 0.072499999999999995.
> - INV-2041's net is 1510.00, and 1510.00 × 0.0725 is exactly 109.475, a half-cent tie. With the float rate it is 109.47499999…, which rounds down to 109.47 under any rounding mode.
> - Mirko's half-up rounding is correct and is what turns the exact 109.475 into 109.48, so I left `totals.py` alone.
>
> **Fix:** in `invoicer/config.py`, the settings file is parsed with `parse_float=Decimal` again and `_number` uses `Decimal(str(value))`. Env overrides still work and are now exact too.
>
> **Tests:** I added three regression tests to `tests/test_config.py`: the Nordwind rate loads as exactly 0.0725, an env override of 0.0725 is exact, and INV-2041 gives tax 109.48 and gross 1619.48. They fail without the fix; the full suite of 8 passes with it.
>
> **Who else was affected:** any invoice issued on 1.5.0 whose exact tax lands on a half cent, with a rate that is not exact in binary, may be a cent low. The 0.25 rate used by acme and default is exact in binary and was not affected. I have not checked which already-issued Nordwind invoices would need correcting.

Both fix the same root cause; the second shows the bisect result and the output at a good and a bad version.

## The problem it solves

Current models usually find the bug. What they leave out is the proof. A typical reply names a cause and a fix, and you either trust it or repeat the investigation yourself.

In the benchmark below, the bare model fixed every bug correctly. It also never ran a bisect, never gave a command that reproduces the failure, and once shipped a regression test that was itself flaky.

Poirot does not make the model smarter. It makes the model show its work, so a reviewer can accept the diagnosis without redoing it.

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

Measured on Claude Fable 5.2 in December 2026, against the same model with no skill: same fixes, better evidence, one and a half to two times the time.

- **Same fixes.** The bare model found the same root causes. This is not a bug-finding skill.
- **Better evidence.** With the skill, the reply carries a bisect to the breaking commit and a command that reproduces the failure on demand, and the regression test fails deterministically. Without it, the flaky-test fix shipped a regression test that was itself seed-dependent.
- **One and a half to two times the time** on hard bugs. That is the price of a diagnosis a reviewer can trust without redoing it.

The sample is small and the fixtures are synthetic, so the direction is credible and the numbers are not. The cases are in `evals/`; `eval-support/` builds the fixture repos and holds the hidden checks.

[evals/COMPARISON.md](evals/COMPARISON.md) compares poirot with two other debugging skills: every configuration fixed every bug, poirot and one of the others met every evidence assertion, and with skill discovery on, the current description loaded poirot in 9 of 9 runs on bug reports it is written for and in 0 of 15 runs on prompts it should stay out of, measured with poirot as the only installed skill.

The bare models Opus 5.5, Sonnet 5.5 and Haiku 5.5 also fixed the test bugs without the skill, with one exception that was a decision about scope and not a missed diagnosis; details are in [evals/COMPARISON.md](evals/COMPARISON.md). Limits: all fixtures are small synthetic repos, and only Claude Code was tested.

## Run the benchmark yourself

Prerequisites: `python3` (3.9 or later, standard library only), `git`, and the `claude` CLI on your `PATH`, logged in.

```bash
python3 eval-support/run_evals.py
```

This rebuilds the four fixture repos, runs each case once without the skill and once with it, runs the hidden checks against what each run left behind, and prints a summary table. Runs are real, billed model calls made with `claude -p`.

The with-skill run is forced to use the skill: its prompt tells the model to read `SKILL.md` and follow it, and normal skill discovery is switched off in both runs (`--disable-slash-commands`), so the benchmark measures what the skill does once loaded, not whether it triggers.

- `--runs N` sets the runs per configuration (default 1).
- `--case NAME` limits the run to one case, for example `--case trivial-typo`.
- `--grade` adds the blind grader, which scores each reply against the assertions in `evals/<case>/graders/`. It is off by default because it costs extra tokens.
- `--model ID` picks the model; the default is whatever your CLI uses.

A default run is eight model calls, one after another. Measured once, on Claude Fable 5.2 on 10 December 2026: 3 minutes 22 seconds, about 1.0 million tokens (mostly cached context re-read on each tool call) and $2.12 at API prices. Those figures come from one run, so expect yours to differ. Your global CLAUDE.md loads in both runs, so your numbers will differ from ours. `--grade` adds one call per case; on `regression-wrong-hunch` it used about 27k tokens.

Results go to `eval-results/<timestamp>/`, which is git-ignored: `results.json` for the whole run, plus the reply, the diff and the check results for each run. The fixture repos themselves are built and worked on in a temp directory, so the model never sees this repo or the hidden checks.

### Re-running on a new model

```bash
python3 eval-support/run_evals.py --model MODEL_ID
```

`--model` takes any model ID your `claude` CLI accepts, for example `--model claude-sonnet-5-5`. Without it the run uses the CLI's default model.

## License

MIT — see [LICENSE](./LICENSE).