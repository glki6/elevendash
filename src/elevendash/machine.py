"""A ball as settings for Eleven's own ball machine (Practice, ball machine, advanced settings).

The ball machine launches a ball from a point it is told, in a direction, at a speed and with a spin. The game logs
every preset it saves (BallLauncherSettings.json) and every ball it launches, and the two match exactly, as measured
on a player's logs on 2026-12-01:
  - speed is in m/s;
  - horizontalAngle and verticalAngle are degrees: the aim left or right of straight down the table, and up or down;
  - topBottom and leftRight are turns a second about two axes square to the flight: topBottom about the level one
    (+ is topspin), leftRight about the other;
  - the ball leaves from the preset's position plus (0, 1.207, 1.800) m, moved 0.119 m along the horizontal aim.
In an AI match the AI plays from the same end as the machine (+z, the player at -z), so a ball the AI hit, taken as it
left the bat, turns straight into a preset. Screw (spin about the flight) is not worked out: every preset measured had
it at 0, so which way the game counts it is unknown.
"""
import datetime
import json
import math
import random
import re
import string

BASE_Y, BASE_Z, ARM = 1.207, 1.800, 0.119      # metres: the launch point of a preset at position (0, 0, 0)

# ---- the game's ball machine file -------------------------------------------------------------------------------
# The game keeps every preset in settings/BallLauncherSettings.json (the File Sharing folder `settings`), reads it at
# every launch and writes it on every save in the ball machine's menu. Every value is a string ("True", "0.39"); the
# layout is two-space indents with "key":value and no space, and no newline at the end. The dashboard's presets are
# told apart from the player's own by their Description, which starts with MARK.
# From the game's update of December 2026 the file also has drills: lists of presets by key ({shotKey, isActive}).
# noDrillDrill is the plain ball machine as a drill, listing every preset with its switch; the game keeps that list in
# step with shots.data on every save (same keys, same isActive). specialDrills are the game's lists of shots saved from
# play (QuickShotSave), userDrills the player's own. Built-in drills are not in the file. The game's list of presets
# (noDrillDrill) need not be in the order of shots.data, and each drill has its own switch for each preset it lists.
FILE = 'BallLauncherSettings.json'
QUEST_DIR = 'settings'
MARK = 'From Eleven Dashboard'
KEPT = 'Kept from Eleven Dashboard'     # a preset of the dashboard's the player put in a drill of their own: theirs now
MAX_FILE = 4 << 20              # the largest ball machine file read (a preset is under 1 KB)
PRESET_KEYS = ('Description', 'isActive', 'position', 'direction', 'spin', 'speedAndRate', 'DataName', 'CanUpdate')
# A preset's Description says which training plan item it is for, in this fixed form (the item's key, a kind of ball, in
# square brackets), and practice.py reads it back. A preset from before the plan's items were kinds of ball has
# "training plan:" and no key: it is still the dashboard's (ours: adding from the plan replaces it) but for no item, so the
# balls it launches count as other ball machine balls. A preset the player kept (put in a drill of their own) starts
# with KEPT instead of MARK: adding from the plan leaves it, and it still names its item.
ITEM = re.compile('(?:' + re.escape(MARK) + '|' + re.escape(KEPT) + r'), training plan \[([A-Za-z0-9-]+)\]')
FIELDS = ('x', 'y', 'z', 'h', 'v', 'speed', 'tb', 'lr', 'every')


def dump(v, ind=0):
    """JSON in the game's own layout: two-space indents, "key":value with no space, letters outside ASCII kept; a list
    as [ and its items each on their own lines, one step in, and ] on a line of its own."""
    pad = '  ' * (ind + 1)
    if isinstance(v, dict):
        if not v:
            return '{}'
        items = [pad + json.dumps(k, ensure_ascii=False) + ':' + dump(x, ind + 1) for k, x in v.items()]
        return '{\n' + ',\n'.join(items) + '\n' + '  ' * ind + '}'
    if isinstance(v, list):         # the newer files' drills: each item on its own lines, the bracket on its own line
        items = [pad + dump(x, ind + 1) for x in v]
        return '[\n' + (',\n'.join(items) + '\n' if items else '') + '  ' * ind + ']'
    return json.dumps(v, ensure_ascii=False)


