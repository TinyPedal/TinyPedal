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
Track corner editor
"""

from __future__ import annotations

from PySide2.QtCore import QPoint, Qt
from PySide2.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QMenu,
    QMessageBox,
    QSplitter,
    QTableWidget,
    QVBoxLayout,
)

from .. import api
from ._common import (
    BaseEditor,
    BatchOffset,
    CompactButton,
    FloatTableItem,
    NoScrollComboBox,
    UIScaler,
)
from .track_map_viewer import MapView


class TrackCornerEditor(BaseEditor):
    """Track corner editor"""

    def __init__(self, parent):
        super().__init__(parent)
        self.set_utility_title("Track Corner Editor")

        self.corner_header = ("distance", "alignment")
        self.corner_align = ("Left", "Right")
        self._verify_enabled = True

        # Set panels
        self.trackmap_panel = self.set_layout_trackmap()
        self.editor_panel = self.set_layout_editor()
        splitter = QSplitter(Qt.Horizontal, self)
        splitter.setHandleWidth(5)
        splitter.addWidget(self.trackmap_panel)
        splitter.addWidget(self.editor_panel)
        splitter.setCollapsible(0, False)
        splitter.setCollapsible(1, False)

        # Set layout
        layout_main = QVBoxLayout()
        layout_main.setContentsMargins(self.MARGIN, self.MARGIN, self.MARGIN, self.MARGIN)
        layout_main.addWidget(splitter)
        self.setLayout(layout_main)

        # Init table
        self.refresh_table()

    def set_layout_trackmap(self):
        """Set track map panel"""
        self.trackmap = MapView(self)
        self.trackmap.reloaded.connect(self.refresh_table)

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

    def set_layout_editor(self):
        """Set editor panel"""
        # Table
        self.table_corners = QTableWidget(self)
        self.table_corners.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table_corners.verticalHeader().setSectionResizeMode(QHeaderView.Fixed)
        self.table_corners.setColumnCount(len(self.corner_header))
        self.table_corners.setHorizontalHeaderLabels([h.capitalize() for h in self.corner_header])
        self.table_corners.horizontalHeader().setSectionResizeMode(1, QHeaderView.Fixed)
        self.table_corners.setColumnWidth(1, UIScaler.size(6))
        self.table_corners.cellChanged.connect(self.verify_input)

        self.table_context_menu = self.set_context_menu()
        self.table_corners.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table_corners.customContextMenuRequested.connect(self.open_context_menu)

        # Set position menu
        setpos_menu = QMenu(self)

        setpos_frommap = setpos_menu.addAction("From Map")
        setpos_frommap.triggered.connect(self.set_position_from_map)

        setpos_fromtele = setpos_menu.addAction("From Telemetry")
        setpos_fromtele.triggered.connect(self.set_position_from_tele)

        button_setpos = CompactButton("Set Pos", has_menu=True)
        button_setpos.setMenu(setpos_menu)

        # Button
        add_menu = QMenu(self)

        add_empty = add_menu.addAction("Empty")
        add_empty.triggered.connect(self.add_corner)

        add_frommap = add_menu.addAction("From Map")
        add_frommap.triggered.connect(self.add_corner_from_map)

        add_fromtele = add_menu.addAction("From Telemetry")
        add_fromtele.triggered.connect(self.add_corner_from_tele)

        button_add = CompactButton("Add", has_menu=True)
        button_add.setMenu(add_menu)

        button_sort = CompactButton("Sort")
        button_sort.clicked.connect(self.sort_corners)

        button_delete = CompactButton("Delete")
        button_delete.clicked.connect(self.delete_corners)

        button_offset = CompactButton("Offset")
        button_offset.clicked.connect(self.open_offset_dialog)

        button_save = CompactButton("Save")
        button_save.clicked.connect(self.saving)

        button_close = CompactButton("Close")
        button_close.clicked.connect(self.close)

        layout_top = QHBoxLayout()
        layout_top.addWidget(button_setpos)
        layout_top.addWidget(button_offset)
        layout_top.addStretch(1)
        layout_top.addWidget(button_save)

        layout_button = QHBoxLayout()
        layout_button.addWidget(button_add)
        layout_button.addWidget(button_sort)
        layout_button.addWidget(button_delete)
        layout_button.addStretch(1)
        layout_button.addWidget(button_close)

        layout_editor = QVBoxLayout()
        layout_editor.addLayout(layout_top)
        layout_editor.addWidget(self.table_corners)
        layout_editor.addLayout(layout_button)
        layout_editor.setContentsMargins(0, 0, 0, 0)

        editor_panel = QFrame(self)
        editor_panel.setFixedWidth(UIScaler.size(16))
        editor_panel.setLayout(layout_editor)
        return editor_panel

    def refresh_table(self):
        """Refresh table"""
        self.table_corners.setRowCount(0)

        data = self.trackmap.map_data.corners
        for row_index, (corner_dist, align_left) in enumerate(data):
            self.add_table_row(row_index, corner_dist, align_left)
        self.sort_corners()
        self.mark_positions_on_map()

    def add_table_row(self, row_index: int, corner_dist: float = 0, align_left: int = 1):
        """Add new table row"""
        self._verify_enabled = False
        self.table_corners.insertRow(row_index)
        combo_edit = NoScrollComboBox()
        combo_edit.addItems(self.corner_align)
        combo_edit.setCurrentText(self.corner_align[not align_left])
        combo_edit.currentTextChanged.connect(self.set_modified)
        combo_edit.currentTextChanged.connect(self.mark_positions_on_map)
        self.table_corners.setItem(row_index, 0, FloatTableItem(corner_dist))
        self.table_corners.setCellWidget(row_index, 1, combo_edit)
        self._verify_enabled = True

    def open_offset_dialog(self):
        """Open offset dialog"""
        if self.column_selection_count(0) == 0:
            msg_text = (
                "Select <b>one or more values</b> from <b>distance</b> "
                "column to apply offset."
            )
            QMessageBox.warning(self, "Error", msg_text)
            return

        _dialog = BatchOffset(self, self.apply_batch_offset)
        _dialog.config(2, 0.1, -99999, 99999)
        _dialog.open()

    def apply_batch_offset(self, offset: float, is_scale_mode: bool):
        """Apply batch offset"""
        self._verify_enabled = False
        for item in self.table_corners.selectedItems():
            value = item.value()
            if is_scale_mode:
                value *= offset
            else:
                value += offset
            item.setValue(round(value))
        self.sort_corners()
        self._verify_enabled = True
        self.set_modified()
        self.mark_positions_on_map()

    def set_position_from_map(self):
        """Set position from map"""
        self.set_position(self.trackmap.map_seek_dist, "from map")

    def set_position_from_tele(self):
        """Set position from telemetry"""
        self.set_position(api.read.lap.distance(), "from telemetry")

    def set_position(self, position: float, source: str):
        """Set position to selected cell"""
        if self.column_selection_count(0) != 1:  # limit to one selected cell
            msg_text = (
                "Select <b>one value</b> from <b>distance</b> column to set position."
            )
            QMessageBox.warning(self, "Error", msg_text)
            return

        if not self.confirm_operation(message=f"Set position at <b>{position}</b> {source}?"):
            return

        pos_curr = round(position)
        row_index = self.table_corners.currentRow()
        self.table_corners.item(row_index, 0).setValue(pos_curr)
        self.mark_positions_on_map()
        self.highlight_position_on_map()
        self.table_corners.setCurrentCell(-1, -1)  # deselect to avoid mis-clicking

    def add_corner(self, checked=None, corner_dist: float = 0):
        """Add new corner entry"""
        if not self.trackmap.map_filename:
            QMessageBox.warning(self, "Error", "Track map is not loaded.")
            return

        row_index = self.table_corners.rowCount()
        if checked is None:
            self.add_table_row(row_index, corner_dist)
        else:
            self.add_table_row(row_index)
        self.table_corners.setCurrentCell(row_index, 0)

    def add_corner_from_map(self):
        """Add new corner entry at selected map position"""
        self.add_corner(corner_dist=float(self.trackmap.map_seek_dist))
        self.sort_corners()
        self.mark_positions_on_map()

    def add_corner_from_tele(self):
        """Add new corner entry at current vehicle position"""
        self.add_corner(corner_dist=api.read.lap.distance())
        self.sort_corners()
        self.mark_positions_on_map()

    def insert_corner(self, row_offset: int = 0):
        """Insert new corner entry"""
        row_index = self.table_corners.currentRow() + row_offset
        self.add_table_row(row_index)
        self.table_corners.setCurrentCell(row_index, 0)

    def sort_corners(self):
        """Sort corners by distance in ascending order"""
        if self.table_corners.rowCount() > 1:
            self.table_corners.sortItems(0)
            self.set_modified()

    def delete_corners(self):
        """Delete corners entry"""
        selected_rows = {data.row() for data in self.table_corners.selectedIndexes()}
        if not selected_rows:
            QMessageBox.warning(self, "Error", "No data selected.")
            return

        if not self.confirm_operation(message="<b>Delete selected rows?</b>"):
            return

        for row_index in sorted(selected_rows, reverse=True):
            self.table_corners.removeRow(row_index)
        self.set_modified()
        self.mark_positions_on_map()

    def update_corners_temp(self):
        """Update temporary changes to corners"""
        table = self.table_corners
        temp = (
            (
                round(table.item(row_index, 0).value()),
                int(table.cellWidget(row_index, 1).currentText() != "Right"),
            )
            for row_index in range(table.rowCount())
        )
        return tuple(temp)

    def saving(self):
        """Save corners data"""
        self.sort_corners()
        if not self.trackmap.save_trackmap():
            QMessageBox.warning(self, "Error", "Track map is not loaded.")
            return

        self.set_unmodified()
        msg_text = f"Track corner number saved for:<br><b>{self.trackmap.map_filename}</b>"
        QMessageBox.information(self, "Saved", msg_text)

    def column_selection_count(self, column_index: int = 0) -> int:
        """Column selection count"""
        row_count = 0
        for data in self.table_corners.selectedIndexes():
            if data.column() == column_index:
                row_count += 1
            else:
                return 0
        return row_count

    def verify_input(self, row_index: int, column_index: int):
        """Verify input value"""
        if self._verify_enabled:
            self.set_modified()
            if column_index == 0:
                item = self.table_corners.item(row_index, column_index)
                item.validate()
                self.sort_corners()
                self.mark_positions_on_map()

    def set_context_menu(self):
        """Set context menu"""
        menu = QMenu(self)
        menu.addAction("Highlight on Map")
        menu.addSeparator()
        menu.addSeparator()
        menu.addAction("Set from Map")
        menu.addAction("Set from Telemetry")
        menu.addSeparator()
        menu.addAction("Insert Row Above")
        menu.addAction("Insert Row Below")
        menu.addAction("Delete Rows")
        return menu

    def open_context_menu(self, position: QPoint):
        """Open context menu"""
        item = self.table_corners.itemAt(position)
        if not item or item.column() == 3:
            return

        position += QPoint(  # position correction from header
            self.table_corners.verticalHeader().width(),
            self.table_corners.horizontalHeader().height(),
        )
        selected_action = self.table_context_menu.exec_(
            self.table_corners.mapToGlobal(position))
        if not selected_action:
            return

        action = selected_action.text()
        if action == "Highlight on Map":
            self.mark_positions_on_map()
            self.highlight_position_on_map()
        elif action == "Set from Map":
            self.set_position_from_map()
        elif action == "Set from Telemetry":
            self.set_position_from_tele()
        elif action == "Insert Row Above":
            self.insert_corner(0)
        elif action == "Insert Row Below":
            self.insert_corner(1)
        elif action == "Delete Rows":
            self.delete_corners()

    def highlight_position_on_map(self):
        """Highlight selected position on map"""
        value = self.table_corners.item(self.table_corners.currentRow(), 0).value()
        self.trackmap.spinbox_pos_dist.setValue(value)
        self.trackmap.update_highlighted_coords()

    def mark_positions_on_map(self):
        """Mark all positions on map"""
        temp_corners = self.update_corners_temp()
        temp_coords = {dist for dist, _ in temp_corners}
        self.trackmap.update_marked_coords(temp_coords, temp_corners)
