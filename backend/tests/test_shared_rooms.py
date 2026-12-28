from app.domain.models import SolverStatus
from app.engine.solver import solve
from tests.factories import FAST, group, lesson, room, rule, slots, spec, teacher

SOLVED = (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)
ONE_SLOT = slots((1, [("08:00", "09:00")]))


def gym(parallel=3):
    return room("gym", "GYM", capacity=None).model_copy(update={"max_parallel_classes": parallel})


def pe(count: int, **kwargs):
    """`count` classes, each with its own sport teacher, all needing the gym."""
    kwargs.setdefault("time_slots", ONE_SLOT)
    kwargs.setdefault("rooms", [gym()])
    return spec(
        [lesson(f"l{i}", f"g{i}", f"t{i}", required_room_type="GYM") for i in range(count)],
        teachers=[teacher(f"t{i}") for i in range(count)],
        class_groups=[group(f"g{i}", f"C{i}", count=32) for i in range(count)],
        **kwargs,
    )


def test_a_shared_gym_takes_three_classes_at_once_but_not_four():
    result = solve(pe(3), FAST)
    assert result.status in SOLVED, result.diagnostics
    assert {a.room_id for a in result.assignments} == {"gym"} and len(result.assignments) == 3
    full = solve(pe(4), FAST)
    assert full.status == SolverStatus.INFEASIBLE
    assert full.diagnostics[0].code == "NOT_ENOUGH_ROOMS"


def test_blocking_a_shared_room_removes_all_its_places():
    two_slots = slots((1, [("08:00", "09:00"), ("09:00", "10:00")]))
    block = rule("BLOCK_TIME", target_type="ROOM", target_id="gym", days=[1], end_time="09:00")
    result = solve(pe(3, time_slots=two_slots, rules=[block]), FAST)
    assert result.status in SOLVED
    assert {a.slot_index for a in result.assignments} == {1}


def test_pins_may_share_a_room_up_to_its_limit():
    def pins(count):
        return [rule("PIN_SESSION", f"p{i}", requirement_id=f"l{i}", day=1, slot_index=0, room_id="gym")
                for i in range(count)]

    assert solve(pe(3, rules=pins(3)), FAST).status in SOLVED
    over = solve(pe(3, rooms=[gym(2), gym(2).model_copy(update={"id": "g2", "name": "g2"})], rules=pins(3)), FAST)
    assert over.status == SolverStatus.INFEASIBLE
    assert "PIN_CONFLICT" in {d.code for d in over.diagnostics}
