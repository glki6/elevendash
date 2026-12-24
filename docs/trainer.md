# Trainer

The trainer watches your match against the AI and gives you one thing to work on after each game. Online matches get no
tips.

## Turn it on

1. Start File Sharing in Eleven (**Settings › Network Settings › File Sharing**).
2. In the app, open **Settings** and tick **Trainer**.
3. Play.

After each game a card shows the score and a tip from that game's points, such as your serve, your returns on one
side, or slower balls. After the match, one more card shows the result and what cost you most.

Untick the trainer when you stop playing.

## Choose when it speaks

| **Say the tips** | What happens |
|---|---|
| **After the match** | Reads out the match's tip. This is the default |
| **After each game** | Reads out every tip |
| **Never: on screen only** | Shows cards only |

Each computer and phone remembers its own choice.

A tip comes 12 to 22 seconds after a game ends, because Eleven saves its log only about every 10 seconds. The next game
has often started by then. So the app speaks after the match, unless you change it. **Look at the Quest's log** sets how
often the app checks, but checking more often than every 10 seconds gains little.

## Choose a voice

**Automatic** takes the most natural voice your device has. To pick another, choose it under **Voice** and press
**Try it**. Voices marked *online* send the tip's text to the maker of your browser.

To use a speech server of your own:

1. Under **Speech server**, type the address of any server that takes OpenAI's speech requests
   (`…/v1/audio/speech`). Kokoro-FastAPI and openedai-speech run on your own computer. OpenAI's own server needs a key.
2. Press **Save and try**. It reads out a sentence.

**Automatic** then uses that server on the computer and on your phone. If the server does not answer, the device's own
voice reads the tip. Only the tip's text is sent. The key goes only to that
server, and is left out of backups and bug reports.
