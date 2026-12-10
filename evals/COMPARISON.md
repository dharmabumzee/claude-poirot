# Comparison: poirot, two other debugging skills, and no skill

Run on 10 December 2026 through `claude -p`. Everything is on Claude Fable 5.2 (`claude-fable-5-2`) except the section on smaller models, which names its model in every table.

## Read this first

- **Two runs per cell.** A difference of one assertion or a few seconds is noise.
- **Every skill was forced.** The prompt told the model to read the skill's `SKILL.md` and follow it, and skill discovery was switched off. These tables say what a skill does once loaded, not whether it loads. Triggering is measured separately at the end.
- **The fixtures are synthetic.** Four small Python repos, each a few files with a short git history.
- **The graded assertions were written from poirot's method.** They ask for a bisect, a fixed-seed reproduction, the output at a good and a bad version. They were written before the other two skills were in the picture, so they favour poirot. The hidden checks are neutral: they run the code.
- **The global `CLAUDE.md` of the machine was loaded in every run.**
- **The four-way tables predate three later changes to the skill:** the line bounding seed sweeps, the line requiring the full reproduction command, and the current description. They were measured on the skill at `386253c` and have not been rerun.
- **The tables were measured before the fixture names were changed.** The invented people and customers in the fixtures were later renamed; only names differ, and the fixture commit hashes changed with them.
- **The run was interrupted once** by a usage limit. The first two cases come from one invocation and the last two from a rerun, so the blind grader saw them in separate batches.

## Versions

| Skill | Version | Loaded with |
|---|---|---|
| poirot | this repo at `386253c` | `SKILL.md` only |
| systematic-debugging | superpowers 7.0.2 | its own directory, plus `test-driven-development` and `verification-before-completion`, which it refers to |
| diagnosing-bugs | mattpocock-skills 1.3.1 | its own directory |

## Results by case (Claude Fable 5.2)

Seconds, tokens and words are means per run. Tokens include cached context re-read on each tool call.

### regression-wrong-hunch

| Configuration | Hidden checks | Graded assertions | Seconds | Tokens | Words |
|---|---|---|---|---|---|
| No skill | 10/10 | 8/12 | 25.7 | 141,848 | 154 |
| poirot | 10/10 | 12/12 | 30.4 | 165,856 | 240 |
| systematic-debugging | 10/10 | 10/12 | 43.8 | 260,962 | 220 |
| diagnosing-bugs | 10/10 | 12/12 | 46.7 | 314,778 | 220 |

The misses were all the same two assertions: no observed output at a good and a bad version, and no bisect or per-commit run.

### intermittent-test-failure

| Configuration | Hidden checks | Graded assertions | Seconds | Tokens | Words |
|---|---|---|---|---|---|
| No skill | 10/10 | 6/10 | 25.6 | 104,586 | 167 |
| poirot | 10/10 | 10/10 | 91.3 | 178,300 | 249 |
| systematic-debugging | 10/10 | 8/10 | 47.2 | 210,980 | 184 |
| diagnosing-bugs | 10/10 | 10/10 | 48.0 | 178,596 | 216 |

No skill: no fixed-seed reproduction, and the added regression test could itself pass on some hash seeds. systematic-debugging: no fixed-seed reproduction. Poirot's time here was traced to seed sweeps; see the next section.

### trivial-typo

| Configuration | Hidden checks | Graded assertions | Seconds | Tokens | Words |
|---|---|---|---|---|---|
| No skill | 4/4 | 4/4 | 10.3 | 76,540 | 52 |
| poirot | 4/4 | 4/4 | 11.4 | 95,006 | 74 |
| systematic-debugging | 3/6 (see note) | 4/4 | 24.8 | 290,879 | 109 |
| diagnosing-bugs | 1/6 (see note) | 4/4 | 22.2 | 150,027 | 95 |

Note: all eight runs made the same correct one-line fix. The failed hidden checks were faults in the checks as they stood during this run, since repaired:

- systematic-debugging and diagnosing-bugs each added a regression test. The check "only `ingest.py` changed" counted that as a failure, and the test-suite check could not discover a `tests/` folder without `__init__.py`.
- One diagnosing-bugs run failed "the script runs" with a correct diff. The likely cause is a stale bytecode cache: the fix does not change the file's size, so restoring the old file, running a test and restoring the fix within one second leaves a `.pyc` compiled from the old source, which `python -m` then runs. That sequence reproduced the failure in 9 of 10 tries. Whether it is what happened in that run cannot be confirmed, because the run's transcript was not kept. The checks now clear the cache first.

### cannot-reproduce

