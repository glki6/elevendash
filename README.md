# elevendash

Match analysis for **Eleven Table Tennis** on Meta Quest, worked out from the game's own log files.

**Works with Eleven 0.436 to 0.477** (the December 2026 update), with both the old AI and the new one.

**[Open the demo](https://glki6.github.io/elevendash/demo/)** · [Get started](#get-started) · [Guides](#guides)

[![The Overview of the demo: the last session, 8 of 13 matches won, its longest rally drawn over the table, and the matches won and lost at level 100 and in all.](pages/img/overview.webp)](https://glki6.github.io/elevendash/demo/)

elevendash is free. Its app, **Eleven Dashboard**, copies the logs off your headset over Wi-Fi and turns every match
into a dashboard in your browser. The dashboard shows how your points end, replays any of them, and says what to
practise next. It all runs on your own computer, without an account.

Every picture here and in the guides shows made-up matches.

## What it shows you

| Area | What is in it |
|---|---|
| **Overview** | Your last session, your win rate at your main AI level, and the first thing to practise |
| **Match review** | A report on every session and match, and a replay of every point |
| **Progress** | Your results day by day, your records, and a comparison of any matches you choose |
| **Tactics** | How your points end, what each serve leads to, and the patterns that win |
| **Shot analysis** | The balls you miss most, and a search through every shot you played |
| **Coaching** | A training plan with drills, and presets for the game's own ball machine |

### Replay any point

See every point from above or in 3D, with the speed and spin of each shot. **Deciding shot** plays the last shot again
in slow motion.

![A 12-shot rally drawn in 3D over the table, beside a bar for every point of the match and a list of the rally's shots with their type, speed and spin.](pages/img/replay-3d.webp)

### See which balls you miss

Your misses are grouped by the ball that came at you. Each group is set against your other balls at the same speeds, so
a ball is not on the list only because it was fast. One click opens the replays.

![Four kinds of ball ranked by the points a match they cost, each with its miss rate and a small table showing where the misses ended up.](pages/img/misses.webp)

### Know what to practise

The training plan lists your weak spots, the one that costs you the most points first. Each one has a drill, a target
and a chart. **Ball machine manager** writes them to the game's own ball machine as presets. Adding presets is tested up
to Eleven 0.464 ([known limits](docs/limits.md#known-limits)).

![The top of the training plan: the points lost a match, what the plan wins back, and its first item with a drill and a chart against the target.](pages/img/plan.webp)

### Keep the new AI apart from the old one

Eleven 0.469 (18 December 2026) brought a new AI, so the same level is now a different opponent. The arrow beside an
AI level lists the game's patches you played it on. Tick the ones that level should count.

![The patch picker open under level 100: two patches marked new AI are ticked, and an older one is not.](pages/img/patches.webp)

## Get started

### 1. Install the app

<!-- until the next release -->
> **The Windows download is still version 2.1.0. It cannot read Eleven 0.477 and has no patch picker.** Until the next
> release, use the second way below.

**Windows:** download `Eleven-Dashboard-windows.zip` from the
[latest release](https://github.com/glki6/elevendash/releases/latest), unzip it and open **Eleven Dashboard.exe**. The
app is not code-signed, so Windows may show "Windows protected your PC". To be sure of the file first,
[check the download](docs/app.md#check-a-download). Then choose **More info** and **Run anyway**.

**macOS, Linux or Windows, with Python:** you need Python 3.10 or newer, [Git](https://git-scm.com) and
[pipx](https://pipx.pypa.io). If those are new to you, follow
[the steps for Windows](docs/app.md#install-with-python-on-windows).

```
pipx install git+https://github.com/glki6/elevendash
elevendash app
```

### 2. Connect your headset

1. On the headset, open Eleven and go to **Settings › Network Settings › File Sharing**. Start it and keep the game
   open. It shows an address such as `192.168.1.20:8090`.
2. On a computer on the same Wi-Fi, type that address into the app and press **Check the connection**. If something is
   wrong, the app says what to do.
3. Press **Import the logs**. Your dashboard opens when the import is done.

### 3. Import after every session

Open the app and press **Import new logs**, behind the gear button at the top right. The headset keeps only its latest
logs, so import before the old ones are gone. elevendash keeps a copy of every log it has imported.

If Wi-Fi sharing does not work for you, you can [import files](docs/app.md#import-a-session) instead.

## Your logs stay private

Eleven's logs hold your Eleven and Meta account tokens. elevendash keeps the logs on your computer, in
`Documents/elevendash` unless you choose another folder, and never sends them anywhere.

- **Never share a raw log, your `logs` folder or a backup.** For a bug report, use **Report for a bug…** in
  **Settings**. The report holds nothing private.
- **The dashboard is safe to share.** It is one HTML file, with no tokens and no opponents' names in it. If you use a
  plan from your AI, that plan is in it too.
- **elevendash talks to your own Quest.** It contacts a speech server or an AI only if you connect one yourself.

[Privacy and sharing](docs/privacy.md) has the details.

## Guides

| Guide | What it covers |
|---|---|
| [Use the app](docs/app.md) | Importing, updating, your phone, backups, and sharing matches with a coach |
| [Trainer](docs/trainer.md) | Tips on screen or read out while you play |
| [What is on the dashboard](docs/dashboard.md) | Every area and card, and how AI levels and patches are counted |
| [Training plan and ball machine](docs/training.md) | How the plan picks its items, and how to practise them in the game |
| [Coaching with your own AI](docs/ai-coaching.md) | A brief for ChatGPT, Claude, Gemini or a model of your own, and your coaching books |
| [Privacy and sharing](docs/privacy.md) | What the logs hold, what is sent where, and how to share a log safely |
| [Command line](docs/command-line.md) | Every command, and what is kept on your disk |
| [Tested on, and known limits](docs/limits.md) | Headsets, game versions and browsers, and what the numbers cannot tell |
| [How the code is laid out](docs/code.md) | For anyone who wants to change it |

## Good to know

elevendash is built for matches against the AI, and it is tested on one player's logs: a Quest 3S and AI levels 75 to
100. Matches against people online are shown apart from those, and that part is close to untested. If your logs do not
read right, please [open an issue](https://github.com/glki6/elevendash/issues). Never attach a raw log.

[Tested on, and known limits](docs/limits.md) has the full list.

To help with the code, see [CONTRIBUTING.md](CONTRIBUTING.md). Plans are in [ROADMAP.md](ROADMAP.md).

## Backstory

I had never played table tennis before Eleven. I got into the game, wanted to get better at it, and wanted to know
what was losing me points instead of guessing. [11hero](https://11hero.com) showed me what match analysis for Eleven
can look like, and elevendash is inspired by it: the same kind of numbers, worked out on my own computer from the
game's logs, for the matches I play most, which are against the AI. I play with a
[SolidSlime paddle adapter](https://vrpingpong.net), made by the same people behind 11hero.

I am one player with one headset, so this is built around how I play. If it helps you improve too, or it gets
something wrong on your logs, I would like to hear about it.

## Licence

elevendash is free software under the GNU Affero General Public License, version 3 (AGPL-3.0-only). See
[LICENSE](LICENSE). You may use, change, share and sell it, as long as whatever you share comes with its full source
code under the same licence. If you change it and let others use it over a network, offer them its source code too.
Copyright (C) 2026 glki6.

The D3 chart library, pypdf and the fonts are under their own licences. See
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

elevendash is an independent project. It is not affiliated with or endorsed by For Fun Labs, Meta or 11hero.
