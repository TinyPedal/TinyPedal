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
Wheels module
"""

import logging
from operator import mul

from .. import api, minfo, realtime_state
from .. import calculation as calc
from ..constant import DATA
from ..decorator import generator_init
from ..module_info import WheelsInfo
from ..userfile.heatmap import (
    brake_failure_thickness,
    save_brake_failure_thickness,
    set_predefined_brake_name,
)
from ._base import DataModule

logger = logging.getLogger(__name__)


class Realtime(DataModule):
    """Wheels data"""

    __slots__ = ()

    def update_data(self):
        """Update module data"""
        _event_wait = self._event.wait
        reset = False
        update_interval = self.idle_interval

        gen_wheel_rotation = calc_wheel_rotation(
            output=minfo.wheels,
            wheel_measurement=self.mcfg["enable_wheel_dimension_measurement"],
            max_rot_bias_f=max(self.mcfg["maximum_rotation_difference_front"], 0.00001),
            max_rot_bias_r=max(self.mcfg["maximum_rotation_difference_rear"], 0.00001),
            min_rot_axle=max(self.mcfg["minimum_axle_rotation"], 0.0),
            lock_threshold=min(-self.mcfg["wheel_lock_threshold"], 0.0),
        )
        gen_tyre_wear = calc_tyre_wear(
            output=minfo.wheels,
            min_delta_distance=self.mcfg["minimum_delta_distance"],
            lock_threshold=min(-self.mcfg["wheel_lock_threshold"], 0.0),
        )
        gen_brake_wear = calc_brake_wear(
            output=minfo.wheels,
            min_delta_distance=self.mcfg["minimum_delta_distance"],
            min_failure_time=max(self.mcfg["minimum_brake_failure_detection_time"], 1),
        )
        gen_susp_travel = calc_suspension_travel(
            output=minfo.wheels,
            average_samples=self.mcfg["average_suspension_position_samples"],
            average_margin=max(self.mcfg["average_suspension_position_margin"], 0.1),
            wheel_liftoff=self.mcfg["wheel_lift_off_threshold"],
            enable_offroad=self.mcfg["enable_suspension_measurement_while_offroad"]
        )
        gen_vehicle_weight = calc_vehicle_weight(
            output=minfo.wheels,
            g_accel=max(self.cfg.user.setting["module_force"]["gravitational_acceleration"], 0.1),
            unsprung_weight=max(self.mcfg["estimated_unsprung_weight"], 0),
            minimum_weight_override=max(self.mcfg["minimum_static_weight_override"], 0),
        )
        gen_wheel_angle = calc_wheel_angle(
            output=minfo.wheels,
        )

        while not _event_wait(update_interval):
            if realtime_state.active:
                vehicle_resets = realtime_state.resets

                if not reset:
                    reset = True
                    update_interval = self.active_interval

                # Run calculate
                gen_wheel_rotation.send(vehicle_resets)
                gen_tyre_wear.send(vehicle_resets)
                gen_brake_wear.send(vehicle_resets)
                gen_susp_travel.send(vehicle_resets)
                gen_vehicle_weight.send(vehicle_resets)
                gen_wheel_angle.send(vehicle_resets)

            else:
                if reset:
                    reset = False
                    update_interval = self.idle_interval


@generator_init
def calc_wheel_rotation(
    output: WheelsInfo,
    wheel_measurement: bool,
    max_rot_bias_f: float,
    max_rot_bias_r: float,
    min_rot_axle: float,
    lock_threshold: float,
):
    """Calculate wheel rotation, radius, locking percent, slip ratio"""
    last_reset = None  # reset check

    vehicle_name = ""
    radius_front_ema = 0.0
    radius_rear_ema = 0.0
    slip_ratio = list(DATA.WHEELS_ZERO)
    locking_time = list(DATA.WHEELS_ZERO)

    while True:
        reset = yield None

        # Reset
        if last_reset != reset:
            # Delay reset until driving
            if not realtime_state.active:
                continue
            last_reset = reset

            locking_f = 1.0
            locking_r = 1.0
            last_elapsed_time = 0.0
            last_lap_number = DATA.MAX_LAPS
            if vehicle_name != api.read.vehicle.vehicle_model():
                vehicle_name = api.read.vehicle.vehicle_model()
                radius_front_ema = 0.0
                radius_rear_ema = 0.0
            if not wheel_measurement:
                output.wheelRadiusFront = 0.0
                output.wheelRadiusRear = 0.0
                output.wheelTrackFront = 0.0
                output.wheelTrackRear = 0.0
                output.wheelbase = 0.0

        elapsed_time = api.read.timing.elapsed()
        delta_time = elapsed_time - last_elapsed_time
        last_elapsed_time = elapsed_time

        if delta_time <= 0:
            continue

        wheel_rot = api.read.wheel.rotation()
        speed = api.read.vehicle.speed()
        accel_lateral = api.read.vehicle.acceleration_lateral()
        accel_longitudinal = api.read.vehicle.acceleration_longitudinal()

        # Yaw rate
        yaw_rate = calc.yaw_rate(accel_lateral, speed, 1)

        # Get wheel axle rotation and difference
        rot_axle_f = calc.wheel_axle_rotation(wheel_rot[0], wheel_rot[1])
        rot_axle_r = calc.wheel_axle_rotation(wheel_rot[2], wheel_rot[3])
        rot_bias_f = calc.wheel_rotation_bias(rot_axle_f, wheel_rot[0], wheel_rot[1])
        rot_bias_r = calc.wheel_rotation_bias(rot_axle_r, wheel_rot[2], wheel_rot[3])

        if rot_axle_f < -min_rot_axle:
            locking_f = calc.differential_locking_percent(rot_axle_f, wheel_rot[0])
        if rot_axle_r < -min_rot_axle:
            locking_r = calc.differential_locking_percent(rot_axle_r, wheel_rot[2])

        # Record wheel radius value within max rotation difference
        if speed < 1:
            radius_front_raw = 0.0
            radius_rear_raw = 0.0
        else:
            radius_front_raw = calc.rotation_radius(speed, rot_axle_f)
            radius_rear_raw = calc.rotation_radius(speed, rot_axle_r)
            # Scale ema factor with max accel
            d_factor = 2 / max(abs(40 * accel_lateral), abs(40 * accel_longitudinal), 20)
            # Front average wheel radius
            if rot_axle_f < -min_rot_axle and 0 <= rot_bias_f < max_rot_bias_f:
                radius_front_ema = calc.exp_mov_avg(d_factor, radius_front_ema, radius_front_raw)
            # Rear average wheel radius
            if rot_axle_r < -min_rot_axle and 0 <= rot_bias_r < max_rot_bias_r:
                radius_rear_ema = calc.exp_mov_avg(d_factor, radius_rear_ema, radius_rear_raw)

        # Calculate slip ratio
        slip_ratio[0] = calc.slip_ratio(wheel_rot[0], radius_front_ema, speed)
        slip_ratio[1] = calc.slip_ratio(wheel_rot[1], radius_front_ema, speed)
        slip_ratio[2] = calc.slip_ratio(wheel_rot[2], radius_rear_ema, speed)
        slip_ratio[3] = calc.slip_ratio(wheel_rot[3], radius_rear_ema, speed)

        # Calculate wheel lock duration
        if api.read.inputs.brake_raw() > 0.02:
            lap_number = api.read.lap.completed()
            if last_lap_number != lap_number:
                last_lap_number = lap_number
                locking_time[:] = DATA.WHEELS_ZERO  # reset on new lap
            if 0.2 > delta_time:
                if slip_ratio[0] < lock_threshold:
                    locking_time[0] += delta_time
                if slip_ratio[1] < lock_threshold:
                    locking_time[1] += delta_time
                if slip_ratio[2] < lock_threshold:
                    locking_time[2] += delta_time
                if slip_ratio[3] < lock_threshold:
                    locking_time[3] += delta_time

        # Output wheels data
        output.yawRate = yaw_rate
        output.lockingPercentFront = locking_f
        output.lockingPercentRear = locking_r
        output.slipRatio[:] = slip_ratio
        output.lockingTime[:] = locking_time
        if wheel_measurement:
            output.wheelRadiusFront = radius_front_raw * 1000
            output.wheelRadiusRear = radius_rear_raw * 1000
            output.wheelTrackFront = api.read.wheel.track_front()
            output.wheelTrackRear = api.read.wheel.track_rear()
            output.wheelbase = api.read.wheel.wheelbase()


@generator_init
def calc_tyre_wear(output: WheelsInfo, min_delta_distance: float, lock_threshold: float):
    """Calculate tyre wear & delta wear"""
    last_reset = None  # reset check

    tread_last = list(DATA.WHEELS_ZERO)  # last moment remaining tread
    tread_wear_curr = list(DATA.WHEELS_ZERO)  # current lap tread wear
    tread_wear_valid = list(DATA.WHEELS_ZERO)  # valid last lap tread wear
    tread_wear_locking = list(DATA.WHEELS_ZERO)
    delta_array_raw = [DATA.WHEELS_DELTA_DEFAULT]  # distance, wear diff
    delta_array_last = tuple(delta_array_raw)

    while True:
        reset = yield None

        # Reset
        if last_reset != reset:
            # Delay reset until driving
            if not realtime_state.active:
                continue
            last_reset = reset

            tread_last[:] = DATA.WHEELS_ZERO
            tread_wear_curr[:] = DATA.WHEELS_ZERO
            tread_wear_valid[:] = DATA.WHEELS_ZERO
            tread_wear_locking[:] = DATA.WHEELS_ZERO
            delta_array_raw[:] = (DATA.WHEELS_DELTA_DEFAULT,)
            delta_array_last = (DATA.WHEELS_DELTA_DEFAULT,)
            output.lastLapTreadWear[:] = DATA.WHEELS_ZERO

            delta_recording = False
            is_valid_delta = False
            is_pit_lap = 0  # whether pit in or pit out lap
            last_lap_number = DATA.MAX_LAPS
            pos_last = 0.0  # last checked vehicle position

        tread_curr_set = api.read.tyre.wear()
        if max(tread_curr_set) < 0:
            continue

        lap_number = api.read.lap.completed()
        pos_curr = api.read.lap.distance()
        in_pits = api.read.vehicle.in_pits()
        is_braking = api.read.inputs.brake_raw() > 0.02
        slip_ratio = output.slipRatio
        is_pit_lap |= in_pits

        if last_lap_number != lap_number and 0 < pos_curr < 200:
            last_lap_number = lap_number
            output.lastLapTreadWear[:] = tread_wear_curr
            # Update delta array for non-pit lap
            if not is_pit_lap and len(delta_array_raw) > 1:
                delta_array_last = tuple(delta_array_raw)
                tread_wear_valid[:] = tread_wear_curr
            elif not is_valid_delta:  # save for first/out lap
                tread_wear_valid[:] = tread_wear_curr
            tread_wear_curr[:] = DATA.WHEELS_ZERO
            delta_array_raw[:] = (DATA.WHEELS_DELTA_DEFAULT,)
            delta_recording = True
            is_valid_delta = len(delta_array_last) > 1
            pos_last = pos_curr
            is_pit_lap = 0

        # Update if position value is different & positive
        if delta_recording:
            delta_pos = pos_curr - pos_last
            if delta_pos > 100:  # detect teleporting
                delta_recording = False
                delta_array_raw[:] = (DATA.WHEELS_DELTA_DEFAULT,)
            elif delta_pos >= min_delta_distance:
                delta_array_raw.append((pos_curr, *tread_wear_curr))
                pos_last = pos_curr

        # Find delta data index
        if is_valid_delta:
            index_higher = calc.binary_search_higher_column(
                delta_array_last, pos_curr, 0, len(delta_array_last) - 1)
        else:
            index_higher = 0

        # Calculate wear difference & accumulated wear
        for idx, tread_curr in enumerate(tread_curr_set):
            tread_curr *= 100  # fraction to percent

            # Wear difference
            wear_diff = tread_last[idx] - tread_curr
            tread_last[idx] = tread_curr

            # Wear under locking
            if wear_diff > 0 and is_braking and slip_ratio[idx] < lock_threshold:
                tread_wear_locking[idx] += wear_diff

            # Reset in pit
            if in_pits:
                # Reset on tyre change
                if wear_diff < 0 or wear_diff > 1:
                    tread_wear_locking[idx] = 0.0
                # Ignore wear difference while in pit
                wear_diff = 0.0

            # Current lap wear
            if wear_diff > 0:
                tread_wear_curr[idx] += wear_diff

            # Delta wear
            if index_higher > 0:
                delta_wear = tread_wear_curr[idx] - calc.linear_interp(
                    pos_curr,
                    delta_array_last[index_higher - 1][0],
                    delta_array_last[index_higher - 1][idx + 1],
                    delta_array_last[index_higher][0],
                    delta_array_last[index_higher][idx + 1],
                )
            else:
                delta_wear = 0.0

            # Estimate wear
            if is_valid_delta:
                est_wear = tread_wear_valid[idx] + delta_wear
                est_valid_wear = tread_wear_valid[idx] if is_pit_lap else est_wear
            else:
                est_wear = calc.wear_weighted(
                    tread_wear_curr[idx],
                    tread_wear_valid[idx],
                    api.read.lap.progress(),
                )
                est_valid_wear = est_wear

            # Output
            output.currentTreadDepth[idx] = tread_curr
            output.currentLapTreadWear[idx] = tread_wear_curr[idx]
            output.estimatedTreadWear[idx] = est_wear
            output.estimatedValidTreadWear[idx] = est_valid_wear
            output.lockingTreadWear[idx] = tread_wear_locking[idx]


@generator_init
def calc_brake_wear(output: WheelsInfo, min_delta_distance: float, min_failure_time: float):
    """Calculate brake wear"""
    last_reset = None  # reset check

    brake_last = list(DATA.WHEELS_ZERO)  # last moment remaining brake
    brake_wear_curr = list(DATA.WHEELS_ZERO)  # current lap brake wear
    brake_wear_valid = list(DATA.WHEELS_ZERO)  # valid last lap brake wear
    brake_max_thickness = list(DATA.WHEELS_ZERO)  # brake max thickness at start of stint
    failure_record = list(DATA.WHEELS_ZERO)  # recorded failure thickness
    failure_timer = list(DATA.WHEELS_ZERO)  # recorded failure time

    delta_array_raw = [DATA.WHEELS_DELTA_DEFAULT]  # distance, wear diff
    delta_array_last = tuple(delta_array_raw)

    while True:
        reset = yield None

        # Reset
        if last_reset != reset:
            # Delay reset until driving
            if not realtime_state.active:
                continue
            last_reset = reset

            brake_last[:] = DATA.WHEELS_ZERO
            brake_wear_curr[:] = DATA.WHEELS_ZERO
            brake_wear_valid[:] = DATA.WHEELS_ZERO
            brake_max_thickness[:] = DATA.WHEELS_ZERO
            failure_record[:] = DATA.WHEELS_ZERO
            failure_timer[:] = DATA.WHEELS_ZERO
            delta_array_raw[:] = (DATA.WHEELS_DELTA_DEFAULT,)
            delta_array_last = (DATA.WHEELS_DELTA_DEFAULT,)

            class_name = api.read.vehicle.class_name()
            vehicle_name = api.read.vehicle.vehicle_model()
            compound_front, compound_rear = api.read.brake.compound_name()
            brake_name_front = set_predefined_brake_name(class_name, vehicle_name, compound_front, True)
            brake_name_rear = set_predefined_brake_name(class_name, vehicle_name, compound_rear, False)

            output.lastLapBrakeWear[:] = DATA.WHEELS_ZERO
            output.failureBrakeThickness[:] = brake_failure_thickness(brake_name_front, brake_name_rear)

            delta_recording = False
            is_valid_delta = False
            is_pit_lap = 0  # whether pit in or pit out lap
            last_lap_number = DATA.MAX_LAPS
            pos_last = 0.0  # last checked vehicle position
            last_elapsed_time = 0.0

        brake_curr_set = api.read.brake.wear()
        if max(brake_curr_set) < 0:
            continue

        elapsed_time = api.read.timing.elapsed()
        delta_time = elapsed_time - last_elapsed_time
        last_elapsed_time = elapsed_time
        if delta_time > 1:
            delta_time = 0
        if delta_time <= 0:
            continue

        brake_input = api.read.inputs.brake()
        wheel_rot = api.read.wheel.rotation()
        lap_number = api.read.lap.completed()
        pos_curr = api.read.lap.distance()
        in_pits = api.read.vehicle.in_pits()
        is_pit_lap |= in_pits

        if last_lap_number != lap_number and 0 < pos_curr < 200:
            last_lap_number = lap_number
            output.lastLapBrakeWear[:] = brake_wear_curr
            # Update delta array for non-pit lap
            if not is_pit_lap and len(delta_array_raw) > 1:
                delta_array_last = tuple(delta_array_raw)
                brake_wear_valid[:] = brake_wear_curr
            elif not is_valid_delta:  # save for first/out lap
                brake_wear_valid[:] = brake_wear_curr
            brake_wear_curr[:] = DATA.WHEELS_ZERO
            delta_array_raw[:] = (DATA.WHEELS_DELTA_DEFAULT,)
            delta_recording = True
            is_valid_delta = len(delta_array_last) > 1
            pos_last = pos_curr
            is_pit_lap = 0

        # Update if position value is different & positive
        if delta_recording:
            delta_pos = pos_curr - pos_last
            if delta_pos > 100:  # detect teleporting
                delta_recording = False
                delta_array_raw[:] = (DATA.WHEELS_DELTA_DEFAULT,)
            elif delta_pos >= min_delta_distance:
                delta_array_raw.append((pos_curr, *brake_wear_curr))
                pos_last = pos_curr

        # Find delta data index
        if is_valid_delta:
            index_higher = calc.binary_search_higher_column(
                delta_array_last, pos_curr, 0, len(delta_array_last) - 1)
        else:
            index_higher = 0

        # Calculate wear difference & accumulated wear
        for idx, brake_curr in enumerate(brake_curr_set):
            # Calibrate max thickness
            if brake_max_thickness[idx] < brake_curr:
                brake_max_thickness[idx] = brake_curr
                output.maxBrakeThickness[idx] = brake_curr

            # Log brake failure
            if failure_record[idx] != brake_curr > 0:
                failure_record[idx] = brake_curr
                failure_timer[idx] = 0.0
            elif (
                brake_input > 0.2  # min 20% brake input
                and not realtime_state.spectating
                and failure_record[idx] < brake_max_thickness[idx]
                and failure_timer[idx] < min_failure_time
                and abs(wheel_rot[idx]) > 4  # min 4 rotation per second
            ):
                failure_timer[idx] += delta_time
                if failure_timer[idx] >= min_failure_time:
                    logger.info(
                        "%s brake failed at %s(mm)",
                        ("Front left", "Front right", "Rear left", "Rear right")[idx],
                        failure_record[idx],
                    )
                    save_brake_failure_thickness(
                        brake_name=brake_name_front if idx < 2 else brake_name_rear,
                        failure=round(failure_record[idx], 2),
                    )
                    output.failureBrakeThickness[:] = brake_failure_thickness(brake_name_front, brake_name_rear)

            # Ignore wear difference while in pit
            if in_pits:
                wear_diff = 0.0
            else:
                wear_diff = brake_last[idx] - brake_curr
            brake_last[idx] = brake_curr
            if wear_diff > 0:
                brake_wear_curr[idx] += wear_diff

            # Delta wear
            if index_higher > 0:
                delta_wear = brake_wear_curr[idx] - calc.linear_interp(
                    pos_curr,
                    delta_array_last[index_higher - 1][0],
                    delta_array_last[index_higher - 1][idx + 1],
                    delta_array_last[index_higher][0],
                    delta_array_last[index_higher][idx + 1],
                )
            else:
                delta_wear = 0.0

            # Estimate wear
            if is_valid_delta:
                est_wear = brake_wear_valid[idx] + delta_wear
                est_valid_wear = brake_wear_valid[idx] if is_pit_lap else est_wear
            else:
                est_wear = max(brake_wear_curr[idx], brake_wear_valid[idx])
                est_valid_wear = est_wear

            # Output
            output.currentBrakeThickness[idx] = brake_curr
            output.currentlapBrakeWear[idx] = brake_wear_curr[idx]
            output.estimatedBrakeWear[idx] = est_wear
            output.estimatedValidBrakeWear[idx] = est_valid_wear
            output.isBrakeFailed[idx] = failure_timer[idx] >= min_failure_time


@generator_init
def calc_suspension_travel(output: WheelsInfo, average_samples: int, average_margin: float, wheel_liftoff: float, enable_offroad: bool):
    """Calculate suspension travel"""
    last_reset = None  # reset check
    last_offroad_time = 0.0
    update_static_position = True

    min_susp_pos_raw = [DATA.FLOAT_INF] * 4
    max_susp_pos_raw = [-DATA.FLOAT_INF] * 4
    min_wheel_pos_raw = [DATA.FLOAT_INF] * 4
    max_wheel_pos_raw = [-DATA.FLOAT_INF] * 4

    min_susp_pos_filtered = [DATA.FLOAT_INF] * 4
    max_susp_pos_filtered = [-DATA.FLOAT_INF] * 4
    min_susp_pos_ema = list(DATA.WHEELS_ZERO)
    max_susp_pos_ema = list(DATA.WHEELS_ZERO)
    calc_ema_susp_pos = calc.ema_filter(average_samples, 3)

    while True:
        reset = yield None

        # Reset
        if last_reset != reset:
            # Delay reset until driving
            if not realtime_state.active:
                continue
            last_reset = reset

            update_static_position = True
            min_susp_pos_raw[:] = (DATA.FLOAT_INF, DATA.FLOAT_INF, DATA.FLOAT_INF, DATA.FLOAT_INF)
            max_susp_pos_raw[:] = (-DATA.FLOAT_INF, -DATA.FLOAT_INF, -DATA.FLOAT_INF, -DATA.FLOAT_INF)
            min_wheel_pos_raw[:] = (DATA.FLOAT_INF, DATA.FLOAT_INF, DATA.FLOAT_INF, DATA.FLOAT_INF)
            max_wheel_pos_raw[:] = (-DATA.FLOAT_INF, -DATA.FLOAT_INF, -DATA.FLOAT_INF, -DATA.FLOAT_INF)

            min_susp_pos_filtered[:] = (DATA.FLOAT_INF, DATA.FLOAT_INF, DATA.FLOAT_INF, DATA.FLOAT_INF)
            max_susp_pos_filtered[:] = (-DATA.FLOAT_INF, -DATA.FLOAT_INF, -DATA.FLOAT_INF, -DATA.FLOAT_INF)
            min_susp_pos_ema[:] = DATA.WHEELS_ZERO
            max_susp_pos_ema[:] = DATA.WHEELS_ZERO

        susp_pos_set = api.read.wheel.suspension_deflection()
        tyre_deflection_set = api.read.tyre.vertical_deflection()
        output.currentSuspensionPosition[:] = susp_pos_set

        # One-time check
        if update_static_position:
            if api.read.vehicle.speed() > 0.1:
                if api.read.inputs.throttle_raw() > 0.01:
                    update_static_position = False
            # Record static position while stationary
            elif min(api.read.wheel.suspension_force()) >= 0:  # lift check
                output.staticSuspensionPosition[:] = susp_pos_set

        elapsed_time = api.read.timing.elapsed()

        # Offroad check
        if not enable_offroad and api.read.wheel.offroad():
            last_offroad_time = elapsed_time
        if last_offroad_time > elapsed_time:
            last_offroad_time = elapsed_time

        # Skip for incident in last 3 seconds
        if (api.read.vehicle.speed() < 1
            or elapsed_time - last_offroad_time < 3
            or elapsed_time - api.read.vehicle.impact_time() < 3):
            continue

        wheel_pos_set = api.read.wheel.position_vertical()

        # Calculate live position
        for idx in range(4):
            # Skip if wheel leaves ground (0 tyre deflection)
            if tyre_deflection_set[idx] < wheel_liftoff:
                continue

            susp_pos = susp_pos_set[idx]
            wheel_pos = wheel_pos_set[idx]

            # Min position raw
            if min_susp_pos_raw[idx] > susp_pos and min_wheel_pos_raw[idx] > wheel_pos:
                min_susp_pos_raw[idx] = susp_pos
                min_wheel_pos_raw[idx] = wheel_pos

            # Max position raw
            if max_susp_pos_raw[idx] < susp_pos and max_wheel_pos_raw[idx] < wheel_pos:
                max_susp_pos_raw[idx] = susp_pos
                max_wheel_pos_raw[idx] = wheel_pos

            # Motion ratio
            max_susp_travel = max_susp_pos_raw[idx] - min_susp_pos_raw[idx]
            max_wheel_travel = max_wheel_pos_raw[idx] - min_wheel_pos_raw[idx]
            if max_wheel_travel != 0:
                motion_ratio = abs(max_susp_travel / max_wheel_travel)
            else:
                motion_ratio = 0.0

            # Min position (under extension)
            if min_susp_pos_ema[idx] == 0:
                min_susp_pos_ema[idx] = susp_pos

            min_susp_pos_ema[idx] = max(
                calc_ema_susp_pos(min_susp_pos_ema[idx], susp_pos),
                min_susp_pos_ema[idx] - average_margin,
            )
            if min_susp_pos_filtered[idx] > min_susp_pos_ema[idx]:
                min_susp_pos_filtered[idx] = min_susp_pos_ema[idx]

            # Max position (under compression)
            if max_susp_pos_ema[idx] == 0:
                max_susp_pos_ema[idx] = susp_pos

            max_susp_pos_ema[idx] = min(
                calc_ema_susp_pos(max_susp_pos_ema[idx], susp_pos),
                max_susp_pos_ema[idx] + average_margin,
            )

            if max_susp_pos_filtered[idx] < max_susp_pos_ema[idx]:
                max_susp_pos_filtered[idx] = max_susp_pos_ema[idx]

            # Output position data
            output.minSuspensionPosition[idx] = min_susp_pos_filtered[idx]
            output.maxSuspensionPosition[idx] = max_susp_pos_filtered[idx]
            output.motionRatio[idx] = motion_ratio


@generator_init
def calc_vehicle_weight(output: WheelsInfo, g_accel: float, unsprung_weight: float, minimum_weight_override: float):
    """Calculate vehicle weight"""
    last_reset = None  # reset check
    update_static_weight = False

    vehicle_name = ""
    static_load_tyre = DATA.WHEELS_ZERO
    static_load_susp = DATA.WHEELS_ZERO
    static_load_fuel = 0.0
    load_tyre_available = False

    while True:
        reset = yield None

        # Reset
        if last_reset != reset:
            # Delay reset until driving
            if not realtime_state.active:
                continue
            last_reset = reset

            update_static_weight = minimum_weight_override <= 0
            if vehicle_name != api.read.vehicle.vehicle_model():
                vehicle_name = api.read.vehicle.vehicle_model()
                static_load_tyre = DATA.WHEELS_ZERO
                static_load_susp = DATA.WHEELS_ZERO
                static_load_fuel = 0.0
                load_tyre_available = False

        load_tyre = api.read.tyre.load()
        load_susp = api.read.wheel.suspension_force()
        load_fuel = minfo.fuel.weight

        # Estimated weight
        if update_static_weight:
            if api.read.vehicle.speed() > 0.01:
                if api.read.inputs.throttle_raw() > 0.01:
                    update_static_weight = False
            else:
                if min(load_susp) >= 0:  # lift check
                    static_load_tyre = load_tyre
                    static_load_susp = load_susp
                    static_load_fuel = load_fuel
                    load_tyre_available = any(static_load_tyre)

        # Minimum static weight without fuel
        if minimum_weight_override > 0:
            min_static_weight = minimum_weight_override
        else:
            if load_tyre_available:
                init_total_weight = sum(static_load_tyre) / g_accel
            else:  # recalibrate suspension load with motion ratio
                init_total_weight = sum(map(mul, static_load_susp, output.motionRatio)) / g_accel
                if init_total_weight > 0:
                    init_total_weight += unsprung_weight
            min_static_weight = max(init_total_weight - static_load_fuel, 0.0)

        # Total static weight with fuel
        if min_static_weight > 0:
            total_static_weight = min_static_weight + load_fuel
        else:
            total_static_weight = 0.0

        # Total dynamic weight with fuel
        if minimum_weight_override > 0:  # not available for override
            total_dynamic_weight = 0.0
        elif any(load_tyre):
            total_dynamic_weight = sum(load_tyre) / g_accel
            if total_dynamic_weight < 0:
                total_dynamic_weight = 0.0
        elif any(load_susp):
            total_dynamic_weight = sum(map(mul, load_susp, output.motionRatio)) / g_accel
            if total_dynamic_weight > 0:
                total_dynamic_weight += unsprung_weight
            else:
                total_dynamic_weight = 0.0
        else:
            total_dynamic_weight = 0.0

        # Weight distribution
        load_fl, load_fr, load_rl, load_rr = load_tyre
        total_load = load_fl + load_fr + load_rl + load_rr
        if total_load <= 0:  # use suspension load if tyre load data not avaiable
            load_fl, load_fr, load_rl, load_rr = load_susp
            total_load = load_fl + load_fr + load_rl + load_rr

        front_ratio = calc.part_to_whole_ratio((load_fl + load_fr), total_load)
        left_ratio = calc.part_to_whole_ratio((load_fl + load_rl), total_load)
        cross_ratio = calc.part_to_whole_ratio((load_fr + load_rl), total_load)

        # Output
        output.minimumStaticWeight = min_static_weight
        output.totalStaticWeight = total_static_weight
        output.totalDynamicWeight = total_dynamic_weight
        output.frontWeightRatio = front_ratio
        output.leftWeightRatio = left_ratio
        output.crossWeightRatio = cross_ratio


@generator_init
def calc_wheel_angle(output: WheelsInfo):
    """Calculate wheel(tyre) angle"""
    last_reset = None  # reset check

    raw_slip_angle = list(DATA.WHEELS_ZERO)
    raw_toe_angle = list(DATA.WHEELS_ZERO)
    raw_camber_angle = list(DATA.WHEELS_ZERO)
    # Peak slip angle under max lateral G
    max_accel_lateral = 0.0
    ema_accel_lateral = 0.0
    ema_peak_slip_angle = list(DATA.WHEELS_ZERO)

    while True:
        reset = yield None

        # Reset
        if last_reset != reset:
            # Delay reset until driving
            if not realtime_state.active:
                continue
            last_reset = reset

            max_accel_lateral = 0.0
            ema_accel_lateral = 0.0
            ema_peak_slip_angle[:] = DATA.WHEELS_ZERO

        # Slip angle
        if 1 < api.read.vehicle.speed():
            raw_slip_angle[:] = map(calc.degrees, api.read.tyre.slip_angle())
        else:
            raw_slip_angle[:] = DATA.WHEELS_ZERO

        average_slip_angle_front = (raw_slip_angle[0] + raw_slip_angle[1]) / 2
        average_slip_angle_rear = (raw_slip_angle[2] + raw_slip_angle[3]) / 2

        slip_angle_difference = abs(average_slip_angle_front) - abs(average_slip_angle_rear)

        # Peak slip angle under max lateral G
        max_accel_lateral -= 0.001  # decay slowly to recalibrate over time
        ema_accel_lateral += 0.05 * (
            api.read.vehicle.acceleration_lateral() - ema_accel_lateral
        )

        if (  # ignore impact
            max_accel_lateral < ema_accel_lateral
            and api.read.timing.elapsed() - api.read.vehicle.impact_time() > 2
        ):
            max_accel_lateral = ema_accel_lateral
            for idx in range(4):
                ema_peak_slip_angle[idx] += 0.1 * (
                    abs(raw_slip_angle[idx]) - ema_peak_slip_angle[idx]
                )

        # Toe angle
        raw_toe_angle[:] = map(calc.degrees, api.read.wheel.toe())

        average_toe_angle_front = (raw_toe_angle[0] + raw_toe_angle[1]) / 2
        average_toe_angle_rear = (raw_toe_angle[2] + raw_toe_angle[3]) / 2

        toe_angle_difference_front = raw_toe_angle[0] - raw_toe_angle[1]
        toe_angle_difference_rear = raw_toe_angle[2] - raw_toe_angle[3]

        # Camber angle
        raw_camber_angle[:] = map(calc.degrees, api.read.wheel.camber())

        camber_angle_difference_front = raw_camber_angle[0] - raw_camber_angle[1]
        camber_angle_difference_rear = raw_camber_angle[2] - raw_camber_angle[3]

        # Output
        output.slipAngle[:] = raw_slip_angle
        output.toeAngle[:] = raw_toe_angle
        output.camberAngle[:] = raw_camber_angle
        output.averageFrontSlipAngle = average_slip_angle_front
        output.averageRearSlipAngle = average_slip_angle_rear
        output.peakSlipAngle[:] = ema_peak_slip_angle
        output.slipAngleDifference = slip_angle_difference
        output.averageFrontToeAngle = average_toe_angle_front
        output.averageRearToeAngle = average_toe_angle_rear
        output.frontToeAngleDifference = toe_angle_difference_front
        output.rearToeAngleDifference = toe_angle_difference_rear
        output.frontCamberAngleDifference = camber_angle_difference_front
        output.rearCamberAngleDifference = camber_angle_difference_rear
