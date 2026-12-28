from typing import Protocol

from app.engine.context import BuildContext


class ConstraintModule(Protocol):
    """One self-contained family of constraints or penalties. Add a new rule to the
    engine by writing a module and listing it in modules/__init__.py."""

    name: str

    def apply(self, ctx: BuildContext) -> None: ...
