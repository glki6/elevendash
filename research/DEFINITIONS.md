# How the dashboard names balls and shots

The game's log measures the ball: its position, velocity and rotation at every contact. It never says which stroke
was played. So every name the dashboard gives a ball or a shot is a rule on those measurements. All of them are in one
file, `src/elevendash/names.py`, and the build hands their numbers to the page (the `definitions` dataset), so the
page keeps no copies of its own.

Each rule is one of three kinds:

- **physics:** something the ball does in the game, the same for every player;
- **geometry:** a line on the table;
- **band:** steps of a measured number, always shown with their numbers.

No line is fitted to where one player's results change. The rules are the same for both players in a match, and the
same against the AI and online: they read only what both kinds of log carry.

The shot metrics ("as 11hero.com counts them") are the exception. They keep 11hero's own rules (`CALIBRATION.md`), so that table still matches
11hero.com, and nothing else uses those rules.

## Spin

The rotation is split three ways against the ball's path, as 11hero splits it:

- **top/back:** about the level axis across the path, + for topspin;
- **side:** about the axis square to that one and to the path, + when it curves the ball to the hitter's left;
- **corkscrew:** about the path itself. It does not bend the flight.

Spin does not change in flight, so the spin as the ball leaves the bat is the spin it lands with. Every spin name is
the spin off the bat.

### A serve read from its first bounce

Since game version 0.477 (December 2026) the log has no ball state for the AI's serve as it leaves the bat. It still
has the serve's first bounce: where, when, and the ball's velocity and spin as it arrived. `extract.serve_off_bat`
works the rest out from that:

- **Spin** is taken as it is, because it does not change in flight. In 11,558 AI serves of older logs, which have both,
  the two were equal every time.
- **Velocity** is flown back from the bounce to the bat (`extract.flown_from`) under gravity, drag (0.1262 x speed², in
  m/s²) and the lift of the spin (0.0041 x spin x speed / (1 + 1.151 x surface speed / speed), spin in rad/s). The three
  numbers were fitted on 300 of those serves. On the 11,558, the speed is within 0.05 m/s for half and 0.10 for all.

In 0.477 your own serves still have both, and 211 of them come back within 0.05 m/s: the flight has not changed. A serve
that did not bounce first (into the net) stays not measured.

### Kinds of topspin and backspin (physics)

How strong top or back spin is depends on the ball's speed. Thirty revolutions a second is a lot on a slow push and
little on a fast drive. So the measure is a ratio: the speed of the ball's surface from its top/back spin (2πR times
the spin) over the ball's horizontal speed.

The lines come from what the game's table bounce does to a ball. At the bounce the game pulls every ball toward
rolling, where its bottom does not slip on the table:

- a ball that lands below rolling has spin added and checks;
- a ball that lands above rolling kicks on and loses some spin;
- the change is nil at rolling exactly.

Backspin weaker than a quarter or so of rolling (in the same ratio, as the ball lands) is turned into topspin by the
bounce. A rally ball keeps about 0.7 of its horizontal speed from the bat to its bounce. So, off the bat:

| Kind | Ratio off the bat | What the bounce does |
|---|---|---|
| Heavy backspin | below −0.2 | still spins backward after the bounce |
| Light backspin | −0.2 to 0 | the bounce turns it into topspin |
| Topspin | 0 to 0.7 | lands below rolling: slips, checks, gains spin |
| Heavy topspin | 0.7 or more | lands rolling or faster: kicks on |

Because the lines go by speed, a slow ball with modest spin can be heavy.

A serve is named the same way, by its spin as it left the server's bat. It bounces on the server's own half first,
and that bounce and the next take most of its backspin. In the game logs these lines were set on, every backspin
serve (cut down to a ratio of about −0.5 off the bat) met the receiver's bat with topspin; a serve cut harder than
that may keep some backspin. So "a heavy backspin serve" says what the server put on the ball, not what the receiver
meets.

