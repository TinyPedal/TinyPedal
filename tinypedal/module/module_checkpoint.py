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
Checkpoint module
"""

from __future__ import annotations

from bisect import bisect_right

from .. import api, minfo, realtime_state
from .. import calculation as calc
from ..decorator import generator_init
from ..module_info import CheckpointInfo
from ..userfile.checkpoint import (
    default_checkpoints,
    load_checkpoint_best_file,
    load_checkpoints_file,
    save_checkpoint_best_file,
    sort_checkpoints,
)
from ..validator import is_same_session
from ._base import DataModule

TRACE_DEFAULT = ((0.0, 0.0, 0.0),)  # distance, lap time, speed
MAX_POSITION_STEP = 100  # max position change (meters) per update, beyond is teleporting


class Realtime(DataModule):
    """Checkpoint data"""

    __slots__ = ()

    def update_data(self):
        """Update module data"""
        _event_wait = self._event.wait
        reset = False
        update_interval = self.idle_interval

        gen_checkpoint = calc_checkpoint(
            output=minfo.checkpoint,
            filepath_best=self.cfg.path.checkpoint_best,
            filepath_checkpoints=self.cfg.path.checkpoints,
            min_record_distance=max(self.mcfg["minimum_record_distance"], 0.1),
        )

        while not _event_wait(update_interval):
            if realtime_state.active:

                if not reset:
                    reset = True
                    update_interval = self.active_interval

                gen_checkpoint.send(realtime_state.resets)

            else:
                if reset:
                    reset = False
                    update_interval = self.idle_interval


@generator_init
def calc_checkpoint(
    output: CheckpointInfo,
    filepath_best: str,
    filepath_checkpoints: str,
    min_record_distance: float,
):
    """Calculate checkpoint data

    Records current lap trace (distance, lap time, speed),
    keeps session best & all-time best lap trace as reference,
    and compares against reference when crossing each checkpoint.
    """
    last_reset = None  # reset check

    last_session_id = ("", -1, -1, -1)
    trace_session = TRACE_DEFAULT
    laptime_session_best = 0.0

    while True:
        reset = yield None

        # Reset
        if last_reset != reset:
            # Delay reset until driving
            if not realtime_state.active:
                continue
            last_reset = reset

            combo_name = api.read.session.combo_name()
            track_name = api.read.session.track_name()
            session_id = api.read.session.identifier()

            # Reset session best if not same session
            if not is_same_session(combo_name, session_id, last_session_id):
                trace_session = TRACE_DEFAULT
                laptime_session_best = 0.0
                last_session_id = (combo_name, *session_id)

            # Load all-time best trace
            trace_best = load_checkpoint_best_file(
                filepath=filepath_best,
                filename=combo_name,
                defaults=TRACE_DEFAULT,
            )
            laptime_best = trace_best[-1][1] if len(trace_best) > 1 else 0.0

            # Load checkpoint positions, use default sector checkpoints if no file
            track_length = api.read.lap.track_length()
            positions_file = load_checkpoints_file(
                filepath=filepath_checkpoints,
                filename=track_name,
            )
            output.trackName = track_name
            output.isDefault = positions_file is None
            if output.isDefault:
                output.positions = default_checkpoints((), (), track_length)
            else:
                output.positions = positions_file
            last_default_source = None  # track map & track length check
            last_sector = -1  # last sector index, for learning default sector checkpoints
            output.index = -1
            output.hasBest = laptime_best > 0
            output.hasSession = laptime_session_best > 0

            # Recording
            recording = False
            validating = 0.0
            is_pit_lap = 0
            trace_raw = []  # current lap trace
            trace_last = TRACE_DEFAULT  # last completed lap trace
            last_lap_number = -1
            pos_recorded = 0.0  # last recorded position

            # Crossing
            positions = ()
            next_index = 0  # next checkpoint index
            pos_last = -1.0  # last position
            laptime_last_pos = 0.0  # lap time at last position
            speed_last_pos = 0.0  # speed at last position

        # Read telemetry
        lap_number = api.read.lap.completed()
        laptime_curr = api.read.timing.current_laptime()
        pos_curr = api.read.lap.distance()
        speed = api.read.vehicle.speed()
        in_pits = api.read.vehicle.in_pits()
        is_pit_lap |= in_pits
        track_length = api.read.lap.track_length()

        # Default sector checkpoints (S1, S2, finish line)
        if output.isDefault:
            # From track map sector marks
            default_source = (minfo.mapping.lastModified, track_length)
            if last_default_source != default_source:
                last_default_source = default_source
                output.positions = default_checkpoints(
                    minfo.mapping.elevations, minfo.mapping.sectors, track_length)
            # Learn from sector change if track map not available
            sector = api.read.lap.sector_index()
            if last_sector != sector:
                if (
                    not minfo.mapping.sectors
                    and last_sector == sector - 1 > -1
                    and 0 < pos_curr < track_length
                    and len(output.positions) < 3
                    and not any(abs(pos - pos_curr) < 50 for pos in output.positions)
                ):
                    output.positions = sort_checkpoints((*output.positions, pos_curr))
                last_sector = sector

        # Finish line crossing (lap distance wrapped to start)
        if (
            0 <= pos_curr < MAX_POSITION_STEP
            and pos_last > track_length - MAX_POSITION_STEP > 0
        ):
            avg_speed = max((speed + speed_last_pos) * 0.5, 1.0)
            while (
                next_index < len(positions)
                and pos_last < positions[next_index] <= track_length + 1
            ):
                pos_checkpoint = positions[next_index]
                laptime_checkpoint = laptime_last_pos + (pos_checkpoint - pos_last) / avg_speed
                update_crossing(
                    output, next_index, pos_checkpoint, laptime_checkpoint,
                    speed_last_pos, trace_best, trace_session, recording,
                )
                next_index += 1
            pos_last = 0.0
            laptime_last_pos = 0.0
            speed_last_pos = speed
            next_index = bisect_right(positions, 0.0)

        # Lap start detection
        if last_lap_number != lap_number and 0 < pos_curr < 200:
            if (
                recording
                and not is_pit_lap
                and last_lap_number < lap_number
                and len(trace_raw) >= 10
            ):
                trace_last = tuple(trace_raw)
                validating = api.read.timing.elapsed()
            trace_raw = [(pos_curr, laptime_curr, speed)]
            pos_recorded = pos_curr
            recording = True
            is_pit_lap = in_pits
            last_lap_number = lap_number
            # Reset crossing for new lap, start from line (0m, 0s)
            pos_last = 0.0
            laptime_last_pos = 0.0
            speed_last_pos = speed
            next_index = bisect_right(positions, 0.0)

        # Checkpoint positions changed (from hotkey or editor)
        if positions is not output.positions:
            positions = output.positions
            next_index = bisect_right(positions, max(pos_last, 0))

        # Update if position value is different & positive
        if 0 <= pos_curr != pos_last:
            pos_step = pos_curr - pos_last
            if pos_last < 0 or not 0 < pos_step < MAX_POSITION_STEP:
                # Teleporting or going backward, resync next checkpoint
                next_index = bisect_right(positions, pos_curr)
                if recording and pos_step > 0:
                    recording = False  # discard teleported lap
            else:
                # Checkpoint crossing
                while next_index < len(positions) and positions[next_index] <= pos_curr:
                    pos_checkpoint = positions[next_index]
                    laptime_checkpoint = calc.linear_interp(
                        pos_checkpoint, pos_last, laptime_last_pos, pos_curr, laptime_curr)
                    speed_checkpoint = calc.linear_interp(
                        pos_checkpoint, pos_last, speed_last_pos, pos_curr, speed)
                    update_crossing(
                        output, next_index, pos_checkpoint, laptime_checkpoint,
                        speed_checkpoint, trace_best, trace_session, recording,
                    )
                    next_index += 1

                # Record trace
                if recording and pos_curr - pos_recorded >= min_record_distance:
                    trace_raw.append((pos_curr, laptime_curr, speed))
                    pos_recorded = pos_curr

            pos_last = pos_curr
            laptime_last_pos = laptime_curr
            speed_last_pos = speed

        # Validating 1s after passing finish line
        if validating:
            timer = api.read.timing.elapsed() - validating
            laptime_last = api.read.timing.last_laptime()
            if timer > 8 or timer < 0:  # switch off after 8s
                validating = 0.0
            elif timer > 1 and laptime_last > 0:  # is valid laptime
                # Set end value at finish line
                trace_last += ((
                    max(track_length, trace_last[-1][0] + 1),
                    laptime_last,
                    trace_last[-1][2],
                ),)
                # Update all-time best
                if not output.hasBest or laptime_best > laptime_last:
                    laptime_best = laptime_last
                    trace_best = trace_last
                    output.hasBest = True
                    save_checkpoint_best_file(
                        filepath=filepath_best,
                        filename=combo_name,
                        dataset=trace_best,
                    )
                # Update session best
                if not output.hasSession or laptime_session_best > laptime_last:
                    laptime_session_best = laptime_last
                    trace_session = trace_last
                    output.hasSession = True
                validating = 0.0


def update_crossing(
    output: CheckpointInfo,
    index: int,
    position: float,
    laptime: float,
    speed: float,
    trace_best: tuple,
    trace_session: tuple,
    valid: bool,
):
    """Update checkpoint crossing output

    Crossing is only valid (comparable) if current lap started from start line,
    for example, out lap from pit or teleported lap is not comparable.
    """
    if output.hasBest:
        output.deltaTimeBest = calc.delta_telemetry(trace_best, position, laptime, True, 0, 1)
        output.deltaSpeedBest = calc.delta_telemetry(trace_best, position, speed, True, 0, 2)
    if output.hasSession:
        output.deltaTimeSession = calc.delta_telemetry(trace_session, position, laptime, True, 0, 1)
        output.deltaSpeedSession = calc.delta_telemetry(trace_session, position, speed, True, 0, 2)
    output.crossedValid = valid
    output.index = index
    output.crossedElapsed = api.read.timing.elapsed()
    output.crossedCount += 1
