import re
from collections import Counter


def normalize_spaces(text):
    """Collapse repeated whitespace to one space."""
    return " ".join(text.split())


def tokenize(text):
    """Return lowercase words from text, removing punctuation."""
    return re.findall(r'[a-z]+', text.lower())


def count_words(text):
    return len(tokenize(text))


def top_words(text, limit=3):
    counts = Counter(tokenize(text))
    sorted_items = sorted(counts.items(), key=lambda x: (-x[1], x[0]))
    return sorted_items[:limit]


def slugify(title):
    slug = title.lower().strip()
    slug = re.sub(r'\s+', '-', slug)
    slug = re.sub(r'[^a-z0-9-]', '', slug)
    return slug
