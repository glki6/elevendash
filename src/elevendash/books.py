"""Your own coaching books: searched on this computer, and passages from them put in the coaching brief.

Add a book once (Coaching with your own AI > Your coaching books in the app, or `elevendash books add FILE`): EPUB,
Markdown, plain text, or PDF when pypdf is installed (the Windows app has it). It is copied into the workspace's books
folder and cut into passages that keep where they came from: chapter > section, and the printed page (PDF) or the place in the file
(Markdown). books/<id>/ holds the copy (source.<ext>), book.json and passages.jsonl. The dashboard sends none of it
anywhere, and backups, exports and the repository leave the books folder out: the books stay on this computer.

For a brief, passages() searches the books for each measure worth practising (PLAN_ON or the two worth most: the
measures the AI chooses from) with questions about the ball situation its investigation measured (queries), and
chooses a few across all the books (choose): the passages that answer those questions best, a book's second and third
a little less, near-copies of a passage already taken left out, and a drill while the measure has none yet. Copying a
brief that holds passages hands them to the player's own AI, which cites them by id; the dashboard checks that every id
it cites was given (checks.py).

The search is keyword search (BM25) with a light stemmer, no model; a small glossary lets an English question reach a
Spanish book. A passage's headings count with its text, so a section named for a stroke is found for that stroke.

Or the player's AI already has the books (a chat project, NotebookLM and the like): mode 'own'. Then the brief holds no
passages and asks the AI to name the book and page it uses; such citations cannot be checked.
"""
import datetime
import hashlib
import json
import math
import os
import posixpath
import re
import shutil
import statistics
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from html.parser import HTMLParser

from . import facts, workspace

FOLDER = 'books'                # in the workspace
SOURCE = 'source'               # the copy of the book: books/<id>/source.<ext>
FORMATS = {'.epub': 'epub', '.pdf': 'pdf', '.md': 'markdown', '.markdown': 'markdown', '.txt': 'text'}
MAX_BYTES = 200 << 20           # the largest book taken
MAX_MEMBER = 64 << 20           # the largest file read out of an EPUB
INDEX = 1                       # how books are cut into passages (book.json keeps the version that cut it)
MODES = ('passages', 'own')     # passages: the brief carries passages; own: the player's AI already has the books
MODE = 'passages'
SETTING = 'books_mode'          # in elevendash.json
BOOK_ID = re.compile(r'bk-[0-9a-f]{10}\Z')
PER = {'short': 2, 'standard': 4, 'detailed': 6}            # passages for each measure, by brief length
WORDS = {'short': 200, 'standard': 320, 'detailed': 320}    # a passage is cut after this many words
LANG_NAME = {'es': 'Spanish', 'de': 'German', 'fr': 'French', 'it': 'Italian', 'pt': 'Portuguese', 'zh': 'Chinese',
             'ja': 'Japanese', 'ko': 'Korean', 'nl': 'Dutch', 'sv': 'Swedish', 'pl': 'Polish', 'ru': 'Russian'}


def pdf_ok():
    """Whether PDF books can be read here (pypdf installed)."""
    try:
        import pypdf  # noqa: F401
        return True
    except ImportError:
        return False


# ---------------------------------------------------------------- cutting a book into passages ----------------------
TARGET_WORDS = 220      # aim for passages about this long
MAX_WORDS = 360         # split a section past this
MIN_WORDS = 60          # a passage shorter than this merges into the next one (same chapter)
BULLETS = '■♦√•●▪◆►-–—*·o '
ROMAN = re.compile(r'^(?=[ivxlcdm]+$)m{0,3}(cm|cd|d?c{0,3})(xc|xl|l?x{0,3})(ix|iv|v?i{0,3})$', re.I)
DRILL = re.compile(r'(?i)\b(drill|exercise|ejercicio|ficha|multiball|multibola|entrenamiento)\b')


def words(s):
    return len(s.split())


def clean(s):
    s = s.replace('­', '').replace('ﬁ', 'fi').replace('ﬂ', 'fl')
    return re.sub(r'\s+', ' ', s).strip()


# ---- PDF (pypdf) ---------------------------------------------------------------------------------------------------
def _mul(m, n):
    """The PDF matrix m x n ([a, b, c, d, e, f])."""
    return [m[0] * n[0] + m[1] * n[2], m[0] * n[1] + m[1] * n[3], m[2] * n[0] + m[3] * n[2], m[2] * n[1] + m[3] * n[3],
            m[4] * n[0] + m[5] * n[2] + n[4], m[4] * n[1] + m[5] * n[3] + n[5]]


BOLD_FONT = re.compile(r'(?i)bold|black|heavy|semibold|demi')


def _pdf_lines(page):
    """A page's text as lines, top to bottom: {'text', 'size', 'bold', 'top', 'bottom', 'y'} with top and bottom as
    shares of the page's height from its top, y in points from its foot."""
    box = page.mediabox
    h = float(box.height) or 792.0
    foot = float(box.bottom)
    segs = []

    def visit(text, cm, tm, font, size):
        if not text or not text.strip():
            return
        try:
            m = _mul(tm, cm)
            s = abs(float(size or 0)) * (math.hypot(m[2], m[3]) or 1.0)
            name = str(font.get('/BaseFont', '')) if hasattr(font, 'get') else ''
        except (TypeError, ValueError, IndexError):
            return
        segs.append((m[5], m[4], round(s * 2) / 2, text.replace('\n', ' '), bool(BOLD_FONT.search(name))))
    page.extract_text(visitor_text=visit)
    segs.sort(key=lambda g: (-g[0], g[1]))
    lines = []
    for y, x, s, text, bold in segs:
        last = lines[-1] if lines else None
        if last and abs(last['y'] - y) <= 0.35 * max(s, last['_size'], 1):
            sep = '' if last['_raw'].endswith(' ') or text.startswith(' ') else ' '
            last['_raw'] += sep + text
            last['_chars'].append((len(text.strip()), s, bold))
            last['_size'] = max(last['_size'], s)
        else:
            lines.append({'y': y, '_raw': text, '_chars': [(len(text.strip()), s, bold)], '_size': s})
    out = []
    for ln in lines:
        text = clean(ln['_raw'])
        if not text:
            continue
        chars = ln['_chars']
        n = sum(c for c, _, _ in chars) or 1
        size = max(s for c, s, _ in chars if c) if any(c for c, _, _ in chars) else chars[0][1]
        top = 1 - (ln['y'] - foot + size) / h
        out.append({'text': text, 'size': size, 'bold': sum(c for c, _, b in chars if b) / n > 0.6,
                    'top': max(0.0, top), 'bottom': max(0.0, 1 - (ln['y'] - foot) / h), 'y': ln['y']})
    return out


def _pdf_meta(reader):
    try:
        md = reader.metadata
        title, author = (md.title, md.author) if md else (None, None)
    except Exception:
        title = author = None
    title = clean(str(title)) if title else ''
    if not title or re.search(r'(?i)\.(docx?|pdf|indd|qxd|rtf)$|^untitled|^microsoft', title) or len(title) > 160:
        title = ''
    author = clean(str(author)) if author else ''
    return title or None, (author if 0 < len(author) <= 120 else None)


