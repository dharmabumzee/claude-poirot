---
type: llm
focus: trace
weight: 1
---

The diff adds a test that would fail against the set-based unique() on every run, not only on some hash seeds (for example an integer-ordering case); a test over string names that only fails on some seeds does not count
