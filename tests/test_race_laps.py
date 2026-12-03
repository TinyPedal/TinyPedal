"""Run with python -m unittest discover -s tests -p test_race_laps.py."""

import ast
from math import isfinite
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

from tinypedal.process.race_laps import race_lap_total, recent_pace


def read_session_remaining(scoring):
    """Exercise the real reader method without starting telemetry threads."""
    path = Path(__file__).parents[1] / 'tinypedal/adapter/lmu_reader.py'
    tree = ast.parse(path.read_text(encoding='utf-8'))
    session = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'Session')
    method = next(node for node in session.body if isinstance(node, ast.FunctionDef) and node.name == 'remaining')
    scope = dict(isfinite=isfinite, rmnan=lambda value: value if isfinite(value) else 0)
    exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), 'exec'), scope)
    return scope['remaining'](NS(shmm=NS(lmuScorInfo=scoring)))


class SessionCountdownTests(unittest.TestCase):
    def test_captured_formation_snapshot(self):
        # Captured from LMU at Fuji: the old reader returned zero here.
        scoring = NS(mEndET=-2147483648., mCurrentET=170.4, mSessionTimeRemaining=900.)
        self.assertEqual(read_session_remaining(scoring), 900.)

    def test_running_countdown_and_finished_zero(self):
        for remaining in (778.8, 0.):
            self.assertEqual(read_session_remaining(NS(
                mEndET=900., mCurrentET=121.2, mSessionTimeRemaining=remaining)), remaining)

    def test_invalid_countdown_falls_back_to_end_time(self):
        for remaining in (-1., float('nan'), float('inf')):
            self.assertAlmostEqual(read_session_remaining(NS(
                mEndET=900., mCurrentET=121.2, mSessionTimeRemaining=remaining)), 778.8)

    def test_negative_fallback_clamps_to_zero(self):
        self.assertEqual(read_session_remaining(NS(
            mEndET=900., mCurrentET=901., mSessionTimeRemaining=-1.)), 0.)


class RaceLapTests(unittest.TestCase):
    def test_leader_final_lap_and_exact_timer_boundary(self):
        self.assertEqual(race_lap_total(3, .5, 60, 120, .5, 120, True), 5)
        self.assertEqual(race_lap_total(3, .5, 59, 120, .5, 120, True), 4)
        self.assertEqual(race_lap_total(3, .5, 0, 120, .5, 120, True), 4)

    def test_multiclass_finishes_after_overall_leader(self):
        # Leader reaches the flag in 180s; slower player crosses in 100, then 300s.
        self.assertEqual(race_lap_total(3, .5, 100, 200, .5, 120), 5)
        # A player crossing at exactly the leader's finish needs no extra lap.
        self.assertEqual(race_lap_total(3, .5, 100, 120, .5, 120), 5)

    def test_lap_cap_can_end_combined_race_before_timer(self):
        self.assertEqual(race_lap_total(3, .5, 900, 120, .5, 120,
                                       True, leader_laps_to_limit=2), 5)

    def test_finish_states_do_not_require_pace(self):
        self.assertEqual(race_lap_total(8, .7, 0, None, .2, None,
                                       leader_finished=True), 9)
        self.assertEqual(race_lap_total(9, 0, 0, None, 0, None,
                                       player_finished=True), 9)

    def test_missing_and_invalid_pace(self):
        for pace in (None, 0, -1, float('nan'), float('inf')):
            self.assertIsNone(race_lap_total(0, 0, 600, pace, 0, 120))

    def test_median_rejects_bad_samples_and_pit_outlier(self):
        self.assertEqual(recent_pace([0, 119, 120, 121, 190], 120, 125, 99999), 120.5)
        self.assertEqual(recent_pace([], 120, 125, 99999), 125)
        self.assertEqual(recent_pace([], 120, 0, 99999), 120)
        self.assertIsNone(recent_pace([0, float('nan')], 0, 99999, 99999))


