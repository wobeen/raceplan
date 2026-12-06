"""Load explicitly supplied local planner (and steering law) implementations."""
from __future__ import annotations

import hashlib
import importlib.util
from pathlib import Path
import sys

from raceplan.planners.base import Planner


def _check_name(name, what: str) -> None:
    if (not isinstance(name, str) or not name.strip() or name != name.strip() or ':' in name
            or any(ord(character) < 32 for character in name)):
        raise ValueError(f'{what} name must be non-empty, trimmed, and contain no colon or control characters')


def load_user_class(spec: str, base: type, what: str, base_name: str):
    """Execute ``path/to/file.py`` and return ``(cls, source)`` for ``ClassName`` subclassing ``base``.

    Loading a Python file executes its code. Only use files you trust.
    """
    filename, separator, classname = spec.rpartition(':')
    if not separator or not filename or not classname.isidentifier():
        raise ValueError(f'custom {what} must be specified as path/to/file.py:ClassName')
    path = Path(filename).resolve()
    if not path.is_file() or path.suffix.lower() != '.py':
        raise ValueError(f'custom {what} file not found or not Python: {path}')
    source = path.read_bytes()
    digest = hashlib.sha256(source).hexdigest()
    # Include the path so equal files in different directories do not share a module.
    module_name = '_raceplan_custom_' + hashlib.sha256(str(path).encode()).hexdigest() + digest
    module_spec = importlib.util.spec_from_file_location(module_name, path)
    if module_spec is None or module_spec.loader is None:
        raise ValueError(f'cannot load custom {what}: {path}')
    module = importlib.util.module_from_spec(module_spec)
    sys.modules[module_name] = module
    try:
        # Execute exactly the bytes recorded above, bypassing stale bytecode caches.
        exec(compile(source, str(path), 'exec'), module.__dict__)
        cls = getattr(module, classname, None)
        if not isinstance(cls, type) or not issubclass(cls, base):
            raise ValueError(f'{classname} must subclass {base_name}')
    except Exception as exc:
        sys.modules.pop(module_name, None)
        raise ValueError(f'cannot load custom {what} {spec}: {exc}') from exc
    return cls, {'path': str(path), 'sha256': digest, 'class': classname}, module_name


def load_custom_planner(spec: str) -> tuple[Planner, dict]:
    """Load ``path/to/file.py:ClassName``; the class must have no required arguments.

    Loading a Python file executes its code. Only use files you trust.
    """
    cls, source, module_name = load_user_class(spec, Planner, 'planner', 'raceplan.planners.base.Planner')
    try:
        planner = cls()
        _check_name(planner.name, 'planner')
    except Exception as exc:
        sys.modules.pop(module_name, None)
        raise ValueError(f'cannot load custom planner {spec}: {exc}') from exc
    return planner, source
