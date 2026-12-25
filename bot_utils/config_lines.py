"""
Copyright: (c) 2020, Michael Barthelmäs, Marcel Killinger, Johannes Keller
GNU General Public License v3.0 (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

This file is part of Telegram Survey Bot.

Telegram Survey Bot is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

Telegram Survey Bot is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with Telegram Survey Bot.  If not, see <http://www.gnu.org/licenses/>.
Where the settings are in the config file, so error messages can name the line.
"""
from __future__ import annotations

import re

import yaml

from bot_utils.default_texts import DEFAULT_LANGUAGE, LANGUAGES

_LANGUAGE_LINE = re.compile(r"""(?:^|[{,])\s*["']?language["']?\s*:\s*["']?(\w+)""", re.MULTILINE)


def guess_language(text: str) -> str:
    """
    The language of the config, also if the file has formatting errors.
    """
    match = _LANGUAGE_LINE.search(text)
    return match.group(1) if match and match.group(1) in LANGUAGES else DEFAULT_LANGUAGE


class ConfigLines:
    """
    The lines of all settings of a config file, YAML or JSON.
    """

    def __init__(self, text: str = "") -> None:
        self._lines: dict[tuple[str | int, ...], int] = {}
        # (setting, line of the first one, line of the last one, which counts)
        self.duplicates: list[tuple[tuple[str | int, ...], int, int]] = []
        try:
            root = yaml.compose(text, Loader=yaml.SafeLoader)
        except yaml.YAMLError:   # JSON that YAML does not understand, e.g. with tabs
            root = None
        if root is not None:
            self._read(root, (), frozenset())

    def _read(self, node: yaml.Node, path: tuple[str | int, ...], parents: frozenset[int]) -> None:
        if id(node) in parents:   # an anchor that contains itself
            return
        parents |= {id(node)}
        if isinstance(node, yaml.MappingNode):
            seen: dict[str, int] = {}
            for key, value in node.value:
                name, line = str(key.value), key.start_mark.line + 1
                if name in seen and name != "<<":
                    self.duplicates.append(((*path, name), seen[name], line))
                seen[name] = line
                self._lines[(*path, name)] = line
                self._read(value, (*path, name), parents)
        elif isinstance(node, yaml.SequenceNode):
            for index, value in enumerate(node.value):
                self._lines[(*path, index)] = value.start_mark.line + 1
                self._read(value, (*path, index), parents)

    def find(self, path: tuple[str | int, ...]) -> int | None:
        """
        The line of a setting, or of the closest block around it. None if there is none.
        """
        path = tuple(part if isinstance(part, int) else str(part) for part in path)
        while path:
            if path in self._lines:
                return self._lines[path]
            path = path[:-1]
        return None
