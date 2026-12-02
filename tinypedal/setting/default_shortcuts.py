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
Default keyboard shortcuts setting
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Iterable, Mapping

from .default_module import MODULE_FILENAME
from .default_widget import WIDGET_FILENAME

BINDING_GENERAL = MappingProxyType({
    "bind": "",
})
BINDING_PRESET = MappingProxyType({
    "bind": "",
    "preset": "",
})


def generate_shortcut_setting(source: Iterable[str], binding: Mapping, prefix: str = "") -> dict:
    """Generate shortcut setting"""
    if not prefix:
        return {name: binding.copy() for name in source}
    return {f"{prefix}_{name}": binding.copy() for name in source}


SHORTCUTS_WIDGET = generate_shortcut_setting(
    WIDGET_FILENAME,
    BINDING_GENERAL,
    "widget",
)
SHORTCUTS_MODULE = generate_shortcut_setting(
    MODULE_FILENAME,
    BINDING_GENERAL,
)
SHORTCUTS_PRESET = generate_shortcut_setting(
    (f"preset_{idx}" for idx in range(1, 11)),
    BINDING_PRESET,
)
SHORTCUTS_GENERAL = generate_shortcut_setting(
    (
        "overlay_visibility",
        "overlay_lock",
        "overlay_auto_hide",
        "overlay_combined_mode",
        "vr_compatibility",
        "restart_api",
        "select_next_api",
        "select_previous_api",
        "reload_preset",
        "load_next_preset",
        "load_previous_preset",
        "spectate_mode",
        "spectate_next_driver",
        "spectate_previous_driver",
        "pace_notes_playback",
        "cycle_deltabest_source",
        "cycle_checkpoint_reference_lap",
        "restart_application",
        "quit_application",
    ),
    BINDING_GENERAL,
)
