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
Track map Widget
"""

from PySide2.QtCore import QRectF, Qt
from PySide2.QtGui import QBrush, QPainter, QPainterPath, QPen, QPixmap

from .. import api, minfo
from .. import calculation as calc
from ..formatter import random_color_class
from ..module_info import VehicleData
from ..process.vehicle import vehicle_position_interp
from ._base import Overlay


class Realtime(Overlay):
    """Draw widget"""

    def __init__(self, config, widget_name):
        # Assign base setting
        super().__init__(config, widget_name)

        # Config font
        font = self.config_font(
            self.wcfg["font_name"],
            self.wcfg["font_size"],
            self.wcfg["font_weight"],
        )
        self.setFont(font)
        font_m = self.get_font_metrics(font)

        self.font_corner = self.config_font(
            self.wcfg["font_name_corner_number"],
            self.wcfg["font_size_corner_number"],
            self.wcfg["font_weight_corner_number"]
        )

        # Config variable
        self.show_position_in_class = self.wcfg["enable_multi_class_styling"] and self.wcfg["show_position_in_class"]
        self.display_detail_level = max(self.wcfg["display_detail_level"], 0)

        # Config canvas
        self.area_size = max(self.wcfg["area_size"], 100)
        self.area_margin = min(max(self.wcfg["area_margin"], 0), int(self.area_size/4))
        self.temp_map_size = self.area_size - self.area_margin * 2

        self.resize(self.area_size, self.area_size)
        self.pixmap_map = QPixmap(self.area_size, self.area_size)

        self.pen_text = {
            "opponent": QPen(self.wcfg["font_color"]),
            "player": QPen(self.wcfg["font_color_player"]),
            "safety_car": QPen(self.wcfg["font_color_safety_car"]),
            "pitstop_duration": QPen(self.wcfg["font_color_pitstop_duration"]),
        }
        self.pen_outline = {
            "opponent": self.set_pen_style(self.wcfg["vehicle_outline_color"], self.wcfg["vehicle_outline_width"]),
            "laps_ahead": self.set_pen_style(self.wcfg["vehicle_outline_color_laps_ahead"], self.wcfg["vehicle_outline_width_laps_ahead"]),
            "laps_behind": self.set_pen_style(self.wcfg["vehicle_outline_color_laps_behind"], self.wcfg["vehicle_outline_width_laps_behind"]),
            "player": self.set_pen_style(self.wcfg["vehicle_outline_color_player"], self.wcfg["vehicle_outline_width_player"]),
            "safety_car": self.set_pen_style(self.wcfg["vehicle_outline_color_safety_car"], self.wcfg["vehicle_outline_width_safety_car"]),
            "prediction": self.set_pen_style(self.wcfg["prediction_outline_color"], self.wcfg["prediction_outline_width"]),
            "auto_prediction": self.set_pen_style(self.wcfg["auto_prediction_outline_color"], self.wcfg["auto_prediction_outline_width"]),
            "proximity": self.set_pen_style(self.wcfg["proximity_circle_color"], self.wcfg["proximity_circle_width"]),
        }
        self.brush_classes = {}
        self.brush_overall = {
            "player": self.set_brush_style(self.wcfg["vehicle_color_player"]),
            "leader": self.set_brush_style(self.wcfg["vehicle_color_leader"]),
            "in_pit": self.set_brush_style(self.wcfg["vehicle_color_in_pit"]),
            "yellow": self.set_brush_style(self.wcfg["vehicle_color_yellow"]),
            "laps_ahead": self.set_brush_style(self.wcfg["vehicle_color_laps_ahead"]),
            "laps_behind": self.set_brush_style(self.wcfg["vehicle_color_laps_behind"]),
            "same_lap": self.set_brush_style(self.wcfg["vehicle_color_same_lap"]),
            "safety_car": self.set_brush_style(self.wcfg["vehicle_color_safety_car"]),
        }

        veh_size_base = self.wcfg["font_size"] + round(font_m.width * self.wcfg["bar_padding"])
        veh_size_opt = veh_size_base * max(self.wcfg["vehicle_scale"], 1.0)
        veh_size_plr = veh_size_base * max(self.wcfg["vehicle_scale_player"], 1.0)
        veh_size_sc = veh_size_base * max(self.wcfg["vehicle_scale_safety_car"], 1.0)

        self.veh_shape = QRectF(-veh_size_opt * 0.5, -veh_size_opt * 0.5, veh_size_opt, veh_size_opt)
        self.veh_shape_player = QRectF(-veh_size_plr * 0.5, -veh_size_plr * 0.5, veh_size_plr, veh_size_plr)
        self.veh_shape_safetycar = QRectF(-veh_size_sc * 0.5, -veh_size_sc * 0.5, veh_size_sc, veh_size_sc)
        self.veh_text_shape = QRectF(-veh_size_base * 0.5, -veh_size_base * 0.5 + font_m.voffset, veh_size_base, veh_size_base)

        if self.wcfg["show_pitout_prediction"]:
            self.show_while_requested = self.wcfg["show_pitout_prediction_while_requested_pitstop"]
            self.prediction_count = min(max(self.wcfg["number_of_prediction"], 1), 20)
            self.pitout_time_offset = max(self.wcfg["pitout_time_offset"], 0)
            self.min_pit_time = self.wcfg["pitout_duration_minimum"] + self.pitout_time_offset
            self.pit_time_increment = max(self.wcfg["pitout_duration_increment"], 1)
            self.auto_pit_time = -1
            if self.wcfg["enable_fixed_pitout_prediction"]:
                self.fixed_pit_times = tuple(sorted(set(self.set_fixed_pit_time())))
            self.pit_text_shape = QRectF(
                -veh_size_base * 0.5 - 2,
                font_m.voffset - veh_size_opt * 0.5 - veh_size_base - 3,
                veh_size_base + 4,
                veh_size_base,
            )

        if self.wcfg["show_proximity_circle"]:
            self.rect_proximity = QRectF()

        if self.wcfg["show_safety_car"]:
            self.gen_position_interp = vehicle_position_interp()

        # Last data
        self.last_modified = 0
        self.last_veh_data_version = None
        self.circular_map = True
        self.map_scaled = None
        self.map_range = (0, 10, 0, 10)
        self.map_scale = 1.0
        self.map_offset = (0, 0)
        self.map_orient = 0.0  # radians

        self.update_map(-1)

    def timerEvent(self, event):
        """Update when vehicle on track"""
        # Map
        modified = minfo.mapping.lastModified, minfo.checkpoint.positions
        self.update_map(modified)

        # Vehicles
        veh_data_version = minfo.vehicles.dataSetVersion
        if self.last_veh_data_version != veh_data_version:
            self.last_veh_data_version = veh_data_version
            self.update()

    # GUI update methods
    def update_map(self, modified):
        """Map update"""
        if self.last_modified != modified:
            self.last_modified = modified
            map_sector_paths, map_full_path = self.create_map_path(
                minfo.mapping.coordinates,
                minfo.mapping.sectors,
            )
            self.draw_map_image(map_sector_paths, map_full_path, self.circular_map)
            if self.wcfg["show_proximity_circle"]:
                self.update_proximity_rect()

    def paintEvent(self, event):
        """Draw"""
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self.pixmap_map)
        painter.setRenderHint(QPainter.Antialiasing, True)

        if self.map_scaled:
            self.draw_vehicle_on_map(painter)
            if self.wcfg["show_safety_car"] and api.read.lap.safety_car_active():
                self.draw_safetycar_on_map(painter, self.map_scaled)
        else:
            self.draw_vehicle_on_circle(painter)
        if self.wcfg["show_pitout_prediction"]:
            self.draw_pitout_prediction(
                painter,
                self.map_scaled,
                minfo.vehicles.playerData,
            )

    def create_map_path(self, raw_coords, raw_sectors):
        """Create map path"""
        map_sector_paths = []
        if raw_coords and raw_sectors:
            pos_dist = calc.dist(raw_coords[0], raw_coords[-1])
            angle = max(int(self.wcfg["display_orientation"] + minfo.mapping.orientation), 0)
            angle = angle - angle // 360 * 360
            self.map_orient = calc.radians(angle)
            (self.map_scaled, self.map_range, self.map_scale, self.map_offset
             ) = calc.scale_map(raw_coords, self.area_size, self.area_margin, angle)

            total_nodes = len(self.map_scaled) - 1
            skip_node = calc.skip_map_nodes(total_nodes, self.temp_map_size * 3, self.display_detail_level)
            last_skip = 0

            sectors_index = (0, *raw_sectors)
            map_sector_path = None
            # Map sector path
            for index, coords in enumerate(self.map_scaled):
                if index in sectors_index:
                    last_skip = 0
                    if map_sector_path:  # close previous sector path
                        map_sector_path.lineTo(*coords)
                    # Create new sector path
                    map_sector_path = QPainterPath()
                    map_sector_path.moveTo(*coords)
                    # Add to sector path list
                    map_sector_paths.append(map_sector_path)
                elif index >= total_nodes:  # don't skip last node
                    map_sector_path.lineTo(*coords)
                elif last_skip >= skip_node:
                    map_sector_path.lineTo(*coords)
                    last_skip = 0
                last_skip += 1

            # Map full path
            map_full_path = QPainterPath()
            for index, coords in enumerate(self.map_scaled):
                if index in sectors_index:
                    last_skip = 0
                    if index == 0:
                        map_full_path.moveTo(*coords)
                    else:
                        map_full_path.lineTo(*coords)
                elif index >= total_nodes:  # don't skip last node
                    map_full_path.lineTo(*coords)
                elif last_skip >= skip_node:
                    map_full_path.lineTo(*coords)
                    last_skip = 0
                last_skip += 1

            # Close map loop if start & end distance less than 500 meters
            if pos_dist < 500:
                map_sector_path.lineTo(*self.map_scaled[0])
                map_full_path.closeSubpath()
                self.circular_map = True
            else:
                self.circular_map = False

        # Temp(circular) map
        else:
            map_full_path = QPainterPath()
            map_sector_paths.append(map_full_path)
            self.map_scaled = None
            self.circular_map = True
            self.map_orient = 0
            map_full_path.addEllipse(
                self.area_margin,
                self.area_margin,
                self.temp_map_size,
                self.temp_map_size,
            )
        return map_sector_paths, map_full_path

    def draw_map_image(self, map_sector_paths: list, map_full_path, circular_map=True):
        """Draw map image separately"""
        if self.wcfg["show_background"]:
            self.pixmap_map.fill(self.wcfg["background_color"])
        else:
            self.pixmap_map.fill(Qt.transparent)
        painter = QPainter(self.pixmap_map)
        painter.setRenderHint(QPainter.Antialiasing, True)

        # Draw map inner background
        if self.wcfg["show_map_background"] and circular_map:
            brush = QBrush(Qt.SolidPattern)
            brush.setColor(self.wcfg["background_color_map"])
            painter.setBrush(brush)
            painter.setPen(Qt.NoPen)
            painter.drawPath(map_full_path)
            painter.setBrush(Qt.NoBrush)

        # Set map pen style
        pen = QPen()
        pen.setJoinStyle(Qt.RoundJoin)
        pen.setCapStyle(Qt.FlatCap)

        # Draw map outline
        if self.wcfg["map_outline_width"] > 0:
            pen.setWidth(self.wcfg["map_width"] + self.wcfg["map_outline_width"])
            pen.setColor(self.wcfg["map_outline_color"])
            painter.setPen(pen)
            painter.drawPath(map_full_path)

        # Draw map
        map_colors = (
            self.wcfg["map_color_sector_1"],
            self.wcfg["map_color_sector_2"],
            self.wcfg["map_color_sector_3"],
        )
        pen.setWidth(self.wcfg["map_width"])
        for map_sector_path, map_color in zip(map_sector_paths, map_colors):
            pen.setColor(map_color)
            painter.setPen(pen)
            painter.drawPath(map_sector_path)

        # Draw sector line
        pen.setCapStyle(Qt.SquareCap)
        if self.map_scaled:
            # SF line
            if self.wcfg["show_start_line"]:
                pen.setWidth(self.wcfg["start_line_width"])
                pen.setColor(self.wcfg["start_line_color"])
                painter.setPen(pen)
                pos_x1, pos_y1, pos_x2, pos_y2 = calc.line_intersect_coords(
                    self.map_scaled[0],  # point a
                    self.map_scaled[1],  # point b
                    1.57079633,  # 90 degree rotation
                    self.wcfg["start_line_length"]
                )
                painter.drawLine(pos_x1, pos_y1, pos_x2, pos_y2)

            # Sector lines
            sectors_index = minfo.mapping.sectors
            if self.wcfg["show_sector_line"] and sectors_index:
                pen.setWidth(self.wcfg["sector_line_width"])
                pen.setColor(self.wcfg["sector_line_color"])
                painter.setPen(pen)

                for index in sectors_index:
                    pos_x1, pos_y1, pos_x2, pos_y2 = calc.line_intersect_coords(
                        self.map_scaled[index],  # point a
                        self.map_scaled[index + 1],  # point b
                        1.57079633,  # 90 degree rotation
                        self.wcfg["sector_line_length"]
                    )
                    painter.drawLine(pos_x1, pos_y1, pos_x2, pos_y2)
        else:
            # SF line
            if self.wcfg["show_start_line"]:
                pen.setWidth(self.wcfg["start_line_width"])
                pen.setColor(self.wcfg["start_line_color"])
                painter.setPen(pen)
                painter.drawLine(
                    self.area_margin - self.wcfg["start_line_length"],
                    self.area_size * 0.5,
                    self.area_margin + self.wcfg["start_line_length"],
                    self.area_size * 0.5
                )

        if self.wcfg["show_checkpoint_line"]:
            self.draw_checkpoint_line(painter, pen)

        if self.wcfg["show_corner_number"]:
            self.draw_corner_number(painter)

    def draw_checkpoint_line(self, painter, pen):
        """Draw checkpoint line (from checkpoints file)"""
        scaled_coords = self.map_scaled
        raw_dists = minfo.mapping.elevations
        positions = minfo.checkpoint.positions
        if scaled_coords and raw_dists and positions:
            map_length = raw_dists[-1][0]
            pen.setWidth(self.wcfg["checkpoint_line_width"])
            pen.setColor(self.wcfg["checkpoint_line_color"])
            painter.setPen(pen)
            end_node = len(scaled_coords) - 1
            for pos_dist in positions:
                # Don't draw checkpoint that is very close to finish line
                if map_length - pos_dist < 100:  # 100 meters
                    continue
                dist_index = calc.binary_search_higher_column(raw_dists, pos_dist, 0, end_node)
                next_index = dist_index + 1
                if next_index > end_node:
                    next_index = 0
                pos_x1, pos_y1, pos_x2, pos_y2 = calc.line_intersect_coords(
                    scaled_coords[dist_index],  # point a
                    scaled_coords[next_index],  # point b
                    1.57079633,  # 90 degree rotation
                    self.wcfg["checkpoint_line_length"]
                )
                painter.drawLine(pos_x1, pos_y1, pos_x2, pos_y2)

    def draw_corner_number(self, painter):
        """Draw corner number"""
        scaled_coords = self.map_scaled
        raw_dists = minfo.mapping.elevations
        raw_corners = minfo.mapping.corners
        if scaled_coords and raw_dists and raw_corners:
            # Set font
            font_corner_m = self.get_font_metrics(self.font_corner)
            painter.setFont(self.font_corner)
            # Set style
            pen_text = QPen()
            pen_text.setColor(self.wcfg["font_color_corner_number"])
            brush_text = QBrush(Qt.SolidPattern)
            brush_text.setColor(self.wcfg["background_color_corner_number"])
            draw_outline = self.wcfg["corner_number_outline_width"] > 0
            if draw_outline:
                pen_outline = QPen()
                pen_outline.setColor(self.wcfg["corner_number_outline_color"])
                pen_outline.setWidth(self.wcfg["corner_number_outline_width"])
            # Set size
            map_length = raw_dists[-1][0]
            end_node = len(scaled_coords) - 1
            font_size = self.wcfg["font_size_corner_number"]
            text_width = font_size * 2
            circle_size = font_size + round(font_corner_m.width * self.wcfg["corner_number_padding"])
            circle_offset = max(self.wcfg["corner_number_offset"], 1)
            for corner_number, (pos_dist, align_left) in enumerate(raw_corners, 1):
                if pos_dist >= map_length:
                    continue
                # Transform coords
                dist_index = calc.binary_search_higher_column(raw_dists, pos_dist, 0, end_node)
                next_index = dist_index + 1
                if next_index > end_node:
                    next_index = 0
                pos_x1, pos_y1, pos_x2, pos_y2 = calc.line_intersect_coords(
                    scaled_coords[dist_index],  # point a
                    scaled_coords[next_index],  # point b
                    1.57079633,  # 90 degree rotation
                    circle_offset,
                )
                if align_left:
                    pos_x, pos_y = pos_x2, pos_y2
                else:
                    pos_x, pos_y = pos_x1, pos_y1
                # Draw background circle
                if draw_outline:
                    painter.setPen(pen_outline)
                else:
                    painter.setPen(Qt.NoPen)
                painter.setBrush(brush_text)
                painter.drawEllipse(
                    pos_x - circle_size / 2,
                    pos_y - circle_size / 2,
                    circle_size,
                    circle_size,
                )
                # Draw corner number
                painter.setPen(pen_text)
                painter.setBrush(Qt.NoBrush)
                painter.drawText(
                    pos_x - font_size,
                    pos_y - font_size + font_corner_m.voffset,
                    text_width,
                    text_width,
                    Qt.AlignCenter,
                    f"{corner_number}",
                )

    def draw_vehicle_on_circle(self, painter):
        """Draw vehicles on temporary circle map"""
        offset = self.area_size * 0.5

        for data in minfo.vehicles.drawOrder:
            if data.inPit == 2:
                continue
            inpit_offset = self.wcfg["font_size"] * data.inPit
            pos_x, pos_y = calc.rotate_coordinate(
                6.2831853 * data.currentLapProgress,
                self.temp_map_size / -2 + inpit_offset,  # x pos
                0,  # y pos
            )
            painter.translate(offset + pos_x, offset + pos_y)

            painter.setPen(self.outline_vehicle(data))
            painter.setBrush(self.color_vehicle(data))

            if data.isPlayer:
                painter.drawEllipse(self.veh_shape_player)
            else:
                painter.drawEllipse(self.veh_shape)

            # Draw text standings
            if self.wcfg["show_vehicle_class_standings"]:
                if self.show_position_in_class:
                    place_veh = data.positionInClass
                else:
                    place_veh = data.positionOverall
                if data.isPlayer:
                    painter.setPen(self.pen_text["player"])
                else:
                    painter.setPen(self.pen_text["opponent"])
                painter.drawText(self.veh_text_shape, Qt.AlignCenter, f"{place_veh}")
            painter.resetTransform()

    def draw_vehicle_on_map(self, painter):
        """Draw vehicles on track map"""
        # Position = coords * scale - (min_range * scale - offset)
        x_offset = self.map_range[0] * self.map_scale - self.map_offset[0]  # min range x, offset x
        y_offset = self.map_range[2] * self.map_scale - self.map_offset[1]  # min range y, offset y

        for data in minfo.vehicles.drawOrder:
            if data.inPit == 2:
                continue
            if self.map_orient:
                rot_x, rot_y = calc.rotate_coordinate(self.map_orient, data.worldPositionX, data.worldPositionY)
                pos_x = rot_x * self.map_scale - x_offset
                pos_y = rot_y * self.map_scale - y_offset
            else:
                pos_x = data.worldPositionX * self.map_scale - x_offset
                pos_y = data.worldPositionY * self.map_scale - y_offset
            painter.translate(pos_x, pos_y)

            painter.setPen(self.outline_vehicle(data))
            painter.setBrush(self.color_vehicle(data))

            if data.isPlayer:
                painter.drawEllipse(self.veh_shape_player)
                if self.wcfg["show_proximity_circle"]:
                    painter.setPen(self.pen_outline["proximity"])
                    painter.setBrush(Qt.NoBrush)
                    painter.drawEllipse(self.rect_proximity)
            else:
                painter.drawEllipse(self.veh_shape)

            # Draw text standings
            if self.wcfg["show_vehicle_class_standings"]:
                if self.show_position_in_class:
                    place_veh = data.positionInClass
                else:
                    place_veh = data.positionOverall
                if data.isPlayer:
                    painter.setPen(self.pen_text["player"])
                else:
                    painter.setPen(self.pen_text["opponent"])
                painter.drawText(self.veh_text_shape, Qt.AlignCenter, f"{place_veh}")
            painter.resetTransform()

    def draw_safetycar_on_map(self, painter, map_data):
        """Draw safety car on map"""
        # Verify data set
        if not map_data:  # x, y coords
            return
        dist_data = minfo.mapping.elevations
        if not dist_data:  # distance, z coords
            return
        dist_end_index = min(len(dist_data), len(map_data)) - 1
        # Interpolate safety car distance
        safetycar_dist = self.gen_position_interp.send((api.read.timing.elapsed(), api.read.lap.safety_car_distance()))
        # Interpolate safety car coordinates
        index_higher = calc.binary_search_higher_column(
            dist_data, safetycar_dist, 0, dist_end_index)
        if index_higher > 0:
            index_lower = index_higher - 1
            pos_x, pos_y = calc.distance_interp_coordinate(
                map_data[index_higher][0],
                map_data[index_lower][0],
                map_data[index_higher][1],
                map_data[index_lower][1],
                dist_data[index_higher][0],
                dist_data[index_lower][0],
                safetycar_dist,
            )
        else:
            pos_x, pos_y = map_data[0]

        painter.translate(pos_x, pos_y)
        painter.setPen(self.pen_outline["safety_car"])
        painter.setBrush(self.brush_overall["safety_car"])
        painter.drawEllipse(self.veh_shape_safetycar)
        painter.setPen(self.pen_text["safety_car"])
        painter.drawText(self.veh_text_shape, Qt.AlignCenter, self.wcfg["safety_car_text"])
        painter.resetTransform()

    def draw_pitout_prediction(self, painter, map_data, plr_data: VehicleData):
        """Draw pitout prediction circles"""
        # Skip drawing
        if not plr_data.inPit:
            if not self.show_while_requested:  # if not in pit
                return
            if not plr_data.pitRequested:  # not requested pit
                return

        # Verify data set
        if not map_data:  # x, y coords
            return
        dist_data = minfo.mapping.elevations
        if not dist_data:  # distance, z coords
            return
        deltabest_data = minfo.delta.deltaBestData  # distance, seconds
        deltabest_max_index = len(deltabest_data) - 1
        if deltabest_max_index < 2:
            return
        laptime_best = deltabest_data[-1][1]
        laptime_pace = minfo.delta.lapTimePace
        if laptime_best < 1 or laptime_pace < 1:
            return

        laptime_scale = laptime_best / laptime_pace
        dist_end_index = min(len(dist_data), len(map_data)) - 1

        # Calculate pit timer & target time
        if plr_data.pitRequested and not plr_data.inPit:  # out pit lane
            pitin_time = target_node_time(minfo.mapping.pitEntryPosition, deltabest_data, deltabest_max_index, laptime_scale)
            pos_curr_time = target_node_time(plr_data.distanceIntoLap, deltabest_data, deltabest_max_index, laptime_scale)
            pit_timer = pos_curr_time - pitin_time
            target_pit_time = self.min_pit_time
        else:  # in pit lane
            pit_timer = plr_data.pitTimer.elapsed
            target_pit_time = target_pitstop_duration(pit_timer, self.min_pit_time, self.pit_time_increment)

        # Find time_into from deltabest_data, scale to match laptime_pace
        pitout_time = target_node_time(minfo.mapping.pitExitPosition, deltabest_data, deltabest_max_index, laptime_scale)
        pitout_time_extend = pit_timer + pitout_time

        painter.setBrush(Qt.NoBrush)

        for pit_time, auto_prediction in self.get_target_pit_time(target_pit_time, pit_timer, plr_data.inPit):
            # Calc estimated pitout_time_into based on laptime_pace
            offset_time_into = pitout_time_extend - pit_time
            pitout_time_into = (offset_time_into - offset_time_into // laptime_pace * laptime_pace) * laptime_scale
            # Find estimated distance from deltabest_data
            index_higher = calc.binary_search_higher_column(
                deltabest_data, pitout_time_into, 0, deltabest_max_index, 1)
            if index_higher > 0:
                index_lower = index_higher - 1
                estimate_dist = calc.linear_interp(
                    pitout_time_into,
                    deltabest_data[index_lower][1],
                    deltabest_data[index_lower][0],
                    deltabest_data[index_higher][1],
                    deltabest_data[index_higher][0],
                )
            else:
                estimate_dist = 0

            dist_node_index = calc.binary_search_higher_column(dist_data, estimate_dist, 0, dist_end_index)
            painter.translate(*map_data[dist_node_index])
            painter.setPen(self.pen_outline["auto_prediction" if auto_prediction else "prediction"])
            painter.drawEllipse(self.veh_shape)

            # Draw text pitstop duration
            if self.wcfg["show_pitstop_duration"]:
                painter.fillRect(self.pit_text_shape, self.wcfg["background_color_pitstop_duration"])
                painter.setPen(self.pen_text["pitstop_duration"])
                text_time = f"{min(pit_time - self.pitout_time_offset, 999):.0f}"
                painter.drawText(self.pit_text_shape, Qt.AlignCenter, text_time)

            painter.resetTransform()

    def get_target_pit_time(self, target_pit_time: float, pit_timer: float, in_pit: bool):
        """Generate target pit time"""
        max_prediction = self.prediction_count
        pass_time = minfo.mapping.pitPassTime

        # Fixed time
        if self.wcfg["enable_fixed_pitout_prediction"]:
            valid_count = 0
            for fixed_time in self.fixed_pit_times:
                if valid_count >= max_prediction:
                    break
                fixed_time += pass_time
                if fixed_time > pit_timer:
                    valid_count += 1
                    yield fixed_time, False
        # Auto incremented time
        else:
            increment = self.pit_time_increment
            for idx in range(max_prediction):
                yield target_pit_time + increment * idx, False

        # Auto estimated time
        if self.wcfg["enable_auto_pitout_prediction"]:
            if in_pit != 1:
                est_stop_time = api.read.vehicle.pit_stop_time()
                if est_stop_time > 0:
                    est_stop_time += max(self.wcfg["auto_prediction_additional_pitstop_time"], 0)
                self.auto_pit_time = est_stop_time + pass_time + self.pitout_time_offset
            if self.auto_pit_time > pit_timer:
                yield self.auto_pit_time, True

    def classes_style(self, class_name: str) -> str:
        """Get vehicle class style from brush cache"""
        if class_name in self.brush_classes:
            return self.brush_classes[class_name]
        # Get vehicle class style from user defined dictionary
        styles = self.cfg.user.classes.get(class_name)
        if styles is not None:
            color = styles["color"]
        else:
            color = random_color_class(class_name)
        brush = QBrush(color, Qt.SolidPattern)
        # Add to brush cache
        self.brush_classes[class_name] = brush
        return brush

    def update_proximity_rect(self):
        """Update proximity circle rect"""
        proxi_radius = max(self.wcfg["proximity_circle_radius"], 1)
        proxi_x = -proxi_radius * self.map_scale
        proxi_y = proxi_radius * 2 * self.map_scale
        self.rect_proximity.setRect(proxi_x, proxi_x, proxi_y, proxi_y)

    # Additional methods
    def outline_vehicle(self, data: VehicleData):
        """Set vehicle outline"""
        if data.isPlayer:
            return self.pen_outline["player"]
        if self.wcfg["show_lap_difference_outline"]:
            if data.isLapped > 0:
                return self.pen_outline["laps_ahead"]
            if data.isLapped < 0:
                return self.pen_outline["laps_behind"]
        return self.pen_outline["opponent"]

    def color_vehicle(self, data: VehicleData):
        """Set vehicle color"""
        if data.isYellow and not data.inPit:
            return self.brush_overall["yellow"]
        if data.inPit and not data.isPlayer:
            return self.brush_overall["in_pit"]
        if self.wcfg["enable_multi_class_styling"]:
            if self.wcfg["show_custom_player_color_in_multi_class"] and data.isPlayer:
                return self.brush_overall["player"]
            return self.classes_style(data.vehicleClass)
        if data.isPlayer:
            return self.brush_overall["player"]
        if data.positionOverall == 1:
            return self.brush_overall["leader"]
        if data.isLapped > 0:
            return self.brush_overall["laps_ahead"]
        if data.isLapped < 0:
            return self.brush_overall["laps_behind"]
        return self.brush_overall["same_lap"]

    def set_pen_style(self, color: str, width: int):
        """Set pen style"""
        if width > 0:
            pen = QPen()
            pen.setWidth(width)
            pen.setColor(color)
        else:
            pen = Qt.NoPen
        return pen

    def set_brush_style(self, color: str):
        """Set brush style"""
        return QBrush(color, Qt.SolidPattern)

    def set_fixed_pit_time(self):
        """Set fixed target pit time"""
        for idx in range(1, 11):
            fixed_time = self.wcfg[f"fixed_pitstop_duration_{idx}"]
            if fixed_time >= 0:
                yield fixed_time + self.pitout_time_offset


def target_pitstop_duration(pit_timer: float, min_pit_time: float, pit_time_increment: float) -> float:
    """Target pitstop duration = min pit duration + pit duration increment * number of increments"""
    overflow_increments = max(pit_timer - min_pit_time + pit_time_increment, 0) // pit_time_increment
    return min_pit_time + pit_time_increment * overflow_increments


def target_node_time(position: float, delta_data: tuple, max_index: int, laptime_scale: float) -> float:
    """Calculate target node time from target position and deltabest dataset"""
    pitin_node_index = calc.binary_search_higher_column(delta_data, position, 0, max_index, 0)
    return delta_data[pitin_node_index][1] / laptime_scale
