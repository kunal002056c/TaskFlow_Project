# TaskFlow: Task and Productivity Tracking System

A menu-driven Python application that manages tasks, stores them in a JSON file,
analyses productivity with Pandas and draws labelled charts with Matplotlib.

## Requirements
- Python 3.9 or newer
- pandas and matplotlib (listed in `requirements.txt`)

## How to run
Open a terminal in the project folder.

```
python -m pip install -r requirements.txt
python main.py --sample --today 2026-12-03
```

On macOS or Linux, use `python3` if `python` is not found.

- `--sample` loads the 30 sample records into `data/tasks.json`. Existing data
  is first copied to a numbered `.bak` file. Leave it out on later runs, or your
  changes will be replaced by the sample records.
- `--today 2026-12-03` fixes the date so that the results match the report.
  Leave it out for everyday use.
- `--data FILE` and `--charts FOLDER` choose other locations.

Running `python main.py` without `--sample` the first time starts with no tasks.

## Menu
| Option | Action |
|---|---|
| 1 | Add a task |
| 2 | Update a task (press Enter to keep a value) |
| 3 | Mark a task completed |
| 4 | Delete a task (asks for confirmation) |
| 5 | Search by keyword, category, status and priority |
| 6 | Display all tasks |
| 7 | Productivity analysis: metrics, summaries and insights |
| 8 | Generate four charts into `charts/` |
| 0 | Exit |

Type `:q` at a prompt to cancel the current operation.

## Task fields
| Field | Rule |
|---|---|
| id | Positive whole number, assigned automatically, never reused |
| title | 3-60 printable characters |
| category | Study, Work, Personal, Health, Finance or Other |
| importance | 1 (Low), 2 (Normal) or 3 (Critical) |
| due_date | YYYY-MM-DD, years 2000-2100; not in the past for a new task |
| estimated_hours | Above 0 and at most 100 |
| status | Pending, In Progress or Completed |
| created_on | Set automatically |
| completed_on | Set automatically when a task is completed |

## Priority rule
Priority is calculated, not typed in.

- score = importance (1-3) + urgency (1-3)
- urgency is 3 if due within 2 days or overdue, 2 if due within 7 days, else 1
- score 5-6 is **High**, 4 is **Medium**, 2-3 is **Low**

A completed task keeps the priority it had on the day it was completed.

## Project structure
```
main.py              entry point and command line options
tracker/models.py    fields, validation, priority rule
tracker/storage.py   JSON load and save
tracker/manager.py   add, update, delete, search, sort
tracker/analysis.py  Pandas metrics, summaries, insights
tracker/charts.py    Matplotlib charts
tracker/cli.py       menu, prompts and output formatting
data/                sample records (JSON)
tests/               automated tests
docs/                report, output traces and charts
```

## Tests
```
python -m unittest -v
```
31 tests cover valid, invalid and boundary inputs, damaged files, failed saves,
analysis results and the menu. The recorded run is in
`docs/traces/test_results.txt`.

## Limitations
- Single user, command line only.
- Two copies of the program using the same data file at once can overwrite each
  other's changes.
- Only the latest completion date is kept, so reopening a task removes it from
  the completion history.
