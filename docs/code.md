# How the code is laid out

To set up the code and send a change, see [CONTRIBUTING.md](../CONTRIBUTING.md). The rules for the page's design are in
[DESIGN.md](../DESIGN.md).

elevendash reads the logs into matches, points and ball contacts (`extract.py`), works out every number the dashboard
shows (`builddata.py`), and writes one HTML file with the data inside it (`page.py`). The app (`app.py`) is a small
local server around the same steps. It needs only Python's standard library.

## From the log to the numbers

All in `src/elevendash/`.

| File | What it does |
|---|---|
| `fetch.py`, `logstore.py`, `workspace.py` | Get the logs, keep them compressed, and know where your data lives |
| `extract.py` | Reads a log into matches, games, points and ball contacts |
| `parsed.py` | Keeps what each log says in `build/parsed.sqlite`, so a build reads only new logs |
| `health.py` | Warns when a log does not read as expected, as after a game update |
| `names.py` | Every rule that names a ball or a shot. See [DEFINITIONS.md](../research/DEFINITIONS.md) |
| `metrics.py` | Match metrics with 11hero's definitions |
| `landing.py` | How a shot ended: into the net, long or wide |
| `patches.py` | Which of the game's patches each AI level counts, and which have the new AI |
| `kinds.py` | Groups the balls you miss into kinds, and finds the ones you miss more than other balls just as fast |
| `builddata.py` | Every dataset of the dashboard, and the written findings |

## From the numbers to the page

| File | What it does |
|---|---|
| `web/index.template.html` | The dashboard page, with its charts and replay |
| `page.py`, `site.py`, `pdf.py` | The single-file dashboard and its PDF |
| `voice.py` | The wording for matches against people, made from the wording for the AI |
| `i18n.py`, `web/zh-Hant.json` | The page's text, and the Traditional Chinese that is switched off |
| `app.py`, `web/app.*`, `web/welcome.html` | The app: import, settings and notes |
| `progress.py` | How much of a rebuild is done |
| `cli.py`, `report.py` | The commands and the printed session report |
| `backup.py`, `export.py`, `redact.py`, `diagnose.py` | Backups, tables, redacted logs and the bug report |
| `qr.py` | The code that links your phone |

## Practice and coaching

| File | What it does |
|---|---|
| `trainplan.py`, `drills.py` | The training plan's numbers, and its drills |
| `machine.py`, `practice.py` | Ball machine presets, and the practice read back from the logs |
| `trainer.py`, `speech.py` | Tips while you play, and the speech server |
| `facts.py`, `coach.py` | The facts from your matches, and the brief made from them |
| `checks.py`, `plans.py` | The check of your AI's plan, the plans you keep, and how they went |
| `model.py` | Sends the brief to your own AI |
| `books.py` | Cuts your coaching books into passages and searches them |

## Around the code

| Path | What it is |
|---|---|
| `tests/` | Run them with `python -m unittest discover -s tests` |
| `src/elevendash/sample.py` | Generated logs, for the demo and the tests |
| `tools/pagetest/` | Opens a built dashboard in Chrome and Firefox and checks it: `python tools/pagetest/run.py site/index.html` |
| `tools/prepush/`, `tools/hooks/` | Stop a push that holds something private from your workspace |
| `tools/fxtest/` | Scroll tests in a private headless Firefox |
| `packaging/windows/` | The Windows app and its release notes. `build.ps1` builds it with PyInstaller |
| `pages/` | The project's website |
| `integrations/claude_dashboard/` | Keeps a hosted copy of the dashboard on claude.ai in step with a workspace |
| `research/` | How balls and shots are named, and the check against 11hero |

## Which side is which

Coordinates are your view: your half of the table is z < 0, and +x is your right. Which side is your backhand comes
from the paddle hand in the logs. `elevendash config hand=left` or `hand=right` sets it instead.
