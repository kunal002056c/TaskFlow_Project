"""Task operations: add, update, delete, search and list."""
from __future__ import annotations

from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Optional

from . import storage
from .models import (
    PRIORITIES,
    Task,
    ValidationError,
    validate_category,
    validate_date,
    validate_priority,
    validate_status,
)

EDITABLE = ("title", "category", "importance", "due_date", "estimated_hours", "status")


class TaskNotFoundError(LookupError):
    """Raised when no task has the requested ID."""


class TaskManager:
    def __init__(self, path: Path, today: Optional[date] = None):
        self.path = Path(path)
        self.today = today or date.today()
        self.tasks, self.next_id = storage.load(self.path)

    def _commit(self, tasks: list[Task], next_id: int) -> None:
        """Save first; change the in-memory list only if saving worked."""
        storage.save(self.path, tasks, next_id)
        self.tasks, self.next_id = tasks, next_id

    def get(self, task_id) -> Task:
        text = str(task_id).strip()
        for task in self.tasks:
            if str(task.id) == text:
                return task
        raise TaskNotFoundError(f"No task with ID '{text}'.")

    def add(self, title, category, importance, due_date, estimated_hours) -> Task:
        due = validate_date(due_date, "Due date")
        if due < self.today:
            raise ValidationError("Due date of a new task cannot be in the past.")
        task = Task(
            id=self.next_id,
            title=title,
            category=category,
            importance=importance,
            due_date=due,
            estimated_hours=estimated_hours,
            created_on=self.today,
        )
        self._commit(self.tasks + [task], self.next_id + 1)
        return task

    def update(self, task_id, **changes) -> Task:
        old = self.get(task_id)
        unknown = set(changes) - set(EDITABLE)
        if unknown:
            raise ValidationError(f"Cannot edit: {', '.join(sorted(unknown))}.")
        if "status" in changes:
            status = validate_status(changes["status"])
            changes["status"] = status
            if status != "Completed":
                changes["completed_on"] = None
            elif old.status != "Completed":
                changes["completed_on"] = self.today
        # replace() builds a new Task, so every rule is checked again.
        new = replace(old, **changes)
        self._commit([new if t.id == old.id else t for t in self.tasks], self.next_id)
        return new

    def complete(self, task_id) -> Task:
        if self.get(task_id).status == "Completed":
            raise ValidationError("This task is already completed.")
        return self.update(task_id, status="Completed")

    def delete(self, task_id) -> Task:
        task = self.get(task_id)
        self._commit([t for t in self.tasks if t.id != task.id], self.next_id)
        return task

    def search(self, keyword="", category="", status="", priority="") -> list[Task]:
        """Every filter that is given must match. Blank filters are ignored."""
        keyword = keyword.strip().lower()
        category = validate_category(category) if category.strip() else ""
        status = validate_status(status) if status.strip() else ""
        priority = validate_priority(priority) if priority.strip() else ""
        return self.sort(
            t
            for t in self.tasks
            if keyword in t.title.lower()
            and (not category or t.category == category)
            and (not status or t.status == status)
            and (not priority or t.priority(self.today) == priority)
        )

    def sort(self, tasks) -> list[Task]:
        """Open tasks first, then by priority, due date and ID."""
        return sorted(
            tasks,
            key=lambda t: (
                t.status == "Completed",
                PRIORITIES.index(t.priority(self.today)),
                t.due_date,
                t.id,
            ),
        )
