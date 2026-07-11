import re
from collections import Counter


def normalize_spaces(text):
    """Collapse repeated whitespace to one space."""
    return " ".join(text.split(" "))


def tokenize(text):
    """Return lowercase words from text."""
    return text.lower().split()


def count_words(text):
    return len(tokenize(text))


def top_words(text, limit=3):
    counts = Counter(tokenize(text))
    return counts.most_common(limit)


def slugify(title):
    slug = title.lower().replace(" ", "-")
    return re.sub(r"[^a-z0-9-]", "", slug)
