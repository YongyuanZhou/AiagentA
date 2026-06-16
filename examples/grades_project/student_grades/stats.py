def average_score(records, subject=None):
    selected = records
    if subject:
        selected = [row for row in records if row["subject"] == subject]
    return sum(row["score"] for row in selected) / len(selected)


def top_student(records, subject=None):
    selected = records
    if subject:
        selected = [row for row in records if row["subject"] == subject]
    return max(selected, key=lambda row: row["score"])["name"]


def rank_students(records, subject=None):
    selected = records
    if subject:
        selected = [row for row in records if row["subject"] == subject]
    return sorted(selected, key=lambda row: row["score"], reverse=True)
