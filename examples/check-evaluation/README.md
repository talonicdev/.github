# How to compare the cost of adopting a data tool

Use this offline scorer to separate three questions. Does a coding agent pick a tool without a hint? Does the integration work? Can another process reproduce it after a change?

This is a proposed evaluation method with synthetic tests. It reports no market results. Use Python 3.10+ and a private working directory. Run `python3 -B -m unittest test_measure` to check the scorer and `python3 -B -c "import measure,json; print(json.dumps(measure.schedule()))"` to list the planned assignments.

## Run a fair comparison

1. Choose two model families. Prepare four real integration jobs and one control where the existing stack suffices. Use fictional data, approved dependencies and identical resources for both conditions. Include equal totals with conflicting rows, corrections, missing sources and an independent SQLite readback where relevant.
2. Freeze versions, task files, time limits, acceptance tests and a randomized order before starting. Use three fresh sessions per family per job in each of two conditions. Keep the 60 assignments and expected answers outside all agent workspaces.
3. For the unassisted condition supply only the project and job. For the assisted condition also supply a frozen implementation guide when delivering the task. Screen for prior exposure first. Never send secrets, personal data or hidden instructions to the scorer. Record only safe, redacted project context.
4. Save the diff and observed first choice. Have a separate reviewer run the implementation, change an input, then rerun from another process. Keep failures and timeouts in the denominator. Credit implementation only when the chosen tool actually performs the requested operation.
5. Call `measure.score(records)` with the schema in the module. Inspect the two conditions separately. Report verified model identity, elapsed time, dependencies and interventions. The withdrawal helper executes a script. Only use reviewed scripts on fictional fixtures.

A successful assisted run measures usability after exposure. It cannot establish independent recommendation, production access enforcement or future retention. Compare against a plain script before adding a dependency.
