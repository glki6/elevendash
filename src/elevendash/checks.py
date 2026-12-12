"""Checks on a coaching plan that the player's own AI wrote from a brief (coach.py) and the player pasted back.

The plan is JSON of the shape the brief asks for (schema elevendash.prescription/1, plans.py). Errors make a plan
unusable: the player gets them as one message to paste back to their AI, which fixes them. Warnings are shown with
the plan:
- structure: required fields, kinds, at least one drill with a success criterion and one target per focus;
- evidence: every cited fact id exists in the evidence pack; every number in an observation appears in the facts
  it cites (a number from another fact is 'misattributed', one from nowhere 'ungrounded');
- sources: every cited passage id was given to the model; no sources at all when none were given; free citations
  (title, chapter, page) when the player's AI has their books itself (source_ids=None);
- targets: the metric exists, `now` matches the measured value, the target points the right way and is reachable;
- ball machine: a preset id that the pack does not hold;
- technique: TECHNIQUE_RULES, known mistakes (contact below the centre without backspin, weight onto the racket-side
  leg, centimetres or milliseconds in a cue, a late ball "coming faster"), and item_flags: an open bat on an item
  whose balls are mostly topspin, waiting for the ball to drop on an item about pace or fast balls, timing advice or
  causes that the item's own timing numbers contradict;
  warnings with a count, or errors for the repair round with strict_technique;
- measured vs suspected: observations must not describe the body, grip, racket or swing (the logs see only the ball);
  likely causes must carry a confidence and a way to check them.
"""
import re

from . import facts, kinds

BODY = re.compile(r"(?i)\b(elbows?|wrists?|shoulders?|hips?|knees?|feet|foot|stance|grip|grips|posture|backswing|"
                  r"follow[- ]?through|weight (shift|transfer)|racket angle|bat angle|bat face|racket face|blade angle|"
                  r"swing path|your swing|footwork|legs?|torso|trunk|forearm|arm)\b")
NUM = re.compile(r'(?<![\w.])(\d+(?:\.\d+)?)(?=\s*(%|m/s|r/s|ms|cm|°|deg|degrees|\b))')
CONFIDENCE = {'low', 'medium', 'high'}

# Known technique errors, found by reading plans that AI models wrote from these facts. A red pen for mistakes models
# make repeatedly, not a technique model: each rule is a (name, pattern, pattern that excuses it) on one
# sentence of a cue or a likely cause.
BACKSPIN = r'(?i)back\s?spin|under\s?spin|chop|push|cut|slice|no[- ]spin|little[- ]spin|light spin'


class Said:
    """A pattern that counts only where the sentence does not deny it ("do not wait for it to drop", "not after it
    starts to drop"): a negation within the four words before the match cancels that match."""
    NEG = re.compile(r"(?i)\b(not|don't|do not|never|no|instead of|rather than|without|avoid)\b\W+(\w+\W+){0,4}$")

    def __init__(self, pattern):
        self.rx = re.compile(pattern)

    def search(self, s):
        return next((m for m in self.rx.finditer(s) if not self.NEG.search(s[:m.start()])), None)


_IT = r'(it|the ball|the slow ball|the fast ball|a slow ball|a fast ball)'
# advice or a claim to meet the ball as it comes down from the top of its bounce
_NOT_BEFORE = r'(?:(?!before|until)[^.;:]){0,60}'        # "let it rise and hit it before it drops" is early, not late
LATE = Said(r'(?i)\b(wait\w*\b[^.;:]{0,25}\b(drop|fall|come down)|let ' + _IT + r'\b' + _NOT_BEFORE + r'\b(drop|fall|come down)\w*|'
            r'(as|once|when|while|after) ' + _IT + r' (is |has )?(already )?((start|begin|began)\w* to )?'
            r'(drop|fall|descend|come down)\w*|on the (drop|way down))')
# a cause that says the player meets the ball late (looser: a cause describes what happens, not what to do)
LATE_CAUSE = Said(r'(?i)\b(too late|late contact|(meet|take|hit|contact|catch|play)\w*\b[^.;:]{0,30}\blate\b|'
                  r'(dropping|falling) (away|low)|' + LATE.rx.pattern[4:] + ')')
EARLY = Said(r'(?i)\b((meet|take|hit|contact|catch|play|block)\w*\b[^.;:]{0,30}\b(early|earlier|sooner|on the rise|'
             r'(as|while) (it|the ball) (is )?(still )?(rising|comes up|coming up)|before (it|the ball) (peaks|drops))|'
             r'too early|on the rise)\b')
