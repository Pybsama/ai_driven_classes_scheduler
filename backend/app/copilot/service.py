"""
propose -> a validated, previewable diff stored as PENDING
approve -> the stored operations are re-validated and applied
Nothing changes the constraint profile without an explicit approval.
"""

from __future__ import annotations

import logging
import uuid

from app.constraints.catalog import Rule, RuleSource, RuleType
from app.constraints.describe import Names, describe
from app.constraints.validation import reference_errors
from app.copilot.providers.gemini import GeminiProvider
from app.copilot.providers.heuristic import HeuristicProvider
from app.copilot.resolver import Unresolved, resolve_target
from app.copilot.schema import AI_RULE_TYPES, CopilotContext, Draft, DraftOperation, Provider
from app.core.config import settings
from app.core.errors import ConflictError, NotFoundError, ServiceUnavailable, ValidationFailed
from app.domain.models import DAY_NAMES, ScheduleMode, Weights
from app.domain.records import Proposal, ProposalState, now
from app.repositories.base import Repository
from app.services import constraints as constraint_service
from app.services import roster as roster_service
from app.services import slots as slot_service

log = logging.getLogger(__name__)
MAX_OPERATIONS = 20


def providers() -> list[Provider]:
    """In order of preference; later ones are fallbacks."""
    choice = settings.copilot_provider
    chain: list[Provider] = []
    if choice in ("auto", "gemini") and settings.gemini_api_key:
        chain.append(GeminiProvider(settings.gemini_api_key, settings.gemini_model))
    if choice in ("auto", "heuristic"):
        chain.append(HeuristicProvider())
    return chain


def build_context(repo: Repository, school_id: str, mode: ScheduleMode) -> CopilotContext:
    roster = roster_service.load_roster(repo, school_id)
    time_slots, _ = slot_service.get_slots(repo, school_id, mode)
    names = Names(roster)
    return CopilotContext(
        teachers=[{"id": t.id, "code": t.code, "name": t.full_name} for t in roster.teachers],
        classes=sorted({g.class_name for g in roster.class_groups}),
        rooms=[{"id": r.id, "name": r.name, "type": r.room_type.value} for r in roster.rooms],
        subjects=sorted({r.subject_name for r in roster.requirements}),
        slots=sorted({f"{s.start_time}-{s.end_time}" for s in time_slots}),
        rules=[{"id": r.id, "description": describe(r, names)} for r in constraint_service.load_rules(repo, school_id)],
        weights=constraint_service.get_weights(repo, school_id, mode).model_dump(),
        mode=mode.value,
    )


def _run_providers(text: str, context: CopilotContext, chain: list[Provider]) -> tuple[Draft, str, list[str]]:
    warnings: list[str] = []
    for provider in chain:
        try:
            return provider.parse(text, context), provider.name, warnings
        except Exception as exc:
            log.warning("Co-pilot provider %s failed: %s", provider.name, exc)
            warnings.append(f"The {provider.name} assistant was unavailable ({type(exc).__name__}).")
    raise ServiceUnavailable("No constraint assistant is available right now.", warnings)


def propose(
    repo: Repository, school_id: str, text: str, mode: ScheduleMode, chain: list[Provider] | None = None
) -> Proposal:
    text = text.strip()
    if not text:
        raise ValidationFailed("Type a request first.")
    context = build_context(repo, school_id, mode)
    # The model call happens outside any database transaction.
    draft, provider, warnings = _run_providers(text, context, chain if chain is not None else providers())

    operations, diff, questions = [], [], [draft.clarification] if draft.clarification else []
    if len(draft.operations) > MAX_OPERATIONS:
        warnings.append(f"Only the first {MAX_OPERATIONS} changes were kept.")
    for item in draft.operations[:MAX_OPERATIONS]:
        try:
            operation, preview = _validate(repo, school_id, item, context, mode, text)
        except (Unresolved, ValidationFailed) as exc:
            questions.append(str(exc))
            continue
        if operation is None:
            warnings.append(preview["description"])
            continue
        operations.append(operation)
        diff.append(preview)

    proposal = Proposal(
        id=str(uuid.uuid4()), mode=mode, request_text=text, provider=provider, operations=operations, diff=diff,
        clarification=" ".join(questions), warnings=warnings,
    )
    with repo.transaction():
        repo.get_school(school_id)
        repo.save("proposals", school_id, proposal.model_dump(mode="json"))
    return proposal


