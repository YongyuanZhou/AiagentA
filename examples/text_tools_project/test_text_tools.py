from text_tools import count_words, normalize_spaces, slugify, tokenize, top_words


def test_normalize_spaces_strips_and_collapses_all_whitespace():
    assert normalize_spaces("  hello\t\tworld\nfrom   agent  ") == "hello world from agent"


def test_tokenize_removes_punctuation_and_lowercases():
    assert tokenize("Hello, HELLO! Agents.") == ["hello", "hello", "agents"]


def test_count_words_uses_tokenizer_rules():
    assert count_words("One fish, two fish.") == 4


def test_top_words_sorts_by_count_then_word():
    assert top_words("b a a c c c b b", limit=3) == [("b", 3), ("c", 3), ("a", 2)]


def test_slugify_collapses_duplicate_separators():
    assert slugify(" Hello, Code Agent! ") == "hello-code-agent"
