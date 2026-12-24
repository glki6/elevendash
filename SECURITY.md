# Security and privacy

Eleven's game logs hold your Eleven and Meta account tokens, your platform user id and name, the names and ids of
people you played online, your location and the headset's device id. elevendash is built so that none of that leaves
your computer: logs stay in your workspace, the dashboard file holds match data only (and the plan from your own AI, if you use one), and the only network requests
(besides a speech server or your own AI, if you set one: below) go to your own Quest: two read-only calls to import (and two to read its ball machine file, when you press **Read the Quest**), and, only when you press **Write to the Quest** or **Put back** (or run
`elevendash machine --put` or `--undo`), one upload of the game's ball machine file, after a copy of the one there is
kept. No file on the headset is ever deleted. If you set a speech server for the trainer (**Settings › Trainer ›
Speech server**), the text of each tip read out goes to it, and nothing else; its key, if it needs one, is kept in
`elevendash.json`, never sent to the page or the phone, left out of backups and bug reports, and dropped when you
point the address at another server without giving a key for it.

The coaching brief is text you paste into an AI chat yourself; elevendash sends it nowhere unless you connect your AI
(**Ask your own AI › Connect your AI**, on the computer only). Then **Ask my AI** (or `elevendash ask`)
sends the brief, and the fix message when its answer needs one, to the address you gave, and nothing else; the AI's
key, if it needs one, is kept like the speech server's: in `elevendash.json`, never sent to the page or the phone, left
out of backups and bug reports, and dropped when the address moves to another server. Pasting the brief, or sending it
to an AI that runs online, sends what it holds to the company that runs that AI (when the address may be online, a
line under **Ask my AI** says so, on the phone too): the facts from your matches and, if you added your own coaching books
(**Ask your own AI › Your coaching books**, or `elevendash books`), the passages chosen from them for that brief. The books
and the passages cut from them stay in `books/` in your workspace: never in a backup, an export, a dashboard file or
a bug report, and the phone cannot list, add or remove them. With **My AI already has my books** the brief holds no
passages.

The app (`elevendash app`) runs a small web server for your browser. It listens on 127.0.0.1 only, refuses requests
whose Host is not its own address, and answers its import, settings and notes calls only when they carry a key that
is new each time it starts and is known only to the pages it served.

The phone link (**Settings › Phone**) is off until you turn it on. Then a second server listens on this computer's
Tailscale address only (100.64.0.0/10), so only devices signed in to your tailnet can reach it, over Tailscale's
encrypted connection; it is never on your Wi-Fi or the internet. Every request to it must also carry the phone key,
from the link or QR code or from the cookie the first visit leaves (HttpOnly, SameSite=Strict). **New link** makes a
new key and the old link stops working. From the phone you can import, change settings, copy the coaching brief
(which keeps it in `export/coaching`, as on the computer), ask the AI connected on the computer, and paste your AI's plan back, but not back up, restore, export or share, put ball machine
presets on the Quest, add or remove coaching books, open folders, make shortcuts, change the phone link, the speech server or the AI connection, or stop or restart the
app, and the phone is never told where your files are or the speech server's or the AI's address.

## Reporting a problem

Please report privately anything that could expose someone's data, for example:

- the dashboard file, the PDF or the build data containing something from a log beyond match data
- `elevendash redact` or **Export logs…** (`elevendash export-logs`) leaving an account, people or location value
  in its output
- `elevendash diagnose` (the app's **Report for a bug…**) writing anything from a log beyond counts and problems
- elevendash sending anything anywhere other than your own Quest, other than a tip's text to the speech server you
  set, or other than the coaching brief and its fix message to the AI you connected
- the speech server's or the AI's key reaching a page, the phone, a backup or a bug report
- a coaching book, or a passage cut from one, reaching a backup, an export, a dashboard file or a bug report
- elevendash writing anything on the Quest other than the ball machine file, or writing that without being asked
- a way to make `elevendash fetch`, or an import in the app, write outside the workspace
- a way for another computer, or a website open in your browser, to use the app's server

Use GitHub's private vulnerability reporting (the **Security** tab, then **Report a vulnerability**). Don't open a
public issue for these.

## Never attach a raw log

Not to an issue, a pull request, a discussion or a message. Start with the diagnostic report (**Settings › Your data ›
Report for a bug…**, or `elevendash diagnose`): it holds versions, counts and log problems, and nothing private. If a
log is needed to show a problem, make a redacted copy and read it before you share it. It keeps only the lines
elevendash reads; `--game` also keeps every line about play, and `--full` keeps every line, both with private values
removed (`--full` needs a closer read):

```
elevendash redact logs/ALL-01.05.2026.6.30.00.PM.log redacted.log
```

If your account token was ever in something you shared, sign out of Eleven on the headset and sign in again to get a
new one, and sign out your other sessions in the security settings of your Meta account. We cannot promise that this
ends the old tokens at once.
