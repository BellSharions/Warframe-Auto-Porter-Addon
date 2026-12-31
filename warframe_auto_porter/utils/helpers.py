import re
from functools import lru_cache

from ..constants import COLOR_SPACE_MAP


def strtobool(val):
    if not isinstance(val, str):
        return val
    if val.lower() in ("y", "yes", "t", "true", "on", "1"):
        return True
    elif ("none") in val.lower() or val.lower() in ("none", "", "no", "false"):
        return False
    else:
        return False


def get_color_space(source):
    """Determine color space based on source name"""
    if source in COLOR_SPACE_MAP:
        return COLOR_SPACE_MAP[source]
    source_lower = source.lower()
    for key in COLOR_SPACE_MAP:
        if key.lower() in source_lower:
            return COLOR_SPACE_MAP[key]
    return "sRGB"


def contains(str1, str2):
    if not isinstance(str1, str) or not isinstance(str2, str):
        return True
    if "=" in str1.lower() or "=" in str2.lower():
        return str1.lower() == str2.lower()
    return str1.lower() in str2.lower()


@lru_cache(maxsize=8192)
def _word_pattern(needle):
    return re.compile(r"\b" + re.escape(needle) + r"\b")


def containstexture(str1, str2):
    if not isinstance(str1, str) or not isinstance(str2, str):
        return True
    lowered1 = str1.lower()
    lowered2 = str2.lower()
    if "=" in lowered1 or "=" in lowered2:
        return lowered1 == lowered2
    return bool(_word_pattern(lowered1).search(lowered2))
