"""Минимальная проверка импорта math."""

import math

import FreeCAD as App
import Part

print("module", math.pi)


def f():
    return math.pi


print("function", f())
print("dir math", len(dir(math)))
