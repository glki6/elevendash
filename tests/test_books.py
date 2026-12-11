"""Your own coaching books (books.py): reading EPUB, PDF, Markdown and text, cutting them into passages, finding the
passages that fit a brief's measures, how a brief and a kept plan cite them, and that the books stay on the computer.
Every book here is made up for the tests; nothing from the player's own folder is read or written."""
import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'src'))
sys.path.insert(0, HERE)
from elevendash import backup, books, cli, coach, diagnose, plans, sample, workspace  # noqa: E402
from coachkit import old_six_builds, valid_plan  # noqa: E402

# A made-up coaching book: each section is long enough to be a passage of its own.
BOOK = """# Practical Table Tennis

**Author:** Test Coach

## Chapter 1. Returning serve

### Attacking a long topspin serve

When the serve is long and carries topspin, step in with the right foot and meet the ball just after the top of
the bounce. Close the bat a little, because the topspin makes the ball jump off the racket, and swing forward more
than upward. A forehand loop against a long topspin serve needs a short backswing; the ball comes quickly and a
long swing makes you late. Keep the wrist firm and let the forearm turn over at contact so the return stays low.

### Return of serve against backspin

Against a long backspin serve the bat must open. Lift the ball with an upward swing from below the table, brush
the back of the ball and finish high above the head. If the return goes into the net, open the bat angle more and
lift harder; if it flies long, brush thinner instead of hitting through. Watch the server's bat at contact: a
chopping motion from high to low means backspin, and the return of serve starts with reading it.

## Chapter 2. The topspin rally

### Keeping the loop on the table

Consistency in rallies comes from margin. Aim the topspin loop well over the net and toward the middle of the
table, not the lines. A steady rally needs the same stroke every time: the same ready position, the same contact
point in front of the body and the same follow through. Count how many balls in a row land on the table and only
add speed once twenty land without a miss. A loop that keeps the ball on the table wins more points than a fast one.

### When the loop goes into the net

A topspin loop that goes into the net is usually hit too late or with the bat too closed. Against topspin keep
the angle closed but swing forward and upward; against backspin open the angle and lift. Bend the knees so the
stroke starts low, and contact the ball at the top of the bounce. A ball that does not get over the net is the most
common miss of a player learning to loop, and the cure is height over the net with a little more upward swing.

## Chapter 3. Blocking

### Blocking a fast topspin attack

Against a fast topspin attack use a short block. Hold the bat in front of the body, close the angle and let the
speed of the incoming ball do the work. Do not swing: a long stroke against speed sends the ball long. Meet the
ball early, just after the bounce, and push the bat slightly forward. A good block takes the pace off and places
the ball wide, so the attacker has to move before the next stroke, and blocking fast balls becomes calm and safe.

## Chapter 4. Footwork and timing

### Getting to the ball in time

Footwork and the ready position decide whether you reach the ball in time. Stand with the feet wider than the
shoulders, the weight on the front of the feet and the knees bent. After every stroke return to the ready position
so the next ball is never too far away. Small steps keep the balance; a big lunge leaves you off balance for the
next ball. Practise side to side movement with two-point drills until the steps come without thinking.

### Hitting at the top of the bounce

Timing is the moment of contact. The top of the bounce gives the most room over the net and the most control.
Hitting late, after the ball has fallen, forces an upward stroke and many balls go into the net or off the end.
Watch the ball onto the bat, start the swing as the ball bounces on your side and meet it at its highest point.
Players who are late after the bounce should stand a little closer to the table and shorten the backswing.

## Index

block, 3; footwork, 4; loop, 2; net, 2; serve, 1; timing, 4; topspin, 1, 2, 3; ready position, 4; rally, 2
"""


def write(path, text):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    return path