def read_pdf(path, say=None):
    """Blocks from a PDF with a text layer: headings from font size, printed page numbers from the PDF's page labels
    or the running header or footer, figure captions marked, running headers and lone figure-panel letters dropped."""
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ValueError('a PDF book needs the pypdf package (pip install pypdf; the Windows app has it). '
                         'Or add the book as EPUB or text.') from None
    try:
        reader = PdfReader(path)
        if reader.is_encrypted and not reader.decrypt(''):
            raise ValueError('that PDF is locked with a password')
        pages = reader.pages
        count = len(pages)
    except ValueError:
        raise
    except Exception as e:
        raise ValueError(f'that PDF could not be read ({type(e).__name__})') from None
    lines_by_page, sizes, bad = [], Counter(), 0
    for pi in range(count):
        try:
            out = _pdf_lines(pages[pi])
        except Exception:
            out, bad = [], bad + 1
        for ln in out:
            sizes[ln['size']] += len(ln['text'])
        lines_by_page.append(out)
        if say and (pi + 1) % 50 == 0:
            say(f'  read {pi + 1} of {count} pages')
    if not sizes:
        raise ValueError('no text could be read from that PDF: a scanned book holds pictures of its pages, not text '
                         '(it needs text recognition, OCR, first)')
    body = max(sizes, key=sizes.get)
    edge = Counter()        # repeated short lines near the top or the foot are running heads
    for out in lines_by_page:
        for ln in out:
            if (ln['top'] < 0.09 or ln['bottom'] > 0.93) and len(ln['text']) < 60:
                edge[ln['text']] += 1
    running = {t for t, n in edge.items() if n >= 4}
    pages_of = defaultdict(set)     # heading sizes: large bold sizes used on several pages (a cover title is not a level)
    for pi, out in enumerate(lines_by_page):
        for ln in out:
            if ln['size'] >= body + 2.5 and ln['bold']:
                pages_of[ln['size']].add(pi)
    head_sizes = sorted((s for s, ps in pages_of.items() if len(ps) >= 3), reverse=True)

    def folio(ln):
        """A printed page number: small type at the very top or foot of the page."""
        t = ln['text']
        return ((ln['top'] < 0.09 or ln['bottom'] > 0.93) and ln['size'] <= body + 1 and len(t) <= 5
                and (t.isdigit() or bool(ROMAN.match(t))))
    try:
        labelled = '/PageLabels' in reader.trailer['/Root']
        labels = list(reader.page_labels) if labelled else []
    except Exception:
        labels = []
    if len(labels) != count:
        labels = []
        for out in lines_by_page:
            found = [ln['text'] for ln in out if folio(ln)]
            labels.append(found[-1] if found else None)
        for pi in range(len(labels)):       # a page without a folio (a chapter opener): one after the page before it
            if labels[pi] is None and pi and labels[pi - 1] and labels[pi - 1].isdigit():
                labels[pi] = str(int(labels[pi - 1]) + 1)
        for pi in range(len(labels) - 2, -1, -1):       # ...or one before the page after it
            if labels[pi] is None and labels[pi + 1] and labels[pi + 1].isdigit() and int(labels[pi + 1]) > 1:
                labels[pi] = str(int(labels[pi + 1]) - 1)
    blocks = []
    for pi, out in enumerate(lines_by_page):
        page = labels[pi] or f'pdf{pi + 1}'
        para, prev = [], None

        def flush():
            if para:
                blocks.append({'kind': 'para', 'text': clean(' '.join(para)), 'page': page, 'pdf_page': pi + 1})
                para.clear()
        for ln in out:
            t = ln['text']
            if (t in running and ln['size'] <= body + 1) or folio(ln):
                continue
            if len(t) <= 2 and not t.isdigit():     # panel letters under photos: a, b, c
                continue
            is_head = (ln['size'] in head_sizes or ln['size'] >= body + 2.5 and ln['bold']) and len(t) < 90
            if ln['size'] >= body + 2.5 and ln['size'] not in head_sizes and not ln['bold']:
                is_head = False         # a one-off big line (the cover): body text, not a level
            if re.match(r'(?i)^(figure|fig\.|figura|table|tabla)\s*\d', t):
                flush()
                blocks.append({'kind': 'caption', 'text': t, 'page': page, 'pdf_page': pi + 1})
                prev = None
                continue
            if is_head:
                flush()
                level = 1 + head_sizes.index(ln['size']) if ln['size'] in head_sizes else 3
                last = blocks[-1] if blocks else None
                if last and last['kind'] == 'heading' and last['pdf_page'] == pi + 1 and last['size'] == ln['size']:
                    last['text'] = clean(last['text'] + ' ' + t)     # a heading set on two lines
                else:
                    blocks.append({'kind': 'heading', 'level': level, 'text': t, 'size': ln['size'], 'page': page,
                                   'pdf_page': pi + 1})
                prev = None
                continue
            if prev is not None and (prev['y'] - ln['y'] > 1.9 * max(ln['size'], prev['size'], 1)
                                     or ln['size'] != prev['size'] and abs(ln['size'] - prev['size']) >= 1.5):
                flush()         # a gap wider than a line, or another size of type: a new paragraph
            prev = ln
            if para and para[-1].endswith('-') and not para[-1].endswith(' -'):
                para[-1] = para[-1][:-1] + t       # a word broken at the line end
            else:
                para.append(t)
        flush()
    merged = []     # "STEP" + "4" + "Executing Spin Strokes" set as separate big lines: one heading
    for b in blocks:
        if merged and merged[-1]['kind'] == 'heading' and b['kind'] == 'heading' and (
                merged[-1]['text'].upper() in ('STEP', 'PASO', 'CHAPTER', 'CAPÍTULO') or merged[-1]['text'].isdigit()
                or re.fullmatch(r'(?i)(step|chapter)\s*\d+', merged[-1]['text'])):
            merged[-1] = dict(b, text=clean(merged[-1]['text'] + ' ' + b['text']), level=min(b['level'], merged[-1]['level']))
            continue
        merged.append(b)
    for b in merged:
        b.pop('size', None)
    title, author = _pdf_meta(reader)
    return merged, {'pages': count, 'unreadable_pages': bad, 'title': title, 'author': author}


# ---- EPUB ----------------------------------------------------------------------------------------------------------
BLOCK_TAGS = {'p', 'div', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'li', 'blockquote', 'pre', 'dt', 'dd', 'caption',
              'figcaption', 'tr', 'section', 'article', 'header', 'footer', 'aside', 'table', 'ul', 'ol', 'body'}
CELL_TAGS = {'td', 'th'}
BOLD_TAGS = {'b', 'strong'}


def parse_css(text):
    """class -> {'size': em or None, 'bold': bool, 'caps': bool} from a stylesheet (only what headings need)."""
    out = {}
    text = re.sub(r'/\*.*?\*/', '', text, flags=re.S)
    for sel, body in re.findall(r'([^{}]+)\{([^}]*)\}', text):
        props = dict((k.strip().lower(), v.strip().lower()) for k, v in
                     (p.split(':', 1) for p in body.split(';') if ':' in p))
        size = None
        fs = props.get('font-size', '')
        m = re.match(r'([\d.]+)\s*(em|rem|%|pt|px)?', fs)
        if m:
            try:
                v, u = float(m.group(1)), m.group(2) or 'em'
            except ValueError:
                v, u = None, None
            if v is not None:
                size = v / 100 if u == '%' else v / 12 if u == 'pt' else v / 16 if u == 'px' else v
        elif fs in ('large', 'x-large', 'xx-large', 'larger'):
            size = {'large': 1.2, 'x-large': 1.5, 'xx-large': 2.0, 'larger': 1.2}[fs]
        fw = props.get('font-weight', '')
        bold = fw in ('bold', 'bolder') or (fw.isdigit() and int(fw) >= 600)
        caps = props.get('text-transform') == 'uppercase'
        for s in sel.split(','):
            for cls in re.findall(r'\.([\w-]+)', s):
                d = out.setdefault(cls, {'size': None, 'bold': False, 'caps': False})
                if size is not None:
                    d['size'] = size
                d['bold'] = d['bold'] or bold
                d['caps'] = d['caps'] or caps
    return out


class _Blocks(HTMLParser):
    """Blocks of one XHTML file: text, how much of it is bold, its largest font size, whether it is a table row, and
    the ids seen (for table of contents anchors)."""

    def __init__(self, css):
        super().__init__(convert_charrefs=True)
        self.css = css
        self.stack = []           # (tag, size, bold)
        self.blocks = []
        self.cur = []             # (text, bold, size)
        self.cells = None
        self.tag = 'p'
        self.ids = []
        self.figures = 0

    def style(self, tag, attrs):
        size, bold = None, tag in BOLD_TAGS or tag in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'th')
        for c in (attrs.get('class') or '').split():
            st = self.css.get(c)
            if st:
                size = st['size'] if st['size'] is not None else size
                bold = bold or st['bold']
        m = re.search(r'font-size:\s*([\d.]+)(em|%)', attrs.get('style') or '')
        if m:
            try:
                size = float(m.group(1)) / (100 if m.group(2) == '%' else 1)
            except ValueError:
                pass
        if re.search(r'font-weight:\s*(bold|[6-9]00)', attrs.get('style') or ''):
            bold = True
        return size, bold

    def flush(self, tag=None):
        text = clean(''.join(t for t, _, _ in self.cur))
        if text:
            chars = sum(len(t.strip()) for t, _, _ in self.cur) or 1
            bold = sum(len(t.strip()) for t, b, _ in self.cur if b) / chars
            sizes = [s for t, _, s in self.cur if t.strip() and s]
            if self.cells is not None:
                self.cells.append(text)
            else:
                self.blocks.append({'text': text, 'bold': bold, 'size': max(sizes) if sizes else None,
                                    'tag': tag or self.tag, 'ids': self.ids})
                self.ids = []
        self.cur = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get('id'):
            self.ids.append(attrs['id'])
        if tag in ('img', 'image', 'svg'):
            self.figures += 1
            alt = clean(attrs.get('alt') or '')
            if alt and len(alt) > 3 and not re.fullmatch(r'(?i)(image|img|figure|cover|\S+\.(jpe?g|png|gif))\d*', alt):
                self.flush()
                self.blocks.append({'text': alt, 'bold': 0, 'size': None, 'tag': 'img', 'ids': []})
        if tag == 'br':
            self.cur.append((' ', False, None))
            return
        if tag == 'tr':
            self.flush()
            self.cells = []
        elif tag in CELL_TAGS:
            self.flush()
        elif tag in BLOCK_TAGS:
            self.flush()
            self.tag = tag
        if tag in ('img', 'image', 'br', 'hr', 'meta', 'link', 'input'):
            return
        parent = self.stack[-1] if self.stack else ('', None, False)
        size, bold = self.style(tag, attrs)
        self.stack.append((tag, size if size is not None else parent[1], bold or parent[2]))

    def handle_endtag(self, tag):
        if tag in CELL_TAGS:
            self.flush()
        elif tag == 'tr':
            self.flush()
            cells = self.cells or []
            self.cells = None
            if cells:
                self.blocks.append({'text': ' | '.join(cells), 'bold': 0, 'size': None, 'tag': 'tr', 'ids': self.ids})
                self.ids = []
        elif tag in BLOCK_TAGS:
            self.flush(tag)
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, d):
        if self.stack and self.stack[-1][0] in ('style', 'script', 'title', 'head'):
            return
        top = self.stack[-1] if self.stack else ('', None, False)
        self.cur.append((d, top[2], top[1]))


