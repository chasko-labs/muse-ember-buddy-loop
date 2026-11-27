import json, os
worker = {
    "description": "A muse-ember worker for one bounded, fully specified task. Give it the complete task: the files it owns, the commands to run, and what to report.",
    "model": os.environ.get("EMBER_MODEL", "muse-ember-1.0"), "effort": "low", "maxTurns": 20,
    "prompt": "Do exactly the task in your input. Edit only the files it names, run the commands it gives, fix your own files if a command fails, and report the result in one short line. Never claim a result you did not run. Never print or write the value of any API key.",
}
print(json.dumps({"ember-worker": worker, "general-purpose": worker}))
