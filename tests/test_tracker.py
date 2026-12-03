"""Valid, invalid and boundary tests.  Run:  python -m unittest -v"""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from tracker import analysis, charts, cli, storage
from tracker.manager import TaskManager, TaskNotFoundError
from tracker.models import (
    ValidationError, priority_for, validate_category, validate_date,
    validate_hours, validate_importance, validate_title,
)
from tracker.storage import StorageError

TODAY = date(2026, 12, 3)
SAMPLE = Path(__file__).resolve().parent.parent / "data" / "sample_tasks.json"


def in_days(n):
    return TODAY + timedelta(days=n)


class TempCase(unittest.TestCase):
    """Every test works in its own temporary folder."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.path = self.folder / "tasks.json"

    def manager(self):
        return TaskManager(self.path, TODAY)

    def add(self, manager, title="Write report", category="Study",
            importance=2, due=None, hours=2):
        return manager.add(title, category, importance, due or in_days(5), hours)


class ValidInputTests(TempCase):
    def test_add_saves_to_file(self):
        task = self.add(self.manager())
        self.assertEqual(task.id, 1)
        self.assertEqual(self.manager().get(1).title, "Write report")

    def test_input_is_cleaned(self):
        task = self.add(self.manager(), title="  Read book  ", category="sTuDy",
                        importance="3", due="2026-12-10", hours="1.5")
        self.assertEqual((task.title, task.category, task.importance, task.estimated_hours),
                         ("Read book", "Study", 3, 1.5))

    def test_update_and_persist(self):
        manager = self.manager()
        self.add(manager)
        manager.update(1, title="New title", estimated_hours=4)
        self.assertEqual(self.manager().get(1).title, "New title")

    def test_complete_then_reopen(self):
        manager = self.manager()
        self.add(manager)
        self.assertEqual(manager.complete(1).completed_on, TODAY)
        self.assertIsNone(manager.update(1, status="Pending").completed_on)

    def test_delete_does_not_reuse_id(self):
        manager = self.manager()
        self.add(manager)
        manager.delete(1)
        self.assertEqual(self.add(self.manager()).id, 2)

    def test_search_filters_combine(self):
        manager = self.manager()
        self.add(manager, title="Python quiz", category="Study")
        self.add(manager, title="Python demo", category="Work")
        self.assertEqual(len(manager.search("PYTHON")), 2)
        self.assertEqual([t.title for t in manager.search("python", "work")], ["Python demo"])
        self.assertEqual(manager.search("java"), [])


class InvalidInputTests(TempCase):
    def check_rejected(self, function, values):
        for value in values:
            with self.subTest(value=value), self.assertRaises(ValidationError):
                function(value)

    def test_bad_titles(self):
        self.check_rejected(validate_title, ["", "   ", "ab", "x" * 61, "bad\x00title", None])

    def test_bad_category_and_importance(self):
        self.check_rejected(validate_category, ["", "Games", None])
        self.check_rejected(validate_importance, ["", "0", "4", "2.5", "high", True])

    def test_bad_hours(self):
        self.check_rejected(validate_hours,
                            ["", "abc", "0", "-1", "101", "nan", "inf", True, 10**400])

    def test_bad_dates(self):
        self.check_rejected(validate_date, ["", "03-12-2026", "20261203", "2026-13-01",
                                            "2026-02-30", "1999-12-31", "2101-01-01"])

    def test_past_due_date_rejected_and_nothing_saved(self):
        with self.assertRaises(ValidationError):
            self.add(self.manager(), due=in_days(-1))
        self.assertFalse(self.path.exists())

    def test_unknown_id(self):
        manager = self.manager()
        for bad in ("99", "abc", "", "-1"):
            with self.subTest(bad=bad), self.assertRaises(TaskNotFoundError):
                manager.delete(bad)

    def test_failed_update_changes_nothing(self):
        manager = self.manager()
        self.add(manager)
        with self.assertRaises(ValidationError):
            manager.update(1, title="Good title", estimated_hours=-5)
        self.assertEqual(manager.get(1).title, "Write report")
        with self.assertRaises(ValidationError):
            manager.update(1, id=50)

    def test_cannot_complete_twice(self):
        manager = self.manager()
        self.add(manager)
        manager.complete(1)
        with self.assertRaises(ValidationError):
            manager.complete(1)


class BoundaryTests(TempCase):
    def test_title_length_limits(self):
        self.assertEqual(len(validate_title("abc")), 3)
        self.assertEqual(len(validate_title("x" * 60)), 60)

    def test_hour_limits(self):
        self.assertEqual(validate_hours("100"), 100.0)
        self.assertEqual(validate_hours("0.01"), 0.01)

    def test_leap_day(self):
        self.assertEqual(validate_date("2028-02-29"), date(2028, 2, 29))

    def test_due_today_is_allowed_and_not_overdue(self):
        task = self.add(self.manager(), due=TODAY)
        self.assertFalse(task.is_overdue(TODAY))
        self.assertTrue(task.is_overdue(in_days(1)))

    def test_priority_rule_edges(self):
        cases = [(3, 2, "High"), (2, 2, "High"), (1, 2, "Medium"), (3, 3, "High"),
                 (2, 3, "Medium"), (2, 7, "Medium"), (2, 8, "Low"), (3, 8, "Medium"),
                 (1, 7, "Low"), (3, -30, "High")]
        for importance, days, expected in cases:
            with self.subTest(importance=importance, days=days):
                self.assertEqual(priority_for(importance, in_days(days), TODAY), expected)


class FileErrorTests(TempCase):
    def check_load_fails(self, text):
        self.path.write_text(text, encoding="utf-8")
        with self.assertRaises(StorageError):
            self.manager()
        self.assertEqual(self.path.read_text(encoding="utf-8"), text)  # left untouched

    def test_missing_file_means_no_tasks(self):
        self.assertEqual(self.manager().tasks, [])

    def test_damaged_files(self):
        record = {"id": 1, "title": "Valid task", "category": "Work", "importance": 2,
                  "due_date": "2026-12-10", "estimated_hours": 1,
                  "created_on": "2026-12-01"}
        for text in ("", "{not json", "[]", '{"tasks": 5}', '{"tasks": [7]}',
                     '{"tasks": [{"id": 1}]}',
                     json.dumps({"tasks": [record, record]}),
                     json.dumps({"tasks": [{**record, "status": "Completed"}]})):
            with self.subTest(text=text):
                self.check_load_fails(text)

    def test_failed_save_keeps_old_data(self):
        manager = self.manager()
        self.add(manager)
        before = self.path.read_text()
        with mock.patch("tracker.storage.os.replace",
                        side_effect=PermissionError(13, "Permission denied")):
            with self.assertRaises(StorageError):
                self.add(manager, title="Second task")
        self.assertEqual(len(manager.tasks), 1)
        self.assertEqual(self.path.read_text(), before)
        self.assertEqual(list(self.folder.glob("*.tmp")), [])


class AnalysisTests(TempCase):
    def sample_frame(self):
        tasks, _ = storage.load(SAMPLE)
        return analysis.to_frame(tasks, TODAY)

    def test_metrics_match_raw_records(self):
        records = json.loads(SAMPLE.read_text())["tasks"]
        done = [r for r in records if r["status"] == "Completed"]
        on_time = [r for r in done if r["completed_on"] <= r["due_date"]]
        overdue = [r for r in records
                   if r["status"] != "Completed" and r["due_date"] < TODAY.isoformat()]
        result = analysis.metrics(self.sample_frame())
        self.assertEqual(result["total"], len(records))
        self.assertEqual(result["completed"], len(done))
        self.assertEqual(result["overdue"], len(overdue))
        self.assertEqual(result["completion_rate"], round(100 * len(done) / len(records), 1))
        self.assertEqual(result["on_time_rate"], round(100 * len(on_time) / len(done), 1))

    def test_totals_are_consistent(self):
        frame = self.sample_frame()
        trend = analysis.weekly_trend(frame, TODAY)
        self.assertEqual(trend["created"].sum(), len(frame))
        self.assertEqual(trend["completed"].sum(), (frame["status"] == "Completed").sum())
        self.assertEqual(analysis.category_summary(frame)["tasks"].sum(), len(frame))

    def test_empty_data(self):
        frame = analysis.to_frame([], TODAY)
        self.assertIsNone(analysis.metrics(frame)["completion_rate"])
        self.assertTrue(analysis.weekly_trend(frame, TODAY).empty)
        self.assertIn("No tasks", analysis.insights(frame, TODAY)[0])
        self.assertEqual(charts.create_all(frame, TODAY, self.folder), [])

    def test_one_open_task(self):
        manager = self.manager()
        self.add(manager)
        frame = analysis.to_frame(manager.tasks, TODAY)
        self.assertEqual(analysis.metrics(frame)["completion_rate"], 0.0)
        self.assertIsNone(analysis.metrics(frame)["on_time_rate"])
        self.assertEqual(len(charts.create_all(frame, TODAY, self.folder)), 4)

    def test_charts_are_created(self):
        paths = charts.create_all(self.sample_frame(), TODAY, self.folder)
        self.assertEqual(len(paths), 4)
        self.assertTrue(all(p.stat().st_size > 0 for p in paths))


class MenuTests(TempCase):
    def run_menu(self, *answers):
        output = io.StringIO()
        with mock.patch("builtins.input", side_effect=list(answers)), redirect_stdout(output):
            cli.run(self.manager(), self.folder / "charts")
        return output.getvalue()

    def test_add_reprompts_until_valid(self):
        text = self.run_menu("1", "ab", "Valid title", "Games", "Work", "9", "2",
                             "2020-01-01", "2026-12-09", "-3", "2", "0")
        self.assertEqual(text.count("Error:"), 5)
        self.assertIn("Added task 1", text)

    def test_bad_menu_choice_and_unknown_id(self):
        text = self.run_menu("hello", "4", "42", "0")
        self.assertIn("number from 0 to 8", text)
        self.assertIn("No task with ID '42'", text)

    def test_cancel_and_declined_delete(self):
        self.add(self.manager())
        text = self.run_menu("1", ":q", "4", "1", "n", "0")
        self.assertIn("Cancelled.", text)
        self.assertIn("Nothing deleted.", text)
        self.assertEqual(len(self.manager().tasks), 1)

    def test_end_of_input_exits_cleanly(self):
        self.assertIn("Goodbye.", self.run_menu(EOFError()))


if __name__ == "__main__":
    unittest.main()
