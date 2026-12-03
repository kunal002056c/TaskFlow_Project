"""JSON file storage."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from .models import Task, ValidationError


class StorageError(Exception):
    """Raised when the data file cannot be read or written."""


def load(path: Path) -> tuple[list[Task], int]:
    """Return (tasks, next_id). A missing file means no tasks yet."""
    path = Path(path)
    try:
        with open(path, encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return [], 1
    except OSError as error:
        raise StorageError(f"Cannot read {path}: {error.strerror}.") from error
    except (ValueError, RecursionError) as error:
        raise StorageError(f"{path} is not valid JSON ({error}).") from error

    if not isinstance(data, dict) or not isinstance(data.get("tasks"), list):
        raise StorageError(f"{path} does not contain a task list.")

    tasks, seen = [], set()
    for number, record in enumerate(data["tasks"], start=1):
        try:
            task = Task.from_dict(record)
        except ValidationError as error:
            raise StorageError(f"{path}, record {number}: {error}") from error
        if task.id in seen:
            raise StorageError(f"{path}: task ID {task.id} appears twice.")
        seen.add(task.id)
        tasks.append(task)

    next_id = data.get("next_id")
    lowest_free = max(seen, default=0) + 1
    if type(next_id) is not int or next_id < lowest_free:
        next_id = lowest_free
    return tasks, next_id


def save(path: Path, tasks: list[Task], next_id: int) -> None:
    """Write to a temporary file first, so a failed save never damages the data."""
    path = Path(path)
    data = {"next_id": next_id, "tasks": [task.to_dict() for task in tasks]}
    temp_name = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False
        ) as handle:
            temp_name = handle.name
            json.dump(data, handle, indent=2)
        os.replace(temp_name, path)
    except OSError as error:
        if temp_name and os.path.exists(temp_name):
            os.remove(temp_name)
        raise StorageError(f"Could not save to {path}: {error.strerror}.") from error
