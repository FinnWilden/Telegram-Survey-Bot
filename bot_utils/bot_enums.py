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
from enum import Enum


class SurveyType(Enum):
    """
    Enum for the different survey types: the sections 'start', 'daily' and 'end' of 'surveys'.

    SUBSCRIBE stands for the start surveys and is also the message type of the subscription
    questions (wake-up time, condition, time zone).
    """
    SUBSCRIBE = 1
    DAILY = 2
    END = 3


class DeliveryState(Enum):
    """
    What happened to a planned survey date or reminder of a participant. Only open ones are sent,
    so nothing is sent twice after a restart or when sending is tried again.
    """
    OPEN = "open"        # still to be sent
    SENT = "sent"
    MISSED = "missed"    # could not be sent within 'maxSendDelayMinutes'
    FAILED = "failed"    # Telegram refused the message, e.g. because the bot is blocked
    SKIPPED = "skipped"  # was already over when the participant subscribed
    CANCELLED = "cancelled"  # the participant unsubscribed before
    WITHHELD = "withheld"    # nothing is sent on purpose: result of a randomisation (send_or_skip)
    UNKNOWN = "unknown"  # was over before the bot recorded the state (older versions)