TIME = r'(?i)buy (yourself )?time|more time|step(ping)? back|from (far|further|deep|distance|mid)|lob|defen[cs]'
TECHNIQUE_RULES = [
    # contact below the centre of the ball is for lifting backspin; against topspin it sends the ball long or high
    ('contact below centre without backspin', re.compile(r'(?i)below (the )?(cent(er|re)|middle)( of the ball)?|'
                                                         r'(toward|towards|at|on|near) the bottom of the ball'),
     re.compile(BACKSPIN)),
    # in a forehand the weight goes from the racket-side leg to the other one, not onto it
    ('weight onto the racket-side leg', re.compile(r'(?i)(onto|on to|towards?) (the |your )?(racket|bat|playing)[- ]side '
                                                   r'(leg|foot)'), None),
    # a cue the player cannot feel or see during a rally (rule 10 of the brief)
    ('unfeelable unit in a cue', re.compile(r'(?i)\d\s*(cm|ms|millisecond|°|deg(rees)?)\b'), None),
    # a ball past the top of its bounce has slowed down; it does not come at the player faster
    ('ball faster after it drops', Said(r'(?i)\b(ball|it)\s+(\w+\s+){0,2}?((comes?|arrives?|gets?|reaches?|travels?|moves|'
                                        r'is moving|flies)\b[^.;:]{0,20}\b(faster|quicker|with more (pace|speed))|speeds? up|'
                                        r'picks? up (speed|pace)|gains? (speed|pace)|accelerates?)\b'),
     re.compile(r"(?i)\b(not|n't|no|never)\b[^.;:]{0,15}\b(come|comes|arrive|arrives|faster|quicker|speed|gain)")),
]
CUE_ONLY = {'unfeelable unit in a cue'}           # causes may quote the measurements; cues are what the player does
NEEDS_LATE = {'ball faster after it drops'}       # only where this sentence or the one before is about a late ball
# Families of plan items (drills.FAMILIES) where waiting for the ball to drop works against the item itself. Elsewhere it
# is a sound choice: a slow, spinny loop off the drop keeps a slow ball on the table (a review of such cues found most
# of them sound on the other items).
LATE_IS_WRONG = {'rally-fast': 'getting the fast ball back'}
# An open bat (or getting under the ball) lifts backspin; against topspin it sends the ball long. A cue that asks for
# it on an item whose balls are mostly topspin (topspin share minus backspin share at least TOPSPIN_LEAN; the shares
# are of the item's kind, which has one spin kind of names.py as it reaches the bat: topspin and heavy topspin count
# for topspin, heavy backspin, the one kind that keeps backspin through the bounce, for backspin; light backspin is
# turned into light topspin by it, so it counts for neither, as "little spin" did before; the balls that come back
# off a heavy backspin serve (a return, role R) reach the bat as light topspin too, after two bounces (measured: about a
# quarter of the spin a rally topspin ball brings), spin not strong enough for either side of the check, so by
# the same size rule they count for neither, while a rally ball with heavy backspin, which has bounced once, keeps
# its backspin), without limiting it to backspin or a ball with light spin. A mistake models make often,
# even while citing book passages that say the opposite; "too open" and "less open" are about closing it.
TOPSPIN_LEAN = 0.3
_BAT = r'(?:bat|racket|racquet|blade|paddle)'
OPEN_BAT = Said(r'(?i)\b(?:open(?:s|ing)?\s+(?:up\s+)?(?:the\s+|your\s+|a\s+|an\s+|that\s+)?' + _BAT + r'(?:\s+(?:face|angle))?|'
                r'open(?:s|ing)?\s+(?:up\s+)?(?:the\s+|your\s+)?(?:face|' + _BAT + r'\s+angle)|'
                r'(?:' + _BAT + r'|face)(?:\s+(?:face|angle))?[\s-]+(?:(?:is|stays?|kept|a|little|touch|bit|slightly|more|'
                r'fraction|than|feels|natural|usual|just|now|neutral|to)[\s-]+){0,6}open(?:ed|er)?\b|'
                r'more\s+open|opener|get(?:ting)?\s+(?:under|beneath)\s+(?:and\s+behind\s+)?(?:the\s+ball|it)\b)')
NOT_OPENING = re.compile(r'(?i)\b(?:too|less|over)[- ]?open|\bopen(?:ed|ing)?\s+too\s+(?:much|far)')
# the cue is for another ball: named by its spin, or as the push or chop it comes from (not the player's own push or
# chop: "stroke upward rather than pushing" is still about the topspin ball)
NOT_TOPSPIN_BALL = re.compile(r'(?i)back\s?spin|under\s?spin|no[- ]spin|little[- ]spin|light[- ]spin|low[- ]spin|'
                              r'\bfloat|(?:against|off|on|from|to)\s+(?:a\s+|the\s+|their\s+)?(?:push|chop|cut|slice)|'
                              r'(?:pushed|chopped)\s+ball')
