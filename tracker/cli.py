"""Menu-driven command line interface."""
from __future__ import annotations

from pathlib import Path

from . import analysis, charts
from .manager import TaskManager, TaskNotFoundError
from .models import (
    CATEGORIES,
    IMPORTANCE_LABELS,
    PRIORITIES,
    STATUSES,
    ValidationError,
    validate_category,
    validate_date,
    validate_hours,
    validate_importance,
    validate_priority,
    validate_status,
    validate_title,
)
from .storage import StorageError

CANCEL = ":q"

MENU = """
========== TaskFlow ==========
1. Add task
2. Update task
3. Mark task completed
4. Delete task
5. Search tasks
6. Display all tasks
7. Productivity analysis
8. Generate charts
0. Exit"""


class Cancelled(Exception):
    """The user typed :q to leave the current operation."""


def ask(prompt: str) -> str:
    text = input(prompt).strip()
    if text.lower() == CANCEL:
        raise Cancelled
    return text


def ask_valid(prompt, validator, optional=False):
    """Repeat the question until the answer is valid."""
    while True:
        text = ask(prompt)
        if optional and not text:
            return None
        try:
            return validator(text)
        except ValidationError as error:
            print(f"  Error: {error}")


def format_table(tasks, today) -> str:
    if not tasks:
        return "No tasks found."
    header = (f"{'ID':>3}  {'Title':<32} {'Category':<9} {'Priority':<8} "
              f"{'Status':<11} {'Due':<10} {'Hours':>5}")
    lines = [header, "-" * len(header)]
    for t in tasks:
        title = t.title if len(t.title) <= 32 else t.title[:29] + "..."
        flag = "  OVERDUE" if t.is_overdue(today) else ""
        lines.append(
            f"{t.id:>3}  {title:<32} {t.category:<9} {t.priority(today):<8} "
            f"{t.status:<11} {t.due_date.isoformat():<10} {t.estimated_hours:>5g}{flag}"
        )
    lines.append(f"{len(tasks)} task(s).")
    return "\n".join(lines)


def format_report(tasks, today) -> str:
    frame = analysis.to_frame(tasks, today)
    if frame.empty:
        return analysis.insights(frame, today)[0]
    names = {
        "total": "Total tasks",
        "completed": "Completed",
        "open": "Open",
        "overdue": "Overdue",
        "completion_rate": "Completion rate (%)",
        "on_time_rate": "On-time completion (%)",
        "avg_days_to_complete": "Average days to complete",
        "hours_completed": "Estimated hours completed",
        "hours_open": "Estimated hours still open",
    }
    values = analysis.metrics(frame)
    lines = [f"PRODUCTIVITY REPORT (as of {today})", "", "Key metrics"]
    for key, label in names.items():
        value = "n/a" if values[key] is None else values[key]
        lines.append(f"  {label:<28}{value}")
    lines += ["", "Summary by category", analysis.category_summary(frame).to_string()]
    trend = analysis.weekly_trend(frame, today)
    trend.index = [f"{week:%Y-%m-%d}" for week in trend.index]
    lines += ["", "Weekly trend (week starting Monday)", trend.to_string()]
    lines += ["", "Insights"]
    lines += [f"  - {text}" for text in analysis.insights(frame, today)]
    return "\n".join(lines)


def add_task(manager: TaskManager) -> None:
    print(f"Add a task (type {CANCEL} at any prompt to cancel)")
    title = ask_valid("Title: ", validate_title)
    category = ask_valid(f"Category ({'/'.join(CATEGORIES)}): ", validate_category)
    scale = ", ".join(f"{k}={v}" for k, v in IMPORTANCE_LABELS.items())
    importance = ask_valid(f"Importance ({scale}): ", validate_importance)

    def future_date(text):
        due = validate_date(text, "Due date")
        if due < manager.today:
            raise ValidationError("Due date of a new task cannot be in the past.")
        return due

    due = ask_valid("Due date (YYYY-MM-DD): ", future_date)
    hours = ask_valid("Estimated hours: ", validate_hours)
    task = manager.add(title, category, importance, due, hours)
    print(f"Added task {task.id} with {task.priority(manager.today)} priority.")