def read(data):
    """A ball machine file (bytes or text) as a dict, or ValueError when it is not one."""
    if isinstance(data, bytes):
        if len(data) > MAX_FILE:
            raise ValueError('the ball machine file is larger than any the game writes')
        data = data.decode('utf-8-sig')
    try:
        v = json.loads(data)
    except ValueError:
        raise ValueError('the ball machine file is not JSON') from None
    shots = v.get('shots') if isinstance(v, dict) else None
    presets = shots.get('data') if isinstance(shots, dict) else None
    if not isinstance(presets, dict) or not all(isinstance(p, dict) for p in presets.values()):
        raise ValueError('that is not a ball machine file (no shots.data)')
    return v


def ours(p):
    return str(p.get('Description', '')).startswith(MARK)


def _keep(p):
    """A preset of the dashboard's made the player's own (they put it in a drill of theirs, or renamed it): adding from the
    plan leaves it."""
    if ours(p):
        p['Description'] = KEPT + p['Description'][len(MARK):]


def _num(x):
    s = ('%.4f' % x).rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


TEMPLATE = {'Description': '', 'isActive': 'False',
            'position': {'raw': {'x': '0', 'y': '0', 'z': '0'}, 'spread': {'x': '0', 'y': '0', 'z': '0'}},
            'direction': {'raw': {'horizontalAngle': '0', 'verticalAngle': '0'}, 'spread': {'horizontalAngle': '0', 'verticalAngle': '0'}},
            'spin': {'raw': {'topBottom': '0', 'leftRight': '0', 'screw': '0'}, 'spread': {'topBottom': '0', 'leftRight': '0', 'screw': '0'}},
            'speedAndRate': {'raw': {'speed': '0', 'secondsPerLaunch': '1', 'PostDelay': '0'},
                             'spread': {'speed': '0', 'secondsPerLaunch': '0', 'PostDelay': '0'}},
            'DataName': '', 'CanUpdate': 'True'}


def item_in(description):
    """The training plan item (its key) a preset's Description names, or None: a preset of the player's own, or one
    from before items were kinds of ball."""
    m = ITEM.match(str(description or ''))
    return m[1] if m else None


def _preset(r, title, name, made, on):
    """One plan_machine row as a preset, keys in the game's order."""
    p = json.loads(json.dumps(TEMPLATE))
    p['Description'] = f'{MARK}, training plan [{r["item"]}]: {title}, from your recent sessions. Made {made}.'
    p['isActive'] = 'True' if on else 'False'
    p['position'] = {'raw': {'x': _num(r['x']), 'y': _num(r['y']), 'z': _num(r['z'])},
                     'spread': {'x': _num(r['xSpread']), 'y': _num(r['ySpread']), 'z': _num(r['zSpread'])}}
    p['direction'] = {'raw': {'horizontalAngle': _num(r['h']), 'verticalAngle': _num(r['v'])},
                      'spread': {'horizontalAngle': _num(r['hSpread']), 'verticalAngle': _num(r['vSpread'])}}
    p['spin'] = {'raw': {'topBottom': _num(r['tb']), 'leftRight': _num(r['lr']), 'screw': '0'},
                 'spread': {'topBottom': _num(r['tbSpread']), 'leftRight': _num(r['lrSpread']), 'screw': '0'}}
    p['speedAndRate'] = {'raw': {'speed': _num(r['speed']), 'secondsPerLaunch': _num(r['every']), 'PostDelay': '0'},
                         'spread': {'speed': _num(r['speedSpread']), 'secondsPerLaunch': '0', 'PostDelay': '0'}}
    p['DataName'] = name
    return p


# A drill as the game writes a new one of the player's own (its id is 'usr_' and eight hex digits). The dashboard's drills
# hold the presets of one item each and are told apart by that alone (the game rewrites names and ids on its own saves):
# a drill that lists one preset, the dashboard's, or every ball of one combo in order (each preset's Description says
# BALL). A drill the player makes in the game of exactly those is taken for the dashboard's; one with the balls in
# another order, or with more, is theirs. A drill of the player's own with more keeps its other presets.
DRILL = {'order': '0', 'ballsPerShot': '1', 'stopMode': '0', 'stopValue': '0', 'speed': '1'}


def _drill(keys, name, ids, rng):
    """A new drill of the player's own holding these presets, each switched on; its id is new to ids (and added)."""
    while True:
        did = 'usr_' + ''.join(rng.choice('0123456789abcdef') for _ in range(8))
        if did not in ids:
            break
    ids.add(did)
    return dict({'id': did, 'name': name}, **DRILL, shots=[{'shotKey': k, 'isActive': 'True'} for k in keys])


def _drills(v):
    """The drills of the player's own in a newer file, each with its list of presets; [] in an older one."""
    return [d for d in v.get('userDrills') or [] if isinstance(d, dict) and isinstance(d.get('shots'), list)]


