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
Track map viewer
"""

from __future__ import annotations

import os

from PySide2.QtCore import QPoint, QPointF, QRect, Qt
from PySide2.QtGui import QFont, QPainter, QPainterPath, QPen
from PySide2.QtWidgets import (
    QAbstractSpinBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .. import api, cfg, state
from .. import calculation as calc
from ..constant import CONFIG, FILE
from ..module_info import MapCoords
from ..userfile.track_map import load_track_map_file, save_track_map_file
from ._common import BaseDialog, CompactButton, UIScaler
from .config import UserConfig


class MapPath:
    """Map path (QPainterPath)"""

    __slots__ = (
        "main",
        "sector1",
        "sector2",
        "sfinish",
    )

    def __init__(self):
        self.main = None
        self.sfinish = None
        self.sector1 = None
        self.sector2 = None


class TrackMapViewer(BaseDialog):
    """Track map viewer"""

    def __init__(self, parent, filepath: str = "", filename: str = ""):
        super().__init__(parent)
        self.set_utility_title("Track Map Viewer")

        # Set panel
        self.trackmap_panel = self.set_layout_trackmap()

        # Set layout
        layout_main = QVBoxLayout()
        layout_main.setContentsMargins(self.MARGIN, self.MARGIN, self.MARGIN, self.MARGIN)
        layout_main.addWidget(self.trackmap_panel)
        self.setLayout(layout_main)

        # Pre-load track map if exists
        if filepath and filename:
            self.trackmap.load_trackmap(filepath, filename)

    def set_layout_trackmap(self):
        """Set track map panel"""
        self.trackmap = MapView(self)

        layout_map_wrap = QVBoxLayout()
        layout_map_wrap.addWidget(self.trackmap)
        layout_map_wrap.setContentsMargins(0, 0, 0, 0)

        frame_trackmap = QFrame(self)
        frame_trackmap.setLayout(layout_map_wrap)
        frame_trackmap.setFrameShape(QFrame.StyledPanel)

        layout_trackmap = QVBoxLayout()
        layout_trackmap.addLayout(self.trackmap.set_button_layout())
        layout_trackmap.addWidget(frame_trackmap)
        layout_trackmap.addLayout(self.trackmap.set_control_layout())
        layout_trackmap.setContentsMargins(0, 0, 0, 0)

        trackmap_panel = QFrame(self)
        trackmap_panel.setMinimumSize(UIScaler.size(38), UIScaler.size(38))
        trackmap_panel.setLayout(layout_trackmap)
        return trackmap_panel


class MapView(QWidget):
    """Map view"""

    reloaded = state.qt_signal(bool)

    def __init__(self, parent):
        super().__init__(parent)
        self.ecfg = cfg.user.config["track_map_viewer"]

        # Font
        font_corner = self.font()
        font_corner.setHintingPreference(QFont.PreferNoHinting)
        font_corner.setWeight(QFont.Bold)
        font_corner.setItalic(True)
        self.font_corner = font_corner

        # Style
        self.load_config(False)
        self.pen = QPen()
        self.pen.setJoinStyle(Qt.RoundJoin)
        self.rect_info = QRect(0, 0, 1, 1)

        # Map data
        self.map_data = MapCoords()
        self.map_path = MapPath()

        self.map_filepath = ""
        self.map_filename = ""
        self.map_length = 0
        self.map_scale = 1
        self.map_seek_dist = 0
        self.curve_nodes = 10
        self.center_x = 0
        self.center_y = 0
        self.marked_dists = set()
        self.marked_coords = []
        self.highlighted_coords = None

        # View control
        self.view_offset_x = 0
        self.view_offset_y = 0
        self.mouse_pos = None

        # Set layout
        self.set_controls()
        layout_inner_control = QHBoxLayout()
        layout_inner_control.setAlignment(Qt.AlignBottom)
        layout_inner_control.addWidget(self.slider_pos_dist)
        self.setLayout(layout_inner_control)

    def resizeEvent(self, event):
        """Recalculate view center on resize"""
        self.center_x = self.size().width() / 2
        self.center_y = self.size().height() / 2

    def mouseMoveEvent(self, event):
        """Update view offset position"""
        if self.mouse_pos is not None:
            pos = event.pos() - self.mouse_pos
            self.view_offset_x = pos.x()
            self.view_offset_y = pos.y()
            self.update()

    def mousePressEvent(self, event):
        """Set mouse position & press state"""
        if event.buttons() == Qt.LeftButton:
            self.mouse_pos = event.pos()
            self.mouse_pos -= QPoint(self.view_offset_x, self.view_offset_y)

    def mouseReleaseEvent(self, event):
        """Reset mouse position on release"""
        self.mouse_pos = None

    def load_config(self, is_reload: bool = True):
        """Load config"""
        self.font_corner.setPixelSize(max(self.ecfg["corner_number_font_size"], 1))
        self.distance_circle_radius = [
            self.ecfg[f"distance_circle_{idx}_radius"] for idx in range(10)
        ]
        self.curve_grades = [
            (self.ecfg["curve_grade_hairpin"], "Hairpin"),
            *[(self.ecfg[f"curve_grade_{idx}"], str(idx))
            for idx in range(1, 9) if self.ecfg[f"curve_grade_{idx}"] >= 0],
            (self.ecfg["curve_grade_straight"], "Straight"),
        ]
        self.curve_grades.sort()
        self.length_grades = [
            (self.ecfg["length_grade_short"], "Short"),
            (self.ecfg["length_grade_normal"], "Normal"),
            (self.ecfg["length_grade_long"], "Long"),
            (self.ecfg["length_grade_very_long"], "Very Long"),
            (self.ecfg["length_grade_extra_long"], "Extra Long"),
            (self.ecfg["length_grade_extremely_long"], "Extremely Long"),
        ]
        self.length_grades.sort()
        self.slope_grades = [
            (self.ecfg["slope_grade_flat"], "Flat"),
            (self.ecfg["slope_grade_gentle"], "Gentle"),
            (self.ecfg["slope_grade_moderate"], "Moderate"),
            (self.ecfg["slope_grade_steep"], "Steep"),
            (self.ecfg["slope_grade_extreme"], "Extreme"),
            (self.ecfg["slope_grade_cliff"], "Cliff"),
        ]
        self.slope_grades.sort()
        if is_reload:
            self.spinbox_pos_dist.setSingleStep(self.ecfg["position_increment_step"])
            self.slider_pos_dist.setSingleStep(self.ecfg["position_increment_step"])
            self.update()

    def set_controls(self):
        """Set controls"""
        # Context menu
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.open_context_menu)

        # Outer controls
        self.edit_filename = QLineEdit()
        self.edit_filename.setReadOnly(True)
        self.edit_filename.setPlaceholderText("Track Map Name")

        self.spinbox_map_scale = QDoubleSpinBox()
        self.spinbox_map_scale.setRange(0.01, 10)
        self.spinbox_map_scale.setStepType(QAbstractSpinBox.AdaptiveDecimalStepType)
        self.spinbox_map_scale.setDecimals(2)
        self.spinbox_map_scale.setAlignment(Qt.AlignRight)
        self.spinbox_map_scale.setValue(1)
        self.spinbox_map_scale.valueChanged.connect(self.update_control)

        self.spinbox_nodes = QSpinBox()
        self.spinbox_nodes.setRange(3, 9999)
        self.spinbox_nodes.setSingleStep(1)
        self.spinbox_nodes.setAlignment(Qt.AlignRight)
        self.spinbox_nodes.setValue(self.curve_nodes)
        self.spinbox_nodes.valueChanged.connect(self.update_control)

        self.spinbox_pos_dist = QSpinBox()
        self.spinbox_pos_dist.setRange(0, 0)
        self.spinbox_pos_dist.setSingleStep(self.ecfg["position_increment_step"])
        self.spinbox_pos_dist.setWrapping(True)
        self.spinbox_pos_dist.setAccelerated(True)
        self.spinbox_pos_dist.setAlignment(Qt.AlignRight)
        self.spinbox_pos_dist.setValue(0)
        self.spinbox_pos_dist.valueChanged.connect(self.update_pos_spinbox)

        # Inner controls
        self.slider_pos_dist = QSlider(Qt.Horizontal)
        self.slider_pos_dist.setRange(0, 0)
        self.slider_pos_dist.setSingleStep(self.ecfg["position_increment_step"])
        self.slider_pos_dist.valueChanged.connect(self.update_pos_slider)

    def set_button_layout(self):
        """Set button layout"""
        load_menu = QMenu(self)

        load_fromsession = load_menu.addAction("From Session")
        load_fromsession.triggered.connect(self.open_trackmap_from_session)

        load_fromfile = load_menu.addAction("From File")
        load_fromfile.triggered.connect(self.open_trackmap_from_file)

        button_load = CompactButton("Load Map", has_menu=True)
        button_load.setMenu(load_menu)

        button_config = CompactButton("Config")
        button_config.clicked.connect(self.open_config_dialog)

        layout_button = QHBoxLayout()
        layout_button.addWidget(button_load)
        layout_button.addWidget(self.edit_filename)
        layout_button.addWidget(button_config)
        return layout_button

    def set_control_layout(self):
        """Set control layout"""
        layout_control = QHBoxLayout()
        layout_control.addWidget(QLabel("Zoom:"))
        layout_control.addWidget(self.spinbox_map_scale)
        layout_control.addStretch(1)
        layout_control.addWidget(QLabel("Position:"))
        layout_control.addWidget(self.spinbox_pos_dist)
        layout_control.addWidget(QLabel("Nodes:"))
        layout_control.addWidget(self.spinbox_nodes)
        return layout_control

    def update_pos_slider(self):
        """Update slider position"""
        self.map_seek_dist = self.slider_pos_dist.value()
        self.spinbox_pos_dist.setValue(self.map_seek_dist)
        self.update()

    def update_pos_spinbox(self):
        """Update spinbox position"""
        self.map_seek_dist = self.spinbox_pos_dist.value()
        self.slider_pos_dist.setValue(self.map_seek_dist)
        self.update()

    def update_control(self):
        """Update control"""
        self.map_scale = self.spinbox_map_scale.value()
        self.curve_nodes = self.spinbox_nodes.value()
        self.update()

    def reset_control(self):
        """Reset control"""
        self.spinbox_pos_dist.setValue(0)
        self.slider_pos_dist.setRange(0, self.map_length)
        self.spinbox_pos_dist.setRange(0, self.map_length)
        self.edit_filename.setText(self.map_filename)
        self.marked_dists.clear()
        self.marked_coords.clear()
        self.highlighted_coords = None

    def reset_map_view(self):
        """Reset map view"""
        self.view_offset_x = 0
        self.view_offset_y = 0

    def reset_map_zoom(self):
        """Reset map zoom"""
        self.spinbox_map_scale.setValue(1)

    def update_highlighted_coords(self):
        """Update highlighted coordinates"""
        raw_coords = self.map_data.coords
        raw_dists = self.map_data.dists
        if not raw_coords:
            return
        pos_dist = self.spinbox_pos_dist.value()
        index = calc.binary_search_higher_column(
            raw_dists, pos_dist, 0, len(raw_coords) - 1)
        self.highlighted_coords = raw_coords[index]
        self.reset_map_view()
        self.update()

    def update_marked_coords(self, temp_dists: set, temp_corners: tuple | None = None):
        """Update marked coordinates"""
        refresh = False
        raw_coords = self.map_data.coords
        raw_dists = self.map_data.dists
        # Notes nodes
        if raw_coords and temp_dists != self.marked_dists:
            end_node = len(raw_coords) - 1
            self.marked_coords.clear()
            for pos_dist in temp_dists:
                if 0 <= pos_dist <= self.map_length:
                    index = calc.binary_search_higher_column(
                        raw_dists, pos_dist, 0, end_node)
                    self.marked_coords.append(QPointF(*raw_coords[index]))
            self.marked_dists = temp_dists
            refresh = True
        # Corner nodes
        if temp_corners is not None and self.map_data.corners != temp_corners:
            self.map_data.corners = temp_corners
            refresh = True
        if refresh:
            self.update()

    def set_context_menu(self):
        """Set context menu"""
        menu = QMenu()  # temp menu, no parent
        menu.addAction("Reset Map View")
        menu.addAction("Reset Map Zoom")
        menu_items = (
            None,
            "show_dark_background",
            None,
            "show_map_info",
            "show_position_info",
            "show_curve_info",
            "show_slope_info",
            None,
            "show_corner_number",
            "show_center_mark",
            "show_distance_circle",
            "show_osculating_circle",
            "show_curve_section",
            "show_marked_coordinates",
            "show_highlighted_coordinates",
        )
        for key in menu_items:
            if key is None:
                menu.addSeparator()
                continue
            option = menu.addAction(key.replace("show_", "").replace("_", " ").title())
            option.setCheckable(True)
            option.setChecked(self.ecfg[key])
        return menu

    def open_context_menu(self, position: QPoint):
        """Open context menu"""
        menu = self.set_context_menu()
        action = menu.exec_(self.mapToGlobal(position))
        if action:
            action_text = action.text()
            if action_text == "Reset Map View":
                self.reset_map_view()
                self.update()
            elif action_text == "Reset Map Zoom":
                self.reset_map_zoom()
            else:
                name = "show_" + action_text.replace(" ", "_").lower()
                self.ecfg[name] = not self.ecfg[name]
                cfg.save(config_type=CONFIG.TYPE_CONFIG)
                self.update()

    def open_config_dialog(self):
        """Open config"""
        _dialog = UserConfig(
            parent=self,
            key_name="track_map_viewer",
            preset_name=cfg.filename.config,
            config_type=CONFIG.TYPE_CONFIG,
            user_setting=cfg.user.config,
            default_setting=cfg.default.config,
            reload_func=self.load_config,
        )
        _dialog.open()

    def open_trackmap_from_session(self):
        """Open trackmap from current session"""
        filepath = cfg.path.track_map
        filename = api.read.session.track_name()
        self.load_trackmap(filepath=filepath, filename=filename)

    def open_trackmap_from_file(self):
        """Open trackmap from file"""
        filename_full = QFileDialog.getOpenFileName(self, dir=cfg.path.track_map, filter=FILE.FILTER_SVG)[0]
        if not filename_full:
            return

        filepath = os.path.dirname(filename_full) + "/"
        filename = os.path.splitext(os.path.basename(filename_full))[0]
        self.load_trackmap(filepath=filepath, filename=filename)

    def load_trackmap(self, filepath: str, filename: str):
        """Load trackmap"""
        if not os.path.exists(f"{filepath}{filename}{FILE.EXT_SVG}"):
            msg_text = f"Cannot find track map for<br><b>{filename}</b><br>"
            QMessageBox.warning(self, "Error", msg_text)
            return

        map_data = load_track_map_file(
            filepath=filepath,
            filename=filename,
            map_data=self.map_data,
        )

        if map_data.is_valid():
            self.map_length = map_data.dists[-1][0]
            self.map_filepath = filepath
            self.map_filename = filename
            self.create_map_path(map_data.coords, map_data.sectors)
        else:
            self.map_length = 0
            self.map_filepath = ""
            self.map_filename = ""
            msg_text = (
                "Unable to load track map file from<br>"
                f"<b>{filepath}{filename}{FILE.EXT_SVG}</b><br><br>"
                "Only support SVG file that generated with TinyPedal."
            )
            QMessageBox.warning(self, "Error", msg_text)

        self.reset_control()
        self.reset_map_view()
        self.reset_map_zoom()
        self.update()
        self.reloaded.emit(True)

    def save_trackmap(self) -> bool:
        """Save trackmap"""
        filepath = self.map_filepath
        filename = self.map_filename
        if not (filepath and filename):
            return False
        temp_data = self.map_data
        save_track_map_file(
            filepath=filepath,
            filename=filename,
            view_box=calc.svg_view_box(temp_data.coords, 20),
            raw_coords=temp_data.coords,
            raw_dists=temp_data.dists,
            raw_corners=temp_data.corners,
            sector_index=temp_data.sectors,
            decimals=4,
        )
        # Reload mapping module
        from .. import mctrl
        mctrl.reload("module_mapping")
        return True

    def create_map_path(self, raw_coords: tuple, sectors_index: tuple):
        """Create map path"""
        main_path = QPainterPath()
        sfinish_path = QPainterPath()
        sector1_path = QPainterPath()
        sector1_path = QPainterPath()

        for index, coords in enumerate(raw_coords):
            if index == 0:
                main_path.moveTo(*coords)
            else:
                main_path.lineTo(*coords)
        # Close map loop if start & end distance less than 500 meters
        if calc.dist(raw_coords[0], raw_coords[-1]) < 500:
            main_path.closeSubpath()
        # Create start/finish path
        sfinish_path = self.create_sector_path(
            raw_coords, sfinish_path, self.ecfg["start_line_length"], 0, 1)
        # Create sectors paths
        sector1_path = self.create_sector_path(
            raw_coords, sector1_path, self.ecfg["sector_line_length"],
            sectors_index[0], sectors_index[0] + 1)
        sector1_path = self.create_sector_path(
            raw_coords, sector1_path, self.ecfg["sector_line_length"],
            sectors_index[1], sectors_index[1] + 1)

        self.map_path.main = main_path
        self.map_path.sfinish = sfinish_path
        self.map_path.sector1 = sector1_path
        self.map_path.sector2 = sector1_path

    def create_sector_path(
        self, raw_coords: tuple, sector_path: QPainterPath,
        length: float, node_a: int, node_b: int):
        """Create sector line"""
        pos_x1, pos_y1, pos_x2, pos_y2 = calc.line_intersect_coords(
            raw_coords[node_a],  # point a
            raw_coords[node_b],  # point b
            1.57079633,  # 90 degree rotation
            length,
        )
        sector_path.moveTo(pos_x1, pos_y1)
        sector_path.lineTo(pos_x2, pos_y2)
        return sector_path

    def wheelEvent(self, event):
        """Mouse wheel control map scale"""
        scale = self.spinbox_map_scale.value()
        if event.angleDelta().y() > 0:
            if scale >= 0.1:
                zoom_step = 0.05
            else:
                zoom_step = 0.01
            scale += zoom_step
        else:
            if scale > 0.1:
                zoom_step = 0.05
            else:
                zoom_step = 0.01
            scale -= zoom_step
        self.spinbox_map_scale.setValue(scale)

    def paintEvent(self, event):
        """Draw"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        if self.ecfg["show_dark_background"]:
            background_color = self.ecfg["background_color_dark"]
        else:
            background_color = self.ecfg["background_color_light"]
        painter.fillRect(0, 0, self.size().width(), self.size().height(), background_color)

        raw_coords = self.map_data.coords
        raw_dists = self.map_data.dists
        if not raw_coords:
            return

        # Locate position node index
        map_seek_index = calc.binary_search_higher_column(raw_dists, self.map_seek_dist, 0, len(raw_coords) - 1)

        # Raw coordinates
        pos_x, pos_y = raw_coords[map_seek_index]
        pos_dist, pos_z = raw_dists[map_seek_index]

        # Transform coordinates
        center_offset_x = self.center_x + self.view_offset_x - pos_x * self.map_scale
        center_offset_y = self.center_y + self.view_offset_y - pos_y * self.map_scale

        # Calculation
        curve_section = list(gen_section_path(
            self.curve_nodes, map_seek_index, raw_coords))
        mid_index = int(len(curve_section)/2)

        point_one = curve_section[0].x(), curve_section[0].y()
        point_sec = curve_section[1].x(), curve_section[1].y()
        point_mid = curve_section[mid_index].x(), curve_section[mid_index].y()
        point_end = curve_section[-1].x(), curve_section[-1].y()
        point_arc_center = calc.tri_coords_circle_center(*point_one, *point_mid, *point_end)

        arc_radius = calc.dist(point_one, point_arc_center)
        arc_angle = calc.quad_coords_angle(point_arc_center, point_one, point_mid, point_end)
        yaw_radians = calc.atan2(point_sec[1] - point_one[1], point_sec[0] - point_one[0])
        turn_direct = calc.turning_direction(yaw_radians, *point_one, *point_end)

        curve_length = calc_section_length(self.map_length, self.curve_nodes, map_seek_index, raw_dists)
        length_desc = calc.select_grade(self.length_grades, curve_length)
        curve_desc = curve_description(arc_radius, turn_direct, self.curve_grades)

        slope_delta = calc_section_height_delta(self.curve_nodes, map_seek_index, raw_dists)
        slope_percent = calc.slope_percent(slope_delta, curve_length)
        slope_angle = calc.slope_angle(slope_delta, curve_length)
        slope_desc = calc.select_grade(self.slope_grades, abs(slope_percent))

        # Apply transform
        painter.translate(center_offset_x, center_offset_y)
        painter.scale(self.map_scale, self.map_scale)

        # Draw map
        self.draw_map_image(painter, self.map_path)
        self.draw_osculating_circle(painter, arc_radius, point_arc_center, point_one, point_end)
        self.draw_curve(painter, curve_section)
        self.draw_marked_coords(painter)
        self.draw_corner_number(painter, self.map_length)

        painter.resetTransform()

        self.draw_distance_circle(painter)
        self.draw_center_mark(painter, yaw_radians)

        # Draw info
        self.update_info_rect(painter)
        self.draw_map_info(painter, len(raw_coords), self.map_length)
        self.draw_curve_info(painter, curve_length, arc_radius, arc_angle, curve_desc, length_desc)
        self.draw_slope_info(painter, slope_percent, slope_angle, slope_delta, slope_desc)
        self.draw_position_info(painter, pos_x, pos_y, pos_z, pos_dist, map_seek_index)

    def draw_map_image(self, painter: QPainter, map_path: MapPath):
        """Draw map image"""
        # Draw map outline
        if self.ecfg["map_outline_width"] > 0:
            self.pen.setWidth(self.ecfg["map_width"] + self.ecfg["map_outline_width"])
            self.pen.setColor(self.ecfg["map_outline_color"])
            painter.setPen(self.pen)
            painter.drawPath(map_path.main)

        # Draw map
        self.pen.setWidth(self.ecfg["map_width"])
        self.pen.setColor(self.ecfg["map_color"])
        painter.setPen(self.pen)
        painter.drawPath(map_path.main)

        # Draw start/finish line
        self.pen.setWidth(self.ecfg["start_line_width"])
        self.pen.setColor(self.ecfg["start_line_color"])
        painter.setPen(self.pen)
        painter.drawPath(map_path.sfinish)

        # Draw sectors line
        self.pen.setWidth(self.ecfg["sector_line_width"])
        self.pen.setColor(self.ecfg["sector_line_color"])
        painter.setPen(self.pen)
        painter.drawPath(map_path.sector1)
        painter.drawPath(map_path.sector2)

    def draw_osculating_circle(
        self, painter: QPainter, arc_radius: float, point_arc_center: tuple[float, float],
        point_one: tuple[float, float], point_end: tuple[float, float]):
        """Draw osculating circle"""
        if self.ecfg["show_osculating_circle"]:
            self.pen.setWidth(self.ecfg["osculating_circle_width"])
            self.pen.setColor(self.ecfg["osculating_circle_color"])
            painter.setPen(self.pen)
            painter.drawLine(*point_arc_center, *point_one)  # radius line
            painter.drawLine(*point_arc_center, *point_end)  # radius line
            painter.drawEllipse(
                point_arc_center[0] - arc_radius,
                point_arc_center[1] - arc_radius,
                arc_radius * 2, arc_radius * 2)

    def draw_curve(self, painter: QPainter, curve_section: list[QPointF]):
        """Draw curve"""
        if self.ecfg["show_curve_section"]:
            self.pen.setWidth(self.ecfg["curve_section_width"])
            self.pen.setColor(self.ecfg["curve_section_color"])
            painter.setPen(self.pen)
            painter.drawPolyline(curve_section)

    def draw_marked_coords(self, painter: QPainter):
        """Draw marked coordinates"""
        if self.ecfg["show_marked_coordinates"] and self.marked_coords:
            self.pen.setWidth(self.ecfg["marked_coordinates_size"])
            self.pen.setColor(self.ecfg["marked_coordinates_color"])
            painter.setPen(self.pen)
            painter.drawPoints(self.marked_coords)

        if self.ecfg["show_highlighted_coordinates"] and self.highlighted_coords:
            self.pen.setWidth(self.ecfg["highlighted_coordinates_width"])
            self.pen.setColor(self.ecfg["highlighted_coordinates_color"])
            painter.setPen(self.pen)
            x, y = self.highlighted_coords
            highlighted_size = self.ecfg["highlighted_coordinates_size"]
            painter.drawRect(
                x - highlighted_size,
                y - highlighted_size,
                highlighted_size * 2,
                highlighted_size * 2
            )

    def draw_distance_circle(self, painter: QPainter):
        """Draw distance circle"""
        if self.ecfg["show_distance_circle"]:
            self.pen.setWidth(self.ecfg["distance_circle_width"])
            self.pen.setColor(self.ecfg["distance_circle_color"])
            painter.setPen(self.pen)
            center_offset_x = self.center_x + self.view_offset_x
            center_offset_y = self.center_y + self.view_offset_y
            for circle_radius in self.distance_circle_radius:
                if circle_radius > 0:
                    circle_radius *= self.map_scale
                    painter.drawEllipse(
                        center_offset_x - circle_radius,
                        center_offset_y - circle_radius,
                        circle_radius * 2,
                        circle_radius * 2,
                    )

    def draw_corner_number(self, painter: QPainter, map_length: float):
        """Draw corner number"""
        raw_corners = self.map_data.corners
        if self.ecfg["show_corner_number"] and raw_corners:
            raw_coords = self.map_data.coords
            raw_dists = self.map_data.dists
            if self.ecfg["show_dark_background"]:
                font_color = self.ecfg["font_color_light"]
            else:
                font_color = self.ecfg["font_color_dark"]
            self.pen.setColor(font_color)
            painter.setFont(self.font_corner)
            painter.setPen(self.pen)
            end_node = len(raw_coords) - 1
            font_size = self.font_corner.pixelSize()
            text_width = font_size * 2
            for corner_number, (pos_dist, align_left) in enumerate(raw_corners, 1):
                if pos_dist >= map_length:
                    continue
                dist_index = calc.binary_search_higher_column(raw_dists, pos_dist, 0, end_node)
                next_index = dist_index + 1
                if next_index > end_node:
                    next_index = 0
                pos_x1, pos_y1, pos_x2, pos_y2 = calc.line_intersect_coords(
                    raw_coords[dist_index],  # point a
                    raw_coords[next_index],  # point b
                    1.57079633,  # 90 degree rotation
                    font_size,
                )
                if align_left:
                    pos_x, pos_y = pos_x2, pos_y2
                else:
                    pos_x, pos_y = pos_x1, pos_y1
                painter.drawText(
                    pos_x - font_size,
                    pos_y - font_size,
                    text_width,
                    text_width,
                    Qt.AlignCenter,
                    f"{corner_number}",
                )
            # Reset font
            painter.setFont(self.font())

    def draw_center_mark(self, painter: QPainter, yaw_radians: float):
        """Draw center mark"""
        if self.ecfg["show_center_mark"]:
            self.pen.setWidth(self.ecfg["center_mark_width"])
            self.pen.setColor(self.ecfg["center_mark_color"])
            painter.setPen(self.pen)
            center_offset_x = self.center_x + self.view_offset_x
            center_offset_y = self.center_y + self.view_offset_y
            center_mark_radius = self.ecfg["center_mark_radius"] * self.map_scale
            painter.translate(center_offset_x, center_offset_y)
            painter.rotate(calc.degrees(yaw_radians))
            painter.drawLine(-center_mark_radius, 0, center_mark_radius, 0)
            painter.drawLine(0, -center_mark_radius, 0, center_mark_radius)
            painter.resetTransform()

    def update_info_rect(self, painter: QPainter):
        """Update info rect"""
        margin = self.ecfg["inner_margin"]
        self.rect_info.setRect(
            margin, margin, (self.center_x - margin) * 2,
            (self.center_y - margin - self.slider_pos_dist.height()) * 2
        )
        if self.ecfg["show_dark_background"]:
            font_color = self.ecfg["font_color_light"]
        else:
            font_color = self.ecfg["font_color_dark"]
        self.pen.setColor(font_color)
        painter.setPen(self.pen)

    def draw_map_info(self, painter: QPainter, total_nodes: int, map_length: float):
        """Draw map info"""
        if self.ecfg["show_map_info"]:
            painter.drawText(
                self.rect_info, Qt.AlignRight,
                f"{map_length:.3f}m ({total_nodes} nodes)"
            )

    def draw_curve_info(
        self, painter: QPainter, curve_length: float, arc_radius: float, arc_angle: float,
        curve_desc: str, length_desc: str):
        """Draw curve info"""
        if self.ecfg["show_curve_info"]:
            painter.drawText(
                self.rect_info, Qt.AlignLeft,
                (
                    f"Curve: {curve_length:.3f}m ({length_desc})\n"
                    f"Radius: {arc_radius:.3f}m ({curve_desc})\n"
                    f"Angle: {arc_angle:.3f}°"
                    #f"Curvature: {calc.curvature(arc_radius):.6f}"
                )
            )

    def draw_slope_info(
        self, painter: QPainter, slope_percent: float, slope_angle: float,
        slope_delta: float, slope_desc: str):
        """Draw slope info"""
        if self.ecfg["show_slope_info"]:
            painter.drawText(
                self.rect_info, Qt.AlignLeft | Qt.AlignBottom,
                (
                    f"Slope: {slope_percent:.3%} ({slope_desc})\n"
                    f"Angle: {slope_angle:.3f}°\n"
                    f"Delta: {slope_delta:.3f}m"
                )
            )

    def draw_position_info(
        self, painter: QPainter, pos_x: float, pos_y: float, pos_z: float,
        pos_dist: float, node_index: int):
        """Draw position info"""
        if self.ecfg["show_position_info"]:
            painter.drawText(
                self.rect_info, Qt.AlignRight | Qt.AlignBottom,
                (
                    f"{pos_dist:.3f}m (node {node_index + 1})\n"
                    f"{pos_x:.3f}m, {pos_y:.3f}m, {pos_z:.3f}m"
                )
            )


