import contextlib
import io
import os
import random
import re
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))
from elevendash import cli, extract, logstore, redact, sample, workspace  # noqa: E402

# made-up values in the shapes real logs use: plain JSON, JSON inside a JSON string, numbers, lists
# (the place has five decimals: the generated logs' own numbers have four, so none of them can be the same number)
FAKE = '\n'.join([
    '[01/05/2026 18:00:00][100,7] [Auth] {"AuthToken":"tok-AAAA1111","PlatformAccessToken":"FAKEPLATFORMTOKEN99"}',
    '[01/05/2026 18:00:01][200,14] [Account] {"PlatformUserId":123456789012,"Username":"sample.player","DeviceId":"dev-0099xyz"}',
    '[01/05/2026 18:00:02][300,21] [Geo] {"Latitude":"51.50722","Longitude":"-0.12765","CountryCode":"GB","LocalIP":"10.1.2.3"}',
    '[01/05/2026 18:00:03][400,28] [Online] "{\\"HomeUserId\\":\\"777888999000\\",\\"PlayerNames\\":[\\"rival.one\\",\\"sample.player\\"]}"',
    '[01/05/2026 18:00:04][500,36] [Chat] sample.player joined the room hosted at 203.0.113.9',
    '[01/05/2026 18:00:05][600,43] [UserCommunication] voice packet',
    '\tsomething about voice',
    '[01/05/2026 18:00:06][700,50] [Settings] Paddle settings loaded: {"paddleHand":"Right","gripAngle":50}',
])
SECRETS = ('tok-AAAA1111', 'FAKEPLATFORMTOKEN99', '123456789012', 'sample.player', 'dev-0099xyz', '51.50722', '-0.12765',
           '10.1.2.3', '777888999000', 'rival.one', '203.0.113.9', 'voice')

# the shapes an independent review (2026-11-19) found the first version let through, all made up
MORE = '\n'.join([
    '[01/05/2026 18:01:00][800,57] [Account] {"UserName":"Bo","token":"tkn-ZZZZ5555","accessToken":"acc-YYYY4444"}',
    '[01/05/2026 18:01:01][900,64] [Account] Logged in as Bo',
    '[01/05/2026 18:01:02][1000,71] [Profile] {"DisplayName":"Shown Name","Email":"someone@example.com","oculusId":"oc-31337x"}',
    '[01/05/2026 18:01:03][1100,78] [Geo] {"City":"Springfield","Region":"Northshire","Address":{"Street":"1 Fake Lane","Zip":"99999"}}',
    '[01/05/2026 18:01:04][1200,85] [Device] {"SerialNumber":"SN-4455667788","refresh_token":"rfr-XXXX3333"}',
    '[01/05/2026 18:01:05][1300,92] [Net] GET https://api.example.com/v1/me?access_token=urltok-WWWW2222&x=1',
    '[01/05/2026 18:01:06][1400,99] [Net] Authorization: Bearer brr-VVVV1111abcd',
    '[01/05/2026 18:01:07][1500,106] [Net] jwt eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.c2lnbmF0dXJlLWZha2U',
    '[01/05/2026 18:01:08][1600,113] [Net] connected to fe80::1ff:fe23:4567:890a and 2001:db8:85a3:0:0:8a2e:370:7334',
    '[01/05/2026 18:01:09][1700,120] [Config] session_token=sess-UUUU0000 user_id=4242424242',
    '[01/05/2026 18:01:10][1800,127] [Account] {"UserName":"Quote\\"Tail"}',
])
MORE_SECRETS = ('tkn-ZZZZ5555', 'acc-YYYY4444', 'Bo', 'Shown Name', 'someone@example.com', 'oc-31337x', 'Springfield',
                'Northshire', '1 Fake Lane', 'SN-4455667788', 'rfr-XXXX3333', 'urltok-WWWW2222', 'brr-VVVV1111abcd',
                'eyJhbGciOiJIUzI1NiJ9', 'fe80::1ff', '2001:db8', 'sess-UUUU0000', '4242424242', 'Quote', 'Tail')


def present(secret, text):
    return redact._pattern(secret).search(text) is not None


