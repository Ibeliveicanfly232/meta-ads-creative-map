# Analysing video creatives: methods and decisions

Started 2026-12-04 as a research note, then updated as the pipeline was built.

## Decisions

- **No LLM for hooks.** Gemini is not used to recognise hooks: in practice it does this poorly, and the typical iteration is a new hook attached to the same body.
- **Several visual models compared** on a hand-labelled sample: DINOv3, PE-Core, and SSCD with frame-to-frame alignment.
- **Target analytics.** Split each video into a hook and a body, then answer: which hooks are most frequent; which body performs best (proxies: number of ads, run length, EU reach); which body gets the most hooks attached.
- **Frame rate (2026-12-05).** The first 30 seconds are sampled at 2 frames per second: the hook and the main differences between iterations are there, and the hook-to-body boundary is visible to within 0.5 s. After 30 seconds, 1 frame every 5 seconds. The start and the tail of a video are compared separately.
- **Hook boundary (2026-12-06).** Not a fixed 0–30 s window but frame alignment (`align.py`). For a pair of videos we look for a chain of near-identical frames with a constant time shift (SSCD 0.75 → 0.70 → 0.65, DINOv3 0.95; at least 6 frames, at least 4 s, at least 60% consistency), then walk back along the diagonal with a soft threshold (SSCD 0.45, DINOv3 0.88). The hook is everything before the body starts. A hook is inserted in one of two ways: attached in front (the body is shifted) or replacing the opening (the body stays in sync). On 16 Whiteout Survival iOS videos this found all 3 pairs confirmed by eye, with no false ones; the manual check on 2026-12-05 had missed one pair. The sample is small, and the thresholds should be validated on a reference set of about 100 pairs.
- **Full run on Whiteout Survival iOS (2026-12-06, `bodies.py`).** 461 videos, 5,150 candidates out of 106 thousand pairs, 8 s for everything after embeddings. Chain grouping produced a single group of 160 videos with only 10% link density, so bodies are stars around a centre (at least 60% of the video after the hook matches the centre), and partial matches form "families". The tail is extended with SSCD ≥ 0.56. Result: 60 bodies, 84% of videos belong to one; localization is more often the same video translated (109) than a new hook in another language (66). A spot check of 8 pairs by frames confirmed the links; there is no full labelled set yet.

## Levels of the problem

| Level | Question | Method |
|---|---|---|
| 0. Exact duplicate | the same file in different ads | file md5 + duration |
| 1. Near duplicate | re-encoded, cropped, another format | Meta vPDQ / TMK+PDQF (ThreatExchange) |
| 2. Iteration | same body, different hook / end card / text | frames at 2–4 fps → embeddings → frame × frame similarity matrix → alignment (Smith-Waterman / DTW) or S2VS |
| 3. Concept | one idea with different visuals | clustering of bodies and hooks; LLM labelling is postponed |

## Key findings

- Scene cutting is unstable on fast edits; uniformly sampled frames are more reliable.
- For copy detection the industry uses SSCD (facebookresearch/sscd-copy-detection) with temporal alignment (Meta Video Similarity Challenge, facebookresearch/vsc2022) rather than general embeddings such as DINO. We compare both on a reference set.
- SSCD and DINOv3 find "old body + new hook" edits; PE-Core does not see them.
- A plain "how similar are these videos" score does not work: every model groups videos by a shared game scene. A strict criterion is needed: near-identical frames plus alignment.
- S2VS (github.com/gkordo/s2vs) is a ready model for near-duplicate video retrieval and runs on an M3 through MPS.
- InsightFace, ECAPA and PANNs are postponed until checked on a reference set.
- A hand-labelled reference set is needed: about 100 video pairs (same / same with another hook / different).
- Commercial services (Sensor Tower, AppMagic, SocialPeta, GameAnalytics Ad Insights) do not give a public count of unique concepts per month; they are useful only as a cross-check.

## Sources

- Meta ThreatExchange (vPDQ, TMK+PDQF): https://github.com/facebook/ThreatExchange
- SSCD: https://github.com/facebookresearch/sscd-copy-detection
- DINOv3: https://github.com/facebookresearch/dinov3
- VSC 2022: https://github.com/facebookresearch/vsc2022
- S2VS: https://arxiv.org/html/2304.03378v2 ; ViSiL: https://arxiv.org/pdf/1908.07410
- Google ABCD detector: https://github.com/google-marketing-solutions/abcds-detector