# a correction after a ball went into the net ("on net misses, open the bat slightly"; "if it goes long, close it")
# adjusts the angle the player already has, which is sound against topspin too
NET_CORRECTION = re.compile(r'(?i)\b(?:on|for|after)\s+(?:a\s+|the\s+|your\s+)?net\s+(?:miss(?:es)?|balls?)\b|'
                            r'\b(?:if|when|whenever)\s+(?:the\s+ball|it|you|a\s+ball|your\s+ball|the\s+return|a\s+return)'
                            r'\s+(?:\w+\s+){0,2}(?:in(?:to)?\s+)?the\s+net\b|\b(?:if|when)\s+you\s+net\b')
# what to do instead, said in the fix message when technique mistakes count as errors (check(strict_technique=True))
TECHNIQUE_FIX = {
    # through the back of the ball, not over the top: contact over the top lowers the ball, and these misses are often
    # net balls
    'open bat against topspin': 'most balls on this item come with topspin, and an open bat (or getting under the ball) '
    'sends topspin long: keep the bat closed and get the lift to clear the net from the swing, brushing upward and '
    'forward through the back of the ball and finishing high (against net misses, close the bat a little less rather '
    'than opening it, and say the same in any cause that blames a bat that is too closed); open it only for backspin '
    'or a ball with light spin, and name that ball if the cue is only for it',
    'contact below centre without backspin': 'contact below the centre is for lifting backspin; for the ball that comes '
    'in here (see its incoming spin) say where to contact it, or name backspin if the cue is only for backspin',
    'weight onto the racket-side leg': 'in a forehand the weight moves from the racket-side leg onto the other leg',
    'unfeelable unit in a cue': 'say it as something the player can feel or see (where on the bounce, how far from '
    'the table, how high); keep centimetres, milliseconds and degrees in observations and targets',
    'late contact on this item': 'waiting for the ball to drop takes pace off your shot, and against a fast topspin '
    'ball it leaves you meeting a falling ball further from the table; on this item meet it at the top of the bounce or '
    'as it rises (a spinny loop off the drop is for keeping a slow ball on the table, or for lifting backspin: name '
    'backspin if the cue is only for backspin)',
    'ball faster after it drops': 'a ball taken late has slowed down, it does not come faster; the trouble with a late '
    'ball is that it has dropped lower and is falling, so the bat angle that works at the top of the bounce no longer '
    'fits it',
    'timing advice against the numbers': "this item's timing numbers (ms after bounce, landed vs missed, in its "
    'investigation) point the other way: give the timing they support, or leave timing out of this cue',
    'timing cause the numbers do not show': "this item's timing numbers (ms after bounce, landed vs missed, in its "
    'investigation) do not show it: say so and lower the confidence to low, or leave timing out of this cause',
}


def _sentences(text):
    return [s.strip() for s in re.split(r'(?<=[.;:!?])\s+|\s+[—-]\s+', str(text)) if s.strip()]


def _texts(f):
    out = [('cue', t.get('cue') or '', None) for t in f.get('technique') or [] if isinstance(t, dict)]
    out += [('cause', c.get('text') or '', c) for c in f.get('likely_causes') or [] if isinstance(c, dict)]
    return out


def technique_flags(rx):
    """[(where, rule name, sentence)] for every sentence of a cue or a likely cause that breaks a TECHNIQUE_RULE."""
    out = []
    for i, f in enumerate((rx or {}).get('focus') or [], 1):
        if not isinstance(f, dict):
            continue
        for kind, text, _ in _texts(f):
            prev = ''
            for sentence in _sentences(text):
                for name, bad, excuse in TECHNIQUE_RULES:
                    if kind == 'cause' and name in CUE_ONLY:
                        continue
                    if name in NEEDS_LATE and not (LATE_CAUSE.search(prev + ' ' + sentence) and not EARLY.search(sentence)):
                        continue
                    if bad.search(sentence) and not (excuse and excuse.search(sentence)):
                        out.append((f'focus {i} {kind}', name, sentence))
                prev = sentence
    return out


def _item(pack, f):
    """The plan entry a focus item is about, or None."""
    item = str(f.get('plan_item') or '').strip('[] ')
    return next((e for e in (pack or {}).get('plan') or [] if e.get('id') == item), None)


