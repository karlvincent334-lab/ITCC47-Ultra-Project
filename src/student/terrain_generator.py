"""Deterministic terrain generation from specification and seed."""
import random

from src.api import GenerationFailure, Terrain, TerrainGenerationSpec, TerrainTopology

_DIRS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class TerrainGenerator:
    """Keeps no cross-call state; identical inputs give identical terrain."""

    def __init__(self) -> None:
        pass

    def generate_terrain(self, specification: TerrainGenerationSpec, seed: int) -> Terrain:
        spec = specification
        rng = random.Random(seed)
        topo = spec.topology
        for _ in range(spec.max_attempts):
            n = rng.randint(max(1, spec.min_open_tiles), max(1, spec.max_open_tiles))
            if topo == TerrainTopology.STRAIGHT_PATH:
                cells = self._straight(spec, rng)
            elif topo == TerrainTopology.BENT_PATH:
                cells = self._path(spec, rng, n)
            elif topo == TerrainTopology.BRANCHING_TREE:
                cells = self._grow(spec, rng, n, tree=True)
            else:
                cells = self._grow(spec, rng, n, tree=False)
            if cells and spec.min_open_tiles <= len(cells) <= spec.max_open_tiles:
                return self._build(spec, cells)
        cells = self._fallback(spec)
        if cells and spec.min_open_tiles <= len(cells) <= spec.max_open_tiles:
            return self._build(spec, cells)
        raise GenerationFailure("TerrainGenerator", "no terrain satisfied the specification")

    @staticmethod
    def _build(spec, cells):
        return Terrain(tuple("".join("." if (r, c) in cells else "#" for c in range(spec.columns))
                             for r in range(spec.rows)))

    @staticmethod
    def _straight(spec, rng):
        horizontal = spec.columns >= spec.rows
        length = spec.columns if horizontal else spec.rows
        n = min(length, spec.max_open_tiles)
        if n < max(1, spec.min_open_tiles):
            return None
        if horizontal:
            r = rng.randrange(spec.rows)
            c0 = rng.randrange(length - n + 1)
            return {(r, c0 + i) for i in range(n)}
        c = rng.randrange(spec.columns)
        r0 = rng.randrange(length - n + 1)
        return {(r0 + i, c) for i in range(n)}

    @staticmethod
    def _neighbors(spec, cell):
        for dr, dc in _DIRS:
            r, c = cell[0] + dr, cell[1] + dc
            if 0 <= r < spec.rows and 0 <= c < spec.columns:
                yield (r, c)

    def _path(self, spec, rng, n):
        """Self-avoiding walk whose cells touch only their path neighbours."""
        for _ in range(50):
            cur = (rng.randrange(spec.rows), rng.randrange(spec.columns))
            path = [cur]
            seen = {cur}
            while len(path) < n:
                opts = [x for x in self._neighbors(spec, path[-1]) if x not in seen
                        and sum(y in seen for y in self._neighbors(spec, x)) == 1]
                if not opts:
                    break
                opts.sort()
                nxt = rng.choice(opts)
                path.append(nxt)
                seen.add(nxt)
            if len(path) >= max(spec.min_open_tiles, 1):
                turns = any(path[i + 1][0] - path[i][0] != path[1][0] - path[0][0]
                            or path[i + 1][1] - path[i][1] != path[1][1] - path[0][1]
                            for i in range(len(path) - 1)) if len(path) > 1 else False
                if turns or spec.rows == 1 or spec.columns == 1:
                    return set(path)
        return None

    def _grow(self, spec, rng, n, tree):
        n = min(n, spec.rows * spec.columns)
        for _ in range(30):
            start = (rng.randrange(spec.rows), rng.randrange(spec.columns))
            cells = {start}
            order = [start]
            stuck = 0
            while len(cells) < n and stuck < 400:
                base = rng.choice(order)
                cand = sorted(x for x in self._neighbors(spec, base) if x not in cells)
                if not cand:
                    stuck += 1
                    continue
                x = rng.choice(cand)
                if tree and sum(y in cells for y in self._neighbors(spec, x)) != 1:
                    stuck += 1
                    continue
                cells.add(x)
                order.append(x)
            if len(cells) < max(1, spec.min_open_tiles):
                continue
            if tree:
                deg = [sum(y in cells for y in self._neighbors(spec, x)) for x in cells]
                if n >= 5 and max(deg) < 3:
                    continue
            return cells
        return None

    @staticmethod
    def _fallback(spec):
        n = max(1, spec.min_open_tiles)
        cells = set()
        for r in range(spec.rows):  # snake, always connected
            cols = range(spec.columns) if r % 2 == 0 else range(spec.columns - 1, -1, -1)
            for c in cols:
                if len(cells) < n:
                    cells.add((r, c))
        return cells