"""
Shared model-building state handed to every constraint module.

Decision variables are Booleans x[requirement, start]: "one session of this
requirement starts at this position". Working at requirement level (not one variable
per weekly occurrence) removes the symmetry between identical sessions, which keeps
the model small and fast to prove.

In `relax` mode (used only to explain infeasibility) every relaxable constraint is
attached to a guard literal; the solver then looks for the cheapest set of guards to
switch off.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional

from ortools.sat.python import cp_model

from app.domain.models import Requirement, Subgroup
from app.engine.types import Problem


@dataclass
class Guard:
    literal: cp_model.IntVar
    message: str
    cost: int
    rule_ids: list[str] = field(default_factory=list)


class BuildContext:
    def __init__(self, problem: Problem, relax: bool = False, exact_room_types: frozenset = frozenset()):
        self.problem = problem
        self.grid = problem.grid
        self.relax = relax
        self.exact_room_types = exact_room_types
        self.model = cp_model.CpModel()

        self.starts: dict[str, list[int]] = {}
        self.x: dict[tuple[str, int], cp_model.IntVar] = {}
        self._covering: dict[tuple[str, int], list[cp_model.IntVar]] = defaultdict(list)
        for requirement in problem.spec.requirements:
            starts = self.grid.starts_for(requirement.duration_slots)
            self.starts[requirement.id] = starts
            for start in starts:
                var = self.model.new_bool_var(f"x_{requirement.id}_{start}")
                self.x[(requirement.id, start)] = var
                for position in problem.covered(requirement, start):
                    self._covering[(requirement.id, position)].append(var)

        self.guards: dict[str, Guard] = {}
        self.penalties: dict[str, list] = defaultdict(list)
        self.unplaced: dict[str, cp_model.IntVar] = {}
        self.room_choice: dict[tuple[str, int, str], cp_model.IntVar] = {}
        self._busy: dict[tuple, cp_model.IntVar] = {}

    # -- occupancy -------------------------------------------------------------

    def occupancy(self, requirements: list[Requirement], position: int) -> list[cp_model.IntVar]:
        """Every variable whose being true puts one of these requirements in this slot."""
        return [v for r in requirements for v in self._covering.get((r.id, position), ())]

    def _busy_var(self, key: tuple, requirements: list[Requirement], position: int):
        cached = self._busy.get((key, position))
        if cached is None:
            variables = self.occupancy(requirements, position)
            if not variables:
                cached = self.model.new_constant(0)
            else:
                cached = self.model.new_bool_var(f"busy_{len(self._busy)}")
                self.model.add(sum(variables) == cached)
            self._busy[(key, position)] = cached
        return cached

    def teacher_busy(self, teacher_id: str, position: int):
        return self._busy_var(("T", teacher_id), self.problem.by_teacher.get(teacher_id, []), position)

    def view_busy(self, view: tuple[str, Subgroup], position: int):
        return self._busy_var(("C", view), self.problem.views[view], position)

    def class_views(self, class_name: Optional[str]) -> list[tuple[str, Subgroup]]:
        return [v for v in self.problem.views if class_name is None or v[0] == class_name]

    # -- guards and penalties ----------------------------------------------------

    def guard(self, key: str, message: str, cost: int, rule_ids: Optional[list[str]] = None):
        """None outside relax mode; otherwise the literal enabling this constraint."""
        if not self.relax:
            return None
        if key not in self.guards:
            self.guards[key] = Guard(self.model.new_bool_var(f"guard_{len(self.guards)}"), message, cost, rule_ids or [])
        return self.guards[key].literal

    def add(self, constraint, guard=None):
        added = self.model.add(constraint)
        if guard is not None:
            added.only_enforce_if(guard)
        return added

    def penalize(self, category: str, weight: int, expression) -> None:
        if weight > 0 and not self.relax:
            self.penalties[category].append(weight * expression)

    def excess(self, load, limit: int, upper: int, name: str):
        """max(0, load - limit) as a variable, tight under minimisation."""
        var = self.model.new_int_var(0, max(0, upper), name)
        self.model.add(var >= load - limit)
        return var
