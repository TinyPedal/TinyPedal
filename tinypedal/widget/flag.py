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
Flag Widget
"""

from PySide2.QtCore import QPointF, QRectF, Qt
from PySide2.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen

from .. import api, minfo, units
from .. import calculation as calc
from ..constant import DATA
from ._base import Overlay
from ._painter import RawText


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
        bar_width = font_m.width * 7

        # Config units
        self.unit_fuel = units.set_unit_fuel(self.cfg.units["fuel_unit"])
        self.unit_dist = units.set_unit_distance(self.cfg.units["distance_unit"])
        self.unit_speed = units.set_unit_speed(self.cfg.units["speed_unit"])
        self.symbol_dist = units.set_symbol_distance(self.cfg.units["distance_unit"])

        # Pit status
        if self.wcfg["show_pit_timer"]:
            self.bar_style_pit_timer = (
                (
                    self.wcfg["font_color_pit_timer"],
                    self.wcfg["background_color_pit_timer"],
                ),
                (
                    self.wcfg["font_color_pit_timer_stopped"],
                    self.wcfg["background_color_pit_timer_stopped"],
                ),
                (
                    self.wcfg["font_color_pit_closed"],
                    self.wcfg["background_color_pit_closed"],
                ),
            )
            self.bar_pit_timer = self.set_rawtext(
                text="PITST0P",
                padding=bar_padx,
                width=bar_width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_pit_timer[0][0],
                bg_color=self.bar_style_pit_timer[0][1],
            )
            self.set_primary_orient(
                target=self.bar_pit_timer,
                column=self.wcfg["display_order_pit_timer"],
            )

        # Low fuel warning
        if self.wcfg["show_low_fuel"]:
            self.bar_lowfuel = self.set_rawtext(
                text="LOWFUEL",
                padding=bar_padx,
                width=bar_width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.wcfg["font_color_low_fuel"],
                bg_color=self.wcfg["background_color_low_fuel"],
            )
            self.set_primary_orient(
                target=self.bar_lowfuel,
                column=self.wcfg["display_order_low_fuel"],
            )

        # Speed limiter
        if self.wcfg["show_speed_limiter"]:
            self.decimals_speed = max(self.wcfg["decimal_places_speed"], 0)
            self.bar_limiter = self.set_rawtext(
                text=self.wcfg["speed_limiter_text"],
                padding=bar_padx,
                width=bar_width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.wcfg["font_color_speed_limiter"],
                bg_color=self.wcfg["background_color_speed_limiter"],
            )
            self.set_primary_orient(
                target=self.bar_limiter,
                column=self.wcfg["display_order_speed_limiter"],
            )

        # Yellow flag
        if self.wcfg["show_yellow_flag"]:
            self.bar_yellowflag = self.set_rawtext(
                text="YELLOW",
                padding=bar_padx,
                width=bar_width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.wcfg["font_color_yellow_flag"],
                bg_color=self.wcfg["background_color_yellow_flag"],
            )
            self.set_primary_orient(
                target=self.bar_yellowflag,
                column=self.wcfg["display_order_yellow_flag"],
            )

        # Blue flag
        if self.wcfg["show_blue_flag"]:
            self.bar_blueflag = self.set_rawtext(
                text="BLUE",
                padding=bar_padx,
                width=bar_width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.wcfg["font_color_blue_flag"],
                bg_color=self.wcfg["background_color_blue_flag"],
            )
            self.set_primary_orient(
                target=self.bar_blueflag,
                column=self.wcfg["display_order_blue_flag"],
            )

        # Start lights
        if self.wcfg["show_start_lights"]:
            self.bar_style_startlights = (
                self.wcfg["background_color_red_lights"],
                self.wcfg["background_color_green_flag"],
            )
            self.bar_startlights = self.set_rawtext(
                text="SLIGHTS",
                padding=bar_padx,
                width=bar_width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.wcfg["font_color_start_lights"],
                bg_color=self.bar_style_startlights[0],
            )
            self.set_primary_orient(
                target=self.bar_startlights,
                column=self.wcfg["display_order_start_lights"],
            )

        # Incoming traffic
        if self.wcfg["show_traffic"]:
            self.bar_traffic = self.set_rawtext(
                text="TRAFFIC",
                padding=bar_padx,
                width=bar_width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.wcfg["font_color_traffic"],
                bg_color=self.wcfg["background_color_traffic"],
            )
            self.set_primary_orient(
                target=self.bar_traffic,
                column=self.wcfg["display_order_traffic"],
            )

        # Pit request
        if self.wcfg["show_pit_request"]:
            self.bar_pit_request = self.set_rawtext(
                text="PIT REQ",
                padding=bar_padx,
                width=bar_width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.wcfg["font_color_pit_request"],
                bg_color=self.wcfg["background_color_pit_request"],
            )
            self.set_primary_orient(
                target=self.bar_pit_request,
                column=self.wcfg["display_order_pit_request"],
            )

        # Finish state
        if self.wcfg["show_finish_state"]:
            self.bar_style_finish_state = (
                (
                    self.wcfg["font_color_finish"],
                    self.wcfg["background_color_finish"],
                ),
                (
                    self.wcfg["font_color_disqualify"],
                    self.wcfg["background_color_disqualify"],
                ),
            )
            self.bar_finish_state = self.set_rawtext(
                text=self.wcfg["finish_text"],
                padding=bar_padx,
                width=bar_width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_finish_state[0][0],
                bg_color=self.bar_style_finish_state[0][1],
            )
            self.set_primary_orient(
                target=self.bar_finish_state,
                column=self.wcfg["display_order_finish_state"],
            )

        # Scheduled repairs
        if self.wcfg["show_scheduled_repairs"]:
            self.bar_repairs = self.set_rawtext(
                text="REPAIRS",
                padding=bar_padx,
                width=bar_width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.wcfg["font_color_scheduled_repairs"],
                bg_color=self.wcfg["background_color_scheduled_repairs"],
            )
            self.set_primary_orient(
                target=self.bar_repairs,
                column=self.wcfg["display_order_scheduled_repairs"],
            )

        # Speeding in pit
        if self.wcfg["show_speeding_in_pit"]:
            self.bar_speeding = self.set_rawtext(
                text="SPEEDIN",
                padding=bar_padx,
                width=bar_width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.wcfg["font_color_speeding_in_pit"],
                bg_color=self.wcfg["background_color_speeding_in_pit"],
            )
            self.set_primary_orient(
                target=self.bar_speeding,
                column=self.wcfg["display_order_speeding_in_pit"],
            )

        # Last data
        self.pit_timer = PitTimer(self.wcfg["pit_time_highlight_duration"])
        self.green_timer = GreenFlagTimer(self.wcfg["green_flag_duration"])
        self.blue_timer = BlueFlagTimer(self.wcfg["show_blue_flag_for_race_only"])
        self.traffic_timer = TrafficTimer(
            self.wcfg["traffic_maximum_time_gap"],
            self.wcfg["traffic_extended_duration"],
            self.wcfg["traffic_low_speed_threshold"],
            self.wcfg["show_traffic_while_off_track"],
        )
        self.speeding_timer = SpeedingTimer(
            self.wcfg["pit_lane_speed_limit"],
            self.wcfg["speeding_highlight_duration"],
        )
        self.alerts = tuple(self.findChildren(RawText))
        self.clear_alerts()

    def clear_alerts(self):
        for alert in self.alerts:
            alert.hide()
            alert.state = True  # Flag update methods cache whether the card is hidden.
            alert.last = None

    def post_update(self):
        self.clear_alerts()
        self.pit_timer.reset()
        self.blue_timer.reset()
        self.traffic_timer.reset()
        self.green_timer.reset()
        self.speeding_timer.reset()

    def timerEvent(self, event):
        """Update when vehicle on track"""
        # Read state data
        elapsed_time = api.read.timing.elapsed()
        in_pits = api.read.vehicle.in_pits()
        in_race = api.read.session.in_race()

        # Pit timer
        if self.wcfg["show_pit_timer"]:
            if in_pits and api.read.vehicle.in_garage():
                pitting_state = DATA.MAX_SECONDS
            else:
                pitting_state = self.pit_timer.update(in_pits, elapsed_time)
            self.update_pit_timer(self.bar_pit_timer, pitting_state)

        # Low fuel update
        if self.wcfg["show_low_fuel"]:
            fuel_usage = self.is_lowfuel(in_race)
            self.update_lowfuel(self.bar_lowfuel, fuel_usage)

        # Pit limiter
        if self.wcfg["show_speed_limiter"]:
            limiter_state = api.read.switch.speed_limiter()
            show_speed = self.wcfg["show_current_speed_while_limiter_on"]
            if limiter_state and show_speed:
                limiter_state = api.read.vehicle.speed() + 0.0000001
            self.update_limiter(self.bar_limiter, limiter_state, show_speed)

        # Blue flag
        if self.wcfg["show_blue_flag"]:
            blue_state = self.blue_timer.update(in_race, elapsed_time)
            self.update_blueflag(self.bar_blueflag, blue_state)

        # Yellow flag
        if self.wcfg["show_yellow_flag"]:
            yellow_state = self.yellow_flag_state(in_race)
            self.update_yellowflag(self.bar_yellowflag, yellow_state)

        # Start lights
        if self.wcfg["show_start_lights"]:
            green_state = self.green_timer.update(elapsed_time)
            self.update_startlights(self.bar_startlights, green_state)

        # Incoming traffic
        if self.wcfg["show_traffic"]:
            traffic = self.traffic_timer.update(in_pits, elapsed_time)
            self.update_traffic(self.bar_traffic, traffic)

        # Pit request
        if self.wcfg["show_pit_request"]:
            pit_request = self.pit_in_countdown()
            self.update_pit_request(self.bar_pit_request, pit_request)

        # Finish state
        if self.wcfg["show_finish_state"]:
            finish_state = api.read.vehicle.finish_state()
            self.update_finish_state(self.bar_finish_state, finish_state)

        # Scheduled repairs
        if self.wcfg["show_scheduled_repairs"]:
            repair_time = api.read.vehicle.repair_time()
            self.update_repair_time(self.bar_repairs, repair_time)

        # Speeding in pit
        if self.wcfg["show_speeding_in_pit"]:
            speeding = self.speeding_timer.update(in_pits, elapsed_time)
            self.update_speeding(self.bar_speeding, speeding)

    # GUI update methods
    def update_pit_timer(self, target, data):
        """Pit timer"""
        if target.last != data:
            target.last = data
            if data != DATA.MAX_SECONDS:
                if data < 0:  # finished pits
                    color_index = 1
                    timer = f"{-data:.2f}"
                    prefix = self.wcfg["pit_out_text"]
                    if prefix:
                        text_pit = f"{prefix}{timer:>6.6}"
                    else:
                        text_pit = timer
                elif api.read.session.pit_open():
                    color_index = 0
                    timer = f"{data:.2f}"
                    prefix = self.wcfg["pit_in_text"]
                    if prefix:
                        text_pit = f"{prefix}{timer:>6.6}"
                    else:
                        text_pit = timer
                else:  # pit closed
                    color_index = 2
                    text_pit = self.wcfg["pit_closed_text"]
                target.text = text_pit
                target.fg, target.bg = self.bar_style_pit_timer[color_index]
                target.update()
                hidden = False
            else:
                hidden = True

            if target.state != hidden:
                target.state = hidden
                target.setHidden(hidden)

    def update_lowfuel(self, target, data):
        """Low fuel warning"""
        if target.last != data:
            target.last = data
            if data != "":
                target.text = data
                target.update()
                hidden = False
            else:
                hidden = True

            if target.state != hidden:
                target.state = hidden
                target.setHidden(hidden)

    def update_limiter(self, target, data, show_speed: bool):
        """Speed limiter"""
        if target.last != data:
            target.last = data
            if data:
                if show_speed:
                    speed = f"{self.unit_speed(data):.{self.decimals_speed}f}"
                    prefix = self.wcfg["speed_limiter_text"]
                    if prefix:
                        text_limiter = f"{prefix}{speed:>6.6}"
                    else:
                        text_limiter = f"{speed:.7}"
                    target.text = text_limiter
                    target.update()
                hidden = False
            else:
                hidden = True

            if target.state != hidden:
                target.state = hidden
                target.setHidden(hidden)

    def update_blueflag(self, target, data):
        """Blue flag"""
        if target.last != data:
            target.last = data
            if data != DATA.MAX_SECONDS:
                class_name = minfo.vehicles.nearestBlueClass
                class_style = self.cfg.user.classes.get(class_name)
                if class_style is not None:
                    class_name = class_style["alias"]
                if not class_name:
                    class_name = "BLUE"
                target.text = f"{class_name:<4.4}{data:3.0f}"
                target.update()
                hidden = False
            else:
                hidden = True

            if target.state != hidden:
                target.state = hidden
                target.setHidden(hidden)

    def update_yellowflag(self, target, data):
        """Yellow flag"""
        if target.last != data:
            target.last = data
            if data != DATA.MAX_SECONDS:
                distance = f"{self.unit_dist(data):+.0f}{self.symbol_dist}"
                prefix = self.wcfg["yellow_flag_text"]
                if prefix:
                    text_yellow = f"{prefix}{distance:>6.6}"
                else:
                    text_yellow = distance
                target.text = text_yellow
                target.update()
                hidden = False
            else:
                hidden = True

            if target.state != hidden:
                target.state = hidden
                target.setHidden(hidden)

    def update_startlights(self, target, data):
        """Start lights"""
        if target.last != data:
            target.last = data
            if data > 0:
                prefix = self.wcfg["red_lights_text"]
                if prefix:
                    text_slights = f"{prefix:<6}{data}"
                else:
                    text_slights = f"{data}"
                target.text = text_slights
                target.bg = self.bar_style_startlights[0]
                target.update()
                hidden = False
            elif data == 0:
                target.text = self.wcfg["green_flag_text"]
                target.bg = self.bar_style_startlights[1]
                target.update()
                hidden = False
            else:
                hidden = True

            if target.state != hidden:
                target.state = hidden
                target.setHidden(hidden)

    def update_traffic(self, target, data):
        """Incoming traffic"""
        if target.last != data:
            target.last = data
            if data != DATA.MAX_SECONDS:
                time_gap = f"{data:.1f}s"
                prefix = self.wcfg["traffic_text"]
                if prefix:
                    text_traffic = f"{prefix}{time_gap:>6.6}"
                else:
                    text_traffic = time_gap
                target.text = text_traffic
                target.update()
                hidden = False
            else:
                hidden = True

            if target.state != hidden:
                target.state = hidden
                target.setHidden(hidden)

    def update_pit_request(self, target, data):
        """Pit request"""
        if target.last != data:
            target.last = data
            if data:
                target.text = data
                target.update()
                hidden = False
            else:
                hidden = True

            if target.state != hidden:
                target.state = hidden
                target.setHidden(hidden)

    def update_finish_state(self, target, data):
        """Finish state"""
        if target.last != data:
            target.last = data
            if data == 1:
                target.text = self.wcfg["finish_text"]
                target.fg, target.bg = self.bar_style_finish_state[0]
                target.update()
                hidden = False
            elif data == 3:
                target.text = self.wcfg["disqualify_text"]
                target.fg, target.bg = self.bar_style_finish_state[1]
                target.update()
                hidden = False
            else:
                hidden = True

            if target.state != hidden:
                target.state = hidden
                target.setHidden(hidden)

    def update_repair_time(self, target, data):
        """Repair time"""
        if target.last != data:
            target.last = data
            if data > 0:
                duration = f"{data:.0f}s"
                prefix = self.wcfg["scheduled_repairs_text"]
                if prefix:
                    text_repair = f"{prefix:<3}{duration:>4.4}"
                else:
                    text_repair = duration
                target.text = text_repair
                target.update()
                hidden = False
            else:
                hidden = True

            if target.state != hidden:
                target.state = hidden
                target.setHidden(hidden)

    def update_speeding(self, target, data):
        """Speeding in pit"""
        if target.last != data:
            target.last = data
            timer = data[0]
            if timer > 0:
                speeding_time = f"{timer:.1f}"
                max_speeding = f"{self.unit_speed(data[1]):02.0f}"
                target.text = f"{max_speeding}/{speeding_time:.3}s"
                target.update()
                hidden = False
            else:
                hidden = True

            if target.state != hidden:
                target.state = hidden
                target.setHidden(hidden)

    # Additional methods
    def is_lowfuel(self, in_race):
        """Is low fuel"""
        if self.wcfg["show_low_fuel_for_race_only"] and not in_race:
            return ""

        show_energy = minfo.energy.available and minfo.energy.estimatedLaps < minfo.fuel.estimatedLaps
        if show_energy:
            prefix = self.wcfg["low_energy_text"]
            amount_curr = minfo.energy.amountCurrent
            est_laps = minfo.energy.estimatedLaps
        else:
            prefix = self.wcfg["low_fuel_text"]
            amount_curr = minfo.fuel.amountCurrent
            est_laps = minfo.fuel.estimatedLaps

        if (amount_curr > self.wcfg["low_fuel_volume_threshold"] or
            est_laps > self.wcfg["low_fuel_lap_threshold"]):
            return ""  # not low fuel

        if not show_energy:
            amount_curr = self.unit_fuel(amount_curr)

        remaining = f"{amount_curr:.2f}"
        if prefix:
            return f"{prefix:<2}{remaining:>5.5}"
        return remaining

    def pit_in_countdown(self) -> str:
        """Pit in countdown (laps)"""
        if not api.read.vehicle.pit_request():
            return ""

        if minfo.energy.available:
            est_laps = min(minfo.fuel.estimatedLaps, minfo.energy.estimatedLaps)
        else:
            est_laps = minfo.fuel.estimatedLaps
        safe_laps = calc.pit_in_countdown_laps(est_laps, api.read.lap.progress())

        if safe_laps > 9.94:
            safe_laps = f"{safe_laps:.0f}"
        else:
            safe_laps = f"{safe_laps:.1f}"
        if est_laps > 9.94:
            est_laps = f"{est_laps:.0f}"
        else:
            est_laps = f"{est_laps:.1f}"
        return f"{safe_laps:<3}≤{est_laps:>3}"

    def yellow_flag_state(self, in_race: bool) -> float:
        """Yellow flag state"""
        if not self.wcfg["show_yellow_flag_for_race_only"] or in_race:
            if api.read.session.yellow_flag():
                yellow_ahead = minfo.vehicles.nearestYellowAhead
                if yellow_ahead <= self.wcfg["yellow_flag_maximum_range_ahead"]:
                    return yellow_ahead
                yellow_behind = minfo.vehicles.nearestYellowBehind
                if yellow_behind >= -self.wcfg["yellow_flag_maximum_range_behind"]:
                    return yellow_behind
        return DATA.MAX_SECONDS


class FlagCard(RawText):
    """Glass race-control card driven by the standard flag widget's live state."""

    def __init__(self, parent, **kwargs):
        super().__init__(parent, **kwargs)
        self.caption = ""
        self.scale = min(3, max(.4, parent.wcfg["race_panel_scale"]))
        self.setFixedSize(round(151*self.scale), round(42*self.scale))
        self.caption_font = QFont("Segoe UI")
        self.caption_font.setPixelSize(10)
        self.value_font = QFont("Segoe UI")
        self.value_font.setPixelSize(16)
        self.value_font.setBold(True)

    def paintEvent(self, event):
        p = QPainter(self)
        p.scale(self.scale, self.scale)
        p.setRenderHint(QPainter.Antialiasing)
        signal = QColor(self.bg)
        glass = QLinearGradient(0, 0, 151, 42)
        tint = signal.darker(400)
        tint.setAlpha(228)
        glass.setColorAt(0, tint)
        glass.setColorAt(.48, QColor("#e3191e22"))
        glass.setColorAt(1, QColor("#c9101418"))
        p.save()
        p.setOpacity(self.parentWidget().background_alpha)
        p.setPen(QPen(QColor("#6670797d"), 1))
        p.setBrush(glass)
        p.drawRoundedRect(QRectF(.5,.5,150,41), 5, 5)
        p.restore()
        p.fillRect(QRectF(1.5,7,3,28), signal)
        p.setPen(QPen(QColor("#c4cbce"), 1.4))
        p.drawLine(QPointF(15,13), QPointF(15,29))
        pennant = QPainterPath(QPointF(15,13))
        pennant.cubicTo(20,9,24,17,30,12)
        pennant.lineTo(29,21)
        pennant.cubicTo(23,25,21,17,15,22)
        pennant.closeSubpath()
        p.setBrush(signal)
        p.drawPath(pennant)
        p.setPen(QColor("#ffc28a"))
        p.setFont(self.caption_font)
        p.drawText(QRectF(39,3,108,15), Qt.AlignVCenter, self.caption)
        p.setPen(QColor("#f5f6f6"))
        p.setFont(self.value_font)
        p.drawText(QRectF(39,16,108,23), Qt.AlignVCenter, self.text.strip())


