# Use the app

How to do the everyday jobs in Eleven Dashboard. To install it, see [Get started](../README.md#get-started), or
[the steps for Windows with Python](#install-with-python-on-windows).

**Import new logs** and **Settings** are behind the gear button at the top right. A dot on the gear means that the app
has something to tell you.

## Import a session

1. On the headset, open Eleven and start **Settings › Network Settings › File Sharing**. Keep the game open.
2. In the app, press **Import new logs**.

The app copies the logs that are new, builds the dashboard again and reloads the page with your new session. The
headset keeps only its latest logs, so do this after every session.

If the Quest does not answer, compare the address in **Settings** with the one the headset shows now.

A game update can change how the logs are written. If a log does not read as expected, the gear button shows a dot, and
the panel behind it says why.

**Without Wi-Fi sharing,** copy the `ALL-….log` files off the headset another way, such as a USB cable. Then use
**From files…**.

## Open and stop the app

- **To open it,** use **Eleven Dashboard.exe**, or type `elevendash app` in a terminal. **Settings › Add to Start menu
  and desktop** gives it an icon on Windows.
- **To stop it,** press **Settings › Stop the app**. It also stops by itself 20 minutes after you close the last
  dashboard tab, unless the phone link is on.

## Update the app

Your logs, notes and results are in your own folder, so an update does not touch them. It is `Documents/elevendash`,
unless you chose another with `--dir` or `ELEVENDASH_HOME`. **Settings** shows where it is and opens it. To be safe,
press **Settings › Your data › Back up everything…** first.

First press **Settings › Stop the app**. Then:

- **Windows app:** download the new zip from the [latest release](https://github.com/glki6/elevendash/releases/latest).
  Delete the old **Eleven Dashboard** folder and unzip the new one in the same place. Then open **Eleven
  Dashboard.exe**. If you put it somewhere new, press **Add to Start menu and desktop** again, and untick and tick
  **Start with Windows** if you use it.
- **pipx:** run `pipx install --force git+https://github.com/glki6/elevendash` for the newest code. For one release, add
  its tag, such as `@v3.0.0`.
- **From source:** run `git pull`, then `pip install -e .` in your environment.

Then open the app. After a new release it builds your dashboard again by itself. That takes about a minute, or longer with
many matches. After any other update, press **Settings › Rebuild from the logs**. If you use only the command line, run
`elevendash build`, then `elevendash site`.

### Check a download

Each release has a SHA-256 checksum file and a GitHub build attestation, which says that this repository's release
workflow built the zip. Use either one:

- Open PowerShell and run `Get-FileHash $HOME\Downloads\Eleven-Dashboard-windows.zip`. Compare the result with
  `Eleven-Dashboard-windows.zip.sha256` from the release page. Capital and small letters do not matter.
- Run `gh attestation verify Eleven-Dashboard-windows.zip --repo glki6/elevendash`.

## Open it on your phone

You need [Tailscale](https://tailscale.com) on the computer and the phone, signed in to the same account.

1. In **Settings**, tick **Open on my phone**. If Windows asks whether to allow the app on private networks, allow it.
2. Scan the code with the phone's camera.

The phone shows the same dashboard and can import too, from anywhere, while the computer is on and the app is running.
Tick **Start with Windows** to have the app running from sign-in. If you lose the phone, press **New link**: the old
link stops working.

## Share some matches with a coach

1. Open **Progress › Compare** and pick sessions or matches under **Matches you pick**.
2. Press **Share these matches…**.

The app writes a dashboard file to `share` in your folder. It is built as if those matches were all you have, so
nothing of the others is in it. Your notes, journal and goals are left out as well.

To share everything, send `site/index.html` from your folder. It is one file and works offline. You can also put it on
any static host, such as GitHub Pages or Netlify. **Save as PDF** on the Overview gives you a version to print. If you
use a plan from your AI, that plan is in both.

To post one result as a picture, open **Match card** or **Session card** in Match review and press **Save picture**.

## Back up, move and export

These are in **Settings** under **Your data**:

- **Back up everything…** writes one file with your logs, notes and settings to `backups`. To move to another
  computer, choose **Restore from a backup…** on the welcome screen there. A backup holds your account tokens, so keep
  it on your own drives and never send it.
- **Export as CSV** and **Export as JSON** write your matches, points and shots to `export` as tables. The file
  `columns.txt` says what each column holds.
- **Export logs…** and **Report for a bug…** are for sharing a problem. See [Privacy and sharing](privacy.md).

## Change a setting

| Setting | What it does |
|---|---|
| **Quest address** | The address Eleven shows under File Sharing |
| **Paddle hand** | **Auto** reads it from the logs. **Right** and **Left** set it yourself |
| **Theme it opens in** | Dark or light. The button at the top right switches it for now |
| **Trainer** | Tips while you play. See [Trainer](trainer.md) |

## Install with Python on Windows

These steps are for someone who has not used Python before.

1. Install [Python](https://www.python.org/downloads/) and [Git](https://git-scm.com/downloads). Keep the choices that
   the installers offer.
2. Open the Start menu, type `PowerShell` and press Enter.
3. Run these two lines, one after the other. They install pipx, which keeps the app apart from your other programs.

   ```
   py -m pip install --user pipx
   py -m pipx ensurepath
   ```
4. Close PowerShell and open it again.
5. Install the app and open it:

   ```
   pipx install git+https://github.com/glki6/elevendash
   elevendash app
   ```

The app opens in your browser. For an icon, press **Settings › Add to Start menu and desktop**.
