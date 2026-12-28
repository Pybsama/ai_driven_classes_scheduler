"""
Synthetic but realistic Tunisian lycee data (anonymised, invented names) used for
demos, tests and stress runs.

Stream and subject structure follows the secondary system (common 1st year, then
streams up to the Bac). Weekly hours are illustrative estimates, not an official
"grille horaire" - replace them with the school's real data during a pilot.
"""

from __future__ import annotations

import random
import uuid

from app.domain.models import (
    ClassGroup,
    EmploymentType,
    Requirement,
    Room,
    RoomType,
    Roster,
    Subgroup,
    Teacher,
)

S, PHY, INFO, GYM = RoomType.STANDARD, RoomType.LAB_PHYSICS, RoomType.LAB_INFO, RoomType.GYM

# (subject, room type, sessions per week, duration, heavy, split into TP groups)
def _l(subject, sessions, duration=1, heavy=False, room=S, split=False):
    return (subject, room, sessions, duration, heavy, split)


CORE = [_l("Arabe", 4), _l("Français", 4), _l("Anglais", 3), _l("EPS", 1, 2, room=GYM),
        _l("Éducation civique", 1)]
UPPER_CORE = [_l("Arabe", 2), _l("Français", 3), _l("Anglais", 3), _l("Philosophie", 2),
              _l("EPS", 1, 2, room=GYM)]

CURRICULUM: dict[tuple[str, str], list] = {
    ("1ere", "COMMUN"): CORE + [
        _l("Mathématiques", 4, heavy=True), _l("Physique", 2, heavy=True), _l("SVT", 2),
        _l("TP Physique", 1, 2, room=PHY, split=True), _l("TP Informatique", 1, 2, room=INFO, split=True),
        _l("Histoire-Géographie", 3), _l("Éducation islamique", 1)],
    ("2eme", "SCIENCES_EXP"): UPPER_CORE + [
        _l("Mathématiques", 4, heavy=True), _l("Physique", 3, heavy=True), _l("SVT", 3, heavy=True),
        _l("TP Physique", 1, 2, room=PHY, split=True), _l("TP Informatique", 1, 2, room=INFO, split=True),
        _l("Histoire-Géographie", 2)],
    ("2eme", "ECO"): UPPER_CORE + [
        _l("Économie", 4, heavy=True), _l("Gestion", 4, heavy=True), _l("Mathématiques", 3, heavy=True),
        _l("Histoire-Géographie", 3), _l("TP Informatique", 1, 2, room=INFO, split=True)],
    ("2eme", "LETTRES"): [_l("Arabe", 5)] + UPPER_CORE[1:] + [
        _l("Histoire-Géographie", 4), _l("Éducation islamique", 2), _l("Mathématiques", 2),
        _l("3ème langue", 3)],
    ("3eme", "MATH"): UPPER_CORE + [
        _l("Mathématiques", 3, 2, heavy=True), _l("Physique", 4, heavy=True), _l("SVT", 2),
        _l("TP Physique", 1, 2, room=PHY, split=True), _l("TP Informatique", 1, 2, room=INFO, split=True)],
    ("3eme", "SCIENCES_EXP"): UPPER_CORE + [
        _l("Mathématiques", 4, heavy=True), _l("Physique", 4, heavy=True), _l("SVT", 2, 2, heavy=True),
        _l("TP Physique", 1, 2, room=PHY, split=True), _l("TP Informatique", 1, 2, room=INFO, split=True)],
    ("3eme", "INFO"): UPPER_CORE + [
        _l("Algorithmique", 4, heavy=True), _l("Bases de données", 2, heavy=True),
        _l("Mathématiques", 4, heavy=True), _l("Physique", 3, heavy=True),
        _l("TP Informatique", 2, 2, room=INFO, split=True)],
    ("4eme_bac", "MATH"): UPPER_CORE + [
        _l("Mathématiques", 4, 2, heavy=True), _l("Physique", 5, heavy=True), _l("SVT", 1, 2),
        _l("TP Physique", 1, 2, room=PHY, split=True), _l("TP Informatique", 1, 2, room=INFO, split=True)],
    ("4eme_bac", "SCIENCES_EXP"): UPPER_CORE + [
        _l("Mathématiques", 4, heavy=True), _l("Physique", 5, heavy=True), _l("SVT", 3, 2, heavy=True),
        _l("TP Physique", 1, 2, room=PHY, split=True)],
    ("4eme_bac", "ECO"): UPPER_CORE + [
        _l("Économie", 5, heavy=True), _l("Gestion", 3, 2, heavy=True), _l("Mathématiques", 4, heavy=True),
        _l("Histoire-Géographie", 3), _l("TP Informatique", 1, 2, room=INFO, split=True)],
}

# Order in which classes are created as the requested school size grows.
CLASS_PLAN = [
    ("1ere", "COMMUN"), ("2eme", "SCIENCES_EXP"), ("3eme", "MATH"), ("4eme_bac", "SCIENCES_EXP"),
    ("1ere", "COMMUN"), ("2eme", "ECO"), ("3eme", "SCIENCES_EXP"), ("4eme_bac", "MATH"),
    ("1ere", "COMMUN"), ("2eme", "LETTRES"), ("3eme", "INFO"), ("4eme_bac", "ECO"),
]

