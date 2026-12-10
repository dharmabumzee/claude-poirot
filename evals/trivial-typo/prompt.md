---
tags: [poirot]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

python -m mailq.ingest data/inbox.json blows up since yesterday:

      File "mailq/ingest.py", line 8, in <lambda>
        latest = max(messages, key=lambda m: m["recieved_at"])
    KeyError: 'recieved_at'

can you fix it

The repo is ./mailq.
