"""Build a canonical initial level using the injected terrain generator."""
import random
from collections import deque

from src.api import (GenerationFailure, LevelDefinition, LevelSpecification, Position,
                     TerrainGeneratorContract, to_artifact_definition,
                     to_character_definition, to_enemy_definition)
from .artifact import Artifact
from .character import Character
from .enemy import Enemy

_DIRS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def _open_cells(terrain):
    return [Position(r, c) for r in range(terrain.rows) for c in range(terrain.columns)
            if terrain.terrain_rows[r][c] == "."]


def _adj(terrain, p):
    for dr, dc in _DIRS:
        q = Position(p.row + dr, p.column + dc)
        if terrain.is_traversable(q):
            yield q


def _bfs(terrain, start, banned_edges=frozenset()):
    dist = {start: 0}
    q = deque([start])
    while q:
        p = q.popleft()
        for n in _adj(terrain, p):
            if (p, n) in banned_edges or n in dist:
                continue
            dist[n] = dist[p] + 1
            q.append(n)
    return dist


def _shortest_path_edges(terrain, a, b):
    prev = {a: None}
    q = deque([a])
    while q:
        p = q.popleft()
        for n in _adj(terrain, p):
            if n not in prev:
                prev[n] = p
                q.append(n)
    edges = set()
    p = b
    while prev.get(p) is not None:
        edges.add((prev[p], p))
        edges.add((p, prev[p]))
        p = prev[p]
    return frozenset(edges)


class LevelGenerator:
    def __init__(self, terrain_generator: TerrainGeneratorContract) -> None:
        self._terrain_generator = terrain_generator

    def generate_level(self, specification: LevelSpecification, seed: int) -> LevelDefinition:
        s = specification
        rng = random.Random(seed)
        last = "no attempt succeeded"
        for attempt in range(s.max_attempts):
            terrain = self._terrain_generator.generate_terrain(
                s.terrain_spec, seed if attempt == 0 else seed + attempt)
            cells = _open_cells(terrain)
            degree = {p: sum(1 for _ in _adj(terrain, p)) for p in cells}
            if sum(1 for d in degree.values() if d >= 3) < s.min_branch_tiles:
                last = "too few branch tiles"
                continue
            if sum(1 for d in degree.values() if d <= 1) > s.max_dead_end_tiles + 2:
                last = "too many dead ends"
                continue
            pair = self._endpoints(s, terrain, cells, rng)
            if pair is None:
                last = "no endpoints satisfy route constraints"
                continue
            start, exit_ = pair
            placed = self._place(s, cells, start, exit_, rng)
            if placed is None:
                last = "not enough free tiles for entities"
                continue
            artifacts, enemies = placed
            return LevelDefinition(
                level_id=s.level_id, profile_id=s.profile_id, seed=seed, terrain=terrain,
                start=start, exit=exit_,
                character=to_character_definition(Character(s.agent_id)),
                artifacts=tuple(to_artifact_definition(a) for a in artifacts),
                enemies=tuple(to_enemy_definition(e) for e in enemies))
        raise GenerationFailure("LevelGenerator", last)

    @staticmethod
    def _endpoints(s, terrain, cells, rng):
        cands = []
        for a in cells:
            dist = _bfs(terrain, a)
            for b, d in dist.items():
                if a == b or not (s.min_route_moves <= d <= s.max_route_moves):
                    continue
                if s.require_alternate_path:
                    banned = _shortest_path_edges(terrain, a, b)
                    if b not in _bfs(terrain, a, banned):
                        continue
                cands.append((d, a, b))
        if not cands:
            return None
        far = max(d for d, _, _ in cands)  # opposite ends: prefer the longest valid route
        best = sorted((a, b) for d, a, b in cands if d == far)
        _, a, b = far, *rng.choice(best)
        return a, b

    @staticmethod
    def _place(s, cells, start, exit_, rng):
        free = [p for p in cells if s.allow_entities_on_endpoints or p not in (start, exit_)]
        need = s.artifact_count + s.enemy_count
        if not s.allow_entity_overlap and len(free) < need:
            return None
        if not free and need:
            return None
        pool = list(free)
        rng.shuffle(pool)

        def take(k, used):
            out = []
            for _ in range(k):
                if s.allow_entity_overlap:
                    out.append(rng.choice(free))
                else:
                    out.append(pool.pop())
            return out
        apos = take(s.artifact_count, None)
        epos = take(s.enemy_count, None)
        artifacts = [Artifact(f"artifact-{i + 1}", p, rng.randint(s.artifact_value_min, s.artifact_value_max))
                     for i, p in enumerate(apos)]
        enemies = [Enemy(f"enemy-{i + 1}", p, rng.randint(s.enemy_penalty_min, s.enemy_penalty_max))
                   for i, p in enumerate(epos)]
        return artifacts, enemies