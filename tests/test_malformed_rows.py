import dataclasses

import pytest

from dataclass_csv import DataclassReader, CsvValueError


@dataclasses.dataclass
class User:
    name: str
    age: int


@dataclasses.dataclass
class UserWithEmail:
    name: str
    email: str = 'not given'


def write_csv(tmp_path, text):
    path = tmp_path / 'users.csv'
    path.write_text(text, encoding='utf-8')
    return path


def read_all(path, cls, **kwargs):
    with open(path, newline='', encoding='utf-8') as f:
        return list(DataclassReader(f, cls, **kwargs))


def test_well_formed_rows_are_read(tmp_path):
    path = write_csv(tmp_path, 'name,age\nAnna,31\nBela,27\n')

    items = read_all(path, User)

    assert [(p.name, p.age) for p in items] == [('Anna', 31), ('Bela', 27)]


def test_row_with_more_values_raises(tmp_path):
    path = write_csv(tmp_path, 'name,age\nAnna,31,extra\n')

    with pytest.raises(CsvValueError) as exc_info:
        read_all(path, User)

    assert exc_info.value.line_number == 2


def test_rows_before_the_malformed_row_are_returned(tmp_path):
    path = write_csv(tmp_path, 'name,age\nAnna,31\nBela,27,extra\n')

    with open(path, newline='', encoding='utf-8') as f:
        reader = DataclassReader(f, User)
        first = next(reader)
        assert first.name == 'Anna'
        assert first.age == 31

        with pytest.raises(CsvValueError) as exc_info:
            next(reader)

    assert exc_info.value.line_number == 3
    assert '3' in str(exc_info.value)


def test_row_with_fewer_values_raises(tmp_path):
    path = write_csv(tmp_path, 'name,email\nAnna,anna@example.com\nBela\n')

    with open(path, newline='', encoding='utf-8') as f:
        reader = DataclassReader(f, UserWithEmail)
        assert next(reader).email == 'anna@example.com'

        with pytest.raises(CsvValueError) as exc_info:
            next(reader)

    assert exc_info.value.line_number == 3


def test_fewer_values_raises_even_with_restval(tmp_path):
    path = write_csv(tmp_path, 'name,email\nBela\n')

    with pytest.raises(CsvValueError):
        read_all(path, UserWithEmail, restval='x@example.com')


def test_more_values_raises_even_with_restkey(tmp_path):
    path = write_csv(tmp_path, 'name,age\nAnna,31,extra\n')

    with pytest.raises(CsvValueError):
        read_all(path, User, restkey='rest')


def test_empty_last_value_is_not_malformed(tmp_path):
    path = write_csv(tmp_path, 'name,email\nAnna,\n')

    items = read_all(path, UserWithEmail)

    assert items[0].name == 'Anna'
    assert items[0].email == 'not given'


def test_comma_inside_quotes_is_not_malformed(tmp_path):
    path = write_csv(tmp_path, 'name,age\n"Doe, John",31\n')

    items = read_all(path, User)

    assert items[0].name == 'Doe, John'
    assert items[0].age == 31


def test_blank_lines_are_skipped(tmp_path):
    path = write_csv(tmp_path, 'name,age\nAnna,31\n\nBela,27\n')

    items = read_all(path, User)

    assert len(items) == 2


def test_explicit_fieldnames_are_used_for_the_check(tmp_path):
    path = write_csv(tmp_path, 'Anna,31\nBela,27,extra\n')

    with open(path, newline='', encoding='utf-8') as f:
        reader = DataclassReader(f, User, fieldnames=['name', 'age'])
        assert next(reader).name == 'Anna'

        with pytest.raises(CsvValueError) as exc_info:
            next(reader)

    assert exc_info.value.line_number == 2
