"""Geometric screening. Never reinterpret a failed Boolean as zero overlap."""

from dataclasses import dataclass
from itertools import combinations, product
from math import isfinite

from build123d import Compound
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common

VOLUME_TOL = 1e-4  # mm³, skip numerical slivers
EPS = 1e-6


def common_volume(a, b):
    op = BRepAlgoAPI_Common(a.wrapped, b.wrapped)
    if not op.IsDone() or op.Shape().IsNull():
        raise ArithmeticError("OpenCascade common failed")
    result = Compound.cast(op.Shape())
    if not result.is_valid:
        raise ArithmeticError("invalid intersection")
    volume = sum(abs(q.volume) for q in result.solids())
    if not isfinite(volume):
        raise ArithmeticError("non-finite volume")
    return volume


@dataclass
class Envelope:
    model: object
    low: tuple
    high: tuple

    @classmethod
    def of(cls, model):
        bb = model.bounding_box()
        return cls(model, tuple(bb.min), tuple(bb.max))

    def apart(self, other, gap=-EPS):
        return any(
            a + gap < b or c + gap < d for a, b, c, d in zip(self.high, other.low, other.high, self.low)
        )


def envelopes(parts):
    return {name: Envelope.of(shape) for name, shape in parts.items()}


def clashes(parts, others=None, *, skip=None):
    """Return clashes within a group or between groups. Touch is allowed."""
    pairs = combinations(parts.items(), 2) if others is None else product(parts.items(), others.items())
    found = []
    for (ka, a), (kb, b) in pairs:
        if a.apart(b) or (skip is not None and skip(ka, kb)):
            continue
        try:
            v = common_volume(a.model, b.model)
        except Exception as exc:
            raise ArithmeticError(f"{ka} x {kb}") from exc
        if v > VOLUME_TOL:
            found.append((ka, kb, round(v, 6)))
    return found