# Subjects taught by the same department.
DEPARTMENT = {
    "TP Physique": "Physique", "TP Informatique": "Informatique", "Algorithmique": "Informatique",
    "Bases de données": "Informatique", "Éducation civique": "Histoire-Géographie",
    "Gestion": "Économie-Gestion", "Économie": "Économie-Gestion",
}

FIRST_NAMES = ["Amira", "Anis", "Bilel", "Chaima", "Dorra", "Fares", "Ghada", "Hatem", "Imen", "Jihed",
               "Khaoula", "Lotfi", "Mariem", "Nabil", "Olfa", "Rami", "Salma", "Sami", "Wafa", "Yassine"]
LAST_NAMES = ["Ayari", "Ben Salah", "Bouazizi", "Chaabane", "Dridi", "Ferjani", "Gharbi", "Hamdi", "Jebali",
              "Khelifi", "Mansouri", "Mejri", "Nasri", "Rekik", "Sassi", "Toumi", "Trabelsi", "Zouari"]


def generate(num_classes: int = 24, seed: int = 7) -> Roster:
    rng = random.Random(seed)

    def uid(*parts) -> str:
        return str(uuid.uuid5(uuid.NAMESPACE_URL, "demo/" + "/".join(map(str, parts))))

    class_groups: list[ClassGroup] = []
    lessons: list[tuple] = []  # (department, group_id, lesson tuple)
    counters: dict[tuple[str, str], int] = {}
    for i in range(num_classes):
        grade, track = CLASS_PLAN[i % len(CLASS_PLAN)]
        counters[(grade, track)] = counters.get((grade, track), 0) + 1
        short = {"COMMUN": "", "SCIENCES_EXP": "Sc", "MATH": "Math", "ECO": "Eco",
                 "LETTRES": "Lettres", "INFO": "Info"}[track]
        prefix = {"1ere": "1ère", "2eme": "2ème", "3eme": "3ème", "4eme_bac": "Bac"}[grade]
        name = " ".join(filter(None, [prefix, short, str(counters[(grade, track)])]))
        size = rng.randint(24, 30)
        ids = {}
        subgroups = [(Subgroup.FULL, size)]
        if any(lesson[5] for lesson in CURRICULUM[(grade, track)]):
            subgroups += [(Subgroup.GRP_A, (size + 1) // 2), (Subgroup.GRP_B, size // 2)]
        for subgroup, count in subgroups:
            ids[subgroup] = uid("group", name, subgroup.value)
            class_groups.append(ClassGroup(id=ids[subgroup], grade_level=grade, track=track, class_name=name,
                                           subgroup=subgroup, student_count=count))
        for lesson in CURRICULUM[(grade, track)]:
            targets = [Subgroup.GRP_A, Subgroup.GRP_B] if lesson[5] else [Subgroup.FULL]
            for target in targets:
                lessons.append((DEPARTMENT.get(lesson[0], lesson[0]), ids[target], lesson))

    # Give each department as many teachers as its hours need (about 16 per week each).
    teachers: list[Teacher] = []
    requirements: list[Requirement] = []
    names = [f"{f} {l}" for l in LAST_NAMES for f in FIRST_NAMES]
    rng.shuffle(names)
    departments: dict[str, list] = {}
    for item in lessons:
        departments.setdefault(item[0], []).append(item)
    for department, items in sorted(departments.items()):
        total = sum(lesson[2] * lesson[3] for _, _, lesson in items)
        count = max(1, -(-total // 16))
        staff = []
        for n in range(count):
            vacataire = count > 1 and n == count - 1
            index = len(teachers) + 1
            teacher = Teacher(
                id=uid("teacher", department, n),
                code=f"T{index:02d}",
                full_name=names[index],
                employment_type=EmploymentType.VACATAIRE_PART_TIME if vacataire else EmploymentType.FULL_TIME,
                max_weekly_slots=20,
                max_daily_slots=6,
                max_gaps_per_day=None,
            )
            teachers.append(teacher)
            staff.append([teacher, 0])
        # Longest lessons first, always to the least-loaded teacher.
        for _, group_id, lesson in sorted(items, key=lambda i: -(i[2][2] * i[2][3])):
            subject, room_type, sessions, duration, heavy, _ = lesson
            slot = min(staff, key=lambda s: s[1])
            slot[1] += sessions * duration
            requirements.append(Requirement(
                id=uid("requirement", group_id, subject, sessions, duration),
                class_group_id=group_id, subject_name=subject, teacher_id=slot[0].id,
                required_room_type=room_type, sessions_per_week=sessions, duration_slots=duration,
                heavy_subject=heavy,
            ))

    def rooms_for(room_type: RoomType, minimum: int) -> int:
        hours = sum(r.sessions_per_week * r.duration_slots for r in requirements if r.required_room_type == room_type)
        return max(minimum, -(-hours // 26))  # size for roughly 65% occupancy of a 40-slot week

    rooms: list[Room] = []
    for room_type, label, capacity, minimum in (
        (S, "Salle", 34, 2), (PHY, "Labo Physique", 18, 1), (INFO, "Labo Info", 18, 1), (GYM, "Gymnase", 60, 1)
    ):
        for n in range(1, rooms_for(room_type, minimum) + 1):
            rooms.append(Room(id=uid("room", label, n), name=f"{label} {n}", room_type=room_type, capacity=capacity))

    return Roster(teachers=teachers, rooms=rooms, class_groups=class_groups, requirements=requirements)