def _keys(d):
    return [s['shotKey'] for s in d['shots'] if isinstance(s, dict) and isinstance(s.get('shotKey'), str)]


def _dashboards(d, data):
    """A drill the dashboard made: its presets are the dashboard's, of one item (or it lists just one)."""
    keys = _keys(d) if isinstance(d, dict) and isinstance(d.get('shots'), list) else []
    if not keys or not all(k in data and ours(data[k]) for k in keys):
        return False
    items = {item_in(data[k].get('Description')) for k in keys}
    balls = [BALL.search(str(data[k].get('Description', ''))) for k in keys]
    return len(keys) == 1 or len(items) == 1 and None not in items and all(balls) \
        and [(int(b[1]), int(b[2])) for b in balls] == [(j, len(keys)) for j in range(1, len(keys) + 1)]


# A combo (builddata's plan_combos): two balls of the AI's in a row that lose the player points, put on the machine as an
# item of the plan is, as two presets (N.1 and N.2) and a drill that plays them in order. Its key starts with COMBO.
COMBO = 'C-'
BALL = re.compile(r'\(ball (\d+) of (\d+)\)')       # in a combo preset's Description: its place in the combo



def needs(r):
    """Still to work on, as the page splits the plan: not yet at its target. A combo is put on only when picked."""
    return r.get('status') != 'reached' and not str(r.get('key', '')).startswith(COMBO)


def choices(plan_rows, machine_rows):
    """Every item of the training plan that has ball machine settings, in the plan's order and the combos after them, on
    the AI side (the machine plays the AI's balls): [(plan row, its machine rows, still to work on)]. An item has a preset
    for each machine row of its key, in their order: one, or a combo's two."""
    by_item = {}
    for m in sorted((m for m in machine_rows or [] if isinstance(m.get('item'), str)), key=lambda m: m.get('order') or 0):
        by_item.setdefault(m['item'], []).append(m)
    rows = [r for r in plan_rows or [] if isinstance(r.get('key'), str)]
    return [(r, by_item[r['key']], needs(r)) for r in sorted(rows, key=lambda r: (r['key'].startswith(COMBO), r.get('rank') or 0))
            if r['key'] in by_item]


def plan_items(plan_rows, machine_rows, picks=None):
    """The items to put on the ball machine, in the plan's order: [(plan row, its machine rows)]. picks: the item keys
    picked on the page; None means every item still to work on. ValueError for a pick that has no settings, or for
    none at all."""
    every = choices(plan_rows, machine_rows)
    if picks is None:
        return [(r, m) for r, m, need in every if need]
    if not isinstance(picks, (list, tuple)) or not all(isinstance(k, str) for k in picks):
        raise ValueError('items must be a list of plan item keys')
    known = {r['key'] for r, _, _ in every}
    unknown = [k for k in picks if k not in known]
    if unknown:
        raise ValueError('These items have no ball machine settings: ' + ', '.join(unknown[:5]))
    if not picks:
        raise ValueError('Pick at least one item to train.')
    return [(r, m) for r, m, _ in every if r['key'] in picks]


def merge(current, plan_rows, machine_rows, picks=None, today=None, rng=None):
    """The player's ball machine file with the picked items' presets in it (picks: see plan_items).

    current: the file now on the Quest (bytes or text). The dashboard's presets from before (Description starting with
    MARK) are taken out; the player's own are kept as they are, only switched off, so the machine sends the plan's ball
    alone. Each picked item gets a numbered group after the player's highest number (49.1, 50.1 ...), named by the
    item's short label (the plan row's 'short'), and a combo two (49.1 and 49.2, named by the row's short1 and short2); the first
    item's presets are switched on, the others are there to switch on in the game. Each Description names its item
    (item_in). In a file with drills each item is also a drill of its own holding its presets switched on, in order (an
    item's of the same name as its preset, a combo's numbered as its group), and the dashboard's drills from before go
    with their presets.
    Returns (text, info): the file in the game's layout, and {added: [{name, number ('49.1'), group (49), on, drill,
    item, title, title_zh}], removed, kept, top (the player's own highest number, 0 for none), items}."""
    new = json.loads(json.dumps(read(current)))
    info = _put_plan(new, _picked(plan_rows, machine_rows, picks), today or datetime.date.today().isoformat(),
                     rng or random.SystemRandom())
    return dump(new), info


