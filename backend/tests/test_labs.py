from app.domain.models import Roster, RoomType, SolverStatus
from app.engine.solver import solve
from app.ingestion.quality import quality_issues
from app.ingestion.service import run_import
from app.ingestion.workbook import roster_rows, write_workbook
from app.services import roster as roster_service
from app.services.labs import LabSetup, restructure_labs
from app.timegrid.grid import TimeGrid
from tests.conftest import SCHOOL
from tests.factories import FAST, group, hours, lesson, room, slots, spec, teacher

SOLVED = (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)
TWO_HOURS = slots((1, hours(8, 2)))


def lab(lid, teacher_id, kind, pair="P1", **kwargs):
    return lesson(lid, "g1", teacher_id, required_room_type=kind, duration_slots=2, fortnightly=True,
                  pair_label=pair, **kwargs)


def lab_spec(requirements, **kwargs):
    kwargs.setdefault("time_slots", TWO_HOURS)
    return spec(requirements, teachers=[teacher("t1"), teacher("t2"), teacher("t3")],
                class_groups=[group(count=32)],
                rooms=[room("std", capacity=35), room("phy", "LAB_PHYSICS", 16), room("svt", "LAB_SCIENCE", 16)],
                **kwargs)


def test_paired_labs_run_side_by_side_with_half_the_class_each():
    result = solve(lab_spec([lab("phys", "t1", "LAB_PHYSICS"), lab("svt", "t2", "LAB_SCIENCE")]), FAST)
    assert result.status in SOLVED, result.diagnostics
    found = {a.requirement_id: a for a in result.assignments}
    assert found["phys"].slot_index == found["svt"].slot_index == 0
    assert {a.rotation for a in found.values()} == {"A/B", "B/A"}


def test_a_lab_pair_still_blocks_the_class_for_other_lessons():
    result = solve(lab_spec([lab("phys", "t1", "LAB_PHYSICS"), lab("svt", "t2", "LAB_SCIENCE"),
                             lesson("math", "g1", "t3")]), FAST)
    assert result.status == SolverStatus.INFEASIBLE  # two periods, both taken by the labs


def test_an_unpaired_fortnightly_lab_keeps_the_whole_class_busy():
    requirements = [lab("phys", "t1", "LAB_PHYSICS", pair=""), lab("svt", "t2", "LAB_SCIENCE", pair="")]
    assert solve(lab_spec(requirements), FAST).status == SolverStatus.INFEASIBLE
    four = lab_spec(requirements, time_slots=slots((1, hours(8, 4))))
    result = solve(four, FAST)
    assert result.status in SOLVED
    assert sorted(a.slot_index for a in result.assignments) == [0, 2]


def test_a_pair_with_one_shared_teacher_is_ignored_and_reported():
    requirements = [lab("phys", "t1", "LAB_PHYSICS"), lab("svt", "t1", "LAB_SCIENCE")]
    problem = lab_spec(requirements)
    roster = Roster(teachers=problem.teachers, rooms=problem.rooms, class_groups=problem.class_groups,
                    requirements=requirements)
    codes = {i.code for i in quality_issues(roster, TimeGrid(problem.time_slots))}
    assert "INVALID_LAB_PAIR" in codes


def test_dedicated_rooms_serve_only_their_subject():
    rooms = [room("db", "LAB_INFO").model_copy(update={"subject": "Bases de Données"}),
             room("general", "LAB_INFO")]
    result = solve(spec(
        [lesson("a", "g1", "t1", subject="bases de donnees", required_room_type="LAB_INFO"),
         lesson("b", "g1", "t1", subject="Informatique", required_room_type="LAB_INFO")],
        rooms=rooms), FAST)
    assert {a.requirement_id: a.room_id for a in result.assignments} == {"a": "db", "b": "general"}
    only_dedicated = solve(spec([lesson("b", subject="Informatique", required_room_type="LAB_INFO")],
                                rooms=rooms[:1]), FAST)
    assert only_dedicated.diagnostics[0].code == "NO_ROOM_OF_TYPE"


def flat_school() -> Roster:
    """Every practical subject entered as full-class lab lessons."""
    def entry(lid, subject, teacher_id, sessions):
        return lesson(lid, "g1", teacher_id, subject=subject, sessions_per_week=sessions,
                      required_room_type="LAB_PHYSICS")

    return Roster(
        teachers=[teacher("t1"), teacher("t2"), teacher("t3")],
        rooms=[room("std", capacity=35), room("Labo 1", "LAB_PHYSICS", 24), room("Labo 4", "LAB_PHYSICS", 24)],
        class_groups=[group(count=32)],
        requirements=[entry("p", "Physique", "t1", 3), entry("s", "SVT", "t2", 2), entry("i", "Informatique", "t3", 3)],
    )


SETUP = LabSetup(with_theory={"Physique": RoomType.LAB_PHYSICS, "SVT": RoomType.LAB_SCIENCE},
                 lab_only={"Informatique": RoomType.LAB_INFO}, retype={"Labo 4": RoomType.LAB_SCIENCE})


def test_restructure_keeps_classroom_hours_and_adds_paired_lab_blocks():
    original = flat_school()
    plan = restructure_labs(original, SETUP)
    by_subject = {r.subject_name: r for r in plan.roster.requirements}
    assert (by_subject["Physique"].required_room_type, by_subject["Physique"].sessions_per_week) == (
        RoomType.STANDARD, 3)
    for name in ("TP Physique", "TP SVT"):
        block = by_subject[name]
        assert (block.fortnightly, block.duration_slots, block.sessions_per_week) == (True, 2, 1)
    assert by_subject["TP Physique"].pair_label == by_subject["TP SVT"].pair_label != ""
    informatics = by_subject["Informatique"]
    assert (informatics.fortnightly, informatics.sessions_per_week, informatics.pair_label) == (True, 2, "")
    assert sum(r.subject == "Informatique" for r in plan.roster.rooms) == 2
    assert original == flat_school()  # input untouched
    again = restructure_labs(plan.roster, SETUP)
    assert again.roster == plan.roster

    result = solve(spec(plan.roster.requirements, teachers=plan.roster.teachers, rooms=plan.roster.rooms,
                        class_groups=plan.roster.class_groups), FAST)
    assert result.status in SOLVED, result.diagnostics


def test_lab_settings_survive_an_excel_round_trip(repo):
    roster = restructure_labs(flat_school(), SETUP).roster
    report = run_import(repo, SCHOOL, [("r.xlsx", write_workbook(roster_rows(roster)))], commit=True)
    assert report.committed, report.issues
    stored = roster_service.load_roster(repo, SCHOOL)
    assert sorted((r.subject_name, r.fortnightly, r.pair_label) for r in stored.requirements) == sorted(
        (r.subject_name, r.fortnightly, r.pair_label) for r in roster.requirements)
    assert sorted(r.subject for r in stored.rooms) == sorted(r.subject for r in roster.rooms)