def update_task(manager: TaskManager) -> None:
    task = manager.get(ask("Task ID to update: "))
    print(format_table([task], manager.today))
    print(f"Press Enter to keep a value, or type {CANCEL} to cancel.")

    def new_due_date(text):
        due = validate_date(text, "Due date")
        if due < task.created_on:
            raise ValidationError(f"Due date cannot be before {task.created_on}.")
        return due

    fields = (
        ("title", "New title: ", validate_title),
        ("category", f"New category ({'/'.join(CATEGORIES)}): ", validate_category),
        ("importance", "New importance (1-3): ", validate_importance),
        ("due_date", "New due date (YYYY-MM-DD): ", new_due_date),
        ("estimated_hours", "New estimated hours: ", validate_hours),
        ("status", f"New status ({'/'.join(STATUSES)}): ", validate_status),
    )
    changes = {}
    for name, prompt, validator in fields:
        value = ask_valid(prompt, validator, optional=True)
        if value is not None:
            changes[name] = value
    if not changes:
        print("Nothing changed.")
        return
    manager.update(task.id, **changes)
    print(f"Task {task.id} updated.")


def complete_task(manager: TaskManager) -> None:
    task = manager.complete(ask("Task ID to complete: "))
    print(f"Task {task.id} marked as completed on {task.completed_on}.")


def delete_task(manager: TaskManager) -> None:
    task = manager.get(ask("Task ID to delete: "))
    if ask(f"Delete '{task.title}'? (y/n): ").lower() == "y":
        manager.delete(task.id)
        print(f"Task {task.id} deleted.")
    else:
        print("Nothing deleted.")


def search_tasks(manager: TaskManager) -> None:
    print("Leave a filter blank to ignore it.")
    keyword = ask("Keyword in title: ")
    category = ask_valid("Category: ", validate_category, optional=True)
    status = ask_valid("Status: ", validate_status, optional=True)
    priority = ask_valid(f"Priority ({'/'.join(PRIORITIES)}): ", validate_priority, optional=True)
    results = manager.search(keyword, category or "", status or "", priority or "")
    print(format_table(results, manager.today))


def display_tasks(manager: TaskManager) -> None:
    print(format_table(manager.sort(manager.tasks), manager.today))


def show_analysis(manager: TaskManager) -> None:
    print(format_report(manager.tasks, manager.today))


def make_charts(manager: TaskManager, folder: Path) -> None:
    frame = analysis.to_frame(manager.tasks, manager.today)
    try:
        paths = charts.create_all(frame, manager.today, folder)
    except OSError as error:
        print(f"Error: could not save charts: {error}")
        return
    if not paths:
        print("No tasks to chart yet.")
    for path in paths:
        print(f"Saved {path}")


def run(manager: TaskManager, chart_folder: Path) -> None:
    actions = {
        "1": add_task,
        "2": update_task,
        "3": complete_task,
        "4": delete_task,
        "5": search_tasks,
        "6": display_tasks,
        "7": show_analysis,
        "8": lambda m: make_charts(m, chart_folder),
    }
    while True:
        try:
            print(MENU)
            choice = input("Choose an option: ").strip()
            if choice == "0":
                break
            if choice not in actions:
                print("Error: please enter a number from 0 to 8.")
                continue
            actions[choice](manager)
        except Cancelled:
            print("Cancelled.")
        except (ValidationError, TaskNotFoundError, StorageError) as error:
            print(f"Error: {error}")
        except UnicodeError:
            print("Error: that text contains characters that cannot be read.")
        except (KeyboardInterrupt, EOFError):
            print()
            break
    print("Goodbye.")
