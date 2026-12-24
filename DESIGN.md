# Design spec for the new layout

This is the design spec for the reorganisation described in `ROADMAP.md` ("After the features: a new layout"),
built in v1.0.0. It records what the page is for, what an audit of v0.19.0 found, the rules the layout has to
meet, which outside advice was taken and which was left out, and the layout that was chosen.

## What the page is for

One player, after a session or between sessions, on a desktop browser or a phone, asking one of six questions:
how am I doing, what happened, am I getting better, what wins me points, how well am I hitting the ball, what should I
work on. They come to read an answer and then check the evidence behind it. It is a working tool and a report, not a
showcase: familiar controls, restraint, and exact numbers matter more than expression.

## Audit of v0.19.0

Measured on a well-used workspace, with every "In full" and "How to read this" closed.

| | Desktop (1440 x 900) | Phone (375 x 812) |
|---|---|---|
| Page length | about 29 screens | about 53 screens |
| Longest section | Shot explorer, 7.7 screens | Shot explorer, 12 screens |

- 11 sections, 33 sidebar links, about 70 cards.
- The AI level is one setting for the whole page, but its picker is repeated in seven places, and Find shots has a
  level filter of its own.
- 20 tab groups, 17 dropdowns, 64 open-and-close blocks (28 "How to read this", 19 "In full").
- On a phone about 800 controls are on the page at once, and nearly all are under 44 px tall.

What is hard today:

1. **Finding a card.** The order is the order things were built in. Rally shots by type and the 11hero metrics appear
   twice (per match and per level); serve analysis is split between Serves and returns and Breakdown by AI level.
2. **Knowing what you are looking at.** The level picker that governs a card is often screens away from it, in
   another section's heading.
3. **Getting the answer.** The Overview states the record, then the page moves straight into detail. The findings that
   are worth the most points sit two thirds of the way down.
4. **Getting back.** A finding that opens the replay moves the page; Back returns, but only one step.
5. **Length on a phone.** The sidebar becomes a menu, and after that the page is one 53-screen scroll.

What works and stays: the finding-first cards with the detail behind "In full"; "How to read this" on every chart;
the one replay that every list of points opens; both themes; both languages; the PDF; the page test.

## Principles, in order

Where two pull against each other, the earlier one wins.

### 1. Information architecture

- Six areas, one per question, plus About these numbers. Every card lives in exactly one area. A number may be
  repeated on the Overview; a card may not.
- Each area is ordered the same way: scope and controls, then the answer in three to five numbers, then the main
  trend or problem view, then breakdowns, then the detail table.
- Tactics and Shot analysis stay apart: what you choose to play, and how well you play it.
- At most nine cards are open in view at once. More than that sit closed to their finding, or in another part.

### 2. Readability

- A card leads with its finding as a sentence and one number. The answer of an area is readable in a few seconds
  without hovering over anything.
- Running text is 60 to 75 characters wide in English; Chinese text is set at the same box width, so it runs shorter.
- One type scale with a ratio of about 1.2. Running text keeps fixed sizes. Only headlines, scores and big numbers
  follow the width of the page. The file carries its own typefaces, because it has to work offline. Numbers are
  tabular and right-aligned in tables.
- A tooltip never holds the only copy of a number.

### 3. Useful density

- Width adds columns (one, two, then four); no half-empty card in a row.
- Tables are allowed to be dense; prose is not. A table wider than its card scrolls inside the card, never the page.
- Empty and thin data say so in words ("12 shots so far; 30 are needed"), never as a chart of two points: a line
  chart of fewer than three points is left out and its sentence stays.

### 4. Analytical accuracy

- Every number is worked out exactly as today. The reorganisation moves cards; it does not change a formula.
- One scope bar says what the page is about: AI or online, which level, how many matches and points, and the dates.
  A card that looks at other data says so on the card. A period filter appears only where numbers are worked out on
  the page.
- Each headline number has one baseline, named beside it. A rate over a small base shows the count, greyed, not a
  bare percentage.
- Bars and areas start at zero. Any other rate axis steps in 10 points (5 when the values span under 20, 20 when steps
  of 10 would draw more than six lines), shows at least 20 points and stays within 0 to 100 (`ER.rateAxis`). Missing
  values are gaps and read "–".

