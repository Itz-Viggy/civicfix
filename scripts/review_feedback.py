"""Read recent CivicFix comments from the local SQLite store."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'services/api'))
from civicfix.config import load_config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--days', type=int, default=30, metavar='1-30', help='Days to look back (default 30)')
    parser.add_argument('--limit', type=int, default=50, metavar='1-500', help='Maximum comments (default 50)')
    args = parser.parse_args()
    if not 1 <= args.days <= 30 or not 1 <= args.limit <= 500:
        parser.error('--days must be 1–30 and --limit must be 1–500')

    database = Path(load_config().data_dir).resolve() / 'civicfix.sqlite3'
    try:
        with closing(sqlite3.connect(f'{database.as_uri()}?mode=ro', uri=True)) as db:
            rows = db.execute(
                """SELECT created_at, rating, comment FROM feedback
                   WHERE kind = 'experience' AND simulated = 0 AND comment IS NOT NULL AND created_at > ?
                   ORDER BY created_at DESC, id DESC LIMIT ?""",
                (time.time() - args.days * 86400, args.limit),
            )
            for created_at, rating, comment in rows:
                date = datetime.fromtimestamp(created_at, timezone.utc).date().isoformat()
                print(json.dumps({'date': date, 'rating': rating, 'comment': comment}))
    except sqlite3.Error as error:
        parser.exit(1, f'Could not read feedback from {database}: {error}\n')


if __name__ == '__main__':
    main()
