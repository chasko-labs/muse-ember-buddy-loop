# buddy-photo-v3

source: Buddy's Google Photos export, 1001 files (00_ingest -> 969 working images). every image passed Ember's crop score before inclusion; gates in scripts/04_build_dataset.py

| measure                                    | value                                                                                       |
| ------------------------------------------ | ------------------------------------------------------------------------------------------- |
| images                                     | 628                                                                                         |
| images x repeats per epoch                 | 716                                                                                         |
| with gear hiding markings (gear captioned) | 275                                                                                         |
| framing                                    | full_body 245, upper_body 209, partial 118, face_closeup 56                                 |
| pose                                       | sitting 227, lying 192, crouching 58, standing 50, curled 47, other 20, walking 19, loaf 15 |
| repeats                                    | walking 3, standing 2, others 1                                                             |

excluded crops and why: exposure dark 179, not sharp 65, other animal or person in crop 40, exposure blown 30, gear hides markings, quality < 3 28, near-duplicate cluster over 3 5, not buddy (score) 4, quality 1 2. per-image scores: data/manifest/dataset.json (archived to s3 with the run)
