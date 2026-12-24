"""Write the dashboard as one self-contained HTML file: the page, the data, the chart library and the look are all
inside it, so it needs no server and no network. Open it in a browser, send it to someone, or put it on any static host.

The file holds match data only: no game logs, no account tokens. With videos it also holds the links to your
(unlisted) YouTube uploads; leave them out with videos=False when you share it more widely.
"""
import base64
import json
import os
import re
import zlib

from . import progress
from .page import CHINESE, THEMES, WEB, color_tokens, fill, shown_lang

TITLE = 'Eleven Dashboard'
FOOT_ZH = '「Eleven 儀表板」'
# the tab's icon: the landing page's table seen from above
ICON = "<link rel=\"icon\" href=\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect x='7' y='2' width='18' height='28' rx='2' fill='%231f63c9'/%3E%3Cpath d='M3 16h26' stroke='%23fff' stroke-width='2.4'/%3E%3Cpath d='M16 3v26' stroke='%23fff' stroke-width='1' opacity='.7'/%3E%3Ccircle cx='21' cy='9' r='3' fill='%23e0700a'/%3E%3C/svg%3E\">"
VIDEO_FIELDS = ('video', 'videoT')
MADE_BY = 'version.txt'         # in the build: the version that made it (cli.do_build)
# family, weight and file: Barlow Condensed for titles and scores, Inter for the rest
FONTS = (('Barlow Condensed', 700, 'BarlowCondensed-Bold'), ('Barlow Condensed', 800, 'BarlowCondensed-ExtraBold'),
         ('Inter', 400, 'inter-latin-400-normal'), ('Inter', 600, 'inter-latin-600-normal'))
# a saved dashboard travels without the licence texts next to the font files, so it says this itself
FONT_NOTICE = '''/* Barlow Condensed: Copyright 2017 The Barlow Project Authors (https://github.com/jpt/barlow).
   Inter: Copyright 2016 The Inter Project Authors (https://github.com/rsms/inter).
   Both are under the SIL Open Font License 1.1 (https://openfontlicense.org). */'''


def _read(name):
    with open(os.path.join(WEB, name), encoding='utf-8') as f:
        return f.read()


def tokens_css(look):
    """Colour tokens for the file's own frame: dark, or light when the page's switch says so (data-theme on <html>).
    The page carries the same two looks on its outer element (page.theme_css)."""
    block = lambda t: ';'.join(f'{k}:{x}' for k, x in color_tokens(t).items())
    return (f':root{{{block(look["dark"])};color-scheme:dark}}\n'
            f':root[data-theme="light"]{{{block(look["light"])};color-scheme:light}}\n')


def font_css():
    """The page's typefaces (web/fonts, with their licences), written into the file like everything else."""
    rules = [FONT_NOTICE]
    for family, weight, name in FONTS:
        with open(os.path.join(WEB, 'fonts', name + '.woff2'), 'rb') as f:
            data = base64.b64encode(f.read()).decode('ascii')
        rules.append(f'@font-face{{font-family:"{family}";font-weight:{weight};'
                     f'src:url(data:font/woff2;base64,{data}) format("woff2")}}')
    return '\n'.join(rules) + '\n'


def made_by(build_dir):
    """The version that built the data; '' for one before 3.0, which did not say."""
    try:
        with open(os.path.join(build_dir, MADE_BY), encoding='utf-8', errors='replace') as f:
            return re.sub(r'[^\w.+-]', '', f.read(40))
    except OSError:
        return ''


def load_data(build_dir, videos=True):
    data = {}
    for name in sorted(os.listdir(build_dir)):
        if name.endswith('.json') and not name.startswith('report_pdf'):   # the report_pdf sources belong to a hosted dashboard
            with open(os.path.join(build_dir, name), encoding='utf-8') as f:
                data[name[:-5]] = json.load(f)['rows']
    if not data:
        raise FileNotFoundError(f'no data in {build_dir}: run "elevendash build" first')
    # the page links a video by its id and shows its kind and length; a title, link or upload date it never shows
    for r in data.get('videos') or []:
        if isinstance(r, dict):
            for k in ('title', 'url', 'uploaded'):
                r.pop(k, None)
    if not videos:
        data['videos'] = []
        for rows in data.values():
            for r in rows:
                if isinstance(r, dict):
                    for k in VIDEO_FIELDS:
                        r.pop(k, None)
    return data


