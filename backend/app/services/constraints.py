"""Constraint rules, presets and soft-objective weights per school and schedule mode."""

from __future__ import annotations

import uuid

from pydantic import ValidationError

from app.constraints.catalog import Rule, RuleSource
from app.constraints.describe import Names, describe
from app.constraints.presets import DEFAULT_WEIGHTS, RULE_PRESETS
from app.constraints.validation import reference_errors
from app.core.errors import NotFoundError, ValidationFailed
from app.domain.models import ScheduleMode, Weights
from app.repositories.base import Repository
from app.services import roster as roster_service
from app.services import slots as slot_service


def parse_rule(data: dict) -> Rule:
    try:
        return Rule.model_validate(data)
    except ValidationError as exc:
        messages = [
            f"{'.'.join(map(str, e['loc'])) or 'rule'}: {e['msg'].removeprefix('Value error, ')}" for e in exc.errors()
        ]
        raise ValidationFailed("; ".join(messages)) from exc


def load_rules(repo: Repository, school_id: str) -> list[Rule]:
    return [Rule.model_validate(r) for r in repo.list("rules", school_id)]


def stale_reasons(repo: Repository, school_id: str, rules: list[Rule]) -> dict[str, list[str]]:
    """Rules pointing at things that no longer exist."""
    roster = roster_service.load_roster(repo, school_id)
    result = {}
    for rule in rules:
        errors = reference_errors(rule, roster)
        if errors:
            result[rule.id] = errors
    return result


def list_rules(repo: Repository, school_id: str) -> list[dict]:
    roster = roster_service.load_roster(repo, school_id)
    names = Names(roster)
    return [
        {
            **rule.model_dump(mode="json"),
            "description": describe(rule, names),
            "problems": reference_errors(rule, roster),
        }
        for rule in load_rules(repo, school_id)
    ]


def check_rule(repo: Repository, school_id: str, rule: Rule) -> None:
    roster = roster_service.load_roster(repo, school_id)
    modes = [rule.mode] if rule.mode else [ScheduleMode.STANDARD]
    errors = []
    for mode in modes:
        errors += reference_errors(rule, roster, slot_service.grid_for(repo, school_id, mode))
    if errors:
        raise ValidationFailed("; ".join(errors))


def save_rule(repo: Repository, school_id: str, rule: Rule) -> dict:
    stored = rule.model_dump(mode="json")
    repo.save("rules", school_id, stored)
    return stored


def create_rule(repo: Repository, school_id: str, data: dict, source: RuleSource = RuleSource.UI) -> dict:
    rule = parse_rule({**data, "id": str(uuid.uuid4()), "source": source})
    with repo.transaction():
        repo.get_school(school_id)
        check_rule(repo, school_id, rule)
        for existing in load_rules(repo, school_id):
            same = (existing.type, existing.mode, existing.is_hard, existing.params, existing.enabled)
            if same == (rule.type, rule.mode, rule.is_hard, rule.params, True):
                return existing.model_dump(mode="json")  # idempotent
        return save_rule(repo, school_id, rule)


def update_rule(repo: Repository, school_id: str, rule_id: str, changes: dict) -> dict:
    with repo.transaction():
        current = repo.get("rules", school_id, rule_id)
        if current is None:
            raise NotFoundError("Rule not found.")
        allowed = {k: v for k, v in changes.items() if k in ("mode", "is_hard", "weight", "enabled", "note", "params")}
        rule = parse_rule({**current, **allowed})
        if rule.enabled:
            check_rule(repo, school_id, rule)
        return save_rule(repo, school_id, rule)


def delete_rule(repo: Repository, school_id: str, rule_id: str) -> None:
    if not repo.delete("rules", school_id, rule_id):
        raise NotFoundError("Rule not found.")


def apply_preset(repo: Repository, school_id: str, key: str) -> list[dict]:
    preset = RULE_PRESETS.get(key)
    if preset is None:
        raise NotFoundError("Unknown preset.")
    with repo.transaction():
        return [
            create_rule(repo, school_id, {**rule, "note": preset["label"]}, RuleSource.PRESET)
            for rule in preset["rules"]
        ]


def get_weights(repo: Repository, school_id: str, mode: ScheduleMode) -> Weights:
    stored = repo.get_weights(school_id, mode.value)
    return Weights.model_validate(stored) if stored else DEFAULT_WEIGHTS[mode]


def save_weights(repo: Repository, school_id: str, mode: ScheduleMode, weights: Weights) -> Weights:
    with repo.transaction():
        repo.get_school(school_id)
        repo.save_weights(school_id, mode.value, weights.model_dump())
    return weights
