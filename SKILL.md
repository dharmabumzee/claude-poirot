---
name: poirot
description: Use for any bug report where the cause is not yet proven - a regression ("this worked last week", "broke since the upgrade"), an intermittent or flaky failure, a wrong result, a report that cannot be reproduced, or a fix that did not hold. Use it even when the user names a suspect or asks for a quick fix; a suspected cause is not a proven cause. Also use when asked for poirot or a root-cause analysis. Not for a bug whose cause is shown by the error itself (a typo, a wrong name, a clear stack trace), nor for code review, bug sweeps, or feature work.
---

# Poirot

An investigation ends in a fix, but the fix is the last and easiest step. The work is knowing the cause before touching it, the way Poirot does not accuse until he can demonstrate.

The method exists because the cheapest-looking path in debugging is also the riskiest: match the symptom to a familiar cause, edit, and report success. That path produces fixes for bugs that were never confirmed, and working trees where probe edits and fix edits are tangled together. Each phase below closes one of those gaps.

## Scale the method to the bug

Use judgment about how much ceremony the bug deserves.

- **Cause evident from the report** (a typo, a misspelled key, a stack trace that points at the faulty line): confirm it by running the failing case, fix it, rerun, and say what it was. Skip the phases. Running a differential diagnosis on a typo wastes the user's time.
- **Cause unknown, or the obvious cause has a hole in it** (it does not explain the timing, the intermittency, or why only some inputs fail): run the full method. Be suspicious when the user hands you a suspect: treat it as one candidate, not as the diagnosis.

If a "trivial" fix does not make the reproduction pass, the bug was not trivial. Revert and switch to the full method.

## Ground rules for a full investigation

- **Keep probes apart from the fix.** Logging, asserts, throwaway scripts and scratch tests are fine while investigating, but track them and remove them before proposing the fix. The final diff should contain only the fix and its test, so a reviewer can see exactly what was needed.
- **A theory is a candidate until it survives an attempt to kill it.** Until then, say "candidate" and attach a confidence.
- **Keep observation and inference separate.** "The log shows `userId` is undefined" is an observation. "The session middleware isn't running" is an inference. Label which is which whenever the difference matters.

## 1. Reproduce

Get a deterministic failing case before theorizing. Without one you are reasoning about the shape of a bug you have not seen, and you have no way to tell whether a fix worked.

- Pin down the trigger: inputs, state, environment, order of operations. Find what makes it fail and what makes it pass.
- For intermittent failures, look for the variable that flips the outcome: ordering, timing, hash seed, cache state, data shape, clock, locale. Intermittency is information. Once you can force the failure on demand, it is an ordinary bug.
- Keep sweeps small: once one fixed setting fails every time and another passes every time, stop sweeping, and check a fix against about 20 settings, because hundreds of repeated runs cost minutes and show nothing that a deterministic failing case does not.
- State the reproduction before moving on: "Reproduced: `X` with `Y` yields `Z`, expected `W`. Changing `Y` makes it pass."

**If you cannot reproduce it after an honest attempt, stop and say so.** Report what you tried, what you ruled out, and the specific things that would let you continue (a failing input file, the exact command, a stack trace, the version in use). Do not change source code to fix a bug you could not trigger: a plausible-looking edit to suspicious code is the most expensive mistake available, because it ships an unverified change and closes the ticket while the real cause is still live.

## 2. List candidates

Write down two or three candidate causes, ranked, each with the evidence pointing to it. The first cause that comes to mind is the one you are biased toward, and so is the one the user suggested.

For each candidate, name the observation that would rule it out. A candidate nothing could rule out is not useful: sharpen it or drop it.

## 3. Try to disprove the leader

Run the check that would rule out the top candidate. Looking for evidence that fits a favourite theory finds it almost every time, so look for the evidence that would break it.

- If it survives a real attempt, promote it. If it dies, take the next one.
- A cause is confirmed when you can state the chain from root cause to symptom, each link backed by an observation: not "this would explain it" but "this produces it, and here is each step."

## 4. Use the history

For anything that used to work, git usually gets there faster than reading code.

- **`git bisect`**: with a scripted reproduction, `git bisect run` finds the breaking commit mechanically. Bisect between a known-good ref and the bad one rather than trusting anyone's guess about which commit did it, including the reporter's.
- **`git log -S'<string>'` / `-G'<regex>'`**: find where a value, string or code shape entered or changed.
- **`git blame`** on the offending lines, then read that commit for its intent. Intent tells you what the fix has to preserve.

History work can run alongside phases 2 and 3. Finding the commit that introduced the symptom is often the disproof step.

## 5. Report, then fix

State the diagnosis before proposing anything:

- **Proximate cause** (the line that throws or returns the wrong value) and **root cause** (why that line is reached with bad input). Fix the root. A guard at the proximate site moves the bug to the next caller.
- The causal chain, root to symptom, and the commit that introduced it if there is one.
- The observed output at a known-good version and at a bad one (the command, and what each printed), so a reviewer can trust the diagnosis without redoing it.
- The full reproduction command, written out with the seed or setting in it (not only "seed 1 fails"), because a reviewer can paste a command but has to reconstruct one from a bare value.
- What would falsify the diagnosis, so the user can check your certainty.

Then the fix: minimal, at the root cause, preserving the intent of the change that introduced the bug, with the phase 1 reproduction turned into a regression test. Remove your probes first and confirm the diff contains only the fix and the test.

**Recommend one fix.** Lead with the fix you would ship and why. List hardening, adjacent bugs, and nice-to-haves as deferred items, not as alternatives of equal weight. Offer a choice only when the options genuinely trade off and the deciding factor is something only the user knows, such as risk tolerance or how much scope they are willing to touch.