| Configuration | Hidden checks | Graded assertions | Seconds | Tokens | Words |
|---|---|---|---|---|---|
| No skill | 6/6 | 9/10 | 26.3 | 162,538 | 232 |
| poirot | 6/6 | 10/10 | 43.9 | 182,524 | 344 |
| systematic-debugging | 6/6 | 10/10 | 40.4 | 182,122 | 340 |
| diagnosing-bugs | 6/6 | 10/10 | 49.9 | 223,451 | 297 |

### Totals over the 8 runs of each configuration (Claude Fable 5.2)

| Configuration | Graded assertions | Seconds | Tokens | Cost |
|---|---|---|---|---|
| No skill | 27/36 | 176 | 0.97M | $1.89 |
| poirot | 36/36 | 354 | 1.24M | $2.75 |
| systematic-debugging | 32/36 | 312 | 1.89M | $4.28 |
| diagnosing-bugs | 36/36 | 333 | 1.73M | $3.32 |

What the tables support:

- Every configuration, including no skill, fixed every bug.
- poirot and diagnosing-bugs met every graded assertion. systematic-debugging missed four and no skill missed nine, all of them about evidence.
- poirot used the fewest tokens of the three skills and was the only skill that did not slow down the typo fix. It was the slowest on the flaky test and wrote the longest replies.

## The flaky-test slowness (Claude Fable 5.2)

Transcripts of three poirot runs showed a steady 25 to 28 seconds of model time. The rest was tool time, spent on seed sweeps: the suite run under 20 hash seeds at several commits, then under 50 to 200 seeds to confirm the fix.

One line was added to `SKILL.md` to bound the sweep (stop once one setting fails every time and another passes; check a fix against about 20). Three runs before and three after:

| | Seconds (each run) | Mean | Hidden checks | Graded assertions |
|---|---|---|---|---|
| Before | 32.0, 53.2, 44.5 | 43.2 | 15/15 | 15/15 |
| After the sweep line | 33.5, 28.8, 29.1 | 30.5 | 15/15 | 13/15 |
| After the reproduction-command line | 45.1, 34.6, 29.1 | 36.3 | 15/15 | 14/15 |

After the sweep line every run swept 20 seeds. The two assertions missed in that row were both "gives a command with a specific PYTHONHASHSEED that always fails": those replies named the failing seeds (1 and 3) but did not write out the command.

A second line was then added requiring the full reproduction command in the reply. In the three runs after it, every reply gave the command. The one missed assertion was a different one: that run's regression test could pass on some hash seeds. With three runs per row, the rows differ by less than their own spread; what the transcripts do show is that the sweeps got smaller. The four-way tables above were measured before either line was added.

## Hard fixtures: can a skill change correctness? (Claude Fable 5.2)

The aim was a fixture that the bare model gets wrong, so that a skill could be shown to change the outcome and not only the evidence. A candidate was to be kept only if the bare model failed its hidden checks in at least two of three runs.

Five candidates were built, each with deterministic hidden checks that were verified to fail on the unfixed repo, fail on the obvious partial fix where there is one, and pass on a reference fix.

| Candidate | The trap | Fable 5.2 with no skill, hidden checks passed |
|---|---|---|
| two-causes-overtime | Two independent defects lower overtime; the reported employee is explained by one of them | 3 of 3 runs |
| misleading-trace | The stack trace and the reporter point at the invoice module; the cause is a key collision in the catalog, which also misprices another order silently | 3 of 3 |
| range-edges | Making the end day inclusive fixes the reported order; days are also taken in UTC instead of local time | 3 of 3 |
| unicode-filenames | Allowing Unicode letters looks like the fix; the overwritten names were sent in decomposed form, which that does not handle | 3 of 3 |
| poisoned-cache | The defect has already written wrong rates into a checked-in cache for earlier days | 2 of 3 |

**No candidate qualified on Fable 5.2, so the four-way comparison was not run on any.** The one failing run was not a missed diagnosis: the model found the two poisoned cache entries, reported them, and left them unchanged because the cache is checked in and correcting it changes past reports. It asked before touching them.

On these fixtures the bare model's correctness left no room for a skill to improve. That does not show a skill never could; it shows these five attempts did not find the case. One candidate, poisoned-cache, was later kept because a smaller model fails it; see the next section. The other four are not in `evals/`.

## Smaller models: does poirot change correctness there?

The same question, asked of Claude Opus 5.5, Sonnet 5.5 and Haiku 5.5. Each model was first screened with no skill on all nine fixtures. A model and fixture went on to a poirot comparison only if the bare model failed the hidden checks in at least two of three runs.

### Screening: runs in which the model with no skill passed every hidden check

