"""Race lap predictions for the compact timing panel.

These are local estimates, not LMU's unpublished HUD calculation.
"""

from math import ceil, floor, isfinite
from statistics import median


def recent_pace(times, best, fallback, max_seconds):
    """Median recent pace, excluding implausibly fast laps and slow outliers."""
    def valid(value):
        return isfinite(value) and 0 < value < max_seconds
    samples = [value for value in times if valid(value)]
    if valid(best):
        samples = [value for value in samples if value >= best - .01]
    if samples:
        limit = min(samples) * 1.2
        return median(value for value in samples if value <= limit)
    if valid(fallback):
        return fallback
    return best if valid(best) else None


def race_lap_total(completed, progress, remaining, player_pace,
                   leader_progress, leader_pace, is_leader=False,
                   leader_finished=False, player_finished=False,
                   leader_laps_to_limit=None):
    """Predict the player's finishing lap at the leader's first post-timer crossing.

    The player finishes on their first line crossing at or after the leader.
    A known lap cap can shorten the projected time-based finish.
    None means that there is insufficient pace data to predict a total.
    """
    if player_finished:
        return completed
    if leader_finished:
        return completed + 1
    values = (progress, remaining, player_pace, leader_progress, leader_pace)
    if any(value is None or not isfinite(value) for value in values):
        return None
    if player_pace <= 0 or leader_pace <= 0:
        return None
    progress = min(1, max(0, progress))
    leader_progress = min(1, max(0, leader_progress))
    remaining = max(0, remaining)
    # Strictly after the timer: an exact multiple requires one final lap.
    leader_laps = floor(leader_progress + remaining / leader_pace) + 1
    if leader_laps_to_limit is not None:
        leader_laps = min(leader_laps, max(1, leader_laps_to_limit))
    finish_seconds = (leader_laps - leader_progress) * leader_pace
    if is_leader:
        total = completed + leader_laps
    else:
        total = completed + max(1, ceil(progress + finish_seconds / player_pace - 1e-9))
    return max(completed + 1, total)
