---
name: graphify
description: Inspect the Junior project with Graphify's local code graph.
disable-model-invocation: true
argument-hint: "[search terms]"
---

# Graphify

From the Junior project directory, refresh the local code graph using the installed Graphify CLI.

```powershell
python -m graphify extract . --code-only --no-cluster --out .junior/graphify-local
```

Use the resulting `.junior/graphify-local/graphify-out/graph.json` to locate code relevant to the user's question. Confirm important findings against the referenced source files. If there is no question, report the indexed file, node and edge counts. If Graphify is unavailable, report it and use local code search.

Keep `--code-only` enabled. Respect Git ignore rules. Do not request credentials, run semantic extraction, ingest the chat archive or send the graph to another provider.
