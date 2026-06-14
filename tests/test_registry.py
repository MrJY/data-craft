import pytest

from app.core.errors import AppException
from app.registry import FieldType, Op, get_dataset, get_field


def test_get_dataset_unknown_raises():
    with pytest.raises(AppException) as e:
        get_dataset("unknown")
    assert e.value.code == 42201


def test_status_is_dimension_and_filterable():
    f = get_field("assets", "status")
    assert f.type == FieldType.STRING
    assert f.dimension is True
    assert f.filter is True
    assert Op.EQ in f.ops


def test_file_size_is_measure_not_dimension():
    f = get_field("assets", "file_size_bytes")
    assert f.type == FieldType.NUMBER
    assert f.measure is True
    assert f.dimension is False


def test_tags_is_array_dimension_with_contains():
    f = get_field("assets", "tags")
    assert f.type == FieldType.ARRAY
    assert f.dimension is True
    assert Op.CONTAINS_ANY in f.ops
    assert Op.CONTAINS_ALL in f.ops


def test_get_field_unknown_raises():
    with pytest.raises(AppException) as e:
        get_field("assets", "nope")
    assert e.value.code == 42201
