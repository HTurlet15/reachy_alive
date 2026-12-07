"""The moves' trajectory: the move playing at each moment, then its way back to neutral."""

from pathlib import Path

import numpy as np

from reachy_alive.moves.base import Move, ReturningToNeutral, SoundCue


class MoveTrajectory:
    """The move playing at each moment, then its way back to neutral.

    It never moves anything: it holds the move it was told to start, and
    answers its pose at any moment as an offset, written as if looking
    straight ahead, and the sounds due on the last update. When a move ends,
    its way back to neutral starts by itself, from where the move ended.
    Breathing is not a move: while none plays, it holds nothing.
    """

    def __init__(self) -> None:
        """Start with no move."""
        # The move playing, and since when: None while the robot breathes.
        self._move: Move | None = None
        self._started_at = 0.0
        self._cues_left: list[SoundCue] = []
        # Gathered on each update, so each sound is played once.
        self._sounds_due: tuple[Path, ...] = ()

    def start(self, move: Move, now: float) -> None:
        """Play move from now, whatever was playing."""
        self._move = move
        self._started_at = now
        move.draw_variations()
        self._cues_left = list(move.sound_cues)

    def update(self, now: float) -> None:
        """Move on to now: a move that ended gives way to its way back; gather the sounds due."""
        move = self._move
        move_ended = move is not None and now - self._started_at >= move.duration
        if move_ended and isinstance(move, ReturningToNeutral):
            self._move = None
        elif move_ended:
            self.start(self._way_back_from(move), now)
        self._sounds_due = self._take_cues_due(now)

    def is_playing(self, now: float) -> bool:
        """Return whether a move, or its way back to neutral, is still to play."""
        move = self._move
        if move is None:
            return False
        still_playing = now - self._started_at < move.duration
        return still_playing or not isinstance(move, ReturningToNeutral)

    def pose_at(self, now: float) -> tuple[np.ndarray, list[float], float]:
        """Return the pose of the move playing at now: head, antennas, body yaw, straight ahead."""
        return self._move.evaluate(now - self._started_at)

    def sounds_due(self) -> tuple[Path, ...]:
        """Return the sounds that came due on the last update."""
        return self._sounds_due

    def _take_cues_due(self, now: float) -> tuple[Path, ...]:
        """Remove the cues due by now from those left, and return their sounds."""
        elapsed_s = now - self._started_at
        sounds = []
        while self._cues_left and self._cues_left[0].at_s <= elapsed_s:
            sounds.append(self._cues_left.pop(0).path)
        return tuple(sounds)

    @staticmethod
    def _way_back_from(move: Move) -> ReturningToNeutral:
        """Return the way back to neutral from where move ends.

        Both are offsets, written as if looking straight ahead: the way back is
        turned where the head looks like any move, so it starts without a jump.
        """
        return ReturningToNeutral(move.evaluate(move.duration))
