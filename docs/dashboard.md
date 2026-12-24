# What is on the dashboard

The dashboard has six areas. The bar at the top picks one (on a phone it is at the bottom of the screen). This page says
what each area holds. To see it all with data, [open the demo](https://glki6.github.io/elevendash/demo/).

**How to read this** on a card explains that card. **How these numbers are worked out**, at the bottom of the page,
explains the rules behind all of them.

## AI levels and patches

Next to **AI level**, pick the level the numbers are about. The dashboard opens on your main level: the one with the
most points in your last five sessions.

A game update can change how the AI plays. Eleven 0.469 (18 December 2026) brought a new AI, so level 100 before and
after it are two different opponents. For that reason, each level counts only some of the game's patches.

![The patch picker open under level 100: two patches marked new AI are ticked, and an older one is not.](../pages/img/patches.webp)

- **To see the patches of a level,** press the arrow beside it. The list comes from your own logs. Patches with the new
  AI say **new AI**. There is no arrow if your logs do not say which version of the game they are from.
- **To change what a level counts,** tick one or more patches and press **Save**. The app builds the dashboard again
  and keeps your choice.
- **Until you choose,** a level counts the new AI once you have played 100 points against it there. Before that, it
  counts the old one.
- **The game can switch the old AI back on.** Matches you play that way count as the old AI.
- **Matches a level does not count** stay in your sessions and match lists, under their own label.

You pick patches in the app. A dashboard file that you share shows the list, but cannot change it.

## Overview

- **The last session** is the headline, with its longest rally drawn over the table. **Play the rally** plays it, and
  **Watch in 3D** opens the replay.
- **Matches won and lost** at your main level, and in all your matches against the AI.
- **Recent form**, **Top of your training plan** and three findings about what decides your points.

## Match review

![A session report: 8 matches won and 5 lost, the longest rally drawn over the table, a button for every match, and eight numbers set against the average before the session.](../pages/img/session.webp)

- **Session report.** What you won, what changed, and each number against your average at that level before the session.
- **Session goals.** Set up to three targets before you play. After the next import, the report says how each one
  went. A session with too few tries is not judged.
- **Match report.** The score, services, rally shots by type, and the shot metrics as
  [11hero](https://11hero.com), another analysis site for Eleven, counts them. You can add notes to any match.
- **Point by point.** A bar for every point. Press one to replay it in 2D or 3D. **Deciding shot** shows the last shot
  in slow motion, and **Landing call** shows how far in or out it was.
- **Match card** and **Session card.** Pictures to send or post, with no names or links in them.

<img src="../pages/img/session-card.webp" width="360" alt="A session card: 8 matches won and 5 lost, a tile for every match, and the session against the average before it."> <img src="../pages/img/card.webp" width="360" alt="A match card: won 2 to 0, a bar for every point, six numbers, how the points ended, and you against the AI.">

## Progress

- **Day by day.** Points and games won each day you played, with six more numbers below.
- **Rolling results.** Your win rate over the last 10, 20 or 50 matches, with the range that chance alone allows.
- **Your floor.** How you do in your weaker matches. About three in four of your last 20 matches went better than this
  line.
- **From the first match of a session to the last.** Whether you start slowly or fade.
- **Matches you pick.** Compares any sessions or matches with all your others. **Then and now** sets the matches you
  picked against earlier ones at the same AI level. For the returns and rally shots you landed, it also shows them over
  the same mix of balls.
- **Personal records.** Your longest rally won, fastest shot landed, longest winning run and best session.

![Rolling results: the share of matches won over the last 20 matches, with a band for the range chance allows.](../pages/img/form.webp)

## Tactics

- **What decides your points.** Findings written from your numbers by fixed rules. Buttons open the points or shots
  behind them.
- **How you lose points** and **How you win points.** **Replay** plays the points of a row one after another.
- **Your serve and theirs.** How points end by the side, spin, depth and sidespin of each serve, and where serves land.
- **Patterns that win points.** The first shots of a point as one pattern, with the points you win from it.

![How points on the AI's serve end, by the side, spin, depth and sidespin of the serve, from a missed return in orange to a point won by the return in blue.](../pages/img/serves.webp)

## Shot analysis

- **Where your misses pile up.** The kinds of ball that cost you the most points, each set against your other balls at
  the same speeds.
- **Find shots.** Every shot you played and every ball you did not reach. Filter them by the ball that came at you (its
  spin, sidespin, side, depth, speed and stroke) and by what you did with it.
- **Your strokes.** Rally shots by type, and the shot metrics as 11hero counts them.

For the shots your filters pick, **Look at** has seven views:

| View | What it shows |
|---|---|
| **Side by side** | A shot you landed and one you missed against a similar ball, playing in step |
| **Your strokes** | Which stroke does best against these balls |
| **After you attack** | How often your attack wins the point or comes back |
| **Where they land** | The points you win from each part of the table |
| **Speed, spin and timing** | The share you land by speed, by spin, and by how soon after the bounce you hit |
| **Over time** | The share you landed by session, week or month |
| **Misses and landed** | What was different about your misses |

<img src="../pages/img/pair.webp" width="560" alt="Side by side: a push that landed and a push that went long against similar balls, each on its own table in 3D.">

Every name for a ball or a shot is a fixed rule on how the ball left the bat, and it is the same for both players. The
rules are in [DEFINITIONS.md](../research/DEFINITIONS.md).

## Coaching

- **What to practise next** and **Ball machine manager.** See [Training plan and ball machine](training.md).
- **Ask your own AI.** See [Coaching with your own AI](ai-coaching.md).
- **What to keep doing.** Your best serves, strokes and patterns, and where your winning shots go.
- **Training journal.** Write down a drill, a new setting or new equipment. **Before and since** sets your matches from
  that day against the four weeks before it.

Your notes, goals and journal stay on your computer. They are never in the dashboard file.

## Online matches

Once your logs hold a match against a person, **AI matches** and **Online matches** show at the top. **Online matches**
switches the whole dashboard to those matches. They are counted apart from your matches against the AI. This view adds
your rating after each match, and compares your results with what the ratings alone predict.

![Your rating after each online match, with a dot for every opponent's rating, and a table of results against lower, equal and higher rated opponents.](../pages/img/online.webp)

No opponent's name appears anywhere. This view is close to untested: see [known limits](limits.md).

## Getting around

- **Jump to** lists the cards of the area on screen.
- A link from one card to another leaves a **Back** button at the bottom of the screen. The browser's Back works too.
- A point you open from a list plays in a window over the page. **Play all** plays the whole list.
- The address keeps the level, session and match you are looking at, so you can bookmark a view.
