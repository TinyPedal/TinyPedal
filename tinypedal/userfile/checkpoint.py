#  TinyPedal is an open-source overlay application for racing simulation.
#  Copyright (C) 2022-2026 TinyPedal developers, see contributors.md file
#
#  This file is part of TinyPedal.
#
#  This program is free software: you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation, either version 3 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""
Checkpoint file function
"""

from __future__ import annotations

import logging
import os
from typing import Iterable

from ..constant import FILE
from .track_notes import (
    COLUMN_CHECKPOINT,
    COLUMN_DISTANCE,
    HEADER_CHECKPOINTS,
    load_notes_file,
)

logger = logging.getLogger(__name__)


def split_checkpoints(
    checkpoints: Iterable[tuple[float, str]], track_length: float = 0.0, decimals: int = 2
) -> tuple[tuple[float, ...], tuple[str, ...]]:
    """Sort checkpoints by position, remove duplicates & negative values

    Checkpoint at start line (zero) or beyond track length is set at finish line (track length),
    as start line is only crossed at end of lap.

    Returns:
        Checkpoint positions, and checkpoint names (same order as positions).
    """
    temp = {}
    for pos, name in checkpoints:
        if pos >= 0:
            if track_length > 0 and (pos == 0 or pos > track_length):
                pos = track_length
            temp.setdefault(round(pos, decimals), name)
    positions = tuple(sorted(temp))
    return positions, tuple(temp[pos] for pos in positions)


def load_checkpoints_file(
    filepath: str, filename: str, track_length: float = 0.0, extension: str = FILE.EXT_TPCP
) -> tuple[tuple[float, ...], tuple[str, ...]]:
    """Load checkpoints file (*.tpcp)

    File format: TinyPedal notes file with "distance" (meters) & "checkpoint" (name) columns.

    Returns:
        Checkpoint positions & names, empty if file not found or invalid.
    """
    if not filename or not os.path.exists(f"{filepath}{filename}{extension}"):
        logger.info("MISSING: checkpoints (%s) data", extension)
        return (), ()
    notes_parsed = load_notes_file(filepath, filename, HEADER_CHECKPOINTS, extension=extension)
    if notes_parsed is None:
        return (), ()
    return split_checkpoints(
        ((note[COLUMN_DISTANCE], note.get(COLUMN_CHECKPOINT, "")) for note in notes_parsed[0]),
        track_length,
    )
