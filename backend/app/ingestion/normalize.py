"""Turns messy spreadsheet headers and values (French, English or Arabic) into the
canonical vocabulary. All alias tables live here."""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Any, Optional

from app.domain.models import EmploymentType, RoomType, ScheduleMode, Subgroup


def fold(value: Any) -> str:
    """Accent-, case- and punctuation-insensitive key (keeps Arabic letters)."""
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[\W_]+", "", text.casefold())


def _table(mapping: dict) -> dict:
    """alias -> canonical key. The canonical value itself is always accepted."""
    return {
        fold(alias): key
        for key, aliases in mapping.items()
        for alias in [getattr(key, "value", key), *aliases]
    }


def _lookup(table: dict, value: str):
    wanted = fold(value)
    for alias, key in table.items():
        if alias == wanted:
            return key
    return None


SHEETS = _table({
    "teachers": ["teacher", "enseignants", "enseignant", "professeurs", "profs", "الأساتذة", "أساتذة", "المدرسين"],
    "rooms": ["room", "salles", "salle", "القاعات", "قاعات"],
    "classes": ["class", "classes_and_groups", "groups", "classes et groupes", "groupes", "الأقسام", "أقسام"],
    "requirements": ["lessons", "cours", "affectations", "services", "enseignements", "repartition", "الحصص", "حصص"],
})

COLUMNS: dict[str, dict] = {
    "teachers": _table({
        "code": ["id", "matricule", "teacher code", "code enseignant", "cin", "الرمز"],
        "full_name": ["name", "teacher", "teacher name", "nom", "nom et prénom", "nom complet", "enseignant",
                      "professeur", "الاسم", "الاسم واللقب", "الأستاذ"],
        "employment_type": ["type", "contract", "statut", "situation", "contrat", "الصفة"],
        "max_weekly_slots": ["max weekly hours", "weekly hours", "max heures semaine", "heures max",
                             "max heures par semaine", "volume horaire", "الساعات الأسبوعية"],
        "max_daily_slots": ["max daily hours", "max heures jour", "max heures par jour", "الساعات اليومية"],
        "max_gaps_per_day": ["max gaps", "heures creuses max", "max heures creuses", "trous max"],
    }),
    "rooms": _table({
        "name": ["room", "room name", "salle", "nom", "nom de la salle", "القاعة"],
        "room_type": ["type", "type de salle", "nature", "النوع"],
        "capacity": ["capacité", "places", "nombre de places", "effectif max", "طاقة الاستيعاب"],
        "subject": ["dedicated subject", "matière", "réservée à", "المادة"],
        "max_parallel_classes": ["parallel classes", "classes at once", "classes simultanées",
                                 "classes en parallèle", "الأقسام في نفس الوقت"],
    }),
    "classes": _table({
        "class_name": ["class", "classe", "nom de la classe", "name", "nom", "القسم"],
        "grade_level": ["grade", "level", "niveau", "année", "المستوى"],
        "track": ["section", "filière", "stream", "spécialité", "الشعبة"],
        "subgroup": ["group", "groupe", "sous-groupe", "الفوج"],
        "student_count": ["students", "effectif", "nombre d'élèves", "nb élèves", "size", "عدد التلاميذ"],
    }),
    "requirements": _table({
        "class_name": ["class", "classe", "القسم"],
        "subgroup": ["group", "groupe", "sous-groupe", "الفوج"],
        "subject_name": ["subject", "matière", "discipline", "المادة"],
        "teacher": ["teacher name", "teacher code", "enseignant", "professeur", "prof", "الأستاذ"],
        "required_room_type": ["room type", "type de salle", "salle", "نوع القاعة"],
        "sessions_per_week": ["sessions", "per week", "séances", "séances par semaine", "nb séances",
                              "fréquence", "الحصص في الأسبوع"],
        "duration_slots": ["duration", "durée", "heures par séance", "durée séance", "المدة"],
        "heavy_subject": ["heavy", "matière principale", "matière lourde", "principale", "مادة أساسية"],
        "mode": ["schedule mode", "période"],
        "fortnightly": ["quinzaine", "par quinzaine", "alternance", "every two weeks"],
        "pair_label": ["pair", "binôme", "lab pair"],
    }),
}

