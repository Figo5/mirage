# Contributing to Mirage

## Set up a development environment

Use Python 3.11 or later. From the repository root, run the following commands.

```sh
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements-dev.txt
./.venv/bin/python -m pytest -q
```

## Make and verify a change

Write a focused test first and run it to see it fail for the expected reason.
Make the smallest change that passes the test, rerun it, then run the full suite
from the repository root. For packaging changes, exercise the affected container
or entrypoint behavior. Describe the behavior change and the checks you ran in
your pull request.

## Defensive scope

Mirage is for defensive use on applications you own or are authorized to
protect. Offensive features are out of scope. Keep the test agent in `rig/`
locked to localhost and exercise it only against a local lab.

For private vulnerability reports, follow the [security policy](SECURITY.md).