class RaceFlags(Realtime):
    def __init__(self, config, widget_name):
        super().__init__(config, widget_name)
        for key, caption in (
            ("pit_timer", "PIT TIMER"), ("lowfuel", "FUEL / ENERGY"),
            ("limiter", "PIT LIMITER"), ("yellowflag", "YELLOW FLAG"),
            ("blueflag", "BLUE FLAG"), ("startlights", "RACE START"),
            ("traffic", "TRAFFIC"), ("pit_request", "PIT REQUEST"),
            ("finish_state", "RACE CONTROL"), ("repairs", "REPAIRS"),
            ("speeding", "PIT SPEED"),
        ):
            card = getattr(self, "bar_" + key, None)
            if card is not None:
                card.caption = caption

    def set_rawtext(self, **kwargs):
        return FlagCard(self, **kwargs)


class GreenFlagTimer:
    """Green flag timer"""

    __slots__ = (
        "_last_lap_stime",
        "_green_flag_duration",
    )

    def __init__(self, green_flag_duration: bool):
        self._last_lap_stime = -1.0
        self._green_flag_duration = green_flag_duration

    def update(self, elapsed_time: float) -> int:
        """Check start lights and green flag state"""
        start_lights = api.read.session.start_lights()
        if start_lights > 0:
            self._last_lap_stime = elapsed_time

        if self._last_lap_stime == -1:
            return -1  # bypass checking after green flag

        if elapsed_time - self._last_lap_stime > self._green_flag_duration:
            self._last_lap_stime = -1
            return -1 # disable green flag
        return start_lights  # enable red lights

    def reset(self):
        """Reset"""
        self._last_lap_stime = -1