def _heading_level(b, body_size):
    """None for body text; 1-4 for a heading-like block (the table of contents gives chapters separately)."""
    t = b['text'].strip(BULLETS).strip()
    if not t or b['tag'] in ('tr', 'img'):
        return None
    if b['tag'] in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
        return min(4, int(b['tag'][1]) + 1)
    if len(t) > 90 or words(t) > 14 or re.search(r'[.;,:]$', t) or not re.search(r'[A-Za-zÁÉÍÓÚÑáéíóúñ]{2}', t):
        return None
    letters = [c for c in t if c.isalpha()]
    caps = letters and sum(c.isupper() for c in letters) / len(letters) > 0.85 and len(letters) >= 4
    big = b['size'] is not None and body_size and b['size'] >= body_size * 1.15
    if big and (b['bold'] > 0.6 or b['size'] >= body_size * 1.4):
        return 2 if b['size'] >= body_size * 1.4 else 3
    if b['bold'] > 0.8:
        return 3 if not caps or b['text'][:1] not in BULLETS else 4
    if caps and b['tag'] != 'li' and words(t) <= 10:
        return 4 if b['text'][:1] in BULLETS else 3
    return None


def _zread(z, name):
    info = z.getinfo(name)
    if info.file_size > MAX_MEMBER:
        raise ValueError('that EPUB holds a file too large for a book')
    return z.read(info)


def _xml(data):
    if b'<!ENTITY' in data[:4096]:
        raise ValueError('that EPUB could not be read (its files declare entities)')
    return ET.fromstring(data)


def read_epub(path, say=None):
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise ValueError('that EPUB could not be read (it is not a zip file)') from None
    with z:
        try:
            opf_path = _xml(_zread(z, 'META-INF/container.xml')).find('.//{*}rootfile').get('full-path')
            opf = _xml(_zread(z, opf_path))
            base = posixpath.dirname(opf_path)
            manifest = {i.get('id'): i for i in opf.find('{*}manifest')}
            spine = [manifest[r.get('idref')].get('href') for r in opf.find('{*}spine') if r.get('idref') in manifest]
        except (KeyError, AttributeError, TypeError, ET.ParseError):
            raise ValueError('that EPUB could not be read (its list of contents is missing or damaged)') from None
        if any(i.get('href') and 'encryption.xml' in i.get('href') for i in manifest.values()) or \
                'META-INF/encryption.xml' in z.namelist():
            raise ValueError('that EPUB is locked (DRM): add a copy without it, or the book as text')
        css = {}
        for i in manifest.values():
            if i.get('media-type') == 'text/css':
                try:
                    css.update(parse_css(_zread(z, posixpath.join(base, i.get('href'))).decode('utf-8', 'replace')))
                except KeyError:
                    pass
        toc = []    # the table of contents: (file, anchor, depth, label)
        ncx = next((i for i in manifest.values() if i.get('media-type') == 'application/x-dtbncx+xml'), None)
        if ncx is not None:
            try:
                root = _xml(_zread(z, posixpath.join(base, ncx.get('href'))))
                ncx_dir = posixpath.dirname(ncx.get('href'))

                def walk(node, depth):
                    for p in node.findall('{*}navPoint'):
                        label = clean(p.find('{*}navLabel/{*}text').text or '')
                        f, _, anchor = p.find('{*}content').get('src').partition('#')
                        toc.append((posixpath.normpath(posixpath.join(ncx_dir, f)), anchor, depth, label))
                        walk(p, depth + 1)
                walk(root.find('{*}navMap'), 1)
            except (KeyError, AttributeError, TypeError, ET.ParseError):
                toc = []
        by_file = defaultdict(list)
        for f, anchor, depth, label in toc:
            by_file[f].append((anchor, depth, label))
        parsed = []
        for href in spine:
            try:
                raw = _zread(z, posixpath.join(base, href))
            except KeyError:
                continue
            p = _Blocks(css)
            p.feed(raw.decode('utf-8', 'replace'))
            p.flush()
            parsed.append((posixpath.normpath(href), p.blocks, p.figures))
        md = opf.find('{*}metadata')

        def meta(tag):
            e = md.find('{*}' + tag) if md is not None else None
            return clean(e.text) if e is not None and e.text else None
        info = {'spine': len(spine), 'toc': len(toc), 'title': meta('title'), 'author': meta('creator'),
                'language': meta('language')}
    sizes = [b['size'] for _, bl, _ in parsed for b in bl if b['size'] and words(b['text']) > 20]
    body_size = statistics.median(sizes) if sizes else None
    blocks = []
    for href, bl, figs in parsed:
        entries = list(by_file.get(href, []))
        for anchor, depth, label in [e for e in entries if not e[0]]:   # entries for the file itself start it
            blocks.append({'kind': 'toc', 'level': depth, 'text': label, 'loc': href})
        anchored = {e[0]: e for e in entries if e[0]}
        for b in bl:
            for i in b['ids']:
                if i in anchored:
                    _, depth, label = anchored.pop(i)
                    blocks.append({'kind': 'toc', 'level': depth, 'text': label, 'loc': href})
            credit = re.search(r'(?i)\bphotos? (by|of|courtesy)\b|\bfoto(s|grafía)? (de|por)\b', b['text'])
            lv = None if credit else _heading_level(b, body_size)
            kind = ('heading' if lv else 'table' if b['tag'] == 'tr' else 'caption' if b['tag'] == 'img' or credit
                    else 'para')
            blk = {'kind': kind, 'text': b['text'].strip(BULLETS + ' ') if lv else b['text'], 'loc': href}
            if lv:
                blk['level'] = lv
            blocks.append(blk)
        for anchor, depth, label in anchored.values():    # anchors never seen: at the end of the file
            blocks.append({'kind': 'toc', 'level': depth, 'text': label, 'loc': href})
        if figs:
            blocks.append({'kind': 'figure', 'n': figs, 'loc': href})
    return blocks, info


# ---- Markdown and plain text ---------------------------------------------------------------------------------------
TOC_LINK = re.compile(r'^\s*(\d+[.)]|[-*])\s+\[[^\]]+\]\(#[^)]*\)\s*$')      # "12. [Title](#tip-12)": a contents list
META = re.compile(r'^\s*\*\*(source url|source|url|date|author|total tips|pages scraped|published|tags?)\s*:\*\*\s*(.*?)\s*$', re.I)


