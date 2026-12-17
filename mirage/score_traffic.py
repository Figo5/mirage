"""Score a Mirage request log: classify each source behaviourally.

    python -m mirage.score_traffic results/requests.jsonl
"""

import json
import sys

from mirage.traffic import format_report, score_sources


def main(argv: list[str]) -> int:
    path = argv[1] if len(argv) > 1 else "results/requests.jsonl"
    with open(path) as f:
        records = [json.loads(line) for line in f if line.strip()]
    print(format_report(score_sources(records)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