def _validate(repo, school_id, item: DraftOperation, context: CopilotContext, mode: ScheduleMode, text: str):
    """Returns (stored operation, preview). Operation is None when nothing would change."""
    roster = roster_service.load_roster(repo, school_id)
    names = Names(roster)

    if item.action == "REMOVE_RULE":
        record = repo.get("rules", school_id, item.rule_id) if item.rule_id else None
        if record is None:
            raise Unresolved("I could not tell which existing rule to remove.")
        sentence = describe(Rule.model_validate(record), names)
        return ({"action": "REMOVE_RULE", "rule_id": record["id"]},
                {"action": "remove", "description": sentence, "detail": ""})

    if item.action == "SET_WEIGHT":
        weights = constraint_service.get_weights(repo, school_id, mode).model_dump()
        if item.weight_name not in weights or item.weight_value is None:
            raise Unresolved("I could not tell which priority to change.")
        try:
            Weights.model_validate({**weights, item.weight_name: item.weight_value})
        except ValueError as exc:
            raise Unresolved(f"{item.weight_value} is out of range for {item.weight_name}.") from exc
        label = item.weight_name.replace("_", " ")
        preview = {"action": "change", "description": f"Priority “{label}” in {mode.value.title()} week",
                   "detail": f"{weights[item.weight_name]} → {item.weight_value}"}
        return ({"action": "SET_WEIGHT", "mode": mode.value, "name": item.weight_name, "value": item.weight_value},
                preview)

    if item.rule_type not in AI_RULE_TYPES or item.target_type is None:
        raise Unresolved("That request does not match any supported rule type.")
    target_id = None
    if item.target_type != "ALL" and item.target:
        target_id = resolve_target(item.target_type, item.target, context)
    elif item.target_type != "ALL" and item.rule_type in ("BLOCK_TIME", "MIN_FREE_DAYS"):
        raise Unresolved("Which teacher, class, room or subject do you mean?")

    if item.rule_type == "BLOCK_TIME":
        params = {"target_type": item.target_type, "target_id": target_id, "days": item.days,
                  "start_time": item.start_time, "end_time": item.end_time}
    elif item.rule_type == "MIN_FREE_DAYS":
        params = {"target_type": item.target_type, "target_id": target_id, "days_count": item.days_count}
    else:
        params = {"target_type": item.target_type, "target_id": target_id, "max_slots": item.max_slots}

    rule = constraint_service.parse_rule({
        "id": str(uuid.uuid4()), "type": item.rule_type, "mode": None if mode == ScheduleMode.STANDARD else mode,
        "is_hard": item.is_hard, "source": RuleSource.AI, "note": text[:300], "params": params,
    })
    grid = slot_service.grid_for(repo, school_id, mode)
    errors = reference_errors(rule, roster, grid)
    if errors:
        raise Unresolved(" ".join(errors))
    for existing in constraint_service.load_rules(repo, school_id):
        if (existing.enabled and (existing.type, existing.mode, existing.is_hard, existing.params)
                == (rule.type, rule.mode, rule.is_hard, rule.params)):
            return None, {"description": f"Already in place: {describe(rule, names)}"}

    scope = f"{mode.value.title()} week only" if rule.mode else "Applies to every schedule mode"
    detail = scope
    if rule.type == RuleType.BLOCK_TIME:
        positions = grid.positions_overlapping(rule.params["days"], rule.params["start_time"], rule.params["end_time"])
        per_day: dict[int, list] = {}
        for p in sorted(positions):
            slot = grid.slots[p]
            per_day.setdefault(slot.day, []).append(slot)
        parts = [f"{DAY_NAMES[d]} {s[0].start_time}-{s[-1].end_time}" for d, s in per_day.items()]
        detail = f"Affects {len(positions)} slot(s): {', '.join(parts)}. {scope}"
    preview = {"action": "add", "description": describe(rule, names), "detail": detail}
    return {"action": "ADD_RULE", "rule": rule.model_dump(mode="json")}, preview


def list_proposals(repo: Repository, school_id: str, limit: int = 20) -> list[Proposal]:
    records = [Proposal.model_validate(r) for r in repo.list("proposals", school_id)]
    return sorted(records, key=lambda p: p.created_at, reverse=True)[:limit]


def _pending(repo: Repository, school_id: str, proposal_id: str) -> Proposal:
    record = repo.get("proposals", school_id, proposal_id)
    if record is None:
        raise NotFoundError("Proposal not found.")
    proposal = Proposal.model_validate(record)
    if proposal.state != ProposalState.PENDING:
        raise ConflictError(f"This proposal was already {proposal.state.value.lower()}.")
    return proposal


def approve(repo: Repository, school_id: str, proposal_id: str) -> Proposal:
    with repo.transaction():
        proposal = _pending(repo, school_id, proposal_id)
        if not proposal.operations:
            raise ConflictError("This proposal contains no change.")
        for operation in proposal.operations:
            if operation["action"] == "ADD_RULE":
                rule = constraint_service.parse_rule(operation["rule"])
                constraint_service.check_rule(repo, school_id, rule)  # data may have changed since
                constraint_service.save_rule(repo, school_id, rule)
            elif operation["action"] == "REMOVE_RULE":
                constraint_service.delete_rule(repo, school_id, operation["rule_id"])
            else:
                mode = ScheduleMode(operation["mode"])
                weights = constraint_service.get_weights(repo, school_id, mode).model_dump()
                weights[operation["name"]] = operation["value"]
                constraint_service.save_weights(repo, school_id, mode, Weights.model_validate(weights))
        return _decide(repo, school_id, proposal, ProposalState.APPROVED)


def reject(repo: Repository, school_id: str, proposal_id: str) -> Proposal:
    with repo.transaction():
        return _decide(repo, school_id, _pending(repo, school_id, proposal_id), ProposalState.REJECTED)


def _decide(repo, school_id, proposal: Proposal, state: ProposalState) -> Proposal:
    proposal.state = state
    proposal.decided_at = now()
    repo.save("proposals", school_id, proposal.model_dump(mode="json"))
    return proposal
