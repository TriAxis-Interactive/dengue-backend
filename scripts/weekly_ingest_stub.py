"""Flow 1 prep: inspect weekly drop files and print the future ML trigger.

This script does not call dengue-ml. Wire ML_INGEST_TRIGGER_URL later.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.core.config import get_settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Weekly cases/weather ingest stub")
    parser.parse_args(argv)
    cfg = get_settings()
    cases = Path(cfg.weekly_cases_drop_path)
    weather = Path(cfg.weekly_weather_drop_path)
    print(f"weekly_cases_drop_path={cases} exists={cases.is_file()}")
    print(f"weekly_weather_drop_path={weather} exists={weather.is_file()}")
    if cfg.ml_ingest_trigger_url:
        print(
            "ML_INGEST_TRIGGER_URL is set but not called "
            f"(dengue-ml frozen): {cfg.ml_ingest_trigger_url}"
        )
    else:
        print("ML_INGEST_TRIGGER_URL unset — stub only; no ML trigger sent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
