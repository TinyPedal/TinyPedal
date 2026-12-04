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

from ..constant import FILE
from .track_notes import (
    COLUMN_CHECKPOINT,
    COLUMN_DISTANCE,
    HEADER_CHECKPOINTS,
    NOTESTYPE_CHECKPOINT,
    load_notes_file,
    parse_csv_notes_only,
)


def load_checkpoints_file(
    filepath: str,
    filename: str,
    track_length: float = 0.0,
    default_splits: int = 0,
) -> tuple[tuple[float, ...], tuple[str, ...]]:
    """Load checkpoints file (*.tpcp)

    File format: TinyPedal notes file with "distance" (meters) & "checkpoint" (name) columns.

    Checkpoint at start (zero) or finish (beyond track length) line is discarded.

    Returns:
        Checkpoint positions, checkpoint names, empty if file not found or invalid.
    """
    positions = ()
    names = ()
    notes_parsed = load_notes_file(
        filepath=filepath,
        filename=filename,
        table_header=HEADER_CHECKPOINTS,
        parser=parse_csv_notes_only,
        extension=FILE.EXT_TPCP,
        notes_type=NOTESTYPE_CHECKPOINT,
    )
    # Verify & sort checkpoints
    if notes_parsed is not None:
        checkpoints = sorted(
            (distance, note.get(COLUMN_CHECKPOINT, ""))
            for note in notes_parsed
            if 0 < (distance := note[COLUMN_DISTANCE]) < track_length
        )
        if checkpoints:  # check if contains valid data
            return tuple(zip(*checkpoints))
    # Auto split if not exist
    if default_splits > 0:
        default_splits += 1
        split_length = track_length / default_splits
        if split_length > 0:
            positions = tuple(split_length * index for index in range(1, default_splits))
            names = ("",) * len(positions)
    return positions, names