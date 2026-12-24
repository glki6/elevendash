# Training plan and ball machine

Open **Coaching › Training plan** to see what to practise next. This page explains how the plan picks its items, then
how to practise them on Eleven's own ball machine.

![The top of the training plan: the points lost a match, what the plan wins back, and its first item with a drill and a chart against the target.](../pages/img/plan.webp)

## How the plan is made

**The plan is for your main level:** the AI level with the most points in your last five sessions. Picking another level
at the top does not change it.

**An item is a kind of ball that came at you,** such as slower topspin to your backhand side. It makes the plan when
you miss it clearly more often than other balls that came just as fast. Comparing like with like matters, because a
fast ball is hard for anyone. The rule needs at least 30 of those balls, and a miss rate at least 5 percentage points
higher than for the other balls. The gap must also be more than chance explains.

**Items are ranked by points a match.** An item's worth is what you would win back if you landed its balls about as well
as the others. Read it as a ranking and not as a promise. The plan holds six items at most.

**The target** is to come within 5 percentage points of your other balls at the same speeds. When your recent sessions
show that, the item moves to **Already working**.

Three things are not on the plan:

- **Your own serve.** The plan compares balls that came at you. A line under the items says how many points a match
  your serve faults cost.
- **Balls that cost very little.** A weakness worth less than 0.05 points a match gets no place.
- **Balls that are only worse lately.** You miss these clearly more often in your latest sessions, and more often in the
  ones just before, but not clearly over all your matches. They are named under the items. It does not mean that you are
  getting worse.

If no kind of ball stands out, the plan says so and why.

Each item has a chart and **See these tries**, which opens the balls it counted in Find shots. Each item still to work on
has a drill too. **Plan
history** shows when each item joined, and whether it left or came back.

## Put the plan on the ball machine

> Writing presets is tested up to Eleven 0.464. From 0.467 on, the game also keeps presets on its own server. Presets
> that the app wrote before then are still in the game on 0.477. If a new one does not show up there, enter the numbers
> under **Ball machine settings** on the item by hand.

You need the app on your computer, and Eleven open on the headset with File Sharing on.

1. Tick **Train this** on the items you want. The ones still to work on are ticked already, or your AI's items if you
   use a plan from it.
2. In **Ball machine manager**, press **Add to the list below**. The app first reads the Quest's ball machine file if
   it has no copy.
3. Look over the changes under **In the game**.
4. Press **Write to the Quest**.
5. Quit Eleven and start it again. The game reads the file only when it starts.

Each item is now a drill of its own in the game, with one preset that sends you the balls the AI sent. An item needs at
least 20 balls with ball machine settings in your recent sessions before it can have a preset.

The plan's presets and drills from last time are replaced. Your own presets stay but are switched off, and your own
drills stay. One exception: a drill of yours that held only old plan presets goes with them. To undo the whole write,
press **Put back**.

### Practise two balls in a row

**Combos that lose you points** lists up to five pairs of the AI's balls after which you win clearly fewer points: its
serve and its third ball, or its return and its fourth ball. Tick one to add it as a drill that plays both balls in
order.

## Change what the ball machine holds

**In the game** lists the presets and drills in the game's file. **Read the Quest** reads it again after you change
something in the game.

- **For a preset,** tick it and choose **Remove**, **Rename**, **Make a drill** or **Put in** (a drill of yours).
- **For a drill,** open it to switch its presets on or off, or choose **Take out**, **Rename this drill** or **Remove
  this drill**. Its presets stay in the game when you remove it.
- **No drill is left empty.** If you remove the only preset of a drill, the drill goes too. The last preset of all
  cannot be removed.

Each change waits under **Not written to the Quest yet**, with **Undo the last change** and **Discard the changes**.
Nothing reaches the headset until you press **Write to the Quest**.

Three things to know:

- **The app keeps a copy of the file** before every write, in `backups/ball-machine` in your folder.
- **If something changed in the meantime,** the app does not write. That happens when Eleven saved the file, the plan
  was updated, or a new day began. The app shows your changes again on what is there now. Look them over, then press
  **Write to the Quest** again.
- **A plan preset that you rename or put in a drill of yours becomes yours.** Adding from the plan again leaves it.

The game's built-in drills are not in the file, so you cannot change them here.
