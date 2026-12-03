"""Productivity analysis with Pandas."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from .models import CATEGORIES, PRIORITIES, STATUSES, Task

COLUMNS = [
    "id", "title", "category", "importance", "due_date", "estimated_hours",
    "created_on", "status", "completed_on", "priority", "overdue",
]


def to_frame(tasks: list[Task], today: date) -> pd.DataFrame:
    rows = [
        {**t.to_dict(), "priority": t.priority(today), "overdue": t.is_overdue(today)}
        for t in tasks
    ]
    frame = pd.DataFrame(rows, columns=COLUMNS)
    for column in ("due_date", "created_on", "completed_on"):
        frame[column] = pd.to_datetime(frame[column], format="%Y-%m-%d")
    frame["overdue"] = frame["overdue"].astype(bool)
    frame["estimated_hours"] = frame["estimated_hours"].astype(float)
    return frame


def _percent(part: int, whole: int):
    return round(100 * part / whole, 1) if whole else None


def metrics(frame: pd.DataFrame) -> dict:
    """Headline numbers. A value is None when there is no data to compute it."""
    done = frame[frame["status"] == "Completed"]
    open_tasks = frame[frame["status"] != "Completed"]
    on_time = int((done["completed_on"] <= done["due_date"]).sum())
    days = (done["completed_on"] - done["created_on"]).dt.days
    return {
        "total": len(frame),
        "completed": len(done),
        "open": len(open_tasks),
        "overdue": int(frame["overdue"].sum()),
        "completion_rate": _percent(len(done), len(frame)),
        "on_time_rate": _percent(on_time, len(done)),
        "avg_days_to_complete": round(float(days.mean()), 1) if len(done) else None,
        "hours_completed": round(float(done["estimated_hours"].sum()), 1),
        "hours_open": round(float(open_tasks["estimated_hours"].sum()), 1),
    }


def category_summary(frame: pd.DataFrame) -> pd.DataFrame:
    data = frame.assign(done=frame["status"] == "Completed")
    table = data.groupby("category").agg(
        tasks=("id", "count"),
        completed=("done", "sum"),
        overdue=("overdue", "sum"),
        hours=("estimated_hours", "sum"),
    )
    table = table.reindex([c for c in CATEGORIES if c in table.index])
    table[["tasks", "completed", "overdue"]] = table[["tasks", "completed", "overdue"]].astype(int)
    table["completion_%"] = (100 * table["completed"] / table["tasks"]).astype(float).round(1)
    return table


def status_counts(frame: pd.DataFrame) -> pd.Series:
    return frame["status"].value_counts().reindex(list(STATUSES), fill_value=0)


def open_priority_counts(frame: pd.DataFrame) -> pd.Series:
    open_tasks = frame[frame["status"] != "Completed"]
    return open_tasks["priority"].value_counts().reindex(list(PRIORITIES), fill_value=0)


def weekly_trend(frame: pd.DataFrame, today: date) -> pd.DataFrame:
    """Tasks created and completed per week (weeks start on Monday)."""
    if frame.empty:
        return pd.DataFrame(columns=["created", "completed"])

    def week_start(series: pd.Series) -> pd.Series:
        return series - pd.to_timedelta(series.dt.weekday, unit="D")

    created = week_start(frame["created_on"]).value_counts()
    completed = week_start(frame["completed_on"].dropna()).value_counts()
    first = created.index.min()
    this_week = pd.Timestamp(today - timedelta(days=today.weekday()))
    last = max([this_week, created.index.max(), *completed.index])
    weeks = pd.date_range(first, last, freq="7D")
    return pd.DataFrame(
        {
            "created": created.reindex(weeks, fill_value=0),
            "completed": completed.reindex(weeks, fill_value=0),
        },
        index=weeks,
    ).astype(int)


def insights(frame: pd.DataFrame, today: date) -> list[str]:
    """Plain-language observations drawn from the numbers."""
    if frame.empty:
        return ["No tasks yet. Add some tasks to see insights."]
    m = metrics(frame)
    found = [
        f"{m['completed']} of {m['total']} tasks are completed "
        f"({m['completion_rate']}%)."
    ]

    categories = category_summary(frame)
    if len(categories) > 1:
        rates = categories["completion_%"]
        if rates.max() == rates.min():
            found.append(f"All categories have the same completion rate ({rates.max()}%).")
        else:
            for label, value in (("Highest", rates.max()), ("Lowest", rates.min())):
                names = ", ".join(
                    f"{name} ({row.completed:.0f} of {row.tasks:.0f})"
                    for name, row in categories[rates == value].iterrows()
                )
                found.append(f"{label} completion rate: {value}% in {names}.")

    if m["on_time_rate"] is not None:
        found.append(f"{m['on_time_rate']}% of completed tasks were finished by their due date.")

    if m["overdue"]:
        found.append(f"{m['overdue']} open task(s) are overdue and should be handled first.")
    else:
        found.append("No open task is overdue.")

    high = int(open_priority_counts(frame)["High"])
    if high:
        found.append(f"{high} open task(s) are High priority.")

    # Compare the last 28 days only, including today.
    start = pd.Timestamp(today - timedelta(days=27))
    end = pd.Timestamp(today)
    added = int(frame["created_on"].between(start, end).sum())
    finished = int(frame["completed_on"].between(start, end).sum())
    verdict = (
        "the backlog is growing" if added > finished
        else "the backlog is shrinking" if finished > added
        else "the backlog is steady"
    )
    found.append(f"Last 28 days: {added} added, {finished} completed, so {verdict}.")
    return found
