"""Writes the demo workbooks into ../samples:

    python -m scripts.make_sample_data
"""

import io
from pathlib import Path

from openpyxl import load_workbook

from app.demo.generator import generate
from app.ingestion.workbook import roster_rows, write_workbook

OUTPUT = Path(__file__).resolve().parents[2] / "samples"


def messy(clean: bytes) -> bytes:
    """The clean dataset with the mistakes real school spreadsheets contain."""
    book = load_workbook(io.BytesIO(clean))
    lessons, rooms, teachers = book["Lessons"], book["Rooms"], book["Teachers"]
    lessons["D2"] = "Prof. Inconnu"  # unknown teacher
    lessons["E3"] = "Labo Chimie"  # room type that does not exist
    lessons["F4"] = "quatre"  # text where a number belongs
    lessons["A5"] = "2ème Sc 9"  # unknown class
    lessons["G6"] = 3  # sessions cannot last three slots
    rooms["C2"] = None  # missing capacity
    teachers["D3"] = 2  # impossible weekly maximum
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def main() -> None:
    OUTPUT.mkdir(exist_ok=True)
    for classes, name in ((12, "demo-lycee-12-classes.xlsx"), (24, "demo-lycee-24-classes.xlsx")):
        (OUTPUT / name).write_bytes(write_workbook(roster_rows(generate(classes))))
    (OUTPUT / "demo-with-errors.xlsx").write_bytes(messy((OUTPUT / "demo-lycee-12-classes.xlsx").read_bytes()))
    (OUTPUT / "blank-template.xlsx").write_bytes(write_workbook())
    print(f"Wrote {len(list(OUTPUT.glob('*.xlsx')))} workbooks to {OUTPUT}")


if __name__ == "__main__":
    main()