def gen_section_path(section_nodes: int, seek_index: int, raw_coords: tuple):
    """Generate section path from selected nodes"""
    total_nodes = len(raw_coords)
    max_nodes = int(min(section_nodes, total_nodes - 2))
    for index in range(max_nodes):
        index += seek_index
        if index >= total_nodes:
            index -= total_nodes
        yield QPointF(*raw_coords[index])


def calc_section_length(
    map_length: float, section_nodes: int, seek_index: int, raw_dists: tuple) -> float:
    """Calculate section length from selected nodes"""
    total_nodes = len(raw_dists)
    max_nodes = int(min(section_nodes, total_nodes - 2))
    end_index = seek_index + max_nodes
    if end_index >= total_nodes:
        length = (
            map_length - raw_dists[seek_index][0]
            + raw_dists[end_index - total_nodes][0])
    else:
        length = raw_dists[end_index][0] - raw_dists[seek_index][0]
    return length


def calc_section_height_delta(
    section_nodes: int, seek_index: int, raw_dists: tuple) -> float:
    """Calculate section height delta from selected nodes"""
    total_nodes = len(raw_dists)
    max_nodes = int(min(section_nodes, total_nodes - 2))
    end_index = seek_index + max_nodes
    if end_index >= total_nodes:
        end_index -= total_nodes
    height_delta = raw_dists[end_index][1] - raw_dists[seek_index][1]
    return height_delta


def curve_description(arc_radius: float, turn_direct: int, curve_grade: tuple) -> str:
    """Curve description"""
    if arc_radius >= curve_grade[-1][0]:
        return curve_grade[-1][1]
    if turn_direct > 0:
        direct_desc = "Right"
    else:
        direct_desc = "Left"
    curve_desc = calc.select_grade(curve_grade, arc_radius)
    return f"{direct_desc} {curve_desc}"