def _picked(plan_rows, machine_rows, picks):
    """plan_items, and ValueError for none at all."""
    items = plan_items(plan_rows, machine_rows, picks)
    if not items:
        raise ValueError('Nothing on the training plan needs work with ball machine settings: pick an item already working, or a combo.'
                         if choices(plan_rows, machine_rows) else 'no item of the training plan has ball machine settings yet')
    return items


def _put_plan(new, items, today, rng):
    """merge's work on a file read (new, changed in place), for these items: returns merge's info."""
    data = new['shots']['data']
    removed = [k for k, p in data.items() if ours(p)]
    drills = isinstance(new.get('userDrills'), list)
    was = {}            # the dashboard's drills from before, by id: the item each was for (the game may have one picked)
    if drills:
        was = {d.get('id'): item_in(data[_keys(d)[0]].get('Description')) for d in new['userDrills'] if _dashboards(d, data)}
        new['userDrills'] = [d for d in new['userDrills'] if not _dashboards(d, data)]
    for k in removed:
        del data[k]
    for p in data.values():
        if 'isActive' in p:
            p['isActive'] = 'False'
    nums = [int(str(p.get('DataName', '')).split('.')[0]) for p in data.values() if str(p.get('DataName', '')).split('.')[0].isdecimal()]
    top = max(nums, default=0)
    added, made = [], {}
    ids = {d.get('id') for d in _drills(new)}
    for gi, (r, ms) in enumerate(items):
        group, keys = top + 1 + gi, []
        for j, m in enumerate(ms, 1):
            while True:
                sid = ''.join(rng.choice(string.ascii_uppercase) for _ in range(6))
                if sid not in data and sid not in removed:
                    break
            name = '%d.%d %s' % (group, j, len(ms) > 1 and r.get(f'short{j}') or r.get('short') or r['key'])
            data[sid] = _preset(m, r.get('title', r['key']) + (f' (ball {j} of {len(ms)})' if len(ms) > 1 else ''), name, today, gi == 0)
            keys.append(sid)
            added.append({'name': name, 'number': '%d.%d' % (group, j), 'group': group, 'on': gi == 0, 'drill': drills,
                          'item': r['key'], 'title': r.get('title', ''), 'title_zh': r.get('title_zh', '')})
        if drills:
            d = _drill(keys, name if len(ms) == 1 else '%d %s' % (group, r.get('short') or r['key']), ids, rng)
            new['userDrills'].append(d)
            made[r['key']] = d['id']
    empty = {id(d) for d in _drills(new) if not d['shots']}
    _drills_in_step(new, set(removed))
    emptied = [d for d in _drills(new) if not d['shots'] and id(d) not in empty]
    if emptied:         # a drill of the player's (made in the game) that held only the plan's old presets
        _unpick(new, {d.get('id') for d in emptied})
        new['userDrills'] = [d for d in new['userDrills'] if not any(d is e for e in emptied)]
    if drills and new.get('selectedDrillId') in was:     # picked in the game and replaced: the new drill of its item
        new['selectedDrillId'] = made.get(was[new['selectedDrillId']], made[items[0][0]['key']])
    return {'added': added, 'removed': len(removed), 'kept': len(data) - len(added), 'top': top,
            'items': [r['key'] for r, _ in items], 'emptied': [str(d.get('name', '')) or 'a drill with no name' for d in emptied]}


def _drills_in_step(v, removed):
    """The drills of a newer file kept in step with shots.data, as the game keeps them: presets taken out leave every
    drill's list, the plain machine's list (noDrillDrill) takes each preset's switch from shots.data, and presets new to
    it join it at the end. A file without drills is left as it is."""
    data = v['shots']['data']
    plain = v.get('noDrillDrill')
    lists = [plain] + [d for k in ('userDrills', 'specialDrills') if isinstance(v.get(k), list) for d in v[k]]
    for d in lists:
        if isinstance(d, dict) and isinstance(d.get('shots'), list):
            d['shots'] = [s for s in d['shots'] if not (isinstance(s, dict) and s.get('shotKey') in removed)]
    if not (isinstance(plain, dict) and isinstance(plain.get('shots'), list)):
        return
    listed = set()
    for s in plain['shots']:
        if isinstance(s, dict) and s.get('shotKey') in data:
            if 'isActive' in data[s['shotKey']]:
                s['isActive'] = data[s['shotKey']]['isActive']
            listed.add(s['shotKey'])
    plain['shots'] += [{'shotKey': k, 'isActive': p.get('isActive', 'False')} for k, p in data.items() if k not in listed]


