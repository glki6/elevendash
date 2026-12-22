# elevendash

Match analysis for **Eleven Table Tennis** on Meta Quest, from the game's own log files.

[![The Overview: a bar of six areas, the last session's result as the heading, then matches won and lost at your main AI level and over every AI match.](pages/img/overview.png)](https://glki6.github.io/elevendash/demo/)

*The pictures on this page are of the [demo](https://glki6.github.io/elevendash/demo/), built from made-up matches.*

It copies the logs off your headset over Wi-Fi, works out every match, game, point and shot, and writes a dashboard
you can open in any browser. In it:

- win rates by session and AI level, and a report written after every session;
- a point-by-point replay of every match drawn from the ball contacts, from above or in 3D, with a slow-motion replay
  of the shot that decided the point and its spin; any list of points, and each way of losing or winning a point,
  plays through in it one point after another;
- serve and return breakdowns, and the patterns that win you points;
- a shot explorer that finds any of your shots by the ball that came at you, lists the kinds of ball you miss most and
  shows how your misses differ from the shots you land;
- rolling win rates with the range chance allows, and how you play from the first match of a session to the last;
- your numbers over any matches you pick, set against your other matches or against an earlier stretch (then and now,
  with the mix of balls you faced held the same);
- a training plan ranked by how many points each item is worth, with presets for the game's own ball machine;
- coaching with your own AI chat: a brief of facts from your matches to paste in, a check of the plan it sends back,
  and how that plan is going;
- a trainer that says one thing to work on after each game while you play;
- a picture of any match to send or post, and your own notes on any match.

No account, no hosting and no AI service built in: everything runs on your computer with plain Python. The app opens
your dashboard in your browser with an **Import new logs** button, and the dashboard is also a single HTML file that
works offline: send it to a coach or a friend, or put it on any static host. Notes you write on matches stay on your
computer, never in the file, so they stay behind when you send it.

elevendash is built for matches against the AI. Matches against people online have a side of their own, with
ratings: it should work, but it is close to untested on real matches
(see [Against the AI, and against people online](#against-the-ai-and-against-people-online)).

> elevendash is inspired by [11hero](https://11hero.com). Its match metrics follow 11hero's definitions and were
> checked against it on a real match (see `research/CALIBRATION.md`). It is an independent project, not affiliated
> with or endorsed by For Fun Labs, Meta or 11hero.

## Get started

**Windows:** download `Eleven-Dashboard-windows.zip` from the
[latest release](https://github.com/glki6/elevendash/releases/latest), unzip it anywhere and open
**Eleven Dashboard.exe**. It isn't code-signed, so the first time Windows may show "Windows protected your PC":
choose **More info**, then **Run anyway**. In the app, **Settings › Add to Start menu and desktop** gives you a
shortcut for next time.

**macOS, Linux, or Windows with Python 3.10 or newer:** with [pipx](https://pipx.pypa.io),

```
pipx install git+https://github.com/glki6/elevendash
elevendash app
```

(`elevendash app --shortcut` adds Eleven Dashboard to the Start menu and the desktop on Windows. To add coaching books
as PDF, install with `pipx install "elevendash[books] @ git+https://github.com/glki6/elevendash"`, which adds pypdf.)

Then:

1. On the headset, open Eleven, then **Settings › Network Settings › File Sharing**, and start it. It shows an address
   such as `192.168.1.20:8090`. The computer must be on the same Wi-Fi.
2. In the app's welcome screen, type that address and press **Check the connection**. It checks, step by step, that
   the address is one, that something answers there, that it is Eleven's File Sharing and that there are game logs,
   and says what to do at the first step that fails. (Later, the address is under **Settings**.)
3. Press **Import the logs**, and after every later session **Import new logs**. It copies the logs that are new since
   last time, rebuilds the data and reloads the page with your new session. Do this after every session: the headset
   keeps only its most recent logs, and elevendash keeps a copy of every log it has seen.

Once there is a dashboard, **Import new logs** and **Settings** are behind the gear button at the top right, beside
the theme button. A dot on the gear means it has something to tell you. If a log does not read as expected after an
import (a game update can change the log format), the app lists it above the dashboard and says why, as
`elevendash build` does on the command line.

No Wi-Fi sharing? Copy the `ALL-*.log` files off the headset another way (a USB cable, a file manager) and use
**From files…**.

**Settings › Your data** has:

- *Back up everything…*: one file with your game logs, notes and settings, written into `backups` in your folder, to
  move to another computer. There, the welcome screen's *Restore from a backup…* takes it and builds the dashboard
  again. The logs in a backup hold your account tokens, so keep it on your own drives and never send or post it.
- *Export as CSV* or *JSON*: your matches, points and shots as tables for other tools, in `export`, with a
  `columns.txt` that says what each column holds. Match data only, with no log lines, tokens or account details.
- *Export logs…* and *Report for a bug…* (see [Privacy first](#privacy-first)).

To show a coach some of your matches and not your whole history, pick them under **Matches you pick** and press
**Share these matches…**. It writes a dashboard file of those matches alone into `share` (see
[Sharing the dashboard](#sharing-the-dashboard)). Coaching with your own AI is in Coaching (see
[Coaching with your own AI](#coaching-with-your-own-ai)).

The app is a small web server that only this computer can reach. It answers only the pages it served itself, and
stops on its own 20 minutes after the last dashboard tab is closed; **Settings** also has **Restart the app** (the page
reloads when it is back) and **Stop the app**. Your logs and results are kept in
`Documents/elevendash` (or the folder named by `--dir` or `ELEVENDASH_HOME`); **Settings** shows where and opens it.

### On your phone

With [Tailscale](https://tailscale.com) on the computer and the phone (signed in to the same account), open
**Settings**, tick **Open on my phone** and scan the code with the phone's camera. If Windows asks whether to allow the
app on private networks, allow it. The phone gets the same dashboard and the same Import button, from anywhere your
phone has a connection, as long as the computer is on with the app running.

Tick **Start with Windows** to keep the app running from sign-in (it doesn't open a browser tab then, and while the
phone link is on it doesn't stop by itself). **New link** ends the old one, for a lost phone. See `SECURITY.md`.

### Trainer

Tick **Settings › Trainer** before you play the AI, with Eleven's File Sharing on. After each game a card says the score
and one thing to work on from that game's points (the serve, your returns on one side, fast or slow balls). When the
match is over, one more card gives the result, each game's score and what cost you most over the whole match.

- **Say the tips** picks when the computer or the phone reads them out: **After the match** (the default), **After
  each game**, or **Never** (cards only). Each computer or phone keeps its own choice.
- **Voice** picks who reads them. **Automatic** takes the most natural voice this computer or phone has; or pick one
  from the list, with **Try it** to hear it. Voices marked *online* send the tip's text to the browser's maker to be
  read out; the others read it on the device. Edge on Windows and phones have natural-sounding ones.
- **Speech server**, under Voice, is for a voice of your own choosing: give the address of any server that takes
  OpenAI's speech requests (`…/v1/audio/speech`), one on your own computer such as Kokoro-FastAPI or openedai-speech,
  or OpenAI's own with your key. **Save and try** reads a sentence through it. From then on **Automatic** uses it, on
  the computer and your phone, and falls back to the device's voice if the server does not answer. Only the tip's text
  is sent to it. The key stays in `elevendash.json` on this computer: the page is told only that one is saved, and
  backups and bug reports leave it out.
- **Look at the Quest's log** sets how often the app checks: every 5, 10, 20 or 30 seconds, or every minute (10 by
  default).

A tip cannot come the moment a game ends. Eleven saves its log to the headset only about every 10 seconds, each time
with lines some 12 seconds old, so a game's end reaches the app 12 to 22 seconds after it, when the next game has often
started; that is why it speaks after the match unless you pick otherwise, and why checking more often than every 10
seconds gains only a few seconds. The app reads the whole log only when a game could have ended, going by the score,
and keeps it in memory, not on disk. Online matches get no tips. Untick the Trainer when you stop playing.

### Updating

Your logs, notes and results live in your folder (`Documents/elevendash`), never in the app's own folder, so an update
never touches them. To be safe, make a backup first: **Settings › Your data › Back up everything…**.

- **Windows app:** in **Settings**, press **Stop the app**. Download the new `Eleven-Dashboard-windows.zip` from the
  [latest release](https://github.com/glki6/elevendash/releases/latest), unzip it over the old folder (or anywhere) and
  open **Eleven Dashboard.exe**. If you unzipped it somewhere new, press **Add to Start menu and desktop** again so the
  shortcuts open the new copy.
- **pipx:** `pipx upgrade elevendash` takes the newest code. To install one release instead,
  `pipx install --force git+https://github.com/glki6/elevendash@v2.1.0` (any tag from the releases page).
- **From source:** `git pull`, then `pip install -e .` in your environment.

Fixes to how logs are read or numbers are worked out show up the next time the data is built: after your next
**Import new logs**, or at once with **Settings › Rebuild from the logs** (`elevendash build` on the command line).

Releases after 1.0.0 come with a SHA-256 checksum file (`Eleven-Dashboard-windows.zip.sha256`) and a GitHub build
attestation, which says the zip was built by this repository's release workflow. To check a download, compare the
output of `Get-FileHash Eleven-Dashboard-windows.zip` in PowerShell with the checksum file, or run
`gh attestation verify Eleven-Dashboard-windows.zip --repo glki6/elevendash`.

## What it looks like

The dashboard is six areas, one on screen at a time, each answering a question:

| Area | The question |
|---|---|
| **Overview** | How am I doing? |
| **Match review** | What happened? |
| **Progress** | Am I getting better? |
| **Tactics** | What wins me points? |
| **Shot analysis** | How well am I hitting the ball? |
| **Coaching** | What should I work on? |

The bar across the top picks the area (on a phone it runs along the foot of the screen) and says which AI level the
numbers are about. An area can be narrowed to one of its parts, and **Jump to** lists the cards of the area on screen
and takes you to one. A link from one card to another brings its area with it and leaves a **Back** button at the foot
of the screen. A point opened from any list (Find shots, patterns, records) plays in the replay in a window over the
page you are on: close it and you are at the list again, ready for the next one. **Play all** on a list, or
**Replay** on a row of How you lose points and How you win points, plays its points one after another, each moving on
when the last has played out (Next in the list and Stop the list are in the window). A finding opens what it counted
where the page can show exactly that: the points lost on your own miss in the replay, the shots with heavy sidespin in
the shot explorer. The area and the part are kept in
the address, so the browser's Back works too.

It is still one file that works offline, and the PDF prints every area, one after another. The cards below are a few
of them.

### Session report

![A session of thirteen matches: eight won and five lost, written notes, a chip for every match, and each number set against the average before it.](pages/img/session.png)

Written from the logs after every session: what you won, what changed, and each number against your average at the same AI level before it.

### Point by point

![A table seen from above with the paths of a 12-shot rally, bars for every point of two games, the longest points as chips, and a shot list with type, speed and spin.](pages/img/replay.png)

Every point of a match as a bar. Click one to play it back from the ball contacts, with the type, speed and spin of each shot.

### 3D replay

![The same rally drawn in 3D over the table, with a ball in the corner turning with the spin of the shot.](pages/img/replay-3d.png)

The same point in 3D, with the spin of the ball shown in the corner. "Deciding shot" replays the last shot in slow motion with the camera following the ball.

### Match card

![A card for one match: the result, a bar for every point, six numbers, how the points ended and you against the AI.](pages/img/card.png)

A picture of any match to send or post. It has no names or links in it.

### Session card

![A card for one session: matches won 8 to 5, games and points won, a tile for every match, and bars setting the session against your average before it.](pages/img/session-card.png)

The same for a whole session, under the session report: matches, games and points won, every match, and the session
against your average before it.

### Training plan

![Training plan items, each with a drill, what it is worth in points a match, and a chart of the number against its target.](pages/img/plan.png)

What to practise next. An item is a kind of ball you miss or do not reach clearly more often than other balls that came
just as fast (a fast ball is hard for anyone, so a kind is held against balls at its own speed, not against all your
balls): rally shots against slow topspin to the middle, fast topspin to your backhand side, returns of a long topspin
serve to the backhand. Items are ranked by what they are worth, in points a match: what you would win back by playing
their balls as well as those other balls (the extra misses a match, each landed and winning its point as often as a
landed ball of that kind does; a ball the opponent plays again once you land it, as a chop often follows a chop, counts
the next one too). Six at most, each with a drill for its kind, a target and the trend; a kind clearly worse but worth
under 0.05 points a match (lately and over all your matches) is named under the items instead. Your own serve is never
an item, as the plan compares balls that came at you: a line under the items says so, with the points a match your
serve faults cost. A kind clearly worse than balls just as fast in your latest sessions, at least 5 points worse in
the sessions just before them (none in common), but not yet over all your matches, is named beside the items as worse
lately; it never enters the plan, and it says nothing about getting worse over time. The top line adds it up: the
points you lose a match (and the ball each ended on), the part lost beyond your usual on the balls of the items
still to work on, and what those items win back, with the extra wins in 100 matches once there are enough matches to
say. Each item has one line under its name: how often its balls come, the points lost on them beyond your usual, and
how often the next ball is another of them. The target is to land them about as well as balls that came just as fast (within 5 points): the same comparison that found
the item, so an item your recent sessions do not show clearly fixed is never counted as done. An item at its target is
one line, its number against the target, with the rest under In full; it stays on the plan while your matches at the
level still show it and it keeps one of the six places (items still to work on take them first). When no kind stands
out, the plan says so
and why (too few balls to compare, or none clearly worse) and the rest of the page goes on. An item with at least 20
balls that have ball machine settings in your logs comes with a preset for Eleven's own ball machine that sends you the
ball the item is about, worked out from the AI's balls its tries faced in your recent sessions. **See these tries** opens
an item's tries in the shot explorer: the same balls its number counts (every ball of the kind, landed, missed or not
reached) over the same recent sessions. Plan history, at the end, shows session by session when each item joined the
plan, whether it left, and whether it came back.

### Ball machine manager

Under the plan, a list of its items to tick: the ones still to work on start ticked (or, with a plan from your own AI
in use, the items it works on), and **Train this** on an item ticks the same box. In the app, **Add to the list below**
adds the ticked items' presets to **In the game** as one change (reading the Quest first if the app has no copy of
its ball machine file yet):

- each item is a drill of its own in the game, holding its one preset, so you pick it from the drills instead of
  scrolling the presets; the plan's drills and presets from before are replaced;
- your own presets stay, switched off, and your own drills stay, less any of the plan's old presets (a drill you made
  in the game of those alone goes);
- the new presets are numbered after your own highest preset and named by the item's ball (with yours up to 12:
  13.1 Slow topspin to middle for the first item, 14.1 Fast topspin to backhand for the next), and each drill has its
  preset's name. Each preset's description names its item, so the follow-up of a plan counts the balls it launched for
  that item.

After the plan's items, **Combos that lose you points** lists up to five pairs of the AI's balls in a row whose points
you win clearly less often than the other points that got as far: on the AI's serve, its serve and its third ball; on
yours, its return and its fourth ball. Your own strokes are left out, since they are what the drill trains. A combo is
counted over all your matches at the plan's level, needs 30 points, and is ranked by the points a match it costs you.
None is ticked until you tick it. Added, a combo is two presets (N.1 and N.2) and one drill that plays them in order;
the second ball comes as soon after the first as the AI's did (the machine waits a preset's own seconds per launch,
plus about 0.2 s, before its ball).

**In the game** lists what the game's ball machine holds, as the app last read or wrote it: the plan's drills, your own
drills with their presets, your presets as the game lists them (a run of one number together), and how many shots you
saved from play. **Read the Quest** reads it again (two read-only calls), for example after you change presets or
drills in the game.

You change it there too. Tick presets to **Remove** them, **Rename** one, **Make a drill** of them (named as you type),
or **Put in** a drill of yours; in a drill, a tick switches a preset on, **Take out** takes it out of the drill, and
**Rename this drill** and **Remove this drill** (which keeps its presets) do what they say. Renaming opens the name
where it is, selected, so what you type replaces it; a preset's number is part of its name (the game lists presets by
number). Each change shows at once as the file would be after it, listed under **Not written to the Quest yet**,
with **Undo the last change** and **Discard the changes**. Nothing reaches the headset until **Write to the Quest**
(Eleven and its File Sharing on; then restart Eleven), which keeps a copy of the file first, so **Put back** undoes
the lot. It writes only the very file it showed you: if Eleven saved the file meanwhile, or what your changes make
changed (an update to the plan, or a new day), it shows your changes again on what is there now, for you to look over
and write.

A plan preset you rename or put in a drill of yours becomes yours, so adding from the plan again leaves it; its balls
still count for its item, and your drill takes the place of the plan's own drill for it. A drill is never left empty:
removing its only preset removes the drill too, and Take out keeps the last one (remove the drill instead). The last
preset of all stays. The game's built-in drills are not in the file, so they cannot be changed here.

### Coaching with your own AI

Under Ball machine manager, **Coaching with your own AI** gives you a brief to paste into your own AI chat (ChatGPT,
Claude, Gemini or another, including one that runs on your own computer). The brief holds the coaching rules, the
facts measured from your matches against the AI, each with an id, and the answer format. The facts are about the ball
only, because the game does not log your body or your bat, and your AI chooses what to work on from them. Each item of
your training plan is in it by the kind of ball it names, with the share of those balls you landed over your recent
sessions (the number the plan shows), its target and what closing the gap is worth; your AI sets its targets on those
shares, and the dashboard judges them on the sessions you play next.

1. **Pick its length.** Each shows its size for your data:

   | Length | What it has |
   |---|---|
   | Short | Every measure the dashboard tracks, broken down only where practice is worth points, your last five sessions. For a small model |
   | Standard (the default) | Every measure broken down by the ball that came in, what you did and how it missed, the balls you miss more than usual, your last eight sessions. For most AI chats |
   | Detailed | All of standard, plus more breakdowns (timing after the bounce, rising or falling ball, incoming speed), twenty sessions. For a large model |

2. **Copy the standard brief** (or whichever length you picked) copies it in one click and keeps it in
   `export/coaching`, named after your newest match and the length (`brief-2026-02-04-2150-standard.md`), with the
   facts it gave beside it (`….json`). Paste it into your AI chat.
3. Your AI answers with a coaching plan as JSON. Paste its whole answer into **Paste your AI's plan** and press
   **Check the plan**. The dashboard checks it against the facts of the brief it answers: every number must come from
   a fact it cites, targets must start from your measured numbers, ball machine presets must exist, and known technique
   mistakes such as an open bat against topspin are caught. If something is wrong you get one message to paste back to
   your AI, which sends the plan again.
4. A plan that passes is kept (in `plans.json` in your workspace, which backups include) and shown under **Your
   plan**: what the data shows, the likely causes, what to change, drills and targets.

**Ask my AI** saves the two pastes. Open **Connect your AI** under the Copy button, give the address of any server
that takes OpenAI's chat requests (`…/v1/chat/completions`), on your own computer (Ollama, LM Studio, llama.cpp's
server) or online with its key (OpenAI, OpenRouter, Groq and others), and press **Save and try**. **Ask my AI** then
sits beside Copy: it keeps the brief as Copy does, sends it to your AI and checks the answer as if you had pasted it.
When the answer does not pass, the fix message goes back to your AI once, in the same conversation. A plan that
passes is kept; one that still does not goes into the paste box with its problems, to correct and check, ask again,
or keep anyway. A model on your own computer can take minutes over a long brief: **Stop waiting** lets it go. It also
needs a context length that holds the brief and its answer, about 1.5 tokens a word (some 18,000 tokens for
Standard): some servers start at 4,096 tokens and cut the rest without saying, and Ask my AI tells you when it sees
that. From the command line: `elevendash ask`.

The newest plan you keep also leads the Training plan until you stop using it: its items come first, never under
Already working, with its targets (on the number and the chart), what it saw in your data, its cues and its drills,
and one line saying how the dashboard on its own would rank the item (its own drill and why fold away). Ball machine
training ticks those items, and the Overview shows the first of them.

The brief holds match data only (and, with your own books added, passages from them), with no log lines, tokens or
account details. The dashboard sends it nowhere unless you connect your AI: then **Ask my AI** sends the brief, and
the fix message when there is one, to the address you gave, and nothing else. Pasting a brief into an AI chat, or
asking an AI that runs online, sends what it holds to the company that runs that AI; when the address you gave may be
online, a line under **Ask my AI** says so. The AI's key, if it needs one, stays on your computer, is left out of
backups and bug reports, and is dropped when you point the address at another server.

### How your plan is going

**How it is going**, under Your plan, keeps four things apart:

- **Asked:** what the plan asked for each item, its drills and where to do them.
- **Done:** what your logs show you did: the balls you played on the ball machine with that item's presets since the
  plan, and how many your bat touched. This is the only practice the game logs, so drills in a match, serve practice
  or anything off the headset cannot show here.
- **Enough to judge:** whether a target has had enough tries since the plan to say anything yet.
- **Measured:** whether the number is better or worse beyond chance, and whether you are at the target, with the
  number before and since, and a chart of the number after each match (also as a table).

A better number is never put down to the plan unless its practice shows in your logs, and even then only as something
that may have helped: matches change for other reasons too.

**Your earlier plans and how they went** does the same for every plan you kept, stopped ones too, each on the matches
of its own time (up to the next plan you kept, or its stop). The next brief tells your AI what the earlier plans asked
for, what was done and how they went. `elevendash plan --history` prints it.

### Your own coaching books

In Coaching with your own AI, open **Your coaching books** above Copy a brief and add coaching books you own, one or
several at once (EPUB, PDF, Markdown or text).

- The app cuts each into passages along its chapters and keeps them on your computer, in `books/` in your workspace:
  never in a backup, an export or a dashboard you share.
- For each measure worth practising, the brief brings in the passages that fit it best, found on your computer by
  keyword search (no AI is involved), numbered B1, B2 … Your AI cites them by number, the check accepts only the
  numbers that brief gave, and Your plan and the Training plan show where each cited passage is in its book (chapter
  and page).
- If your AI has your books already (uploaded to a project or chat), pick **My AI already has my books**: the brief
  then holds no passages and asks your AI to cite the book, chapter and page itself.
- With books added, the passages chosen for a brief go wherever you paste it.
- Reading a PDF needs pypdf, which the Windows app has (from source: `pip install elevendash[books]`). A scanned PDF
  holds pictures of its pages, not text, so it cannot be read.

### What works for you

The other side of the training plan: your three best serves, the stroke that wins you the most points against each kind of rally ball, the patterns that win clearly more than the rest, and where and how hard your winning shots go. Worked out again at every update, each line one click from the card and the replays behind it.

### Shot explorer

![A ranked list of the kinds of ball missed most, each with a bar for the miss rate against the other balls that came just as fast.](pages/img/shots.png)

The kinds of ball you miss most, each one click away from its replays, and a filter that finds any shot by the ball
that came at you: its spin, sidespin, side, depth and speed, and the stroke that sent it, and by your own stroke and
sidespin. Sidespin is light or heavy by how far it bends the ball, apart from topspin and backspin, so a side-top loop
counts as both. Chops and pushes (any ball
hit with backspin) are grouped by how heavy their backspin is, not split further by side or speed, so a weakness
against them shows up. Other balls are also split by the way their sidespin curves them. Every name is a rule on the ball as it left the bat, the same for both players, set by the
game's physics and the table: see `research/DEFINITIONS.md`. For the balls you pick it also has these views, one at a time, picked under Look at (the PDF prints
them all):

- **Side by side** (the first): a shot you landed and one you missed against a similar ball, on two 3D tables that
  play in step from the ball coming at you, your bat meeting it at the same instant on both.
- **Your strokes:** which stroke does best against these balls.
- **After you attack:** how often the attack wins the point there, how often it comes back, and how those points go.
- **Where they land:** a map of the far half with the points you win from each part of the table, by depth, by side
  and by direction (cross-court or down the line).
- **Speed, spin and timing:** how hard to hit. The share you land and the points you win at each speed off your bat,
  by whether the ball was still rising and how soon after the bounce you met it, with a speed by spin grid of what
  lands.
- **Over time:** the share you landed in each session, week or month with its likely range, apart from whether you
  won the matches.
- **Misses and landed:** your misses set against the shots you landed.

### Session goals

Before you play, pick up to three targets in the session report: a share of returns landed, points won on your serve, or the share you land against one kind of ball picked in the shot explorer. After the next import the session report and the session card say how each went, and a session with too few tries is not judged.

### Training journal

Under Coaching › Journal you can write down what the logs cannot know: a drill, a game setting, new equipment, a change of technique. Each entry is marked on the progress and form charts, and opens a before-and-since table: your matches from that day on against the four weeks before, measure by measure. Entries are kept with your match notes on your own computer, never in the dashboard file.

### Personal records

Under Progress by day, at the level you pick: the longest rally you won, your fastest shot that landed, your longest run of matches won and your best session, each one click from its replay, match or session.

### Form and stamina

![A line of matches won over the last 10 matches, with a band for the range chance allows.](pages/img/form.png)

Rolling win rates with the range chance allows, so a lucky week does not look like progress, and how you play from the first match of a session to the last. Your floor follows your weaker matches (where the lower quarter of your results ends), to show whether your bad days are getting better.

### Serves and returns

![The serves you miss and the hardest and easiest serve to face, then a bar for each side, spin and depth of serve showing how its points ended.](pages/img/serves.png)

Where points on each serve end: by the side, spin, depth and sidespin of the serve, for the AI's serves and your own. Below that, the first shots of a point as one pattern (your serve, the ball that came back and your third ball; or the AI's serve, your return, its next ball and your fourth), with the points you win from each pattern against your average, and its points one click from the replay.

### Online matches and ratings

![A line of your rating after each online match with a dot for every opponent's rating, three written notes, and a table of results against lower, equal and higher rated opponents.](pages/img/online.png)

A switch at the top turns the whole dashboard from your matches against the AI to your matches against people online. The online side adds your rating match by match, and your results set against what the ratings alone expect.

## Try it without a Quest

The demo is online at https://glki6.github.io/elevendash/demo/. To build it yourself:

```
elevendash demo
```

This writes `elevendash-demo/`: seven sessions of made-up matches, four against the AI and three online, built into a dashboard at
`elevendash-demo/site/index.html`. The logs are generated (`src/elevendash/sample.py`) and hold no account data.
`elevendash --dir elevendash-demo app` opens it in the app.

## Against the AI, and against people online

elevendash is built for matches against the AI, and nearly all of its testing is on them. Against the AI, the game
logs every ball contact by both players, so everything on the dashboard works: the replay, rally and serve analysis,
the 11hero metrics for both sides, the match and session cards and the training plan.

Matches against people online are the dashboard's second side. A switch at the top of the page turns all of it from
your AI matches to your online ones: the same session report, training plan, shot explorer and breakdowns, added up
over your online matches and worded for an opponent. The two sides are added up apart, so neither changes the other's
totals. The log holds your own shots as ball contacts and your opponent's as the messages their game sends. It also
holds both players' ratings as each match starts and what a ranked match is worth, so the online side adds your rating
match by match and your results against lower, equal and higher rated opponents, set against what the ratings alone
expect. No opponent's name appears anywhere.

The online side should work, but treat it as untested. It is built and checked on generated matches, and on one real
online match, where every hit of both players and their metrics matched 11hero's. One match cannot show what a
season of online play looks like, so expect rough edges, and please report them (see `CONTRIBUTING.md`).

## Privacy first

Eleven's log files contain your **Eleven and Meta account tokens**, your platform user id and name, the names of people
you played online, and sometimes your location. elevendash keeps the logs in your workspace and never sends them
anywhere. The dashboard file holds match data only, never logs or tokens.

**Never share your `logs` folder, a raw log or a backup** (a backup is your logs in one file). For a bug report, start
with the diagnostic report: **Settings › Your data › Report for a bug…** in the app, or `elevendash diagnose`. It
holds versions, counts and the problems found in reading your logs, and nothing private (no log lines, names, ids,
tokens, addresses, paths, dates or scores). If a log is needed too, make a redacted copy and read it before you share
it:

```
elevendash redact logs/ALL-01.05.2026.6.30.00.PM.log redacted.log
```

The copy keeps only the lines elevendash reads (match starts and ends, scores, ball contacts, the paddle hand, and
each online match's ratings with the players' ids replaced by stand-ins), so it shows how a log reads and nothing else.

- `--game` also keeps every line about play: the game logic, ball physics, the AI, tracking, the serve and the score,
  and the ball machine; account, network, download and voice lines are left out.
- `--full` keeps every line. It is for a problem the short copy cannot show, and needs a closer read before you share
  it.

Both remove what they recognise as private from the lines they keep (tokens, ids, names, e-mail and network
addresses, and every other mention of those values).

For several logs at once, use **Settings › Your data › Export logs…** in the app, or `elevendash export-logs`. It
writes one zip of redacted copies to `export/logs`, with a `README.txt` that says what was kept. Pick what each copy
keeps: game lines (the default), the dashboard's data only (enough for someone to read your matches in their own
Eleven Dashboard with **From files…**), or every line; and all your logs (the default) or the ones you tick. If a
copy still holds something that should have been taken out, nothing is written.

The only network requests elevendash makes go to your own Quest on your own network, to a speech server if you set
one for the trainer (the tip's text, nothing else), and to your own AI if you connect one for coaching (the brief and
the fix message, nothing else).

- Importing is two read-only calls (`/getListing` and `/downloadFile`); the trainer makes the same two calls while it
  is on.
- **Read the Quest** under the Ball machine manager makes the same two read-only calls for the game's ball machine file.
- It never deletes a file on the headset, and it writes there only when you press **Write to the Quest** or **Put
  back** (or run `elevendash machine --put` or `--undo`): one file, the game's ball machine settings
  (`settings/BallLauncherSettings.json`), after a copy of the one there is kept in `backups/ball-machine`.
- The app's server listens on this computer only (127.0.0.1). See `SECURITY.md`.

## From source

Python 3.10 or newer. No other packages are needed for the dashboard.

```
git clone https://github.com/glki6/elevendash.git
cd elevendash
python -m venv .venv
.venv\Scripts\activate            (Windows)     or     source .venv/bin/activate     (macOS, Linux)
pip install -e .[books]          (or pip install -e . without pypdf, which only PDF books need)
```

`packaging/windows/build.ps1` builds the Windows app with PyInstaller (`.github/workflows/release.yml` does it for
each release).

## Command line

Everything the app does also works as commands, for scripts and for people who prefer a terminal:

```
elevendash init ~/eleven                      a private folder for your logs and results
cd ~/eleven
elevendash fetch --quest 192.168.1.20         the address Eleven shows under File Sharing (remembered after this)
elevendash update                             fetch, build, print the session report, write the dashboard
```

Then open `site/index.html`. After every session, `elevendash update` again.

To get the logs over Wi-Fi: in Eleven open **Settings > Network Settings > File Sharing** and start it; it shows an
address such as `192.168.1.20:8090`. The computer must be on the same network. The headset keeps only its most recent
launches, so fetch after each session; elevendash keeps a copy of every log it has seen. No Wi-Fi sharing? Copy the
`ALL-*.log` files off the headset any other way (USB cable, a file manager) and run `elevendash import <folder>`.

| Command | What it does |
|---|---|
| `elevendash init [DIR] [--quest HOST]` | Make a workspace |
| `elevendash fetch [--quest HOST]` | Copy new logs from the Quest |
| `elevendash import PATH ...` | Copy logs from files or folders |
| `elevendash build` | Turn the logs into match data (`build/`, one JSON file per dataset) |
| `elevendash report` | Print the last session: results, notes, session and all-time win rates |
| `elevendash site [--out FILE] [--theme dark\|light]` | Write the dashboard (`site/index.html`) |
| `elevendash pdf [--out FILE] [--theme dark\|light]` | Print the dashboard to a PDF (needs Chrome, Edge or Chromium) |
| `elevendash update [--offline]` | fetch + build + report + site |
| `elevendash app [--shortcut] [--no-browser] [--port N]` | The dashboard in your browser with an Import button; `--shortcut` adds it to the Start menu and desktop (Windows) |
| `elevendash config [hand=auto\|right\|left] [theme=dark\|light]` | Show or change the workspace settings |
| `elevendash backup [--out FILE]` | One file with your logs, notes and settings, to move to another computer. It holds your account tokens: keep it on your own drives |
| `elevendash restore FILE [DIR]` | Unpack a backup into a new or empty folder and build its dashboard |
| `elevendash export [--format csv\|json] [--out DIR]` | Matches, points and shots as tables for other tools (`export/`, with `columns.txt`). Match data only |
| `elevendash coach [--length short\|standard\|detailed] [--out FILE\|-]` | A coaching brief to paste into your own AI chat (standard unless you pick another length), kept in `export/coaching` with the facts it gave, named after your newest match and the length (`--out` writes where you say, not kept; `-` prints it). Match data only, and passages from your own books if you added some |
| `elevendash plan [FILE\|-] [--keep]` | Checks your AI's answer to a kept brief (from a file, or pasted into the input) and keeps the plan if it passes (`--keep`: even if not), for the Training plan and `machine` to follow; if not, prints the message to paste back to your AI |
| `elevendash ask [--length short\|standard\|detailed] [--url URL] [--model NAME]` | Sends a brief to your own AI (the one connected in the app, or `--url`, with a key in `ELEVENDASH_AI_KEY` if it needs one), checks its answer and keeps the plan if it passes; if not, sends the fix message once, and leaves an answer that still does not pass in `export/coaching` for `elevendash plan` |
| `elevendash plan --history` | Every plan you kept, stopped ones too: what it asked, the ball machine practice of it your logs show, and how each target went in the plan's own time |
| `elevendash books [add FILE\|remove ID\|edit ID\|mode passages\|own\|search QUERY]` | Your own coaching books for the brief: list them, add one (EPUB, PDF, Markdown or text; `--title`, `--author`, `--lang`), correct or remove one, search them, or `mode own` when your AI has them already. Kept in `books/` on your computer, never in backups, exports or shared dashboards |
| `elevendash machine [--put\|--undo\|--out FILE] [--item KEY ...]` | The training plan's ball machine presets: list them; `--put` adds them to the game's ball machine file on the Quest (a copy of it is kept in `backups/ball-machine` first); `--undo` puts the newest copy back; `--out` writes the file here instead (reads the Quest only). `--item` picks the plan items or combos (keys as the list shows them); without it, the items of the plan from your own AI in use, or else every item still to work on |
| `elevendash share --last N \| --from DATE [--to DATE] \| --match KEY [--out FILE]` | A dashboard of some matches only (`share/`), to send to a coach |
| `elevendash demo [DIR]` | A workspace of made-up matches and its dashboard |
| `elevendash redact [--game \| --full] LOG OUT` | A copy of a log with only the lines elevendash reads (`--game`: and every line about play; `--full`: every line): no account, people or location data |
| `elevendash export-logs [--keep game\|dashboard\|full] [--log NAME ...] [--out DIR]` | Redacted copies of your logs in one zip (`export/logs`): game lines unless you pick another level, every log unless you name some |
| `elevendash diagnose [--quick]` | A report for a bug report (`diagnose/`): versions, counts and log problems, nothing private |

Add `--nice` to any command to run it at the lowest CPU priority. Commands use the workspace in the current folder,
or `--dir`, or `ELEVENDASH_HOME`.

### What a build keeps

- Logs are kept compressed (`.log.xz`, about 10 times smaller, nothing lost): each copy is read back and checked
  against the log before the plain one is removed. New logs are read first and compressed after the dashboard is
  written, so an import never waits for it: the app does it in the background (Settings says so while it runs) and
  stops it whenever something else needs the logs; `elevendash update` does it last. Logs kept as `.log.gz` by 1.2 are
  repacked as `.xz` the same way. Backups and redacted copies are plain logs, as the game wrote them.
- A build reads only the logs that are new or have grown since the last build. What each log reads as is kept in
  `build/parsed.sqlite`, so later builds take about half the time. Any SQLite tool can open it: one row per log, one
  per match. The ball machine practice each log shows is kept the same way, in `build/practice.cache`.
- These files hold your match data (no log lines or account details), so keep them private like the rest of the
  workspace. They are safe to delete at any time: the next build reads every log again.

## Sharing the dashboard

`site/index.html` is self-contained (about 5 MB for a few hundred matches; the data in it is compressed, and a browser
from 2023 or later unpacks it as it opens): send it as a file, or upload it to any
static host (GitHub Pages, Netlify, Cloudflare Pages). A view's level, session and match are kept in the address after
`#`, so a link can open a particular match. In the browser, Save as PDF prints it.

**Some matches only.** `elevendash share --last 1` (the last session; or `--from DATE --to DATE`, or `--match KEY`),
or **Share these matches…** in the app, writes a dashboard of just those matches into `share/`. It is built as if
they were all the matches you have, so nothing of the others is in the file: every number, chart and plan in it comes
from the shared matches, and sessions are counted among them. It holds no notes, journal or goals.

The dashboard opens dark; the switch at the top changes the look (dark or light), and the address remembers the
choice. `?theme=light` on the file's address, or `elevendash config theme=light`, changes what it opens with. The PDF
follows the same setting. The dashboard is in English only for now: its Traditional Chinese is still in the code,
unused (`CHINESE` in `src/elevendash/page.py` brings the language switch back).

## How it works

| Path | What it is |
|---|---|
| `src/elevendash/extract.py` | Log to matches, games, points, ball contacts (bat, table, net, floor) |
| `src/elevendash/health.py` | Warns after a build when a log does not read as expected, as after a game update that changes the log format |
| `src/elevendash/metrics.py` | Per-player match metrics with 11hero's definitions |
| `src/elevendash/names.py` | Every rule that names a ball or a shot (spin kinds, strokes, thirds of the table, bands): `research/DEFINITIONS.md` |
| `src/elevendash/builddata.py` | All dashboard datasets, including the written session notes and the training plan, by fixed rules |
| `src/elevendash/landing.py` | How a shot ended (into the net, long, wide …), as the point replay calls it |
| `src/elevendash/parsed.py` | What each log reads as, kept in `build/parsed.sqlite` so a build reads only new or grown logs |
| `src/elevendash/machine.py`, `practice.py` | Ball machine presets for the training plan, and the ball machine practice read back from the logs |
| `src/elevendash/facts.py`, `coach.py` | The coaching brief: the facts measured from your matches, each with an id, and the brief built from them |
| `src/elevendash/checks.py`, `plans.py` | The check of your AI's plan against its brief, the plans you keep, and how each one went |
| `src/elevendash/model.py` | Ask my AI: the brief sent to your own AI (any OpenAI-style chat server), the fix message once |
| `src/elevendash/books.py` | Your own coaching books: cut into passages and searched on your computer |
| `src/elevendash/trainer.py`, `speech.py` | The trainer's tips during play, and reading them through a speech server |
| `src/elevendash/web/` | The dashboard page (`index.template.html`), its small runtime, look and the d3 chart library |
| `src/elevendash/page.py`, `site.py`, `pdf.py` | The single-file dashboard and its PDF |
| `src/elevendash/i18n.py`, `web/zh-Hant.json` | The page's text, chart labels and written notes, keyed by the English, with the unused Traditional Chinese |
| `src/elevendash/voice.py` | The wording for matches against people: every sentence that names the AI or an AI level, reworded by rule |
| `src/elevendash/fetch.py`, `logstore.py`, `cli.py`, `workspace.py` | Getting logs, keeping them compressed, the command line, where your data lives |
| `src/elevendash/app.py`, `web/app.*`, `web/welcome.html` | The app: a local server, Import and Settings behind the dashboard's gear button, notes kept in the workspace |
| `src/elevendash/report.py`, `backup.py`, `export.py`, `diagnose.py`, `qr.py` | The printed session report, backups, exports, the bug report and the phone link's code |
| `src/elevendash/sample.py`, `redact.py` | Generated logs for the demo and tests; redacted copies of real logs |
| `packaging/windows/` | The Windows app (PyInstaller) and its release notes |
| `tests/` | `python -m unittest discover -s tests` |
| `integrations/claude_dashboard/` | Keeps a hosted copy of the dashboard on claude.ai in step with a workspace (optional) |
| `research/` | Calibration against 11hero; how balls and shots are named |
| `tools/pagetest/` | Opens a built dashboard in headless Chrome and Firefox and checks that it works: `python tools/pagetest/run.py site/index.html` |
| `tools/prepush/`, `tools/hooks/` | A check, run by git before every push, that nothing private from your workspace is about to be published |
| `tools/fxtest/` | Scroll tests in a private headless Firefox |

Coordinates are your view: your half of the table is z < 0 and +x is your right. Which side is your backhand comes
from the paddle hand the game records in the log: the hand of most of your matches against the AI, or of your online
matches if you have none against the AI (`elevendash config hand=left` or `hand=right` overrides it).

The Chinese wordings are in `web/zh-Hant.json`, unused while the dashboard is English only. Run
`python -I -c "import sys; sys.path.insert(0, 'src'); from elevendash import i18n; i18n.check()"` from the repository:
it lists text with no Chinese yet, entries nothing uses any more, and placeholders that do not match (with Chinese
off, only placeholders that do not match count as errors).

## Status

Version 2.1, and so far tested on one player's logs (Quest 3S, AI levels 75 to 100, a few hundred matches), plus
generated logs. The dashboard opens on your main level (the AI level with the most points in your last five sessions),
and its findings are written from your numbers by fixed rules in `builddata.py`. Logs from other headsets, game
versions and online matches are welcome (redacted): see `CONTRIBUTING.md`. What was planned, and what is not, is in
[`ROADMAP.md`](ROADMAP.md).

### What it has been tested on

| | Tested | Should work, not yet tested |
|---|---|---|
| Headset | Quest 3S | Quest 2, Quest 3, Quest Pro (the same game writes the same logs) |
| Eleven | the game as of early December 2026 | later versions, until an update changes the log format; the log check warns when a log does not read as expected |
| Play | against the AI, levels 75 to 100, a few hundred matches; one real online match | lower AI levels; a season of online play |
| Hand | right-handed | left-handed (checked only by setting `hand=left` on right-handed logs, and on generated online logs with the paddle hand set to left) |
| Computer | Windows 10 (the Windows app, and Python 3.12); the tests also run on Windows and Linux with Python 3.10 and 3.12 | Windows 11; macOS and Linux with pipx |
| Browser | Chrome and Firefox (every check of the page test) | Edge; Safari 16.4 or newer; any browser from 2023 or later |
| History | a few hundred real matches; 1,800 made-up matches (a 27 MB dashboard file that shows its first view in about a second) | longer histories; the file grows with the number of shots |

### Known limitations

- **Tested on one player.** The numbers and written findings are checked on one player's logs and on generated ones.
- **Online matches** are close to untested (see above).
- **Dates in the logs** are read as month/day/year, as the game writes them on a US-English headset. A headset set to
  another date format may give wrong dates or logs that do not read.
- **Only matches played to the end count.** A match stopped before the end (a restart, a quit, a match left during a
  game, or a crash, which the log cannot tell apart) is left out of every number. The notes at the bottom of the
  dashboard say how many were left out.
- **Shots hit after the ball was already dead** are counted as shots, as 11hero appears to count them.
- **Chance.** A change is called clear when chance alone would show one that large about one time in ten, so about one
  clear change in ten is still luck. How your plan is going is stricter: about one time in twenty. Points within one
  match are treated as separate tries, which makes the ranges a little too narrow.
- **Practice.** The logs show only practice on the game's ball machine, and only with the presets the dashboard put
  there for an item: other practice cannot count towards a plan.
- **The 2D replay** draws the ball in straight lines between the contacts the game logged; the 3D view's curves are
  worked out from the logged speeds, not measured.
- **Links to "Matches you pick"** refer to matches by their place in your history, so importing an older log later can
  change what such a link opens. Links to one match or one session are not affected.
- **The Windows app is not code-signed**, so Windows asks before the first start.
- **Your phone** reaches the app only through Tailscale; there is no other remote access.

## Backstory

I had never played table tennis before Eleven. I got into the game, wanted to get better at it, and wanted to know
what was losing me points instead of guessing. [11hero](https://11hero.com) showed me what match analysis for Eleven
can look like, and elevendash is inspired by it: the same kind of numbers, worked out on my own computer from the
game's logs, for the matches I play most, which are against the AI. I play with a
[SolidSlime paddle adapter](https://vrpingpong.net), made by the same people behind 11hero.

I am one player with one headset, so this is built around how I play. If it helps you improve too, or it gets
something wrong on your logs, I would like to hear about it.

## Licence

Copyright (C) 2026 glki6. elevendash is free software under the GNU Affero General Public License, version 3
(AGPL-3.0-only); see `LICENSE`. You may use, change, share and sell it, as long as whatever you share, changed or not,
comes with its full source code under the same licence. If you change it and let others use it over a network, offer
them its source code too.

The bundled D3 chart library is under the ISC licence. The Windows app's pypdf and the fonts of the dashboard and the
site are under their own licences; see `THIRD_PARTY_NOTICES.md`.
