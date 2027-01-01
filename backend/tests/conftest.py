"""The shop's day is India's day (app/clock.py). The tests' own date.today() must be the same day, or they fail
on a server kept in UTC between midnight and 5:30 am in India."""
import os
import time

os.environ["TZ"] = "Asia/Kolkata"
time.tzset()

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
FIXTURES = Path(__file__).parent / "fixtures"