### 5. Discoverability

- Every finding opens its evidence: its points in the one replay, with Back to where you were, however many steps.
- The area, the part of it, the level and the picked match or session are kept in the address after `#`, so reload,
  Back and a shared link all restore the view.
- Everything works from the keyboard, with a visible focus ring. Single-key shortcuts are off while typing.
- Touch targets are at least 44 px on a phone and 24 px elsewhere.

### 6. Consistency

- One look for each comparison, everywhere: you and the AI, landed and missed, won and lost, now and before. The
  thing being compared against is always the quieter one (a ring, grey, or dashed), and never told apart by colour
  alone.
- A category keeps its colour across every chart. Series colours are checked with a colour-blindness validator
  against both themes' surfaces before they ship.
- The same control looks and behaves the same in every card: level, period, show more, sort.
- Motion only shows a change of state, is over in about a quarter of a second (a bar may take half a second to
  fill), and respects the reduced-motion setting. Controls keep to two timings: 150 ms for a colour, 220 ms for a
  movement. The ball is the exception: its hop takes as long as its height needs (see [The marks](#the-marks)).

## Fixed

- One self-contained HTML file that works offline; plain HTML and JavaScript with the bundled D3; no new runtime
  dependency.
- English and Traditional Chinese throughout, dark and light themes, AI and online kept apart.
- The look starts from the current blue theme (the colours in `look.json`). A new layout may refine it, not replace
  it with another palette.
- The PDF keeps its own linear order with everything open and every value printed. Nothing in it depends on hover,
  on a tab, or on the address.
- Import, backup, export, sharing and the phone link stay with the app, not the page: behind a gear button in the
  page's bar when the app serves it, and absent from the file you send to someone.

## Taken from outside, and left out

Read as reference only: the web interface guidelines from Vercel Labs, three dashboard and data-visualisation skill
repositories (MMS-21/agent-skills, abdiraimov-otabek/dashboard-design-skill, SvaraNova/skills), and how Intervals.icu,
Strava, TrainingPeaks, Linear and TradingView lay out dense data. Nothing from them is installed or run.

Taken: overview first and detail on demand; the fixed order of an area; one scope and one comparison per view;
state in the address; a pinned summary above the sub-views of one match or session; a shared, lockable cursor across
stacked time charts; direct labels for five series or fewer; targets, focus and reduced motion; numbers through one
formatter per language.

Left out, and why:

- Marketing-page advice (heroes, calls to action, title case): this is a tool.
- "No sentences on a dashboard, no insight cards": the coaching text is the point of this page. The rule is kept for
  tables and charts, which carry no commentary of their own.
- Anything that needs a server or a framework: one request per card, server-side downsampling, retry buttons, React
  and Tailwind specifics.
- A wall of charts the reader arranges: it brings the long page back, and its arrangement could only live in one
  browser's storage.
- Sideways-scrolling tab rows on a phone: a phone gets a short fixed bar or a menu.

## The layout: six areas

Three concepts were drawn on the six areas and the rules above, and reviewed on real data:

- **A. One page, in order.** Still one scrolling page, grouped by question, every card closed to its finding. Ruled
  out: it is still the longest of the three.
- **B. Six areas, one on screen at a time.** Chosen.
- **C. Workbench.** A list of findings beside the picked card, arrow keys and a jump-to box. Not built: the biggest
  rebuild, and it reads less like a report.

### As built

- **The bar.** Its first row holds the name, the six areas and the theme and language switches. Its second row is the
  scope: AI or online, the AI level, and how many matches and points that is, with their dates. On a wide screen the
  bar stays at the top while the page scrolls. Under 800 px the six areas move to a bar along the foot of the screen,
  each at least 44 px tall, and the top bar scrolls away with the page. That foot bar steps aside while you scroll
  down and comes back when you scroll up, reach the end, or open an area.
- **An area** opens with one headline and with its parts as one row of buttons: "All" and one for each part. The part
  on screen brings its own headline. A part is a filter: it shows the blocks that belong to it and nothing else. A
  block may belong to two parts (the match picker belongs to Matches and to Replay).
- **The Overview** opens on how the last session went, as its heading. It answers in one screen: the sentence, the scoreboard, recent form, the top of the training plan and
  the first three findings. Each of these opens its full card in its own area.
- **Where the cards went.** Match review: sessions, matches, replay. Progress: results (by day, rolling results,
  online rating), compare (matches won and lost, matches you pick, then and now), consistency (your floor, through a
  session), records. Tactics: how points end (the findings, how points are won and lost, length of point), serves
  and returns (with where serves land), patterns. Shot analysis: where misses pile up, Find shots, strokes (rally
  shots by type, 11hero metrics). Coaching: training plan, what to keep doing, training journal.
- **The address** holds the area and the part (`#area=tactics&part=serves`) beside the level and the picked match.
  A change of area or part is a step the browser's Back undoes.
- **The finder.** "Jump to" lists the headings of the area on screen, as they stand with the part shown, and
  takes you to one. It sits at the right of the scope row on a wide screen and as a button at the foot of a phone,
  opposite the way back. Headings a drawing writes from the data (a finding, a plan item) are not listed: they
  sit under a heading that is.
- **Motion.** An area rises into place when it comes on screen, with its bars filling; the line under the area's
  tab slides to the next tab and the ball on it hops along; the replay's window, the menus, the Back button and anything unfolded ease in. Each
  shows a change of state, and none of it runs for a reader who asked for less motion, or in the PDF.
- **The replay comes to you.** A point opened from a list in another area (Find shots, patterns, records) plays in
  a window over the page, not in Match review: the replay's own card is moved into the window, on a larger table,
  with the same controls. Closing it puts the card back and leaves the page at the list, so the next point is one
  click away. The window can also open the point in Match review, where the rest of its match is.
- **The way back.** A jump from a card that changes the area or the part, or moves the page by more than a
  screen, leaves a Back button at the foot of the screen (above the areas on a phone), one step for each jump
  taken. Picking an area yourself clears it.
- **The app's controls** (import, settings, your data, the phone link) open as a panel under a gear button at the
  right of the bar, beside the theme and language buttons. A dot on the gear says there is something to read, and
  what an import found shows as a short note under it.
- **A link to a card** anywhere on the page brings the card's area with it, and its part when the part on screen
  leaves it out. This is how a finding opens its points in the replay and how Back to the card returns.
- **What is off is still drawn.** An area or part that is not on screen stays laid out at its own width, out of the
  flow and out of sight (`.er-off`), so every chart keeps its size and changing area needs no redraw. Nothing is added
  to or taken from the page by the script: it only marks what is on.
- **The look** kept the colours, type and cards of v0.19.0 (`look.json`) when the layout changed. The colours and the
  cards are still those. The type and the marks changed on 2026-12-22 (see [The marks](#the-marks)).
- **The PDF** shows every area in turn, each starting a page, with the bar's name and scope at the top and no
  buttons.

### Refined in place (2026-12)

The owner kept this board over four new directions; it was refined inside its look instead:
- **Focus follows the reader.** A jump (Jump to, a "→" link) puts the focus on the heading it went to; Back gives it
  to the control that jumped; the replay window hands it back to what opened it. A ring shows for the keyboard
  only. Jump to takes arrows, Home, End and Escape; the replay's shots are one Tab stop with up and down; the area
  tabs and the dock take left, right, Home and End; a click on a replay row's cell puts the focus on its shot.
- **Nothing moves the page that the reader did not ask to move.** No page-wide `scroll-padding` (Chromium scrolls on
  any focus inside the sticky bar with it); a control the keyboard brings under the bar or dock is nudged out.
- **A press answers at once**: a fill while held, no movement, so it shows with reduced motion too. Hover only where
  there is hover.
- **Touch**: under `pointer: coarse` every control is 44 px tall, or sits in a row that is (a row that opens the
  same thing is the target). A mouse keeps the compact sizes.
- **Wrapping**: `text-wrap-style: pretty`, never the `text-wrap` shorthand, which would undo `nowrap`.
- **Charts by keyboard and touch.** A chart is one Tab stop while it has points; left, right, Home and End step
  through them, show the tip and read it out, and Enter on a point bar opens that point. On a phone a tap keeps a
  tip until the next tap; a swipe leaves none.
- **One way for each thing** (the owner kept all of these, 2026-12-09): every "go to a card" link has the arrow look
  of "All findings →"; each tab group slides one highlight to the pressed tab (not in the PDF); one axis rule and two
  timings (above).
- **Says what it is.** The online side has its own scope line, like the AI side. "Shot metrics ..., as 11hero.com
  counts them" and "Your level average" (online: "Your online average") in place of "11hero metrics" and "Level avg".
- **A list plays through** (2026-12-10). Play all on a list of points (Find shots, a pattern's points) and Replay on
  each row of How you lose points and How you win points play the points one after another in the one replay, each from
  the shot it was listed for. The next starts a moment after a point has played to its end by itself; after Pause it
  waits until the point plays out, and with less motion asked for only Next in the list moves on. Another point, another
  match, Stop the list or closing the window ends it. A row's points are the points its bar counts.
- **Weaknesses like for like** (2026-12-11). A kind of ball is a weakness only when the player misses it clearly more
  often than other balls that came at them just as fast (1 m/s bands of the incoming speed; a gap of 5 points and z of
  2.5). Pace makes a ball hard for anyone, so it is held equal; side, spin and depth are what a player trains. One finder
  (`kinds.finder`) feeds the misses list, the training plan's items, their ball machine presets and the AI coach's
  measures. The plan's target is the same comparison (land them about as well as those balls, within 5 points), so an
  item never ranks as a weakness and counts as reached at once, and too few recent balls is no evidence of a fix. Tried
  and dropped: six fixed items scored against the player's own best matches (a weakness the same in every match scored
  nothing), and a target from the player's own better sessions (when sessions differ only by chance it sits at the
  player's average, so reaching it was a coin flip).
- **What an item is worth** (2026-12-11). A plan item's worth is what playing its balls as well as the player's other
  balls that came just as fast would win: the extra misses a match (the whole gap, not the gap left after the 5-point
  target), each landed instead and winning its point as often as a landed ball of the kind does (with ten of the
  player's other landed balls mixed in, so a kind hardly ever landed is not worth nothing). A ball the opponent plays
  again once it is landed (a chop after a chop is common) counts the next one too, since the next is missed as often;
  landing one then pays only when the run ends (`trainplan.gain`). A clear weakness worth under 0.05 points a match both
  lately and over every match takes no place on the plan and is named under it: the every-match worth keeps an item on
  as the player closes its gap, and the recent one puts on at once a kind that has only lately become common. The
  plan's top line is a ladder over a match of the recent window that adds up only what the page lists: the points lost
  a match and the ball each ended on, the part lost on the balls of the items still to work on beyond the player's
  usual, and what those items win back, with about how many more matches in every 100 that would win (a logistic fit
  of match wins on the share of points won, its slope held back a little; left out under 20 matches, 3 wins or 3
  losses, and when it comes to under one). The words stay off the surface: a label, a number and one short line a
  header cell, one line of facts under each item's name, and the reasoning under How to read this. Tried and dropped:
  worth to the target (the 5 points it leaves cut every item's worth, a small gap's most), and worth without repeats (a
  landed chop is often followed by another, missed as often, so the share of points won after landing one undercounts
  what playing chops better wins): together they made a large weakness read as a small fraction of a point. Also
  dropped: the extra misses alone as the worth (a ball landed does not win the point every time), and a sentence a fact
  in the header and the items (it read as a wall of words).
- **Ball machine manager** (2026-12-11). Since the game's drill update, Eleven's ball machine is used by picking a
  drill, and the presets are one long list to scroll. So adding from the plan (once Train in game, then Add to game)
  makes each plan item a drill of its own, holding its one preset, named as the preset is. The dashboard's drills are
  told apart only by what they hold (presets that are all the dashboard's, of one item), never by a name or id, since the game
  rewrites those on its own saves; a drill of the player's own keeps its other presets (one made in the game of the
  plan's old presets alone goes, since none is left empty), and the game's picked drill moves to the new one of its
  item. In the game lists the file as the app last read or wrote it, in the game's own order and with each drill's own
  switches; a file written is labelled so until it is read back, because Eleven takes it only when it starts again.
  The player changes it there (remove, rename, make a drill, put in, take out, switch in a drill), and adding from the
  plan is one more such change rather than a write of its own (2026-12-11, at the user's word: one list of changes and
  one Write instead of two buttons that both wrote). The page keeps the changes as steps naming presets by key and
  drills by id, the app shows the file as machine.edit would leave it, and only Write to the Quest sends it, after a
  copy, and only if it is exactly what was shown: the preview returns the sha256 of the file it was made on and of the
  file it makes, the write sends both back, and the app refuses (412) when the Quest's file, the plan or the date (in
  a plan preset's description) changed since, so the page reads again and shows the changes on what is there now. New
  drill ids and plan preset keys follow from the steps up to them, so a later step names one an earlier step made,
  also after a read of a file Eleven saved since. A plan preset put in a player's drill, left alone in one, or renamed
  is relabelled "Kept from Eleven Dashboard": adding from the plan leaves it, and the plan follow-up still credits its
  item (credit goes by the item a preset's Description names); grouping one so removes the plan's own drill for it
  (the group replaces it). A rename takes the whole name, number too (the user's call: the number is theirs to
  change, and it is what groups a preset in the game's list), typed in place of the name. What the game was
  never seen to hold is refused: no presets at all, an empty drill. Seen 2026-12-11: Eleven took two drills written
  from outside on its next start, and kept their 28-character names; longer names (up to 40) are untried.
- **Combos** (2026-12-11). At the user's word, the ball machine also trains two balls of the AI's in a row that lose
  points, on top of the single-ball items. They are grouped by the AI's balls only (spin and side, and a serve's
  length), never by the player's stroke: that is what the drill trains, and it would split one sequence into rows by
  its outcome. They are counted over every match at the plan's level (the recent window holds too few points for each
  pair), listed from 30 points at z 2.58 against the other points that got as far on the same serve, and ranked by
  the points a match each costs. A combo is an item of two presets and one drill that lists both, in order: the game plays a drill's
  presets in order (the user's word). A combo drill the player changes (renamed, or one of its balls put in a drill of
  theirs) becomes theirs whole. Its drill is told apart by its presets being every ball of one combo in order (their
  descriptions say which ball each is); a drill the player makes in the game of exactly those, in that order, cannot be
  told from it and is replaced with it. The machine waits a preset's own seconds per launch plus about 0.2 s before its ball
  (23 launch pairs in one player's logs, 2026-12-11), so the second ball's setting is the AI's median time between the
  two shots less 0.2 s. A combo drill's name is kept to 28 characters with its number. A change that makes presets the
  player's beyond the one it names (the other ball of a combo, or a plan preset left alone in a drill of theirs) says
  which. The plan's combo drill takes no ball out: the player makes a drill of their own. Practice is credited to a
  combo by launch order: a ball its preset fits, within 4 s before or after a ball given to the combo's ball before
  or after it, is that ball, though a plan preset switched on fits it as well (the plain list's switches do not say
  which drill the game plays). The coach sees combos as facts only: they are not plan items, so a focus is never about
  one and their practice counts for no item.
- **Show me exactly these** (2026-12-10). A plan item (See these tries) and a finding (See these shots, Replay these
  points) open what their number counts, and only where the page can show exactly that: the explorer's list holds the
  item's tries (its kind of ball, its level, its recent sessions, every try: landed, missed or not reached, which is why
  the Result filter has Reached), a finding's points are the ones its bars add up to. Where a filter cannot say it, there
  is no button. What to keep doing already had See it on every line.
- **No dead ends in Find shots.** Each option says how many shots it would leave with the other filters as they are,
  and one that would leave none is greyed out. If the shots still run out, the empty court goes and the message holds
  "Clear the filters". A filter change glides to its new numbers like a level change.

### The marks

Added on 2026-12-22. The owner looked at seven looks drawn on the same data and picked parts of them: the typefaces of
the project page, and small references to table tennis. The layout, the colours, the cards and every number stayed as
they were.

Four marks carry the look. Each one means the same thing everywhere.

| Mark | What it says | Where it is |
|---|---|---|
| The net | This divides two sides. | Between the two numbers of a score, above a section, and at 50% on a chart of points won |
| The orange ball | You are here, or it got this far. | On the area and the part you picked, on a slider, at the end of a bar, on the last value of a line, and in the longest rally |
| The ring | This is what you compare with. | On a bar, for example your average before, your other matches or the matches you lost |
| The white ball | This is the ball of the game. | In the replay and on the shot maps |

- **Blue is still you and orange is still the AI.** The ball is orange on every bar, so it never says whose bar it is.
  The trail behind it does.
- **A bar** is a thin line for the whole, a trail for the share, and the ball where the share ends. A share of zero is
  the thin line alone.
- **A score** has the net between its numbers. Your number is always blue and the other side's is always orange. The
  loser's number is dimmed, and still keeps 3:1 against its panel.
- **One headline for each page.** The part on screen brings its own headline (`data-say` on the tab). A headline never
  repeats the name of the menu entry or the tab above it. The owner has asked for this twice. A title further down that
  would say the headline again steps aside while that part is on screen (`data-aside`). It stays there for a screen
  reader.
- **Two typefaces.** Barlow Condensed is for titles, scores and big numbers. Inter is for the rest. The dashboard
  carries both inside the file (`src/elevendash/web/fonts/`), which adds about 125 KB. Chinese text uses a font of the
  computer it is read on.
- **The ball moves like a ball.** It hops to the tab you pick and bounces lower each time. When a score on screen
  changes, it hops over the net. The height of a flight sets how long it takes, so a hop outlasts the quarter of a
  second that other motion keeps to. It is over within a second. Nothing waits for it, because the new page and the new
  score are there first.
- **The longest rally** of a session or a match is drawn from the side of the table, from the data of the replay.
  **Play the rally** runs it at its real speed. **Watch in 3D** opens it in the replay. The rally on the Overview is
  the only thing that moves by itself. It plays its last 4.2 seconds once, when it first comes on screen, and it stops
  when it leaves the screen. It does not start by itself for a reader who asked for less motion. It is over in less than
  five seconds. WCAG 2.2.2 asks for a way to stop anything that moves by itself for longer.
- **On paper** there is no rally and no button. What stacks is a plain block there, because a grid that breaks over two
  printed pages loses its height. After printing, the page is as it was, with the same texts open and at the same place.
  Two rules keep the PDF right in every program that opens it. The page test checks both.
  - No colour run repeats or fades to nothing. Firefox's PDF reader draws such a run pink, and the reader in Windows
    leaves it out. So a trail starts in the colour of the ground, and a net is a small drawing.
  - Nothing follows the width of the page's container (`--er-u`, and the `html.pdf` rules in `site.css`). Firefox lays
    out its printed copy twice, the first time without the container. What differs between the two lands in the wrong
    place or loses its text.
- **In Windows high contrast** the system picks the colours, and the tab you picked gets the system's own mark. A bar,
  its ball and a legend keep their colours there, because without them nothing is left to see.
- **A small change stays cheap.** Three kinds of style rule made the browser work through the whole page at every small
  change: `:has()` on a box, a column flexbox that wraps, and `::selection` under `.er`. The page uses none of them,
  and the page test looks for the first and the last. A script sets a class instead (`er-withrally`, `er-untitled`,
  `er-picks`). A drawing that does not depend on what changed keeps what it drew (`ER.same`).
- **Tried and dropped:** a floodlit look, score cards that flip, trails of light behind the ball, a line at the end of
  each bar, a white ball in place of the orange one, and a headline that repeats the menu.

### Not done yet

- The level picker inside Find shots is still its own filter, as before.
- Cards are in their areas but have not each been rewritten to lead with one number; they keep the form they had.
- No keyboard shortcut moves between areas, and the finder covers one area at a time, not the whole page.
- The six questions the areas answer are the plan behind the page, not its headings: as headings they read as
  odd. The area's name is not the heading either: it is already on the tab above, so the heading says in other words
  what the part on screen holds (on the Overview, the last session's result). The name is kept for a screen reader, and
  shows as the title in the PDF, which has no tabs.
