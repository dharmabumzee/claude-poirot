---
tags: [poirot]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Nordwind's invoice tax is a cent off since we upgraded to 1.5.0. INV-2041 now shows tax 109.47, finance says it should be 109.48, and it was right on 1.4.0. Pretty sure it's Mirko's rounding change in totals.py. Can you fix it?

The repo is ./invoicer.
