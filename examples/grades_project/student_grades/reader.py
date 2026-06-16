import csv
from io import StringIO


def parse_grade_csv(text):
    """Parse CSV text into grade records."""
    rows = csv.DictReader(StringIO(text))
    records = []
    for row in rows:
        records.append(
            {
                "name": row["name"],
                "subject": row["subject"],
                "score": row["score"],
            }
        )
    return records
