import pytest

from student_grades import average_score, parse_grade_csv, rank_students, top_student


CSV_TEXT = """name,subject,score
Alice,math,95
Bob,math,88
Alice,english,91
Cara,math,95
Dan,english,
Eve,math,not-a-number
"""


def test_parse_grade_csv_cleans_and_skips_invalid_rows():
    records = parse_grade_csv(CSV_TEXT)

    assert records == [
        {"name": "Alice", "subject": "math", "score": 95.0},
        {"name": "Bob", "subject": "math", "score": 88.0},
        {"name": "Alice", "subject": "english", "score": 91.0},
        {"name": "Cara", "subject": "math", "score": 95.0},
    ]


def test_average_score_all_and_subject():
    records = parse_grade_csv(CSV_TEXT)

    assert average_score(records) == pytest.approx(92.25)
    assert average_score(records, subject="math") == pytest.approx((95 + 88 + 95) / 3)


def test_average_score_empty_selection_has_clear_error():
    records = parse_grade_csv(CSV_TEXT)

    with pytest.raises(ValueError, match="no grade records"):
        average_score(records, subject="physics")


def test_top_student_tie_breaks_by_name():
    records = parse_grade_csv(CSV_TEXT)

    assert top_student(records, subject="math") == "Alice"


def test_rank_students_sorts_score_desc_then_name():
    records = parse_grade_csv(CSV_TEXT)

    assert rank_students(records, subject="math") == [
        {"name": "Alice", "subject": "math", "score": 95.0},
        {"name": "Cara", "subject": "math", "score": 95.0},
        {"name": "Bob", "subject": "math", "score": 88.0},
    ]
