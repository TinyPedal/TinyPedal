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
Hotkey command function
"""

from __future__ import annotations

import logging
import os
from functools import partial

from .. import api, app_signal, cfg, mctrl, overlay_signal, realtime_state, wctrl
from ..constant import CONFIG, FILE
from ..decorator import constantclass
from ..regex_pattern import CFG_CHECKPOINT_REFERENCE_LAP, CFG_DELTABEST_SOURCE, CHOICE_COMMON
from ..setting.default_module import MODULE_FILENAME
from ..setting.default_shortcuts import SHORTCUTS_PRESET
from ..setting.default_widget import WIDGET_FILENAME

logger = logging.getLogger(__name__)


def hotkey_module_toggle(module_name: str):
    """Command - module toggle"""
    mctrl.toggle(module_name)
    app_signal.refresh.emit(True)


def hotkey_widget_toggle(widget_name: str):
    """Command - widget toggle"""
    wctrl.toggle(widget_name)
    app_signal.refresh.emit(True)


def hotkey_overlay_visibility():
    """Command - overlay visibility"""
    realtime_state.hidden = not realtime_state.hidden
    overlay_signal.hidden.emit(realtime_state.hidden)


def hotkey_overlay_lock():
    """Command - overlay lock"""
    cfg.overlay["fixed_position"] = not cfg.overlay["fixed_position"]
    cfg.save()
    overlay_signal.locked.emit(cfg.overlay["fixed_position"])


def hotkey_overlay_auto_hide():
    """Command - overlay auto hide"""
    cfg.overlay["auto_hide"] = not cfg.overlay["auto_hide"]
    cfg.save()


def hotkey_overlay_combined_mode():
    """Command - overlay combined mode"""
    cfg.overlay["combined_mode"] = not cfg.overlay["combined_mode"]
    cfg.save()
    app_signal.reload.emit(True)


def hotkey_vr_compatibility():
    """Command - vr compatibility"""
    cfg.overlay["vr_compatibility"] = not cfg.overlay["vr_compatibility"]
    cfg.save()
    overlay_signal.iconify.emit(cfg.overlay["vr_compatibility"])


def hotkey_restart_api():
    """Command - restart api"""
    api.restart()
    app_signal.refresh.emit(True)


def hotkey_select_next_api():
    """Command - select next api"""
    api_name = api.name
    api_list = api.available
    next_index = 0
    if api_name in api_list:
        next_index = api_list.index(api_name) + 1
        if next_index >= len(api_list):
            next_index = 0
    cfg.selected_api = api_list[next_index]
    if cfg.telemetry["enable_api_selection_from_preset"]:
        save_type = CONFIG.TYPE_SETTING
    else:
        save_type = CONFIG.TYPE_CONFIG
    cfg.save(config_type=save_type)
    api.restart()
    app_signal.refresh.emit(True)


def hotkey_select_previous_api():
    """Command - select previous api"""
    api_name = api.name
    api_list = api.available
    next_index = 0
    if api_name in api_list:
        next_index = api_list.index(api_name) - 1
        if next_index < 0:
            next_index = max(len(api_list) - 1, 0)
    cfg.selected_api = api_list[next_index]
    if cfg.telemetry["enable_api_selection_from_preset"]:
        save_type = CONFIG.TYPE_SETTING
    else:
        save_type = CONFIG.TYPE_CONFIG
    cfg.save(config_type=save_type)
    api.restart()
    app_signal.refresh.emit(True)


def hotkey_load_preset(preset_key: str):
    """Command - load preset"""
    preset_name = cfg.user.shortcuts[preset_key]["preset"]
    if not preset_name:
        logger.error("USERDATA: preset not found, abort loading")
        return
    filename = f"{preset_name}{FILE.EXT_JSON}"
    if os.path.exists(f"{cfg.path.settings}{filename}"):
        cfg.set_next_to_load(filename)
        app_signal.reload.emit(True)
    else:
        logger.error("USERDATA: %s file not found, abort loading", filename)
        cfg.user.shortcuts[preset_key]["preset"] = ""
        cfg.save(config_type=CONFIG.TYPE_SHORTCUTS)
        app_signal.refresh.emit(True)


def hotkey_reload_preset():
    """Command - reload preset"""
    app_signal.reload.emit(True)


def hotkey_load_next_preset():
    """Command - load next preset (in ascending order)"""
    preset_list = cfg.preset_files(by_date=False, reverse=False)
    loaded_preset = cfg.filename.setting[:-5]
    next_index = 0
    if loaded_preset in preset_list:
        next_index = preset_list.index(loaded_preset) + 1
        if next_index >= len(preset_list):
            next_index = 0
    cfg.set_next_to_load(f"{preset_list[next_index]}{FILE.EXT_JSON}")
    app_signal.reload.emit(True)


def hotkey_load_previous_preset():
    """Command - load previous preset (in ascending order)"""
    preset_list = cfg.preset_files(by_date=False, reverse=False)
    loaded_preset = cfg.filename.setting[:-5]
    next_index = 0
    if loaded_preset in preset_list:
        next_index = preset_list.index(loaded_preset) - 1
        if next_index < 0:
            next_index = max(len(preset_list) - 1, 0)
    cfg.set_next_to_load(f"{preset_list[next_index]}{FILE.EXT_JSON}")
    app_signal.reload.emit(True)


def hotkey_spectate_mode():
    """Command - spectate mode"""
    override = cfg.api["enable_player_index_override"]
    cfg.api["enable_player_index_override"] = not override
    cfg.save()
    app_signal.refresh.emit(True)


def hotkey_spectate_next_driver():
    """Command - spectate next driver (overall position)"""
    if not cfg.api["enable_player_index_override"]:
        return
    place = api.read.vehicle.place() + 1
    total_vehicles = api.read.vehicle.total_vehicles()
    if place > total_vehicles:
        place = 0
    for player_index in range(total_vehicles):
        if api.read.vehicle.place(player_index) == place:
            cfg.api["player_index"] = player_index
            api.setup()
            cfg.save()
            return


def hotkey_spectate_previous_driver():
    """Command - spectate previous driver (overall position)"""
    if not cfg.api["enable_player_index_override"]:
        return
    place = api.read.vehicle.place() - 1
    total_vehicles = api.read.vehicle.total_vehicles()
    if place < 1:
        place = total_vehicles
    for player_index in range(total_vehicles):
        if api.read.vehicle.place(player_index) == place:
            cfg.api["player_index"] = player_index
            api.setup()
            cfg.save()
            return


def hotkey_pace_notes_playback():
    """Command - pace notes playback"""
    enable = cfg.user.setting["pace_notes_playback"]["enable"]
    cfg.user.setting["pace_notes_playback"]["enable"] = not enable
    cfg.save()
    app_signal.refresh.emit(True)


def hotkey_restart_application():
    """Command - restart application"""
    app_signal.restart.emit(True)


def hotkey_quit_application():
    """Command - quit application"""
    app_signal.quitapp.emit(True)


def hotkey_cycle_deltabest_source():
    """Command - cycle deltabest source"""
    deltabest_options = cfg.user.setting["deltabest"]
    current_source = deltabest_options["deltabest_source"]
    available_sources = CHOICE_COMMON[CFG_DELTABEST_SOURCE]
    next_source = available_sources[0]
    break_next = False
    for name_source in available_sources:
        if name_source == current_source:
            break_next = True
            continue
        if break_next:
            next_source = name_source
            break
    deltabest_options["deltabest_source"] = next_source
    wctrl.reload("deltabest")
    cfg.save()


def hotkey_cycle_checkpoint_reference_lap():
    """Command - cycle checkpoint reference lap"""
    checkpoint_options = cfg.user.setting["checkpoint"]
    available_sources = CHOICE_COMMON[CFG_CHECKPOINT_REFERENCE_LAP]
    current_source = checkpoint_options["checkpoint_reference_lap"]
    if current_source in available_sources:
        next_index = (available_sources.index(current_source) + 1) % len(available_sources)
    else:
        next_index = 0
    checkpoint_options["checkpoint_reference_lap"] = available_sources[next_index]
    wctrl.reload("checkpoint")
    cfg.save()


@constantclass
class COMMANDS:
    """Command list constants - 0 hotkey name, 1 hotkey function"""

    GENERAL = (
        ("overlay_visibility", hotkey_overlay_visibility),
        ("overlay_lock", hotkey_overlay_lock),
        ("overlay_auto_hide", hotkey_overlay_auto_hide),
        ("overlay_combined_mode", hotkey_overlay_combined_mode),
        ("vr_compatibility", hotkey_vr_compatibility),
        ("restart_api", hotkey_restart_api),
        ("select_next_api", hotkey_select_next_api),
        ("select_previous_api", hotkey_select_previous_api),
        ("reload_preset", hotkey_reload_preset),
        ("load_next_preset", hotkey_load_next_preset),
        ("load_previous_preset", hotkey_load_previous_preset),
        ("spectate_mode", hotkey_spectate_mode),
        ("spectate_next_driver", hotkey_spectate_next_driver),
        ("spectate_previous_driver", hotkey_spectate_previous_driver),
        ("pace_notes_playback", hotkey_pace_notes_playback),
        ("cycle_deltabest_source", hotkey_cycle_deltabest_source),
        ("cycle_checkpoint_reference_lap", hotkey_cycle_checkpoint_reference_lap),
        ("restart_application", hotkey_restart_application),
        ("quit_application", hotkey_quit_application),
    )
    PRESET = tuple(
        (preset_key, partial(hotkey_load_preset, preset_key))
        for preset_key in SHORTCUTS_PRESET
    )
    MODULE = tuple(
        (hotkey_name, partial(hotkey_module_toggle, hotkey_name))
        for hotkey_name in MODULE_FILENAME
    )
    WIDGET = tuple(
        (f"widget_{hotkey_name}", partial(hotkey_widget_toggle, hotkey_name))
        for hotkey_name in WIDGET_FILENAME
    )
