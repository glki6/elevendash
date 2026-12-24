"""Which of the game's patches each AI level's numbers are over.

A patch can change how the AI plays: a new AI's level 100 is another opponent than the old one's. So the player picks, level by level, the patches a level's numbers count (one or several); the pick is kept in
the workspace's settings. With none kept, a level starts on the patches with the newest AI played at it.

A match against the AI stands in the built data at one number, its `level`. A match its level's pick counts stands at
the level itself. Any other stands at the level plus OLD or NEW, by which AI it was, so nothing that goes level by level
counts it, and it still has the earlier matches against the same AI to be set against.
"""
import re

# The first version with the new AI, by the game's own notes (https://app.elevenvr.com/updates/list.html, and its news on
# Steam from 2016 on). 0.469.0, 2026-12-18: "A much more lifelike AI opponent", with a body and its own serves. 0.475.0,
# 2026-12-21: offense, defense and serve set apart, "the new AI movement", and the setting to have the old AI back. No
# other notes of a version numbered this way speak of a new AI. Every later version has it too.
SINCE = [0, 469]
OLD, NEW = 1000, 2000
ENOUGH = 100            # points against the newest AI at a level before the level starts on it (as for the findings)


def of(m):
    """The patch a match against the AI was played on: '0.477.40', and '0.477.40 old AI' with the game's setting for the
    old AI on. When the log does not say its version: which AI, 'old AI' or 'new AI', if the setting says it, else ''."""
    p, legacy = m.get('patch') or '', m.get('legacyAI')
    return f'{p} old AI'.strip() if legacy else p or ('new AI' if legacy is False else '')


def order(patch):
    """Sorts patches as they came out (0.99 before 0.100)."""
    return [int(n) for n in re.findall(r'\d+', patch)], patch


def is_new(patch):
    """Whether the AI of a patch, named as of() does, is the new one."""
    return patch == 'new AI' or not patch.endswith('old AI') and order(patch)[0] >= SINCE


def base(level):
    """The game's own level (100) from the number a match stands at (100, 1100 or 2100)."""
    return level % OLD


def picked(there, saved=None):
    """The patches a level counts. there: {patch: points} at that level; saved: what keep() gave when the player last
    picked, or None. A patch not there at that time goes with the newest one there was against the same AI: on if that
    was on. A pick with nothing in it that is there, or one edited by hand into something else, is no pick."""
    on, seen = ({p for p in v if isinstance(p, str)} if isinstance(v, list) else set()
                for v in ((saved.get(k) if isinstance(saved, dict) else None) for k in ('on', 'seen')))

    def counts(p):
        return (p if p in seen else max((q for q in seen if is_new(q) == is_new(p)), key=order, default=None)) in on
    new = {p for p in there if is_new(p)}
    enough = sum(there[p] for p in new) >= ENOUGH or len(new) == len(there)
    return {p for p in there if counts(p)} or (new if new and enough else set(there) - new)


def keep(on, there):
    """A pick as the settings keep it. on: the patches picked, of those there are at the level (there)."""
    if not isinstance(on, list) or not on or any(p not in there for p in on):
        raise ValueError('pick at least one of the patches you have played this level on')
    return {'on': sorted(set(on), key=order), 'seen': sorted(there, key=order)}


def stands_at(m, on):
    """The number a match against the AI stands at. on: the patches its level counts."""
    p = of(m)
    return m['difficulty'] + (0 if p in on else NEW if is_new(p) else OLD)


def called(level, on):
    """What the reader sees of the number a match stands at. on: the patches its level counts. '100', and for a match the
    level does not count '100 (new AI)' or '100 (old AI)'; when it counts others against that AI, '100 (other patches)',
    or '100 (other new AI patches)' when it counts both AIs."""
    if level < OLD:
        return str(level)
    ai, ais = 'new AI' if level >= NEW else 'old AI', {'new AI' if is_new(p) else 'old AI' for p in on}
    return f"{base(level)} ({ai if ai not in ais else 'other patches' if len(ais) == 1 else f'other {ai} patches'})"
