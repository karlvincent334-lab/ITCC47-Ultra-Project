"""Initial artifact data."""
from src.api import ArtifactDefinition, Position


class Artifact:
    """Read-only canonical identity, position, and nonnegative value."""

    def __init__(self, artifact_id: str, position: Position, value: int) -> None:
        d = ArtifactDefinition(artifact_id, position, value)  # validates
        self._id = d.artifact_id
        self._position = d.position
        self._value = d.value

    @property
    def artifact_id(self) -> str:
        return self._id

    @property
    def position(self) -> Position:
        return self._position

    @property
    def value(self) -> int:
        return self._value
