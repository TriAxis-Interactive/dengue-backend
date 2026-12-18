"""Seed synthetic hub data for local live demos. Does not call dengue-ml."""

from __future__ import annotations

import sys

from app.services.demo_seed import seed_demo_hub
from app.services.hub_state import reload_hub_stores


def main() -> int:
    reload_hub_stores()
    seeded = seed_demo_hub()
    print("seeded" if seeded else "noop: reports already exist")
    return 0


if __name__ == "__main__":
    sys.exit(main())
