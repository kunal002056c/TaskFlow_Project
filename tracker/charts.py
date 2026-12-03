"""Labelled Matplotlib charts saved as PNG files."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # draw straight to files; no window needed
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

from . import analysis

BLUE, ORANGE, GREEN, RED = "#2f6db5", "#e08a1e", "#2e8b57", "#c0392b"


def _finish(figure, axes, title, xlabel, ylabel, path: Path) -> Path:
    axes.set_title(title)
    axes.set_xlabel(xlabel)
    axes.set_ylabel(ylabel)
    axes.yaxis.set_major_locator(MaxNLocator(integer=True))
    axes.margins(y=0.18)
    axes.set_ylim(bottom=0)
    figure.tight_layout()
    figure.savefig(path, dpi=150)
    plt.close(figure)
    return path


def _bar_chart(counts, colors, title, xlabel, path) -> Path:
    figure, axes = plt.subplots(figsize=(8, 4.5))
    bars = axes.bar(list(counts.index), list(counts.values), color=colors)
    axes.bar_label(bars, padding=2)
    return _finish(figure, axes, title, xlabel, "Number of tasks", path)


def create_all(frame, today: date, folder: Path) -> list[Path]:
    """Create the four charts. Returns an empty list when there are no tasks."""
    if frame.empty:
        return []
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = f"(as of {today})"

    paths = [
        _bar_chart(analysis.status_counts(frame), [ORANGE, BLUE, GREEN],
                   f"Tasks by status {stamp}", "Status", folder / "status.png")
    ]

    table = analysis.category_summary(frame)
    figure, axes = plt.subplots(figsize=(8, 4.5))
    positions = range(len(table))
    for offset, column, color, label in (
        (-0.2, "tasks", BLUE, "All tasks"),
        (0.2, "completed", GREEN, "Completed"),
    ):
        bars = axes.bar([p + offset for p in positions], table[column], 0.4,
                        color=color, label=label)
        axes.bar_label(bars, padding=2)
    axes.set_xticks(list(positions), list(table.index))
    axes.legend()
    paths.append(_finish(figure, axes, f"Completion by category {stamp}", "Category",
                         "Number of tasks", folder / "category.png"))

    trend = analysis.weekly_trend(frame, today)
    figure, axes = plt.subplots(figsize=(8, 4.5))
    labels = [week.strftime("%d %b %y") for week in trend.index]
    positions = list(range(len(trend)))
    axes.plot(positions, trend["created"], marker="o", color=BLUE, label="Created")
    axes.plot(positions, trend["completed"], marker="s", color=GREEN, label="Completed")
    step = max(1, len(labels) // 10)  # keep the axis readable for long histories
    axes.set_xticks(positions[::step], labels[::step], rotation=45, ha="right")
    axes.legend()
    paths.append(_finish(figure, axes, f"Weekly task completion trend {stamp}",
                         "Week starting (current week may be partial)",
                         "Number of tasks", folder / "weekly_trend.png"))

    paths.append(
        _bar_chart(analysis.open_priority_counts(frame), [RED, ORANGE, BLUE],
                   f"Open tasks by priority {stamp}", "Priority", folder / "priority.png")
    )
    return paths
