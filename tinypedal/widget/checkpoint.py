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
Checkpoint Widget
"""

from __future__ import annotations

from bisect import bisect_right
from collections import deque

from .. import api, minfo
from .. import calculation as calc
from ..units import set_unit_speed
from ._base import Overlay

MAX_POSITION_STEP = 100  # max position change (meters) per update, beyond is teleporting
SPEED_SAMPLES = 2  # position samples on each side of checkpoint for average speed


class Realtime(Overlay):
    """Draw widget"""

    def __init__(self, config, widget_name):
        # Assign base setting
        super().__init__(config, widget_name)
        layout = self.set_grid_layout(gap=self.wcfg["bar_gap"])
        self.set_primary_layout(layout=layout)

        # Config font
        font = self.config_font(
            self.wcfg["font_name"],
            self.wcfg["font_size"],
            self.wcfg["font_weight"],
        )
        self.setFont(font)
        font_m = self.get_font_metrics(font)

        # Config variable
        bar_padx = self.set_padding(self.wcfg["font_size"], self.wcfg["bar_padding"])
        self.display_duration = self.wcfg["display_duration"]
        self.unit_speed = set_unit_speed(self.cfg.units["speed_unit"])
        self.time_decimals = max(int(self.wcfg["time_delta_decimal_places"]), 0)
        self.speed_decimals = max(int(self.wcfg["speed_delta_decimal_places"]), 0)
        self.index_prefix = self.wcfg["checkpoint_index_prefix"]
        self.time_prefix = self.wcfg["time_delta_prefix"]
        self.speed_prefix = self.wcfg["speed_delta_prefix"]

        self.reference_source = f"delta{self.wcfg['checkpoint_reference_lap']}Data"

        # Delta style (fg, bg): 0 gain, 1 loss, 2 no reference
        self.time_color = self.set_delta_color("time")
        self.speed_color = self.set_delta_color("speed")

        # Checkpoint index
        if self.wcfg["show_checkpoint_index"]:
            text_index = f"{self.index_prefix}0/0"
            self.bar_index = self.set_rawtext(
                text=text_index,
                width=font_m.width * (len(text_index) + 2) + bar_padx,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.wcfg["font_color_checkpoint_index"],
                bg_color=self.wcfg["background_color_checkpoint_index"],
            )
            self.set_primary_orient(
                target=self.bar_index,
                column=self.wcfg["display_order_checkpoint_index"],
            )

        # Checkpoint name
        if self.wcfg["show_checkpoint_name"]:
            self.name_width = max(int(self.wcfg["checkpoint_name_width"]), 1)
            self.bar_name = self.set_rawtext(
                width=font_m.width * self.name_width + bar_padx,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.wcfg["font_color_checkpoint_name"],
                bg_color=self.wcfg["background_color_checkpoint_name"],
            )
            self.set_primary_orient(
                target=self.bar_name,
                column=self.wcfg["display_order_checkpoint_name"],
            )

        # Time delta
        if self.wcfg["show_time_delta"]:
            text_time = self.format_time(0, True)
            self.bar_time = self.set_rawtext(
                text=text_time,
                width=font_m.width * (len(text_time) + 1) + bar_padx,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.time_color[2][0],
                bg_color=self.time_color[2][1],
            )
            self.set_primary_orient(
                target=self.bar_time,
                column=self.wcfg["display_order_time_delta"],
            )

        # Speed delta
        if self.wcfg["show_speed_delta"]:
            text_speed = self.format_speed(0, True)
            self.bar_speed = self.set_rawtext(
                text=text_speed,
                width=font_m.width * (len(text_speed) + 2) + bar_padx,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.speed_color[2][0],
                bg_color=self.speed_color[2][1],
            )
            self.set_primary_orient(
                target=self.bar_speed,
                column=self.wcfg["display_order_speed_delta"],
            )

        # Checkpoint data
        self.positions = ()  # checkpoint positions of current track
        self.next_index = 0  # next checkpoint index
        self.last_pos = -1.0  # last position, -1 if not synced
        self.lap_offset = 0.0  # total distance at start line of current lap
        self.lap_valid = False  # whether current lap started from start line
        self.lap_start = 0.0  # elapsed time at start line of current lap
        self.samples = deque(maxlen=SPEED_SAMPLES + 1)  # recent (distance, elapsed, lap time)
        self.pending = None  # crossed checkpoint, waiting for next sample to calculate speed
        self.crossed_elapsed = -1.0  # elapsed time at last crossing, -1 if none

        # Last data
        self.last_auto_hide = False

    def timerEvent(self, event):
        """Update when vehicle on track"""
        in_garage = api.read.vehicle.in_garage()  # always show in garage, for positioning

        # Reset next checkpoint if checkpoints changed
        positions = minfo.checkpoint.positions
        if self.positions is not positions:
            self.positions = positions
            self.next_index = bisect_right(positions, max(self.last_pos, 0))
            self.pending = None

        # Auto hide if no checkpoints available
        if not positions:
            self.update_auto_hide(
                not in_garage and self.wcfg["enable_auto_hide_if_not_available"])
            return

        # Update only if position changed
        pos_curr = api.read.lap.distance()
        if pos_curr != self.last_pos and pos_curr >= 0:
            self.update_position(pos_curr)

        # Auto hide after display duration
        if in_garage or self.display_duration <= 0:
            self.update_auto_hide(False)
        else:
            elapsed = api.read.timing.elapsed() - self.crossed_elapsed
            self.update_auto_hide(
                self.crossed_elapsed < 0 or not 0 <= elapsed <= self.display_duration)

    # Checkpoint methods
    def update_position(self, pos_curr: float):
        """Update position sample, check crossing against next checkpoint only"""
        track_length = api.read.lap.track_length()
        pos_step = pos_curr - self.last_pos
        pos_total = self.lap_offset + pos_curr  # continues over start line
        is_new_lap = pos_step < MAX_POSITION_STEP - track_length < 0  # passed start line
        if is_new_lap:
            pos_step += track_length
            pos_total += track_length
        is_synced = self.last_pos >= 0 and 0 < pos_step < MAX_POSITION_STEP
        self.last_pos = pos_curr

        # Teleporting or going backward, resync next checkpoint
        if not is_synced:
            self.next_index = bisect_right(self.positions, pos_curr)
            self.lap_offset = 0.0
            self.lap_valid = False
            self.pending = None
            self.samples.clear()
            self.samples.append(
                (pos_curr, api.read.timing.elapsed(), api.read.timing.current_laptime()))
            return

        sample = pos_total, api.read.timing.elapsed(), api.read.timing.current_laptime()
        self.samples.append(sample)

        # Output last crossed checkpoint with first sample after crossing
        if self.pending:
            self.update_crossing(sample)

        # Next checkpoint crossing
        if self.next_index < len(self.positions):
            pos_checkpoint = self.lap_offset + self.positions[self.next_index]
            if pos_checkpoint <= sample[0]:
                is_finish = is_new_lap and self.positions[self.next_index] >= track_length
                if is_finish:
                    # Exact lap time from lap start (elapsed time minus current lap time)
                    laptime = sample[1] - sample[2] - self.lap_start
                else:
                    # Lap time at checkpoint, interpolated by elapsed time between samples
                    last_pos, last_elapsed, last_laptime = self.samples[-2]
                    laptime = last_laptime + calc.linear_interp(
                        pos_checkpoint, last_pos, 0.0, sample[0], sample[1] - last_elapsed)
                self.pending = self.next_index, laptime, self.samples[0], self.lap_valid
                self.next_index += 1
                # Reference lap has no sample after finish line, use samples before line
                if is_finish:
                    self.update_crossing(self.samples[-2])

        # New lap started from start line
        if is_new_lap:
            self.lap_offset += track_length
            self.lap_valid = True
            self.lap_start = sample[1] - sample[2]
            self.next_index = 0

    def update_crossing(self, sample: tuple[float, float, float]):
        """Compare crossed checkpoint against reference lap

        Speed is average speed (distance / time) over samples around checkpoint,
        same as reference lap speed, to reduce fluctuation from telemetry update timing.
        """
        index, laptime, first_sample, is_valid = self.pending
        self.pending = None
        time_diff = sample[1] - first_sample[1]
        speed = (sample[0] - first_sample[0]) / time_diff if time_diff > 0 else 0.0
        ref_time, ref_speed = reference_lookup(
            getattr(minfo.delta, self.reference_source), self.positions[index])
        has_reference = is_valid and ref_time > 0

        if self.wcfg["show_checkpoint_index"]:
            self.update_index(self.bar_index, index + 1, len(self.positions))
        if self.wcfg["show_checkpoint_name"]:
            names = minfo.checkpoint.names
            self.update_name(self.bar_name, names[index] if index < len(names) else "")
        if self.wcfg["show_time_delta"]:
            self.update_time(self.bar_time, laptime - ref_time, has_reference)
        if self.wcfg["show_speed_delta"]:
            self.update_speed(self.bar_speed, speed - ref_speed, has_reference and ref_speed > 0)
        self.crossed_elapsed = sample[1]

    # GUI update methods
    def update_index(self, target, index, total):
        """Checkpoint index"""
        data = index, total
        if target.last != data:
            target.last = data
            target.text = f"{self.index_prefix}{index}/{total}"
            target.update()

    def update_name(self, target, data):
        """Checkpoint name"""
        if target.last != data:
            target.last = data
            target.text = data[:self.name_width]
            target.update()

    def update_time(self, target, data, has_reference):
        """Time delta"""
        target.text = self.format_time(data, has_reference)
        target.fg, target.bg = self.time_color[self.color_index(data > 0, has_reference)]
        target.update()

    def update_speed(self, target, data, has_reference):
        """Speed delta"""
        target.text = self.format_speed(data, has_reference)
        target.fg, target.bg = self.speed_color[self.color_index(data < 0, has_reference)]
        target.update()

    def update_auto_hide(self, auto_hide):
        """Auto hide"""
        if self.last_auto_hide != auto_hide:
            self.last_auto_hide = auto_hide
            if self.wcfg["show_checkpoint_index"]:
                self.bar_index.setHidden(auto_hide)
            if self.wcfg["show_checkpoint_name"]:
                self.bar_name.setHidden(auto_hide)
            if self.wcfg["show_time_delta"]:
                self.bar_time.setHidden(auto_hide)
            if self.wcfg["show_speed_delta"]:
                self.bar_speed.setHidden(auto_hide)

    # Additional methods
    def set_delta_color(self, name: str) -> tuple[tuple[str, str], ...]:
        """Set delta color style (fg, bg) for gain, loss, no reference

        Normal style: highlight color as background.
        Swap style: highlight color as font, delta background as background.
        """
        font_color = self.wcfg[f"font_color_{name}_delta"]
        bg_color = self.wcfg[f"background_color_{name}_delta"]
        highlights = (
            self.wcfg[f"background_color_{name}_gain"],
            self.wcfg[f"background_color_{name}_loss"],
            self.wcfg[f"background_color_{name}_no_reference"],
        )
        if self.wcfg[f"{name}_delta_swap_style"]:
            return tuple((color, bg_color) for color in highlights)
        return tuple((font_color, color) for color in highlights)

    @staticmethod
    def color_index(is_loss: bool, has_reference: bool) -> int:
        """Delta color index"""
        if not has_reference:
            return 2
        return int(is_loss)

    def format_time(self, data: float, has_reference: bool) -> str:
        """Format time delta"""
        if not has_reference:
            return f"{self.time_prefix}-{'-' * (self.time_decimals + 2)}"
        return f"{self.time_prefix}{max(min(data, 99.999), -99.999):+.{self.time_decimals}f}"

    def format_speed(self, data: float, has_reference: bool) -> str:
        """Format speed delta"""
        if not has_reference:
            return f"{self.speed_prefix}-{'-' * (self.speed_decimals + 3)}"
        return f"{self.speed_prefix}{max(min(self.unit_speed(data), 999), -999):+.{self.speed_decimals}f}"


def reference_lookup(reference: tuple, position: float) -> tuple[float, float]:
    """Reference lap time & average speed at position, zero if not available

    Args:
        reference: reference lap (distance, lap time) data from Delta module.
            Last row is finish line end value, which is excluded from speed.
    """
    last_index = len(reference) - 1
    if last_index < 2:
        return 0.0, 0.0
    index = calc.binary_search_higher_column(reference, position, 1, last_index)
    lower, higher = reference[index - 1], reference[index]
    ref_time = calc.linear_interp(position, lower[0], lower[1], higher[0], higher[1])
    lower = reference[max(index - SPEED_SAMPLES, 0)]
    higher = reference[min(index + SPEED_SAMPLES - 1, last_index - 1)]
    time_diff = higher[1] - lower[1]
    ref_speed = (higher[0] - lower[0]) / time_diff if time_diff > 0 else 0.0
    return ref_time, ref_speed
