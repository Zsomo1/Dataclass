import dataclasses

import pytest

from dataclass_csv import DataclassReader, CsvValueError


@dataclasses.dataclass
class UserWithAliases:
    name: str = dataclasses.field(metadata={'aliases': ['Full Name', 'Nev']})
    age: int = dataclasses.field(metadata={'aliases': ['Kor']})


@dataclasses.dataclass
class UserWithAliasAndDefault:
    name: str
    age: int = dataclasses.field(default=18, metadata={'aliases': ['Kor']})


@dataclasses.dataclass
class UserWithoutAliases:
    name: str
    age: int


def write_csv(tmp_path, text):
    path = tmp_path / 'users.csv'
    path.write_text(text, encoding='utf-8')
    return path


def read_all(path, cls, **kwargs):
    with open(path, newline='', encoding='utf-8') as f:
        return list(DataclassReader(f, cls, **kwargs))


def test_alias_exact_match(tmp_path):
    path = write_csv(tmp_path, 'Full Name,Kor\nAnna,31\n')

    items = read_all(path, UserWithAliases)

    assert len(items) == 1
    assert items[0].name == 'Anna'
    assert items[0].age == 31


def test_alias_is_case_insensitive(tmp_path):
    path = write_csv(tmp_path, 'FULL NAME,kor\nAnna,31\n')

    items = read_all(path, UserWithAliases)

    assert items[0].name == 'Anna'
    assert items[0].age == 31


def test_alias_ignores_surrounding_and_repeated_spaces(tmp_path):
    path = write_csv(tmp_path, '  full   name  , KOR \nAnna,31\n')

    items = read_all(path, UserWithAliases)

    assert items[0].name == 'Anna'
    assert items[0].age == 31


def test_alias_ignores_missing_spaces(tmp_path):
    path = write_csv(tmp_path, 'FullName,Kor\nAnna,31\n')

    items = read_all(path, UserWithAliases)

    assert items[0].name == 'Anna'


def test_second_alias_is_recognized(tmp_path):
    path = write_csv(tmp_path, 'nev,Kor\nAnna,31\n')

    items = read_all(path, UserWithAliases)

    assert items[0].name == 'Anna'


def test_field_name_is_still_accepted(tmp_path):
    path = write_csv(tmp_path, 'name,age\nAnna,31\n')

    items = read_all(path, UserWithAliases)

    assert items[0].name == 'Anna'
    assert items[0].age == 31


def test_field_name_is_case_insensitive_when_aliases_given(tmp_path):
    path = write_csv(tmp_path, 'NAME,AGE\nAnna,31\n')

    items = read_all(path, UserWithAliases)

    assert items[0].name == 'Anna'
    assert items[0].age == 31


def test_aliases_with_multiple_rows(tmp_path):
    path = write_csv(tmp_path, 'Full Name,Kor\nAnna,31\nBela,27\n')

    items = read_all(path, UserWithAliases)

    assert [(p.name, p.age) for p in items] == [('Anna', 31), ('Bela', 27)]


def test_field_name_and_alias_both_present_raises(tmp_path):
    path = write_csv(tmp_path, 'name,Full Name,Kor\nAnna,Anna,31\n')

    with pytest.raises(CsvValueError) as exc_info:
        read_all(path, UserWithAliases)

    assert 'name' in str(exc_info.value)


def test_two_aliases_both_present_raises(tmp_path):
    path = write_csv(tmp_path, 'Full Name,Nev,Kor\nAnna,Anna,31\n')

    with pytest.raises(CsvValueError) as exc_info:
        read_all(path, UserWithAliases)

    assert 'name' in str(exc_info.value)


def test_same_alias_in_different_case_twice_raises(tmp_path):
    path = write_csv(tmp_path, 'Full Name,full name,Kor\nAnna,Anna,31\n')

    with pytest.raises(CsvValueError):
        read_all(path, UserWithAliases)


def test_no_matching_column_for_required_field_raises_keyerror(tmp_path):
    path = write_csv(tmp_path, 'Something,Kor\nAnna,31\n')

    with pytest.raises(KeyError):
        read_all(path, UserWithAliases)


def test_no_matching_column_uses_default_value(tmp_path):
    path = write_csv(tmp_path, 'name\nAnna\n')

    items = read_all(path, UserWithAliasAndDefault)

    assert items[0].age == 18


def test_alias_value_overrides_default_value(tmp_path):
    path = write_csv(tmp_path, 'name,KOR\nAnna,40\n')

    items = read_all(path, UserWithAliasAndDefault)

    assert items[0].age == 40


def test_fields_without_aliases_are_unchanged(tmp_path):
    path = write_csv(tmp_path, 'NAME,AGE\nAnna,31\n')

    with pytest.raises(KeyError):
        read_all(path, UserWithoutAliases)


def test_link_has_priority_over_aliases(tmp_path):
    path = write_csv(tmp_path, 'Full Name,Other,Kor\nAnna,Bela,31\n')

    with open(path, newline='', encoding='utf-8') as f:
        reader = DataclassReader(f, UserWithAliases)
        reader.map('Other').to('name')
        items = list(reader)

    assert items[0].name == 'Bela'