class TrafficTimer:
    """Traffic timer"""

    __slots__ = (
        "_timer_start",
        "_last_in_pits",
        "_max_time_gap",
        "_pitout_duration",
        "_low_speed_threshold",
        "_show_off_track",
    )

    def __init__(self, max_time_gap: bool, pitout_duration: float, low_speed_threshold: float, show_off_track: bool):
        self._timer_start = 0.0
        self._last_in_pits = 0
        self._max_time_gap = max_time_gap
        self._pitout_duration = pitout_duration
        self._low_speed_threshold = low_speed_threshold
        self._show_off_track = show_off_track

    def update(self, in_pits: bool, elapsed_time: float) -> float:
        """Check incoming traffic and time gap"""
        if self._last_in_pits > in_pits:
            self._timer_start = elapsed_time
        elif not in_pits:
            if (self._show_off_track and api.read.wheel.offroad() > 3) or (
                api.read.vehicle.speed() < self._low_speed_threshold
            ):
                self._timer_start = elapsed_time

        self._last_in_pits = in_pits

        if self._timer_start and elapsed_time - self._timer_start > self._pitout_duration:
            self._timer_start = 0

        traffic_time = minfo.vehicles.nearestTraffic
        if traffic_time < self._max_time_gap:
            if in_pits or self._timer_start:
                return traffic_time
        return DATA.MAX_SECONDS

    def reset(self):
        """Reset"""
        self._timer_start = 0
        self._last_in_pits = 0


