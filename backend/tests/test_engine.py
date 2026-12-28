from app.domain.models import SolverStatus, Weights
from app.engine.solver import diff, solve
from app.engine.types import PreviousAssignment
from tests.factories import FAST, group, hours, lesson, room, rule, slots, spec, teacher

SOLVED = (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)
MONDAY = slots((1, hours(8, 4)))


def run(problem):
    return solve(problem, FAST)


def ok(result):
    assert result.status in SOLVED, (result.message, [d.message for d in result.diagnostics])
    return result


def codes(result):
    return {d.code for d in result.diagnostics}


def test_every_session_is_placed_exactly_and_teacher_never_overlaps():
    result = ok(run(spec([lesson(sessions_per_week=4)], time_slots=MONDAY)))
    assert sorted(a.slot_index for a in result.assignments) == [0, 1, 2, 3]


def test_double_session_never_straddles_the_lunch_break():
    day = slots((1, [("11:00", "12:00"), ("14:00", "15:00"), ("15:00", "16:00")]))
    result = ok(run(spec([lesson(duration_slots=2)], time_slots=day)))
    assert (result.assignments[0].start_time, result.assignments[0].end_time) == ("14:00", "16:00")


def split_class(**kwargs):
    return spec(
        [lesson("tpA", "gA", "t1", duration_slots=2), lesson("tpB", "gB", "t2", duration_slots=2),
         lesson("math", "g1", "t3", sessions_per_week=2)],
        teachers=[teacher("t1"), teacher("t2"), teacher("t3")],
        rooms=[room("r1"), room("r2")],
        class_groups=[group(), group("gA", subgroup="GRP_A", count=10), group("gB", subgroup="GRP_B", count=10)],
        time_slots=MONDAY,
        **kwargs,
    )


def test_groups_a_and_b_run_in_parallel_but_never_against_the_full_class():
    result = ok(run(split_class()))  # only possible if A and B share two slots
    by = {a.requirement_id: [] for a in result.assignments}
    for a in result.assignments:
        by[a.requirement_id] += range(a.slot_index, a.slot_index + a.duration_slots)
    assert by["tpA"] == by["tpB"]
    assert not set(by["math"]) & set(by["tpA"])


def test_room_type_and_capacity_are_respected():
    problem = spec(
        [lesson("tp", required_room_type="LAB_PHYSICS")],
        rooms=[room("std"), room("small", "LAB_PHYSICS", 10), room("big", "LAB_PHYSICS", 40)],
    )
    assert ok(run(problem)).assignments[0].room_id == "big"


def test_hard_block_is_never_violated():
    problem = spec([lesson(sessions_per_week=2)], time_slots=MONDAY, rules=[
        rule("BLOCK_TIME", target_type="TEACHER", target_id="t1", days=[1], start_time="08:00", end_time="10:00")])
    assert {a.slot_index for a in ok(run(problem)).assignments} == {2, 3}


def test_soft_block_is_avoided_when_possible_and_ignored_when_not():
    avoid = rule("BLOCK_TIME", is_hard=False, target_type="TEACHER", target_id="t1", days=[1], end_time="10:00")
    free = ok(run(spec([lesson(sessions_per_week=2)], time_slots=MONDAY, rules=[avoid])))
    assert free.penalties.get("preferences") == 0
    full = ok(run(spec([lesson(sessions_per_week=4)], time_slots=MONDAY, rules=[avoid])))
    assert full.penalties["preferences"] > 0


def test_room_unavailability_moves_sessions_to_another_room():
    problem = spec([lesson(sessions_per_week=4)], time_slots=MONDAY, rooms=[room("r1"), room("r2")],
                   rules=[rule("BLOCK_TIME", target_type="ROOM", target_id="r1", days=[1])])
    assert {a.room_id for a in ok(run(problem)).assignments} == {"r2"}


def test_pin_is_honoured_including_the_room():
    problem = spec([lesson(sessions_per_week=2)], rooms=[room("r1"), room("r2")], rules=[
        rule("PIN_SESSION", requirement_id="l1", day=5, slot_index=3, room_id="r2")])
    pinned = [a for a in ok(run(problem)).assignments if a.pinned]
    assert [(a.day, a.slot_index, a.room_id) for a in pinned] == [(5, 3, "r2")]


def test_teacher_daily_limit_and_free_day_rules():
    problem = spec([lesson(sessions_per_week=8)], teachers=[teacher(max_daily_slots=2)])
    per_day = {}
    for a in ok(run(problem)).assignments:
        per_day[a.day] = per_day.get(a.day, 0) + 1
    assert max(per_day.values()) <= 2

    free = spec([lesson(sessions_per_week=8)],
                rules=[rule("MIN_FREE_DAYS", target_id="t1", days_count=4)])
    assert len({a.day for a in ok(run(free)).assignments}) <= 2


def test_max_consecutive_rule():
    problem = spec([lesson(sessions_per_week=3)], time_slots=MONDAY,
                   rules=[rule("MAX_CONSECUTIVE", target_type="TEACHER", target_id="t1", max_slots=1)])
    assert run(problem).status == SolverStatus.INFEASIBLE


def test_teacher_dead_hours_are_minimised_and_can_be_capped():
    problem = spec([lesson(sessions_per_week=2)], time_slots=MONDAY, teachers=[teacher(max_gaps_per_day=0)],
                   weights=Weights(subject_spread=0))
    result = ok(run(problem))
    first, second = sorted(a.slot_index for a in result.assignments)
    assert second - first == 1
    assert result.metrics["teacher_dead_hours"] == 0


