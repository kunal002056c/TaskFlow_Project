"""Task fields, categories, validation and priority rules."""
from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass
from datetime import date
from typing import Optional

CATEGORIES = ("Study", "Work", "Personal", "Health", "Finance", "Other")
STATUSES = ("Pending", "In Progress", "Completed")
PRIORITIES = ("High", "Medium", "Low")
IMPORTANCE_LABELS = {1: "Low", 2: "Normal", 3: "Critical"}

TITLE_MIN, TITLE_MAX = 3, 60
HOURS_MAX = 100.0
YEAR_MIN, YEAR_MAX = 2000, 2100


class ValidationError(ValueError):
    """Raised when a task value breaks a rule."""


def validate_title(value) -> str:
    if not isinstance(value, str):
        raise ValidationError("Title must be text.")
    title = value.strip()
    if not TITLE_MIN <= len(title) <= TITLE_MAX:
        raise ValidationError(f"Title must be {TITLE_MIN}-{TITLE_MAX} characters long.")
    if not title.isprintable():
        raise ValidationError("Title must not contain control characters.")
    return title


def _validate_choice(value, choices, name) -> str:
    text = str(value).strip().lower()
    for choice in choices:
        if choice.lower() == text:
            return choice
    raise ValidationError(f"{name} must be one of: {', '.join(choices)}.")


def validate_category(value) -> str:
    return _validate_choice(value, CATEGORIES, "Category")


def validate_status(value) -> str:
    return _validate_choice(value, STATUSES, "Status")


def validate_priority(value) -> str:
    return _validate_choice(value, PRIORITIES, "Priority")


def validate_importance(value) -> int:
    text = str(value).strip()
    if text not in ("1", "2", "3"):
        raise ValidationError("Importance must be 1 (Low), 2 (Normal) or 3 (Critical).")
    return int(text)


def validate_hours(value) -> float:
    message = f"Estimated hours must be a number above 0 and at most {HOURS_MAX:g}."
    if isinstance(value, bool):
        raise ValidationError(message)
    try:
        hours = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValidationError(message) from None
    if not math.isfinite(hours) or not 0 < hours <= HOURS_MAX:
        raise ValidationError(message)
    return hours


def validate_date(value, name="Date") -> date:
    """Accept a date object or a strict YYYY-MM-DD string."""
    if isinstance(value, date):
        parsed = value
    else:
        text = str(value).strip()
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
            raise ValidationError(f"{name} must be written as YYYY-MM-DD.")
        try:
            parsed = date.fromisoformat(text)
        except ValueError:
            raise ValidationError(f"{name} is not a real calendar date.") from None
    if not YEAR_MIN <= parsed.year <= YEAR_MAX:
        raise ValidationError(f"{name} year must be between {YEAR_MIN} and {YEAR_MAX}.")
    return parsed


def priority_for(importance: int, due_date: date, reference: date) -> str:
    """Priority rule: score = importance (1-3) + urgency (1-3).

    Urgency is 3 if due within 2 days (or overdue), 2 if due within 7 days,
    otherwise 1.  Score 5-6 is High, 4 is Medium, 2-3 is Low.
    """
    days_left = (due_date - reference).days
    urgency = 3 if days_left <= 2 else 2 if days_left <= 7 else 1
    score = importance + urgency
    if score >= 5:
        return "High"
    return "Medium" if score == 4 else "Low"


@dataclass
class Task:
    """One task record. All values are validated when the object is created."""

    id: int
    title: str
    category: str
    importance: int
    due_date: date
    estimated_hours: float
    created_on: date
    status: str = "Pending"
    completed_on: Optional[date] = None

    def __post_init__(self):
        if type(self.id) is not int or self.id < 1:
            raise ValidationError("Task ID must be a positive whole number.")
        self.title = validate_title(self.title)
        self.category = validate_category(self.category)
        self.importance = validate_importance(self.importance)
        self.estimated_hours = validate_hours(self.estimated_hours)
        self.status = validate_status(self.status)
        self.created_on = validate_date(self.created_on, "Created date")
        self.due_date = validate_date(self.due_date, "Due date")
        if self.due_date < self.created_on:
            raise ValidationError(
                f"Due date cannot be before the created date ({self.created_on})."
            )
        if self.status == "Completed":
            if self.completed_on is None:
                raise ValidationError("A completed task needs a completion date.")
            self.completed_on = validate_date(self.completed_on, "Completion date")
            if self.completed_on < self.created_on:
                raise ValidationError("Completion date cannot be before the created date.")
        elif self.completed_on is not None:
            raise ValidationError("Only completed tasks can have a completion date.")

    def priority(self, today: date) -> str:
        """Completed tasks keep the priority they had on the day they were done."""
        return priority_for(self.importance, self.due_date, self.completed_on or today)

    def is_overdue(self, today: date) -> bool:
        return self.status != "Completed" and self.due_date < today

    def to_dict(self) -> dict:
        record = asdict(self)
        for key in ("due_date", "created_on", "completed_on"):
            record[key] = record[key].isoformat() if record[key] else None
        return record

    @classmethod
    def from_dict(cls, record) -> "Task":
        if not isinstance(record, dict):
            raise ValidationError("Each task record must be a JSON object.")
        try:
            return cls(**record)
        except TypeError:
            raise ValidationError("Task record has missing or unknown fields.") from None