# keep='game': lines about play that elevendash does not read (kept), other lines (left out), and a name in a game line
PLAY = [
    '[01/05/2026 18:02:00][1900,134] [Physics-BallCollisions]..preCollisionState:{pos:(0.1,0.2,0.3),vel:(1.0,2.0,3.0)}',
    '[01/05/2026 18:02:01][2000,141] [Error][TRACKING]: pose failure 1:2  3  4',
    '[01/05/2026 18:02:02][2100,148] [GameLogic]setting current state from PostBounce to PostHit',
    '[01/05/2026 18:02:03][2200,155] [Info]ServesLeft being set from 2 to 1',
    '[01/05/2026 18:02:04][2300,162] [AIAnimation][AI]: AI Difficulty level:7  AI reducedMistake:False',
    '[01/05/2026 18:02:05][2400,169] [Info]Ball launcher settings loaded:',
    '    "secondsPerLaunch": 1.5,',
]
OTHER = [
    '[01/05/2026 18:02:10][2500,176] [Info]Total memory: 512 MB',
    '[01/05/2026 18:02:11][2600,183] [TCPSERVERCOMMUNICATIONS]Sending a message (step1) :(20 bytes)',
    '[01/05/2026 18:02:12][2700,190] [Activity][STARTUP TIMING] boot took 3 s',
    '[01/05/2026 18:02:13][2800,197] [Trackables-Info]tracked 4 things',
    '[01/05/2026 18:02:14][2900,204] [Replays-Info]uploading',
    '[01/05/2026 18:02:15][2950,207] [Info]sent to the server: 7 bytes',
    '[01/05/2026 18:02:16][2960,208] [Info]paddle image download done',
]
NAMED = '[01/05/2026 18:02:20][3000,211] [GameLogic]serve by sample.player'


# The patterns as they were before they were made faster (1.2.1): the faster ways must find exactly what these find
OLD_FIELD = re.compile(r'((?<![\w])\\?"(?:' + redact._KEYS + r')\\?"\s*:\s*)'
                       r'(' + redact._ESC + '|' + redact._PLAIN + r'|-?\d[\d.eE+-]*|\[[^\]]*\]|\{[^{}]*\})', re.I)
OLD_PAIR = re.compile(r'(?<![\w"])((?:' + redact._KEYS + r')\s*[=:]\s*)(?!\s*["\[{\\])([^\s,;&"\'<>)\]}]+)', re.I)
OLD_JWT = re.compile(r'\beyJ[\w-]{4,}\.[\w-]{4,}\.[\w-]{4,}')
OLD_IPV4 = re.compile(r'(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])')


def old_found(text):
    got = set()
    for m in OLD_FIELD.finditer(text):
        got.update(v for v in redact._values(m.group(2)) if v)
    for m in OLD_PAIR.finditer(text):
        got.add(m.group(2))
    return got


def old_scrub(text, found):
    n = {'fields': 0, 'mentions': 0, 'addresses': 0}

    def field(m):
        q = '\\"' if m.group(2).startswith('\\"') else '"'
        return m.group(1) + q + redact.MARK + q

    text, n['fields'] = OLD_FIELD.subn(field, text)
    text, k = OLD_PAIR.subn(lambda m: m.group(1) + redact.MARK, text)
    n['fields'] += k
    for v in sorted(filter(redact._worth, found), key=len, reverse=True):
        text, k = redact._pattern(v).subn(redact.MARK, text)
        n['mentions'] += k
    for rx, to in ((redact.BEARER, r'\g<1>' + redact.MARK), (OLD_JWT, redact.MARK), (redact.EMAIL, redact.MARK)):
        text, k = rx.subn(to, text)
        n['mentions'] += k
    text, k = OLD_IPV4.subn('0.0.0.0', text)
    n['addresses'] += k
    text, k = redact.IPV6.subn('::', text)
    n['addresses'] += k
    return text, n


# pieces that sit on the edges of the rules: keys in any case and inside longer words, escaped quotes, numbers next to
# digits and points, Unicode letters and digits, e-mail, tokens, IPv4 and IPv6 shapes, line ends
PIECES = ['UserId', 'userid', 'USER_ID', 'user_id', 'Token', 'token', 'AuthToken', 'xToken', 'Token2', 'Username',
          'Region', 'City', 'Address', 'IPAddress', 'Bearer ', 'bearer\n', '"', '\\"', '\\\\', ':', '=', ': ', ' = ', ' ',
          ' ', '\n', '\r\n', '\t', '{', '}', '[', ']', ',', ';', '&', '?', '-', '.', '_', '123456', '1234567', '-123456',
          '12', '0', '9', 'Bo', 'bo', 'sample.player', 'Sample.Player', 'abc', 'value-1', 'é', 'ü', '٣', '²', 'K', 'ſ',
          'eyJ', 'eyJhbGciOi', 'xeyJabcd.efgh.ijkl', 'abcd', '.efgh', '@', 'mail.example.com', 'a.b@c.de', '::', 'fe80',
          '1ff', ':0:', '10.1.2.3', '1.2.3.4.5', '255.255.255.255', '0.0.0', 'REDACTED', 'null', 'true']