Coaching has no numbers for this. Coaches judge "heavy" and "light" by feel and by how the ball behaves at the
bounce, and these lines put that behaviour into numbers. 11hero uses a fixed 20 r/s line.

### Sidespin (physics of the flight, lines from geometry)

Sidespin bends the ball sideways in the air. In the game the bend over a level distance D is

    bend = K × s × D²,  K = 0.0726 per metre,

where s is the sidespin's ratio off the bat, measured the same way as for topspin and backspin (the speed of the
ball's surface from its sidespin over its horizontal speed). This is what the Magnus effect gives: a sideways push
in proportion to spin times speed, for a time of distance over speed, so the speed cancels out. Fitted on the game's
flights, K comes out between 0.069 and 0.075 at every distance from 0.5 to 3.5 m, for slow and fast balls, serves
and rally balls alike. The bounce leaves sidespin as it is.

Sidespin is named by how far it bends the ball over the length of the table (2.74 m), which is about how far a rally
ball flies from a bat behind one end to its bounce on the far half, so about by the bounce. The bend grows with the square
of the distance, so by the receiver's bat it is more again:

| Sidespin | Bend over the table's length | Ratio off the bat |
|---|---|---|
| None | under the ball's own width, 4 cm | under 0.073 |
| Light | up to half a bat's width, 7.5 cm (a blade is about 15 cm wide) | 0.073 to 0.138 |
| Heavy | half a bat's width or more | 0.138 or more |

Unlike the lines for topspin and backspin, these are not points where the ball starts to do something new: the bend
just grows with the spin. They are lines of size instead: a bend smaller than the ball itself is hard to see, and one
of half a bat's width moves the ball off the middle of a bat set for a straight ball.

Sidespin is named on its own, apart from the kind above, so one ball can be heavy topspin and heavy sidespin, as
coaches speak of side-top and side-under. Its direction is the way it curves: for the ball that came, toward the
receiver's forehand or backhand side; for a player's own shot, to their left or right. Corkscrew spin (about the
ball's own path) does not bend the flight; it is measured but not named. The game's AI puts no sidespin on the ball,
so against it every ball has none; online players do.

The page compares a player's rally shots with heavy sidespin against those with light or none at the same speeds:
the two may differ in speed, and speed changes how often a shot lands, so the light-or-none rate is taken in each
speed band and weighted by how many heavy shots fell in that band. The finding says the heavy ones land
less (or more) often only when the gap is 3 points or more and a gap that large turns up by chance about one time in
ten or less. It does not say why: the logs carry the ball, not the swing.

A shot whose log has no state after the hit (the reader falls back to the ball as it arrived) has no spin kind and no
stroke. It is left out of every group by spin or stroke.

## Strokes

| Stroke | Rule | Kind |
|---|---|---|
| Push | backspin, met over the table (within its end, 1.37 m from the net) | geometry |
| Chop | backspin, met behind the table's end | geometry |
| Loop | heavy topspin | physics |
| Drive | any other topspin | physics |

Speed is its own measure, so loops are not split by speed. The log has no bat motion, so a stroke is named by what it
did to the ball: a loop that carries little spin counts as a drive.

## Where a ball bounced (geometry)

- **Side:** thirds of the table's width. The middle third is 25.4 cm either side of the centre line.
- **Depth:** thirds of a half, from the net: short, middle and long (45.7 cm each).

"Short" is not the coaching sense of a ball that would bounce twice: in the game almost no ball would.

## Speed and time (bands)

- **Speed:** bands at 6, 8, 10, 12 and 14 m/s. A fast ball is 10 m/s or more off the bat; a hard hit of yours is
  12 m/s or more.
- **Time from the bounce to your bat:** bands at 0.10, 0.14, 0.18 and 0.25 s.
- **Rising or falling as you met the ball:** physics, the sign of its upward speed.

## Versions

The names have a version (`names.VERSION`, now 2). Session goals and AI plans keep the version they were made under.
A goal or plan target made under version 1 that picks a stroke, a spin or a depth is shown but not judged, since
those names now pick different balls.