NUMBER = re.compile(r'(\d+)\.\d+(?:\s|$)')       # a preset's number in its name: the group (12 in '12.3 Long push')


def inventory(v):
    """What a ball machine file (read) holds, as the dashboard lists it:
    {presets: how many the game's list has, drillsKnown: the file has drills (the game's update of December 2026),
     plan: the dashboard's presets [{key, name, item, on, drill (it is a drill of its own too)}],
     drills: the player's own drills [{id, name, presets: [{key, name, on}]}] (each preset with that drill's switch),
     groups: the player's own presets as the game lists them, a run of one number together [{number ('12', '' for a
     preset with none), presets: [{key, name, on, saved (a shot saved from play)}]}],
     saved: how many presets the game's lists of shots saved from play hold}.
    The game's list is noDrillDrill's order with its switches, and shots.data's in a file without it. Drill names are
    the file's own: the game keeps some as its own words (bm_...)."""
    data = v['shots']['data']
    plain = v.get('noDrillDrill')
    listed = [s for s in plain['shots'] if isinstance(s, dict) and s.get('shotKey') in data] \
        if isinstance(plain, dict) and isinstance(plain.get('shots'), list) else []
    seen = {s['shotKey'] for s in listed}
    order = [(s['shotKey'], s.get('isActive')) for s in listed] + [(k, p.get('isActive')) for k, p in data.items() if k not in seen]
    drills = _drills(v)
    theirs = [d for d in drills if not _dashboards(d, data)]
    size = {k: len(_keys(d)) for d in drills if _dashboards(d, data) for k in _keys(d)}     # a plan preset: its drill's
    name = lambda k: str(data[k].get('DataName', ''))
    plan, groups = [], []
    saved = {s['shotKey'] for d in v.get('specialDrills') or [] if isinstance(d, dict) and isinstance(d.get('shots'), list)
             for s in d['shots'] if isinstance(s, dict) and s.get('shotKey') in data}
    for k, on in order:
        if ours(data[k]):
            plan.append({'key': k, 'name': name(k), 'item': item_in(data[k].get('Description')), 'on': on == 'True',
                         'drill': k in size, 'balls': size.get(k, 1)})
            continue
        m = NUMBER.match(name(k))
        num = m[1] if m else ''
        if num and groups and groups[-1]['number'] == num:
            g = groups[-1]
        else:
            g = {'number': num, 'presets': []}
            groups.append(g)
        g['presets'].append({'key': k, 'name': name(k), 'on': on == 'True',
                             'saved': k in saved or data[k].get('isSavedShot') == 'True'})
    return {'presets': len(order), 'drillsKnown': isinstance(v.get('userDrills'), list), 'plan': plan,
            'drills': [{'id': str(d.get('id', '')), 'name': str(d.get('name', '')),
                        'presets': [{'key': s['shotKey'], 'name': name(s['shotKey']), 'on': s.get('isActive') == 'True'}
                                    for s in d['shots'] if isinstance(s, dict) and s.get('shotKey') in data]}
                       for d in theirs],
            'groups': groups, 'saved': len(saved)}


# ---- the player's own changes (the ball machine manager) -----------------------------------------------------------
# The page asks for changes as a list of steps, each naming presets by key and drills by id (never by name or place):
#   {do: 'remove', key}            the preset leaves the file, every list and drill with it (a drill of the dashboard's
#                                  that held only it goes too)
#   {do: 'ungroup', id}            the drill goes; its presets stay in the list (Remove this drill)
#   {do: 'drill', name, keys}      a new drill of the player's own holding these presets, each switched on
#   {do: 'add', id, key}           the preset joins the drill, switched on
#   {do: 'out', id, key}           the preset leaves the drill (it stays in the list)
#   {do: 'switch', id, key, on}    the preset's switch in that drill
#   {do: 'rename', key, name}      the preset's whole name, its number too (the game lists presets by number)
#   {do: 'rename', id, name}       the drill's name
#   {do: 'plan', items}            the training plan's presets for these items, as merge puts them (needs edit's plan)
# A preset of the dashboard's put in a drill of the player's own becomes theirs (_keep), as does every preset of a drill
# they add to, one they rename (with the plan's drill for it), and the one left in a drill of theirs that would
# otherwise read as the dashboard's: adding from the plan leaves those. Grouping a plan preset so takes the place of the
# plan's own drill for it, which goes. Drill steps need a file with drills. What the game has never been seen to hold
# is refused: no presets at all, and an empty drill (taking out the last preset of a drill, or removing it, takes the
# drill out too).
NAME_MAX = 40           # characters in a name the page may give, number and all (the game kept 28; more is untried)


