"""Cost-aware planner: replans from each snapshot and returns one WorldAction."""
import heapq
from itertools import count

from src.api import Position, WorldAction, WorldActionType, WorldSnapshot

A = WorldActionType
_MOVES = ((A.MOVE_NORTH, -1, 0), (A.MOVE_SOUTH, 1, 0), (A.MOVE_WEST, 0, -1), (A.MOVE_EAST, 0, 1))
_CAP = 150000


class AgentController:
    def __init__(self) -> None:
        pass

    def choose_action(self, state: WorldSnapshot, agent_id: str) -> WorldAction:
        allowed = set(state.allowed_actions)
        plan = self._plan(state, allowed)
        if plan:
            return plan[0]
        if state.agent_position == state.exit_position and A.EXIT in allowed:
            return WorldAction(A.EXIT)
        if A.WAIT in allowed:
            return WorldAction(A.WAIT)
        return WorldAction(A.EXIT)

    def _plan(self, s, allowed):
        lvl, terrain, pos = s.level, s.terrain, s.agent_position
        patrol_ids = {p.enemy_id for p in lvl.patrols}
        obs = {o.enemy_id: o for o in s.enemy_observations}
        patrols = []
        for p in lvl.patrols:
            if p.enemy_id in s.defeated_enemy_ids:
                continue
            o = obs.get(p.enemy_id)
            ph = o.phase if (o is not None and o.phase is not None) else p.initial_phase
            patrols.append((p.positions, ph))
        timed = bool(patrols)

        def patrol_at(k):
            return {(pp[(ph + k) % len(pp)].row, pp[(ph + k) % len(pp)].column) for pp, ph in patrols}

        statics = [e for e in lvl.enemies if e.enemy_id not in patrol_ids]
        arts = list(lvl.artifacts)
        a0 = sum(1 << i for i, a in enumerate(arts) if a.artifact_id in s.collected_artifact_ids)
        e0 = sum(1 << i for i, e in enumerate(statics) if e.enemy_id in s.defeated_enemy_ids)
        spent0 = s.turn + sum(e.encounter_penalty for i, e in enumerate(statics) if e0 >> i & 1)
        r, base = s.deduction_rate, s.baseline_cost
        horizon = s.max_turns - s.turn
        if s.deadline_turn is not None:
            horizon = min(horizon, s.deadline_turn - s.turn)
        can_collect, can_engage, can_wait = A.COLLECT in allowed, A.ENGAGE in allowed, A.WAIT in allowed
        art_at, en_at = {}, {}
        for i, a in enumerate(arts):
            art_at.setdefault((a.position.row, a.position.column), []).append(i)
        for i, e in enumerate(statics):
            en_at.setdefault((e.position.row, e.position.column), []).append(i)
        ex = (s.exit_position.row, s.exit_position.column)
        gained0 = sum(arts[i].value for i in range(len(arts)) if a0 >> i & 1)
        remaining = sum(a.value for i, a in enumerate(arts) if not a0 >> i & 1) if can_collect else 0

        def score(cost, am):
            g = sum(arts[i].value for i in range(len(arts)) if am >> i & 1) - gained0
            return g - r * max(0, spent0 + cost - base)

        init = ((pos.row, pos.column), a0, e0, 0)
        tie = count()
        heap = [(0, next(tie), init)]
        parent = {init: None}
        best = None  # (score, -cost, key)
        expanded = 0
        while heap:
            cost, _, key = heapq.heappop(heap)
            cell, am, em, steps = key
            if best is not None and remaining - r * max(0, spent0 + cost - base) < best[0]:
                break
            if cost + 1 > horizon:
                break
            expanded += 1
            if expanded > _CAP and best is not None:
                break
            if cell == ex and A.EXIT in allowed:
                cand = (score(cost + 1, am), -cost, key)
                if best is None or cand[:2] > best[:2]:
                    best = cand
            nxt = []
            if can_collect:
                for i in art_at.get(cell, ()):
                    if not am >> i & 1:
                        nxt.append((1, (cell, am | 1 << i, em), (A.COLLECT, arts[i].artifact_id)))
            if can_engage:
                for i, e in enumerate(statics):
                    if not em >> i & 1 and abs(e.position.row - cell[0]) + abs(e.position.column - cell[1]) == 1:
                        nxt.append((1 + e.encounter_penalty, (cell, am, em | 1 << i), (A.ENGAGE, e.enemy_id)))
            for act, dr, dc in _MOVES:
                if act not in allowed:
                    continue
                n = (cell[0] + dr, cell[1] + dc)
                if not terrain.is_traversable(Position(*n)):
                    continue
                if any(not em >> i & 1 for i in en_at.get(n, ())):
                    continue
                nxt.append((1, (n, am, em), (act, None)))
            if can_wait and timed:
                nxt.append((1, (cell, am, em), (A.WAIT, None)))

            # A patrol blocks a cell if it is there when the action starts
            # (the game rejects the move) or when the action ends.
            pt_start = patrol_at(steps) if timed else ()
            pt_end = patrol_at(steps + 1) if timed else ()
            for c, (nc, nam, nem), act in nxt:
                if timed and (nc in pt_start or nc in pt_end):
                    continue
                nk = (nc, nam, nem, steps + 1 if timed else 0)
                if nk in parent:
                    continue
                parent[nk] = (key, act)
                heapq.heappush(heap, (cost + c, next(tie), nk))
        if best is None:
            return None
        key, seq = best[2], []
        while parent[key] is not None:
            key, act = parent[key]
            seq.append(WorldAction(act[0], target_id=act[1]))
        seq.reverse()
        seq.append(WorldAction(A.EXIT))
        return seq