class BlueFlagTimer:
    """Blue flag timer"""

    __slots__ = (
        "_timer_start",
        "_race_only",
    )

    def __init__(self, race_only: bool):
        self._timer_start = 0.0
        self._race_only = race_only

    def update(self, in_race: bool, elapsed_time: float) -> float:
        """Check blue flag state"""
        if not self._race_only or in_race:
            if api.read.session.blue_flag():
                if not self._timer_start:
                    self._timer_start = elapsed_time
                return elapsed_time - self._timer_start
            self._timer_start = 0
        return DATA.MAX_SECONDS

    def reset(self):
        """Reset"""
        self._timer_start = 0


class PitTimer:
    """Pit timer"""

    __slots__ = (
        "_timer_start",
        "_last_in_pits",
        "_last_pit_time",
        "_max_duration",
    )

    def __init__(self, highlight_duration: float):
        self._timer_start = 0.0
        self._last_in_pits = 0
        self._last_pit_time = 0.0
        self._max_duration = highlight_duration

    def update(self, in_pits: bool, elapsed_time: float) -> float:
        """Check pit state"""
        if self._last_in_pits < in_pits:
            self._timer_start = elapsed_time
        self._last_in_pits = in_pits

        if not self._timer_start:
            return DATA.MAX_SECONDS

        pit_timer = elapsed_time - self._timer_start
        if in_pits:
            self._last_pit_time = pit_timer
        elif pit_timer - self._last_pit_time <= self._max_duration:
            pit_timer = -self._last_pit_time  # set negative for highlighting
        else:
            self._timer_start = 0  # stop timer
            pit_timer = DATA.MAX_SECONDS
        return pit_timer

    def reset(self):
        """Reset"""
        self._timer_start = 0
        self._last_in_pits = 0
        self._last_pit_time = 0


