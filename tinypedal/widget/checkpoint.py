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

from .. import api, minfo
from .. import calculation as calc
from ..constant import DATA
from ._base import Overlay
from ._painter import ProgressBar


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
        self.reference_source = f"delta{self.wcfg['checkpoint_reference_lap']}Data"

        self.delta_decimals = max(self.wcfg["delta_decimal_places"], 1)
        text_delta = self.format_time_delta(0)
        self.delta_width = len(text_delta)
        self.index_prefix = self.wcfg["sector_index_prefix"]
        text_sector_index = f"{self.index_prefix} -"

        # Current sector (live)
        if self.wcfg["show_current_sector"]:
            layout_live_delta = self.set_grid_layout(gap=self.wcfg["inner_gap"])
            self.live_delta_color = self.set_delta_color("current")
            self.bar_live_delta = self.set_rawtext(
                text=text_delta,
                padding=bar_padx,
                width=font_m.width * self.delta_width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.live_delta_color[2][0],
                bg_color=self.live_delta_color[2][1],
            )
            layout_live_delta.addWidget(self.bar_live_delta, 0, 3)
            if self.wcfg["show_sector_index"]:
                self.bar_live_index = self.set_rawtext(
                    text=text_sector_index,
                    padding=bar_padx,
                    width=font_m.width * len(text_sector_index),
                    fixed_height=font_m.height,
                    offset_y=font_m.voffset,
                    fg_color=self.wcfg["font_color_current_sector_index"],
                    bg_color=self.wcfg["background_color_current_sector_index"],
                )
                layout_live_delta.addWidget(self.bar_live_index, 0, 0)
            if self.wcfg["show_target_time"]:
                text_target_live = DATA.TEXT_NOLAPTIME
                self.bar_target_live = self.set_rawtext(
                    text=text_target_live,
                    padding=bar_padx,
                    width=font_m.width * len(text_target_live),
                    fixed_height=font_m.height,
                    offset_y=font_m.voffset,
                    fg_color=self.wcfg["font_color_current_target_time"],
                    bg_color=self.wcfg["background_color_current_target_time"],
                )
                layout_live_delta.addWidget(self.bar_target_live, 0, 1)
            if self.wcfg["show_sector_time"]:
                text_current_time = DATA.TEXT_NOLAPTIME
                self.bar_current_time = self.set_rawtext(
                    text=text_current_time,
                    padding=bar_padx,
                    width=font_m.width * len(text_current_time),
                    fixed_height=font_m.height,
                    offset_y=font_m.voffset,
                    fg_color=self.wcfg["font_color_current_sector_time"],
                    bg_color=self.wcfg["background_color_current_sector_time"],
                )
                layout_live_delta.addWidget(self.bar_current_time, 0, 2)
            self.set_primary_orient(
                target=layout_live_delta,
                column=self.wcfg["display_order_current_sector"],
            )

        # Last sector
        if self.wcfg["show_last_sector"]:
            layout_last_delta = self.set_grid_layout(gap=self.wcfg["inner_gap"])
            self.last_delta_color = self.set_delta_color("last")
            self.bar_last_delta = self.set_rawtext(
                text=text_delta,
                padding=bar_padx,
                width=font_m.width * self.delta_width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.last_delta_color[2][0],
                bg_color=self.last_delta_color[2][1],
            )
            layout_last_delta.addWidget(self.bar_last_delta, 0, 3)
            if self.wcfg["show_sector_index"]:
                self.bar_last_index = self.set_rawtext(
                    text=text_sector_index,
                    padding=bar_padx,
                    width=font_m.width * len(text_sector_index),
                    fixed_height=font_m.height,
                    offset_y=font_m.voffset,
                    fg_color=self.wcfg["font_color_last_sector_index"],
                    bg_color=self.wcfg["background_color_last_sector_index"],
                )
                layout_last_delta.addWidget(self.bar_last_index, 0, 0)
            if self.wcfg["show_target_time"]:
                text_target_last = DATA.TEXT_NOLAPTIME
                self.bar_target_last = self.set_rawtext(
                    text=text_target_last,
                    padding=bar_padx,
                    width=font_m.width * len(text_target_last),
                    fixed_height=font_m.height,
                    offset_y=font_m.voffset,
                    fg_color=self.wcfg["font_color_last_target_time"],
                    bg_color=self.wcfg["background_color_last_target_time"],
                )
                layout_last_delta.addWidget(self.bar_target_last, 0, 1)
            if self.wcfg["show_sector_time"]:
                text_last_time = DATA.TEXT_NOLAPTIME
                self.bar_last_time = self.set_rawtext(
                    text=text_last_time,
                    padding=bar_padx,
                    width=font_m.width * len(text_last_time),
                    fixed_height=font_m.height,
                    offset_y=font_m.voffset,
                    fg_color=self.wcfg["font_color_last_sector_time"],
                    bg_color=self.wcfg["background_color_last_sector_time"],
                )
                layout_last_delta.addWidget(self.bar_last_time, 0, 2)
            self.set_primary_orient(
                target=layout_last_delta,
                column=self.wcfg["display_order_last_sector"],
            )

        # Sector progress bar
        if self.wcfg["show_sector_progress_bar"]:
            self.bar_progress = ProgressBar(
                self,
                width=max(self.wcfg["sector_progress_bar_width"], 1),
                height=max(self.wcfg["sector_progress_bar_height"], 1),
                input_color=self.wcfg["sector_progress_bar_color"],
                bg_color=self.wcfg["background_color_sector_progress_bar"],
                right_side=self.wcfg["show_inverted_progress"],
            )
            self.set_primary_orient(
                target=self.bar_progress,
                column=self.wcfg["display_order_sector_progress_bar"],
            )

        # Last data
        self.last_index = -1
        self.last_laptime = 0.0

        self.refer_last = DATA.DELTA_ZERO
        self.refer_curr = DATA.DELTA_ZERO
        self.refer_next = DATA.DELTA_ZERO
        self.live_last = DATA.DELTA_ZERO
        self.live_curr = DATA.DELTA_ZERO

    def timerEvent(self, event):
        """Update when vehicle on track"""
        lap_distance = minfo.delta.lapDistance
        cp_distances = minfo.checkpoint.positions
        delta_source = getattr(minfo.delta, self.reference_source)
        current_laptime = api.read.timing.current_laptime()

        total_index = len(cp_distances)
        delta_end = len(delta_source) - 1
        is_check_point = False
        is_new_lap = False
        curr_index = 0

        if total_index > 0 < delta_end:

            # CP index
            end_index = total_index - 1
            curr_index = calc.binary_search_lower(cp_distances, lap_distance, 0, end_index)
            if curr_index < 0:
                curr_index = end_index
            next_index = curr_index + 1
            if next_index >= total_index:
                next_index = 0

            # Check new lap
            if current_laptime > 0.3:
                is_new_lap = self.last_laptime > current_laptime
                self.last_laptime = current_laptime

            if self.last_index != curr_index or is_new_lap:
                self.last_index = curr_index

                track_length = api.read.lap.track_length()
                is_check_point = True

                # Finish line (none checkpoint)
                if is_new_lap:
                    self.live_last = self.live_curr
                    self.live_curr = (track_length, abs(api.read.timing.last_laptime()))

                    cp_dist_last = cp_distances[-1]
                    cp_dist_next = cp_distances[0]
                    delta_index_last = calc.binary_search_higher_column(delta_source, cp_dist_last, 0, delta_end)
                    delta_index_next = calc.binary_search_higher_column(delta_source, cp_dist_next, 0, delta_end)

                    self.refer_last = interp_delta(delta_source, delta_index_last, cp_dist_last)
                    self.refer_curr = (track_length, delta_source[-1][1])  # override reference final node distance
                    self.refer_next = interp_delta(delta_source, delta_index_next, cp_dist_next)

                # First checkpoint
                elif curr_index == 0:
                    self.live_last = DATA.DELTA_ZERO
                    self.live_curr = (lap_distance, current_laptime)

                    cp_dist_curr = cp_distances[0]
                    cp_dist_next = cp_distances[next_index]
                    delta_index_curr = calc.binary_search_higher_column(delta_source, cp_dist_curr, 0, delta_end)
                    delta_index_next = calc.binary_search_higher_column(delta_source, cp_dist_next, 0, delta_end)

                    self.refer_last = DATA.DELTA_ZERO  # delta_source[0] override first node
                    self.refer_curr = interp_delta(delta_source, delta_index_curr, cp_dist_curr)
                    self.refer_next = interp_delta(delta_source, delta_index_next, cp_dist_next)

                # Last checkpoint before finish line
                elif curr_index == end_index:
                    self.live_last = self.live_curr
                    self.live_curr = (lap_distance, current_laptime)

                    cp_dist_last = cp_distances[curr_index - 1]
                    cp_dist_curr = cp_distances[curr_index]
                    delta_index_last = calc.binary_search_higher_column(delta_source, cp_dist_last, 0, delta_end)
                    delta_index_curr = calc.binary_search_higher_column(delta_source, cp_dist_curr, 0, delta_end)

                    self.refer_last = interp_delta(delta_source, delta_index_last, cp_dist_last)
                    self.refer_curr = interp_delta(delta_source, delta_index_curr, cp_dist_curr)
                    self.refer_next = (track_length, delta_source[-1][1])

                # Checkpoint in between
                else:
                    self.live_last = self.live_curr
                    self.live_curr = (lap_distance, current_laptime)

                    cp_dist_last = cp_distances[curr_index - 1]
                    cp_dist_curr = cp_distances[curr_index]
                    cp_dist_next = cp_distances[next_index]
                    delta_index_last = calc.binary_search_higher_column(delta_source, cp_dist_last, 0, delta_end)
                    delta_index_curr = calc.binary_search_higher_column(delta_source, cp_dist_curr, 0, delta_end)
                    delta_index_next = calc.binary_search_higher_column(delta_source, cp_dist_next, 0, delta_end)

                    self.refer_last = interp_delta(delta_source, delta_index_last, cp_dist_last)
                    self.refer_curr = interp_delta(delta_source, delta_index_curr, cp_dist_curr)
                    self.refer_next = interp_delta(delta_source, delta_index_next, cp_dist_next)

            # Update continuously
            delta_index_live = calc.binary_search_higher_column(delta_source, lap_distance, 0, delta_end)
            refer_live = interp_delta(delta_source, delta_index_live, lap_distance)
            curr_live = (lap_distance, current_laptime)
        else:
            refer_live = DATA.DELTA_ZERO
            curr_live = DATA.DELTA_ZERO

        # Current sector
        if self.wcfg["show_current_sector"]:
            curr_sector_time = curr_live[1] - self.live_curr[1]
            if curr_sector_time <= 0:  # new lap check
                curr_sector_time = current_laptime

            refer_sector_time = refer_live[1] - self.refer_curr[1]
            if refer_sector_time <= 0:  # new lap check
                refer_sector_time = refer_live[1]

            self.update_live_delta(self.bar_live_delta, curr_sector_time - refer_sector_time)

            if self.wcfg["show_sector_time"]:
                self.update_sector_time(self.bar_current_time, curr_sector_time)

        # Sector progress bar
        if self.wcfg["show_sector_progress_bar"]:
            curr_sector_length = self.refer_next[0] - self.refer_curr[0]
            if curr_sector_length <= 0:  # new lap check
                curr_sector_length = self.refer_next[0]

            if curr_sector_length > 0:
                curr_sector_dist = curr_live[0] - self.live_curr[0]
                if curr_sector_dist <= 0:  # new lap check
                    curr_sector_dist = curr_live[0]
                progress = curr_sector_dist / curr_sector_length
            else:
                progress = 0.0
            self.update_progress(self.bar_progress, progress)

        # Update once per checkpoint
        if is_check_point:
            # Current sector
            if self.wcfg["show_current_sector"]:
                if self.wcfg["show_sector_index"]:
                    self.update_index(self.bar_live_index, curr_index + is_new_lap, total_index)

                if self.wcfg["show_target_time"]:
                    target_time = self.refer_next[1] - self.refer_curr[1]
                    if target_time <= 0:  # new lap check
                        target_time = self.refer_next[1]
                    self.update_sector_time(self.bar_target_live, target_time)

            # Last sector
            if self.wcfg["show_last_sector"]:
                last_sector_time = self.live_curr[1] - self.live_last[1]
                refer_sector_time = self.refer_curr[1] - self.refer_last[1]

                self.update_last_delta(self.bar_last_delta, last_sector_time - refer_sector_time)

                if self.wcfg["show_sector_index"]:
                    self.update_index(self.bar_last_index, curr_index - 1 + is_new_lap, total_index)

                if self.wcfg["show_target_time"]:
                    self.update_sector_time(self.bar_target_last, refer_sector_time)

                if self.wcfg["show_sector_time"]:
                    self.update_sector_time(self.bar_last_time, last_sector_time)

    # GUI update methods
    def update_index(self, target, data, total):
        """Sector index"""
        if target.last != data:
            target.last = data
            data += 2
            total += 1
            if data > total:
                data = 1
            target.text = f"{self.index_prefix}{data:02d}"
            target.update()

    def update_sector_time(self, target, data):
        """Update sector time"""
        if target.last != data:
            target.last = data
            if 0 < data < DATA.MAX_SECONDS:
                text = f"{calc.sec2laptime_full(data):.8}"
            else:
                text = DATA.TEXT_NOLAPTIME
            target.text = text
            target.update()

    def update_live_delta(self, target, data):
        """Live sector delta time"""
        if target.last != data:
            target.last = data
            if data == 0:
                color_index = 2
            elif round(data, 1) > 0:  # reduce fluctuation
                color_index = 1
            else:
                color_index = 0
            target.text = self.format_time_delta(data)[:self.delta_width]
            target.fg, target.bg = self.live_delta_color[color_index]
            target.update()

    def update_last_delta(self, target, data):
        """Last sector delta time"""
        if target.last != data:
            target.last = data
            if data == 0:
                color_index = 2
            elif data > 0:
                color_index = 1
            else:
                color_index = 0
            target.text = self.format_time_delta(data)[:self.delta_width]
            target.fg, target.bg = self.last_delta_color[color_index]
            target.update()

    def update_progress(self, target, data):
        """Sector progress bar"""
        if target.last != data:
            target.last = data
            target.update_input(data)

    # Additional methods
    def format_time_delta(self, data: float) -> str:
        """Format time delta"""
        if data:
            return f"{calc.sym_max(data, 99.999):+.{self.delta_decimals}f}"
        return f"-.-{DATA.TEXT_PLACEHOLDER * (self.delta_decimals)}"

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
            return tuple((font_color, color) for color in highlights)
        return tuple((color, bg_color) for color in highlights)


def interp_delta(reference: tuple, index: int, cp_distance: float) -> tuple[float, float]:
    """Interpolate lap time from reference delta dataset & checkpoint distance"""
    higher = reference[index]
    lower = reference[index - 1]
    ref_time = calc.linear_interp(cp_distance, lower[0], lower[1], higher[0], higher[1])
    return cp_distance, ref_time
