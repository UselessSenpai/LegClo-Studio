"""Translates log lines (source: English) into the selected interface language. Unknown lines stay unchanged.
Table: log_translations.json, rows [en, de, fr, ja], longest texts first; an empty field keeps the English text."""
__version__ = "0.1.0"
import json
from pathlib import Path

import i18n

T = json.loads(Path(__file__).with_name("log_translations.json").read_text(encoding="utf-8"))
_I = {"de": 1, "fr": 2, "ja": 3}


def tr(line):
    k = _I.get(i18n.lang())
    if not k:
        return line
    for row in T:
        if row[k] and row[0] in line:
            line = line.replace(row[0], row[k])
    return line