class FasterFinders(unittest.TestCase):
    """_found, _scrub and the `left` count find their values faster than the patterns above did (1.2.1): the same
    copy and counts, made up text built to sit on the edges of each rule."""
    def texts(self):
        rng = random.Random(20261202)
        for _ in range(1500):
            yield ''.join(rng.choice(PIECES) for _ in range(rng.randint(5, 80)))
        yield '\n'.join([FAKE, MORE])

    def test_same_values_and_copy_as_before(self):
        for text in self.texts():
            found = old_found(text)
            self.assertEqual(redact._found(text), found, repr(text))
            extra = found | {'123456', '-123456', 'Bo', 'sample.player', 'abc', '٣٣٣٣٣٣'}
            self.assertEqual(redact._scrub(text, extra), old_scrub(text, extra), repr(text))
            for v in filter(redact._worth, extra):
                self.assertEqual(list(redact._hits(text, v)), [m.start() for m in redact._pattern(v).finditer(text)],
                                 (v, text))
            self.assertEqual(redact.JWT.findall(text), OLD_JWT.findall(text), repr(text))
            self.assertEqual(redact.IPV4.findall(text), OLD_IPV4.findall(text), repr(text))


class Redact(unittest.TestCase):
    def test_full_fields_mentions_and_blocks(self):
        out, n = redact.redact(FAKE, full=True)
        for s in SECRETS:
            self.assertNotIn(s, out)
        self.assertEqual(n['left'], 0)
        self.assertGreaterEqual(n['fields'], 11)
        self.assertGreaterEqual(n['mentions'], 1)          # the name in the chat line, outside any field
        self.assertEqual(n['dropped'], 2)                   # the UserCommunication entry and its continuation line
        self.assertIn('"paddleHand":"Right"', out)
        self.assertIn('\\"HomeUserId\\":\\"REDACTED\\"', out)   # escaped JSON stays escaped JSON

    def test_full_catches_the_shapes_the_review_found(self):
        out, n = redact.redact(FAKE + '\n' + MORE, full=True)
        for s in SECRETS + MORE_SECRETS:
            self.assertFalse(present(s, out), s)
        self.assertEqual(n['left'], 0)
        self.assertIn('18:01:08', out)                      # times are not network addresses

    def test_default_keeps_only_what_is_read(self):
        out, n = redact.redact(FAKE + '\n' + MORE)
        for s in SECRETS + MORE_SECRETS:
            self.assertFalse(present(s, out), s)
        self.assertEqual(n['left'], 0)
        self.assertEqual(out.strip().splitlines(), ['[01/05/2026 18:00:06][700,50] [Settings] Paddle settings loaded: {"paddleHand":"Right"}'])

    def test_game_keeps_every_line_about_play(self):
        text = '\n'.join([FAKE, MORE] + PLAY + OTHER + [NAMED])
        out, n = redact.redact(text, keep='game')
        self.assertEqual(n['left'], 0)
        lines = out.splitlines()
        for line in PLAY:
            self.assertIn(line, lines)
        for line in OTHER:
            self.assertNotIn(line, lines)
        self.assertIn('[01/05/2026 18:02:20][3000,211] [GameLogic]serve by REDACTED', lines)   # scrubbed like the rest
        for s in SECRETS + MORE_SECRETS:
            self.assertFalse(present(s, out), s)
        # everything the dashboard copy keeps is in it too, in the same order
        dash = redact.redact(text)[0].splitlines()
        self.assertEqual([l for l in lines if l in set(dash)], dash)
        self.assertEqual(redact.redact(text, full=True), redact.redact(text, keep='full'))
        with self.assertRaises(ValueError):
            redact.redact(text, keep='some')

    def test_the_level_said_as_the_ai_plays_is_kept(self):
        """The only line with the level since game version 0.477: a copy without it would build no AI match."""
        said = next(line for line in PLAY if 'Difficulty level:' in line)
        self.assertIn(said, redact.redact('\n'.join([FAKE] + PLAY))[0].splitlines())

    def test_which_ai_it_was_is_kept_and_no_other_setting(self):
        out = redact.redact('\n'.join(['[12/23/2026 21:00:00][1,1] [Settings]Loading AISettings', '{', '  "version":"4",',
                                       '  "useLegacyAI":"False",', '  "pendingMotionNotice":"False"', '}']))[0]
        self.assertEqual(out.strip(), '[12/23/2026 21:00:00][1,1] [Settings] AI settings loaded: {"useLegacyAI":"False"}')
        self.assertIn('{"useLegacyAI":"True"}', redact.redact('[12/23/2026 21:00:00][1,1] x\n  "useLegacyAI":"True",')[0])

    def test_the_games_version_is_kept_without_the_rest_of_its_line(self):
        out = redact.redact('[12/23/2026 21:28:46]Beginning of log "ALL" Full filename: ALL-12.23.2026.9.28.46.PM.log -- '
                            'application version -- 0.477.40')[0]
        self.assertEqual(out.strip(), '[12/23/2026 21:28:46]Beginning of log -- application version -- 0.477.40')

    def test_the_country_of_a_player_who_set_none_is_not_looked_for_elsewhere(self):
        """Game version 0.477 writes Earth, which is no one's country, and part of other words."""
        out, n = redact.redact('[01/05/2026 18:00:02][300,21] [Geo] {"CountryCode":"Earth"} in d3.geoNaturalEarth1', full=True)
        self.assertEqual(out.strip(), '[01/05/2026 18:00:02][300,21] [Geo] {"CountryCode":"REDACTED"} in d3.geoNaturalEarth1')
        self.assertEqual(n['left'], 0)

    def test_match_data_unchanged(self):
        with tempfile.TemporaryDirectory() as d:
            names = sample.write_logs(d)
            for name in (names[0], names[-1]):              # one against the AI, one online (names, ids and ratings)
                src = os.path.join(d, name)
                with open(src, 'a', encoding='utf-8') as f:
                    f.write(FAKE + '\n' + MORE + '\n')
                for keep in redact.KEEPS:
                    dst = os.path.join(d, f'redacted-{keep}.log')
                    n = redact.redact_file(src, dst, keep=keep)
                    self.assertEqual(n['left'], 0)
                    a, b = extract.extract_log(src), extract.extract_log(dst)
                    self.assertEqual(len(a), len(b))
                    for x, y in zip(a, b):
                        self.assertEqual(x['games'], y['games'])
                        if keep != 'full':      # the full copy blanks the player ids, so the ratings go with them
                            self.assertEqual(x.get('rating'), y.get('rating'))
                    with open(dst, encoding='utf-8') as f:
                        text = f.read()
                    for s in ('sample.player', 'rival.', str(sample.MY_ID)):
                        self.assertNotIn(s, text)
            with self.assertRaises(ValueError):
                redact.redact_file(src, src)


