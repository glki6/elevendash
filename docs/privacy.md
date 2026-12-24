# Privacy and sharing

What Eleven's logs hold, what elevendash does with them, and how to share something safely. To report a security
problem, see [SECURITY.md](../SECURITY.md).

## What is private

Eleven's log files hold your **Eleven and Meta account tokens**, your platform user id and name, the names of people
you played online, and sometimes your location.

| Safe to share | Never share |
|---|---|
| The dashboard file, a match card, a session card | A raw `ALL-….log` file |
| A CSV or JSON export | Your `logs` folder |
| The report from **Report for a bug…** | A backup, which holds your logs |

The dashboard file holds your match data: scores, points, shots and dates. It never holds tokens, ids or opponents'
names. Notes, goals and your journal are left out too. If you use a plan from your AI, the plan is in the file, with the
titles, authors and pages of the books it cites. **Share these matches…** leaves it out.

If you ever shared a raw log, sign out of Eleven on the headset and sign in again to get a new token. Also sign out your
other sessions in the security settings of your Meta account. We cannot promise that this ends the old tokens at once.

## What elevendash contacts

| What | When | What is sent |
|---|---|---|
| Your own Quest, on your Wi-Fi | You import, read the ball machine, or have the trainer on | Read-only requests |
| Your own Quest, on your Wi-Fi | You press **Write to the Quest** or **Put back**, or run `elevendash machine` with `--put` or `--undo` | The ball machine file, after a copy of the old one is kept |
| Your speech server | Only if you set one for the trainer | The text of each tip, and a test sentence when you try it |
| Your AI | Only if you connect one, when you press **Ask my AI** or run `elevendash ask` | The coaching brief, and one message to fix the answer if it needs it |
| Your AI | Only if you connect one, when you press **Save and try** | A test line |

elevendash never deletes a file on the headset. Two things go through other programs: a voice marked *online* sends
the tip's text to the maker of your browser, and the phone link uses Tailscale.

## Report a problem

Start with **Settings › Your data › Report for a bug…**, or `elevendash diagnose`. It writes versions, counts and the
problems found in your logs. It holds no log lines, names, ids, addresses, dates or scores.

## Share a log

If someone needs to see a log, share a redacted copy. **Read it before you send it.**

In the app, press **Settings › Your data › Export logs…**, pick what the copies keep, and press **Export**. The app
writes one zip to `export/logs`.

| Choice | What the copies keep |
|---|---|
| **Game lines** | Every line about play, without account, network, download and voice lines. For analysis in other tools |
| **Dashboard data only** | Only what elevendash reads. Enough for a friend to import into their own dashboard |
| **Everything** | Every line. For a problem that the other two do not show. Read this one most closely |

Each choice takes out the tokens, ids, names, and e-mail and network addresses that elevendash recognises. If one of
them is still in a copy, nothing is written. elevendash cannot recognise everything, so a finished export is no proof
that a copy is anonymous.

If you installed with Python, you can also copy one log from the command line. Run this in your elevendash folder:

```
elevendash redact logs/ALL-01.05.2026.6.30.00.PM.log redacted.log
```

This keeps only what elevendash reads. `--game` keeps every line about play, and `--full` keeps every line.
