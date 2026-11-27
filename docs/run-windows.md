# trace run windows

`scripts/trace_merge.py` gives a run id to any trace row that has none, from this table (UTC, start inclusive, end exclusive). rows that carry a run id keep it, including `run-6-preflight` and `run-7-probe`. the first window is the 2026-11-25 end to end run, archived at s3 `run-2026-11-25/`. its 82 rows were written before `run` was logged

<!-- trace-run-windows -->

| run            | start                | end                  |
| -------------- | -------------------- | -------------------- |
| run-2026-11-25 | 2026-11-25T00:00:00Z | 2026-11-25T03:00:00Z |
| run-2          | 2026-11-25T03:00:00Z | 2026-11-25T11:30:00Z |
| run-3          | 2026-11-25T11:30:00Z | 2026-11-25T19:00:00Z |
| run-6          | 2026-11-25T19:00:00Z | 2026-11-25T23:00:00Z |
| run-7          | 2026-11-25T23:00:00Z | open                 |

<!-- /trace-run-windows -->

add a row when a new run starts and set the previous run's end to the same timestamp. the last row's end stays `open`
