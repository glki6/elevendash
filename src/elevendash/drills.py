"""What to practise for a kind of ball: the training plan's drills and the names of its ball machine presets.

A kind of ball (kinds.py) belongs to one family, and a family has one drill and one short name. FAMILIES is the table that
says which: a kind belongs to the first family whose role, stroke, spin and pace it matches (None matches anything).

The drills say what the physics of research/DEFINITIONS.md says. Heavy backspin keeps its backspin through the bounce, so
a ball of that kind has to be lifted. Light backspin is turned into light topspin by the bounce, so it comes on like a
slow topspin ball. No drill names the AI or a level: the same words stand on the online side of the page (voice.py).
"""
from collections import namedtuple

Family = namedtuple('Family', 'id role came spins pace short')
FAMILIES = (
    Family('chop-heavy', 'A', 'CP', 'B', None, 'Heavy backspin chop/push'),
    Family('chop-light', 'A', 'CP', 'b', None, 'Light backspin chop/push'),
    Family('rally-fast', 'A', '', None, 'f', 'Fast {spin} to {side}'),
    Family('rally-slow', 'A', '', None, 's', 'Slow {spin} to {side}'),
    Family('return-back', 'R', '', 'Bb', None, 'Serve {spin} {side} {depth}'),
    Family('return-top', 'R', '', 'tT', None, 'Serve {spin} {side} {depth}'),
)
# the words of a short name's blanks (the game's list shows a name whole: they are kept short)
SPIN = {'B': 'heavy backspin', 'b': 'light backspin', 't': 'topspin', 'T': 'heavy topspin'}
SIDE = {'B': 'backhand', 'M': 'middle', 'F': 'forehand'}
SIDE_SERVE = {'B': 'BH', 'M': 'middle', 'F': 'FH'}
DEPTH = {'s': 'short', 'h': 'middle', 'l': 'long'}
LONGEST = 34        # the longest short name any kind can get (tests/test_trainplan.py counts every kind)


def family(kind):
    """The family of a kind of ball (kinds.kind's tuple)."""
    role, came, spin, _side, _depth, pace, _curve = kind
    return next(f for f in FAMILIES if f.role == role and f.came == came and (f.spins is None or spin in f.spins)
                and (f.pace is None or f.pace == pace))


def short(kind):
    """A kind's name for a ball machine preset, e.g. 'Fast topspin to forehand'."""
    _role, _came, spin, side, depth, _pace, _curve = kind
    f = family(kind)
    side_words = SIDE_SERVE if f.role == 'R' else SIDE
    return f.short.format(spin=SPIN[spin], side=side_words.get(side, ''), depth=DEPTH.get(depth, ''))


def words(W):
    """Each family's drill, written by W (i18n.W, once for each pass of the build so that the online pass gets its own
    wording): {family id: text}. W is passed in so that the sentences stay where the dashboard's word list looks for them."""
    return {
        'chop-heavy': W('Heavy backspin keeps its backspin through the bounce, so a ball hit flat dies on the table. Have chops '
                        'and pushes sent at you and lift every one: bat open, contact under the ball, brush up and forward. '
                        'Sets of 20, counting the ones that land. Once 15 land, have the feed moved around.'),
        'chop-light': W('Light backspin is turned into light topspin by the bounce, so it comes on like a slow topspin ball. '
                        'Have chops and pushes sent at you and play each as a firm topspin stroke, the bat only a little open: '
                        'not a push back. Sets of 20, counting the ones that land. Once 15 land, have the feed moved around.'),
        'rally-fast': W('Have fast balls sent at you and only block them: short stroke, bat angle closed, no backswing. Sets of '
                        '20, counting the ones that land. Add pace of your own only after 15 go back.'),
        'rally-slow': W('Have slower balls sent at you and play every one as a firm topspin stroke: not a push, not a smash. '
                        'Sets of 20, counting the ones that land. Once 15 land, have the feed moved around.'),
        'return-back': W('Serve practice with backspin serves to the side and length of this ball. Return every one with a short '
                         'stroke, the bat a little open and the ball met early, a hand\'s width inside the lines. Sets of 20 '
                         'serves, aiming for 15 on the table.'),
        'return-top': W('Serve practice with topspin serves to the side and length of this ball. Return every one with a short, '
                        'firm topspin stroke at three-quarter pace, a hand\'s width inside the lines. Sets of 20 serves, aiming '
                        'for 15 on the table.'),
    }