class ExportLogs(unittest.TestCase):
    """export_logs(): a zip of the logs, each redacted as picked under its own name, and a note; never overwrites."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = workspace.init(os.path.join(self.tmp.name, 'ws'))
        self.names = sample.write_logs(self.ws.logs)
        logstore.compress(self.ws.logs, self.names[0])           # one kept compressed, as imported logs are
        self.out = os.path.join(self.ws.root, 'export', 'logs')

    def tearDown(self):
        self.tmp.cleanup()

    def test_all_logs_game_lines_by_default(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['--dir', self.ws.root, 'export-logs']), 0)
        (zip_name,) = os.listdir(self.out)
        self.assertRegex(zip_name, r'^eleven-logs-game-\d{4}-\d{2}-\d{2}-\d{4}\.zip$')
        with zipfile.ZipFile(os.path.join(self.out, zip_name)) as z:
            self.assertEqual(sorted(z.namelist()), sorted(self.names + ['README.txt']))
            for name in self.names:
                with logstore.open_text(logstore.path(self.ws.logs, name), errors='surrogateescape', newline='') as f:
                    want = redact.redact(f.read(), keep='game')[0]
                self.assertEqual(z.read(name).decode('utf-8', 'surrogateescape'), want, name)
            self.assertIn('every line about play', z.read('README.txt').decode('utf-8'))

    def test_some_logs_dashboard_data_never_overwritten(self):
        pick = self.names[:2]
        a, n = redact.export_logs(self.ws.logs, self.out, 'dashboard', pick, say=lambda *_: None, lang='zh')
        b, _ = redact.export_logs(self.ws.logs, self.out, 'dashboard', pick, say=lambda *_: None)
        self.assertNotEqual(a, b)
        self.assertEqual((n['logs'], n['bytes']), (2, os.path.getsize(a)))
        with zipfile.ZipFile(a) as z:
            self.assertEqual(sorted(z.namelist()), sorted(pick + ['README.txt']))
            self.assertIn('只有 Eleven Dashboard 會讀的內容', z.read('README.txt').decode('utf-8'))
        with self.assertRaises(ValueError):
            redact.export_logs(self.ws.logs, self.out, 'game', ['ALL-01.01.2001.1.00.00.PM.log'], say=lambda *_: None)
        with self.assertRaises(ValueError):
            redact.export_logs(self.ws.logs, self.out, 'some', None, say=lambda *_: None)

    def test_nothing_written_if_a_value_is_left(self):
        real = redact.redact
        with mock.patch.object(redact, 'redact', lambda text, keep: (real(text, keep=keep)[0], {'left': 1, 'kept': 0})):
            with self.assertRaises(ValueError) as e:
                redact.export_logs(self.ws.logs, self.out, 'game', None, say=lambda *_: None)
        self.assertIn('nothing was exported', str(e.exception))
        self.assertEqual(os.listdir(self.out), [])


if __name__ == '__main__':
    unittest.main()