def epub(path, chapters, title='A Made-up EPUB', author='Test Writer', lang='en', extra=None):
    """A small EPUB: chapters [(heading, [paragraph, ...]), ...], one file each, with an NCX table of contents."""
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('mimetype', 'application/epub+zip')
        z.writestr('META-INF/container.xml', '<?xml version="1.0"?><container version="1.0" '
                   'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile '
                   'full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        items = ''.join(f'<item id="c{i}" href="c{i}.xhtml" media-type="application/xhtml+xml"/>' for i in range(len(chapters)))
        spine = ''.join(f'<itemref idref="c{i}"/>' for i in range(len(chapters)))
        z.writestr('OEBPS/content.opf', '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="2.0">'
                   '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
                   f'<dc:title>{title}</dc:title><dc:creator>{author}</dc:creator><dc:language>{lang}</dc:language></metadata>'
                   f'<manifest>{items}<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/></manifest>'
                   f'<spine toc="ncx">{spine}</spine></package>')
        points = ''.join(f'<navPoint id="n{i}"><navLabel><text>{h}</text></navLabel><content src="c{i}.xhtml"/></navPoint>'
                         for i, (h, _) in enumerate(chapters))
        z.writestr('OEBPS/toc.ncx', '<?xml version="1.0"?><ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">'
                   f'<navMap>{points}</navMap></ncx>')
        for i, (h, paras) in enumerate(chapters):
            body = f'<h1>{h}</h1>' + ''.join(f'<p>{p}</p>' for p in paras)
            z.writestr(f'OEBPS/c{i}.xhtml', '<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml">'
                       f'<head><title>{h}</title></head><body>{body}</body></html>')
        for name, data in (extra or {}).items():
            z.writestr(name, data)
    return path


def pdf(path, pages):
    """A small PDF with a text layer: pages [(heading, [line, ...]), ...], the heading in bold 18 pt, lines in 11 pt."""
    def esc(s):
        return s.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
    objs = ['<< /Type /Catalog /Pages 2 0 R >>', None,
            '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
            '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>']
    kids = []
    for head, lines in pages:
        ops = [f'BT /F2 18 Tf 72 720 Td ({esc(head)}) Tj ET']
        ops += [f'BT /F1 11 Tf 72 {690 - 14 * i} Td ({esc(ln)}) Tj ET' for i, ln in enumerate(lines)]
        stream = '\n'.join(ops).encode('latin-1')
        objs.append(f'<< /Length {len(stream)} >>\nstream\n'.encode('latin-1') + stream + b'\nendstream')
        objs.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> '
                    f'/Contents {len(objs)} 0 R >>')
        kids.append(len(objs))
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>"
    out, offsets = bytearray(b'%PDF-1.4\n'), []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f'{i} 0 obj\n'.encode() + (o if isinstance(o, bytes) else o.encode('latin-1')) + b'\nendobj\n'
    xref = len(out)
    out += f'xref\n0 {len(objs) + 1}\n0000000000 65535 f \n'.encode() + b''.join(f'{o:010d} 00000 n \n'.encode() for o in offsets)
    out += f'trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode()
    with open(path, 'wb') as f:
        f.write(bytes(out))
    return path


LINES = ['Against a fast topspin attack hold the bat in front of the body and close',
         'the angle. Let the speed of the ball do the work and do not swing at it, because',
         'a long stroke against speed sends the ball off the end of the table. Meet the',
         'ball early, just after the bounce, and push the bat slightly forward. A good',
         'block takes the pace off the ball and places it wide, so the attacker must',
         'move before the next stroke. Practise the block against a partner who loops',
         'to your backhand corner, then to the middle, then anywhere on the table.']


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = os.path.join(self.tmp, 'ws')
        os.makedirs(self.root)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        books._cache.clear()

    def book(self, name='practical-table-tennis.md', text=BOOK):
        return write(os.path.join(self.tmp, name), text)


