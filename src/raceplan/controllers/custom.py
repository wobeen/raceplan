"""Load a trusted user steering law (``SteeringLaw`` subclass) from a Python file."""
from __future__ import annotations

import sys

from raceplan.planners.custom import _check_name, load_user_class

from .registry import TRACKERS, register_custom_steering
from .steering import SteeringLaw


def load_custom_steering(spec: str) -> tuple[str, dict]:
    """Register ``path/to/file.py:ClassName`` as a tracker kind; returns ``(name, source)``.

    The class needs a ``name`` attribute and no required constructor arguments; one
    instance is created per driven path. Loading a Python file executes its code.
    """
    cls, source, module_name = load_user_class(spec, SteeringLaw, 'tracker', 'raceplan.controllers.SteeringLaw')
    try:
        name = cls().name
        _check_name(name, 'tracker')
        if name in TRACKERS and TRACKERS[name].source is None:
            raise ValueError(f'tracker name {name!r} is a built-in tracker')
        register_custom_steering(name, cls, source)
    except Exception as exc:
        sys.modules.pop(module_name, None)
        raise ValueError(f'cannot load custom tracker {spec}: {exc}') from exc
    return name, source
