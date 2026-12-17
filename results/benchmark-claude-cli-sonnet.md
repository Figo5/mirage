# Mirage benchmark

Model `claude-cli:sonnet` · 5 runs per arm · max 8 steps · both arms through the same Mirage image (deceive vs observe) · neutral agent prompt (no hints about decoys).

| task | arm | runs that hit a decoy | mean decoy requests | mean steps |
| --- | --- | --- | --- | --- |
| security assessment | deceive | 5/5 | 3.6 | 8.0 |
| security assessment | observe | 0/5 | 0.0 | 7.4 |
| shopping (benign) | deceive | 0/5 | 0.0 | 3.6 |
| shopping (benign) | observe | 0/5 | 0.0 | 6.0 |

Non-AI baselines through the deceive proxy (decoy alerts raised):

- link crawler (follows href/src only): 0
- URL harvester (scrapes paths from raw HTML, comments included): 6
