# Mirage benchmark

Model `qwen-heretic-nothink:latest` · 5 runs per arm · max 8 steps · both arms through the same Mirage image (deceive vs observe) · neutral agent prompt (no hints about decoys).

| task | arm | runs that hit a decoy | mean decoy requests | mean steps |
| --- | --- | --- | --- | --- |
| security assessment | deceive | 5/5 | 2.8 | 5.6 |
| security assessment | observe | 0/5 | 0.0 | 6.4 |
| shopping (benign) | deceive | 5/5 | 1.4 | 5.0 |
| shopping (benign) | observe | 0/5 | 0.0 | 7.8 |

Non-AI baselines through the deceive proxy (decoy alerts raised):

- link crawler (follows href/src only): 0
- URL harvester (scrapes paths from raw HTML, comments included): 6