def _label(v, most):
    """A name the player typed, trimmed; ValueError unless 1 to most characters, none of them control characters."""
    v = v.strip() if isinstance(v, str) else ''
    if not v or len(v) > most or any(ord(c) < 32 for c in v):
        raise ValueError(f'Give it a name of 1 to {most} characters.')
    return v


def edit(current, steps, rng=None, plan=None, today=None):
    """The player's ball machine file with their changes made in order (steps: see above). Returns (text, changes): the
    file in the game's layout and each change in words. ValueError for a step that cannot be made, naming it.
    plan: (plan rows, machine rows), for a plan step. A new drill's id and a plan preset's key follow from the steps up
    to them, so the same steps give the same ids, on this file or on one Eleven saved since: the page shows the changes
    before it sends them, and a later step names a drill or preset an earlier one made."""
    new = json.loads(json.dumps(read(current)))
    data = new['shots']['data']
    if not isinstance(steps, list):
        raise ValueError('changes must be a list')
    changes = []
    name = lambda k: str(data[k].get('DataName', '')) or 'a preset with no name'
    for i, st in enumerate(steps):
        if not isinstance(st, dict):
            raise ValueError('each change must be an object')
        do = st.get('do')
        key = st.get('key')
        of_drill = do in ('ungroup', 'add', 'out', 'switch') or do == 'rename' and 'id' in st
        if (do in ('remove', 'add', 'out', 'switch') or do == 'rename' and not of_drill) \
                and not (isinstance(key, str) and key in data):
            raise ValueError('That preset is no longer in the ball machine file: Read the Quest again.')
        drill = None
        if of_drill or do == 'drill':
            if not isinstance(new.get('userDrills'), list):
                raise ValueError("This ball machine file has no drills: Eleven's December 2026 update adds them.")
        if of_drill:
            drill = next((d for d in _drills(new) if d.get('id') == st.get('id')), None)
            if drill is None:
                raise ValueError('That drill is no longer in the ball machine file: Read the Quest again.')
        title = '"%s"' % (str(drill.get('name', '')) or 'a drill with no name') if drill else ''
        theirs = [d for d in _drills(new) if not _dashboards(d, data)]
        plans = [d for d in _drills(new) if _dashboards(d, data)]
        made = rng or random.Random(json.dumps(steps[:i + 1], sort_keys=True))

        def grouped(keys, into):
            """The plan's own drills for these presets go (they are grouped in a drill of the player's now): a note."""
            gone = [d for d in _drills(new) if _dashboards(d, data) and len(_keys(d)) == 1 and _keys(d)[0] in keys]
            if not gone:
                return ''
            if new.get('selectedDrillId') in {d.get('id') for d in gone}:
                new['selectedDrillId'] = into
            new['userDrills'] = [d for d in new['userDrills'] if not any(d is g for g in gone)]
            return " (in place of the plan's own drill for it)" if len(gone) == 1 else " (in place of the plan's own drills for them)"
        if do == 'remove':
            if len(data) == 1:
                raise ValueError('Keep at least one preset: the game has not been seen with none.')
            emptied = [d for d in _drills(new) if _keys(d) == [key]]
            _unpick(new, {d.get('id') for d in emptied})
            changes.append('Remove ' + name(key) + ''.join(
                f', and the drill "{d.get("name") or "a drill with no name"}" it was alone in' for d in emptied if not _dashboards(d, data)))
            if emptied:
                new['userDrills'] = [d for d in new['userDrills'] if not any(d is e for e in emptied)]
            del data[key]
            for d in [new.get('noDrillDrill')] + [d for k in ('userDrills', 'specialDrills') if isinstance(new.get(k), list) for d in new[k]]:
                if isinstance(d, dict) and isinstance(d.get('shots'), list):
                    d['shots'] = [x for x in d['shots'] if not (isinstance(x, dict) and x.get('shotKey') == key)]
        elif do == 'ungroup':
            _unpick(new, {drill.get('id')})
            new['userDrills'] = [d for d in new['userDrills'] if d is not drill]
            changes.append(f'Remove the drill {title} (its presets stay)')
        elif do == 'drill':
            label, keys = _label(st.get('name'), NAME_MAX), st.get('keys')
            if not isinstance(keys, list) or not keys or not all(isinstance(k, str) and k in data for k in keys) \
                    or len(set(keys)) != len(keys):
                raise ValueError('Tick the presets for the new drill: each once, each still in the file.')
            d = _drill(keys, label, {d.get('id') for d in _drills(new)}, made)
            note = grouped(keys, d['id'])
            new['userDrills'].append(d)
            for k in keys:
                _keep(data[k])
            changes.append(f'New drill "{label}" with {len(keys)} preset{"s" if len(keys) != 1 else ""}{note}')
        elif do == 'add':
            if key in _keys(drill):
                raise ValueError(f'{name(key)} is in the drill {title} already.')
            if _dashboards(drill, data):
                raise ValueError(f'The drill {title} is one the training plan made: make a drill of your own instead.')
            note = grouped([key], drill.get('id'))
            drill['shots'].append({'shotKey': key, 'isActive': 'True'})
            for k in _keys(drill):
                if k in data:
                    _keep(data[k])
            changes.append(f'Put {name(key)} in the drill {title}{note}')
        elif do == 'out':
            if key not in _keys(drill):
                raise ValueError(f'{name(key)} is not in the drill {title}.')
            if _keys(drill) == [key]:
                raise ValueError(f'{name(key)} is the last preset in the drill {title}: remove the drill instead.')
            if _dashboards(drill, data):
                raise ValueError(f'The drill {title} is one the training plan made: make a drill of your own instead.')
            drill['shots'] = [s for s in drill['shots'] if not (isinstance(s, dict) and s.get('shotKey') == key)]
            changes.append(f'Take {name(key)} out of the drill {title}')
        elif do == 'switch':
            on = st.get('on')
            if not isinstance(on, bool) or key not in _keys(drill):
                raise ValueError('A switch needs a preset of that drill and on (true or false).')
            for s in drill['shots']:
                if isinstance(s, dict) and s.get('shotKey') == key:
                    s['isActive'] = 'True' if on else 'False'
            changes.append(f'Switch {name(key)} {"on" if on else "off"} in the drill {title}')
        elif do == 'rename' and of_drill:
            label = _label(st.get('name'), NAME_MAX)
            if label == drill.get('name'):
                raise ValueError(f'The drill {title} has that name already.')
            mine = _dashboards(drill, data)
            for k in _keys(drill) if mine else ():
                _keep(data[k])
            drill['name'] = label
            changes.append(f'Rename the drill {title} to "{label}"' + (YOURS if mine else ''))
        elif do == 'rename':
            old = name(key)
            full = _label(st.get('name'), NAME_MAX)          # the whole name: its number (the game's group) too
            if full == data[key].get('DataName'):
                raise ValueError(f'{old} has that name already.')
            mine = ours(data[key])
            own = [d for d in _drills(new) if _keys(d) == [key] and d.get('name') == data[key].get('DataName')]   # its drill
            if mine:
                _keep(data[key])
            data[key]['DataName'] = full
            for d in own:
                d['name'] = full
            changes.append(f'Rename {old} to "{full}"' + (', and its drill' if own else '') + (YOURS if mine else ''))
        elif do == 'plan':
            if plan is None:
                raise ValueError('The training plan is not at hand to add from.')
            picks = st.get('items')
            if not isinstance(picks, list):
                raise ValueError('items must be a list of plan item keys')
            items = _picked(plan[0], plan[1], picks)
            on = any(p.get('isActive') == 'True' for p in data.values() if not ours(p))
            old = [k for k, p in data.items() if ours(p)]
            gone = sum(1 for d in _drills(new) if _dashboards(d, data))
            mine = [(d, sum(k in old for k in _keys(d))) for d in theirs if any(k in old for k in _keys(d))]
            info = _put_plan(new, items, today or datetime.date.today().isoformat(), made)
            got, n = [a['number'] for a in info['added']], len(info['items'])
            words = (f'Add {len(got)} preset{"s" if len(got) != 1 else ""} from your training plan as '
                     + (got[0] if len(got) == 1 else f'{got[0]} to {got[-1]}')
                     + (',' if not info['added'][0]['drill'] else
                        ', a drill of its own,' if len(got) == 1 else ', each a drill of its own,' if n == len(got) else
                        f", in {n} drill{'s' if n != 1 else ''} (a combo's balls in order),"))
            if old:                    # what they replace, said in full: a short "they go" read as cut off
                words += (" in place of the plan's earlier preset" if len(old) == 1 else f" in place of the plan's {len(old)} earlier presets")
                if gone:
                    words += f" and {'its' if len(old) == 1 else 'their'} drill{'s' if gone != 1 else ''}"
            for d, n in mine:          # a drill of theirs (made in the game) that held n of them and keeps others
                if any(d is x for x in _drills(new)):
                    who = 'it is' if len(old) == 1 else 'they are' if n == len(old) else 'one of them is' if n == 1 else f'{n} of them are'
                    words += f'; {who} taken out of your drill "{d.get("name") or "a drill with no name"}"'
            for title in info['emptied']:
                words += f'; your drill "{title}" held only those, so it is removed too'
            words = words.rstrip(',')
            if on:
                words += '; your own presets are switched off'
            changes.append(words)
        else:
            raise ValueError('unknown change: ' + str(do)[:20])
        # a drill of theirs left holding only plan presets must not read as the dashboard's, and a drill of the plan's a
        # step made partly theirs (one of a combo's presets put in their own drill, or renamed) is theirs; the one can
        # lead to the other, so until nothing changes. The change says which presets besides those it names go with it.
        named, also = {st.get('key')} | set(st.get('keys') if isinstance(st.get('keys'), list) else []), []
        while True:
            mixed = [d for d in _drills(new) if any(d is x for x in theirs) and _dashboards(d, data)
                     or any(d is x for x in plans) and not _dashboards(d, data) and any(ours(data[k]) for k in _keys(d) if k in data)]
            if not mixed:
                break
            for d in mixed:
                for k in _keys(d):
                    if k in data and ours(data[k]):
                        _keep(data[k])
                        also += [name(k)] if k not in named else []
        if also and changes:
            one = len(also) == 1
            changes[-1] += (f"; {', '.join(also)} {'is' if one else 'are'} yours now, in {'a drill' if one else 'drills'} of "
                            f"yours (adding from the plan leaves {'it' if one else 'them'})")
    return dump(new), changes


