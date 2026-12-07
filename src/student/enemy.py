"""Initial enemy data."""
from src.api import EnemyDefinition, Position


class Enemy:
    """Read-only identity, position, and nonnegative encounter penalty."""

    def __init__(self, enemy_id: str, position: Position, encounter_penalty: int) -> None:
        d = EnemyDefinition(enemy_id, position, encounter_penalty)  # validates
        self._id = d.enemy_id
        self._position = d.position
        self._penalty = d.encounter_penalty

    @property
    def enemy_id(self) -> str:
        return self._id

    @property
    def position(self) -> Position:
        return self._position

    @property
    def encounter_penalty(self) -> int:
        return self._penalty