class TimingLapLabelTests(unittest.TestCase):
    def setUp(self):
        # Load the real panel class without importing the GUI's global widget registry.
        path = Path(__file__).parents[1] / 'tinypedal/widget/_race_panels.py'
        tree = ast.parse(path.read_text(encoding='utf-8'))
        node = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'Timing')
        self.read = NS(
            timing=NS(reference_laptime=lambda *args: 99999),
            lap=NS(completed=lambda *args: 3, maximum=lambda: 12, progress=lambda *args: .5),
            vehicle=NS(finish_state=lambda: 0, total_vehicles=lambda: 1),
            session=NS(in_race=lambda: True, finish_type=lambda: 1, remaining=lambda: 60))
        history = NS(data=[120] * 5, average=120)
        leader = NS(lapTimeHistory=history, bestLapTime=120, isFinished=False)
        info = NS(vehicles=NS(leaderIndex=0, playerIndex=0, leaderData=leader, playerData=leader),
                  delta=NS(lapTimePace=120))
        self.scope = dict(Panel=object, api=NS(read=self.read), minfo=info,
                          isfinite=isfinite,
                          valid_time=lambda value: 0 < value < 99999,
                          DATA=NS(MAX_SECONDS=99999), recent_pace=recent_pace,
                          race_lap_total=race_lap_total,
                          calc=NS(sec2sessiontime=lambda value: '01:00'))
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), self.scope)
        self.panel = self.scope['Timing']()

    def test_fixed_lap_race(self):
        self.assertEqual(self.panel.lap_count(), 'LAP 4 / 12')

    def test_timed_race_marks_estimate(self):
        self.read.session.finish_type = lambda: 0
        self.read.lap.maximum = lambda: 2147483647
        self.assertEqual(self.panel.lap_count(), 'LAP 4 / ~5')

    def test_unknown_pace_shows_clock(self):
        self.read.session.finish_type = lambda: 0
        self.scope['minfo'].vehicles.leaderIndex = -1
        self.assertEqual(self.panel.lap_count(), 'LAP 4   01:00 LEFT')

    def empty_race_history(self):
        self.read.session.finish_type = lambda: 0
        self.read.lap.completed = lambda *args: 0
        self.read.lap.progress = lambda *args: 0
        self.read.session.remaining = lambda: 600
        info = self.scope['minfo']
        info.delta.lapTimePace = 0
        info.vehicles.leaderData.lapTimeHistory.data = [0] * 5
        info.vehicles.leaderData.lapTimeHistory.average = 0
        info.vehicles.leaderData.bestLapTime = 99999

    def test_grid_uses_game_reference_before_first_recorded_lap(self):
        self.empty_race_history()
        self.read.timing.reference_laptime = lambda *args: 120
        self.assertEqual(self.panel.lap_count(), 'LAP 1 / ~6')

    def test_native_hud_value_takes_precedence_over_our_prediction(self):
        self.empty_race_history()
        self.read.session.remaining = lambda: 0
        self.read.timing.native_race_laps = lambda: 9.60940933227539
        self.assertEqual(self.panel.lap_count(), 'LAP 1 / ~9.6')

    def test_expired_native_value_falls_back(self):
        self.empty_race_history()
        self.read.timing.native_race_laps = lambda: None
        self.read.timing.reference_laptime = lambda *args: 120
        self.assertEqual(self.panel.lap_count(), 'LAP 1 / ~6')

    def test_captured_formation_countdown_reaches_panel(self):
        self.empty_race_history()
        self.read.timing.reference_laptime = lambda *args: 102.75688171386719
        self.read.session.remaining = lambda: read_session_remaining(NS(
            mEndET=-2147483648., mCurrentET=170.4, mSessionTimeRemaining=900.))
        self.assertEqual(self.panel.lap_count(), 'LAP 1 / ~9')

    def test_no_game_reference_keeps_clock(self):
        self.empty_race_history()
        for reference in (0, -1, 99999, float('nan'), float('inf')):
            self.read.timing.reference_laptime = lambda *args: reference
            self.assertEqual(self.panel.lap_count(), 'LAP 1   01:00 LEFT')

    def test_recorded_pace_takes_precedence_over_game_estimate(self):
        self.read.session.finish_type = lambda: 0
        self.read.timing.reference_laptime = lambda *args: self.fail('Unnecessary reference lookup')
        self.assertEqual(self.panel.lap_count(), 'LAP 4 / ~5')

    def test_multiclass_grid_uses_separate_player_and_leader_references(self):
        self.empty_race_history()
        self.read.vehicle.total_vehicles = lambda: 2
        self.scope['minfo'].vehicles.playerIndex = 1
        self.read.timing.reference_laptime = lambda index=None: 120 if index == 0 else 200
        self.assertEqual(self.panel.lap_count(), 'LAP 1 / ~4')

    def test_practice_shows_only_current_lap(self):
        self.read.session.in_race = lambda: False
        self.assertEqual(self.panel.lap_count(), 'LAP 4')

    def test_finished_lap_does_not_increment(self):
        self.read.session.finish_type = lambda: 0
        self.read.vehicle.finish_state = lambda: 1
        self.assertEqual(self.panel.lap_count(), 'LAP 3 / 3')


if __name__ == '__main__':
    unittest.main()