class Reading(Base):
    def test_markdown_follows_the_chapters(self):
        blocks, meta = books.read_text(self.book())
        self.assertEqual(meta, {'title': 'Practical Table Tennis', 'author': 'Test Coach'})
        heads = [(b['level'], b['text']) for b in blocks if b['kind'] == 'heading']
        self.assertEqual(heads[:3], [(1, 'Chapter 1. Returning serve'), (2, 'Attacking a long topspin serve'),
                                     (2, 'Return of serve against backspin')])
        chunks = books.chunk(blocks, 'bk-0000000000')
        self.assertEqual(len(chunks), 8)        # the seven sections, and the index
        first = chunks[0]
        self.assertEqual(first['id'], 'bk-0000000000:0001')
        self.assertEqual(first['path'], ['Chapter 1. Returning serve', 'Attacking a long topspin serve'])
        self.assertRegex(first['loc'], r'^line \d+$')
        self.assertTrue(first['text'].startswith('When the serve is long'))
        self.assertEqual(first['words'], len(first['text'].split()))
        self.assertTrue(all(books.MIN_WORDS <= c['words'] <= books.MAX_WORDS for c in chunks[:-1]))

    def test_text_without_utf8(self):
        path = os.path.join(self.tmp, 'old.txt')
        with open(path, 'wb') as f:
            f.write(('Caf\xe9 practice. ' * 30).encode('cp1252'))
        blocks, _ = books.read_text(path)
        self.assertIn('Café practice.', blocks[0]['text'])

    def test_epub(self):
        path = epub(os.path.join(self.tmp, 'b.epub'), [('Blocking', [' '.join(LINES)]), ('Footwork', [BOOK[1800:2600]])])
        blocks, meta = books.read_epub(path)
        self.assertEqual((meta['title'], meta['author'], meta['language']), ('A Made-up EPUB', 'Test Writer', 'en'))
        chunks = books.chunk(blocks, 'bk-1111111111')
        self.assertEqual([c['path'][0] for c in chunks], ['Blocking', 'Footwork'])
        self.assertIn('close the angle', chunks[0]['text'].replace('close\n', 'close '))
        self.assertEqual(chunks[0]['loc'], 'c0.xhtml')

    def test_epub_with_drm_or_entities_is_refused(self):
        locked = epub(os.path.join(self.tmp, 'locked.epub'), [('One', [' '.join(LINES)])],
                      extra={'META-INF/encryption.xml': '<encryption/>'})
        with self.assertRaisesRegex(ValueError, 'locked'):
            books.read_epub(locked)
        with self.assertRaisesRegex(ValueError, 'entities'):
            books._xml(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>')
        not_zip = write(os.path.join(self.tmp, 'not.epub'), 'plain text')
        with self.assertRaisesRegex(ValueError, 'not a zip'):
            books.read_epub(not_zip)

    @unittest.skipUnless(books.pdf_ok(), 'pypdf is not installed')
    def test_pdf(self):
        path = pdf(os.path.join(self.tmp, 'b.pdf'), [('Blocking', LINES), ('More blocking', LINES[::-1])])
        blocks, meta = books.read_pdf(path)
        self.assertEqual(meta['pages'], 2)
        text = ' '.join(b['text'] for b in blocks if b['kind'] == 'para')
        self.assertIn('Against a fast topspin attack hold the bat', text)
        chunks = books.chunk(blocks, 'bk-2222222222')
        self.assertTrue(chunks)
        self.assertTrue(all(c.get('page') for c in chunks))

    def test_pdf_without_text_says_so(self):
        if not books.pdf_ok():
            with self.assertRaisesRegex(ValueError, 'pypdf'):
                books.read_pdf(pdf(os.path.join(self.tmp, 'b.pdf'), [('x', ['y'])]))
            return
        blank = pdf(os.path.join(self.tmp, 'blank.pdf'), [])
        with self.assertRaisesRegex(ValueError, 'no text could be read'):
            books.read_pdf(blank)

    def test_page_dump(self):
        pages = [f'--- PÁGINA {n} ---\n\nCapítulo {n}\n\n' + ' '.join(['El bloqueo contra un ataque rápido de topspin'] * 12)
                 for n in (1, 2, 3)]
        path = write(os.path.join(self.tmp, 'libro.md'), '\n\n'.join(pages))
        blocks, _ = books.read_text(path)
        self.assertTrue(any(b.get('page') for b in blocks))


class Shelf(Base):
    def test_add_list_edit_remove(self):
        self.assertEqual(books.listing(self.root), [])
        info = books.add(self.root, self.book())
        self.assertRegex(info['id'], r'^bk-[0-9a-f]{10}$')
        self.assertEqual((info['title'], info['author'], info['language'], info['format'], info['passages']),
                         ('Practical Table Tennis', 'Test Coach', 'en', 'markdown', 8))
        d = os.path.join(self.root, 'books', info['id'])
        self.assertEqual(sorted(os.listdir(d)), ['book.json', 'passages.jsonl', 'source.md'])
        self.assertEqual([b['id'] for b in books.listing(self.root)], [info['id']])
        with self.assertRaisesRegex(ValueError, 'added already'):
            books.add(self.root, self.book(name='copy.md'))
        got = books.edit(self.root, info['id'], title='My Table Tennis', author='', lang='es-ES')
        self.assertEqual((got['title'], got['author'], got['language']), ('My Table Tennis', None, 'es'))
        with self.assertRaisesRegex(ValueError, 'code'):
            books.edit(self.root, info['id'], lang='Spanish!')
        for bad in ('bk-zzz', '../x', None, 'bk-0123456789'):
            with self.assertRaisesRegex(ValueError, 'no such book'):
                books.remove(self.root, bad)
        books.remove(self.root, info['id'])
        self.assertEqual(books.listing(self.root), [])
        self.assertEqual(os.listdir(os.path.join(self.root, 'books')), [])

    def test_files_it_cannot_take(self):
        for name, text, why in (('a.docx', 'x', 'EPUB, PDF, Markdown'), ('empty.md', '', 'empty'),
                                ('headings.md', '# Title\n\n## One\n\n## Two\n', 'no text could be read')):
            with self.assertRaisesRegex(ValueError, why):
                books.add(self.root, write(os.path.join(self.tmp, name), text))
        self.assertEqual(books.listing(self.root), [])
        self.assertFalse([n for n in os.listdir(books.folder(self.root)) if n.startswith('.part')]
                         if os.path.isdir(books.folder(self.root)) else [])

    def test_name_and_title_given(self):
        tmp = self.book(name='upload.md', text=BOOK.replace('# Practical Table Tennis\n', ''))
        info = books.add(self.root, tmp, name='The_Loop_Book.md')
        self.assertEqual((info['title'], info['file']), ('The Loop Book', 'The_Loop_Book.md'))
        info2 = books.add(self.root, self.book(name='b.md', text=BOOK + '\nOne more line.'), title='Given', author='Someone')
        self.assertEqual((info2['title'], info2['author']), ('Given', 'Someone'))

    def test_mode_and_signature(self):
        self.assertEqual(books.mode(self.root), 'passages')
        before = books.signature(self.root)
        info = books.add(self.root, self.book())
        self.assertNotEqual(books.signature(self.root), before)
        ws = workspace.init(self.root)
        ws.set(books_mode='own')
        self.assertEqual(books.mode(self.root), 'own')
        self.assertEqual(books.signature(self.root)[0], 'own')
        ws.set(books_mode='something else')
        self.assertEqual(books.mode(self.root), 'passages')
        books.remove(self.root, info['id'])

    def test_search(self):
        books.add(self.root, self.book())
        got = books.search(self.root, 'blocking a fast topspin attack', 3)
        self.assertEqual(got[0]['path'][-1], 'Blocking a fast topspin attack')
        self.assertEqual(books.ref(got[0]), 'Test Coach, Practical Table Tennis, Chapter 3. Blocking > Blocking a fast topspin '
                         'attack, ' + got[0]['loc'])
        self.assertTrue(all(p['score'] > 0 for p in got))
        self.assertEqual(books.search(self.root, 'zzzz qqqq'), [])

    def test_spanish_book_is_found_from_english(self):
        es = ('## Capítulo 1. El bloqueo\n\n' + ' '.join(['El bloqueo contra el ataque rápido: la raqueta cerrada delante '
                                                          'del cuerpo, sin golpear, y la pelota sale corta.'] * 6) + '\n')
        info = books.add(self.root, write(os.path.join(self.tmp, 'es.md'), es))
        self.assertEqual(info['language'], 'es')
        got = books.search(self.root, 'blocking a fast attack')
        self.assertTrue(got)
        self.assertEqual(got[0]['lang'], 'es')


class Briefs(Base):
    @classmethod
    def setUpClass(cls):
        cls.data = tempfile.TemporaryDirectory()
        cls.ws = workspace.init(os.path.join(cls.data.name, 'ws'))
        sample.write_logs(cls.ws.logs)
        old_six_builds(cls)         # the coach still measures the plan's old six items (coachkit.py)
        with contextlib.redirect_stdout(io.StringIO()):
            cli.do_build(cls.ws)
        cls.pack = coach.make(cls.ws.build, 'standard')['pack']

    @classmethod
    def tearDownClass(cls):
        cls.data.cleanup()

    def test_no_books(self):
        got = books.section(self.root, self.pack)
        self.assertEqual((got['text'], got['mode'], got['books'], got['sources'], got['passages']),
                         (books.NONE, 'passages', 0, [], []))
        brief = coach.make(self.ws.build, 'standard', self.root)
        self.assertIn('## Books\n\n' + books.NONE, brief['text'])

    def test_passages_in_the_brief(self):
        books.add(self.root, self.book())
        got = books.section(self.root, self.pack)
        self.assertEqual((got['mode'], got['books']), ('passages', 1))
        self.assertTrue(got['sources'])
        self.assertEqual(got['sources'], [f'B{i}' for i in range(1, len(got['sources']) + 1)])
        self.assertEqual([p['id'] for p in got['passages']], got['sources'])
        for p in got['passages']:
            self.assertEqual(sorted(p), ['book', 'id', 'ref', 'title'])     # where it is from, never its text
            self.assertTrue(p['ref'].startswith('Test Coach, Practical Table Tennis, '))
        self.assertIn('Passages for each measure: P1: B1', got['text'])
        self.assertNotIn('Index', got['text'])          # an index answers every question and says nothing
        for pid in got['sources']:
            self.assertIn(f'[{pid}] Test Coach, Practical Table Tennis', got['text'])
        per = {k: books.PER[k] for k in ('short', 'detailed')}
        short = books.section(self.root, self.pack, 'short')
        self.assertLessEqual(len(short['sources']), per['short'] * len(books.measures(self.pack)))

    def test_own_mode(self):
        books.add(self.root, self.book())
        workspace.init(self.root).set(books_mode='own')
        got = books.section(self.root, self.pack)
        self.assertEqual((got['text'], got['mode'], got['books'], got['sources'], got['passages']),
                         (books.OWN, 'own', 1, None, []))

    def test_kept_brief_and_plan_cite_the_passages(self):
        books.add(self.root, self.book())
        got = coach.latest(self.root, self.ws.build, keep=True)
        self.assertEqual(got['books']['mode'], 'passages')
        kept = coach.kept(self.root)
        self.assertEqual(kept['books'], 'passages')
        self.assertTrue(kept['sources'])
        given = kept['sources'][0]
        rx = valid_plan(kept['pack'], kept['brief'])
        rx['focus'][0]['technique'][0]['sources'] = [given]
        result = plans.check(json.dumps(rx), kept)
        self.assertTrue(result['ok'], result['errors'])
        rec = plans.keep(self.root, result['plan'], kept, result)
        self.assertEqual(rec['books'], 'passages')
        self.assertEqual(list(rec['sources']), [given])
        line = plans.sources(rec, rec['plan']['focus'][0])
        self.assertEqual(line, [f"{given}: {rec['sources'][given]}"])
        self.assertIn('From your books', plans.markdown(rec))
        rows = plans.page_rows(rec, [])
        self.assertEqual(rows[0]['books'], line)
        # an id the brief did not give is refused
        rx['focus'][0]['technique'][0]['sources'] = ['B999']
        bad = plans.check(json.dumps(rx), kept)
        self.assertFalse(bad['ok'])
        self.assertTrue(any('B999' in e for e in bad['errors']), bad['errors'])

    def test_own_mode_takes_the_ais_own_citations(self):
        books.add(self.root, self.book())
        workspace.init(self.root).set(books_mode='own')
        coach.latest(self.root, self.ws.build, keep=True)
        kept = coach.kept(self.root)
        self.assertEqual((kept['books'], kept['sources']), ('own', None))
        rx = valid_plan(kept['pack'], kept['brief'])
        rx['focus'][0]['technique'][0]['sources'] = ['Practical Table Tennis, ch. 3, p. 41']
        result = plans.check(json.dumps(rx), kept)
        self.assertTrue(result['ok'], result['errors'])
        rec = plans.keep(self.root, result['plan'], kept, result)
        self.assertEqual(plans.sources(rec, rec['plan']['focus'][0]), ['Practical Table Tennis, ch. 3, p. 41'])

    def test_a_brief_kept_before_books_reads_as_before(self):
        rx = valid_plan(self.pack, 'brief-x')
        rec = {'plan': rx, 'sources': {}}
        self.assertEqual(plans.sources(rec, rx['focus'][0]), [])

    def test_the_brief_changes_with_the_books(self):
        before = coach.latest(self.root, self.ws.build)['text']
        info = books.add(self.root, self.book())
        with_book = coach.latest(self.root, self.ws.build)['text']
        self.assertNotEqual(before, with_book)
        books.remove(self.root, info['id'])
        self.assertEqual(coach.latest(self.root, self.ws.build)['text'], before)


class StaysHere(Base):
    def test_never_in_a_backup(self):
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(['demo', self.root])
        ws = workspace.find(self.root)
        books.add(ws.root, self.book())
        ws.set(books_mode='own')
        path, _ = backup.make(ws, os.path.join(self.tmp, 'b.zip'))
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            settings = json.loads(z.read(workspace.CONFIG))
        self.assertFalse([n for n in names if 'books' in n or n.endswith(('.md', '.epub', '.pdf'))])
        self.assertEqual(settings.get('books_mode'), 'own')

    def test_git_ignores_them(self):
        with open(os.path.join(ROOT, '.gitignore'), encoding='utf-8') as f:
            lines = f.read().splitlines()
        for pat in ('books/', '*.epub', '*.pdf'):
            self.assertIn(pat, lines)

    def test_diagnose_counts_only(self):
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(['demo', self.root])
        ws = workspace.find(self.root)
        books.add(ws.root, self.book())
        ws.set(books_mode='own')
        text = diagnose.make(ws, read=False)
        self.assertIn('Coaching books: 1 (1 markdown); PDF reading', text)
        self.assertIn('  books_mode: own', text)
        for private in ('Practical Table Tennis', 'Test Coach', 'topspin', 'bk-'):
            self.assertNotIn(private, text)

    def test_leak_check_finds_book_text(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('prepush_check', os.path.join(ROOT, 'tools', 'prepush', 'check.py'))
        check = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(check)
        books.add(self.root, self.book())
        from unittest import mock
        with mock.patch.object(check, 'homes', lambda: [self.root]):
            runs = check.book_runs()
        self.assertEqual(len(runs), 8)      # one run from the middle of each passage
        quoted = 'As the book says: ' + ' '.join(re.findall(r'\S+', BOOK.split('### Blocking a fast topspin attack')[1])[30:60])
        self.assertEqual(check.look(quoted.encode(), 'docs/notes.md', [], runs), ['text from one of your coaching books'])
        self.assertEqual(check.look(b'Blocking is good.', 'docs/notes.md', [], runs), [])
        self.assertEqual(check.look(b'{}', 'books/bk-0123456789/book.json', [], runs),
                         ['a coaching book or the passages cut from it'])


class CommandLine(Base):
    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(['--dir', self.root] + list(args))
        return code, out.getvalue()

    def test_books_commands(self):
        workspace.init(self.root)
        code, out = self.run_cli('books')
        self.assertEqual(code, 0)
        self.assertIn('No books yet', out)
        code, out = self.run_cli('books', 'add', self.book(), '--author', 'Someone Else')
        self.assertEqual(code, 0)
        bid = books.listing(self.root)[0]['id']
        self.assertIn(f'Added as {bid}', out)
        code, out = self.run_cli('books', 'list')
        self.assertIn(f'{bid}  Practical Table Tennis, Someone Else  (markdown, en, 8 passages', out)
        code, out = self.run_cli('books', 'search', 'getting to the ball in time', '-n', '1')
        self.assertEqual(code, 0)
        self.assertIn('Getting to the ball in time', out)
        code, out = self.run_cli('books', 'mode', 'own')
        self.assertEqual(books.mode(self.root), 'own')
        code, out = self.run_cli('books', 'edit', bid, '--title', 'Renamed')
        self.assertIn(f'{bid}: Renamed, Someone Else (en)', out)
        code, out = self.run_cli('books', 'remove', bid)
        self.assertEqual((code, books.listing(self.root)), (0, []))


if __name__ == '__main__':
    unittest.main()