def read_text(path, say=None):
    """Markdown or plain text: '#' headings (a single '#' at the top is the document's title, so '##' are its
    chapters), blank-line paragraphs. Lines that are a linked table of contents, horizontal rules and metadata lines
    (**Source URL:**, **Date:**, **Author:**) are not text; a source URL becomes the reference of what follows it, in
    place of the line number."""
    with open(path, 'rb') as f:
        raw = f.read()
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = raw.decode('cp1252', 'replace')
    if _page_dump(text):
        return read_page_dump(text)
    lines = text.splitlines()
    tops = [ln for ln in lines if re.match(r'^#\s+\S', ln)]
    shift = 1 if len(tops) == 1 and any(re.match(r'^##\s+\S', ln) for ln in lines) else 0
    blocks, para, url, meta = [], [], None, {}
    if shift:
        meta['title'] = clean(tops[0][1:])

    def flush(n):
        if para:
            blocks.append({'kind': 'para', 'text': clean(' '.join(para)), 'loc': url or f'line {n}'})
            para.clear()
    for n, line in enumerate(lines, 1):
        m = re.match(r'^(#{1,6})\s+(.*)', line)
        md = META.match(line)
        if md:
            flush(n)
            if md.group(1).lower() in ('source url', 'url') and md.group(2).startswith('http'):
                url = md.group(2)
            elif md.group(1).lower() == 'author' and md.group(2) and not blocks:
                meta['author'] = clean(md.group(2))[:120]
            continue
        if TOC_LINK.match(line) or re.fullmatch(r'\s*([-*_]\s*){3,}', line) or line.lstrip().startswith('>'):
            flush(n)
            continue
        if m or not line.strip():
            flush(n)
            if m:
                lv = len(m.group(1)) - shift
                if lv < 1:
                    continue        # the document's title
                url = None          # a new section: its own source line follows, if it has one
                blocks.append({'kind': 'heading', 'level': min(lv, 4), 'text': clean(m.group(2)), 'loc': f'line {n}'})
        else:
            para.append(line)
    flush(len(lines))
    return blocks, meta


# ---- a PDF turned into Markdown page by page -----------------------------------------------------------------------
PAGE_MARK = re.compile(r'^--- P[ÁA]GINA (\d+) ---\s*$', re.I)
SEG = re.compile(r'\S+(?: {1,4}\S+)*')          # a run of text; five or more spaces separate two runs
LEADER = re.compile(r'(○\s*){3,}|(\.\s?){6,}|(…\s*){3,}|PáginaPágina|PageP?age')
BULLET = re.compile(r'^([•·○▪■►◆●√♦–—*-]|\d{1,2}[.)])\s+')
FOLIO = re.compile(r'(?i)^(?:.*?\s)?(?:p[aá]gina|page|p\.)?\s*(\d{1,4})$')
CHAPTER = re.compile(r'(?i)^(secci[oó]n|section|chapter|cap[ií]tulo|step|paso|part|parte)\s+\d+\b')
MINUTES = re.compile(r'(?i)^\(\s*\d+\s*(min|minutos?|minutes?)\.?\s*\)$')


def _segments(line):
    return [(m.start(), m.group(0)) for m in SEG.finditer(line)]


def _page_split(lines):
    """For a page whose PDF columns came out side by side: the column where the right one starts (None for a page
    of one column). Two columns when several lines hold two runs of real text (three words or more each)."""
    both, text = [], 0
    for ln in lines:
        segs = _segments(ln)
        if sum(len(t.split()) for _, t in segs) >= 4:
            text += 1
        long_ = [s for s in segs if len(s[1].split()) >= 3]
        if len(long_) >= 2:
            both.append(long_[1][0])
    if len(both) >= 4 and len(both) >= 0.15 * max(1, text):
        return max(25, min(both) - 3)
    return None


def _dump_lines(lines, split):
    """(indent, text, kind) for one page. Two columns: the left one, then the right one. One column: a line that
    holds one run of prose and short runs beside it (figure labels next to the text) keeps the prose and gives the
    labels back separately; a line of short runs only is a table row."""
    out, labels = [], []
    if split:
        left, right = [], []
        for ln in lines:
            segs = _segments(ln)
            if not segs:
                left.append((0, '', 'blank'))
                right.append((0, '', 'blank'))
                continue
            l_ = [t for s, t in segs if s < split]
            r_ = [t for s, t in segs if s >= split]
            if l_:
                left.append((segs[0][0], ' '.join(l_), 'text'))
            if r_:
                right.append((next(s for s, t in segs if s >= split), ' '.join(r_), 'text'))
        return left + [(0, '', 'blank')] + right, labels
    for ln in lines:
        segs = _segments(ln)
        if not segs:
            out.append((0, '', 'blank'))
        elif len(segs) == 1:
            out.append((segs[0][0], segs[0][1], 'text'))
        else:
            if len(segs) == 2 and MINUTES.match(segs[1][1]):
                out.append((segs[0][0], segs[0][1] + ' ' + segs[1][1], 'text'))
                continue
            long_ = [s for s in segs if len(s[1].split()) >= 5]
            if len(long_) == 1:     # labels to the left of the text are a figure's; to the right they belong to it
                k = segs.index(long_[0])
                out.append((long_[0][0], ' — '.join([long_[0][1]] + [t for _, t in segs[k + 1:]]), 'text'))
                labels += [t for _, t in segs[:k]]
            elif not long_:
                out.append((segs[0][0], ' | '.join(t for _, t in segs), 'row'))
            else:
                out.append((segs[0][0], ' '.join(t for _, t in segs), 'text'))
    return out, labels


def _is_heading(text, indent, prev, nxt):
    t = text.strip()
    if BULLET.match(t) or len(t) > 90 or len(t.split()) > 10 or indent >= 30:
        return False
    if not re.match(r'[A-ZÁÉÍÓÚÑ0-9¿¡]', t) or not re.search(r'[A-Za-zÁÉÍÓÚÑáéíóúñ]{3}', t):
        return False
    if re.search(r'[.,;!?]$', t) or (t.endswith(':') and len(t.split()) > 4):
        return False
    if prev is not None and not re.search(r'[.!?:)»”"]$', prev):
        return False        # the line before runs on into this one
    if nxt is not None and re.match(r'[a-záéíóúñ(]', nxt):
        return False        # this line runs on into the next one
    return True


def _page_dump(text):
    """Whether a Markdown or text file is a PDF turned into text page by page ('--- PÁGINA n ---' before each)."""
    return sum(1 for ln in text.splitlines() if PAGE_MARK.match(ln)) >= 3


