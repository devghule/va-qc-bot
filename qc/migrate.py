"""Apply schema.sql (idempotent). Optional: reload demo data.

    python -m qc.migrate            # create / update tables
    python -m qc.migrate --seed     # also DELETE all rows and reload seed.sql (demo only)
"""
import sys
from pathlib import Path

from dotenv import load_dotenv

from qc.db import connect

ROOT = Path(__file__).resolve().parent.parent


def main(argv: list[str]) -> int:
    load_dotenv()
    files = ["schema.sql"] + (["seed.sql"] if "--seed" in argv else [])
    with connect() as conn:                    # commits on success, rolls back on error
        for name in files:
            conn.execute((ROOT / name).read_text(encoding="utf-8"))
            print(f"applied {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
