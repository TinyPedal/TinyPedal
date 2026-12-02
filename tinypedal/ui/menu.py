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
Menu
"""

import os

from PySide2.QtGui import QDesktopServices
from PySide2.QtWidgets import QMenu, QMessageBox

from .. import api, app_signal, cfg, mctrl, octrl, updater
from ..constant import API, APP, CONFIG, PLATFORM
from ..formatter import format_option_name
from ..userfile import track_notes
from .about import About
from .brake_editor import BrakeEditor
from .config import FontConfig, UserConfig
from .driver_stats_viewer import DriverStatsViewer
from .fuel_calculator import FuelCalculator
from .heatmap_editor import HeatmapEditor
from .log_info import LogInfo
from .track_corner_editor import TrackCornerEditor
from .track_info_editor import TrackInfoEditor
from .track_map_viewer import TrackMapViewer
from .track_notes_editor import TrackNotesEditor
from .tyre_compound_editor import TyreCompoundEditor
from .tyre_strategy_planner import TyreStrategyPlanner
from .vehicle_brand_editor import VehicleBrandEditor
from .vehicle_class_editor import VehicleClassEditor


# Define menu command
def menu_reload_preset():
    """Command - full reload"""
    app_signal.reload.emit(True)


def menu_reload_only():
    """Command - fast reload"""
    app_signal.reload.emit(False)


def menu_refresh_only():
    """Command - refresh GUI"""
    app_signal.refresh.emit(True)


def menu_restart_api():
    """Command - restart api"""
    api.restart()
    app_signal.refresh.emit(True)


class OverlayMenu(QMenu):
    """Overlay menu, shared between main & tray menu"""

    def __init__(self, title, parent, is_tray: bool = False):
        super().__init__(title, parent)
        self._parent = parent

        if is_tray:
            loaded_preset_font = self.font()
            loaded_preset_font.setBold(True)
            self.loaded_preset = self.addAction("")
            self.loaded_preset.setFont(loaded_preset_font)
            self.loaded_preset.triggered.connect(self.open_preset_tab)
            self.aboutToShow.connect(self.refresh_preset_name)
            self.addSeparator()

            app_config = self.addAction("Config")
            app_config.triggered.connect(parent.show_app)
            self.addSeparator()

        # Lock overlay
        self.overlay_lock = self.addAction("Lock Overlay")
        self.overlay_lock.setCheckable(True)
        self.overlay_lock.triggered.connect(self.is_locked)

        # Auto hide
        self.overlay_hide = self.addAction("Auto Hide")
        self.overlay_hide.setCheckable(True)
        self.overlay_hide.triggered.connect(self.is_hidden)

        # Grid move
        self.overlay_grid = self.addAction("Grid Move")
        self.overlay_grid.setCheckable(True)
        self.overlay_grid.triggered.connect(self.has_grid)

        # VR Compatbiility
        self.overlay_vr = self.addAction("VR Compatibility")
        self.overlay_vr.setCheckable(True)
        self.overlay_vr.triggered.connect(self.vr_compatibility)

        # Combined mode
        self.overlay_mode = self.addAction("Combined Mode")
        self.overlay_mode.setCheckable(True)
        self.overlay_mode.triggered.connect(self.combined_mode)

        # Reload preset (check for opened config dialog)
        reload_preset = self.addAction("Reload")
        reload_preset.triggered.connect(parent.reload_preset)
        self.addSeparator()

        # Reset submenu
        menu_reset_data = ResetDataMenu("Reset Data", parent)
        self.addMenu(menu_reset_data)
        self.addSeparator()

        # Quit
        app_quit = self.addAction("Quit")
        app_quit.triggered.connect(parent.quit_app)

        # Refresh menu
        self.aboutToShow.connect(self.refresh_menu)

    def refresh_menu(self):
        """Refresh menu"""
        self.overlay_lock.setChecked(cfg.overlay["fixed_position"])
        self.overlay_hide.setChecked(cfg.overlay["auto_hide"])
        self.overlay_grid.setChecked(cfg.overlay["enable_grid_move"])
        self.overlay_vr.setChecked(cfg.overlay["vr_compatibility"])
        self.overlay_mode.setChecked(cfg.overlay["combined_mode"])

    def refresh_preset_name(self):
        """Refresh preset name"""
        loaded_preset = cfg.filename.setting[:-5]
        if len(loaded_preset) > 16:
            loaded_preset = f"{loaded_preset[:16]}..."
        self.loaded_preset.setText(loaded_preset)

    def open_preset_tab(self):
        """Open preset tab"""
        self._parent.centralWidget().select_preset_tab()
        self._parent.show_app()

    @staticmethod
    def is_locked():
        """Check lock state"""
        octrl.toggle.lock()

    @staticmethod
    def is_hidden():
        """Check hide state"""
        octrl.toggle.hide()

    @staticmethod
    def has_grid():
        """Check grid move state"""
        octrl.toggle.grid()

    @staticmethod
    def vr_compatibility():
        """Check VR compatibility state"""
        octrl.toggle.vr()

    def combined_mode(self):
        """Check combined mode state"""
        combined_mode = cfg.overlay["combined_mode"]
        if combined_mode:
            state = "Disable"
            desc = "Each <b>Widget</b> will be displayed in separate window."
        else:
            state = "Enable"
            desc = "All <b>Widgets</b> will be combined and drawn in one single maximized window."
        msg_text = f"{state} <b>Overlay Combined Mode</b>?<br><br>{desc}"
        toggle_msg = QMessageBox.question(
            self._parent, "Overlay Combined Mode", msg_text,
            buttons=QMessageBox.Yes | QMessageBox.No,
            defaultButton=QMessageBox.No,
        )
        if toggle_msg != QMessageBox.Yes:
            return
        cfg.overlay["combined_mode"] = not combined_mode
        cfg.save()
        app_signal.reload.emit(True)


class ResetDataMenu(QMenu):
    """Reset user data menu"""

    def __init__(self, title, parent):
        super().__init__(title, parent)
        self._parent = parent

        reset_deltabest = self.addAction("Delta Best")
        reset_deltabest.triggered.connect(self.reset_deltabest)

        reset_energydelta = self.addAction("Energy Delta")
        reset_energydelta.triggered.connect(self.reset_energydelta)

        reset_fueldelta = self.addAction("Fuel Delta")
        reset_fueldelta.triggered.connect(self.reset_fueldelta)

        reset_consumption = self.addAction("Consumption History")
        reset_consumption.triggered.connect(self.reset_consumption)

        reset_sectorbest = self.addAction("Sector Best")
        reset_sectorbest.triggered.connect(self.reset_sectorbest)

        reset_trackmap = self.addAction("Track Map")
        reset_trackmap.triggered.connect(self.reset_trackmap)

    def reset_deltabest(self):
        """Reset deltabest data"""
        if self.__confirmation(
            data_type="delta best",
            extension="csv",
            filepath=cfg.path.delta_best,
            filename=api.read.session.combo_name(),
        ):
            mctrl.reload("module_delta")

    def reset_energydelta(self):
        """Reset energy delta data"""
        if self.__confirmation(
            data_type="energy delta",
            extension="energy",
            filepath=cfg.path.energy_delta,
            filename=api.read.session.combo_name(),
        ):
            mctrl.reload("module_fuel")

    def reset_fueldelta(self):
        """Reset fuel delta data"""
        if self.__confirmation(
            data_type="fuel delta",
            extension="fuel",
            filepath=cfg.path.fuel_delta,
            filename=api.read.session.combo_name(),
        ):
            mctrl.reload("module_fuel")

    def reset_consumption(self):
        """Reset consumption history data"""
        if self.__confirmation(
            data_type="consumption history",
            extension="consumption",
            filepath=cfg.path.fuel_delta,
            filename=api.read.session.combo_name(),
        ):
            mctrl.reload("module_stint")

    def reset_sectorbest(self):
        """Reset sector best data"""
        if self.__confirmation(
            data_type="sector best",
            extension="sector",
            filepath=cfg.path.sector_best,
            filename=api.read.session.combo_name(),
        ):
            mctrl.reload("module_sectors")

    def reset_trackmap(self):
        """Reset trackmap data"""
        if self.__confirmation(
            data_type="track map",
            extension="svg",
            filepath=cfg.path.track_map,
            filename=api.read.session.track_name(),
        ):
            mctrl.reload("module_mapping")

    def __confirmation(self, data_type: str, extension: str, filepath: str, filename: str) -> bool:
        """Message confirmation, returns true if file deleted"""
        # Check if file exist
        filename_full = f"{filepath}{filename}.{extension}"
        if not os.path.exists(filename_full):
            QMessageBox.warning(
                self._parent,
                "Error",
                f"No {data_type} data found.<br><br>You can only reset data from active session.",
            )
            return False
        # Confirm reset
        msg_text = (
            f"Reset <b>{data_type}</b> data for<br>"
            f"<b>{filename}</b> ?<br><br>"
            "This cannot be undone!"
        )
        delete_msg = QMessageBox.question(
            self._parent, f"Reset {data_type.title()}", msg_text,
            buttons=QMessageBox.Yes | QMessageBox.No,
            defaultButton=QMessageBox.No,
        )
        if delete_msg != QMessageBox.Yes:
            return False
        # Delete file
        os.remove(filename_full)
        QMessageBox.information(
            self._parent,
            f"Reset {data_type.title()}",
            f"{data_type.capitalize()} data has been reset for<br><b>{filename}</b>",
        )
        return True


class ConfigMenu(QMenu):
    """Config menu"""

    def __init__(self, title, parent):
        super().__init__(title, parent)
        self._parent = parent

        config_app = self.addAction("Application")
        config_app.triggered.connect(self.open_config_application)

        config_compat = self.addAction("Compatibility")
        config_compat.triggered.connect(self.open_config_compatibility)

        config_notify = self.addAction("Notification")
        config_notify.triggered.connect(self.open_config_notification)
        self.addSeparator()

        config_units = self.addAction("Units")
        config_units.triggered.connect(self.open_config_units)

        config_font = self.addAction("Global Font Override")
        config_font.triggered.connect(self.open_config_font)
        self.addSeparator()

        config_userpath = self.addAction("User Path")
        config_userpath.triggered.connect(self.open_config_userpath)

        open_folder = self.addMenu("Open Folder")
        for path_name in cfg.path.__slots__:
            _folder = open_folder.addAction(format_option_name(path_name))
            _folder.triggered.connect(lambda checked=True, p=path_name: self.open_folder(checked, p))

    def open_folder(self, checked: bool, path_name: str):
        """Open folder in file manager"""
        filepath = getattr(cfg.path, path_name)
        error = False
        if PLATFORM.WINDOWS:
            try:
                filepath = filepath.replace("/", "\\")
                os.startfile(filepath)
            except (FileNotFoundError, RuntimeError):
                error = True
        else:  # Linux
            try:
                import subprocess
                subprocess.run(["xdg-open", filepath], check=False)
            except (FileNotFoundError, subprocess.SubprocessError):
                error = True
        if error:
            QMessageBox.warning(
                self._parent,
                "Error",
                f"Cannot open folder:<br><b>{filepath}</b>",
            )

    def open_config_application(self):
        """Config global application"""
        _dialog = UserConfig(
            parent=self._parent,
            key_name="application",
            preset_name=cfg.filename.config,
            config_type=CONFIG.TYPE_CONFIG,
            user_setting=cfg.user.config,
            default_setting=cfg.default.config,
            reload_func=menu_reload_preset,
        )
        _dialog.open()

    def open_config_compatibility(self):
        """Config global compatibility"""
        _dialog = UserConfig(
            parent=self._parent,
            key_name="compatibility",
            preset_name=cfg.filename.config,
            config_type=CONFIG.TYPE_CONFIG,
            user_setting=cfg.user.config,
            default_setting=cfg.default.config,
            reload_func=menu_reload_preset,
        )
        _dialog.open()

    def open_config_userpath(self):
        """Config global user path"""
        _dialog = UserConfig(
            parent=self._parent,
            key_name="user_path",
            preset_name=cfg.filename.config,
            config_type=CONFIG.TYPE_CONFIG,
            user_setting=cfg.user.config,
            default_setting=cfg.default.config,
            reload_func=menu_reload_preset,
            option_width=22,
            fixed_column=False,
        )
        _dialog.open()

    def open_config_notification(self):
        """Config GUI notification"""
        _dialog = UserConfig(
            parent=self._parent,
            key_name="notification",
            preset_name=cfg.filename.config,
            config_type=CONFIG.TYPE_CONFIG,
            user_setting=cfg.user.config,
            default_setting=cfg.default.config,
            reload_func=menu_refresh_only,
        )
        _dialog.open()

    def open_config_units(self):
        """Config display units"""
        _dialog = UserConfig(
            parent=self._parent,
            key_name="units",
            preset_name=cfg.filename.setting,
            config_type=CONFIG.TYPE_SETTING,
            user_setting=cfg.user.setting,
            default_setting=cfg.default.setting,
            reload_func=menu_reload_only,
        )
        _dialog.open()

    def open_config_font(self):
        """Config global font"""
        _dialog = FontConfig(
            parent=self._parent,
            user_setting=cfg.user.setting,
            reload_func=menu_reload_only,
        )
        _dialog.open()


class APIMenu(QMenu):
    """API menu"""

    def __init__(self, title, parent):
        super().__init__(title, parent)
        self._parent = parent
        self.reset_menu()
        self.aboutToShow.connect(self.refresh_menu)

    def reset_menu(self):
        """Reset menu"""
        self.clear()

        self.actions_api = self.__api_selector()
        self.addSeparator()

        self.api_selection = self.addAction("Remember API Selection from Preset")
        self.api_selection.setCheckable(True)
        self.api_selection.triggered.connect(self.toggle_api_selection)

        self.legacy_api = self.addAction("Enable Legacy API Selection")
        self.legacy_api.setCheckable(True)
        self.legacy_api.triggered.connect(self.toggle_legacy_api)

        self.carsetup_backup = self.addAction("Enable Auto Backup Car Setup")
        self.carsetup_backup.setCheckable(True)
        self.carsetup_backup.triggered.connect(self.toggle_carsetup_backup)

        config_api = self.addAction("Options")
        config_api.triggered.connect(self.open_config_api)
        self.addSeparator()

        restart_api = self.addAction("Restart API")
        restart_api.triggered.connect(menu_restart_api)

    def refresh_menu(self):
        """Refresh menu"""
        selected_api_name = cfg.selected_api
        for action in self.actions_api.actions():
            if selected_api_name == action.text():
                action.setChecked(True)
                break
        self.api_selection.setChecked(cfg.telemetry["enable_api_selection_from_preset"])
        self.carsetup_backup.setChecked(cfg.telemetry["enable_auto_backup_car_setup"])
        self.legacy_api.setChecked(cfg.telemetry["enable_legacy_api_selection"])

    def toggle_api_selection(self):
        """Toggle API selection mode"""
        enabled = cfg.telemetry["enable_api_selection_from_preset"]
        cfg.telemetry["enable_api_selection_from_preset"] = not enabled
        cfg.save(config_type=CONFIG.TYPE_CONFIG)
        menu_reload_only()

    def toggle_carsetup_backup(self):
        """Toggle auto car setup backup"""
        enabled = cfg.telemetry["enable_auto_backup_car_setup"]
        cfg.telemetry["enable_auto_backup_car_setup"] = not enabled
        cfg.save(config_type=CONFIG.TYPE_CONFIG)
        menu_refresh_only()

    def toggle_legacy_api(self):
        """Toggle legacy API selection"""
        enabled = cfg.telemetry["enable_legacy_api_selection"]
        cfg.telemetry["enable_legacy_api_selection"] = not enabled
        cfg.save(config_type=CONFIG.TYPE_CONFIG)
        menu_restart_api()
        self.reset_menu()

    def open_config_api(self):
        """Config API"""
        _dialog = UserConfig(
            parent=self._parent,
            key_name=API.MAP_CONFIG[api.name],
            preset_name=cfg.filename.setting,
            config_type=CONFIG.TYPE_SETTING,
            user_setting=cfg.user.setting,
            default_setting=cfg.default.setting,
            reload_func=menu_restart_api,
        )
        _dialog.open()

    def __api_selector(self):
        """Generate API selector"""
        if os.getenv("PYSIDE_OVERRIDE") == "6":
            from PySide6.QtGui import QActionGroup
        else:
            from PySide2.QtWidgets import QActionGroup

        actions_api = QActionGroup(self)

        for api_name in api.available:
            option = self.addAction(api_name)
            option.setCheckable(True)
            option.triggered.connect(lambda checked=True, name=api_name: self.__toggle_option(checked, name))
            actions_api.addAction(option)
        return actions_api

    def __toggle_option(self, checked: bool, api_name: str):
        """Toggle option"""
        if cfg.selected_api != api_name:
            cfg.selected_api = api_name
            if cfg.telemetry["enable_api_selection_from_preset"]:
                save_type = CONFIG.TYPE_SETTING
            else:
                save_type = CONFIG.TYPE_CONFIG
            cfg.save(config_type=save_type)
            menu_reload_only()


class ToolsMenu(QMenu):
    """Tools menu"""

    def __init__(self, title, parent):
        super().__init__(title, parent)
        self._parent = parent

        utility_fuelcalc = self.addAction("Fuel Calculator")
        utility_fuelcalc.triggered.connect(self.open_utility_fuelcalc)

        utility_tyreplanner = self.addAction("Tyre Strategy Planner")
        utility_tyreplanner.triggered.connect(self.open_utility_tyreplanner)

        utility_driverstats = self.addAction("Driver Stats Viewer")
        utility_driverstats.triggered.connect(self.open_utility_driverstats)

        utility_mapviewer = self.addAction("Track Map Viewer")
        utility_mapviewer.triggered.connect(self.open_utility_mapviewer)
        self.addSeparator()

        editor_heatmap = self.addAction("Heatmap Editor")
        editor_heatmap.triggered.connect(self.open_editor_heatmap)

        editor_brakes = self.addAction("Brake Editor")
        editor_brakes.triggered.connect(self.open_editor_brakes)

        editor_compounds = self.addAction("Tyre Compound Editor")
        editor_compounds.triggered.connect(self.open_editor_compounds)

        editor_brands = self.addAction("Vehicle Brand Editor")
        editor_brands.triggered.connect(self.open_editor_brands)

        editor_classes = self.addAction("Vehicle Class Editor")
        editor_classes.triggered.connect(self.open_editor_classes)
        self.addSeparator()

        editor_trackinfo = self.addAction("Track Info Editor")
        editor_trackinfo.triggered.connect(self.open_editor_trackinfo)

        editor_checkpoints = self.addAction("Checkpoint Editor")
        editor_checkpoints.triggered.connect(self.open_editor_checkpoints)

        editor_trackcorner = self.addAction("Track Corner Editor")
        editor_trackcorner.triggered.connect(self.open_editor_trackcorner)

        editor_tracknotes = self.addAction("Track Notes Editor")
        editor_tracknotes.triggered.connect(self.open_editor_tracknotes)

    def open_utility_fuelcalc(self):
        """Fuel calculator"""
        _dialog = FuelCalculator(self._parent)
        _dialog.show()

    def open_utility_tyreplanner(self):
        """Tyre strategy planner"""
        _dialog = TyreStrategyPlanner(self._parent)
        _dialog.show()

    def open_utility_driverstats(self):
        """Track driver stats viewer"""
        _dialog = DriverStatsViewer(self._parent)
        _dialog.show()

    def open_utility_mapviewer(self):
        """Track map viewer"""
        _dialog = TrackMapViewer(self._parent)
        _dialog.show()

    def open_editor_heatmap(self):
        """Edit heatmap preset"""
        _dialog = HeatmapEditor(self._parent)
        _dialog.show()

    def open_editor_brakes(self):
        """Edit brakes preset"""
        _dialog = BrakeEditor(self._parent)
        _dialog.show()

    def open_editor_compounds(self):
        """Edit compounds preset"""
        _dialog = TyreCompoundEditor(self._parent)
        _dialog.show()

    def open_editor_brands(self):
        """Edit brands preset"""
        _dialog = VehicleBrandEditor(self._parent)
        _dialog.show()

    def open_editor_classes(self):
        """Edit classes preset"""
        _dialog = VehicleClassEditor(self._parent)
        _dialog.show()

    def open_editor_trackinfo(self):
        """Edit track info"""
        _dialog = TrackInfoEditor(self._parent)
        _dialog.show()

    def open_editor_trackcorner(self):
        """Edit track corner"""
        _dialog = TrackCornerEditor(self._parent)
        _dialog.show()

    def open_editor_tracknotes(self):
        """Edit track notes"""
        _dialog = TrackNotesEditor(
            self._parent,
            title="Track Notes Editor",
        )
        _dialog.show()

    def open_editor_checkpoints(self):
        """Edit checkpoints"""
        _dialog = TrackNotesEditor(
            self._parent,
            title="Checkpoint Editor",
            notes_type=track_notes.NOTESTYPE_CHECKPOINT,
        )
        _dialog.show()


class WindowMenu(QMenu):
    """Window menu"""

    def __init__(self, title, parent):
        super().__init__(title, parent)
        self.show_at_startup = self.addAction("Show at Startup")
        self.show_at_startup.setCheckable(True)
        self.show_at_startup.triggered.connect(self.is_show_at_startup)

        self.minimize_to_tray = self.addAction("Minimize to Tray")
        self.minimize_to_tray.setCheckable(True)
        self.minimize_to_tray.triggered.connect(self.is_minimize_to_tray)

        self.remember_position = self.addAction("Remember Position")
        self.remember_position.setCheckable(True)
        self.remember_position.triggered.connect(self.is_remember_position)

        self.remember_size = self.addAction("Remember Size")
        self.remember_size.setCheckable(True)
        self.remember_size.triggered.connect(self.is_remember_size)
        self.addSeparator()

        restart_app = self.addAction("Restart TinyPedal")
        restart_app.triggered.connect(parent.restart_app)

        self.aboutToShow.connect(self.refresh_menu)

    def refresh_menu(self):
        """Refresh menu"""
        self.show_at_startup.setChecked(cfg.application["show_at_startup"])
        self.minimize_to_tray.setChecked(cfg.application["minimize_to_tray"])
        self.remember_position.setChecked(cfg.application["remember_position"])
        self.remember_size.setChecked(cfg.application["remember_size"])

    def is_show_at_startup(self):
        """Toggle config window startup state"""
        self.__toggle_option("show_at_startup")

    def is_minimize_to_tray(self):
        """Toggle minimize to tray state"""
        self.__toggle_option("minimize_to_tray")

    def is_remember_position(self):
        """Toggle config window remember position state"""
        self.__toggle_option("remember_position")

    def is_remember_size(self):
        """Toggle config window remember size state"""
        self.__toggle_option("remember_size")

    @staticmethod
    def __toggle_option(option_name: str):
        """Toggle option"""
        cfg.application[option_name] = not cfg.application[option_name]
        cfg.save(config_type=CONFIG.TYPE_CONFIG)


class HelpMenu(QMenu):
    """Help menu"""

    def __init__(self, title, parent):
        super().__init__(title, parent)
        self._parent = parent

        app_guide = self.addAction("User Guide")
        app_guide.triggered.connect(self.open_user_guide)

        app_faq = self.addAction("Frequently Asked Questions")
        app_faq.triggered.connect(self.open_faq)

        app_log = self.addAction("Show Log")
        app_log.triggered.connect(self.show_log)
        self.addSeparator()

        app_update = self.addAction("Check for Updates")
        app_update.triggered.connect(self.show_update)
        self.addSeparator()

        app_about = self.addAction("About")
        app_about.triggered.connect(self.show_about)

    def show_about(self):
        """Show about"""
        _dialog = About(self._parent)
        _dialog.show()

    def show_log(self):
        """Show log"""
        _dialog = LogInfo(self._parent)
        _dialog.show()

    def show_update(self):
        """Show update"""
        updater.check(True)

    def open_user_guide(self):
        """Open user guide link"""
        QDesktopServices.openUrl(APP.URL_USER_GUIDE)

    def open_faq(self):
        """Open FAQ link"""
        QDesktopServices.openUrl(APP.URL_FAQ)
