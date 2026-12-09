"""Тесты ORM-моделей: у каждой с кастомным __repr__ он даёт осмысленную строку.

Покрывает однострочные `__repr__` во всех моделях (иначе они «висят» непокрытыми).
"""
import inspect

import pytest

import src.infrastructure.db.models as models
from src.infrastructure.db.base import Base


def _orm_classes_with_repr() -> list[type]:
    seen: set[type] = set()
    result: list[type] = []
    for name in dir(models):
        obj = getattr(models, name)
        if (
            inspect.isclass(obj)
            and issubclass(obj, Base)
            and obj is not Base
            and obj not in seen
            and "__repr__" in obj.__dict__  # именно собственный __repr__
        ):
            seen.add(obj)
            result.append(obj)
    return sorted(result, key=lambda c: c.__name__)


@pytest.mark.parametrize("model_cls", _orm_classes_with_repr(), ids=lambda c: c.__name__)
def test_orm_repr_is_meaningful(model_cls):
    text = repr(model_cls())
    assert isinstance(text, str)
    assert text.startswith("<") and text.endswith(">")
    assert len(text) > 2
