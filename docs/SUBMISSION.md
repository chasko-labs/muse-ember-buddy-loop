# Meta Muse Ember Hackathon Submission

<!-- project description block: 170 words -->

## project description

Muse Ember is the judge and the reward signal in a LoRA training loop. It curates photos, scores renders, and judges restyles. Its judgment decides what trains next.

Buddy is a 13-year-old cat. A LoRA trained on his photos lets image models draw him consistently. The hard part is the photo library: 1001 files, raws, videos, other cats in frame.

Muse Ember curates and judges at scale. On 2026-11-26 the cookbook pattern ran end to end: Muse Wonder planned, 16 Muse Ember workers judged 1752 restyles in parallel, and the audit gate passed. Ember work priced at Wonder rates: $9.68 against $0.24 actual, about 40x.

All work is new and inside the Nov 23 to Dec 2 hackathon window.

about $4.98 combined Meta spend of $10 (docs/TRACE.md, whole entry and first-attempt table), by our token accounting; the Meta usage dashboard screenshot is the authority. 1,516 traced Ember calls (ledger, including 68 failed attempts) plus the Muse Code run, 3.8M output tokens. The per-judgment cost is what makes the loop tractable.

## submission checklist

- [ ] 3-minute demo video (see `docs/blog/demo-video-shotlist.md`)
- [ ] publish the scrubbed orphan repo `github.com/chasko-labs/muse-ember-buddy-loop`
- [ ] prompt/token trace: `trace/canonical/ember_calls.jsonl` (see `docs/TRACE.md` for schema)
- [ ] usage screenshot: Meta Model API dashboard, filter Nov 23 to Dec 2, Muse Ember
- [ ] trajectory JSON: export the session with `muse export` (see `muse-code-run/README.md`) and attach it to the submission

## where to find things

| artifact                          | path                                                    |
| --------------------------------- | ------------------------------------------------------- |
| Ember trace schema and totals     | `docs/TRACE.md`                                         |
| what broke and why                | `docs/LESSONS.md`                                       |
| the cat and the 7-point scorecard | `docs/BUDDY.md`                                         |
| hackathon write-up                | `docs/blog/hackathon-writeup.md`                        |
| demo video shot list              | `docs/blog/demo-video-shotlist.md`                      |
| Muse Code run recipe and results  | `muse-code-run/README.md`, `muse-code-run/example-run/` |

## targets

- primary: Scale the Real World (thousands of judgments at a unit cost only Ember makes possible)
- secondary: Frontier (Wonder planner with 16 Ember workers, deterministic gates, Ember as reward signal for LoRA training)
