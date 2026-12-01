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

from .. import api, minfo, overlay_signal
from ..units import set_unit_speed
from ._base import Overlay

REFERENCE_LAP = {  # reference lap option, checkpoint output name suffix
    "All Time Best": "Best",
    "Session Best": "Session",
    "Stint Best": "Stint",
    "Last Lap": "Last",
}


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

        reference = REFERENCE_LAP.get(self.wcfg["checkpoint_reference_lap"], "Best")
        self.source_time = f"deltaTime{reference}"
        self.source_speed = f"deltaSpeed{reference}"
        self.source_valid = f"has{reference}"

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

        # Last data
        self.last_crossed_count = minfo.checkpoint.crossedCount
        self.last_auto_hide = None
        self.refresh_auto_hide()

    def start(self):
        """Start widget, show widget while overlay unlocked (for positioning)"""
        super().start()
        overlay_signal.locked.connect(self.refresh_auto_hide)

    def stop(self):
        """Stop widget"""
        overlay_signal.locked.disconnect(self.refresh_auto_hide)
        super().stop()

    def timerEvent(self, event):
        """Update when vehicle on track"""
        output = minfo.checkpoint

        # New checkpoint crossed
        if self.last_crossed_count != output.crossedCount:
            self.last_crossed_count = output.crossedCount
            has_reference = output.crossedValid and getattr(output, self.source_valid)
            if self.wcfg["show_checkpoint_index"]:
                self.update_index(self.bar_index, output.index + 1, len(output.positions))
            if self.wcfg["show_checkpoint_name"]:
                names = output.names
                self.update_name(self.bar_name, names[output.index] if output.index < len(names) else "")
            if self.wcfg["show_time_delta"]:
                self.update_time(self.bar_time, getattr(output, self.source_time), has_reference)
            if self.wcfg["show_speed_delta"]:
                self.update_speed(self.bar_speed, getattr(output, self.source_speed), has_reference)

        self.refresh_auto_hide()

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

    def refresh_auto_hide(self, *_):
        """Auto hide after display duration, always show while overlay unlocked"""
        output = minfo.checkpoint
        if not self.cfg.overlay["fixed_position"]:
            auto_hide = False
        elif self.display_duration > 0 and output.crossedCount:
            elapsed = api.read.timing.elapsed() - output.crossedElapsed
            auto_hide = not 0 <= elapsed <= self.display_duration
        else:
            auto_hide = not output.crossedCount
        self.update_auto_hide(auto_hide)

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
