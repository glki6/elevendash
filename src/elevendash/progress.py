"""How far a rebuild has come, for the page that waits for it (the patch picker's percentage).

The builder and the page writer name the part they are at, and how much of that part is done; START turns it into a share
of the whole. The shares are the time each part took on a few months of logs, all read before. On other data the percentage
runs a little faster or slower in places, but it always follows the work."""

START = {'read': 0, 'names': .2, 'matches': .25, 'sums': .53, 'levels': .59, 'write': .69, 'plans': .75, 'page': .79, 'pack': .82}
_ORDER = list(START)


def steps(tell):
    """step(part, done=0): tells how much of the whole is done, 0 to 1, when `done` (0 to 1) of a part is."""
    def step(part, done=0):
        i = _ORDER.index(part)
        end = START[_ORDER[i + 1]] if i + 1 < len(_ORDER) else 1
        tell(START[part] + (end - START[part]) * done)
    return step


def nobody(part, done=0):
    """The step of a build nobody waits for (the command line)."""