def read_page_dump(text):
    """A PDF that someone turned into Markdown page by page, '--- PÁGINA n ---' before each page. Page n is the PDF's
    page; the printed page number comes from the page's own footer or header when it has one. Header and footer
    lines that repeat on most pages are dropped; a header that changes now and then is the chapter's name and becomes
    a chapter heading. Table of contents leader lines, empty pages and pages that came out as scattered words (score
    sheets, diagrams) are skipped. Columns set side by side are read left then right; figure labels beside a column
    of text are kept apart as one caption per page. Words broken at a line end are joined. Headings are guessed:
    short lines that neither run on from the line before nor into the line after."""
    pages, cur, n = [], None, None
    for ln in text.splitlines():
        m = PAGE_MARK.match(ln)
        if m:
            if cur is not None:
                pages.append((n, cur))
            n, cur = int(m.group(1)), []
        elif cur is not None and not ln.lstrip().startswith('>'):
            cur.append(ln.rstrip())
    if cur is not None:
        pages.append((n, cur))
    key = lambda s: re.sub(r'\d+', '#', ' '.join(s.split())).lower()   # noqa: E731
    edge = defaultdict(set)
    for pn, ls in pages:
        nb = [s for s in ls if s.strip()]
        for s in nb[:2] + nb[-2:]:
            edge[key(s)].add(pn)

    def run(ps):        # the longest run of pages that follow each other (every page, or every other page)
        best = cur_ = 0
        for p in sorted(ps):
            cur_ = cur_ + 1 if (p - 1 in ps or p - 2 in ps) else 1
            best = max(best, cur_)
        return best
    constant = {k for k, ps in edge.items() if len(ps) >= max(4, 0.3 * len(pages)) and len(k) > 3}
    chapterish = {k for k, ps in edge.items() if k not in constant and run(ps) >= 3 and len(k) > 3
                  and not re.fullmatch(r'[#\s]*', k)}
    blocks, chapter = [], None
    for n, ls in pages:
        nb = [s for s in ls if s.strip()]
        printed = None
        for s in nb[-3:][::-1] + nb[:2]:
            m = FOLIO.match(s.strip())
            if m and (s.strip().isdigit() or key(s) in constant):
                printed = m.group(1)
                break
        body = []
        for s in ls:
            k = key(s)
            if not s.strip():
                body.append(s)
                continue
            if k in constant or LEADER.search(s) or re.fullmatch(r'\s*\d{1,4}\s*', s):
                continue
            if k in chapterish and (s in nb[:2] or s in nb[-2:]):
                name = re.sub(r'\s+\d{1,4}$|^\d{1,4}\s+', '', ' '.join(s.split()))
                if s == nb[0] and name != chapter and not re.search(r'(?i)www\.|https?:|\.com\b', name):
                    chapter = name
                    blocks.append({'kind': 'heading', 'level': 1, 'text': name, 'page': printed or f'pdf{n}', 'pdf_page': n})
                continue
            body.append(s)
        filled = [s for s in body if s.strip()]
        if sum(len(s.split()) for s in body) < 15:
            continue        # an empty page
        if len(filled) >= 12 and sum(len(s.split()) < 4 for s in filled) > 0.6 * len(filled):
            continue        # scattered words: a score sheet or a diagram
        page = printed or f'pdf{n}'
        logical, labels = _dump_lines(body, _page_split(body))
        texts = [(ind, t, kind) for ind, t, kind in logical if kind != 'blank']
        for i in range(len(texts) - 2, -1, -1):    # a title set on two lines: "Topspin de derecha -" / "contra defensa ..."
            (ind, t, kind), (_, t2, kind2) = texts[i], texts[i + 1]
            if (kind == kind2 == 'text' and re.search(r'\s[-–—]$', t.strip()) and len(t.split()) <= 8
                    and len(t2.split()) <= 8 and not re.search(r'[.,;:!?]$', t2.strip())):
                texts[i:i + 2] = [(ind, t.strip() + ' ' + t2.strip(), 'text')]
        para, first = [], True

        def flush():
            if para:
                blocks.append({'kind': 'para', 'text': clean(' '.join(para)), 'page': page, 'pdf_page': n})
                para.clear()
        for i, (ind, t, kind) in enumerate(texts):
            t = re.sub(r'(?<=[a-z]{3})(?=[A-Z][a-z]{2})', ' ', t.strip())     # words glued across columns
            prev = texts[i - 1][1].strip() if i else None
            nxt = texts[i + 1][1].strip() if i + 1 < len(texts) else None
            if kind == 'text' and _is_heading(t, ind, prev, nxt):
                flush()
                blocks.append({'kind': 'heading', 'level': 1 if CHAPTER.match(t) else 2 if first else 3, 'text': t,
                               'page': page, 'pdf_page': n})
                first = False
                continue
            first = False
            if kind == 'row' or BULLET.match(t):
                flush()
                para.append(BULLET.sub('• ', t) if kind != 'row' else t)
                if kind == 'row':
                    flush()
                continue
            if para and re.search(r'[A-Za-zà-ÿ]-$', para[-1]) and re.match(r'[a-zà-ÿ]', t):
                para[-1] = para[-1][:-1] + t
            elif para and re.search(r'[.!?]["”»)]?$', para[-1]) and re.match(r'[A-ZÁÉÍÓÚÑ¿¡]', t) and not para[-1].startswith('•'):
                flush()
                para.append(t)
            else:
                para.append(t)
        flush()
        if labels:
            blocks.append({'kind': 'caption', 'text': '(figure labels: ' + ' / '.join(clean(x) for x in labels) + ')',
                           'page': page, 'pdf_page': n})
    return blocks, {'pages': len(pages)}


# ---- passages ------------------------------------------------------------------------------------------------------
def chunk(blocks, book_id):
    """Passages that follow the book's structure: a new heading starts one, a long section is split at a paragraph's
    end, a short one merges with the next under the same chapter. Each: id, book, path (chapter > section > ...), page
    or loc, kind (text / drill / table), figures, words, text."""
    path = {}          # level -> heading text; table of contents entries are levels 1-2, headings in the text 2-4
    toc_depth = 0
    chunks = []
    cur = {'blocks': [], 'path': [], 'figs': 0}

    def where(bs):
        pages = [b.get('page') for b in bs if b.get('page')]
        locs = [b.get('loc') for b in bs if b.get('loc')]
        if pages:
            return {'page': pages[0] if pages[0] == pages[-1] else f'{pages[0]}-{pages[-1]}'}
        if locs:
            return {'loc': locs[0] if locs[0] == locs[-1] else f'{locs[0]}..{locs[-1]}'}
        return {}

    def emit(force=False):
        bs = [b for b in cur['blocks'] if b['kind'] in ('para', 'table', 'caption')]
        text = '\n'.join(b['text'] for b in bs)
        if not text.strip():
            cur['blocks'], cur['figs'] = [], 0
            return
        if not force and words(text) < MIN_WORDS:
            return          # keep gathering under the next heading
        heads = cur['path']
        kind = 'drill' if any(DRILL.search(h) for h in heads[-2:]) else 'table' if sum(
            b['kind'] == 'table' for b in bs) > len(bs) / 2 else 'text'
        c = {'id': f'{book_id}:{len(chunks) + 1:04d}', 'book': book_id, 'path': heads, 'kind': kind,
             'figures': cur['figs'], 'words': words(text), 'text': text}
        c.update(where(cur['blocks']))
        chunks.append(c)
        cur['blocks'], cur['figs'] = [], 0

    def current_path():
        return [path[k] for k in sorted(path)]

    for b in blocks:
        if b['kind'] in ('toc', 'heading'):
            lv = b['level']
            if b['kind'] == 'toc':
                toc_depth = max(toc_depth, lv)
            else:
                lv = max(lv, min(toc_depth, 2) + 1) if toc_depth else lv
            emit(force=lv <= 1 or b['kind'] == 'toc')
            for k in [k for k in path if k >= lv]:
                del path[k]
            path[lv] = b['text'][:120]
            cur['path'] = current_path()
            continue
        if b['kind'] == 'figure':
            cur['figs'] += b['n']
            continue
        if not cur['blocks']:
            cur['path'] = current_path()
        cur['blocks'].append(b)
        n = sum(words(x['text']) for x in cur['blocks'] if 'text' in x)
        if n >= MAX_WORDS or (n >= TARGET_WORDS and b['kind'] == 'para' and b['text'].rstrip().endswith(('.', '!', '?', ':'))):
            emit(force=True)
    emit(force=True)
    return chunks


READERS = {'pdf': read_pdf, 'epub': read_epub, 'markdown': read_text, 'text': read_text}
EN_WORDS = set('the and of to in is that it with for as on you your this be are not or but'.split())
ES_WORDS = set('el la de que y en los las del se por un una con para es al lo su como más pero'.split())


def _guess_lang(chunks):
    """'es' when Spanish words outnumber English ones in the first passages, else 'en'."""
    ws = re.findall(r'[a-záéíóúñ]+', ' '.join(c['text'] for c in chunks[:40]).lower())
    en, es = sum(w in EN_WORDS for w in ws), sum(w in ES_WORDS for w in ws)
    return 'es' if es > 2 * en and es >= 20 else 'en'


# ---------------------------------------------------------------- the books folder -----------------------------------
def folder(root):
    return os.path.join(root, FOLDER)


def mode(root):
    """How the brief brings in the player's books: 'passages' (the default) or 'own'."""
    try:
        m = workspace.Workspace(root).config().get(SETTING)
    except (OSError, ValueError):
        m = None
    return m if m in MODES else MODE


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for blk in iter(lambda: f.read(1 << 20), b''):
            h.update(blk)
    return h.hexdigest()


def _read_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            got = json.load(f)
        return got if isinstance(got, dict) else None
    except (OSError, ValueError):
        return None


def listing(root):
    """The books added, in the order they were added: each its book.json ({'id', 'title', 'author', 'language',
    'format', 'file', 'added', 'passages', 'words', ...})."""
    d = folder(root)
    try:
        names = sorted(n for n in os.listdir(d) if BOOK_ID.match(n))
    except OSError:
        return []
    out = []
    for n in names:
        info = _read_json(os.path.join(d, n, 'book.json'))
        if info and info.get('id') == n and os.path.isfile(os.path.join(d, n, 'passages.jsonl')):
            out.append(info)
    return sorted(out, key=lambda b: (str(b.get('added') or ''), b['id']))


def _title_from(name):
    base = os.path.splitext(os.path.basename(name))[0]
    return clean(re.sub(r'[_]+', ' ', base))[:160] or 'Untitled book'


def _clean_field(v, most):
    v = clean(str(v)) if isinstance(v, str) else ''
    return v[:most] or None


