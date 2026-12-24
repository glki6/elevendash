## What's new in 3.0.0

- **Works with Eleven 0.477.** 2.1.0 left out every match against the AI played on it. If you already imported those logs, the matches come back by themselves when you first open this version. Writing new ball machine presets is still tested only up to Eleven 0.464.
- **The new AI is kept apart.** Eleven 0.469 (18 December 2026) brought a new AI, so the same level is now a different opponent. The small arrow beside an AI level lists the game's patches you played it on. Tick the ones that level should count. Until you do, it counts the new AI once you have played 100 points against it there, and the old AI before that. Other matches stay in your match list, marked, but out of that level's numbers and plan. A plan from your own AI is still judged against the AI it was made for.
- **A new look.** The Overview, a session and a match show their longest rally over the table. Press **Play the rally** or **Watch in 3D**. Your score is always blue and the other side's is orange.
- **No more rebuilding by hand.** After you install a new version, the app builds your dashboard again by itself.
- **A fairer training plan.** A kind of ball is no longer called a weakness when there are too few other balls to compare it with. Balls you still need to work on come before those under **Already working**. New lines under the plan name balls that are only worse lately, and the points your serve faults cost.
- **Ask your own AI** is the new name for **Coaching with your own AI**. The brief now says how much of your play its numbers cover. Your AI can also work on your serve.
- **Notes are no longer lost.** A page left open on the computer could remove notes you wrote on your phone. A note typed just before you closed the page could be lost.
- **Other fixes.** An online match right after a match against the AI was counted as one against the AI. Left-handed players who only play online had forehand and backhand swapped. The replay button of a finding could play another level's points. A refused import could show **Failed to fetch** instead of the reason. Printing no longer closes texts you had opened.
- **After updating,** open the app and wait while it builds your dashboard. That takes about a minute, or longer with many matches. Your logs, notes, settings and kept plans stay. A few plan items may change, because the plan is now stricter. To update, see [Update the app](https://github.com/glki6/elevendash/blob/main/docs/app.md#update-the-app).

## What's new in 2.1.0

- **A training plan from your own weak spots.** Each kind of ball is now compared with your other balls that came just as fast, so a ball no longer tops the list only for being fast. Every kind you clearly miss or do not reach more often becomes a plan item, at most six, ranked by the points a match you would win back. The top of the plan adds it up: the points you lose a match, how many of them come from the plan's balls beyond your usual, and what the plan wins back. An item without a chart says why.
- **Combos that lose you points.** Two balls of the AI's in a row whose points you win clearly less often: its serve and its third ball, or its return and its fourth ball. Each combo can go on the ball machine as a drill that plays the two balls in order.
- **Ball machine manager.** Under Coaching, **Read the Quest** shows what the game's ball machine holds. Tick plan items and combos and **Add to the list below**, rename, remove or switch presets, and put them in drills, then **Write to the Quest** sends it all at once. Your own presets and drills stay. A copy of the file is kept first, and **Put back** undoes the write. It works with the game's drills, added in its December 2026 update. Quit Eleven and start it again to see the change.
- **Ball machine balls closer to the AI's.** Rally presets now use half the spread, so fewer of the machine's balls go long or into the net.
- **Names from the game's physics.** One rule names every ball and shot, for you and your opponent, against the AI and online: light and heavy backspin, topspin and heavy topspin, light and heavy sidespin, and short, middle or long by thirds of the table.
- **The replay in more places.** **Play all** plays the points of Find shots' list or of a pattern one after another, and **Replay** on each row of How you lose points and How you win points plays that row's points. **See these tries** on a plan item opens the balls it counts.
- **Your own AI works on the plan.** The coaching brief now carries the plan's items, and the check measures and judges your AI's plan against them.
- **Easier to use.** Focus follows you, every control is large enough to press on a phone, the charts work with the keyboard, and the home page reads on every background and fits a 320 px screen.
- Fixes: the ball the game puts away under the floor when the ball machine opens is no longer counted as a ball you played. The ball machine file is written the way the game writes it. A plan item already at its target no longer ranks above one still to work on. A preset whose name starts with a sign such as ① no longer stops adding from the plan.
- **After updating,** press **Settings › Rebuild from the logs** once (or import new logs): the plan, the combos, the ball machine manager and the coaching brief need data built by 2.1. Then copy a new brief for your AI: an answer to a brief copied before 2.1 is not checked, since 2.1 measures the plan another way. Your logs, settings and kept plans stay as they were. To update, see [Update the app](https://github.com/glki6/elevendash/blob/main/docs/app.md#update-the-app).

## What's new in 2.0.0

- **A new licence.** From this version elevendash is under the GNU Affero General Public License, version 3 (AGPL-3.0); see `LICENSE`. You may still use, change, share and sell it. Whatever you share, changed or not, must come with its full source code under the same licence, and if you change it and let others use it over a network, you must offer them its source code too.
- Nothing else changes for you: your logs, settings, plans and dashboard stay as they were. To update, see [Update the app](https://github.com/glki6/elevendash/blob/main/docs/app.md#update-the-app).

## What's new in 1.6.0

- **Ask my AI.** Connect your own AI under **Coaching with your own AI › Connect your AI**: the address of any server that takes OpenAI's chat requests, one on your own computer (Ollama, LM Studio, llama.cpp's server) or an online one with its key, then **Save and try**. **Ask my AI** then sits beside the Copy button: it sends the brief to your AI, checks the answer as if you had pasted it, sends the fix message back once when it needs one, and keeps a plan that passes. One that still does not pass goes into the paste box with its problems, to correct, ask again or keep anyway. **Stop waiting** lets a slow model go. A model on your own computer needs a context length that holds the brief and its answer (some 18,000 tokens for Standard); when a server cuts the brief, Ask my AI says so. You can ask from your phone too. On the command line: `elevendash ask`.
- **What Ask my AI sends.** The brief, and the fix message when there is one, to the address you gave, and nothing else. When that address may be online, a line under **Ask my AI** says so, on the phone too; the phone is never told the address or the key. The key stays on your computer, out of backups and bug reports, and is dropped when you point the address at another server.
- **The import checks the score.** The import report now says when points did not change the score (they look counted twice, which makes point totals and game scores too high) or when the score jumps from one point to the next (points between them were not read).
- The speech server's key is now dropped when you point its address at another server, and the phone is no longer told the speech server's address when it does not answer.

## What's new in 1.5.0

- **Coaching with your own AI.** Coaching now works with your own AI chat (ChatGPT, Claude, Gemini or one that runs on your own computer). **Copy a brief** gives it the coaching rules and the facts measured from your matches against the AI, in three lengths, and your AI answers with a plan. Paste its answer into **Paste your AI's plan**: the dashboard checks it against the facts of that brief (every number must come from a fact it cites, targets start from your measured numbers, ball machine presets must exist, known technique mistakes such as an open bat against topspin are caught) and, if something is wrong, gives you one message to paste back. A plan that passes is kept and leads the Training plan: its items come first, with its targets, cues and drills, and Ball machine training and the Overview follow it until you stop using it. The next brief tells your AI how the earlier plans went. Each brief is kept in `export\coaching` with the facts it gave. On the command line: `elevendash coach` and `elevendash plan`.
- **How your plan is going.** Under the plan in use, each item says what the plan asked (its drills) and what your logs show you did: the balls you played on the ball machine with its presets, read from the game's log, which shows no other practice. Each target then says whether there are enough tries to judge yet, whether the number is better or worse beyond chance, and whether you are at the target, with the number before and since, and a chart of the number after each match, also as a table. A better number is put down to the plan only as something that may have helped, and only when its practice shows in your logs. **Your earlier plans and how they went** does the same for every plan you kept, stopped ones too, each on the matches of its own time, and the next brief gives your AI the same. Your logs are read for ball machine practice at the next import, or at once with **Settings › Rebuild from the logs**. `elevendash plan --history` prints it all.
- **Your own coaching books.** Under **Coaching with your own AI › Your coaching books**, add coaching books you own (EPUB, PDF, Markdown or text), several at once. For each measure worth practising, the brief brings in the passages that fit it, found on your computer, for your AI to cite; the check accepts only the passages that brief gave, and your plan shows each one it cites and where it is from. If your AI already has your books, pick **My AI already has my books**. The books stay on your computer, in `books\` in your workspace: never in a backup, an export, a shared dashboard or a bug report. Pasting a brief into an AI chat sends what it holds (your match facts and, with books added, the passages chosen for it) to the company that runs that AI.
- **Misses called as the replay calls them.** Shot analysis and the brief name every miss of yours the way the point replay does: into the net, own side of the table, short of the net, long, wide or not reached.
- The dashboard, the app and the PDF are in English only.
- Fixes: the trainer no longer freezes when switched to the state it is already in. A log copied while the game was writing it is read in full at the next import. A damaged `.xz` copy is reported and compressed again instead of stopping an import. Settings can be saved from the phone again. A session that mixed AI levels now counts each match at its own level, and a match against the AI with no level is left out rather than put at a guessed level. Settings are written safely, so a crash midway leaves them whole.

## What's new in 1.4.0

- **Pick the trainer's voice.** **Settings › Trainer › Voice** lists the voices this computer or phone has, with **Try it**. **Automatic** now takes the most natural one that reads on the device. Voices marked *online* send the tip's text to the browser's maker to be read out; Edge on Windows and phones have natural-sounding ones.
- **Your own speech server.** Under **Speech server**, give the address of any server that takes OpenAI's speech requests: one on your own computer, such as Kokoro-FastAPI or openedai-speech, or OpenAI's own with your key. **Automatic** then uses it on the computer and your phone, and falls back to the device's voice if it does not answer. Only the tip's text is sent. The key stays on your computer, out of backups and bug reports.
- **Restart the app** in Settings, beside **Stop the app**: the page reloads by itself when the app is back.
- Export logs says plainly that **Everything** still takes out tokens, names, ids and addresses.

## What's new in 1.3.0

- **Faster builds.** What each log reads as is now kept in `build\parsed.sqlite`, so a build reads only the logs that are new or have grown since the last one. With two months of logs a build takes about half the time. The first build after updating reads every log once more to fill it. The file is safe to delete; the next build simply reads every log again.
- **Logs take even less space.** Imported logs are kept as `.xz`, about 10 times smaller than the log (`.gz` was about 7 times). Logs kept as `.gz` are repacked, each checked against its `.gz` before that is removed, so nothing is lost. Versions before 1.3 can't read `.xz` logs, so once you have updated, stay on 1.3 or newer.
- **Imports don't wait for compressing.** New logs are read and the dashboard is updated first; the logs are compressed afterwards, in the background, at the lowest priority. Settings shows "compressing logs in the background" while it runs, and anything else that needs the logs (an import, a backup, an export) stops it first. The first start after updating repacks your `.gz` logs the same way.
- **Export logs.** **Settings › Your data › Export logs…** writes redacted copies of your logs to one zip in `export\logs`, to look into your play with other tools or to share. Pick what each copy keeps: **Game lines** (the default: every line about play, with account, network and voice lines left out), **Dashboard data only** (just what Eleven Dashboard reads, so someone can open your matches in their own dashboard with **From files…**), or **Everything**; and all your logs (the default) or the ones you tick. Private values are taken out of every line kept, and if one is still there, nothing is written. On the command line: `elevendash export-logs` and `elevendash redact --game`.
- **Redacting is about 4 times faster**, with exactly the same copies as before.

## What's new in 1.2.1

- **Coaching brief in three lengths.** Pick one before you copy; each shows its size for your data. **Short** is the brief as it was, about 1,500 words for one player: small enough for a small model. **Standard**, now the default, is about twice as long: it adds why and how to practise every plan item and how it went session by session, the balls you miss most, serves and returns, matches won against lost, your form, and more sessions and notes. **Detailed** is about four times as long: it adds ball machine settings for every item, the kinds of serve both ways, how a session goes from its first match on, how you do at each difficulty, and a longer history, for a large model or a coach. The button names the length (**Copy the standard brief**), and each length is kept as its own file in `export\coaching`. On the command line: `elevendash coach --length short|standard|detailed`.

## What's new in 1.2.0

- **Ball machine training.** Every item of the training plan now comes with settings for Eleven's own ball machine that send you the ball the item is about, worked out from the AI's balls in your recent sessions. Tick the items to work on under **Ball machine training** in Coaching (or press **Train this** on an item), then press **Train in game**: the presets go into the game's ball machine. Quit Eleven and start it again, then open Practice › Ball machine. They are numbered after your own presets, which stay as they were, switched off. The page lists the numbers, and **Put back** undoes it.
- **Coaching brief.** One short page with your training plan, its drills and ball machine settings, the findings and your recent sessions, to paste into an AI coaching tool or give to a coach. **Copy the brief** copies it in one click, and each brief is kept in `export\coaching`.
- **Trainer.** Turn it on under **Settings › Trainer** while you play the AI: it reads the headset's log and gives a tip after each game and one for the match, on screen and read aloud. Eleven saves its log only about every 10 seconds, so a game's tip comes 12 to 22 seconds after the game; by default the trainer speaks after the match. You can have it speak after each game or not at all, and set how often it looks.
- **Less to read.** Coaching, Shot analysis, the session report, Progress and Tactics show less text up front. Nothing that holds a number is gone: the rest is under **In full** or a fold, and the PDF prints all of it. Shot analysis shows one view at a time, picked under **Look at**.
- **Logs take less space.** Imported logs are kept compressed, about 7 times smaller. Each copy is read back and checked against the log before the uncompressed one is removed, so nothing is lost. Logs you already have are compressed at your next import. Backups still hold the logs as the game wrote them.
- Settings shows one language at a time.
- The app now writes to your headset, but only when you press **Train in game** or **Put back**: one file, the game's ball machine settings, after a copy of the one there is kept in `backups\ball-machine`. It never deletes anything on the headset.

## What's new in 1.1.2

- The gear's menu works from the keyboard: Tab moves into it when it opens and on through it, and Shift+Tab goes back.
- The welcome screen has its own light or dark and 中 or Eng switches, and the app opens in what you pick there.
- The page and browser tab are called Eleven Dashboard, with the app's icon.
- The match list shows the date with each match's time.
- See it on a best serve opens Your serves at that serve's row and marks it.
- Clearer wording in a few places: what "best" serves means, where the journal points you, and the Import and phone settings named as the app names them. The Overview mentions your last day only when it holds more than your last session.
- The headset address box reads full-width digits, colons and stops, turns away anything that isn't a real address, and says so plainly when the port number is out of range. Started again right after Stop, the app waits a moment for its usual port instead of failing.
- At phone width the Older and Newer buttons stay together, and Jump to moves out of the way as you scroll down.
- Screen readers hear an import's stage once instead of every log line, and the gear says when it has something new to read.
- The demo's shots are met at realistic times after the bounce, so Time from the bounce and Still rising have something to show. The README and website screenshots match the updated demo.
- For contributors: the pre-push leak check no longer flags screenshots by chance.

## What's new in 1.1.1

- The welcome screen follows your language and theme, says when it is checking the connection, and shows import progress and results under its own buttons. If an import fails, you can try again from there.
- Logs with no finished match keep you on the welcome screen and say why, instead of opening an empty dashboard.
- Rolling results, Your floor and Recent form work from 10 matches when you don't have 20 yet, and Patterns shows something sooner.
- Errors read as plain sentences that say what went wrong, without technical wording.
- Reading the settings no longer fails when it catches the file halfway through being saved.

## Eleven Dashboard for Windows

1. Download **Eleven-Dashboard-windows.zip** below and unzip it anywhere (Documents, for example).
2. Open the folder and double-click **Eleven Dashboard.exe**. The app isn't code-signed, so Windows may show "Windows protected your PC" the first time: choose **More info**, then **Run anyway**.
3. The app opens in your browser on a welcome screen. On the headset, start File Sharing in Eleven (**Settings › Network Settings › File Sharing**). Type the address it shows into the welcome screen, press **Check the connection**, then **Import the logs**.
4. Your dashboard opens. After every session, press **Import new logs** (behind the gear button at the top). Under the gear's **Settings**, **Add to Start menu and desktop** lets you open the app from there next time.

Your logs and results are kept in `Documents\elevendash` on your computer and are never uploaded anywhere.

**Updating:** stop the old app (**Settings › Stop the app**), delete its folder and unzip this one in the same place. Your data is not in the app's folder, so it stays as it is.

**Checking the download:** `Eleven-Dashboard-windows.zip.sha256` below holds the zip's SHA-256; compare it with `Get-FileHash Eleven-Dashboard-windows.zip` in PowerShell. The zip also has a build attestation: `gh attestation verify Eleven-Dashboard-windows.zip --repo glki6/elevendash`.

On macOS or Linux, or on Windows with Python 3.10 or newer: `pipx install git+https://github.com/glki6/elevendash`, then `elevendash app`. See the README.