def _json_block(obj):
    # '<' is written as < so no text in the data can end the script block early
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')


def _raw(rows):
    return json.dumps(rows, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def _packed(raw):
    """Rows as the page stores them when packed: JSON, deflated, in base64. The big tables are mostly repeated keys
    and digits, so the file comes out at about a third of its plain size; the browser unpacks them as it opens."""
    return base64.b64encode(zlib.compress(raw, 9)).decode('ascii')


def data_blocks(data, pack, step=progress.nobody):
    """The data as script blocks of the page. Plain: one JSON block, read at once (the PDF is printed from this, with
    nothing left to unpack). Packed: one block a dataset; the page unpacks all but the point replays before it draws,
    and a month of replays (replay_2026_11) only when a match of that month is opened."""
    if not pack:
        return [f'<script type="application/json" id="ed-data">{_json_block(data)}</script>']
    raw = {name: _raw(rows) for name, rows in data.items()}
    whole, done, out = sum(map(len, raw.values())), 0, []
    for name, text in raw.items():
        step('pack', done / whole)
        done += len(text)
        out.append(f'<script type="application/x-elevendash" data-ed="{name}"{" data-lazy" if name.startswith("replay_") else ""}>'
                   f'{_packed(text)}</script>')
    return out


def main_level(data):
    """The level the page opens on: your main level (most points in your last five sessions), else your latest session's."""
    main = next((r for r in data.get('findings') or [] if r.get('key') == 'main'), None)
    if main and main.get('level') is not None:
        return main['level']
    sessions = data.get('sessions') or []
    return sessions[-1]['level'] if sessions else 100


def render(build_dir, videos=True, title=TITLE, theme='dark', lang='en', pack=True, step=progress.nobody):
    """The whole dashboard as one HTML string. theme and lang are what it opens with; its switches change them.
    pack=False keeps the data as plain JSON (a larger file that needs nothing unpacked)."""
    page = fill()
    scripts = re.findall(r'<script>(.*?)</script>', page, flags=re.S)
    markup = re.sub(r'<script>.*?</script>', '', page, flags=re.S).replace('<meta name="dash-one-writer">', '')
    step('page')
    data = load_data(build_dir, videos)
    look = json.loads(_read('look.json'))
    level = main_level(data)
    conf = {'params': {'level': level, 'vs': 'ai', 'match': '', 'session': '', 'pick': '', 'area': 'overview', 'part': '',
                       'theme': theme if theme in THEMES else 'dark',
                       'lang': shown_lang(lang)},
            'zh': CHINESE,
            'colors': len(look['light']['charts'])}
    d3 = _read('d3.min.js').replace('</script', '<\\/script')
    parts = [
        '<!doctype html>',
        '<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">',
        f'<title>{title}</title>',
        ICON,
        f'<meta name="generator" content="{f"elevendash {made_by(build_dir)}".strip()}">',      # app.App.page_version reads it
        '<style>', font_css(), tokens_css(look), _read('site.css'), '</style>',
        '</head><body>',
        '<div id="dash-root">', markup, '</div>',
        f'<p class="ed-foot"><span data-l="en">Saved from the {title}, made with elevendash from Eleven Table Tennis game logs.</span>'
        f'<span data-l="zh" lang="zh-Hant">由 elevendash 根據 Eleven Table Tennis 遊戲記錄製作的{FOOT_ZH}。</span></p>',
        *data_blocks(data, pack, step),
        f'<script type="application/json" id="ed-conf">{_json_block(conf)}</script>',
        f'<script>{d3}</script>',
        f'<script>{_read("runtime.js")}</script>',
    ]
    # each page script in its own function scope, as a dashboard host runs them; they run once the data is unpacked
    parts += [f'<script>window.__elevendash.page(function(){{\n{s}\n}});</script>' for s in scripts]
    parts.append('<script>window.__elevendash.start();</script>')
    parts.append('</body></html>\n')
    return '\n'.join(parts)


def build_site(build_dir, out_file, videos=True, title=TITLE, theme='dark', lang='en', pack=True, step=progress.nobody):
    html = render(build_dir, videos, title, theme, lang, pack, step)
    os.makedirs(os.path.dirname(os.path.abspath(out_file)), exist_ok=True)
    tmp = out_file + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(html)
    os.replace(tmp, out_file)
    return out_file
