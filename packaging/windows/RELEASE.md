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

**Updating:** stop the old app (**Settings › Stop the app**), then unzip this one over it. Your data is not in the app's folder, so it stays as it is.

**Checking the download:** `Eleven-Dashboard-windows.zip.sha256` below holds the zip's SHA-256; compare it with `Get-FileHash Eleven-Dashboard-windows.zip` in PowerShell. The zip also has a build attestation: `gh attestation verify Eleven-Dashboard-windows.zip --repo glki6/elevendash`.

On macOS or Linux, or on Windows with Python 3.10 or newer: `pipx install git+https://github.com/glki6/elevendash`, then `elevendash app`. See the README.
