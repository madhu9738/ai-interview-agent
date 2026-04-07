from __future__ import annotations

import json

from .evaluation_support import generate_evaluation_report


def main() -> None:
    report = generate_evaluation_report()
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
