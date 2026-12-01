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

import csv
import logging
import os
from typing import Iterable, Sequence

from ..constant import FILE
from ..validator import invalid_save_name, valid_delta_set
from .track_notes import (
    COLUMN_CHECKPOINT,
    COLUMN_DISTANCE,
    HEADER_CHECKPOINTS,
    load_notes_file,
)

logger = logging.getLogger(__name__)


def sort_checkpoints(positions: Iterable[float], decimals: int = 2) -> tuple[float, ...]:
    """Sort checkpoint positions, remove duplicates & negative values"""
    return tuple(sorted({round(pos, decimals) for pos in positions if pos >= 0}))


def default_checkpoints(
    elevations: Sequence[Sequence[float]], sectors: Sequence[int], track_length: float
) -> tuple[float, ...]:
    """Default checkpoint positions at each sector mark (S1, S2, finish line)

    Args:
        elevations: track map distance,elevation list.
        sectors: track map sector node index list (S1, S2 end).
        track_length: track length (meters), used as finish line position.
    """
    positions = []
    if len(sectors) == 2 and len(elevations) > max(sectors):
        positions.extend(elevations[index][0] for index in sectors)
    if track_length > 0:
        positions.append(track_length)
    return sort_checkpoints(positions)


def split_checkpoints(
    checkpoints: Iterable[tuple[float, str]], decimals: int = 2
) -> tuple[tuple[float, ...], tuple[str, ...]]:
    """Sort checkpoints by position, remove duplicates & negative values

    Returns:
        Checkpoint positions, and checkpoint names (same order as positions).
    """
    temp = {}
    for pos, name in checkpoints:
        if pos >= 0:
            temp.setdefault(round(pos, decimals), name)
    positions = tuple(sorted(temp))
    return positions, tuple(temp[pos] for pos in positions)


def load_checkpoints_file(
    filepath: str, filename: str, extension: str = FILE.EXT_TPCP
) -> tuple[tuple[float, ...], tuple[str, ...]] | None:
    """Load checkpoints file (*.tpcp)

    File format: TinyPedal notes file with "distance" (meters) & "checkpoint" (name) columns.

    Returns:
        Checkpoint positions & names, or None if file not found (use default checkpoints).
    """
    if not os.path.exists(f"{filepath}{filename}{extension}"):
        logger.info("MISSING: checkpoints (%s) data, use default", extension)
        return None
    notes_parsed = load_notes_file(filepath, filename, HEADER_CHECKPOINTS, extension=extension)
    if notes_parsed is None:
        return (), ()
    return split_checkpoints(
        (note[COLUMN_DISTANCE], note.get(COLUMN_CHECKPOINT, "")) for note in notes_parsed[0]
    )


def load_checkpoint_best_file(
    filepath: str, filename: str, defaults: tuple, extension: str = FILE.EXT_CHECKPOINT
) -> tuple:
    """Load checkpoint best lap trace file (*.checkpoint)

    File format: CSV rows of (distance, lap time, speed).
    """
    try:
        with open(f"{filepath}{filename}{extension}", newline="", encoding="utf-8") as csvfile:
            data_reader = csv.reader(csvfile, quoting=csv.QUOTE_NONNUMERIC)
            temp_list = tuple(tuple(data) for data in data_reader)
        # Validate data
        if any(len(data) < 3 for data in temp_list):
            raise ValueError
        return valid_delta_set(temp_list)
    except FileNotFoundError:
        logger.info("MISSING: checkpoint best (%s) data", extension)
    except (IndexError, ValueError, TypeError):
        logger.info("MISSING: invalid checkpoint best (%s) data", extension)
    return defaults


def save_checkpoint_best_file(
    filepath: str, filename: str, dataset: tuple, extension: str = FILE.EXT_CHECKPOINT
) -> None:
    """Save checkpoint best lap trace file (*.checkpoint)"""
    if len(dataset) < 10 or invalid_save_name(filename):
        return
    with open(f"{filepath}{filename}{extension}", "w", newline="", encoding="utf-8") as csvfile:
        data_writer = csv.writer(csvfile)
        data_writer.writerows(dataset)
        logger.info("USERDATA: %s%s saved", filename, extension)