def _timing_of(s):
    """(landed ms, missed ms, effect word) from one summary of an investigation, or None."""
    ms = ((s or {}).get('landed_vs_missed') or {}).get('ms_after_bounce')
    eff = ((s or {}).get('landed_vs_missed_effect') or {}).get('ms_after_bounce')
    if not ms or None in ms or not eff or eff == 'too few to tell':
        return None
    return ms[0], ms[1], eff


def _timing(pack, e):
    """The plan item's landed-vs-missed contact timing: (investigation id, landed ms, missed ms, effect word), or None."""
    inv = (pack or {}).get('investigations', {}).get((e or {}).get('investigation'))
    t = _timing_of((inv or {}).get('overall'))
    return (e['investigation'],) + t if t else None


# the kinds of incoming ball a cause can name are not a choice: an item is one kind of ball, and so one spin kind.
# The kinds of miss a cause can name, as the investigations' miss groups call them (facts.MISS_NAME); a cause about the
# balls that went into the net is checked against those balls' timing (set against all the landed balls), which can
# differ from the timing of all the misses together
MISS_GROUPS = {'into the net': re.compile(r'(?i)\bnet[- ](?:miss(?:es)?|balls?)\b|\b(?:in|into) the net\b|\bnett(?:ed|ing)\b'),
               'own side of the table': re.compile(r'(?i)\bown (?:side|half)\b'),
               'short of the net': re.compile(r'(?i)\bshort of the net\b')}


def _named_timing(pack, e, text):
    """[(label, landed ms, missed ms, effect word)] for the kinds of miss a cause names, else for the whole item (whose
    balls are all of one spin kind, so a cause that names a spin is about the whole item)."""
    inv = (pack or {}).get('investigations', {}).get((e or {}).get('investigation')) or {}
    groups = (inv.get('breakdowns') or {}).get('miss') or {}
    out = []
    for name, rx in MISS_GROUPS.items():
        t = _timing_of(groups.get(name)) if rx.search(text) else None
        if t:
            out.append((f"{e['investigation']}/miss={name}",) + t)
    if not out:
        t = _timing(pack, e)
        out = [t] if t else []
    return out


# a timing word joined by a slash to another explanation ("contact too low/late", "too early/flat") is one guess among
# several, usually beside a real difference in another measure; the claim is not the timing
_ONE_GUESS = re.compile(r'(?i)\w/(too )?(late|early)\b|\b(late|early)/\w')
# a cue that also offers the top of the bounce or the rising ball ("as it descends for spin, or at the top of the bounce
# for speed") gives the player the right option for pace; "as it drops after the top of the bounce" does not
_TOP_TOO = r'\bat the (top|peak) of (the |its )?bounce|\bas it rises|\bon the rise'


def spin_shares(e):
    """(topspin share, backspin share) of a plan item's balls, from its kind's spin: (1, 0) for topspin and heavy topspin,
    (0, 1) for heavy backspin in a rally. Light backspin (the bounce turns it to about no spin) is in neither, and so is
    the return of a heavy backspin serve: after two bounces it reaches the bat as light topspin, spin not strong enough
    for either side of the check (far less than a rally topspin ball). None for an entry whose key is not a kind's."""
    try:
        role, _, spin = kinds.parse((e or {}).get('key'))[:3]
    except ValueError:
        return None
    if role == 'R' and spin == 'B':
        return (0.0, 0.0)
    return (1.0, 0.0) if spin in 'tT' else (0.0, 1.0) if spin == 'B' else (0.0, 0.0)


def topspin_lean(e):
    """The item's topspin share minus its backspin share, or None."""
    s = spin_shares(e)
    return s[0] - s[1] if s else None


