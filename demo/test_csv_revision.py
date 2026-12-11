"""Run inside the Testing Agent's Docker container."""

import csv
import io

import pytest
from candidate import export_csv


def test_export_preserves_rows():
    titles = ["Buy milk", "Bread, eggs", 'Say "hello"']
    assert list(csv.reader(io.StringIO(export_csv(titles)))) == [
        ["title"],
        *([title] for title in titles),
    ]


def test_empty_list():
    assert list(csv.reader(io.StringIO(export_csv([])))) == [["title"]]


def test_rejects_non_string_title():
    with pytest.raises(TypeError):
        export_csv(["Buy milk", 3])