REQUIRED_COLUMNS = {
    "teachers": ["full_name"],
    "rooms": ["name"],
    "classes": ["class_name", "student_count"],
    "requirements": ["class_name", "subject_name", "teacher"],
}

_EMPLOYMENT = _table({
    EmploymentType.FULL_TIME: ["full time", "full-time", "titulaire", "permanent", "plein temps", "temps plein", "قار"],
    EmploymentType.VACATAIRE_PART_TIME: ["vacataire", "part time", "part-time", "temps partiel", "contractuel",
                                         "vacation", "متعاقد", "عرضي"],
})

_ROOM_TYPES = _table({
    RoomType.STANDARD: ["salle", "classroom", "salle de classe", "ordinaire", "normale", "cours", "قاعة"],
    RoomType.LAB_PHYSICS: ["lab physics", "physics lab", "labo physique", "laboratoire physique",
                           "laboratoire", "labo", "lab", "مخبر", "مخبر الفيزياء"],
    RoomType.LAB_SCIENCE: ["lab science", "science lab", "labo sciences", "labo svt", "laboratoire svt",
                           "مخبر العلوم"],
    RoomType.LAB_TECH: ["lab tech", "labo technologie", "atelier technologie", "مخبر التكنولوجيا"],
    RoomType.LAB_INFO: ["lab info", "labo info", "salle info", "salle informatique", "labo informatique",
                        "computer lab", "informatique", "مخبر الإعلامية", "قاعة الإعلامية"],
    RoomType.GYM: ["gym", "gymnase", "sport", "terrain", "salle de sport", "قاعة الرياضة", "ملعب"],
})

_SUBGROUPS = _table({
    Subgroup.FULL: ["classe entière", "entière", "whole", "all", "complet", "كامل"],
    Subgroup.GRP_A: ["a", "groupe a", "group a", "g1", "groupe 1", "grp1", "الفوج أ", "أ", "الفوج 1"],
    Subgroup.GRP_B: ["b", "groupe b", "group b", "g2", "groupe 2", "grp2", "الفوج ب", "ب", "الفوج 2"],
})

_MODES = _table({
    ScheduleMode.STANDARD: ["normal", "standard week"],
    ScheduleMode.RAMADAN: ["رمضان"],
    ScheduleMode.EXAM: ["examen", "examens", "devoir", "devoirs", "synthèse", "exam week", "امتحانات"],
})

_TRUE = {fold(v) for v in ["1", "true", "yes", "y", "oui", "o", "x", "vrai", "نعم"]}
_FALSE = {fold(v) for v in ["0", "false", "no", "n", "non", "faux", "لا"]}


def sheet_kind(name: str) -> Optional[str]:
    return _lookup(SHEETS, name)


def column_key(kind: str, header: Any) -> Optional[str]:
    return COLUMNS[kind].get(fold(header))


def text(value: Any) -> str:
    """Cell value as clean text; empty cells (None/NaN) become ""."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return re.sub(r"\s+", " ", str(value)).strip()


def integer(value: Any) -> Optional[int]:
    """None when empty; raises ValueError when it is not a whole number."""
    raw = text(value)
    if not raw:
        return None
    match = re.fullmatch(r"(\d+)(?:[.,]0+)?\s*(?:h|heures?|places?|élèves)?", raw, flags=re.IGNORECASE)
    if not match:
        raise ValueError(f"'{raw}' is not a whole number")
    return int(match.group(1))


def boolean(value: Any) -> Optional[bool]:
    raw = fold(text(value))
    if not raw:
        return None
    if raw in _TRUE:
        return True
    if raw in _FALSE:
        return False
    raise ValueError(f"'{text(value)}' is not yes/no")


def employment_type(value: str) -> Optional[EmploymentType]:
    return _lookup(_EMPLOYMENT, value)


def room_type(value: str) -> Optional[RoomType]:
    return _lookup(_ROOM_TYPES, value)


def subgroup(value: str) -> Optional[Subgroup]:
    return _lookup(_SUBGROUPS, value) if value else Subgroup.FULL


def schedule_mode(value: str) -> Optional[ScheduleMode]:
    return _lookup(_MODES, value)
