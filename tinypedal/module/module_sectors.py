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
Sectors module
"""

from __future__ import annotations

from bisect import bisect_right

from .. import api, minfo, realtime_state
from .. import calculation as calc
from ..constant import DATA
from ..decorator import generator_init
from ..module_info import CheckpointInfo, SectorData
from ..userfile.checkpoint import (
    default_checkpoints,
    load_checkpoint_best_file,
    load_checkpoints_file,
    save_checkpoint_best_file,
    sort_checkpoints,
)
from ..userfile.sector_best import load_sector_best_file, save_sector_best_file
from ..validator import is_same_session, valid_sectors
from ._base import DataModule

TRACE_DEFAULT = ((0.0, 0.0, 0.0),)  # checkpoint trace: distance, lap time, speed
MAX_POSITION_STEP = 100  # max position change (meters) per update, beyond is teleporting


class Realtime(DataModule):
    """Sectors data"""

    __slots__ = ()

    def update_data(self):
        """Update module data"""
        _event_wait = self._event.wait
        reset = False
        vehicle_resets = None
        update_interval = self.idle_interval

        gen_record_sectors = record_sectors(
            output_session=minfo.sectors.sessionBest,
            output_alltime=minfo.sectors.allTimeBest,
            filepath=self.cfg.path.sector_best,
        )
        gen_checkpoint = calc_checkpoint(
            output=minfo.checkpoint,
            filepath_best=self.cfg.path.checkpoint_best,
            filepath_checkpoints=self.cfg.path.checkpoints,
            min_record_distance=max(self.mcfg["minimum_checkpoint_record_distance"], 0.1),
        )

        while not _event_wait(update_interval):
            if realtime_state.active or vehicle_resets != realtime_state.resets:
                vehicle_resets = realtime_state.resets

                if not reset:
                    reset = True
                    update_interval = self.active_interval

                # Run calculation
                gen_record_sectors.send(vehicle_resets)
                gen_checkpoint.send(vehicle_resets)

            else:
                if reset:
                    reset = False
                    update_interval = self.idle_interval


@generator_init
def record_sectors(output_session: SectorData, output_alltime: SectorData, filepath: str):
    """Record sectors data"""
    last_reset = None  # reset check
    delayed_save = False

    last_sector_idx = -1  # previous recorded sector index value
    combo_name = ""
    session_id = (-1, -1, -1)

    while True:
        reset = yield None

        # Reset
        if last_reset != reset:
            # Save data
            if delayed_save:
                save_sector_best_file(
                    filepath=filepath,
                    filename=combo_name,
                    session_id=session_id,
                    session_best_tb=output_session.sectorBestTB,
                    session_best_pb=output_session.sectorBestPB,
                    alltime_best_tb=output_alltime.sectorBestTB,
                    alltime_best_pb=output_alltime.sectorBestPB,
                )
                delayed_save = False

            # Delay reset until driving
            if not realtime_state.active:
                continue
            last_reset = reset

            # Load data
            output_session.reset()
            output_alltime.reset()
            combo_name = api.read.session.combo_name()
            session_id = api.read.session.identifier()
            (
                output_session.sectorBestTB[:],
                output_session.sectorBestPB[:],
                output_alltime.sectorBestTB[:],
                output_alltime.sectorBestPB[:],
            ) = load_sector_best_file(
                filepath=filepath,
                filename=combo_name,
                session_id=session_id,
                defaults=(DATA.MAX_SECONDS, DATA.MAX_SECONDS, DATA.MAX_SECONDS),
            )

        # Update previous & best sector time
        sector_idx = api.read.lap.sector_index()
        if last_sector_idx != sector_idx:
            last_sector_time = api.read.timing.last_sector()

            # Session sectors
            calc_sector_time(output_session, last_sector_time, sector_idx, last_sector_idx)

            # All time sectors
            calc_sector_time(output_alltime, last_sector_time, sector_idx, last_sector_idx)

            last_sector_idx = sector_idx

            # Save if recorded new valid data
            if not delayed_save and last_sector_idx == sector_idx:
                delayed_save = valid_sectors(output_alltime.sectorPrev)


def calc_sector_time(output: SectorData, last_sector_time: float, sector_idx: int, last_sector_idx: int):
    """Calculate sector time"""
    if last_sector_idx < 0:
        output.sectorIndex = sector_idx
        return

    no_delta_sector = None
    prev_s = output.sectorPrev
    delta_s_tb = output.deltaSectorBestTB
    delta_s_pb = output.deltaSectorBestPB
    best_s_tb = output.sectorBestTB
    best_s_pb = output.sectorBestPB

    if 0 < last_sector_time < DATA.MAX_SECONDS:
        prev_s[last_sector_idx] = last_sector_time

        # Update deltabest sector PB
        if valid_sectors(best_s_pb[last_sector_idx]):
            delta_s_pb[last_sector_idx] = prev_s[last_sector_idx] - best_s_pb[last_sector_idx]

        # Update deltabest sector TB
        if valid_sectors(best_s_tb[last_sector_idx]):
            delta_s_tb[last_sector_idx] = prev_s[last_sector_idx] - best_s_tb[last_sector_idx]
            no_delta_sector = False
        else:
            no_delta_sector = True

        # Save best sector time
        if prev_s[last_sector_idx] < best_s_tb[last_sector_idx]:
            best_s_tb[last_sector_idx] = prev_s[last_sector_idx]

        # Save sector time from personal best laptime
        if sector_idx == 0 and valid_sectors(prev_s) and sum(prev_s) < sum(best_s_pb):
            best_s_pb[:] = prev_s
    else:
        prev_s[last_sector_idx] = DATA.MAX_SECONDS
        delta_s_tb[last_sector_idx] = 0.0
        delta_s_pb[last_sector_idx] = 0.0

    # Output sectors data
    output.sectorIndex = sector_idx
    if no_delta_sector is not None:
        output.noDeltaSector = no_delta_sector


@generator_init
def calc_checkpoint(
    output: CheckpointInfo,
    filepath_best: str,
    filepath_checkpoints: str,
    min_record_distance: float,
):
    """Calculate checkpoint data

    Records current lap trace (distance, lap time, speed),
    keeps all-time best, session best, stint best & last lap trace as reference,
    and compares against reference when crossing each checkpoint.
    """
    last_reset = None  # reset check

    last_session_id = ("", -1, -1, -1)
    trace_session = TRACE_DEFAULT
    laptime_session_best = 0.0
    trace_stint = TRACE_DEFAULT
    laptime_stint_best = 0.0
    trace_prev = TRACE_DEFAULT  # last valid lap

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
                trace_stint = TRACE_DEFAULT
                laptime_stint_best = 0.0
                trace_prev = TRACE_DEFAULT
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
            checkpoints_file = load_checkpoints_file(
                filepath=filepath_checkpoints,
                filename=track_name,
            )
            output.trackName = track_name
            output.isDefault = checkpoints_file is None
            if output.isDefault:
                output.positions = default_checkpoints((), (), track_length)
                output.names = ()
            else:
                output.positions, output.names = checkpoints_file
            last_default_source = None  # track map & track length check
            last_sector = -1  # last sector index, for learning default sector checkpoints
            output.index = -1
            output.hasBest = laptime_best > 0
            output.hasSession = laptime_session_best > 0
            output.hasStint = laptime_stint_best > 0
            output.hasLast = len(trace_prev) > 1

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

        # Reset stint best if in pit and stopped
        if in_pits and output.hasStint and speed < 0.1:
            trace_stint = TRACE_DEFAULT
            laptime_stint_best = 0.0
            output.hasStint = False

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

        references = trace_best, trace_session, trace_stint, trace_prev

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
                    speed_last_pos, references, recording,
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
                        speed_checkpoint, references, recording,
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
                # Update stint best
                if not output.hasStint or laptime_stint_best > laptime_last:
                    laptime_stint_best = laptime_last
                    trace_stint = trace_last
                    output.hasStint = True
                # Update last lap
                trace_prev = trace_last
                output.hasLast = True
                validating = 0.0


def update_crossing(
    output: CheckpointInfo,
    index: int,
    position: float,
    laptime: float,
    speed: float,
    references: tuple[tuple, tuple, tuple, tuple],
    valid: bool,
):
    """Update checkpoint crossing output

    Args:
        references: all-time best, session best, stint best, last lap trace.

    Crossing is only valid (comparable) if current lap started from start line,
    for example, out lap from pit or teleported lap is not comparable.
    """
    trace_best, trace_session, trace_stint, trace_last = references
    if output.hasBest:
        output.deltaTimeBest, output.deltaSpeedBest = calc_delta(
            trace_best, position, laptime, speed)
    if output.hasSession:
        output.deltaTimeSession, output.deltaSpeedSession = calc_delta(
            trace_session, position, laptime, speed)
    if output.hasStint:
        output.deltaTimeStint, output.deltaSpeedStint = calc_delta(
            trace_stint, position, laptime, speed)
    if output.hasLast:
        output.deltaTimeLast, output.deltaSpeedLast = calc_delta(
            trace_last, position, laptime, speed)
    output.crossedValid = valid
    output.index = index
    output.crossedElapsed = api.read.timing.elapsed()
    output.crossedCount += 1


def calc_delta(trace: tuple, position: float, laptime: float, speed: float) -> tuple[float, float]:
    """Calculate time & speed delta against reference trace at position"""
    return (
        calc.delta_telemetry(trace, position, laptime, True, 0, 1),
        calc.delta_telemetry(trace, position, speed, True, 0, 2),
    )
