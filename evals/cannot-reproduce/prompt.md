---
tags: [poirot]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Support has three tickets this week (Kestrel Ltd, Brightline, Studio Pine) saying the customer CSV export is missing its last row. Smells like an off-by-one in export.py. Can you fix it?

The repo is ./csvexport.