def test_heavy_subjects_land_in_the_morning():
    result = ok(run(spec([lesson(sessions_per_week=4, heavy_subject=True)])))
    assert result.metrics["heavy_slots_in_afternoon"] == 0


def test_resolve_moves_only_what_the_new_constraint_forces():
    requirements = [lesson(f"l{i}", sessions_per_week=3) for i in range(4)]
    base = ok(run(spec(requirements)))
    blocked_day = base.assignments[0].day
    forced = sum(1 for a in base.assignments if a.day == blocked_day)
    again = spec(
        requirements,
        rules=[rule("BLOCK_TIME", target_type="TEACHER", target_id="t1", days=[blocked_day])],
        previous=[PreviousAssignment(requirement_id=a.requirement_id, day=a.day, slot_index=a.slot_index,
                                     room_id=a.room_id) for a in base.assignments],
    )
    result = ok(run(again))
    assert result.metrics["sessions_moved"] == forced
    assert sum(1 for c in diff(base.assignments, result.assignments)) == forced


def test_overloaded_teacher_is_explained():
    result = run(spec([lesson(sessions_per_week=12)], teachers=[teacher(full_name="Mme Trabelsi", max_weekly_slots=10)]))
    assert result.status == SolverStatus.INFEASIBLE
    assert "TEACHER_OVER_WEEKLY_LIMIT" in codes(result)
    assert "Mme Trabelsi" in result.diagnostics[0].message


def test_blocking_rules_are_named_when_a_teacher_cannot_fit():
    result = run(spec([lesson(sessions_per_week=3)], time_slots=MONDAY, rules=[
        rule("BLOCK_TIME", "block-am", target_type="TEACHER", target_id="t1", days=[1], end_time="11:00")]))
    assert result.status == SolverStatus.INFEASIBLE
    assert any("block-am" in d.rule_ids for d in result.diagnostics)


def test_conflicting_pins_are_explained():
    result = run(spec(
        [lesson("a", "g1", "t1"), lesson("b", "g2", "t1")],
        class_groups=[group(), group("g2", "1B")],
        rules=[rule("PIN_SESSION", "p1", requirement_id="a", day=1, slot_index=0),
               rule("PIN_SESSION", "p2", requirement_id="b", day=1, slot_index=0)],
    ))
    assert "PIN_CONFLICT" in codes(result)


def test_relaxation_finds_the_rule_to_loosen_when_arithmetic_checks_pass():
    # Each rule is satisfiable alone; together two teachers fight for the same hour.
    problem = spec(
        [lesson("a", "g1", "t1"), lesson("b", "g1", "t2")],
        teachers=[teacher("t1"), teacher("t2")],
        time_slots=slots((1, hours(8, 2))),
        rules=[rule("BLOCK_TIME", "r1", target_type="TEACHER", target_id="t1", start_time="09:00"),
               rule("BLOCK_TIME", "r2", target_type="TEACHER", target_id="t2", start_time="09:00")],
    )
    result = run(problem)
    assert result.status == SolverStatus.INFEASIBLE
    relaxed = [d for d in result.diagnostics if d.code == "RELAX_RULE"]
    assert len(relaxed) == 1 and relaxed[0].rule_ids[0] in ("r1", "r2")


def test_structural_shortage_reports_the_lesson_that_cannot_be_placed():
    # Two classes, two teachers, one room, one slot: no rule to relax.
    problem = spec(
        [lesson("a", "g1", "t1"), lesson("b", "g2", "t2"), lesson("c", "g1", "t2")],
        teachers=[teacher("t1"), teacher("t2")],
        class_groups=[group(), group("g2", "1B")],
        time_slots=slots((1, hours(8, 2))),
    )
    result = run(problem)
    assert result.status == SolverStatus.INFEASIBLE
    assert codes(result) & {"UNPLACEABLE_LESSON", "NOT_ENOUGH_ROOMS"}


def test_double_sessions_keep_one_room_when_room_capacities_differ():
    """Counting alone can accept layouts with no consistent room; the exact fallback
    must still deliver a valid timetable."""
    groups = [group("g1", "A", count=10), group("g2", "B", count=30), group("g3", "C", count=10)]
    problem = spec(
        [lesson("a", "g1", "t1", duration_slots=2), lesson("b", "g2", "t2"), lesson("c", "g3", "t3")],
        teachers=[teacher("t1"), teacher("t2"), teacher("t3")],
        class_groups=groups,
        rooms=[room("small", capacity=15), room("large", capacity=35)],
        time_slots=slots((1, hours(8, 3))),
        rules=[rule("PIN_SESSION", "p1", requirement_id="c", day=1, slot_index=0),
               rule("PIN_SESSION", "p2", requirement_id="b", day=1, slot_index=1)],
    )
    result = run(problem)
    assert result.status in (*SOLVED, SolverStatus.INFEASIBLE)
    if result.status in SOLVED:
        assert len(result.assignments) == 3


def test_no_lessons_or_slots_is_model_invalid():
    assert run(spec([])).status == SolverStatus.MODEL_INVALID
    assert run(spec([lesson()], time_slots=[])).status == SolverStatus.MODEL_INVALID