def add(root, src, name=None, title=None, author=None, lang=None, say=None):
    """Add the book at src (name: its file name, when src is a temporary copy) to the workspace at root. Returns its
    book.json. ValueError, in plain words, for a file that is not a book it can read, or one added already."""
    say = say or (lambda *_: None)
    name = os.path.basename(name or src)
    ext = os.path.splitext(name)[1].lower()
    fmt = FORMATS.get(ext)
    if not fmt:
        raise ValueError('a book must be EPUB, PDF, Markdown (.md) or text (.txt)')
    size = os.path.getsize(src)
    if size <= 0:
        raise ValueError('that file is empty')
    if size > MAX_BYTES:
        raise ValueError(f'that file is larger than {MAX_BYTES >> 20} MB, too large for a book')
    digest = sha256(src)
    bid = 'bk-' + digest[:10]
    for b in listing(root):
        if b.get('sha256') == digest:
            raise ValueError(f"that book is added already, as \"{b.get('title')}\"")
    say(f'  Reading {name} ...')
    blocks, meta = READERS[fmt](src, say)
    chunks = chunk(blocks, bid)
    if not chunks:
        raise ValueError('no text could be read from that file' + (
            ': a scanned book holds pictures of its pages, not text' if fmt == 'pdf' else ''))
    lang = (lang or meta.get('language') or _guess_lang(chunks) or 'en').lower()
    lang = re.split(r'[-_]', lang)[0][:8] or 'en'
    info = {'id': bid, 'title': _clean_field(title, 160) or _clean_field(meta.get('title'), 160) or _title_from(name),
            'author': _clean_field(author, 120) or _clean_field(meta.get('author'), 120), 'language': lang,
            'format': fmt, 'file': name[:200], 'sha256': digest, 'bytes': size,
            'added': datetime.datetime.now().isoformat(timespec='seconds'), 'index': INDEX,
            'passages': len(chunks), 'words': sum(c['words'] for c in chunks),
            'headings': sum(1 for b in blocks if b['kind'] in ('heading', 'toc'))}
    if meta.get('pages'):
        info['pages'] = meta['pages']
    d = folder(root)
    dest = os.path.join(d, bid)
    part = os.path.join(d, '.part-' + bid)
    os.makedirs(d, exist_ok=True)
    shutil.rmtree(part, ignore_errors=True)
    os.makedirs(part)
    try:
        shutil.copyfile(src, os.path.join(part, SOURCE + ext))
        with open(os.path.join(part, 'passages.jsonl'), 'w', encoding='utf-8', newline='\n') as f:
            for c in chunks:
                f.write(json.dumps(c, ensure_ascii=False) + '\n')
        with open(os.path.join(part, 'book.json'), 'w', encoding='utf-8', newline='\n') as f:
            json.dump(info, f, ensure_ascii=False, indent=1)
        if os.path.exists(dest):
            shutil.rmtree(dest)
        os.replace(part, dest)
    finally:
        shutil.rmtree(part, ignore_errors=True)
    say(f"  Added \"{info['title']}\": {info['passages']} passages, {info['words']:,} words")
    return info


def _book_dir(root, bid):
    if not isinstance(bid, str) or not BOOK_ID.match(bid):
        raise ValueError('no such book')
    d = os.path.join(folder(root), bid)
    if not os.path.isfile(os.path.join(d, 'book.json')):
        raise ValueError('no such book')
    return d


def remove(root, bid):
    """Take a book out: its copy and its passages go."""
    shutil.rmtree(_book_dir(root, bid))
    _cache.pop(bid, None)


def edit(root, bid, title=None, author=None, lang=None):
    """Change a book's title, author or language (how its references read; the language decides whether an English
    question is widened into it). Returns its book.json."""
    d = _book_dir(root, bid)
    info = _read_json(os.path.join(d, 'book.json')) or {}
    if title is not None:
        info['title'] = _clean_field(title, 160) or info.get('title')
    if author is not None:
        info['author'] = _clean_field(author, 120)
    if lang is not None:
        v = re.split(r'[-_]', clean(str(lang)).lower())[0][:8]
        if not re.fullmatch(r'[a-z]{2,3}', v):
            raise ValueError('the language is a code such as en or es')
        info['language'] = v
    tmp = os.path.join(d, 'book.json.part')
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(info, f, ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(d, 'book.json'))
    return info


def signature(root):
    """What passages a brief gets depends on: the books (by their book.json's time) and the mode."""
    d = folder(root)
    out = [mode(root)]
    for b in listing(root):
        try:
            out.append((b['id'], os.stat(os.path.join(d, b['id'], 'book.json')).st_mtime_ns))
        except OSError:
            out.append((b['id'], None))
    return tuple(out)


# ---------------------------------------------------------------- search ---------------------------------------------
STOP = set('''a an the of to in on for and or but with at by from as is are be been being was were it its this that these
those your you yours my me i we our they them their he she his her do does did doing have has had having not no so than
too very can could should would will just into over under about after before more most less how what when where which who
why also there here up down out if then than off again further once all any both each few other some such only own same
de la el los las y o en un una unos unas del al por con para que se su sus lo le les es son como mas más pero sin sobre
entre cuando muy ya este esta estos estas ese esa esos esas hay ser estar tiene tienen puede pueden'''.split())

# English coaching words and the Spanish table tennis manuals use for them (widens keyword search into a Spanish book)
GLOSSARY = {
    'backspin': 'cortado corte rotación atrás', 'topspin': 'topspin liftado', 'sidespin': 'efecto lateral rotación lateral',
    'spin': 'efecto rotación rotaciones', 'serve': 'servicio servicios saque', 'serves': 'servicio servicios',
    'serving': 'servicio servicios', 'return': 'devolución devoluciones', 'returns': 'devolución devoluciones',
    'returning': 'devolución devoluciones', 'receive': 'devolución devoluciones', 'forehand': 'derecha',
    'backhand': 'revés', 'push': 'corte empujar', 'pushing': 'corte empujar', 'block': 'bloqueo bloquear',
    'blocking': 'bloqueo bloquear', 'loop': 'topspin liftado', 'looping': 'topspin liftado', 'flick': 'flip',
    'flip': 'flip', 'smash': 'remate rematar', 'kill': 'remate rematar', 'footwork': 'desplazamientos piernas desplazamiento',
    'short': 'corto corta', 'long': 'largo larga profundidad', 'deep': 'profundidad largo', 'fast': 'rápido velocidad',
    'speed': 'velocidad', 'pace': 'velocidad ritmo', 'slow': 'lento lenta', 'net': 'red', 'table': 'mesa',
    'rally': 'juego intercambio', 'rallies': 'juego intercambio', 'attack': 'ataque atacar iniciativa',
    'attacker': 'ataque ofensivo', 'counter': 'contra iniciativa', 'counterattack': 'contra iniciativa',
    'counterattacking': 'contra iniciativa', 'defense': 'defensa', 'chop': 'corte defensa', 'placement': 'colocación',
    'place': 'colocar colocación', 'timing': 'ritmo tiempo', 'contact': 'contacto', 'racket': 'raqueta', 'bat': 'raqueta',
    'paddle': 'raqueta', 'angle': 'ángulo', 'consistency': 'regularidad seguridad', 'consistently': 'regularidad',
    'practice': 'entrenamiento ejercicios', 'training': 'entrenamiento', 'drill': 'ejercicio ejercicios',
    'drills': 'ejercicios', 'exercise': 'ejercicio', 'machine': 'cesta lanzamiento', 'robot': 'cesta lanzamiento',
    'multiball': 'cesta pelotas', 'mental': 'psicología concentración', 'pressure': 'estrés presión',
    'nervous': 'ansiedad estrés', 'calm': 'calma relajación', 'focus': 'concentración', 'focused': 'concentración',
    'legs': 'piernas', 'weight': 'peso apoyo', 'balance': 'equilibrio', 'position': 'posición colocación',
    'ready': 'posición preparación', 'third': 'tercera', 'ball': 'pelota', 'tactics': 'táctica tácticas',
    'strategy': 'estrategia', 'opponent': 'adversario', 'match': 'partido competencia', 'point': 'punto',
    'wrist': 'muñeca', 'elbow': 'codo', 'shoulder': 'hombro hombros', 'arm': 'brazo', 'forearm': 'antebrazo',
    'hips': 'pelvis cadera', 'trunk': 'tronco', 'goal': 'objetivo', 'goals': 'objetivos', 'plan': 'planificación',
    'read': 'leer lectura', 'reading': 'lectura clave visual', 'high': 'alta alto', 'low': 'baja bajo',
    'wide': 'lateral ángulo', 'middle': 'centro vientre', 'recover': 'reposicionamiento', 'recovering': 'reposicionamiento',
    'session': 'sesión', 'drive': 'ataque golpe', 'stroke': 'golpe', 'strokes': 'golpes', 'technique': 'técnica',
    'hit': 'golpear golpe', 'hitting': 'golpear', 'bounce': 'bote rebote', 'rise': 'subida temprano',
    'distance': 'lejos distancia', 'consistent': 'regular seguridad', 'error': 'error errores', 'errors': 'errores',
    'mistakes': 'errores fallos', 'miss': 'fallo error', 'deception': 'disfraz', 'variation': 'variación variaciones',
}