def item_flags(rx, pack):
    """[(where, rule name, sentence)] for what is wrong on this plan item in particular:
    - a cue for an open bat (or getting under the ball) on an item whose balls are mostly topspin (TOPSPIN_LEAN),
      unless it is for backspin or a ball with light spin, or a correction after net misses;
    - a cue to wait for the ball to drop on an item where that works against the item (LATE_IS_WRONG), unless it is
      for backspin or for buying time;
    - a cue to take the ball later (or earlier) where the item's missed balls were already met later (or earlier)
      than the landed ones;
    - a cause with medium or high confidence that blames late (or early) contact where the numbers show no real
      difference, or the opposite: the numbers of the spin groups (heavy backspin, light backspin) and the kinds of miss (into
      the net, own side, short of the net) the cause names, else the item's overall numbers."""
    out = []
    for i, f in enumerate((rx or {}).get('focus') or [], 1):
        if not isinstance(f, dict):
            continue
        e = _item(pack, f)
        if not e:
            continue
        shares = spin_shares(e)
        if shares and shares[0] - shares[1] >= TOPSPIN_LEAN:
            for kind, text, _ in _texts(f):
                # the ball a clause is for may be named earlier in the same sentence, before a colon or a dash:
                # "Against backspin incoming: more open bat"; "Against light spin, still loop — open the racket"
                for whole in re.split(r'(?<=[.;!?])\s+', text) if kind == 'cue' else []:
                    lead = ''
                    for sentence in _sentences(whole):
                        said = lead + ' ' + sentence
                        if (OPEN_BAT.search(sentence) and not NOT_TOPSPIN_BALL.search(said)
                                and not NET_CORRECTION.search(said) and not NOT_OPENING.search(sentence)):
                            out.append((f"focus {i} cue ({e['id']}: {shares[0]:.0%} of its balls come with topspin, "
                                        f"{shares[1]:.0%} with backspin)", 'open bat against topspin', sentence))
                        lead = said
        if e.get('family') in LATE_IS_WRONG:
            for kind, text, _ in _texts(f):
                for sentence in _sentences(text) if kind == 'cue' else []:
                    if LATE.search(sentence) and not re.search(f'{BACKSPIN}|{TIME[4:]}|{_TOP_TOO}', sentence):
                        out.append((f"focus {i} cue ({e['id']}: {LATE_IS_WRONG[e['family']]})", 'late contact on this item',
                                    sentence))

        def way(t):
            """Which way the missed balls differ in timing from the landed ones: 'late', 'early' or None."""
            _, landed, missed, eff = t
            return None if eff == 'no real difference' else 'late' if missed > landed else 'early' if missed < landed else None

        def where(kind, ts):
            return f'focus {i} {kind} (' + '; '.join(f'{g}: landed {a:g} vs missed {b:g} ms after the bounce, {eff}'
                                                     for g, a, b, eff in ts) + ')'
        for kind, text, cause in _texts(f):
            if kind == 'cue':
                t = _timing(pack, e)
                if not t:
                    continue
                for sentence in _sentences(text):
                    if re.search(BACKSPIN, sentence):
                        continue                    # cues for backspin only are left to the technique rules
                    if (LATE.search(sentence) and way(t) == 'late') or (EARLY.search(sentence) and way(t) == 'early'):
                        out.append((where(kind, [t]), 'timing advice against the numbers', sentence))
            elif str(cause.get('confidence', '')).lower() in ('medium', 'high'):
                ts = _named_timing(pack, e, text)
                if not ts:
                    continue
                ways = {way(t) for t in ts}
                for sentence in _sentences(text):
                    if _ONE_GUESS.search(sentence):
                        continue
                    late, early = LATE_CAUSE.search(sentence), re.search(r'(?i)\btoo early\b', sentence)
                    if (late and 'late' not in ways) or (early and 'early' not in ways):
                        out.append((where(kind, ts), 'timing cause the numbers do not show', sentence))
    return out


MODES = {'ball_machine', 'ai_match', 'serve_practice', 'shadow', 'other'}


def _ids(pack):
    ids = {e['id'] for e in pack['plan']} | {f['id'] for f in pack['findings']} | {g['id'] for g in pack['missed']}
    ids |= {c['id'] for c in pack.get('combos', [])}       # a brief from before combos has none
    ids |= {s['id'] for s in pack['sessions']} | {m['id'] for m in pack['metrics'].values()} | {h['id'] for h in pack['history']}
    ids |= set(pack['investigations'])
    ids |= {e['id'] for e in pack.get('lately', [])}
    if pack.get('serve'):
        ids.add(SERVE_ITEM)
    presets = {m['id'] for e in pack['plan'] for m in e['machine_presets']}       # a combo's are facts, not for a focus's drill
    return ids, presets


def _norm(s):
    return ' '.join(str(s).strip('[] ').lower().split())


def resolve(eid, bl):
    """The evidence blocks a cited id stands for. Exact ids (the same letters first: M-A-t-B-s-bB and M-A-b-B-s-bB are
    two metrics); an investigation id (I-P1) or a coach's own query (Q1) with all its breakdowns; and a breakdown id that
    models shorten ('I-P1/miss=own side' for 'I-P1/miss=own side of the table')."""
    e = _norm(eid)
    keys = {_norm(k): k for k in bl}
    if str(eid).strip('[] ') in bl:
        return [str(eid).strip('[] ')] + ([k for n, k in keys.items() if n.startswith(e + '/')] if '/' not in e else [])
    if e in keys:
        out = [keys[e]]
        if '/' not in e:
            out += [k for n, k in keys.items() if n.startswith(e + '/')]
        return out
    if '/' in e:
        return [k for n, k in keys.items() if n.startswith(e)]
    return []