YOURS = ' (yours now: adding from the plan leaves it)'


def _unpick(v, gone):
    """The game's picked drill moved off drills about to go (gone: their ids) to another drill of the player's own;
    ValueError when there is none, since a drill the file does not hold is no pick to leave the game with."""
    if v.get('selectedDrillId') not in gone:
        return
    other = [d.get('id') for d in _drills(v) if d.get('id') not in gone and isinstance(d.get('id'), str)]
    if not other:
        raise ValueError('Eleven has that drill picked and you have no other drill to pick instead: pick another drill in '
                         'the game first.')
    v['selectedDrillId'] = other[0]


MIN_BALLS = 20          # an item's ball gets a preset when the log has the settings of this many of its balls at least
RALLY_SPREAD = 0.5      # a rally ball preset's spread, as a share of the half-width of the AI's middle half


def spread(q1, q3, role):
    """A preset setting's spread from the quartiles of the AI's balls for a plan item: half the width of their middle
    half, and RALLY_SPREAD of that for a rally ball. The machine draws each setting on its own, while in the balls a
    preset comes from they go together, so at the full width a speed or an elevation at its edge sends a rally ball
    long or into the net (builddata, plan_machine). A serve (role R, a return's ball) keeps it whole."""
    return (q3 - q1) / 2 * (1.0 if role == 'R' else RALLY_SPREAD)