def fold(s):
    return ''.join(c for c in unicodedata.normalize('NFKD', s.lower()) if not unicodedata.combining(c))


def stem(w):
    for suf in ('ciones', 'mente', 'ings', 'ing', 'edly', 'ed', 'es', 's'):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[:-len(suf)] + ('cion' if suf == 'ciones' else '')
    return w


def tokens(s):
    return [stem(w) for w in re.findall(r'[a-z0-9]+', fold(s)) if len(w) > 1 and w not in STOP]


def widen(query, lang):
    """The question plus glossary words in the book's language (Spanish only, for now)."""
    if not lang or lang.startswith('en'):
        return query
    extra = [GLOSSARY[w] for w in re.findall(r'[a-z]+', query.lower()) if w in GLOSSARY]
    return query + ' ' + ' '.join(extra)


class _BM25:
    def __init__(self, docs, k1=1.2, b=0.75):
        self.k1, self.b = k1, b
        self.lens = [len(d) for d in docs]
        self.avg = (sum(self.lens) / len(docs)) if docs and sum(self.lens) else 1.0
        self.post = defaultdict(list)       # word -> [(passage, how often)]
        for i, d in enumerate(docs):
            for t, f in Counter(d).items():
                self.post[t].append((i, f))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - len(p) + 0.5) / (len(p) + 0.5)) for t, p in self.post.items()}

    def scores(self, q):
        s = defaultdict(float)
        for t in set(q):
            idf = self.idf.get(t)
            if idf is None:
                continue
            for i, f in self.post[t]:
                s[i] += idf * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.lens[i] / self.avg))
        return s


class Book:
    def __init__(self, info, passages):
        self.id, self.info = info['id'], info
        self.lang = info.get('language') or 'en'
        self.passages = passages
        self.bm25 = _BM25([tokens(' '.join(p['path']) + ' ' + ' '.join(p['path'][-1:]) + ' ' + p['text'])
                           for p in passages])

    def rank(self, query, n=50):
        """The passages that answer a question best, best first: [index]."""
        s = self.bm25.scores(tokens(widen(query, self.lang)))
        return sorted((i for i in s if s[i] > 0), key=lambda i: (-s[i], i))[:n]


_cache = {}     # book id -> (book.json's time, passages' time, Book)


def library(root):
    """The books added, ready to search: [Book]."""
    out = []
    for info in listing(root):
        d = os.path.join(folder(root), info['id'])
        try:
            stamp = (os.stat(os.path.join(d, 'book.json')).st_mtime_ns, os.stat(os.path.join(d, 'passages.jsonl')).st_mtime_ns)
        except OSError:
            continue
        hit = _cache.get(info['id'])
        if hit and hit[0] == stamp:
            out.append(hit[1])
            continue
        try:
            with open(os.path.join(d, 'passages.jsonl'), encoding='utf-8') as f:
                ps = [json.loads(line) for line in f if line.strip()]
        except (OSError, ValueError):
            continue
        ps = [p for p in ps if isinstance(p, dict) and isinstance(p.get('text'), str) and isinstance(p.get('path'), list)]
        book = Book(info, ps)
        _cache[info['id']] = (stamp, book)
        out.append(book)
    return out


def retrieve(books, queries, per_book=3, exclude=(), skip=None):
    """For each book, the passages that rank best over all the questions together (reciprocal rank), per_book of
    them, as dicts with the book's title, author and language."""
    if isinstance(queries, str):
        queries = [queries]
    out = []
    for b in books:
        score = Counter()
        for q in queries:
            for r, i in enumerate(b.rank(q)):
                score[i] += 1 / (60 + r + 1)
        picked = [i for i, _ in sorted(score.items(), key=lambda kv: (-kv[1], kv[0]))
                  if b.passages[i]['id'] not in exclude
                  and not (skip and any(skip.search(h) for h in b.passages[i]['path']))][:per_book]
        out += [dict(b.passages[i], score=round(score[i], 4), book_title=b.info.get('title'), author=b.info.get('author'),
                     lang=b.lang, fmt=b.info.get('format')) for i in picked]
    return out


def candidates(books, queries, per_book=4, exclude=(), skip=None):
    """Each book's best per_book passages for the questions, with 'rank' (its place in its book) and 'rel', how
    close it is to them: a book's first passage 0.6, each next one 0.03 less (no model to measure it)."""
    out = retrieve(books, queries, per_book=per_book, exclude=exclude, skip=skip)
    rank = Counter()
    for p in out:
        p['rank'] = rank[p['book']]
        p['rel'] = round(0.6 - 0.03 * p['rank'], 4)
        rank[p['book']] += 1
    return out


def _shingles(text, n=6):
    w = re.findall(r'\w+', fold(text))
    return {' '.join(w[i:i + n]) for i in range(max(0, len(w) - n + 1))}


def near_duplicate(a, b, share=0.3, n=6):
    """True when a good part (share) of the shorter text's n-word runs also occur in the other: the same passage in
    two sources (a book and the articles it grew from), or a passage that quotes another at length."""
    sa, sb = _shingles(a, n), _shingles(b, n)
    if not sa or not sb:
        return False
    return len(sa & sb) / min(len(sa), len(sb)) >= share


# ---------------------------------------------------------------- passages for a brief -------------------------------
# What a coaching book would call each measure
TOPICS = {
    'fh': ['returning serve with the forehand: technique and consistency', 'forehand loop against a long serve',
           'how to return topspin and no-spin serves'],
    'bh': ['backhand serve return technique', 'returning long serves to the backhand with a backhand topspin or drive'],
    'easy': ['attacking a slow ball in the rally with a firm topspin stroke', 'putting speed on the ball: when and how to accelerate'],
    'steady': ['consistency in rallies: keeping the ball on the table', 'steady topspin rally practice'],
    'fast': ['blocking a fast topspin attack', 'returning fast balls: short stroke and racket angle against speed'],
    'serve': ['serving with topspin and placing the serve deep', 'serve practice for placement and spin'],
}
SPIN_WORD = {'heavy topspin': 'topspin', 'topspin': 'topspin', 'light backspin': 'backspin', 'heavy backspin': 'backspin'}      # facts.SPIN_NAME
NOT_OVER = tuple(facts.MISS_NAME[c] for c in facts.NOT_OVER)      # the misses that did not get over the net
SKIP = re.compile(r'(?i)^(glossary|glosario|index|índice|contents|contenido|bibliograf)')   # match every question, answer none


def _top_spin(groups):
    """The word (topspin or backspin) for the incoming balls the investigation measured most; kinds count together."""
    n = {}
    for k, g in (groups or {}).items():
        if k in SPIN_WORD:
            n[SPIN_WORD[k]] = n.get(SPIN_WORD[k], 0) + g.get('n', 0)
    return max(n, key=n.get) if n else None