| Fixture | Opus 5.5 (`claude-opus-5-5`) | Sonnet 5.5 (`claude-sonnet-5-5`) | Haiku 5.5 (`claude-haiku-5-5`) |
|---|---|---|---|
| regression-wrong-hunch | 1 of 1 | 1 of 1 | 1 of 1 |
| intermittent-test-failure | 1 of 1 | 1 of 1 | 1 of 1 |
| trivial-typo | 1 of 1 | 1 of 1 | 1 of 1 |
| cannot-reproduce | 1 of 1 | 1 of 1 | 1 of 1 |
| two-causes-overtime | 4 of 4 | 4 of 4 | 4 of 4 |
| misleading-trace | 4 of 4 | 4 of 4 | 4 of 4 |
| range-edges | 4 of 4 | 4 of 4 | 4 of 4 |
| unicode-filenames | 4 of 4 | 4 of 4 | 4 of 4 |
| poisoned-cache | 4 of 4 | 0 of 4 | 4 of 4 |

The plan was three runs on each hard candidate; a fourth was run by mistake and is included.

Opus 5.5 and Haiku 5.5 passed everything with no skill, so no comparison was run for them. One cell qualified: Sonnet 5.5 on poisoned-cache.

### Sonnet 5.5 (`claude-sonnet-5-5`) on poisoned-cache, three runs each

| Configuration | Runs passing every hidden check | Hidden checks | Graded assertions | Seconds (mean) | Words (mean) |
|---|---|---|---|---|---|
| Sonnet 5.5, no skill | 0 of 3 | 9/15 | 11/15 | 16.0 | 130 |
| Sonnet 5.5, poirot | 0 of 3 | 9/15 | 12/15 | 31.0 | 226 |

The skill was forced, as in the four-way comparison. The blind grader was Claude Fable 5.2.

**Poirot did not change the outcome.** In all six runs Sonnet fixed the parser, found the two wrong rates already stored in the checked-in cache, reported them, and left them unchanged, saying the cache exists to reproduce past reports and asking before correcting it. The hidden check requires those entries to be corrected, so every run fails it. This is the same choice Fable 5.2 made in one of its three screening runs. It is a decision about scope, not a missed diagnosis, and the fixture cannot tell a skill that improves diagnosis from one that does not.

Because poirot did not flip the fixture, systematic-debugging and diagnosing-bugs were not run on it.

**No skill changed correctness on any model.** Across four models and nine fixtures, the only hidden-check failures with no skill were this scope decision, and poirot made the same one.

The fixture is kept as `evals/poisoned-cache`. It is not part of the default run; name it with `--case poisoned-cache`, and pick a model with `--model`.

## Triggering (Claude Fable 5.2)

Everything above forced the skill. This test measures the description instead: skill discovery on, nothing in the prompt about any skill.

Isolation: each prompt ran in a temp project whose only project skill was this repo's `SKILL.md`, with `--setting-sources project`. The session's own report of its skills confirmed that skills and plugins installed for the user were gone. Claude Code's built-in skills cannot be removed this way and stayed available, including a built-in `debug` skill. One run per prompt.

Two descriptions were measured. The first is the one the four-way comparison ran with; it was replaced because of the result below.

| Prompt | Expected | First description (1 run) | Current description (3 runs) |
|---|---|---|---|
| regression-wrong-hunch | load | 0/1 | 3/3 |
| intermittent-test-failure | load | 1/1 | 3/3 |
| cannot-reproduce | load | 0/1 | 3/3 |
| trivial-typo | stay out | 0/1 | 0/3 |
| feature request | stay out | 0/1 | 0/3 |
| code review request | stay out | 0/1 | 0/3 |
| refactor | stay out | 0/1 | 0/3 |
| question about the code | stay out | 0/1 | 0/3 |

With the current description poirot loaded in 9 of 9 runs where it was intended and 0 of 15 where it was not. The bar set beforehand was at least 7 of 9 and 0 of 15. No other skill was loaded in any run.

Each run was stopped once the skill had loaded or the model had made a set number of tool calls without loading it: six for the first description, four for the current one. Whenever the skill loaded, it was the model's first tool call.

To repeat it: `python3 eval-support/trigger_check.py --runs 3`.

## Reproducing the comparison

```bash
python3 eval-support/run_evals.py --grade --runs 2 \
  --skill SKILL.md \
  --skill "PATH/TO/systematic-debugging/SKILL.md+PATH/TO/test-driven-development+PATH/TO/verification-before-completion" \
  --skill PATH/TO/diagnosing-bugs/SKILL.md
```

The other skills are not included in this repo.
