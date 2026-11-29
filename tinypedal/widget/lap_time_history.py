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
Lap time history Widget
"""

from __future__ import annotations

from .. import api, minfo, units
from .. import calculation as calc
from ..constant import DATA
from ..module_info import ConsumptionData
from ._base import Overlay


class Realtime(Overlay):
    """Draw widget"""

    def __init__(self, config, widget_name):
        # Assign base setting
        super().__init__(config, widget_name)
        layout = self.set_grid_layout(gap_vert=self.wcfg["bar_gap"])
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
        layout_reversed = self.wcfg["layout"] != 0
        bar_padx = self.set_padding(self.wcfg["font_size"], self.wcfg["bar_padding"])
        self.max_average_samples = max(self.wcfg["maximum_stint_average_samples"], 2)
        self.average_slot = 1 if self.wcfg["show_stint_average"] else 0
        row_current = self.average_slot
        self.history_slot = min(max(self.wcfg["lap_time_history_count"] + row_current, 1), 100 + row_current)
        row_caption = (self.history_slot + 2) * self.wcfg["swap_upper_caption"]

        # Config units
        self.unit_fuel = units.set_unit_fuel(self.cfg.units["fuel_unit"])

        # Laps
        if self.wcfg["show_laps"]:
            self.width_laps = min(max(int(self.wcfg["laps_width"]), 1), 4)
            self.bars_laps = self.set_rawtext(
                text=DATA.TEXT_PLACEHOLDER * self.width_laps,
                padding=bar_padx,
                width=font_m.width * self.width_laps,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.wcfg["font_color_last_laps"],
                bg_color=self.wcfg["background_color_last_laps"],
                count=self.history_slot + 1,
            )
            self.set_bar_style(self.bars_laps, "laps", row_current, "AVG"[:self.width_laps])
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_laps,
                row_start=1,
                column=self.wcfg["display_order_laps"],
                bottom_to_top=layout_reversed,
            )

        # Stint laps
        if self.wcfg["show_stint_laps"]:
            self.width_stint_laps = min(max(int(self.wcfg["stint_laps_width"]), 1), 4)
            self.bars_stint_laps = self.set_rawtext(
                text=DATA.TEXT_PLACEHOLDER * self.width_stint_laps,
                padding=bar_padx,
                width=font_m.width * self.width_stint_laps,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.wcfg["font_color_stint_last_laps"],
                bg_color=self.wcfg["background_color_stint_last_laps"],
                count=self.history_slot + 1,
            )
            self.set_bar_style(self.bars_stint_laps, "stint_laps", row_current, DATA.TEXT_PLACEHOLDER)
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_stint_laps,
                row_start=1,
                column=self.wcfg["display_order_stint_laps"],
                bottom_to_top=layout_reversed,
            )

        # Time
        if self.wcfg["show_time"]:
            self.bar_style_time = (
                (
                    self.wcfg["font_color_last_time"],
                    self.wcfg["background_color_last_time"],
                ),
                (
                    self.wcfg["font_color_invalid_time"],
                    self.wcfg["background_color_last_time"],
                ),
            )
            self.bars_time = self.set_rawtext(
                text=DATA.TEXT_NOLAPTIME,
                padding=bar_padx,
                width=font_m.width * 8,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_time[0][0],
                bg_color=self.bar_style_time[0][1],
                count=self.history_slot + 1,
            )
            self.set_bar_style(self.bars_time, "time", row_current)
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_time,
                row_start=1,
                column=self.wcfg["display_order_time"],
                bottom_to_top=layout_reversed,
            )

        # Lap time delta
        if self.wcfg["show_delta"]:
            decimals_delta = max(self.wcfg["decimal_places_delta"], 1)
            self.width_delta = 3 + decimals_delta
            self.bars_delta = self.set_rawtext(
                text=f"--.{'-' * decimals_delta}",
                padding=bar_padx,
                width=font_m.width * self.width_delta,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.wcfg["font_color_last_delta"],
                bg_color=self.wcfg["background_color_last_delta"],
                count=self.history_slot + 1,
            )
            self.set_bar_style(self.bars_delta, "delta", row_current)
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_delta,
                row_start=1,
                column=self.wcfg["display_order_delta"],
                bottom_to_top=layout_reversed,
            )

        # Fuel
        if self.wcfg["show_fuel"]:
            if self.wcfg["show_fuel_sign"]:
                self.sign_fuel = units.set_symbol_fuel(self.cfg.units["fuel_unit"])[0].upper()
            else:
                self.sign_fuel = ""
            self.sign_energy = "E" if self.sign_fuel else ""
            decimals_fuel = max(self.wcfg["decimal_places_fuel"], 1)
            self.width_fuel = 2 + decimals_fuel
            self.bars_fuel = self.set_rawtext(
                text=f"-.{'-' * decimals_fuel}{self.sign_fuel}",
                padding=bar_padx,
                width=font_m.width * (self.width_fuel + len(self.sign_fuel)),
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.wcfg["font_color_last_fuel"],
                bg_color=self.wcfg["background_color_last_fuel"],
                count=self.history_slot + 1,
            )
            self.set_bar_style(self.bars_fuel, "fuel", row_current)
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_fuel,
                row_start=1,
                column=self.wcfg["display_order_fuel"],
                bottom_to_top=layout_reversed,
            )

        # Fuel ratio
        if self.wcfg["show_fuel_ratio"]:
            decimals_ratio = max(self.wcfg["decimal_places_fuel_ratio"], 1)
            self.width_ratio = 2 + decimals_ratio
            self.bars_ratio = self.set_rawtext(
                text=f"-.{'-' * decimals_ratio}",
                padding=bar_padx,
                width=font_m.width * self.width_ratio,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.wcfg["font_color_last_fuel_ratio"],
                bg_color=self.wcfg["background_color_last_fuel_ratio"],
                count=self.history_slot + 1,
            )
            self.set_bar_style(self.bars_ratio, "fuel_ratio", row_current)
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_ratio,
                row_start=1,
                column=self.wcfg["display_order_fuel_ratio"],
                bottom_to_top=layout_reversed,
            )

        # Tyre wear
        if self.wcfg["show_wear"]:
            if self.wcfg["show_wear_sign"]:
                self.sign_wear = "%"
            else:
                self.sign_wear = ""
            decimals_wear = max(self.wcfg["decimal_places_wear"], 1)
            self.width_wear = 2 + decimals_wear
            self.bars_wear = self.set_rawtext(
                text=f"-.{'-' * decimals_wear}{self.sign_wear}",
                padding=bar_padx,
                width=font_m.width * (self.width_wear + len(self.sign_wear)),
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.wcfg["font_color_last_wear"],
                bg_color=self.wcfg["background_color_last_wear"],
                count=self.history_slot + 1,
            )
            self.set_bar_style(self.bars_wear, "wear", row_current)
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_wear,
                row_start=1,
                column=self.wcfg["display_order_wear"],
                bottom_to_top=layout_reversed,
            )

        # Caption
        if self.wcfg["show_caption"]:
            self.set_grid_layout_table_caption(layout=layout, row=row_caption)
            if self.wcfg["show_fuel"]:
                self.cap_fuel = layout.itemAtPosition(
                    row_caption, self.wcfg["display_order_fuel"]
                ).widget()

        # Last data
        self.empty_data = ConsumptionData()
        self.last_data_version = -1
        self.last_energy_type = None
        self.update_laps_history(())

    def timerEvent(self, event):
        """Update when vehicle on track"""
        energy_type = self.wcfg["show_virtual_energy_if_available"] and minfo.energy.available
        row = self.average_slot

        # Current laps data
        if self.wcfg["show_laps"]:
            self.update_laps(self.bars_laps[row], api.read.lap.completed() + 1)
        if self.wcfg["show_stint_laps"]:
            self.update_stint_laps(self.bars_stint_laps[row], minfo.history.stintDataCurrent.totalLaps + 1)
        if self.wcfg["show_time"]:
            self.update_time(self.bars_time[row], minfo.delta.lapTimeEstimated)
        if self.wcfg["show_delta"]:
            self.update_delta(self.bars_delta[row], minfo.delta.deltaLast)
        if self.wcfg["show_fuel"]:
            if energy_type:
                fuel = minfo.energy.estimatedConsumption
                sign_fuel = self.sign_energy
            else:
                fuel = self.unit_fuel(minfo.fuel.estimatedConsumption)
                sign_fuel = self.sign_fuel
            if self.wcfg["show_caption"]:
                self.update_fuel_caption(self.cap_fuel, energy_type)
            self.update_fuel(self.bars_fuel[row], fuel, sign_fuel)
        if self.wcfg["show_fuel_ratio"]:
            self.update_ratio(self.bars_ratio[row], minfo.hybrid.fuelEnergyRatio)
        if self.wcfg["show_wear"]:
            if self.wcfg["show_highest_wear"]:
                wear = max(minfo.wheels.estimatedTreadWear)
            else:
                wear = calc.fmean(minfo.wheels.estimatedTreadWear)
            self.update_wear(self.bars_wear[row], wear)

        # History laps data
        if (
            self.last_data_version != minfo.history.consumptionDataVersion
            or self.last_energy_type != energy_type
        ):
            self.last_data_version = minfo.history.consumptionDataVersion
            self.last_energy_type = energy_type
            self.update_laps_history(minfo.history.consumptionDataSet)
            if self.average_slot:
                self.update_laps_average(minfo.history.consumptionDataSet)

    # GUI update methods
    def update_laps(self, target, data):
        """Laps data"""
        if target.last != data:
            target.last = data
            target.text = f"{data:0{self.width_laps}.0f}"[-self.width_laps:]
            target.update()

    def update_stint_laps(self, target, data):
        """Stint laps data"""
        if target.last != data:
            target.last = data
            target.text = f"{data:0{self.width_stint_laps}.0f}"[-self.width_stint_laps:]
            target.update()

    def update_time(self, target, data):
        """Time data"""
        if target.last != data:
            target.last = data
            target.text = calc.sec2laptime_full(data)[:8]
            target.update()

    def update_delta(self, target, data):
        """Delta data"""
        if target.last != data:
            target.last = data
            target.text = f"{calc.sym_max(data, 99.9):+.{self.width_delta}f}"[:self.width_delta].strip(".")
            target.update()

    def update_fuel(self, target, data, sign):
        """Fuel data"""
        if target.last != data:
            target.last = data
            text_fuel = f"{data:.{self.width_fuel}f}"[:self.width_fuel].strip(".")
            target.text = f"{text_fuel}{sign}"
            target.update()

    def update_fuel_caption(self, target, data):
        """Fuel caption"""
        if target.last != data:
            target.last = data
            if data:
                text_caption = self.wcfg["caption_text_virtual_energy"]
            else:
                text_caption = self.wcfg["caption_text_fuel"]
            target.text = text_caption
            target.update()

    def update_ratio(self, target, data):
        """Fuel ratio data"""
        if target.last != data:
            target.last = data
            target.text = f"{data:.{self.width_ratio}f}"[:self.width_ratio].strip(".")
            target.update()

    def update_wear(self, target, data):
        """Wear data"""
        if target.last != data:
            target.last = data
            text_wear = f"{data:.{self.width_wear}f}"[:self.width_wear].strip(".")
            target.text = f"{text_wear}{self.sign_wear}"
            target.update()

    def update_laps_history(self, dataset: list[ConsumptionData]):
        """Laps history data"""
        show_energy = self.wcfg["show_virtual_energy_if_available"]
        row_offset = 1 + self.average_slot
        for index in range(self.history_slot - self.average_slot):
            if index < len(dataset):
                data = dataset[index]
                hidden = False
            else:
                data = self.empty_data
                hidden = not self.wcfg["show_empty_history"]
            next_index = index + 1
            row = index + row_offset

            if self.wcfg["show_laps"]:
                self.update_laps(self.bars_laps[row], data.lapNumber)
                self.bars_laps[row].setHidden(hidden)

            if self.wcfg["show_stint_laps"]:
                self.update_stint_laps(self.bars_stint_laps[row], data.stintLapNumber)
                self.bars_stint_laps[row].setHidden(hidden)

            if self.wcfg["show_time"]:
                invalid = 1 - data.isValidLap if data.lapTimeLast > 0 else 0
                self.bars_time[row].fg = self.bar_style_time[invalid][0]
                self.bars_time[row].bg = self.bar_style_time[invalid][1]
                self.update_time(self.bars_time[row], data.lapTimeLast)
                self.bars_time[row].setHidden(hidden)

            if self.wcfg["show_delta"]:
                if next_index < len(dataset):
                    last_data = dataset[next_index]
                else:
                    last_data = self.empty_data
                self.update_delta(self.bars_delta[row], data.lapTimeLast - last_data.lapTimeLast)
                self.bars_delta[row].setHidden(hidden)

            if self.wcfg["show_fuel"]:
                if show_energy and data.lastLapUsedEnergy:
                    fuel = data.lastLapUsedEnergy
                    sign_fuel = self.sign_energy
                else:
                    fuel = self.unit_fuel(data.lastLapUsedFuel)
                    sign_fuel = self.sign_fuel
                self.update_fuel(self.bars_fuel[row], fuel, sign_fuel)
                self.bars_fuel[row].setHidden(hidden)

            if self.wcfg["show_fuel_ratio"]:
                fuel_ratio = calc.fuel_to_energy_ratio(data.lastLapUsedFuel, data.lastLapUsedEnergy)
                self.update_ratio(self.bars_ratio[row], fuel_ratio)
                self.bars_ratio[row].setHidden(hidden)

            if self.wcfg["show_wear"]:
                if self.wcfg["show_highest_wear"]:
                    wear = max(data.tyre_wear())
                else:
                    wear = calc.fmean(data.tyre_wear())
                self.update_wear(self.bars_wear[row], wear)
                self.bars_wear[row].setHidden(hidden)

    def update_laps_average(self, dataset: list[ConsumptionData], row: int = 0):
        """Average laps data"""
        show_energy = self.wcfg["show_virtual_energy_if_available"]
        show_highest_wear = self.wcfg["show_highest_wear"]
        max_samples = self.max_average_samples

        samples = 0
        stint_fastest = DATA.MAX_SECONDS
        sum_time = 0
        sum_fuel = 0
        sum_fuel_ratio = 0
        sum_wear = 0

        # Calculate sum
        for data in dataset:
            if samples >= max_samples or data.stintLapNumber <= 1:
                break
            # Time
            laptime_last = data.lapTimeLast
            sum_time += laptime_last
            if stint_fastest > laptime_last:
                stint_fastest = laptime_last
            # Fuel
            energy_used = data.lastLapUsedEnergy
            fuel_used = data.lastLapUsedFuel
            sum_fuel_ratio += calc.fuel_to_energy_ratio(fuel_used, energy_used)
            if show_energy and energy_used:
                sum_fuel += energy_used
            else:
                sum_fuel += fuel_used
            # Tyre
            if show_highest_wear:
                sum_wear += max(data.tyre_wear())
            else:
                sum_wear += calc.fmean(data.tyre_wear())
            # Count samples
            samples += 1

        if samples < 1:
            samples = 1

        # Average laps data
        if self.wcfg["show_time"]:
            average_time = sum_time / samples
            self.update_time(self.bars_time[row], average_time)

        if self.wcfg["show_delta"]:
            if samples > 1:
                average_delta = (sum_time - stint_fastest) / (samples - 1) - stint_fastest
            else:
                average_delta = 0.0
            self.update_delta(self.bars_delta[row], average_delta)

        if self.wcfg["show_fuel"]:
            average_fuel = sum_fuel / samples
            if show_energy and data.lastLapUsedEnergy:
                fuel = average_fuel
                sign_fuel = self.sign_energy
            else:
                fuel = self.unit_fuel(average_fuel)
                sign_fuel = self.sign_fuel
            self.update_fuel(self.bars_fuel[row], fuel, sign_fuel)

        if self.wcfg["show_fuel_ratio"]:
            average_fuel_ratio = sum_fuel_ratio / samples
            self.update_ratio(self.bars_ratio[row], average_fuel_ratio)

        if self.wcfg["show_wear"]:
            average_wear = sum_wear / samples
            self.update_wear(self.bars_wear[row], average_wear)

    # Additional methods
    def set_bar_style(self, target, name: str, row_current: int, replace_text: str = ""):
        """Set bar style"""
        target[row_current].fg = self.wcfg[f"font_color_{name}"]
        target[row_current].bg = self.wcfg[f"background_color_{name}"]
        if row_current:
            target[1 - row_current].fg = self.wcfg["font_color_stint_average"]
            target[1 - row_current].bg = self.wcfg["background_color_stint_average"]
            if replace_text:
                target[1 - row_current].text = replace_text
