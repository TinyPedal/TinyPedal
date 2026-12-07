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
Standings Widget
"""

from .. import api, minfo, units
from .. import calculation as calc
from ..constant import DATA
from ..formatter import random_color_class, shorten_driver_name
from ..process.standings import standings_index_list
from ..userfile.custom_image import load_brand_logo_image
from ..userfile.heatmap import select_compound_color, select_compound_symbol
from ..validator import is_transparent_color
from ._base import Overlay
from ._painter import DeltaLapTime, LapTimeSectors, MultiCompounds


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
        bar_padx = self.set_padding(self.wcfg["font_size"], self.wcfg["bar_padding"])
        row_start = 1 if self.wcfg["show_caption"] else 0
        self.drv_width = max(int(self.wcfg["driver_name_width"]), 1)
        self.veh_width = max(int(self.wcfg["vehicle_name_width"]), 1)
        self.brd_width = max(int(self.wcfg["brand_logo_width"]), 1)
        self.brd_height = max(self.wcfg["font_size"], 1)
        self.cls_width = max(int(self.wcfg["class_width"]), 0)
        self.gap_width = max(int(self.wcfg["time_gap_width"]), 1)
        self.int_width = max(int(self.wcfg["time_interval_width"]), 1)
        self.gap_decimals = max(int(self.wcfg["decimal_places_time_gap"]), 0)
        self.int_decimals = max(int(self.wcfg["decimal_places_time_interval"]), 0)
        self.show_class_separator = self.wcfg["split_gap"] > 0
        self.show_class_timegap = (self.wcfg["enable_multi_class_split_mode"]
            and self.wcfg["show_time_gap_from_same_class"])
        self.show_class_interval = (self.wcfg["enable_multi_class_split_mode"]
            and self.wcfg["show_time_interval_from_same_class"])
        self.max_delta = calc.asym_max(int(self.wcfg["number_of_delta_laptime"]), 2, 5)
        self.nrg_decimals = max(int(self.wcfg["decimal_places_energy_remaining"]), 0)
        self.nrg_width = 3 + self.nrg_decimals + (self.nrg_decimals > 0)
        self.use_decimals = max(int(self.wcfg["decimal_places_energy_usage"]), 1)
        self.use_width = 1 + self.use_decimals + (self.use_decimals > 0)

        self.height_def = font_m.height
        self.height_gap = self.wcfg["split_gap"]

        # Max display players
        if self.wcfg["enable_single_class_exclusive_mode"]:
            max_display_vehicles = self.wcfg["maximum_vehicles_exclusive_mode"]
        elif self.wcfg["enable_multi_class_split_mode"]:
            max_display_vehicles = self.wcfg["maximum_vehicles_split_mode"]
        else:
            max_display_vehicles = self.wcfg["maximum_vehicles_combined_mode"]
        self.veh_range = min(max(int(max_display_vehicles), 5), 126)

        # Empty dataset
        self.pixmap_brandlogo = {}
        self.row_visible = [True] * self.veh_range

        # Driver position
        if self.wcfg["show_position"]:
            self.bar_style_pos = (
                (
                    self.wcfg["font_color_position"],
                    self.wcfg["background_color_position"],
                ),
                (
                    self.wcfg["font_color_player_position"],
                    self.wcfg["background_color_player_position"],
                ),
            )
            self.bars_pos = self.set_rawtext(
                padding=bar_padx,
                width=2 * font_m.width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_pos[0][0],
                bg_color=self.bar_style_pos[0][1],
                count=self.veh_range,
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_pos,
                row_start=row_start,
                column=self.wcfg["display_order_position"],
                hide_start=row_start + 1,
            )
        # Driver position change
        if self.wcfg["show_position_change"]:
            self.bar_style_pgl = (
                (
                    self.wcfg["font_color_position_same"],
                    self.wcfg["background_color_position_same"],
                ),
                (
                    self.wcfg["font_color_position_gain"],
                    self.wcfg["background_color_position_gain"],
                ),
                (
                    self.wcfg["font_color_position_loss"],
                    self.wcfg["background_color_position_loss"],
                ),
                (
                    self.wcfg["font_color_player_position_change"],
                    self.wcfg["background_color_player_position_change"],
                ),
            )
            self.bars_pgl = self.set_rawtext(
                padding=bar_padx,
                width=3 * font_m.width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_pgl[0][0],
                bg_color=self.bar_style_pgl[0][1],
                count=self.veh_range,
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_pgl,
                row_start=row_start,
                column=self.wcfg["display_order_position_change"],
                hide_start=row_start + 1,
            )
        # Driver name
        if self.wcfg["show_driver_name"]:
            self.bar_style_drv = (
                (
                    self.wcfg["font_color_driver_name"],
                    self.wcfg["background_color_driver_name"],
                ),
                (
                    self.wcfg["font_color_player_driver_name"],
                    self.wcfg["background_color_player_driver_name"],
                ),
            )
            self.bars_drv = self.set_rawtext(
                padding=bar_padx,
                width=self.drv_width * font_m.width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_drv[0][0],
                bg_color=self.bar_style_drv[0][1],
                alignment=self.wcfg["driver_name_text_alignment"],
                count=self.veh_range,
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_drv,
                row_start=row_start,
                column=self.wcfg["display_order_driver_name"],
                hide_start=row_start + 1,
            )
        # Vehicle name
        if self.wcfg["show_vehicle_name"]:
            self.bar_style_veh = (
                (
                    self.wcfg["font_color_vehicle_name"],
                    self.wcfg["background_color_vehicle_name"],
                ),
                (
                    self.wcfg["font_color_player_vehicle_name"],
                    self.wcfg["background_color_player_vehicle_name"],
                ),
            )
            self.bars_veh = self.set_rawtext(
                padding=bar_padx,
                width=self.veh_width * font_m.width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_veh[0][0],
                bg_color=self.bar_style_veh[0][1],
                alignment=self.wcfg["vehicle_name_text_alignment"],
                count=self.veh_range,
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_veh,
                row_start=row_start,
                column=self.wcfg["display_order_vehicle_name"],
                hide_start=row_start + 1,
            )
        # Brand logo
        if self.wcfg["show_brand_logo"]:
            self.bar_style_brd = (
                self.wcfg["background_color_brand_logo"],
                self.wcfg["background_color_player_brand_logo"],
            )
            self.bars_brd = self.set_rawimage(
                width=self.brd_width,
                fixed_height=font_m.height,
                bg_color=self.bar_style_brd[0],
                count=self.veh_range,
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_brd,
                row_start=row_start,
                column=self.wcfg["display_order_brand_logo"],
                hide_start=row_start + 1,
            )
        # Time gap
        if self.wcfg["show_time_gap"]:
            self.bar_style_gap = (
                (
                    self.wcfg["font_color_time_gap"],
                    self.wcfg["background_color_time_gap"],
                ),
                (
                    self.wcfg["font_color_player_time_gap"],
                    self.wcfg["background_color_player_time_gap"],
                ),
            )
            self.bars_gap = self.set_rawtext(
                padding=bar_padx,
                width=self.gap_width * font_m.width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_gap[0][0],
                bg_color=self.bar_style_gap[0][1],
                count=self.veh_range,
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_gap,
                row_start=row_start,
                column=self.wcfg["display_order_time_gap"],
                hide_start=row_start + 1,
            )
        # Time interval
        if self.wcfg["show_time_interval"]:
            self.bar_style_int = (
                (
                    self.wcfg["font_color_time_interval"],
                    self.wcfg["background_color_time_interval"],
                ),
                (
                    self.wcfg["font_color_player_time_interval"],
                    self.wcfg["background_color_player_time_interval"],
                ),
            )
            self.bars_int = self.set_rawtext(
                padding=bar_padx,
                width=self.int_width * font_m.width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_int[0][0],
                bg_color=self.bar_style_int[0][1],
                count=self.veh_range,
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_int,
                row_start=row_start,
                column=self.wcfg["display_order_time_interval"],
                hide_start=row_start + 1,
            )
        # Vehicle laptime
        if self.wcfg["show_laptime"]:
            self.bar_style_lpt = (
                (
                    self.wcfg["font_color_laptime"],
                    self.wcfg["background_color_laptime"],
                ),
                (
                    self.wcfg["font_color_player_laptime"],
                    self.wcfg["background_color_player_laptime"],
                ),
                (
                    self.wcfg["font_color_fastest_last_laptime"],
                    self.wcfg["background_color_fastest_last_laptime"],
                ),
                (
                    self.wcfg["font_color_player_fastest_last_laptime"],
                    self.wcfg["background_color_player_fastest_last_laptime"],
                ),
            )
            self.show_laptime_sectors = bool(self.wcfg.get("show_laptime_sectors", True))
            sector_colors = (
                self.wcfg.get("font_color_laptime_sector_pending", "#555555"),
                self.wcfg.get("font_color_laptime_sector_slower", "#FFCC00"),
                self.wcfg.get("font_color_laptime_sector_personal_best", "#2ECC71"),
                self.wcfg.get("font_color_laptime_sector_class_best", "#CC44FF"),
            )
            self.bars_lpt = tuple(
                LapTimeSectors(
                    parent=self,
                    padding=bar_padx,
                    width=8 * font_m.width,
                    fixed_height=font_m.height,
                    offset_y=font_m.voffset,
                    fg_color=self.bar_style_lpt[0][0],
                    bg_color=self.bar_style_lpt[0][1],
                    sector_colors=sector_colors,
                    show_sectors=self.show_laptime_sectors,
                )
                for _ in range(self.veh_range)
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_lpt,
                row_start=row_start,
                column=self.wcfg["display_order_laptime"],
                hide_start=row_start + 1,
            )
        # Vehicle best laptime
        if self.wcfg["show_best_laptime"]:
            self.bar_style_blp = (
                (
                    self.wcfg["font_color_best_laptime"],
                    self.wcfg["background_color_best_laptime"],
                ),
                (
                    self.wcfg["font_color_player_best_laptime"],
                    self.wcfg["background_color_player_best_laptime"],
                ),
            )
            self.bars_blp = self.set_rawtext(
                padding=bar_padx,
                width=8 * font_m.width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_blp[0][0],
                bg_color=self.bar_style_blp[0][1],
                count=self.veh_range,
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_blp,
                row_start=row_start,
                column=self.wcfg["display_order_best_laptime"],
                hide_start=row_start + 1,
            )
        # Vehicle average laptime
        if self.wcfg["show_average_laptime"]:
            self.bar_style_alp = (
                (
                    self.wcfg["font_color_average_laptime"],
                    self.wcfg["background_color_average_laptime"],
                ),
                (
                    self.wcfg["font_color_player_average_laptime"],
                    self.wcfg["background_color_player_average_laptime"],
                ),
            )
            self.bars_alp = self.set_rawtext(
                padding=bar_padx,
                width=8 * font_m.width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_alp[0][0],
                bg_color=self.bar_style_alp[0][1],
                count=self.veh_range,
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_alp,
                row_start=row_start,
                column=self.wcfg["display_order_average_laptime"],
                hide_start=row_start + 1,
            )
        # Delta laptime
        if self.wcfg["show_delta_laptime"]:
            self.bar_style_dlt = (
                self.wcfg["background_color_delta_laptime"],
                self.wcfg["background_color_player_delta_laptime"],
            )
            self.bars_dlt = tuple(
                DeltaLapTime(
                    parent=self,
                    count=self.max_delta,
                    padding=bar_padx,
                    width=font_m.width * 4,
                    height=font_m.height,
                    offset_y=font_m.voffset,
                    fg_color=self.wcfg["font_color_delta_laptime"],
                    bg_color=self.wcfg["background_color_delta_laptime"],
                    fg_color_gain=self.wcfg["font_color_delta_laptime_gain"],
                    fg_color_loss=self.wcfg["font_color_delta_laptime_loss"],
                    fg_color_player=self.wcfg["font_color_player_delta_laptime"],
                    inverted=self.wcfg["show_inverted_delta_laptime_layout"],
                )
                for _ in range(self.veh_range)
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_dlt,
                row_start=row_start,
                column=self.wcfg["display_order_delta_laptime"],
                hide_start=row_start + 1,
            )
        # Position in class
        if self.wcfg["show_position_in_class"]:
            self.bar_style_pic = (
                (
                    self.wcfg["font_color_position_in_class"],
                    self.wcfg["background_color_position_in_class"],
                ),
                (
                    self.wcfg["font_color_player_position_in_class"],
                    self.wcfg["background_color_player_position_in_class"],
                ),
            )
            self.bars_pic = self.set_rawtext(
                padding=bar_padx,
                width=2 * font_m.width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_pic[0][0],
                bg_color=self.bar_style_pic[0][1],
                count=self.veh_range,
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_pic,
                row_start=row_start,
                column=self.wcfg["display_order_position_in_class"],
                hide_start=row_start + 1,
            )
        # Vehicle class
        if self.wcfg["show_class"]:
            self.bars_cls = self.set_rawtext(
                padding=bar_padx,
                width=self.cls_width * font_m.width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.wcfg["font_color_class"],
                bg_color=self.wcfg["background_color_class"],
                count=self.veh_range,
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_cls,
                row_start=row_start,
                column=self.wcfg["display_order_class"],
                hide_start=row_start + 1,
            )
        # Vehicle in pit
        if self.wcfg["show_pit_status"]:
            self.pit_status_text = (
                self.wcfg["none_status_text"],  # 0
                self.wcfg["pit_status_text"],  # 1
                self.wcfg["garage_status_text"],  # 2
                self.wcfg["yellow_flag_status_text"],  # 3
                self.wcfg["finish_status_text"],  # 4
                self.wcfg["drive_through_status_text"],  # 5
                self.wcfg["stop_go_status_text"],  # 6
                self.wcfg["disqualify_status_text"],  # 7
            )
            self.bar_style_pit = (
                (
                    self.wcfg["font_color_none_status"],
                    self.wcfg["background_color_none_status"],
                ),
                (
                    self.wcfg["font_color_pit"],
                    self.wcfg["background_color_pit"],
                ),
                (
                    self.wcfg["font_color_garage"],
                    self.wcfg["background_color_garage"],
                ),
                (
                    self.wcfg["font_color_yellow_flag"],
                    self.wcfg["background_color_yellow_flag"],
                ),
                (
                    self.wcfg["font_color_finish"],
                    self.wcfg["background_color_finish"],
                ),
                (
                    self.wcfg["font_color_drive_through"],
                    self.wcfg["background_color_drive_through"],
                ),
                (
                    self.wcfg["font_color_stop_go"],
                    self.wcfg["background_color_stop_go"],
                ),
                (
                    self.wcfg["font_color_disqualify"],
                    self.wcfg["background_color_disqualify"],
                ),
            )
            self.bars_pit = self.set_rawtext(
                padding=bar_padx,
                width=max(map(len, self.pit_status_text)) * font_m.width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_pit[0][0],
                bg_color=self.bar_style_pit[0][1],
                alignment=self.wcfg["pit_status_text_alignment"],
                count=self.veh_range,
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_pit,
                row_start=row_start,
                column=self.wcfg["display_order_pit_status"],
                hide_start=row_start + 1,
            )
        # Tyre compound
        if self.wcfg["show_tyre_compound"]:
            use_dots = bool(self.wcfg.get("show_compound_as_dots", True))
            self.count_tcp = 4 if (self.wcfg["show_compound_for_each_wheel"] or use_dots) else 1
            self.bar_style_tcp = (
                (
                    self.wcfg["font_color_tyre_compound"],
                    self.wcfg["background_color_tyre_compound"],
                ),
                (
                    self.wcfg["font_color_player_tyre_compound"],
                    self.wcfg["background_color_player_tyre_compound"],
                ),
            )
            self.bars_tcp = tuple(
                MultiCompounds(
                    parent=self,
                    count=self.count_tcp,
                    spacing=max(self.wcfg["tyre_compound_spacing"], 0),
                    padding=bar_padx,
                    width=font_m.width,
                    height=font_m.height,
                    offset_y=font_m.voffset,
                    fg_color=self.bar_style_tcp[0][0],
                    bg_color=self.bar_style_tcp[0][1],
                    as_dots=use_dots,
                )
                for _ in range(self.veh_range)
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_tcp,
                row_start=row_start,
                column=self.wcfg["display_order_tyre_compound"],
                hide_start=row_start + 1,
            )
        # Pitstop count
        if self.wcfg["show_pitstop_count"]:
            self.bar_style_psc = (
                (
                    self.wcfg["font_color_pitstop_count"],
                    self.wcfg["background_color_pitstop_count"],
                ),
                (
                    self.wcfg["font_color_player_pitstop_count"],
                    self.wcfg["background_color_player_pitstop_count"],
                ),
                (
                    self.wcfg["font_color_pit_request"],
                    self.wcfg["background_color_pit_request"],
                ),
                (
                    self.wcfg["font_color_penalty_count"],
                    self.wcfg["background_color_penalty_count"],
                ),
            )
            self.bars_psc = self.set_rawtext(
                padding=bar_padx,
                width=2 * font_m.width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_psc[0][0],
                bg_color=self.bar_style_psc[0][1],
                count=self.veh_range,
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_psc,
                row_start=row_start,
                column=self.wcfg["display_order_pitstop_count"],
                hide_start=row_start + 1,
            )
        # Remaining energy
        if self.wcfg["show_energy_remaining"]:
            self.bar_style_nrg = (
                (
                    self.wcfg["font_color_energy_remaining_unavailable"],
                    self.wcfg["background_color_energy_remaining"],
                ),
                (
                    self.wcfg["font_color_energy_remaining_high"],
                    self.wcfg["background_color_energy_remaining"],
                ),
                (
                    self.wcfg["font_color_energy_remaining_low"],
                    self.wcfg["background_color_energy_remaining"],
                ),
                (
                    self.wcfg["font_color_energy_remaining_critical"],
                    self.wcfg["background_color_energy_remaining"],
                ),
                (
                    self.wcfg["font_color_player_energy_remaining"],
                    self.wcfg["background_color_player_energy_remaining"],
                ),
            )
            self.bars_nrg = self.set_rawtext(
                padding=bar_padx,
                width=self.nrg_width * font_m.width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_nrg[0][0],
                bg_color=self.bar_style_nrg[0][1],
                count=self.veh_range,
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_nrg,
                row_start=row_start,
                column=self.wcfg["display_order_energy_remaining"],
                hide_start=row_start + 1,
            )
        # Energy usage
        if self.wcfg["show_energy_usage"]:
            self.bar_style_use = (
                (
                    self.wcfg["font_color_energy_usage"],
                    self.wcfg["background_color_energy_usage"],
                ),
                (
                    self.wcfg["font_color_player_energy_usage"],
                    self.wcfg["background_color_player_energy_usage"],
                ),
            )
            min_use_width = self.use_width + (
                self.wcfg["show_last_energy_usage"]
                and self.wcfg["show_average_energy_usage"]
            ) * (1 + self.use_width)
            self.bars_use = self.set_rawtext(
                padding=bar_padx,
                width=min_use_width * font_m.width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_use[0][0],
                bg_color=self.bar_style_use[0][1],
                count=self.veh_range,
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_use,
                row_start=row_start,
                column=self.wcfg["display_order_energy_usage"],
                hide_start=row_start + 1,
            )
        # Vehicle integrity
        if self.wcfg["show_vehicle_integrity"]:
            self.bar_style_dmg = (
                (
                    self.wcfg["font_color_vehicle_integrity_full"],
                    self.wcfg["background_color_vehicle_integrity"],
                ),
                (
                    self.wcfg["font_color_vehicle_integrity_high"],
                    self.wcfg["background_color_vehicle_integrity"],
                ),
                (
                    self.wcfg["font_color_vehicle_integrity_low"],
                    self.wcfg["background_color_vehicle_integrity"],
                ),
                (
                    self.wcfg["font_color_player_vehicle_integrity"],
                    self.wcfg["background_color_player_vehicle_integrity"],
                ),
            )
            self.bars_dmg = self.set_rawtext(
                padding=bar_padx,
                width=1 * font_m.width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_dmg[0][0],
                bg_color=self.bar_style_dmg[0][1],
                count=self.veh_range,
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_dmg,
                row_start=row_start,
                column=self.wcfg["display_order_vehicle_integrity"],
                hide_start=row_start + 1,
            )
        # Incidents
        if self.wcfg["show_incidents"]:
            self.bar_style_icd = (
                (
                    self.wcfg["font_color_incidents_low"],
                    self.wcfg["background_color_incidents_low"],
                ),
                (
                    self.wcfg["font_color_incidents_high"],
                    self.wcfg["background_color_incidents_high"],
                ),
                (
                    self.wcfg["font_color_incidents_extreme"],
                    self.wcfg["background_color_incidents_extreme"],
                ),
                (
                    self.wcfg["font_color_player_incidents"],
                    self.wcfg["background_color_player_incidents"],
                ),
            )
            self.bars_icd = self.set_rawtext(
                padding=bar_padx,
                width=3 * font_m.width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_icd[0][0],
                bg_color=self.bar_style_icd[0][1],
                count=self.veh_range,
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_icd,
                row_start=row_start,
                column=self.wcfg["display_order_incidents"],
                hide_start=row_start + 1,
            )
        # Track limits points
        if self.wcfg["show_track_limits_points"]:
            self.bar_style_tlp = (
                (
                    self.wcfg["font_color_track_limits_points"],
                    self.wcfg["background_color_track_limits_points"],
                ),
                (
                    self.wcfg["font_color_player_track_limits_points"],
                    self.wcfg["background_color_player_track_limits_points"],
                ),
            )
            self.bars_tlp = self.set_rawtext(
                padding=bar_padx,
                width=4 * font_m.width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_tlp[0][0],
                bg_color=self.bar_style_tlp[0][1],
                count=self.veh_range,
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_tlp,
                row_start=row_start,
                column=self.wcfg["display_order_track_limits_points"],
                hide_start=row_start + 1,
            )
        # Stint laps
        if self.wcfg["show_stint_laps"]:
            self.bar_style_stl = (
                (
                    self.wcfg["font_color_stint_laps"],
                    self.wcfg["background_color_stint_laps"],
                ),
                (
                    self.wcfg["font_color_player_stint_laps"],
                    self.wcfg["background_color_player_stint_laps"],
                ),
            )
            self.bars_stl = self.set_rawtext(
                padding=bar_padx,
                width=5 * font_m.width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_stl[0][0],
                bg_color=self.bar_style_stl[0][1],
                count=self.veh_range,
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_stl,
                row_start=row_start,
                column=self.wcfg["display_order_stint_laps"],
                hide_start=row_start + 1,
            )
        # Speed trap
        if self.wcfg["show_speed_trap"]:
            self.unit_speed = units.set_unit_speed(self.cfg.units["speed_unit"])
            self.bar_style_spd = (
                (
                    self.wcfg["font_color_speed_trap"],
                    self.wcfg["background_color_speed_trap"],
                ),
                (
                    self.wcfg["font_color_player_speed_trap"],
                    self.wcfg["background_color_player_speed_trap"],
                ),
            )
            self.bars_spd = self.set_rawtext(
                padding=bar_padx,
                width=5 * font_m.width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_spd[0][0],
                bg_color=self.bar_style_spd[0][1],
                count=self.veh_range,
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_spd,
                row_start=row_start,
                column=self.wcfg["display_order_speed_trap"],
                hide_start=row_start + 1,
            )
        # Lift and coast time
        if self.wcfg["show_lift_and_coast_time"]:
            self.bar_style_lic = (
                (
                    self.wcfg["font_color_lift_and_coast_time"],
                    self.wcfg["background_color_lift_and_coast_time"],
                ),
                (
                    self.wcfg["font_color_lift_and_coast_highlight"],
                    self.wcfg["background_color_lift_and_coast_highlight"],
                ),
                (
                    self.wcfg["font_color_player_lift_and_coast_time"],
                    self.wcfg["background_color_player_lift_and_coast_time"],
                ),
            )
            self.bars_lic = self.set_rawtext(
                padding=bar_padx,
                width=4 * font_m.width,
                fixed_height=font_m.height,
                offset_y=font_m.voffset,
                fg_color=self.bar_style_lic[0][0],
                bg_color=self.bar_style_lic[0][1],
                count=self.veh_range,
            )
            self.set_grid_layout_table_column(
                layout=layout,
                targets=self.bars_lic,
                row_start=row_start,
                column=self.wcfg["display_order_lift_and_coast_time"],
                hide_start=row_start + 1,
            )

        # Caption
        if self.wcfg["show_caption"]:
            # Hide pit status caption if none status background is transparent
            if is_transparent_color(self.wcfg["background_color_none_status"]):
                transparent_columns = ("pit_status",)
            else:
                transparent_columns = ()
            self.set_grid_layout_table_caption(
                layout=layout,
                padding=bar_padx,
                transparent_columns=transparent_columns,
            )

        # Last data
        self.gen_standings = standings_index_list(
            veh_info=minfo.vehicles,
            is_exclusive_mode=self.wcfg["enable_single_class_exclusive_mode"],
            is_split_mode=self.wcfg["enable_multi_class_split_mode"],
            min_top_veh=self.wcfg["minimum_top_vehicles"],
            veh_limit_exclusive=self.wcfg["maximum_vehicles_exclusive_mode"],
            veh_limit_combined=self.wcfg["maximum_vehicles_combined_mode"],
            veh_limit_other=self.wcfg["maximum_vehicles_per_split_others"],
            veh_limit_player=self.wcfg["maximum_vehicles_per_split_player"],
        )

    def timerEvent(self, event):
        """Update when vehicle on track"""
        _option = self.wcfg  # reduce lookup in loop

        standings_list = next(self.gen_standings)
        in_race = api.read.session.in_race()
        total_std_idx = len(standings_list) - 1  # skip final -1 index
        veh_dataset = minfo.vehicles.dataSet
        plr_data = minfo.vehicles.playerData
        class_leader_laptime_best = DATA.MAX_SECONDS

        # Standings update
        for idx in range(self.veh_range):

            if idx < total_std_idx:
                std_idx = standings_list[idx]
            else:
                std_idx = -2

            # Set row state: 0 - show, 1 - draw gap, 2 - hide
            if std_idx >= -1:
                self.row_visible[idx] = True
                state = (std_idx == -1)
            elif not self.row_visible[idx]:
                continue  # skip update if already empty
            else:
                self.row_visible[idx] = False
                state = 2

            # Get vehicle dataset
            data = veh_dataset[std_idx]
            # Highlighted player
            hi_player = _option["show_player_highlighted"] and data.isPlayer
            # Driver position
            if _option["show_position"]:
                self.update_pos(self.bars_pos[idx], data.positionOverall, hi_player, state)
            # Driver position change
            if _option["show_position_change"]:
                if _option["show_position_change_in_class"]:
                    pos_diff = data.qualifyInClass - data.positionInClass
                else:
                    pos_diff = data.qualifyOverall - data.positionOverall
                self.update_pgl(self.bars_pgl[idx], pos_diff, hi_player, state)
            # Driver name
            if _option["show_driver_name"]:
                self.update_drv(self.bars_drv[idx], data.driverName, hi_player, state)
            # Vehicle name
            if _option["show_vehicle_name"]:
                if _option["show_vehicle_brand_as_name"]:
                    vehicle_name = data.brandName
                else:
                    vehicle_name = data.vehicleName
                self.update_veh(self.bars_veh[idx], vehicle_name, hi_player, state)
            # Brand logo
            if _option["show_brand_logo"]:
                self.update_brd(self.bars_brd[idx], data.brandName, hi_player, state)
            # Time gap
            if _option["show_time_gap"]:
                if in_race:
                    if self.show_class_timegap:
                        time_gap = self.gap_to_leader_race(data.gapBehindLeaderInClass, data.positionInClass)
                    else:
                        time_gap = self.gap_to_leader_race(data.gapBehindLeader, data.positionOverall)
                else:
                    if self.show_class_timegap:
                        if data.positionInClass == 1:
                            class_leader_laptime_best = data.bestLapTime
                        time_gap = self.gap_to_leader_best(data.positionInClass, data.bestLapTime, class_leader_laptime_best)
                    else:
                        time_gap = self.gap_to_leader_best(data.positionOverall, data.bestLapTime, minfo.vehicles.leaderData.bestLapTime)
                self.update_gap(self.bars_gap[idx], time_gap, hi_player, state)
            # Time interval
            if _option["show_time_interval"]:
                if self.show_class_interval:
                    time_int = (data.positionInClass, data.gapBehindNextInClass)
                else:
                    time_int = (data.positionOverall, data.gapBehindNext)
                self.update_int(self.bars_int[idx], time_int, hi_player, state)
            # Vehicle laptime
            if _option["show_laptime"]:
                show_pit_timer = False
                if _option["show_pitstop_duration_while_requested_pitstop"] and plr_data.pitRequested:
                    laptime = self.set_pittime(data.inPit, data.pitTimer.elapsed)
                    is_class_best = False
                    show_pit_timer = True
                elif in_race or _option["show_best_laptime"]:
                    if data.pitTimer.pitting:
                        laptime = self.set_pittime(data.inPit, data.pitTimer.elapsed)
                        is_class_best = False
                        show_pit_timer = True
                    else:
                        laptime = self.set_laptime(data.lastLapTime)
                        is_class_best = data.isClassFastestLastLap
                else:
                    laptime = self.set_laptime(data.bestLapTime)
                    is_class_best = False
                sector_states = data.sectorHistory.sectorStates if (self.show_laptime_sectors and not show_pit_timer) else ()
                self.update_lpt(self.bars_lpt[idx], laptime, is_class_best, sector_states, hi_player, state)
            # Vehicle best laptime
            if _option["show_best_laptime"]:
                if in_race and _option["show_best_laptime_from_recent_laps_in_race"]:
                    laptime = data.lapTimeHistory.best
                else:
                    laptime = data.bestLapTime
                self.update_blp(self.bars_blp[idx], laptime, hi_player, state)
            # Vehicle average laptime
            if _option["show_average_laptime"]:
                self.update_alp(self.bars_alp[idx], data.lapTimeHistory.average, hi_player, state)
            # Position in class
            if _option["show_position_in_class"]:
                self.update_pic(self.bars_pic[idx], data.positionInClass, data.vehicleClass, hi_player, state)
            # Vehicle class
            if _option["show_class"]:
                self.update_cls(self.bars_cls[idx], data.vehicleClass, state)
            # Vehicle in pit
            if _option["show_pit_status"]:
                if data.finishState > 0:
                    if data.finishState == 3:  # disqualify
                        status_index = -1
                    else:  # finished
                        status_index = 4
                elif data.penaltyType > 0:  # penalty
                    status_index = 4 + data.penaltyType
                elif data.inPit > 0:  # pit & garage
                    status_index = data.inPit
                elif data.isYellow:  # yellow flag
                    status_index = 3
                else:  # none
                    status_index = 0
                self.update_pit(self.bars_pit[idx], status_index, state)
            # Tyre compound
            if _option["show_tyre_compound"]:
                self.update_tcp(self.bars_tcp[idx], data.tireCompoundName, hi_player, state)
            # Pitstop count
            if _option["show_pitstop_count"]:
                self.update_psc(self.bars_psc[idx], data.numPitStops, data.pitRequested, hi_player, state)
            # Delta laptime
            if _option["show_delta_laptime"]:
                delta_lap = calc.delta_laptime(data.lapTimeHistory.data, plr_data.lapTimeHistory.data, self.max_delta)
                self.update_dlt(self.bars_dlt[idx], delta_lap, hi_player, state)
            # Remaining energy
            if _option["show_energy_remaining"]:
                self.update_nrg(self.bars_nrg[idx], data.energyRemaining, hi_player, state)
            # Energy usage
            if _option["show_energy_usage"]:
                nrg_usage = data.energyHistory.used
                nrg_average = data.energyHistory.average
                if nrg_usage <= 0:
                    nrg_usage = data.fuelHistory.used
                    nrg_average = data.fuelHistory.average
                self.update_use(self.bars_use[idx], nrg_usage, nrg_average, hi_player, state)
            # Vehicle integrity
            if _option["show_vehicle_integrity"]:
                self.update_dmg(self.bars_dmg[idx], data.vehicleIntegrity, hi_player, state)
            # Incidents
            if _option["show_incidents"]:
                self.update_icd(self.bars_icd[idx], data.incidents, hi_player, state)
            # Track limits points
            if _option["show_track_limits_points"]:
                self.update_tlp(self.bars_tlp[idx], data.trackLimitsPoints, hi_player, state)
            # Stint laps
            if _option["show_stint_laps"]:
                self.update_stl(self.bars_stl[idx], data.currentStintLaps, data.estimatedStintLaps, hi_player, state)
            # Speed trap
            if _option["show_speed_trap"]:
                self.update_spd(self.bars_spd[idx], data.speedTrap.speed, hi_player, state)
            # Lift and coast time
            if _option["show_lift_and_coast_time"]:
                self.update_lic(self.bars_lic[idx], data.licoTimer.elapsed, data.licoTimer.idling, hi_player, state)

    # GUI update methods
    def update_pos(self, target, *data):
        """Driver position"""
        if target.last != data:
            target.last = data
            target.text = f"{data[0]:02d}"
            target.fg, target.bg = self.bar_style_pos[data[1]]
            self.toggle_visibility(target, data[-1])

    def update_pgl(self, target, *data):
        """Driver position change (gain/loss)"""
        if target.last != data:
            target.last = data
            pos_diff = data[0]
            if pos_diff > 0:
                text = f"▲{pos_diff:>2}"
                color_index = 1
            elif pos_diff < 0:
                text = f"▼{-pos_diff:>2}"
                color_index = 2
            else:
                text = "- 0"
                color_index = 0
            if data[1]:
                color_index = 3
            target.text = text
            target.fg, target.bg = self.bar_style_pgl[color_index]
            self.toggle_visibility(target, data[-1])

    def update_drv(self, target, *data):
        """Driver name"""
        if target.last != data:
            target.last = data
            if self.wcfg["driver_name_shorten"]:
                text = shorten_driver_name(data[0])
            else:
                text = data[0]
            if self.wcfg["driver_name_uppercase"]:
                text = text.upper()
            text = f"{text:.{self.drv_width}}"
            target.text = text
            target.fg, target.bg = self.bar_style_drv[data[1]]
            self.toggle_visibility(target, data[-1])

    def update_veh(self, target, *data):
        """Vehicle name"""
        if target.last != data:
            target.last = data
            text = data[0]
            if self.wcfg["vehicle_name_uppercase"]:
                text = text.upper()
            text = f"{text:.{self.veh_width}}"
            target.text = text
            target.fg, target.bg = self.bar_style_veh[data[1]]
            self.toggle_visibility(target, data[-1])

    def update_brd(self, target, *data):
        """Brand logo"""
        if target.last != data:
            target.last = data
            target.image = self.set_brand_logo(data[0])
            target.bg = self.bar_style_brd[data[1]]
            self.toggle_visibility(target, data[-1])

    def update_gap(self, target, *data):
        """Time gap"""
        if target.last != data:
            target.last = data
            target.text = data[0][:self.gap_width].strip(".")
            target.fg, target.bg = self.bar_style_gap[data[1]]
            self.toggle_visibility(target, data[-1])

    def update_int(self, target, *data):
        """Time interval"""
        if target.last != data:
            target.last = data
            target.text = self.int_to_next(*data[0])[:self.int_width].strip(".")
            target.fg, target.bg = self.bar_style_int[data[1]]
            self.toggle_visibility(target, data[-1])

    def update_lpt(self, target, *data):
        """Vehicle laptime"""
        if target.last != data:
            target.last = data
            if self.wcfg["show_highlighted_fastest_last_laptime"] and data[1]:
                color_index = 2 + data[3]
            else:
                color_index = data[3]
            target.text = data[0][:8]
            target.sectors = data[2]
            target.fg, target.bg = self.bar_style_lpt[color_index]
            self.toggle_visibility(target, data[-1])

    def update_blp(self, target, *data):
        """Vehicle best laptime"""
        if target.last != data:
            target.last = data
            target.text = self.set_laptime(data[0])[:8]
            target.fg, target.bg = self.bar_style_blp[data[1]]
            self.toggle_visibility(target, data[-1])

    def update_alp(self, target, *data):
        """Vehicle average laptime"""
        if target.last != data:
            target.last = data
            target.text = self.set_laptime(data[0])[:8]
            target.fg, target.bg = self.bar_style_alp[data[1]]
            self.toggle_visibility(target, data[-1])

    def update_dlt(self, target, *data):
        """Vehicle delta laptime"""
        if target.last != data:
            target.last = data
            is_player = data[1]
            target.is_player = is_player
            target.delta = data[0]
            target.bg = self.bar_style_dlt[is_player]
            self.toggle_visibility(target, data[-1])

    def update_pic(self, target, *data):
        """Position in class"""
        if target.last != data:
            target.last = data
            if data[2]:  # player
                style = self.bar_style_pic[1]
            elif self.wcfg["show_class_style_for_position_in_class"]:
                style = (self.wcfg["font_color_position_in_class"], self.set_class_style(data[1])[1])
            else:
                style = self.bar_style_pic[0]
            target.text = f"{data[0]:02d}"
            target.fg, target.bg = style
            self.toggle_visibility(target, data[-1])

    def update_cls(self, target, *data):
        """Vehicle class"""
        if target.last != data:
            target.last = data
            text, bg_color = self.set_class_style(data[0])
            target.text = text[:self.cls_width]
            target.fg, target.bg = (self.wcfg["font_color_class"], bg_color)
            self.toggle_visibility(target, data[-1])

    def update_pit(self, target, *data):
        """Vehicle in pit"""
        if target.last != data:
            target.last = data
            index = data[0]
            target.text = self.pit_status_text[index]
            target.fg, target.bg = self.bar_style_pit[index]
            self.toggle_visibility(target, data[-1])

    def update_tcp(self, target, *data):
        """Tyre compound"""
        if target.last != data:
            target.last = data
            color = self.bar_style_tcp[data[1]]
            target.bg = color[1]
            show_color_by_type = (
                (not data[1] and self.wcfg["show_compound_color_by_type"])
                or getattr(target, "as_dots", False)
            )
            # Single compound
            if self.count_tcp == 1:
                compound = data[0][0]
                for name in data[0]:
                    if name != compound:
                        target.compounds = (self.wcfg["mixed_compound_symbol"][:1],)
                        if show_color_by_type:
                            target.colors = (self.wcfg["font_color_mixed_compound"],)
                        else:
                            target.colors = (color[0],)
                        break
                else:
                    target.compounds = (select_compound_symbol(compound),)
                    if show_color_by_type:
                        target.colors = (select_compound_color(compound),)
                    else:
                        target.colors = (color[0],)
            # All compounds
            else:
                target.compounds = tuple(select_compound_symbol(name) for name in data[0])
                if show_color_by_type:
                    target.colors = tuple(select_compound_color(name) for name in data[0])
                else:
                    target.colors = (color[0],) * self.count_tcp
            self.toggle_visibility(target, data[-1])

    def update_psc(self, target, *data):
        """Pitstop count"""
        if target.last != data:
            target.last = data
            if data[0] < 0:
                color_index = 3
            elif self.wcfg["show_pit_request"] and data[1]:
                color_index = 2
            elif data[2]:  # highlighted player
                color_index = 1
            else:
                color_index = 0
            if data[0] == 0:
                text = DATA.TEXT_PLACEHOLDER
            else:
                text = f"{data[0]}"
            target.text = text
            target.fg, target.bg = self.bar_style_psc[color_index]
            self.toggle_visibility(target, data[-1])

    def update_nrg(self, target, *data):
        """Remaining energy"""
        if target.last != data:
            target.last = data
            ve = data[0]
            if data[1]:  # highlighted player
                color_index = 4
            elif ve <= -1:  # unavailable
                color_index = 0
            elif ve <= 0.1:  # 10% remaining
                color_index = 3
            elif ve <= 0.3:  # 30% remaining
                color_index = 2
            else:
                color_index = 1
            if ve <= -1:
                text = DATA.TEXT_PLACEHOLDER * self.nrg_width
            else:
                text = f"{ve:0{self.nrg_width}.{self.nrg_decimals}%}"[:self.nrg_width]
            target.text = text
            target.fg, target.bg = self.bar_style_nrg[color_index]
            self.toggle_visibility(target, data[-1])

    def update_use(self, target, *data):
        """Energy usage"""
        if target.last != data:
            target.last = data
            text = ""
            if self.wcfg["show_last_energy_usage"] or not self.wcfg["show_average_energy_usage"]:
                used = data[0]
                if used <= 0:
                    text = DATA.TEXT_PLACEHOLDER * self.use_width
                else:
                    text = f"{used * 100:.{self.use_decimals}f}"[:self.use_width]
            if self.wcfg["show_average_energy_usage"]:
                average = data[1]
                if average <= 0:
                    text_avg = DATA.TEXT_PLACEHOLDER * self.use_width
                else:
                    text_avg = f"{average * 100:.{self.use_decimals}f}"[:self.use_width]
                if text:
                    text = f"{text}/{text_avg}"
                else:
                    text = text_avg
            target.text = text
            target.fg, target.bg = self.bar_style_use[data[2]]
            target.update()
            self.toggle_visibility(target, data[-1])

    def update_dmg(self, target, *data):
        """Vehicle integrity"""
        if target.last != data:
            target.last = data
            hp = int(data[0] * 10)
            if data[1]:  # highlighted player
                color_index = 3
            elif hp >= 10:  # full integrity
                color_index = 0
            elif hp > 5:  # high
                color_index = 1
            else:  # low
                color_index = 2
            if hp >= 10:
                text = DATA.TEXT_PLACEHOLDER
            else:
                if hp < 0:
                    hp = 0
                text = f"{hp:d}"
            target.text = text
            target.fg, target.bg = self.bar_style_dmg[color_index]
            self.toggle_visibility(target, data[-1])

    def update_icd(self, target, *data):
        """Incidents"""
        if target.last != data:
            target.last = data
            score = data[0]
            if data[1]:  # highlighted player
                color_index = 3
            elif score >= self.wcfg["incidents_extreme_threshold"]:
                color_index = 2
            elif score >= self.wcfg["incidents_high_threshold"]:
                color_index = 1
            else:
                color_index = 0
            target.text = f"x{score:d}"
            target.fg, target.bg = self.bar_style_icd[color_index]
            self.toggle_visibility(target, data[-1])

    def update_tlp(self, target, *data):
        """Track limits points"""
        if target.last != data:
            target.last = data
            target.text = f"{data[0]:.2f}"[:4]
            target.fg, target.bg = self.bar_style_tlp[data[1]]
            self.toggle_visibility(target, data[-1])

    def update_stl(self, target, *data):
        """Stint laps"""
        if target.last != data:
            target.last = data
            stint_laps_done = data[0]
            stint_laps_est = data[1]
            if stint_laps_done <= 0:
                text_done = "--"
            else:
                text_done = f"{stint_laps_done:02.0f}"
            if stint_laps_est <= 0:
                text_est = "--"
            else:
                text_est = f"{stint_laps_est // 1:02.0f}"
            target.text = f"{text_done}/{text_est}"
            target.fg, target.bg = self.bar_style_stl[data[2]]
            self.toggle_visibility(target, data[-1])

    def update_spd(self, target, *data):
        """Speed trap"""
        if target.last != data:
            target.last = data
            target.text = f"{self.unit_speed(data[0]):.3f}"[:5]
            target.fg, target.bg = self.bar_style_spd[data[1]]
            self.toggle_visibility(target, data[-1])

    def update_lic(self, target, *data):
        """Lift and coast time"""
        if target.last != data:
            target.last = data
            if data[1] > self.wcfg["lift_and_coast_reset_threshold"]:
                lico_time = 0
            else:
                lico_time = data[0]
                if lico_time > 99:
                    lico_time = 99
            if data[2]:  # highlighted player
                color_index = 2
            elif lico_time > self.wcfg["lift_and_coast_highlight_threshold"]:
                color_index = 1
            else:
                color_index = 0
            if lico_time < 9.94:
                text_speed = f"{lico_time:.1f}s"
            else:
                text_speed = f"{lico_time:.0f}s"
            target.text = text_speed
            target.fg, target.bg = self.bar_style_lic[color_index]
            self.toggle_visibility(target, data[-1])

    # Additional methods
    def toggle_visibility(self, target, state):
        """Hide bar if unavailable"""
        target.update()
        if target.state == state:
            return
        target.state = state
        if state == 1 and self.show_class_separator:  # draw gap
            target.clear()
            target.setFixedHeight(self.height_gap)
            target.show()
        else:
            target.setHidden(state)
            target.setFixedHeight(self.height_def)

    def set_brand_logo(self, brand_name: str):
        """Set brand logo"""
        if brand_name not in self.pixmap_brandlogo:  # load & cache logo
            self.pixmap_brandlogo[brand_name] = load_brand_logo_image(
                filepath=self.cfg.path.brand_logo,
                filename=brand_name,
                max_width=self.brd_width,
                max_height=self.brd_height,
            )
        return self.pixmap_brandlogo[brand_name]

    def set_class_style(self, class_name: str):
        """Compare vehicle class name with user defined dictionary"""
        style = self.cfg.user.classes.get(class_name)
        if style is not None:
            return style["alias"], style["color"]
        if class_name:
            return class_name, random_color_class(class_name)
        return class_name, self.wcfg["background_color_class"]

    def set_laptime(self, laptime):
        """Set lap time"""
        if 1 < abs(laptime) < DATA.MAX_SECONDS:
            if laptime > 0:
                return calc.sec2laptime_full(laptime)
            return f"*{calc.sec2laptime_full(-laptime)}"
        return DATA.TEXT_NOLAPTIME

    def set_pittime(self, inpit, pit_time):
        """Set lap time"""
        if 0 < pit_time < DATA.MAX_SECONDS:
            return f"{'PIT' if inpit else 'OUT'}{pit_time:>5.1f}"
        return DATA.TEXT_NOLAPTIME

    def gap_to_leader_best(self, position, player_best, leader_best):
        """Gap to leader's best laptime"""
        if position == 1:
            return self.wcfg["time_gap_leader_text"]
        time = player_best - leader_best  # leader best
        if time < 0 or not 0 < player_best < DATA.MAX_SECONDS:  # no time set
            time = DATA.MAX_SECONDS
        return f"{time:.{self.gap_decimals}f}"

    def gap_to_leader_race(self, gap_behind, position):
        """Gap to race leader"""
        if position == 1:
            return self.wcfg["time_gap_leader_text"]
        if isinstance(gap_behind, int):
            return f"{gap_behind:.0f}L"
        return f"{gap_behind:.{self.gap_decimals}f}"

    def int_to_next(self, position, gap_behind):
        """Interval to next"""
        if position == 1:
            return self.wcfg["time_interval_leader_text"]
        if isinstance(gap_behind, int):
            return f"{gap_behind:.0f}L"
        return f"{gap_behind:.{self.int_decimals}f}"
