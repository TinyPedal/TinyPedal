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
Overlay base window, events.
"""

from __future__ import annotations

import logging
from typing import Any

from PySide2.QtCore import QBasicTimer, Qt, Slot
from PySide2.QtGui import QColor, QFont, QFontMetrics, QPalette, QPixmap
from PySide2.QtWidgets import QGridLayout, QLayout, QMenu, QWidget

from .. import app_signal, overlay_signal, realtime_state
from ..configuration import Configuration
from ..constant import APP
from ..formatter import format_module_name
from ..regex_pattern import FONT_WEIGHT_MAP
from ._common import FontMetrics, MousePosition
from ._painter import RawImage, RawText

logger = logging.getLogger(__name__)
mousepos = MousePosition()  # single instance shared by all widgets


class Base(QWidget):
    """Base window"""

    def __init__(self, config: Configuration, widget_name: str):
        # Set parent if "combined_mode" option enabled (None if not)
        from .. import container

        super().__init__(container.overlay)

        # Base config
        self.widget_name = widget_name
        self.cfg = config
        self._combined_mode = self.cfg.overlay["combined_mode"]  # store state

        # Widget config
        self.wcfg = validate_option(self.cfg.user.setting[widget_name])

        # Base setting
        if not self._combined_mode:
            self.setWindowTitle(f"{APP.DISPLAY_NAME} - {widget_name.capitalize()}")
        self.move(self.wcfg["position_x"], self.wcfg["position_y"])

        # Set update timer
        self._update_timer = QBasicTimer()
        self._update_interval = max(
            self.wcfg["update_interval"],
            self.cfg.application["minimum_update_interval"],
        )

    def start(self):
        """Set initial widget state in orders, and start update"""
        self.__connect_signal()
        if self._combined_mode:
            self.show()
        else:
            self.__set_window_attributes()  # 1
            self.__set_window_flags()  # 2
        self.__toggle_timer(not realtime_state.active)

    def stop(self):
        """Stop and close widget"""
        widget_name = self.widget_name
        self.__toggle_timer(True)
        self.__break_signal()
        self.__unload_resource()
        if not self.close():
            logger.error("FAILED TO CLOSE: widget %s", widget_name)

    @property
    def closed(self) -> bool:
        """Close state"""
        return not self.__dict__ and self.close()

    def post_update(self):
        """Run once after state inactive"""

    def __unload_resource(self):
        """Unload widget resource"""
        self.__dict__.clear()

    def __set_window_attributes(self):
        """Set window attributes"""
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        if self.cfg.compatibility["enable_translucent_background"]:
            self.setAttribute(Qt.WA_TranslucentBackground, True)
        else:
            self.__set_window_style()

    def __set_window_flags(self):
        """Set window flags"""
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        if not self.cfg.overlay["vr_compatibility"]:  # hide taskbar widget
            self.setWindowFlag(Qt.Tool, True)
        if self.cfg.compatibility["enable_bypass_window_manager"]:
            self.setWindowFlag(Qt.X11BypassWindowManagerHint, True)
        self.__toggle_lock(locked=self.cfg.overlay["fixed_position"])

    def __set_window_style(self):
        """Set window style"""
        palette = self.palette()
        palette.setColor(QPalette.Window, self.cfg.compatibility["background_color_global"])
        self.setPalette(palette)

    def __save_position(self):
        """Save widget position"""
        save_changes = False
        x_pos = self.x()
        y_pos = self.y()
        if self.wcfg["position_x"] != x_pos:
            self.wcfg["position_x"] = x_pos
            save_changes = True
        if self.wcfg["position_y"] != y_pos:
            self.wcfg["position_y"] = y_pos
            save_changes = True
        if save_changes:
            self.cfg.save()

    @Slot(bool)  # type: ignore[operator]
    def __toggle_lock(self, locked: bool):
        """Toggle widget lock state"""
        self.setWindowFlag(Qt.WindowTransparentForInput, locked)
        # Need re-check after lock/unlock
        self.setHidden(self.cfg.overlay["auto_hide"] and not realtime_state.active)

    @Slot(bool)  # type: ignore[operator]
    def __toggle_vr_compat(self, enabled: bool):
        """Toggle widget VR compatibility"""
        self.setWindowFlag(Qt.Tool, not enabled)
        # Need re-check
        self.setHidden(self.cfg.overlay["auto_hide"] and not realtime_state.active)

    @Slot(bool)  # type: ignore[operator]
    def __toggle_timer(self, paused: bool):
        """Toggle widget timer state"""
        if paused:
            self._update_timer.stop()
            self.post_update()
        else:
            self._update_timer.start(self._update_interval, self)

    def __connect_signal(self):
        """Connect overlay lock and hide signal"""
        overlay_signal.paused.connect(self.__toggle_timer)
        if not self._combined_mode:
            overlay_signal.locked.connect(self.__toggle_lock)
            overlay_signal.hidden.connect(self.setHidden)
            overlay_signal.iconify.connect(self.__toggle_vr_compat)

    def __break_signal(self):
        """Disconnect overlay lock and hide signal"""
        overlay_signal.paused.disconnect(self.__toggle_timer)
        if not self._combined_mode:
            overlay_signal.locked.disconnect(self.__toggle_lock)
            overlay_signal.hidden.disconnect(self.setHidden)
            overlay_signal.iconify.disconnect(self.__toggle_vr_compat)

    def mouseMoveEvent(self, event):
        """Update widget position"""
        if mousepos.valid() and event.buttons() == Qt.LeftButton:
            # Snapping to reference grid if Ctrl is pressed
            if (event.modifiers() & Qt.ControlModifier):
                self.move(mousepos.snapping(self, event.globalPos()))
            else:
                self.move(mousepos.moving(event.globalPos()))

    def mousePressEvent(self, event):
        """Set offset position & press state"""
        # Certain situation or platform can bypass "WindowTransparentForInput" flag
        # Make sure overlay cannot be dragged while "fixed_position" enabled
        if not self.cfg.overlay["fixed_position"] and event.buttons() == Qt.LeftButton:
            mousepos.config(
                event.pos(),
                self.cfg.overlay["enable_grid_move"],
                self.cfg.application["grid_move_size"],
                self.cfg.application["snap_gap"],
                self.cfg.application["snap_distance"],
            )

    def mouseReleaseEvent(self, event):
        """Save position on release"""
        mousepos.reset()
        self.__save_position()

    def contextMenuEvent(self, event):
        """Widget context menu"""
        menu = QMenu()

        show_name = menu.addAction(format_module_name(self.widget_name))
        show_name_font = show_name.font()
        show_name_font.setBold(True)
        show_name.setFont(show_name_font)
        menu.addSeparator()

        menu.addAction("Config")
        menu.addSeparator()
        menu.addAction("Center Horizontally")
        menu.addAction("Center Vertically")
        menu.addSeparator()
        menu.addAction("Reload")
        menu.addAction("Disable")

        selected_action = menu.exec_(event.globalPos())
        if not selected_action:
            return

        action = selected_action.text()
        if action == "Center Horizontally":
            self.move((self.screen().geometry().width() - self.width()) // 2, self.y())
            self.__save_position()
        elif action == "Center Vertically":
            self.move(self.x(), (self.screen().geometry().height() - self.height()) // 2)
            self.__save_position()
        elif action == "Config":
            config_widget(self.widget_name)
        elif action == "Reload":
            reload_widget(self.widget_name)
        elif action == "Disable":
            disable_widget(self.widget_name)

    def closeEvent(self, event):
        """Ignore attempts to close via window Close button when VR compatibility enabled"""
        if self.__dict__:
            event.ignore()


class Overlay(Base):
    """Inherit base window, add common GUI methods"""

    def __init__(self, config, widget_name):
        super().__init__(config,widget_name)
        self.background_alpha = self.wcfg["opacity"]
        self.race_style = (self.wcfg["enable_race_style"] and not self.wcfg.get("enable_race_panel")
                           and not self.wcfg.get("enable_timing_tower"))
        if not self.wcfg.get("enable_race_panel") and not self.wcfg.get("enable_timing_tower"):
            # Classic widgets cache their brushes at construction. Fade their configured
            # backdrop colors in a private copy, leaving the preset palette intact.
            self.wcfg = self.wcfg.copy()
            if self.race_style and self.wcfg.get("font_name") == "Consolas":
                self.wcfg["font_name"] = "Segoe UI"
            for key,value in self.wcfg.items():
                if key.startswith("background_color") and isinstance(value,str):
                    ink = QColor(value)
                    if ink.isValid():
                        # Neutral factory cells become recessed wells over the glass.
                        # Preserve deliberately transparent cells and custom colors.
                        if (self.race_style and ink.saturation() == 0 and ink.value() <= 64
                                and value == config.default.setting[widget_name].get(key)):
                            alpha = ink.alphaF()
                            ink = QColor("#394349")
                            ink.setAlphaF(alpha * .36)
                        ink.setAlphaF(ink.alphaF()*self.background_alpha)
                        self.wcfg[key] = ink.name(QColor.HexArgb)

    def config_font(self, name: str = "", size: float = 1, weight: str = "") -> QFont:
        """Config font

        Used for draw text in widget that uses QPainter,
        or get font metrics reading for sizing elements.

        Args:
            name: font name string.
            size: font size in pixel, minimum limit 1px.
            weight (optional): font weight name string, convert name to capital.

        Returns:
            QFont object.
        """
        font = self.font()  # get existing widget font
        font.setFamily(name)
        font.setPixelSize(max(int(size), 1))
        if weight:
            font.setWeight(FONT_WEIGHT_MAP[weight])
        return font

    def get_font_metrics(self, font: QFont) -> FontMetrics:
        """Get font metrics

        Args:
            font: QFont object.

        Returns:
            FontMetrics object.
        """
        # Disable font hinting for more accuracy (necessary for pyside6)
        font.setHintingPreference(QFont.PreferNoHinting)
        font_metrics = QFontMetrics(font)
        return FontMetrics(
            metrics=font_metrics,
            width=(max(font_metrics.averageCharWidth(),font_metrics.horizontalAdvance("0"))
                   if self.race_style else font_metrics.averageCharWidth()),
            height=font_metrics.height(),
            leading=font_metrics.leading(),
            capital=font_metrics.capHeight(),
            descent=font_metrics.descent(),
            voffset=self.__calc_font_offset(font_metrics),
        )

    def __calc_font_offset(self, metrics: QFontMetrics) -> int:
        """Calculate auto font vertical offset

        Find difference between actual height and height reading
        and use as offset for center vertical alignment position
        for overlay that uses QPainter drawing.

        Args:
            metrics: FontMetrics object.

        Returns:
            Calculated font offset in pixel.
        """
        if self.wcfg["enable_auto_font_offset"]:
            return (
                metrics.capHeight()
                + metrics.descent() * 2
                + metrics.leading() * 2
                - metrics.height()
            )
        return self.wcfg["font_offset_vertical"]

    @staticmethod
    def set_padding(size: int, scale: float) -> int:
        """Set padding

        Args:
            size: reference font size in pixel.
            scale: scale font size for relative padding.

        Returns:
            Padding size in pixel.
        """
        return round(size * scale)

    @staticmethod
    def set_text_alignment(align: str = "Center") -> Qt.Alignment:
        """Set text alignment

        Args:
            align: "Center", "Left", "Right".

        Returns:
            Qt alignment.
        """
        if align == "Left":
            return Qt.AlignLeft | Qt.AlignVCenter
        if align == "Right":
            return Qt.AlignRight | Qt.AlignVCenter
        return Qt.AlignCenter

    def set_rawtext(
        self,
        *,
        font: QFont | None = None,
        text: str = "",
        padding: int = 0,
        width: int = 0,
        height: int = 0,
        fixed_width: int = 0,
        fixed_height: int = 0,
        offset_y: int = 0,
        fg_color: str = "",
        bg_color: str = "",
        alignment: str = "Center",
        last: Any | None = None,
        count: int = 1,
    ) -> tuple[RawText, ...] | RawText:
        """Set RawText, keyword arguments only

        Args:
            font: QFont.
            text: bar text.
            padding: bar padding.
            width: fixed width in pixel.
            height: fixed height in pixel.
            fixed_width: fixed width in pixel, takes priority over width.
            fixed_height: fixed height in pixel, takes priority over height.
            offset_y: font vertical offset in pixel.
            fg_color: foreground (font) color.
            bg_color: background color.
            alignment: 'Center', 'Left', 'Right'.
            last: cache last data for comparison.
            count: number of RawText to set.

        Returns:
            A single or multiple(tuple) RawText instances,
            depends on count value (default 1).
        """
        bar_set = (
            RawText(
                parent=self,
                font=font,
                padding=padding,
                width=width,
                height=height,
                fixed_width=fixed_width,
                fixed_height=fixed_height,
                offset_y=offset_y,
                fg_color=fg_color,
                bg_color=bg_color,
                text=text,
                alignment=alignment,
                last=last,
            )
            for _ in range(count)
        )
        if count > 1:
            return tuple(bar_set)
        return next(bar_set)

    def set_rawimage(
        self,
        *,
        image: QPixmap | None = None,
        width: int = 0,
        height: int = 0,
        fixed_width: int = 0,
        fixed_height: int = 0,
        bg_color: str = "",
        last: Any | None = None,
        count: int = 1,
    ) -> tuple[RawImage, ...] | RawImage:
        """Set RawImage, keyword arguments only

        Args:
            image: QPixmap image.
            width: fixed width in pixel.
            height: fixed height in pixel.
            fixed_width: fixed width in pixel, takes priority over width.
            fixed_height: fixed height in pixel, takes priority over height.
            bg_color: background color.
            last: cache last data for comparison.
            count: number of RawImage to set.

        Returns:
            A single or multiple(tuple) RawImage instances,
            depends on count value (default 1).
        """
        bar_set = (
            RawImage(
                parent=self,
                image=image,
                width=width,
                height=height,
                fixed_width=fixed_width,
                fixed_height=fixed_height,
                bg_color=bg_color,
                last=last,
            )
            for _ in range(count)
        )
        if count > 1:
            return tuple(bar_set)
        return next(bar_set)

    @staticmethod
    def set_grid_layout_vert(
        layout: QGridLayout,
        targets: tuple[QWidget, ...],
        row_start: int = 1,
        column: int = 4,
    ):
        """Set grid layout - vertical

        Default row index start from 1; reserve row index 0 for caption.
        """
        for index, target in enumerate(targets):
            layout.addWidget(target, index + row_start, column)

    @staticmethod
    def set_grid_layout_quad(
        layout: QGridLayout,
        targets: tuple[QWidget | QLayout, ...],
        row_start: int = 1,
        column_start: int = 0,
        column_offset: int = 9,
    ):
        """Set grid layout - quad - (0,1), (2,3), (4,5), ...

        Default row index start from 1; reserve row index 0 for caption.
        """
        for index, target in enumerate(targets):
            row = row_start + (index // 2)
            column = column_start + (index % 2) * column_offset
            if isinstance(target, QWidget):
                layout.addWidget(target, row, column)
            else:
                layout.addLayout(target, row, column)

    @staticmethod
    def set_grid_layout_table_row(
        layout: QGridLayout,
        targets: tuple[QWidget, ...],
        column_start: int = 0,
        row: int = 0,
        right_to_left: bool = False,
        hide_start: int = 99999,
    ):
        """Set grid layout - table by keys of each row"""
        if right_to_left:
            enum_target = enumerate(reversed(targets), column_start)
        else:
            enum_target = enumerate(targets, column_start)
        for column, target in enum_target:
            layout.addWidget(target, row, column)
            if hide_start <= column:
                target.hide()

    @staticmethod
    def set_grid_layout_table_column(
        layout: QGridLayout,
        targets: tuple[QWidget, ...],
        row_start: int = 0,
        column: int = 0,
        bottom_to_top: bool = False,
        hide_start: int = 99999,
    ):
        """Set grid layout - table by keys of each column"""
        if bottom_to_top:
            enum_target = enumerate(reversed(targets), row_start)
        else:
            enum_target = enumerate(targets, row_start)
        for row, target in enum_target:
            layout.addWidget(target, row, column)
            if hide_start <= row:
                target.hide()

    def set_grid_layout_table_caption(
        self,
        layout: QGridLayout,
        padding: int = 0,
        row: int = 0,
        row_start: int = 1,
        transparent_columns: tuple[str, ...] = (),
    ):
        """Set grid layout - table caption row

        Set caption for each "display_order_*" column that contains widget at row_start,
        with text from corresponding "caption_text_*" option. Caption expands column width
        to fit text. Empty caption text fills column with caption background only.

        If "caption_text_title" option is not empty, title text is displayed (left aligned)
        across leading columns that have empty caption text, without expanding column width.
        Leading transparent columns are excluded from title.

        Args:
            layout: table grid layout.
            padding: horizontal padding in pixel.
            row: caption row index.
            row_start: table row start index, for checking column existence.
            transparent_columns: column names that use transparent caption background,
                except when within title.
        """
        font_cap = self.config_font(
            self.wcfg["font_name"],
            self.wcfg["font_size"] * self.wcfg["font_scale_caption"],
            self.wcfg["font_weight"],
        )
        font_cap_m = self.get_font_metrics(font_cap)

        # Caption text of existing columns, sorted by column index
        captions = sorted(
            (
                column,
                self.wcfg[f"caption_text_{name}"],  # raise error if caption text option missing
                self.wcfg.get(f"{name}_text_alignment", "Center"),
                name in transparent_columns,
            )
            for key, column in self.wcfg.items()
            if key.startswith("display_order_")
            and layout.itemAtPosition(row_start, column) is not None
            and (name := key[len("display_order_") :])  # get column type name
        )

        # Title across leading columns with empty caption text, after transparent columns
        title = self.wcfg.get("caption_text_title", "")
        title_start = 0
        title_span = 0
        if title:
            for _, _, _, transparent in captions:
                if not transparent:
                    break
                title_start += 1
            for _, text, _, _ in captions[title_start:]:
                if text:
                    break
                title_span += 1
        title_end = title_start + title_span
        if title_span:
            cap_temp = self.set_rawtext(
                font=font_cap,
                text=title,
                padding=padding,
                fixed_height=font_cap_m.height,
                offset_y=font_cap_m.voffset,
                fg_color=self.wcfg["font_color_caption"],
                bg_color=self.wcfg["background_color_caption"],
                alignment="Left",
            )
            column_first = captions[title_start][0]
            column_last = captions[title_end - 1][0]
            layout.addWidget(cap_temp, row, column_first, 1, column_last - column_first + 1)

        for column, text, align, transparent in captions[:title_start] + captions[title_end:]:
            cap_temp = self.set_rawtext(
                font=font_cap,
                text=text,
                padding=padding,
                width=font_cap_m.metrics.horizontalAdvance(text),
                fixed_height=font_cap_m.height,
                offset_y=font_cap_m.voffset,
                fg_color=self.wcfg["font_color_caption"],
                bg_color="#00000000" if transparent else self.wcfg["background_color_caption"],
                alignment=align,
            )
            layout.addWidget(cap_temp, row, column)

    @staticmethod
    def set_grid_layout(
        gap: int = 0,
        gap_hori: int = -1,
        gap_vert: int = -1,
        margin: int = -1,
        align: Qt.Alignment | None = None,
    ) -> QGridLayout:
        """Set grid layout (QGridLayout)"""
        layout = QGridLayout()
        layout.setSpacing(gap)
        if gap_hori >= 0:
            layout.setHorizontalSpacing(gap_hori)
        if gap_vert >= 0:
            layout.setVerticalSpacing(gap_vert)
        if margin >= 0:
            layout.setContentsMargins(margin, margin, margin, margin)
        if align is not None:
            layout.setAlignment(align)
        # Avoid resize issue if layout item hide before widget show
        layout.setSizeConstraint(QLayout.SetFixedSize)
        return layout

    def set_primary_layout(
        self,
        layout: QLayout,
        margin: int = 0,
        align: Qt.Alignment | None = Qt.AlignLeft | Qt.AlignTop,
    ):
        """Set primary layout"""
        if self.race_style:
            layout.setHorizontalSpacing(max(2,layout.horizontalSpacing()))
            layout.setVerticalSpacing(max(2,layout.verticalSpacing()))
        layout.setContentsMargins(margin, margin, margin, margin)
        if align is not None:
            layout.setAlignment(align)
        self.setLayout(layout)

    def set_primary_orient(
        self,
        target: QWidget | QGridLayout,
        column: int = 0,
        row: int = 0,
        option: str = "layout",
        default: str | int = 0,
    ):
        """Set primary layout (QGridLayout) orientation

        Orientation is defined by "layout" option in Widget JSON.

        Args:
            target: QWidget or QGridLayout that adds to primary layout.
            column: column index determines display order.
            row: row index determines side display order.
            option: layout option name in Widget JSON.
            default: default layout orientation, 0 = vertical, 1 = horizontal.
        """
        layout: QGridLayout = self.layout()
        if self.wcfg.get(option, 0) == default:
            column, row = row, column  # Vertical layout
        if isinstance(target, QWidget):
            layout.addWidget(target, row, column)
        else:
            layout.addLayout(target, row, column)


def validate_option(config: dict) -> dict:
    """Post validation for options"""
    # Check column/row index order, correct any overlapping indexes
    column_set = []
    for key in config:
        if key.startswith("display_order"):
            while config[key] in column_set:
                config[key] += 1
            column_set.append(config[key])
    return config


def disable_widget(widget_name: str):
    """Disable widget"""
    from .. import wctrl
    wctrl.toggle(widget_name)
    app_signal.refresh.emit(True)


def reload_widget(widget_name: str):
    """Reload widget"""
    from .. import wctrl
    wctrl.reload(widget_name)
    app_signal.refresh.emit(True)


def config_widget(widget_name: str):
    """Open widget config dialog"""
    from PySide2.QtWidgets import QApplication, QMainWindow

    from .. import cfg, wctrl
    from ..ui.config import UserConfig

    # Find main window instance
    for _widget in QApplication.topLevelWidgets():
        if isinstance(_widget, QMainWindow):
            break
    else:
        return
    _dialog = UserConfig(
        parent=_widget,
        key_name=widget_name,
        preset_name=cfg.filename.setting,
        config_type=wctrl.type_id,
        user_setting=cfg.user.setting,
        default_setting=cfg.default.setting,
        reload_func=lambda name=widget_name: reload_widget(name),
    )
    _dialog.open()
