# Tested on, and known limits

elevendash is tested on one player's logs and on generated ones. If it reads yours wrongly, please
[open an issue](https://github.com/glki6/elevendash/issues). [Privacy and sharing](privacy.md) says how to share a log
safely.

## Tested on

| | Tested | Should work, not tested |
|---|---|---|
| Headset | Quest 3S | Quest 2, Quest 3, Quest Pro |
| Eleven | Versions 0.436 to 0.477 (October to December 2026) | Other versions. The app warns you when a log does not read as expected |
| Play | Several hundred matches against the AI at levels 75 to 100, and one real online match | Lower AI levels, and a season of online play |
| Hand | Right-handed | Left-handed |
| Computer | Windows 10. The automatic tests also run on Linux | Windows 11, macOS |
| Browser | Chrome and Firefox | Edge, Safari 16.4 or newer, and other browsers from 2023 on |

## Known limits

- **Online matches are close to untested.** One real match was checked, and every hit of both players matched 11hero.
  Everything else rests on generated matches.
- **Writing new ball machine presets on Eleven 0.467 or later** is not tested. The game now also keeps presets on its
  own server. Presets that the app wrote before then are still in the game on 0.477.
- **Custom AI levels** (Eleven 0.475 or later) are not tested. A match on one counts at the single level the game logs.
- **The new AI is new.** Your findings and training plan at a level need enough matches against it before they say
  much.
- **Only finished matches count.** A match that stopped early (a restart, a quit or a crash) is left out of every
  number. The notes at the foot of the dashboard say how many.
- **The game logs the ball and not your body or your bat.** Names such as drive, loop and push are rules on how the
  ball left the bat.
- **Chance.** A change is called clear when chance alone would show one that large only about one time in ten. So if
  nothing really changed, about one comparison in ten still shows as clear. **How it is going**, for a plan, is
  stricter: about one time in twenty.
- **Points within one match** are counted as separate tries. That makes the ranges a little too narrow.
- **Dates** are read as month, day, year, as the game writes them on a US-English headset. A headset with another date
  format may give wrong dates, or logs that do not read.
- **The replay is a drawing.** The 2D view draws straight lines between the contacts the game logged. The curves in 3D
  are worked out from the logged speeds.
- **Shots after the ball was dead** are counted as shots, as 11hero appears to count them.
- **Links to "Matches you pick"** can change what they open after you import older logs. Links to one match or one
  session do not change.
- **English only.** The code still holds a Traditional Chinese version, which is switched off.

## How it compares with 11hero

The match metrics follow the definitions of [11hero](https://11hero.com). They were checked against it on a real
match. See [CALIBRATION.md](../research/CALIBRATION.md).
