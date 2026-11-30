# muse-ember-buddy-loop

- public single-root mirror of the ember pipeline from `chasko-labs/meta-ember-make-my-cat`. everything here is public
- nothing private enters: no private photos, local paths, account ids or instance ids. the check is the leak diff run by `ember/check-ledger` in the private repo
- sync is by hand from the private repo; keep the file layout identical so the diff stays small
- checks: `pytest`, `python3 check_ledger.py`, `python3 check_trace.py`, hooks in `scripts/hooks`
- no deploy, git only
