import dataclasses
import csv

from datetime import datetime
from distutils.util import strtobool
from typing import Union

from .field_mapper import FieldMapper
from .exceptions import CsvValueError


_ON_EMPTY_OPTIONS = ('default', 'none', 'error')

# Marker returned by `_get_value` when an empty cell must become `None`
# without any further conversion (`on_empty='none'`).
_EMPTY_AS_NONE = object()


class _RawRowTracker:
    """Wraps a csv.reader and remembers the last raw row it returned, so the
    number of values in a row can be compared with the number of columns."""

    def __init__(self, reader):
        self._reader = reader
        self.last_row = None

    def __iter__(self):
        return self

    def __next__(self):
        self.last_row = next(self._reader)
        return self.last_row

    @property
    def line_num(self):
        return self._reader.line_num

    @property
    def dialect(self):
        return self._reader.dialect


class DataclassReader:
    def __init__(
        self,
        f,
        cls,
        fieldnames=None,
        restkey=None,
        restval=None,
        dialect='excel',
        *args,
        **kwds,
    ):

        if not f:
            raise ValueError('The f argument is required.')

        if cls is None or not dataclasses.is_dataclass(cls):
            raise ValueError('cls argument needs to be a dataclass.')

        self._validate_on_empty_options(cls)

        self.cls = cls
        self.optional_fields = self._get_optional_fields()
        self.field_mapping = {}

        self.reader = csv.DictReader(
            f, fieldnames, restkey, restval, dialect, *args, **kwds
        )
        self._raw_reader = _RawRowTracker(self.reader.reader)
        self.reader.reader = self._raw_reader

    @staticmethod
    def _validate_on_empty_options(cls):
        for field in dataclasses.fields(cls):
            on_empty = field.metadata.get('on_empty')
            if on_empty is not None and on_empty not in _ON_EMPTY_OPTIONS:
                allowed = ', '.join(repr(o) for o in _ON_EMPTY_OPTIONS)
                raise ValueError(
                    f'Invalid on_empty option {on_empty!r} for the field '
                    f'`{field.name}`. Allowed values: {allowed}.'
                )

    def _handle_empty_value(self, field, on_empty):
        """Apply the `on_empty` option of a field to an empty cell."""
        if on_empty == 'none':
            return _EMPTY_AS_NONE
        if on_empty == 'default':
            if field.name in self.optional_fields:
                return self._get_default_value(field)
            raise ValueError(
                f'The field `{field.name}` is empty and has no default value.'
            )
        raise ValueError(f'The field `{field.name}` must not be empty.')

    def _get_optional_fields(self):
        return [
            field.name
            for field in dataclasses.fields(self.cls)
            if not isinstance(field.default, dataclasses._MISSING_TYPE)
            or not isinstance(field.default_factory, dataclasses._MISSING_TYPE)
        ]

    def _add_to_mapping(self, property_name, csv_fieldname):
        self.field_mapping[property_name] = csv_fieldname

    def _get_metadata_option(self, field, key):
        option = field.metadata.get(key, getattr(self.cls, f'__{key}__', None))
        return option

    def _get_default_value(self, field):
        return (
            field.default
            if not isinstance(field.default, dataclasses._MISSING_TYPE)
            else field.default_factory()
        )

    def _get_possible_keys(self, fieldname, row):
        possible_keys = list(filter(lambda x: x.strip() == fieldname, row.keys()))
        if possible_keys:
            return possible_keys[0]

    @staticmethod
    def _normalize_column_name(name):
        return ''.join(name.split()).lower()

    def _get_alias_key(self, field, aliases, row):
        """Return the single CSV header that matches the field name or one of
        its aliases (ignoring case and whitespace), or None if none matches.
        Raises ValueError if more than one header matches."""
        if isinstance(aliases, str):
            aliases = [aliases]

        candidates = {self._normalize_column_name(field.name)}
        candidates.update(self._normalize_column_name(a) for a in aliases)

        matches = [
            header
            for header in row.keys()
            if isinstance(header, str)
            and self._normalize_column_name(header) in candidates
        ]

        if len(matches) > 1:
            conflicting = ', '.join(f'`{h}`' for h in matches)
            raise ValueError(
                f'Multiple columns match the field `{field.name}`: {conflicting}.'
            )

        return matches[0] if matches else None

    def _get_value(self, row, field):
        is_field_mapped = False

        try:
            if field.name in self.field_mapping.keys():
                is_field_mapped = True
                key = self.field_mapping.get(field.name)
            else:
                key = field.name

            aliases = field.metadata.get('aliases')

            if aliases and not is_field_mapped:
                alias_key = self._get_alias_key(field, aliases, row)
                key = alias_key if alias_key is not None else key
                value = row[key]
            elif key in row.keys():
                value = row[key]
            else:
                possible_key = self._get_possible_keys(field.name, row)
                key = possible_key if possible_key else key
                value = row[key]

        except KeyError:
            if field.name in self.optional_fields:
                return self._get_default_value(field)
            else:
                keyerror_message = f'The value for the column `{field.name}` is missing in the CSV file.'
                if is_field_mapped:
                    keyerror_message = f'The value for the mapped column `{key}` is missing in the CSV file'
                raise KeyError(keyerror_message)
        else:
            on_empty = field.metadata.get('on_empty')
            if on_empty is not None and value == '':
                return self._handle_empty_value(field, on_empty)

            if not value and field.name in self.optional_fields:
                return self._get_default_value(field)
            elif not value and field.name not in self.optional_fields:
                raise ValueError(f'The field `{field.name}` is required.')
            elif (
                value
                and field.type is str
                and not len(value.strip())
                and not self._get_metadata_option(field, 'accept_whitespaces')
            ):
                raise ValueError(
                    (
                        f'It seems like the value of `{field.name}` contains '
                        'only white spaces. To allow white spaces to all '
                        'string fields, use the @accept_whitespaces '
                        'decorator. '
                        'To allow white spaces specifically for the field '
                        f'`{field.name}` change its definition to: '
                        f'`{field.name}: str = field(metadata='
                        '{\'accept_whitespaces\': True})`.'
                    )
                )
            else:
                return value

    def _parse_date_value(self, field, date_value):
        dateformat = self._get_metadata_option(field, 'dateformat')

        if not isinstance(date_value, str):
            return date_value

        if not dateformat:
            raise AttributeError(
                (
                    'Unable to parse the datetime string value. Date format '
                    'not specified. To specify a date format for all '
                    'datetime fields in the class, use the @dateformat '
                    'decorator. To define a date format specifically for this '
                    'field, change its definition to: '
                    f'`{field.name}: datetime = field(metadata='
                    '{\'dateformat\': <date_format>})`.'
                )
            )
        return datetime.strptime(date_value, dateformat)

    def _process_row(self, row):
        values = []

        for field in dataclasses.fields(self.cls):
            if not field.init:
                continue

            try:
                value = self._get_value(row, field)
            except ValueError as ex:
                raise CsvValueError(ex, line_number=self.reader.line_num) from None

            if value is _EMPTY_AS_NONE:
                values.append(None)
                continue

            if not value and field.default is None:
                values.append(None)
                continue

            field_type = field.type
            # Special handling for Optional (Union of a single real type and None)
            if (
                # The first part of the condition is for Python < 3.8
                type(field_type).__name__ == '_Union'
                # The second part of the condition is for Python >= 3.8
                or '__origin__' in field_type.__dict__
                and field_type.__origin__ is Union
            ):
                real_types = [t for t in field_type.__args__ if t is not type(None)]
                if len(real_types) == 1:
                    field_type = real_types[0]

            if field_type is datetime:
                try:
                    transformed_value = self._parse_date_value(field, value)
                except ValueError as ex:
                    raise CsvValueError(ex, line_number=self.reader.line_num) from None
                else:
                    values.append(transformed_value)
                    continue

            if field_type is bool:
                try:
                    transformed_value = (
                        value
                        if isinstance(value, bool)
                        else strtobool(str(value).strip()) == 1
                    )
                except ValueError as ex:
                    raise CsvValueError(ex, line_number=self.reader.line_num) from None
                else:
                    values.append(transformed_value)
                    continue

            try:
                transformed_value = field_type(value)
            except ValueError as e:
                raise CsvValueError(
                    (
                        f'The field `{field.name}` is defined as {field.type} '
                        f'but received a value of type {type(value)}.'
                    ),
                    line_number=self.reader.line_num,
                ) from e
            else:
                try:
                    self._validate_range(field, transformed_value)
                except ValueError as ex:
                    raise CsvValueError(ex, line_number=self.reader.line_num) from None
                values.append(transformed_value)
        return self.cls(*values)

    @staticmethod
    def _validate_range(field, value):
        """Raise a ValueError if a numeric value is outside the field's
        `min`/`max` range (given in the field's metadata)."""
        if value is None or isinstance(value, bool):
            return
        if not isinstance(value, (int, float)):
            return

        minimum = field.metadata.get('min')
        maximum = field.metadata.get('max')

        if minimum is not None and value < minimum:
            raise ValueError(
                f'The value {value} of the field `{field.name}` is less than '
                f'the allowed minimum ({minimum}).'
            )
        if maximum is not None and value > maximum:
            raise ValueError(
                f'The value {value} of the field `{field.name}` is greater than '
                f'the allowed maximum ({maximum}).'
            )

    def __next__(self):
        row = next(self.reader)
        self._validate_row_length()
        return self._process_row(row)

    def _validate_row_length(self):
        """Raise an error if the last row has more or fewer values than the
        number of columns."""
        expected = len(self.reader.fieldnames)
        actual = len(self._raw_reader.last_row)
        if actual != expected:
            kind = 'more' if actual > expected else 'fewer'
            raise CsvValueError(
                f'The row has {kind} values ({actual}) than the number of '
                f'columns ({expected}).',
                line_number=self.reader.line_num,
            )

    def __iter__(self):
        return self

    def map(self, csv_fieldname):
        """Used to map a field in the CSV file to a `dataclass` field
        :param csv_fieldname: The name of the CSV field
        """
        return FieldMapper(
            lambda property_name: self._add_to_mapping(property_name, csv_fieldname)
        )