class SpeedingTimer:
    """Speeding timer"""

    __slots__ = (
        "_timer_start",
        "_elapsed_time",
        "_speeding_time",
        "_max_speeding",
        "_pit_speed",
        "_highlight_duration",
    )

    def __init__(self, pit_speed: float, highlight_duration: float):
        self._timer_start = 0.0
        self._elapsed_time = 0.0
        self._speeding_time = 0.0
        self._max_speeding = 0.0
        self._pit_speed = pit_speed / 3.6
        self._highlight_duration = highlight_duration

    def update(self, in_pits: bool, elapsed_time: float):
        """Check pit speeding"""
        delta_time = elapsed_time - self._elapsed_time
        self._elapsed_time = elapsed_time

        if in_pits:
            speed = api.read.vehicle.speed()
            if speed > self._pit_speed:
                self._speeding_time += delta_time
            exceeded_speed = speed - self._pit_speed
            if self._max_speeding < exceeded_speed:
                self._max_speeding = exceeded_speed
            self._timer_start = elapsed_time
        elif self._speeding_time:
            if (
                self._timer_start > elapsed_time
                or elapsed_time - self._timer_start > self._highlight_duration
            ):
                self._speeding_time = 0.0
                self._max_speeding = 0.0

        return self._speeding_time, self._max_speeding

    def reset(self):
        """Reset"""
        self._timer_start = 0.0
        self._elapsed_time = 0.0
        self._speeding_time = 0.0
        self._max_speeding = 0.0
