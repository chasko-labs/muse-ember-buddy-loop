# blog and demo assets

built by `scripts/blog_assets.py` from the real run outputs

| asset                                                                                                                          | what                                                            |
| ------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------- |
| [screenshots/01-ingest.png](screenshots/01-ingest.png)                                                                         | 00_ingest: 1001 source files into working images                |
| [screenshots/02-ledger.png](screenshots/02-ledger.png)                                                                         | the photo ledger: where every source file went                  |
| [screenshots/03-check-trace.png](screenshots/03-check-trace.png)                                                               | every Ember-judged photo traces to a call that names it         |
| [screenshots/04-trace-report.png](screenshots/04-trace-report.png)                                                             | run 3 Ember calls, images and tokens per stage                  |
| [screenshots/05-scene-tokens.png](screenshots/05-scene-tokens.png)                                                             | every scene prompt CLIP-counted before rendering, limit 75      |
| [screenshots/06-launch-log.png](screenshots/06-launch-log.png)                                                                 | gpu launch log: on-demand and spot attempts                     |
| [screenshots/07-scores-buddy-lora-illustrious-xl-v2.0-v0.3.png](screenshots/07-scores-buddy-lora-illustrious-xl-v2.0-v0.3.png) | Ember checkpoint scores: Buddy LoRA v0.3, Illustrious           |
| [images/progression-buddy-lora-illustrious-xl-v2.0-v0.3.jpg](images/progression-buddy-lora-illustrious-xl-v2.0-v0.3.jpg)       | Buddy LoRA v0.3, Illustrious checkpoint progression             |
| [screenshots/07-scores-buddy-lora-sdxl-base-1.0-v0.2.png](screenshots/07-scores-buddy-lora-sdxl-base-1.0-v0.2.png)             | Ember checkpoint scores: Buddy LoRA v0.2, SDXL Base             |
| [images/progression-buddy-lora-sdxl-base-1.0-v0.2.jpg](images/progression-buddy-lora-sdxl-base-1.0-v0.2.jpg)                   | Buddy LoRA v0.2, SDXL Base checkpoint progression               |
| [screenshots/07-scores-buddy-lora-illustrious-xl-v2.0-v0.4.png](screenshots/07-scores-buddy-lora-illustrious-xl-v2.0-v0.4.png) | Ember checkpoint scores: Buddy LoRA v0.4, Illustrious (stopped) |
| [images/progression-buddy-lora-illustrious-xl-v2.0-v0.4.jpg](images/progression-buddy-lora-illustrious-xl-v2.0-v0.4.jpg)       | Buddy LoRA v0.4, Illustrious (stopped) checkpoint progression   |
| [screenshots/07-scores-buddy-lora-illustrious-xl-v2.0-v0.5.png](screenshots/07-scores-buddy-lora-illustrious-xl-v2.0-v0.5.png) | Ember checkpoint scores: Buddy LoRA v0.5, Illustrious           |
| [images/progression-buddy-lora-illustrious-xl-v2.0-v0.5.jpg](images/progression-buddy-lora-illustrious-xl-v2.0-v0.5.jpg)       | Buddy LoRA v0.5, Illustrious checkpoint progression             |
| [code/ember-client.md](code/ember-client.md)                                                                                   | the Ember client: every call traced, bad JSON asked again once  |
| [code/triage-prompt.md](code/triage-prompt.md)                                                                                 | triage: 8 photos per Ember request, 2 reference crops first     |
| [code/checkpoint-judge.md](code/checkpoint-judge.md)                                                                           | the checkpoint judge prompt: scorecard, anatomy, age, lettering |
| [code/scene-judge.md](code/scene-judge.md)                                                                                     | the scene judge prompt: scorecard plus the art brief            |
| [code/caption.md](code/caption.md)                                                                                             | captions: fixed identity block, Ember writes only what changes  |
| [code/dataset-gates.md](code/dataset-gates.md)                                                                                 | dataset gates and pose repeats                                  |
| [code/spot-launch.md](code/spot-launch.md)                                                                                     | spot launcher: cheapest price first, every attempt logged       |
| [code/check-trace.md](code/check-trace.md)                                                                                     | trace check (see the script for the full join)                  |
| [images/word-test.jpg](images/word-test.jpg)                                                                                   | word test on base Illustrious XL v2.0, seed 5101                |
| [images/reg-set.jpg](images/reg-set.jpg)                                                                                       | regularization set: base-model storybook cats, no trigger word  |
| [images/lettering.jpg](images/lettering.jpg)                                                                                   | the trigger word as a signature: Buddy LoRA v0.4, epoch 1       |
| [images/text-scan.jpg](images/text-scan.jpg)                                                                                   | Ember's text scan: 56 dataset photos carried text               |
| [../img/scenes-sdxl-base-1.0-picks.jpg](../img/scenes-sdxl-base-1.0-picks.jpg)                                                 | scene picks, sdxl-base-1.0                                      |
| [../img/scenes-illustrious-xl-v2.0-picks.jpg](../img/scenes-illustrious-xl-v2.0-picks.jpg)                                     | scene picks, illustrious-xl-v2.0                                |