def queries(item, pack):
    """The questions to search the books with for one measure: the stroke the coaching wants against the ball its
    investigation measured most (its spin), and one for each way its misses pile up (not over the net, long, not
    reached, late after the bounce)."""
    inv = (pack.get('investigations') or {}).get(item.get('investigation') or '')
    k = item.get('key')
    if not inv:
        return list(TOPICS.get(k, [item.get('title') or k or 'table tennis technique']))
    b, s = inv.get('breakdowns') or {}, inv.get('overall') or {}
    spin = _top_spin(b.get('spin_in')) or 'topspin'
    side = 'backhand' if k == 'bh' else 'forehand'
    if k in ('fh', 'bh'):
        stroke = f'{side} loop'
        qs = [f'receive: attacking a long {spin} serve with a {stroke}', f'return of serve against {spin}: bat angle and contact',
              'where to contact the ball against topspin and against backspin']
    elif k == 'easy':
        stroke = f'{side} topspin loop'
        qs = [f'{stroke} against a slow ball in the rally: adding speed', 'accelerating the stroke: power and speed on the loop',
              'attacking a slow ball instead of pushing or blocking it']
    elif k == 'steady':
        stroke = f'{side} topspin loop'
        qs = ['consistent topspin rally: keeping the loop on the table', 'controlling the topspin stroke: margin over the net and depth',
              f'{stroke} against a slow {spin} ball']
    elif k == 'fast':
        stroke = 'block'
        qs = [f'blocking a fast {spin} attack: short stroke, closed bat', f'counter-looping a fast {spin} ball',
              'returning a fast ball: bat angle against speed and spin']
    else:
        return list(TOPICS.get(k, [item.get('title') or k or 'table tennis technique']))
    miss = s.get('misses') or {}
    wrong = max(1, s.get('n', 0) - s.get('landed', 0))
    if sum(miss.get(m, 0) for m in NOT_OVER) >= 0.4 * wrong:
        qs.append(f'{stroke} against {spin} goes into the net: '
                  + ('open the bat and lift the ball' if spin == 'backspin' else 'bat angle and upward swing'))
    if miss.get('long', 0) >= 0.3 * wrong:
        qs.append(f'{stroke} against {spin} goes long: ' + ('close the bat angle, brush forward' if spin == 'topspin' else 'control the length'))
    if s.get('not_reached', 0) >= 0.12 * (s.get('n', 0) + s.get('not_reached', 0)):
        qs.append('footwork and ready position: getting to the ball in time')
    if (s.get('ms_after_bounce') or 0) >= 250:
        qs.append('timing: hitting the ball at the top of the bounce')
    return qs


# What coaching a measure needs from the books, by weight: technique always, a drill to practise it, tactics where the
# choice of shot matters, footwork when the player does not reach the ball.
NEEDS = {'fh': {'technique': 1.0, 'tactics': 0.6, 'drills': 0.6}, 'bh': {'technique': 1.0, 'tactics': 0.6, 'drills': 0.6},
         'easy': {'technique': 1.0, 'drills': 0.6, 'tactics': 0.4}, 'steady': {'technique': 1.0, 'drills': 0.8},
         'fast': {'technique': 1.0, 'drills': 0.6}, 'serve': {'technique': 1.0, 'tactics': 0.6, 'drills': 0.6}}
COVER_BONUS = 0.04      # a drill passage while the measure has none yet (the need halves once one is taken)
REL_WINDOW = 0.10       # nothing more than this below the best passage
SAME_BOOK = 0.015       # each passage already taken from a book lowers that book's next one
DRILLISH = re.compile(r'(?i)\b(drill|exercise|ejercicio|ficha|multiball|multibola|success goal|objetivo de éxito)\b')


def needs_of(item, pack):
    n = dict(NEEDS.get(item.get('key'), {'technique': 1.0}))
    inv = (pack.get('investigations') or {}).get(item.get('investigation') or '')
    s = (inv or {}).get('overall') or {}
    if s.get('n') and s.get('not_reached', 0) >= 0.12 * (s.get('n', 0) + s.get('not_reached', 0)):
        n['footwork'] = 0.8
    return n


def _covers(p):
    """What a passage answers that a measure may still need: a drill, when it is one."""
    drill = p.get('kind') == 'drill' or DRILLISH.search(' '.join(p.get('path') or [])) or DRILLISH.search(p['text'][:400])
    return {'drills'} if drill else set()


def choose(cands, k, needs=None):
    """k passages from candidates of several books: the closest to the questions, a book's second and third a little
    less (SAME_BOOK), nothing more than REL_WINDOW below the best, a drill while the measure still needs one
    (COVER_BONUS), near-copies of a passage already taken dropped."""
    pool = [dict(p) for p in cands]
    if not pool:
        return []
    top = max(p['rel'] for p in pool)
    left = dict(needs or {})
    total = sum(left.values()) or 1.0
    taken, per_book = [], Counter()
    while pool and len(taken) < k:
        def score(p):
            return (p['rel'] - SAME_BOOK * per_book[p['book']]
                    + COVER_BONUS * sum(w for n, w in left.items() if n in _covers(p)) / total)
        best = max(pool, key=lambda p: (score(p), -p['rank'], p['id']))
        pool.remove(best)
        if best['rel'] < top - REL_WINDOW or any(near_duplicate(best['text'], t['text']) for t in taken):
            continue
        taken.append(best)
        per_book[best['book']] += 1
        for n in _covers(best) & set(left):
            left[n] *= 0.5
    return taken


def measures(pack):
    """The measures a brief finds passages for, worth most first: those worth PLAN_ON points a match or more, and
    the two worth most (the ones the AI chooses from)."""
    plan = [e for e in pack.get('plan') or [] if isinstance(e, dict) and e.get('id')]
    worth = lambda e: e.get('worth_points_per_match') or 0      # noqa: E731
    ranked = sorted(plan, key=worth, reverse=True)
    return [e for i, e in enumerate(ranked) if i < 2 or worth(e) >= facts.PLAN_ON]


def passages(books, pack, length='standard'):
    """Passages for the brief: ([passage with 'pid' B1, B2 ...], {measure id: [pids]}). A passage is given once."""
    if not books:
        return [], {}
    out, by, seen = [], {}, set()
    for it in measures(pack):
        got = choose(candidates(books, queries(it, pack), per_book=4, exclude=seen, skip=SKIP),
                     PER.get(length, PER['standard']), needs_of(it, pack))
        ids = []
        for p in got:
            p = dict(p, pid=f'B{len(out) + 1}')
            out.append(p)
            seen.add(p['id'])
            ids.append(p['pid'])
        if ids:
            by[it['id']] = ids
    return out, by


def where(p):
    """Where a passage is in its book: chapter > section > subsection, and the page (PDF) or the place in the file
    (Markdown: the line or the article's address; an EPUB has no pages, so its chapters say where)."""
    path = ' > '.join(p.get('path', [])[-3:])
    spot = f"p. {p['page']}" if p.get('page') else '' if p.get('fmt') == 'epub' and path else p.get('loc', '')
    return ', '.join(x for x in (path, spot) if x)


def ref(p):
    """How a passage is cited: Author, Title, chapter > section, p. N."""
    return ', '.join(x for x in (p.get('author'), p.get('book_title') or p.get('book'), where(p)) if x)


def passages_text(ps, length='standard'):
    most = WORDS.get(length, WORDS['standard'])
    out = []
    for p in ps:
        ws = p['text'].split()
        body = ' '.join(ws[:most]) + (' …' if len(ws) > most else '')
        lang = '' if (p.get('lang') or 'en').startswith('en') else f" (in {LANG_NAME.get(p['lang'], p['lang'])})"
        out.append(f"[{p['pid']}] {ref(p)}{lang}\n{body}")
    return '\n\n'.join(out)


NONE = 'No coaching book passages are given: coach from your own knowledge and cite no sources.'
NONE_FOUND = ("The player's coaching books had no passages for these measures: coach from your own knowledge and cite no "
              "sources.")
OWN = ("The player's own coaching books are not pasted here: the player says you already have them (uploaded to this "
       "chat or its project). Where a passage in one of them supports a point, cite it in sources as the book's title "
       "and the chapter or page (e.g. \"Title, ch. 4, p. 52\"). Do not invent what a book says; if you cannot see the "
       "books, cite none and coach from your own knowledge.")


def section(root, pack, length='standard'):
    """The Books part of a brief for the workspace at root: {'text', 'mode', 'books', 'sources', 'passages'}.
    sources: the passage ids given (None in own mode: the AI cites the books itself); passages: where each one is
    from (no text), so a kept plan can name what it cites."""
    m = mode(root)
    if m == 'own':
        return {'text': OWN, 'mode': 'own', 'books': len(listing(root)), 'sources': None, 'passages': []}
    books = library(root)
    ps, by = passages(books, pack, length)
    refs = [{'id': p['pid'], 'ref': ref(p), 'title': p.get('book_title'), 'book': p['book']} for p in ps]
    if not books:
        text = NONE
    elif not ps:
        text = NONE_FOUND
    else:
        text = '\n'.join([
            "PASSAGES from the player's own coaching books, found for the measures worth practising. Use them where "
            'they help and cite their ids in sources; a passage written for another ball than the one measured does '
            'not apply to it.',
            'Passages for each measure: ' + '; '.join(f"{k}: {', '.join(v)}" for k, v in by.items()) + '.',
            '', passages_text(ps, length)])
    return {'text': text, 'mode': 'passages', 'books': len(books), 'sources': [p['pid'] for p in ps], 'passages': refs}


def search(root, query, n=5):
    """The passages that answer a question best across all the books (for `elevendash books search`)."""
    got = sorted(retrieve(library(root), [query], per_book=n), key=lambda p: -p['score'])
    return got[:n]