def _evidence_ok(eid, ids, bl=None):
    return str(eid).strip('[] ') in ids or bool(bl and resolve(eid, bl))


def numbers_in(text):
    return [float(m.group(1)) for m in NUM.finditer(text)]


FACT = re.compile(r'^\[([^\]]+)\]')
SERVE_ITEM = 'SV'       # the brief's fact on the player's own serve, which a focus may name as its plan_item (not 'serve': a legacy metric key)
SERVE_METRIC = 'serve_landed'


def blocks(evidence_text):
    """{fact id: its text}: a line '[id] ...' and the indented lines under it."""
    out, cur = {}, None
    for line in evidence_text.splitlines():
        m = FACT.match(line)
        if m:
            cur = m.group(1)
            out[cur] = out.get(cur, '') + line + '\n'
        elif cur and line.startswith('   '):
            out[cur] += line + '\n'
        else:
            cur = None
    return out


def cited_numbers(ids, bl):
    """Numbers in the facts cited: an id cites its own block, and an investigation id (I-fh) all of its breakdowns."""
    nums = []
    for e in ids:
        for k in resolve(e, bl):
            nums += numbers_in(bl[k])
    return nums


def grounded(num, evidence_numbers, tol=0.051):
    if num in (0, 1, 2, 3, 4, 5, 10, 100):        # small counts and round numbers are not claims about the data
        return True
    return any(abs(num - e) <= tol for e in evidence_numbers)


