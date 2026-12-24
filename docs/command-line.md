# Command line

Everything the app does also works as commands.

## Install from source

You need Python 3.10 or newer. The dashboard needs no other packages. The `[books]` part adds pypdf, which only PDF
coaching books need.

```
git clone https://github.com/glki6/elevendash.git
cd elevendash
python -m venv .venv
.venv\Scripts\activate          # on macOS and Linux: source .venv/bin/activate
pip install -e .[books]
```

## Make your first dashboard

```
elevendash init ~/eleven                 # a private folder for your logs and results
cd ~/eleven
elevendash fetch --quest 192.168.1.20    # the address Eleven shows under File Sharing
elevendash update                        # fetch, build, report and write the dashboard
```

If you copied the logs off the headset with a USB cable, run `elevendash import <folder>` and
`elevendash update --offline` in place of the last two.

The Quest's address is remembered. Open `site/index.html`, and run `elevendash update` again after every session.

## Commands

Commands use the workspace in the current folder, or the one named by `--dir` or `ELEVENDASH_HOME`. Put `--nice` before
a command to run it at the lowest CPU priority.

### Get logs and build

| Command | What it does |
|---|---|
| `elevendash init [DIR] [--quest HOST]` | Makes a workspace |
| `elevendash fetch [--quest HOST]` | Copies new logs from the Quest |
| `elevendash import PATH ...` | Copies logs from files or folders |
| `elevendash build` | Turns the logs into match data in `build/` |
| `elevendash report` | Prints your last session |
| `elevendash site [--out FILE] [--theme dark\|light]` | Writes the dashboard to `site/index.html` |
| `elevendash pdf [--out FILE] [--theme dark\|light]` | Prints the dashboard to a PDF. Needs Chrome, Edge or Chromium |
| `elevendash update [--offline]` | Does fetch, build, report and site in one go |
| `elevendash app [--shortcut] [--no-browser] [--port N]` | Opens the app. `--shortcut` adds it to the Start menu and desktop (Windows) |
| `elevendash config [hand=auto\|right\|left] [theme=dark\|light]` | Shows or changes settings |
| `elevendash demo [DIR]` | Makes a workspace of made-up matches and its dashboard |

### Practise and coach

| Command | What it does |
|---|---|
| `elevendash machine [--put\|--undo\|--out FILE] [--item KEY ...]` | Lists the training plan's ball machine presets. `--put` writes them to the Quest, `--undo` puts the last copy back, and `--out` writes the file here |
| `elevendash coach [--length short\|standard\|detailed] [--out FILE\|-]` | Writes a coaching brief to `export/coaching` |
| `elevendash plan [FILE\|-] [--keep]` | Checks your AI's answer and keeps the plan if it passes. `--keep` keeps it even if it does not |
| `elevendash plan --history` | Prints every plan you kept and how it went |
| `elevendash ask [--length ...] [--url URL] [--model NAME]` | Sends a brief to your own AI and checks its answer. A key for `--url` goes in `ELEVENDASH_AI_KEY` |
| `elevendash books [add FILE\|remove ID\|edit ID\|mode passages\|own\|search QUERY]` | Lists or changes your coaching books |

### Share, export and back up

| Command | What it does |
|---|---|
| `elevendash share --last N` | Writes a dashboard of your last N sessions to `share/` |
| `elevendash share --from DATE [--to DATE]` | The same for the matches between two days |
| `elevendash share --match KEY` | The same for one match, named by its start: `"YYYY-MM-DD HH:MM:SS"` |
| `elevendash export [--format csv\|json] [--out DIR]` | Writes matches, points and shots as tables to `export/` |
| `elevendash backup [--out FILE]` | Writes one file with your logs, notes and settings. It holds your account tokens |
| `elevendash restore FILE [DIR]` | Unpacks a backup into a new or empty folder and builds its dashboard |

### Report a problem

| Command | What it does |
|---|---|
| `elevendash diagnose [--quick]` | Writes a report for a bug report, with nothing private in it |
| `elevendash redact [--game \| --full] LOG OUT` | Writes a copy of one log without account, people or location data |
| `elevendash export-logs [--keep game\|dashboard\|full] [--log NAME ...] [--out DIR]` | Writes a zip of redacted logs to `export/logs` |

[Privacy and sharing](privacy.md) says what each kind of copy keeps.

## What a build keeps

- **Your logs, compressed.** Each log is packed as `.log.xz`, about 10 times smaller. The packed copy is read back and
  checked before the plain one is removed.
- **What each log says.** `build/parsed.sqlite` holds the matches read from each log, so a later build reads only the
  logs that are new or have grown. An update that reads logs in a new way reads them all once more.
- **Ball machine practice.** `build/practice.cache` holds the practice each log shows.

The files in `build/` hold match data, so keep them private like the rest of the workspace. You can delete them at any
time. The next build reads every log again.
