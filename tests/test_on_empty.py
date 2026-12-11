import dataclasses

from datetime import datetime

import pytest

from dataclass_csv import DataclassReader, CsvValueError


@dataclasses.dataclass
class OnEmptyDefault:
    name: str
    age: int = dataclasses.field(default=18, metadata={'on_empty': 'default'})


@dataclasses.dataclass
class OnEmptyDefaultFactory:
    name: str
    nickname: str = dataclasses.field(
        default_factory=lambda: 'no nickname', metadata={'on_empty': 'default'}
    )


@dataclasses.dataclass
class OnEmptyDefaultWithoutDefault:
    name: str
    age: int = dataclasses.field(metadata={'on_empty': 'default'})


@dataclasses.dataclass
class OnEmptyNone:
    name: str
    age: int = dataclasses.field(metadata={'on_empty': 'none'})


@dataclasses.dataclass
class OnEmptyNoneWithDefault:
    name: str
    age: int = dataclasses.field(default=18, metadata={'on_empty': 'none'})


@dataclasses.dataclass
class OnEmptyNoneBool:
    name: str
    is_active: bool = dataclasses.field(metadata={'on_empty': 'none'})


@dataclasses.dataclass
class OnEmptyNoneDatetime:
    name: str
    create_date: datetime = dataclasses.field(metadata={'on_empty': 'none'})


@dataclasses.dataclass
class OnEmptyError:
    name: str
    age: int = dataclasses.field(default=18, metadata={'on_empty': 'error'})


@dataclasses.dataclass
class OnEmptyInvalidOption:
    name: str
    age: int = dataclasses.field(metadata={'on_empty': 'skip'})


@dataclasses.dataclass
class WithoutOnEmptyDefault:
    name: str
    age: int = 18


@dataclasses.dataclass
class WithoutOnEmptyRequired:
    name: str
    age: int


def write_csv(tmp_path, text):
    path = tmp_path / 'users.csv'
    path.write_text(text, encoding='utf-8')
    return path


def read_all(path, cls, **kwargs):
    with open(path, newline='', encoding='utf-8') as f:
        return list(DataclassReader(f, cls, **kwargs))


def test_on_empty_default_uses_default_value(tmp_path):
    path = write_csv(tmp_path, 'name,age\nAnna,\n')

    items = read_all(path, OnEmptyDefault)

    assert items[0].age == 18


def test_on_empty_default_uses_default_factory(tmp_path):
    path = write_csv(tmp_path, 'name,nickname\nAnna,\n')

    items = read_all(path, OnEmptyDefaultFactory)

    assert items[0].nickname == 'no nickname'


def test_on_empty_default_without_default_raises(tmp_path):
    path = write_csv(tmp_path, 'name,age\nAnna,\n')

    with pytest.raises(CsvValueError) as exc_info:
        read_all(path, OnEmptyDefaultWithoutDefault)

    assert 'age' in str(exc_info.value)


def test_on_empty_none_on_required_int_field(tmp_path):
    path = write_csv(tmp_path, 'name,age\nAnna,\n')

    items = read_all(path, OnEmptyNone)

    assert items[0].age is None


def test_on_empty_none_ignores_default_value(tmp_path):
    path = write_csv(tmp_path, 'name,age\nAnna,\n')

    items = read_all(path, OnEmptyNoneWithDefault)

    assert items[0].age is None


def test_on_empty_none_on_bool_field(tmp_path):
    path = write_csv(tmp_path, 'name,is_active\nAnna,\n')

    items = read_all(path, OnEmptyNoneBool)

    assert items[0].is_active is None


def test_on_empty_none_on_datetime_without_dateformat(tmp_path):
    path = write_csv(tmp_path, 'name,create_date\nAnna,\n')

    items = read_all(path, OnEmptyNoneDatetime)

    assert items[0].create_date is None


def test_on_empty_error_raises_even_with_default(tmp_path):
    path = write_csv(tmp_path, 'name,age\nAnna,\n')

    with pytest.raises(CsvValueError) as exc_info:
        read_all(path, OnEmptyError)

    assert 'age' in str(exc_info.value)


def test_on_empty_error_reports_line_number(tmp_path):
    path = write_csv(tmp_path, 'name,age\nAnna,31\nBela,\n')

    with open(path, newline='', encoding='utf-8') as f:
        reader = DataclassReader(f, OnEmptyError)
        first = next(reader)
        assert first.age == 31

        with pytest.raises(CsvValueError) as exc_info:
            next(reader)

    assert exc_info.value.line_number == 3
    assert 'age' in str(exc_info.value)


def test_on_empty_does_not_change_non_empty_values(tmp_path):
    path = write_csv(tmp_path, 'name,age\nAnna,5\n')

    assert read_all(path, OnEmptyError)[0].age == 5
    assert read_all(path, OnEmptyNone)[0].age == 5
    assert read_all(path, OnEmptyDefault)[0].age == 5


def test_on_empty_not_used_when_column_is_missing(tmp_path):
    path = write_csv(tmp_path, 'name\nAnna\n')

    items = read_all(path, OnEmptyError)

    assert items[0].age == 18


def test_invalid_on_empty_option_raises_value_error_in_constructor(tmp_path):
    path = write_csv(tmp_path, 'name,age\nAnna,31\n')

    with open(path, newline='', encoding='utf-8') as f:
        with pytest.raises(ValueError):
            DataclassReader(f, OnEmptyInvalidOption)


def test_without_on_empty_default_value_is_used(tmp_path):
    path = write_csv(tmp_path, 'name,age\nAnna,\n')

    items = read_all(path, WithoutOnEmptyDefault)

    assert items[0].age == 18


def test_without_on_empty_required_value_raises(tmp_path):
    path = write_csv(tmp_path, 'name,age\nAnna,\n')

    with pytest.raises(CsvValueError):
        read_all(path, WithoutOnEmptyRequired)
