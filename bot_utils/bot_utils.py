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
"""
from dataclasses import dataclass
from datetime import time
from typing import Callable, List, Optional, Sequence, TypeVar

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

T = TypeVar("T")
R = TypeVar("R")

def destruct_tuple(f: Callable[..., R]) -> Callable[[tuple], R]:
    """
    Helper function to use functions on tuple elements.
    """
    return lambda args: f(*args)


@dataclass
class TimeSettings:
    """
    Settings for time-based survey scheduling.
    """
    wakeup_time: time
    delays_minutes_after_wakeup: list[int]   # one entry per survey of the day

class KeyboardBuilder:
    """
    Utility class for building Telegram inline keyboards.
    """

    @staticmethod
    def generate_link_markup(url: str) -> InlineKeyboardMarkup:
        """
        Generate an InlineKeyboardMarkup with one survey start button.
        """
        return InlineKeyboardMarkup(
            KeyboardBuilder.build_menu(
                [InlineKeyboardButton(text="Start", url=url)],
                n_cols=1,
            )
        )

    @staticmethod
    def build_menu(
        buttons: Sequence[InlineKeyboardButton],
        n_cols: int,
        header_buttons: Optional[Sequence[InlineKeyboardButton]] = None,
        footer_buttons: Optional[Sequence[InlineKeyboardButton]] = None,
    ) -> List[List[InlineKeyboardButton]]:
        """
        Build a two-dimensional button layout for InlineKeyboardMarkup.
        """
        if n_cols < 1:
            raise ValueError("n_cols must be at least 1")

        menu = [list(buttons[i:i + n_cols]) for i in range(0, len(buttons), n_cols)]

        if header_buttons:
            menu.insert(0, list(header_buttons))

        if footer_buttons:
            menu.append(list(footer_buttons))

        return menu

    @staticmethod
    def generate_choice_markup(choices: dict[str, str]) -> InlineKeyboardMarkup:
        """
        Buttons next to each other, one per choice.

        :param choices: the data of each button and its text
        """
        return InlineKeyboardMarkup(
            [[InlineKeyboardButton(text=text, callback_data=data) for data, text in choices.items()]])

    @staticmethod
    def generate_weekday_markup(names: Sequence[str], chosen: Sequence[int], done: str,
                                prefix: str) -> InlineKeyboardMarkup:
        """
        Buttons to choose weekdays: one per day, with a check mark if it is chosen, and one to finish.

        :param names: the names of the weekdays from Monday to Sunday
        :param chosen: the chosen weekdays (0 = Monday)
        :param done: the text of the button that finishes the choice
        :param prefix: the data of a button is this text and the number of the day or "done"
        """
        buttons = [
            InlineKeyboardButton(text=f"✅ {name}" if day in chosen else name, callback_data=f"{prefix}{day}")
            for day, name in enumerate(names)
        ]
        return InlineKeyboardMarkup(KeyboardBuilder.build_menu(
            buttons, n_cols=4, footer_buttons=[InlineKeyboardButton(text=done, callback_data=f"{prefix}done")]))
