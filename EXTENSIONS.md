# dataclass_csv – extensions

This document specifies four extensions of `dataclass_csv` (see `README.md` for
the base library). They are independent of each other and can be implemented
one by one. Each extension has its own test file:

| Extension                  | Test file                     |
|----------------------------|-------------------------------|
| 1. Column aliases          | `tests/test_aliases.py`       |
| 2. Empty value handling    | `tests/test_on_empty.py`      |
| 3. Malformed rows          | `tests/test_malformed_rows.py`|
| 4. Value range             | `tests/test_value_range.py`   |

All behaviour described in `README.md` must stay unchanged unless this
document explicitly says otherwise: the original tests must keep passing.

Like the existing `'dateformat'` and `'accept_whitespaces'` options, every new
option is given in the field metadata:
`dataclasses.field(metadata={...})`.

"Error class" below always means `CsvValueError` (with the correct
`line_number`, i.e. the `DictReader.line_num` of the row being processed:
the header is line 1, the first data row is line 2, and so on).

---

## 1. Column aliases – metadata key `'aliases'`

```python
@dataclass
class User:
    name: str = field(metadata={'aliases': ['Full Name', 'Nev']})
    age: int = field(metadata={'aliases': ['Kor']})
```

- `'aliases'` is a list (or tuple) of alternative CSV column names for the
  field.
- The field name itself is **always** accepted as well, in addition to the
  aliases.
- **Normalization:** column names are compared after removing **all**
  whitespace and ignoring case:
  `normalize(s) = ''.join(s.split()).lower()`.
  So for the alias `'Full Name'` the headers `'Full Name'`, `'FULL NAME'`,
  `'  full   name '` and `'FullName'` all match; for the field `name`
  the header `'FULL_NAME'` matches too.
- Lookup for a field that has aliases (and is **not** linked with
  `map().to()`):
  1. `candidates = {normalize(field.name)} ∪ {normalize(a) for a in aliases}`
  2. `matches` = every CSV header `h` (ignore `None` keys) where
     `normalize(h) in candidates`
  3. more than one match → raise the error class; the message must contain the
     field name (and should list the conflicting headers);
  4. exactly one match → the value of that column is used, and processing
     continues as described in the README (empty check, conversion, …);
  5. no match → same as a missing column in the README: default value for an
     optional field, otherwise the `KeyError`
     ``The value for the column `{field.name}` is missing in the CSV file.``
- A field linked with `map(column).to(field)` uses the linked column;
  its aliases are ignored.
- Fields **without** `'aliases'` behave exactly as before (exact match, then
  the `.strip()` match – still case-sensitive).

## 2. Empty value handling – metadata key `'on_empty'`

```python
@dataclass
class User:
    name: str
    age: int = field(default=18, metadata={'on_empty': 'error'})
```

Tells what to do when the column exists but the cell is **empty** (`''`).

| `on_empty`  | Behaviour for an empty cell                                                           |
|-------------|---------------------------------------------------------------------------------------|
| `'default'` | use the field's default (`default` or `default_factory()`); if the field has no default → error class whose message contains the field name |
| `'none'`    | the value is `None`; no conversion and no other check is done (even for `int`, `bool`, `datetime` without a date pattern, or a field that has a default) |
| `'error'`   | raise the error class whose message contains the field name – even if the field has a default |
| not given   | unchanged (current) behaviour                                                         |

- `on_empty` applies only to empty cells. Non-empty values are processed
  normally. When the column is missing from the CSV entirely, `on_empty` is
  not used and the README rules apply (default value or `KeyError`).
- Any other `on_empty` value is a programming error: `DataclassReader(...)` must
  raise `ValueError` already in its constructor.

## 3. Malformed rows

Every data row must contain exactly as many values as there are columns
(the number of header names, or `len(fieldnames)` when `fieldnames` is passed
to the constructor).

- A row with **more** or **fewer** values raises the error class with the
  `line_number` of that row; the message should state the expected and the
  actual number of values.
- This check is always active, also when the caller passes `restkey` or
  `restval` (they no longer hide the problem).
- Rows are still read lazily: the rows before the malformed one are returned
  normally, the error is raised when the malformed row is reached.
- Not errors:
  - completely blank lines (skipped by `csv.DictReader`, as before);
  - an empty last value, e.g. `Anna,` for two columns (that is 2 values);
  - commas inside quoted values, e.g. `"Doe, John",31`.
- Implementation hint: `csv.DictReader` puts extra values in a list under
  `row[restkey]` and fills missing ones with `restval`; one way is to let
  the internal `DictReader` use private sentinel objects for `restkey` and
  `restval`, detect them, and afterwards apply the user's `restkey`/`restval`.

## 4. Value range – metadata keys `'min'` and `'max'`

```python
@dataclass
class User:
    name: str
    age: int = field(metadata={'min': 0, 'max': 120})
```

- Intended for numeric fields (`int`, `float`, also `Optional[int]` …).
- Both bounds are **inclusive** and both are optional (only `'min'` or only
  `'max'` may be given).
- The check is done **after** the type conversion, on the final value.
  `None` values are not checked.
- If `value < min` or `value > max` → raise the error class; the message must
  contain the field name (and should contain the value and the violated
  bound).
