import io

import pytest
from openpyxl import Workbook, load_workbook

from app.demo.generator import generate
from app.domain.models import EmploymentType, RoomType, Subgroup
from app.ingestion.service import run_import
from app.ingestion.workbook import roster_rows, write_workbook
from app.services import roster as roster_service
from tests.conftest import SCHOOL


def book(**sheets) -> bytes:
    workbook = Workbook()
    workbook.remove(workbook.active)
    for name, rows in sheets.items():
        sheet = workbook.create_sheet(name)
        for row in rows:
            sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def french_school(**overrides) -> bytes:
    """Messy but legitimate: title rows, French headers, loose values."""
    sheets = dict(
        Enseignants=[["Lycée Ibn Khaldoun — 2026"], [],
                     ["Matricule", "Nom et prénom", "Statut", "Heures max"],
                     ["T1", "  Amira   Trabelsi ", "Titulaire", 18], ["T2", "Sami Gharbi", "Vacataire", 4]],
        Salles=[["Salle", "Type de salle", "Capacité"], ["S1", "Salle de classe", 32],
                ["Labo 1", "Labo physique", None]],
        Classes=[["Classe", "Niveau", "Groupe", "Effectif"], ["1ère 1", "1ère", None, 28]],
        Cours=[["Classe", "Groupe", "Matière", "Enseignant", "Type de salle", "Séances", "Durée", "Principale"],
               ["1ère 1", None, "Mathématiques", "T1", None, 4, 1, "oui"],
               ["1ère 1", "A", "TP Physique", "Sami Gharbi", "Labo physique", 1, 2, "non"],
               ["1ère 1", "B", "TP Physique", "t2", "labo physique", 1, 2, None]],
    )
    sheets.update(overrides)
    return book(**sheets)


def codes(report, severity=None):
    return {i.code for i in report.issues if severity in (None, i.severity)}


def test_french_workbook_imports_with_warnings_only(repo):
    report = run_import(repo, SCHOOL, [("ecole.xlsx", french_school())], commit=True)
    assert report.ok and report.committed, report.issues
    assert {"MISSING_CAPACITY", "SUBGROUP_CREATED"} <= codes(report, "WARNING")
    roster = roster_service.load_roster(repo, SCHOOL)
    assert [t.full_name for t in roster.teachers] == ["Amira Trabelsi", "Sami Gharbi"]
    assert roster.teachers[1].employment_type == EmploymentType.VACATAIRE_PART_TIME
    assert {g.subgroup for g in roster.class_groups} == {Subgroup.FULL, Subgroup.GRP_A, Subgroup.GRP_B}
    assert {r.room_type for r in roster.rooms} == {RoomType.STANDARD, RoomType.LAB_PHYSICS}
    assert len(roster.requirements) == 3


def test_bad_data_is_caught_with_row_numbers_and_nothing_is_saved(repo):
    lessons = [["class_name", "subject_name", "teacher", "required_room_type", "sessions_per_week", "duration_slots"],
               ["1ère 1", "Maths", "Amira Trabelsy", None, 4, 1],
               ["1ère 1", "Chimie", "T1", "Labo Chimie", 1, 2],
               ["2ème 9", "Arabe", "T1", None, 2, 1],
               ["1ère 1", "Anglais", "T1", None, "beaucoup", 3]]
    report = run_import(repo, SCHOOL, [("x.xlsx", french_school(Cours=lessons))], commit=True)
    assert not report.ok and not report.committed
    assert {"UNKNOWN_TEACHER", "UNKNOWN_ROOM_TYPE", "UNKNOWN_CLASS", "BAD_VALUE", "BAD_DURATION"} <= codes(report)
    unknown = next(i for i in report.issues if i.code == "UNKNOWN_TEACHER")
    assert unknown.row == 2 and "Amira Trabelsi" in unknown.message
    assert roster_service.load_roster(repo, SCHOOL).teachers == []


