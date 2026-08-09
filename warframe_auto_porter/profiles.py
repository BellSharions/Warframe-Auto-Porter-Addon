import json
from copy import deepcopy
from pathlib import Path

from . import constants

_DATA_TYPES = (dict, list, set, str, int, float, bool)


def _mappable_names():
    names = []
    for name in dir(constants):
        if name.startswith("_"):
            continue
        value = getattr(constants, name)
        if isinstance(value, _DATA_TYPES):
            names.append(name)
    return names


_DEFAULTS = {name: deepcopy(getattr(constants, name)) for name in _mappable_names()}


def reset_constants():
    for name, default in _DEFAULTS.items():
        template = getattr(constants, name)
        if isinstance(template, (dict, set)):
            template.clear()
            template.update(default)
        elif isinstance(template, list):
            template[:] = default
        else:
            setattr(constants, name, default)


def _match_type(value, template):
    if template is None:
        return value
    if isinstance(template, dict) and isinstance(value, dict):
        return {key: _match_type(item, template.get(key)) for key, item in value.items()}
    if isinstance(template, tuple) and isinstance(value, list):
        item_template = template[0] if template else None
        return tuple(_match_type(item, item_template) for item in value)
    if isinstance(template, set) and isinstance(value, list):
        item_template = next(iter(template)) if template else None
        return {_match_type(item, item_template) for item in value}
    if isinstance(template, list) and isinstance(value, list):
        item_template = template[0] if template else None
        return [_match_type(item, item_template) for item in value]
    return value


def _validate_enum_items(key, value):
    if not value:
        return f"{key} would be empty"
    for item in value:
        if not (isinstance(item, (tuple, list)) and len(item) >= 2 and isinstance(item[0], str)):
            return f"{key} items must be [identifier, label, description] tuples"
    return None


def _apply_override(key, value):
    template = getattr(constants, key)
    matched = _match_type(value, template)

    if isinstance(template, dict) and not isinstance(matched, dict):
        return f"expected a JSON object for {key}"
    if isinstance(template, list) and not isinstance(matched, list):
        return f"expected a JSON array for {key}"
    if isinstance(template, set) and not isinstance(matched, (set, list)):
        return f"expected a JSON array for {key}"
    if isinstance(template, list) and key.endswith("_enum"):
        error = _validate_enum_items(key, matched)
        if error:
            return error

    if isinstance(template, dict):
        template.clear()
        template.update(matched)
    elif isinstance(template, list):
        template[:] = matched
    elif isinstance(template, set):
        template.clear()
        template.update(matched)
    else:
        setattr(constants, key, matched)
    return None


def load_profile(path):
    profile_path = Path(path)
    if not profile_path.is_file():
        return (0, [f"Profile file not found: {path}"])
    try:
        data = json.loads(profile_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return (0, [f"Invalid JSON in profile: {e}"])
    if not isinstance(data, dict):
        return (0, ["Profile root must be a JSON object"])
    reset_constants()
    applied = 0
    warnings = []
    for key, value in data.items():
        if key not in _mappable_names():
            warnings.append(f"Unknown constant: {key}")
            continue
        error = _apply_override(key, value)
        if error:
            warnings.append(error)
            continue
        applied += 1
    return (applied, warnings)
