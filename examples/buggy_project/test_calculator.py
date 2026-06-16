import pytest

from calculator import add, average, divide


def test_add():
    assert add(2, 3) == 5


def test_divide():
    assert divide(6, 2) == 3


def test_divide_by_zero_has_clear_error():
    with pytest.raises(ValueError, match="division by zero"):
        divide(1, 0)


def test_average():
    assert average([1, 2, 3]) == 2


def test_average_empty_has_clear_error():
    with pytest.raises(ValueError, match="must not be empty"):
        average([])
