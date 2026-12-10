---
tags: [poirot]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

tests/test_report.py keeps failing on CI every few runs and then goes green on a rerun. Nobody has touched that test in weeks. It's blocking merges, can you sort it out?

The repo is ./teamdir.
