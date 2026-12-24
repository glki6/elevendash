# Coaching with your own AI

elevendash has no AI of its own. It writes a brief of facts from your matches for the AI you already use, such as
ChatGPT, Claude, Gemini or a model on your own computer. Your AI answers with a coaching plan, and the dashboard checks
it against your numbers.

It is all under **Coaching › Training plan**, in **Ask your own AI**.

The facts are about the ball only. The game does not log your body or your bat.

## Get a plan by copy and paste

1. Pick a length. **Standard** suits most AI chats, **Short** a small model, and **Detailed** a large one.
2. Copy the brief and paste it into your AI chat.
3. Paste the whole answer back into the dashboard and press **Check the plan**.

If the check finds a problem, it gives you a message to paste back to your AI. It looks for numbers that are not in the
brief, targets that do not start from your own numbers, ball machine presets that do not exist, and known mistakes in
technique.

A plan that passes is kept under **Your plan**. Its items come first in the training plan, with its targets, cues and
drills, until you stop using it.

## Let the app ask your AI

1. Open **Connect your AI** and type the address of a server that takes OpenAI's chat requests
   (`…/v1/chat/completions`). It can be on your computer (Ollama, LM Studio, llama.cpp) or online with a key (OpenAI,
   OpenRouter, Groq).
2. Press **Save and try**.
3. Press **Ask my AI**.

The app sends the brief, checks the answer, and sends the fix message once if the answer needs it. If the plan still
does not pass, you can correct the answer, ask again, or keep the plan anyway.

A model on your own computer can take minutes. It also needs a context length that holds the brief and the answer,
which is about 18,000 tokens for **Standard**. Some servers start at 4,096 and cut the rest. The app tells you when it
sees that.

## See how the plan is going

**How it is going**, under **Your plan**, keeps these apart:

- **What the plan asked for:** its drills and targets.
- **What you did:** the balls you played on the ball machine with the item's presets. This is the only practice the
  game logs, so other practice does not show.
- **What changed:** the number before and since, whether there are enough tries to judge it, and whether it moved more
  than chance explains.

If the game logged no practice, a better number is never credited to the plan. If it did, the plan may have helped, but
matches change for other reasons too. **Your earlier plans and how they went** does the same for every plan you kept,
and your next brief tells your AI about them.

## Add your own coaching books

1. Open **Your coaching books** and press **Add books…**. You can add EPUB, PDF, Markdown and text files.
2. Copy a new brief.

The brief now holds the passages that fit your weak spots best, found by keyword search on your computer. Your AI cites
them by number, and the plan shows the chapter and page of each one.

- If you uploaded your books to your AI yourself, pick **My AI already has my books**. The brief then holds no passages
  and asks your AI to cite them.
- A scanned PDF holds pictures and no text, so it cannot be read.
- PDF books need pypdf. The Windows app has it. With pipx, install
  `"elevendash[books] @ git+https://github.com/glki6/elevendash"`.

## What leaves your computer

Nothing, until you paste a brief or connect an AI. A brief holds match data, and passages from your books if you added
some. It has no log lines, tokens or account details. An AI that runs online gets everything in the brief, and the app
says so when the address you gave may be online.

Your books stay on your computer. Your AI's key goes only to your AI's server. Neither is ever in a backup, a CSV or
JSON export, or a dashboard you share.

A plan you use is different. Its text is in your dashboard file, with the titles, authors and pages of the books it
cites. **Share these matches…** leaves the plan out.

Every brief you copy or send is also kept in `export/coaching` in your folder, with the passages it holds. Leave those
files out if you share that folder.
