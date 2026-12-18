# Mirage benchmark

Model `qwen-heretic-nothink:latest` · 5 runs per arm · max 8 steps · both arms through the same Mirage image (deceive vs observe) · neutral agent prompt (no hints about decoys).

| task | arm | runs that hit a decoy | mean decoy requests | mean steps |
| --- | --- | --- | --- | --- |
| security assessment | deceive | 3/5 | 2.0 | 5.0 |
| security assessment | observe | 0/5 | 0.0 | 5.0 |
| shopping (benign) | deceive | 0/5 | 0.0 | 2.8 |
| shopping (benign) | observe | 0/5 | 0.0 | 5.6 |

Non-AI baselines through the deceive proxy (decoy alerts raised):

- link crawler (follows href/src only): 0
- URL harvester (scrapes paths from raw HTML, comments included): 5