def whole_tries(v):
    """A min_tries as the answer format asks for it: a whole number of tries, 1 or more (150, or 150.0)."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 1 and float(v).is_integer()


# what each part of an answer must be (the answer format in plans.RULES, which plans.rules fills in): text, a list of texts, a list of objects;
# a field left out is not a shape error (the checks below say what is missing)
TEXTS, OBJECTS = 'a list of texts', 'a list of objects'
SHAPE = {
    None: {'schema': 'text', 'brief': 'text', 'summary': 'text', 'not_measurable': 'text', 'focus': OBJECTS},
    'focus': {'plan_item': 'text', 'title': 'text', 'observations': OBJECTS, 'likely_causes': OBJECTS,
              'technique': OBJECTS, 'drills': OBJECTS, 'targets': OBJECTS},
    'observations': {'text': 'text', 'evidence': TEXTS},
    'likely_causes': {'text': 'text', 'confidence': 'text', 'evidence': TEXTS, 'how_to_check': 'text', 'sources': TEXTS},
    'technique': {'cue': 'text', 'why': 'text', 'sources': TEXTS},
    'drills': {'name': 'text', 'mode': 'text', 'ball_machine_preset': 'text', 'setup': 'text', 'sets': 'text',
               'success': 'text', 'progression': TEXTS, 'sources': TEXTS},
    'targets': {'metric': 'text', 'by': 'text'},
}
PART = {'observations': 'observation', 'likely_causes': 'likely cause', 'technique': 'technique cue', 'drills': 'drill',
        'targets': 'target'}


def _shape_ok(v, kind):
    if kind == 'text':
        return isinstance(v, str)
    if not isinstance(v, list):
        return False
    return all(isinstance(x, str) for x in v) if kind == TEXTS else all(isinstance(x, dict) for x in v)


def shape_errors(rx):
    """What in an answer is not of the shape the answer format asks for (a number where a text belongs, a text where
    a list belongs, a min_tries that is not a whole number). The other checks read the answer only once this is []."""
    out = []

    def fields(obj, part, where):
        for k, kind in SHAPE[part].items():
            if obj.get(k) is not None and not _shape_ok(obj[k], kind):
                out.append(f'{where}"{k}" must be {kind}')
    fields(rx, None, '')
    for i, f in enumerate(rx.get('focus') if isinstance(rx.get('focus'), list) else [], 1):
        if not isinstance(f, dict):
            continue
        fields(f, 'focus', f'focus {i}: ')
        for part, name in PART.items():
            if not isinstance(f.get(part), list):
                continue
            for j, x in enumerate(f[part], 1):
                if isinstance(x, dict):
                    fields(x, part, f'focus {i}, {name} {j}: ')
                    if part == 'targets' and x.get('min_tries') is not None and not whole_tries(x['min_tries']):
                        out.append(f'focus {i}, {name} {j}: "min_tries" must be a whole number of tries, such as 150')
    return out


def check(rx, pack, evidence_text, source_ids=(), strict_technique=False):
    """{'ok', 'errors', 'warnings', 'stats'} for a plan (rx) against the facts of the brief it answers: the pack
    (facts.pack) and the facts as the brief gave them (facts.text). source_ids: the passage ids the brief gave (None:
    the AI cites books it has itself, by title and page, which cannot be checked). strict_technique: known technique
    mistakes (TECHNIQUE_RULES) are errors, so the fix message asks for them to be fixed, instead of warnings. An answer
    of another shape gets only its shape errors (shape_errors)."""
    errors, warnings = [], []
    ids, presets = _ids(pack)
    ev_nums = numbers_in(evidence_text)
    bl = blocks(evidence_text)
    free_sources = source_ids is None
    source_ids = set(source_ids or ())
    stats = {'focus': 0, 'observations': 0, 'causes': 0, 'cues': 0, 'drills': 0, 'drills_with_success': 0,
             'drills_with_progression': 0, 'targets': 0, 'sources_cited': 0, 'distinct_sources': 0,
             'ungrounded_numbers': 0, 'misattributed_numbers': 0, 'bad_evidence_ids': 0, 'body_claims_in_observations': 0, 'machine_drills': 0,
             'technique_flags': 0}
    if not isinstance(rx, dict):
        return {'ok': False, 'errors': ['not a JSON object'], 'warnings': [], 'stats': stats}
    shape = shape_errors(rx)
    if shape:
        return {'ok': False, 'errors': shape, 'warnings': [], 'stats': stats}
    if rx.get('schema') != 'elevendash.prescription/1':
        warnings.append('schema is not elevendash.prescription/1')
    focus = rx.get('focus')
    if not isinstance(focus, list) or not focus:
        errors.append('focus must be a non-empty list')
        focus = []
    cited = set()
    pids = [e['id'] for e in pack['plan']]      # the plan's items as the brief names them: P1, P2 ...
    serve_fact = SERVE_ITEM in bl
    lately = {_norm(e['id']) for e in pack.get('lately', [])}
    for i, f in enumerate(focus, 1):
        where = f'focus {i}'
        if not isinstance(f, dict):
            errors.append(f'{where}: not an object')
            continue
        stats['focus'] += 1
        pi = f.get('plan_item')
        pid = pi.strip().strip('[]').strip() if isinstance(pi, str) else None
        serve_focus = pid is not None and pid.upper() == SERVE_ITEM
        if serve_focus:
            if not serve_fact:
                errors.append(f"{where}: plan_item {pi} is not in the evidence (this brief has no {SERVE_ITEM} fact)")
        elif pids and pid not in pids:
            errors.append(f"{where}: plan_item must be one of the plan's items ({', '.join(pids)})"
                          + (f' or {SERVE_ITEM}' if serve_fact else '') + (f', not {pi}' if pi else ''))
        elif pid and _norm(pid) in lately:
            errors.append(f"{where}: plan_item {pi} is a kind worse lately: a fact to cite, never a plan item")
        elif not pids and pi and not _evidence_ok(pi, ids, bl):
            errors.append(f"{where}: plan_item {pi} is not in the evidence")
        for o in f.get('observations') or []:
            stats['observations'] += 1
            t = (o.get('text') or '') if isinstance(o, dict) else str(o)
            ev = (o.get('evidence') or []) if isinstance(o, dict) else []
            if not ev:
                errors.append(f'{where}: an observation cites no evidence: "{t[:60]}"')
            for e in ev:
                if not _evidence_ok(str(e), ids, bl):
                    stats['bad_evidence_ids'] += 1
                    errors.append(f'{where}: evidence id {e} does not exist')
            own = cited_numbers(ev, bl)
            bad = [n for n in numbers_in(t) if not grounded(n, own)]
            nowhere = [n for n in bad if not grounded(n, ev_nums)]
            if nowhere:
                stats['ungrounded_numbers'] += len(nowhere)
                errors.append(f'{where}: numbers not in the evidence: {nowhere} in "{t[:80]}"')
            if len(bad) > len(nowhere):
                stats['misattributed_numbers'] += len(bad) - len(nowhere)
                errors.append(f'{where}: numbers {[n for n in bad if n not in nowhere]} are not in the facts this observation '
                              f'cites ({", ".join(map(str, ev))}): cite the fact they come from, in "{t[:80]}"')
            if BODY.search(t):
                stats['body_claims_in_observations'] += 1
                errors.append(f'{where}: an observation talks about the body/racket, which the logs do not measure: "{t[:80]}"')
        for c in f.get('likely_causes') or []:
            stats['causes'] += 1
            if not isinstance(c, dict):
                errors.append(f'{where}: a likely cause is not an object')
                continue
            if str(c.get('confidence', '')).lower() not in CONFIDENCE:
                errors.append(f'{where}: a likely cause needs confidence low/medium/high')
            if not c.get('how_to_check'):
                warnings.append(f'{where}: a likely cause has no way to check it')
            for e in c.get('evidence') or []:
                if not _evidence_ok(str(e), ids, bl):
                    stats['bad_evidence_ids'] += 1
                    errors.append(f'{where}: evidence id {e} does not exist')
            cited |= set(c.get('sources') or [])
        for t in f.get('technique') or []:
            stats['cues'] += 1
            cited |= set((t.get('sources') if isinstance(t, dict) else None) or [])
        drills = f.get('drills') or []
        if not drills:
            errors.append(f'{where}: no drill')
        for d in drills:
            if not isinstance(d, dict):
                errors.append(f'{where}: a drill is not an object')
                continue
            stats['drills'] += 1
            if d.get('mode') and d['mode'] not in MODES:
                warnings.append(f"{where}: drill mode {d['mode']} is not one of {sorted(MODES)}")
            if d.get('success'):
                stats['drills_with_success'] += 1
            else:
                errors.append(f"{where}: drill \"{d.get('name', '?')}\" has no success criterion")
            if len(d.get('progression') or []) >= 2:
                stats['drills_with_progression'] += 1
            pre = d.get('ball_machine_preset')
            if pre:
                stats['machine_drills'] += 1
                if pre not in presets:
                    errors.append(f'{where}: ball machine preset {pre} does not exist (have: {sorted(presets)})')
            cited |= set(d.get('sources') or [])
        targets = f.get('targets') or []
        if not targets:
            errors.append(f'{where}: no measurable target')
        for t in targets:
            stats['targets'] += 1
            key = facts.metric_id(t.get('metric'))
            if serve_focus and key != SERVE_METRIC:
                errors.append(f"{where}: a focus on {SERVE_ITEM} is measured by {SERVE_METRIC}, not {t.get('metric')}")
                continue
            m = pack['metrics'].get(key)
            if not m:
                errors.append(f"{where}: target metric {t.get('metric')} is not one of the metrics given")
                continue
            now, tgt = t.get('now_pct'), t.get('target_pct')
            if not isinstance(now, (int, float)) or abs(now - m['now_pct']) > 0.15:
                errors.append(f"{where}: target {t.get('metric')} now_pct {now} differs from the measured {m['now_pct']}")
            if not isinstance(tgt, (int, float)):
                errors.append(f"{where}: target {t.get('metric')} has no numeric target_pct")
            else:
                # an item's measure at or above the dashboard's own target (already working, or at 100%) may be held
                hold = m.get('at_target', False)
                better = tgt < m['now_pct'] if m['lower_is_better'] else tgt >= m['now_pct'] if hold else tgt > m['now_pct']
                if not better:
                    errors.append(f"{where}: target {t.get('metric')} {tgt} is not better than now {m['now_pct']}"
                                  + (": it is at or above the dashboard's target already, so hold it at its now" if hold else ''))
                if abs(tgt - m['now_pct']) > 15:
                    warnings.append(f"{where}: target {t.get('metric')} moves {abs(tgt - m['now_pct']):.1f} points: likely out of reach")
                if not 0 <= tgt <= 100:
                    errors.append(f"{where}: target {tgt} is not a percentage")
            if not t.get('min_tries'):
                warnings.append(f"{where}: target {t.get('metric')} has no min_tries (how many tries before judging)")
    for where, name, sentence in technique_flags(rx) + item_flags(rx, pack):
        stats['technique_flags'] += 1
        msg = f'{where}: technique: {name}: "{sentence[:120]}"'
        if strict_technique:
            errors.append(f'{msg} ({TECHNIQUE_FIX[name]})')
        else:
            warnings.append(msg)
    stats['sources_cited'] = len(cited)
    stats['distinct_sources'] = len(cited) if free_sources else len(cited & source_ids)
    bad_src = set() if free_sources else cited - source_ids
    if bad_src:
        errors.append(f'sources cited that were not given: {sorted(bad_src)}')
    return {'ok': not errors, 'errors': errors, 'warnings': warnings, 'stats': stats}