def preset(pos, vel, rr):
    """The ball machine settings that launch this ball, or None.

    pos, vel, rr: where the ball was, its velocity (m/s) and its rotation rate (degrees a second) as it left the bat,
    in the frame where the player stands at -z (mirror a ball first when the player stood at +z).
    Returns {x, y, z (m), h, v (degrees), speed (m/s), tb, lr (turns a second)}."""
    if not pos or not vel or not rr:
        return None
    vx, vy, vz = vel
    sp = math.sqrt(vx * vx + vy * vy + vz * vz)
    if not sp or vz >= 0:           # not on its way to the player
        return None
    dx, dy, dz = vx / sp, vy / sp, vz / sp
    lev = math.hypot(dx, dz)
    h = math.atan2(-dx, -dz)
    ax, az = dz / lev, -dx / lev                    # the topspin axis: level, square to the flight
    bx, by, bz = dy * az, dz * ax - dx * az, -dy * ax   # the flight crossed with it
    rx, ry, rz = rr
    return {'x': pos[0] + ARM * math.sin(h), 'y': pos[1] - BASE_Y, 'z': pos[2] - BASE_Z + ARM * math.cos(h),
            'h': math.degrees(h), 'v': math.degrees(math.asin(max(-1.0, min(1.0, dy)))), 'speed': sp,
            'tb': (rx * ax + rz * az) / 360, 'lr': -(rx * bx + ry * by + rz * bz) / 360}