def test_impossible_teacher_hours_are_flagged(repo):
    lessons = [["class_name", "subject_name", "teacher", "sessions_per_week"], ["1ère 1", "Maths", "T2", 9]]
    report = run_import(repo, SCHOOL, [("x.xlsx", french_school(Cours=lessons))])
    assert report.ok
    assert "TEACHER_IMPOSSIBLE_HOURS" in codes(report, "WARNING")


def test_csv_files_with_semicolons_and_legacy_encoding(repo):
    files = [
        ("enseignants.csv", "Nom;Statut\nHédi Ben Salah;vacataire\n".encode("cp1252")),
        ("salles.csv", "salle;type;capacité\nS1;salle;30\n".encode("utf-8-sig")),
        ("classes.csv", "classe,effectif\n3ème Math,25\n".encode()),
        ("cours.csv", "classe;matière;enseignant;séances\n3ème Math;Philosophie;Hédi Ben Salah;2\n".encode()),
    ]
    report = run_import(repo, SCHOOL, files, commit=True)
    assert report.committed, report.issues
    assert roster_service.load_roster(repo, SCHOOL).teachers[0].full_name == "Hédi Ben Salah"


def test_arabic_headers_and_values(repo):
    content = book(**{
        "الأساتذة": [["الاسم واللقب", "الصفة"], ["محمد الطرابلسي", "متعاقد"]],
        "القاعات": [["القاعة", "النوع", "طاقة الاستيعاب"], ["قاعة 1", "قاعة", 30]],
        "الأقسام": [["القسم", "عدد التلاميذ"], ["أولى 1", 28]],
        "الحصص": [["القسم", "المادة", "الأستاذ", "الحصص في الأسبوع"], ["أولى 1", "العربية", "محمد الطرابلسي", 3]],
    })
    report = run_import(repo, SCHOOL, [("a.xlsx", content)], commit=True)
    assert report.committed, report.issues


def test_reimport_keeps_ids_and_reports_changes(seeded):
    before = roster_service.load_roster(seeded, SCHOOL)
    report = run_import(seeded, SCHOOL, [("r.xlsx", write_workbook(roster_rows(before)))], commit=True)
    assert report.committed, report.issues
    assert all(sum(c.values()) == 0 for c in report.changes.values())
    after = roster_service.load_roster(seeded, SCHOOL)
    assert {r.id for r in after.requirements} == {r.id for r in before.requirements}


def test_replace_refuses_a_partial_upload(seeded):
    partial = book(Salles=[["salle", "capacité"], ["Nouvelle", 20]])
    report = run_import(seeded, SCHOOL, [("s.xlsx", partial)], replace=True, commit=True)
    assert not report.committed and "INCOMPLETE_REPLACE" in codes(report)
    merged = run_import(seeded, SCHOOL, [("s.xlsx", partial)], replace=False, commit=True)
    assert merged.committed and merged.changes["rooms"] == {"added": 1, "updated": 0, "removed": 0}


@pytest.mark.parametrize("classes", [1, 12, 36])
def test_demo_workbooks_import_cleanly(repo, classes):
    report = run_import(repo, SCHOOL, [("d.xlsx", write_workbook(roster_rows(generate(classes))))], commit=True)
    assert report.committed and report.issues == [], report.issues


def test_unreadable_and_unsupported_files(repo):
    report = run_import(repo, SCHOOL, [("bad.xlsx", b"not a zip"), ("notes.docx", b"x")])
    assert {"UNREADABLE_FILE", "UNSUPPORTED_FILE"} <= codes(report)


def test_template_is_empty_and_formulas_stay_text():
    blank = load_workbook(io.BytesIO(write_workbook()))
    assert blank.sheetnames == ["Teachers", "Rooms", "Classes", "Lessons", "Instructions"]
    roster = generate(1)
    roster.rooms[0].name = "=HYPERLINK('x')"
    filled = load_workbook(io.BytesIO(write_workbook(roster_rows(roster))))
    assert filled["Rooms"]["A2"].data_type == "s"
