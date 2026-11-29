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
Setting validator
"""

from __future__ import annotations

import re
from typing import Any, Mapping

from .. import regex_pattern as rxp
from .. import version
from ..constant import DATA
from ..hotkey.common import validate_hotkey
from ..validator import is_clock_format, is_hex_color
from ..version_check import parse_version_string
from .preupdate import preupdate_global_setting, preupdate_user_setting


def _get_preset_version(dict_user: dict, version_current: str) -> tuple[int, int, int]:
    """Get stored preset version, and update to current running version"""
    # Check preset version
    preset_info = dict_user.get("preset")
    if not isinstance(preset_info, dict):
        dict_user["preset"] = {}  # create preset info section if missing
        preset_info = dict_user["preset"]
    preset_version = parse_version_string(preset_info.get("version", "0.0.0"))
    # Update preset version
    dict_user["preset"]["version"] = version_current
    return preset_version


def _validate_style(dict_user: dict[str, dict], dict_def: Mapping[str, dict], info_def: Mapping[str, Any]) -> bool:
    """Validate style dict entries"""
    save_change = False
    for name, data in dict_user.items():
        # Reset invalid data set
        if not isinstance(data, dict):
            if name in dict_def:
                dict_user[name] = dict_def[name].copy()
            else:
                dict_user[name] = info_def.copy()
            save_change = True
            continue
        # Reset invalid value or add missing
        for key, default_value in info_def.items():
            if key not in data or not isinstance(data[key], type(default_value)):
                if name in dict_def:
                    data[key] = dict_def[name][key]
                else:
                    data[key] = default_value
                save_change = True
    return save_change


class StyleValidator:
    """Style validator"""

    @staticmethod
    def classes(dict_user: dict[str, dict]) -> bool:
        """Classes style validator"""
        from .default_classes import CLASSES_DEFAULT, CLASSINFO_DEFAULT

        return _validate_style(dict_user, CLASSES_DEFAULT, CLASSINFO_DEFAULT)

    @staticmethod
    def brakes(dict_user: dict[str, dict]) -> bool:
        """Brakes style validator"""
        from .default_brakes import BRAKEINFO_DEFAULT, BRAKES_DEFAULT

        return _validate_style(dict_user, BRAKES_DEFAULT, BRAKEINFO_DEFAULT)

    @staticmethod
    def compounds(dict_user: dict[str, dict]) -> bool:
        """Compounds style validator"""
        from .default_compounds import COMPOUNDINFO_DEFAULT, COMPOUNDS_DEFAULT

        return _validate_style(dict_user, COMPOUNDS_DEFAULT, COMPOUNDINFO_DEFAULT)

    @staticmethod
    def heatmap(dict_user: dict[str, dict]) -> bool:
        """Heatmap style validator"""
        from .default_heatmap import HEATMAP_DEFAULT

        save_change = PresetValidator.add_missing_key(dict_user, HEATMAP_DEFAULT)
        # Sort styles
        if save_change:
            # Place default keys in front
            key_list_def = list(HEATMAP_DEFAULT)
            # Append user keys at end
            for key in dict_user:
                if key not in HEATMAP_DEFAULT:
                    key_list_def.append(key)
            for d_key in key_list_def:
                dict_user[d_key] = dict_user.pop(d_key)
        return save_change

    @staticmethod
    def tracks(dict_user: dict[str, dict]) -> bool:
        """Tracks style validator"""
        from .default_tracks import TRACKINFO_DEFAULT, TRACKS_DEFAULT

        return _validate_style(dict_user, TRACKS_DEFAULT, TRACKINFO_DEFAULT)

    @staticmethod
    def filelock(dict_user: dict[str, dict]) -> bool:
        """File lock validator"""
        from .default_filelock import FILELOCK_DEFAULT, FILELOCKINFO_DEFAULT

        return _validate_style(dict_user, FILELOCK_DEFAULT, FILELOCKINFO_DEFAULT)


class ValueValidator:
    """Value validator"""

    @staticmethod
    def boolean(key: str, dict_user: dict) -> bool:
        """Value - Boolean"""
        if not re.search(rxp.CFG_BOOL, key):
            return False
        if not isinstance(dict_user[key], bool):
            dict_user[key] = bool(dict_user[key])
        return True

    @staticmethod
    def choice_units(key: str, dict_user: dict) -> bool:
        """Value - units choice list"""
        for ref_key, choice_list in rxp.CHOICE_UNITS.items():
            if re.search(ref_key, key):
                if dict_user[key] not in choice_list:
                    dict_user.pop(key)
                return True
        return False

    @staticmethod
    def choice_common(key: str, dict_user: dict) -> bool:
        """Value - common choice list"""
        for ref_key, choice_list in rxp.CHOICE_COMMON.items():
            if re.search(ref_key, key):
                if dict_user[key] not in choice_list:
                    dict_user.pop(key)
                return True
        return False

    @staticmethod
    def color(key: str, dict_user: dict) -> bool:
        """Value - Color string"""
        if not re.search(rxp.CFG_COLOR, key):
            return False
        if not is_hex_color(dict_user[key]):
            dict_user.pop(key)
        return True

    @staticmethod
    def clock_format(key: str, dict_user: dict) -> bool:
        """Value - clock format string"""
        if not re.search(rxp.CFG_CLOCK_FORMAT, key):
            return False
        if not is_clock_format(dict_user[key]):
            dict_user.pop(key)
        return True

    @staticmethod
    def string(key: str, dict_user: dict) -> bool:
        """Value - string"""
        for strings in (
            rxp.CFG_FONT_NAME,
            rxp.CFG_HEATMAP,
            rxp.CFG_USER_PATH,
            rxp.CFG_USER_IMAGE,
            rxp.CFG_STRING,
        ):
            if re.search(strings, key):
                break
        else:
            return False
        if not isinstance(dict_user[key], str):
            dict_user.pop(key)
        return True

    @staticmethod
    def integer(key: str, dict_user: dict) -> bool:
        """Value - integer"""
        if not re.search(rxp.CFG_INTEGER, key):
            return False
        if not isinstance(dict_user[key], int) or isinstance(dict_user[key], bool):
            dict_user.pop(key)
        return True

    @staticmethod
    def numeric(key: str, dict_user: dict) -> bool:
        """Value - numeric"""
        if not isinstance(dict_user[key], (float, int)) or isinstance(dict_user[key], bool):
            dict_user.pop(key)
        return True


class PresetValidator:
    """Preset validator"""

    # Set validator methods in order
    _value_validators = tuple(
        getattr(ValueValidator, key)
        for key, value in vars(ValueValidator).items()
        if isinstance(value, staticmethod)
    )

    @classmethod
    def remove_invalid_key(cls, dict_user: dict, dict_def: dict) -> None:
        """Remove invalid key & value from user dictionary"""
        key_list_user = tuple(dict_user)  # create user key list

        for key in key_list_user:  # loop through user key list
            # Remove invalid key
            if key not in dict_def:  # check in default list
                dict_user.pop(key)
                continue
            # Skip sub_level dict
            if isinstance(dict_user[key], dict):
                continue
            # Validate values
            for _validator in cls._value_validators:
                if _validator(key, dict_user):
                    break

    @staticmethod
    def add_missing_key(dict_user: dict, dict_def: dict) -> bool:
        """Add missing default key to user list"""
        is_modified = False
        key_list_user = tuple(dict_user)  # create user key list

        for key in dict_def:  # loop through default keys
            if key not in key_list_user:  # check each default key in user list
                data_def = dict_def[key]
                # Add missing item to user
                if isinstance(data_def, dict):
                    dict_user[key] = data_def.copy()  # copy sub-dict
                else:
                    dict_user[key] = data_def
                is_modified = True

        return is_modified

    @staticmethod
    def sort_key_order(dict_user: dict, dict_def: dict) -> None:
        """Sort user key order according to default key list"""
        for d_key in dict_def:  # loop through default keys
            dict_user[d_key] = dict_user.pop(d_key)  # append user key at the end

    @classmethod
    def validate_key_pair(cls, dict_user: dict, dict_def: dict) -> None:
        """Create key-only check list, then validate key"""
        cls.remove_invalid_key(dict_user, dict_def)
        cls.add_missing_key(dict_user, dict_def)
        cls.sort_key_order(dict_user, dict_def)

    @classmethod
    def global_preset(cls, dict_user: dict, dict_def: dict) -> dict:
        """Validate global preset"""
        # Pre update global preset, run before validation
        preset_version = _get_preset_version(dict_user, version.__version__)
        build_version = parse_version_string(version.__version__)
        if preset_version == DATA.VERSION_NA or preset_version < build_version:
            preupdate_global_setting(preset_version, dict_user)
        # Validate preset
        return cls._validate(dict_user, dict_def)

    @classmethod
    def user_preset(cls, dict_user: dict, dict_def: dict) -> dict:
        """Validate user preset"""
        # Preserve the overlay layout revision when loading an older preset.
        meta = dict_user.get("preset")
        if isinstance(meta, dict) and "race_timing_revision" in meta:
            meta.setdefault("prettify_revision", meta.pop("race_timing_revision"))
        # Pre update user preset, run before validation
        preset_version = _get_preset_version(dict_user, version.__version__)
        build_version = parse_version_string(version.__version__)
        if preset_version == DATA.VERSION_NA or preset_version < build_version:
            preupdate_user_setting(preset_version, dict_user)
        # Validate preset
        return cls._validate(dict_user, dict_def)

    @classmethod
    def shortcuts_preset(cls, dict_user: dict, dict_def: dict) -> dict:
        """Validate global keyboard shortcuts preset"""
        dict_user = cls._validate(dict_user, dict_def)
        for options in dict_user.values():
            options["bind"] = validate_hotkey(options["bind"])
        return dict_user

    @classmethod
    def _validate(cls, dict_user: dict, dict_def: dict) -> dict:
        """Validate setting"""
        # Check top-level key
        cls.validate_key_pair(dict_user, dict_def)
        # Check sub-level key
        for item in dict_user:
            cls.validate_key_pair(dict_user[item], dict_def[item])
        return dict_user
