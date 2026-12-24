// Checks a built dashboard in a real browser. run.py adds this to a copy of site/index.html and reads the result
// the page posts to /log. It knows nothing about the matches in the file, so it runs on the demo and on your own.
(() => {
  const errs = [];
  window.addEventListener('error', (e) => errs.push(String(e.message)));
  window.addEventListener('unhandledrejection', (e) => errs.push('rejection: ' + String(e.reason)));
  // The page draws a change in the next frame, and a busy computer can be late with it: so a wait ends with a frame,
  // or two seconds later when the browser draws none.
  const wait = (ms) => new Promise((r) => setTimeout(() => {
    requestAnimationFrame(() => r());
    setTimeout(r, 2000);
  }, ms));
  const q = (s) => document.querySelector(s);
  const qa = (s) => [...document.querySelectorAll(s)];
  const until = async (fn, ms = 15000) => {
    const end = performance.now() + ms;
    for (;;) {
      let v = null;
      try {
        v = fn();
      } catch (e) {
        v = null;
      }
      if (v) return v;
      if (performance.now() > end) return null;
      await wait(40);
    }
  };
  const checks = [];
  const check = (name, ok, detail) => checks.push({name, ok: !!ok, detail: detail == null ? '' : String(detail)});
  // A check that needs something this file does not have (a plan item, two with a ball machine preset, one already
  // working) says so and why. run.py prints it and counts it as neither passed nor failed, so it cannot pass in silence.
  const skip = (name, reason) => checks.push({name, ok: true, skipped: true, detail: String(reason)});
  // the plan as the page holds it: its items in order, the window row (null when there are no matches at one level yet),
  // and the ball machine preset of an item (one row, joined by the item's key)
  const planItems = () => (ER.rows('plan') || []).slice().sort((a, b) => a.rank - b.rank);
  const planWin = () => ((ER.rows('plan_window') || [])[0]) || null;
  const presetOf = (r) => (ER.rows('plan_machine') || []).find((m) => m.item === r.key) || null;
  const root = document.documentElement;
  const lazy = () => qa('script[data-lazy]');
  const unpacked = () => lazy().filter((s) => s.textContent === '').length;
  const shown = () => q('#replay-select') && q('#replay-select').value;
  const SECTIONS = ['area-overview', 'ov-findings', 'session', 'match', 'progress', 'form', 'won-lost', 'pick', 'records-part', 'findings', 'points-end', 'serve',
    'shots', 'strokes', 'plan', 'ballmachine', 'brief', 'plan-history-part', 'works', 'journal-part'];
  // on screen: laid out, and not put out of sight with its area or its part
  const seen = (e) => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden' && e.getBoundingClientRect().height > 0;

  const run = async () => {
    // 1. the page draws, with no script errors
    const drawn = await until(() => root.dataset.edDrawn, 30000);
    check('the page draws', drawn === '0', 'data-ed-drawn=' + drawn + ' ' + (window.__errors || []).join(' | '));
    if (drawn !== '0') return;
    const ER = window.ER;

    // 2. every section holds something, and nothing says it failed to load
    for (const id of SECTIONS) {
      const s = q('#' + id);
      check('section ' + id, s && s.textContent.trim().length > 40, s ? s.textContent.trim().length + ' characters' : 'not in the page');
    }
    check('nothing failed to load', qa('.er-fail').length === 0, qa('.er-fail').length);
    // a style that sets display must not bring back what the page has hidden
    const showing = () => qa('.er-page [hidden]').filter((e) => e.getClientRects().length);
    check('nothing hidden shows', showing().length === 0, showing().slice(0, 3).map((e) => e.className || e.id || e.tagName).join(', '));

    // 2a. areas: the bar shows one area at a time and the address names it; a part shows only what belongs to it;
    //     a card brings its area and its part with it, and the browser's Back returns
    {
      const areas = qa('.er-area'), tabs = qa('.er-areatab');
      let bad = '';
      for (const t of tabs) {
        t.click();
        await wait(60);
        const on = areas.filter(seen), a = t.dataset.go;
        if (on.length !== 1 || on[0].dataset.area !== a || ER.area() !== a || t.getAttribute('aria-current') !== 'page') bad += ' ' + a;
        if (location.protocol !== 'file:' && (a === 'overview' ? location.hash.includes('area=') : !location.hash.includes('area=' + a))) bad += ' address:' + a;
        if (qa('.er-areatab[aria-current],.er-bottab[aria-current]').length !== 2) bad += ' marked:' + a;
      }
      check('areas: one on screen at a time, named in the address', tabs.length === 6 && areas.length === 6 && !bad, tabs.length + ' areas' + (bad ? '; wrong:' + bad : ''));
      bad = '';
      let parts = 0;
      for (const a of areas) {
        for (const b of [...a.querySelectorAll('button[data-part]')].filter((x) => x.dataset.part)) {
          ER.go({area: a.dataset.area, part: b.dataset.part});
          await wait(40);
          parts += 1;
          const tagged = [...a.querySelectorAll('[data-part]:not(button)')];
          const wrong = tagged.filter((e) => {
            const off = !e.dataset.part.split(' ').includes(b.dataset.part);
            return e.classList.contains('er-off') !== off || (off && seen(e));
          });
          if (wrong.length || !tagged.some(seen) || b.getAttribute('aria-pressed') !== 'true') bad += ` ${a.dataset.area}/${b.dataset.part}`;
        }
        ER.go({area: a.dataset.area, part: ''});
        await wait(40);
        if (a.querySelector('.er-off')) bad += ` ${a.dataset.area}/all`;
      }
      check('areas: a part shows what belongs to it', parts >= 15 && !bad, parts + ' parts' + (bad ? '; wrong:' + bad : ''));
      ER.go({area: 'overview', part: ''});
      await wait(40);
      ER.goto(q('#shots-find'));
      await wait(80);
      const there = ER.area() === 'shots' && seen(q('#shots-find')) && !seen(q('#area-overview'));
      history.back();
      const backed = await until(() => ER.area() === 'overview' && seen(q('#area-overview')) && !seen(q('#shots-find')), 3000);
      check('areas: a card brings its area, and Back returns', there && backed, ER.area());
      ER.go({area: 'shots', part: 'misses'});
      await wait(40);
      const hid = !seen(q('#shots-find'));
      ER.goto(q('#shots-find'));
      await wait(60);
      check('areas: a card brings its part', hid && ER.part() === 'explorer' && seen(q('#shots-find')), ER.part());
      const jump = q('#area-overview [data-jump="plan"]');
      ER.go({area: 'overview', part: ''});
      await wait(40);
      const steps = ER.trail();
      jump.click();
      await wait(80);
      check('areas: the Overview opens a card where it lives', ER.area() === 'coaching' && seen(q('#plan')), ER.area());
      // the jump leaves a way back, which returns to the Overview and then goes
      const way = !q('#back-btn').hidden && seen(q('#back-btn')) && q('#back-btn').textContent.length > 4;
      q('#back-btn').click();
      await wait(80);
      const back = ER.area() === 'overview' && seen(q('#area-overview')) && ER.trail() === steps;
      // picking an area yourself clears it
      q('.er-areatab[data-go="progress"]').click();
      await wait(60);
      check('areas: a jump leaves a way back', way && back && ER.trail() === 0 && q('#back-btn').hidden, ER.area() + ', steps back: ' + ER.trail());
      // the finder lists what is in the area on screen, follows the part, and takes you to a heading
      ER.go({area: 'progress', part: ''});
      await wait(120);
      const all = ER.finder.heads();
      ER.go({area: 'progress', part: 'records'});
      await wait(120);
      const some = ER.finder.heads();
      ER.go({area: 'tactics', part: ''});
      await wait(120);
      window.scrollTo(0, 0);
      q('#find .er-finderbtn').click();
      const items = qa('#find .er-findermenu button');
      const names = items.map((b) => b.textContent);
      const last = items[items.length - 1];
      const opened = !q('#find .er-findermenu').hidden && items.length >= 8 && names.every((s) => s && s === s.trim());
      if (last) last.click();
      const went = await until(() => window.scrollY > 600 && q('#find .er-findermenu').hidden, 3000);
      check('areas: the finder lists the area and jumps to a heading', all >= 8 && some < all && opened && !!went,
        all + ' headings, ' + some + ' in a part, ' + items.length + ' listed, at ' + Math.round(window.scrollY));
      // Jump to names the list it opens, and a pick leaves the focus on the heading it went to, so the keyboard goes on from there
      const fbtn = q('#find .er-finderbtn'), fmenu = q('#find .er-findermenu'), at = document.activeElement;
      check('areas: Jump to names its list and leaves the focus on the heading it went to',
        !!fmenu.id && fbtn.getAttribute('aria-controls') === fmenu.id && !!at && /^H[234]$/.test(at.tagName),
        at ? at.tagName + ' ' + (at.textContent || '').trim().slice(0, 30) : 'nothing');
      // focus on a control in the bar that stays at the top leaves the page where it is (a page-wide scroll padding
      // once threw Chromium up by the bar's height and more)
      window.scrollTo(0, 1500);
      await wait(60);
      const y0 = window.scrollY, barTab = q('#bar .er-tab') || q('#bar button');
      if (barTab) barTab.focus();
      await wait(150);
      check('areas: focus in the top bar leaves the page where it is', !barTab || Math.abs(window.scrollY - y0) < 5,
        Math.round(y0) + ' to ' + Math.round(window.scrollY));
      if (barTab) barTab.blur();
      window.scrollTo(0, 0);
      // motion: the area that comes on screen has settled within a second, and the line and its ball stand at its tab
      ER.go({area: 'coaching', part: ''});
      const moving = () => q('#area-coaching').getAnimations({subtree: true}).filter((x) => ['er-rise', 'er-roll', 'er-trail'].includes(x.animationName) && x.playState === 'running').length;
      const began = moving();
      await wait(1000);
      const line = q('.er-areas .er-ink'), tab = q('.er-areatab[aria-current=page]');
      const middle = tab.getBoundingClientRect().left + tab.offsetWidth / 2;
      const wide = line ? 100 * new DOMMatrixReadOnly(getComputedStyle(line, '::before').transform).a : 0;       // its line is 100 px, stretched
      const under = !tab.offsetWidth || (!!line && Math.abs(line.getBoundingClientRect().left - middle) < 2 && Math.abs(wide - tab.offsetWidth) < 1);
      const calmed = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      check('motion: an area rises into place and settles', (calmed || began > 0) && moving() === 0 && under && getComputedStyle(q('#area-coaching h1')).opacity === '1',
        began + ' moving at first, ' + moving() + ' after a second');
      // a title does not repeat the tab: the name is kept for a screen reader and the PDF, and a line of its own shows
      const titles = qa('.er-area h1');
      const kept = titles.every((h) => { const n = h.querySelector('.er-areaname'); return !!n && n.textContent.trim() && n.offsetWidth <= 1; });
      const said = titles.every((h) => { const s = h.querySelector('.er-areasay'); return !!s && s.textContent.trim().length > 12; });
      const led = q('#area-overview .er-areasay').textContent, titleLine = q('#area-coaching .er-areasay').innerText.trim();
      check('areas: a title says more than the tab above it', titles.length === 6 && kept && said && titleLine.length > 12 && led.replace(/[^0-9]/g, '').length >= 2,
        titles.length + ' titles, names kept ' + kept + ', lines ' + said);
      // the dock on a phone (the frame made narrow): at the foot of the screen, aside on the way down, back on the way up
      const shell = q('.er-shell'), bot = q('#bot');
      shell.style.maxWidth = '420px';
      ER.go({area: 'tactics', part: ''});
      await wait(400);
      const atFoot = () => Math.abs(bot.getBoundingClientRect().bottom - window.innerHeight) < 2;
      const aside = () => q('#page').classList.contains('er-dockoff');
      const docked = bot.offsetHeight > 40 && atFoot() && !aside();
      window.scrollTo(0, 900);
      const wentOff = await until(() => aside(), 2000);
      window.scrollTo(0, 700);
      const cameBack = await until(() => !aside(), 2000);
      await wait(400);
      const footAgain = atFoot() && getComputedStyle(bot).opacity === '1';
      // it comes back at the end of the page, and stands on the edge there as well
      window.scrollTo(0, root.scrollHeight);
      await until(() => !aside(), 2000);
      await wait(400);
      const footLast = !aside() && atFoot();
      window.scrollTo(0, 700);
      await wait(100);
      window.scrollTo(0, 1300);
      await until(() => aside(), 2000);
      ER.go({area: 'coaching', part: ''});
      await wait(200);
      const fresh = !aside();
      shell.style.maxWidth = '';
      window.scrollTo(0, 0);
      await wait(300);
      check('areas: the phone dock stays at the foot, steps aside going down and returns going up', docked && !!wentOff && !!cameBack && footAgain && footLast && fresh,
        'docked ' + docked + ', aside ' + !!wentOff + ', back ' + !!cameBack + ', at the foot ' + footAgain + ', at the end ' + footLast + ', shown in a new area ' + fresh);
      ER.go({area: 'overview', part: ''});
      await wait(60);
    }

    // 2a'. the plan's items: each one is on the page once, under its own key, and in the group its status says: still to
    // work on (working or no target yet), or already working (reached). A plan of no item is the zero-item note instead.
    {
      ER.go({area: 'coaching', part: ''});
      await wait(200);
      const had = dash.data('ai_plan');
      dash.setData('ai_plan', []);       // the AI's own items lead the list whatever their status: leave them out here
      await wait(200);
      const items = planItems();
      if (!items.length) skip('plan: every item is on the page under its key, in the group its status says', 'the plan has no item');
      else {
        const wrong = [];
        for (const r of items) {
          const li = qa('#plan-' + CSS.escape(r.key));
          if (li.length !== 1) wrong.push(r.key + ': ' + li.length + ' elements');
          else if (!li[0].closest(r.status === 'reached' ? '#plan-keep' : '#plan-items')) wrong.push(r.key + ': in the wrong group for ' + r.status);
        }
        const all = qa('#plan-items > li.er-pitem:not(.er-pfree), #plan-keep > li.er-pitem');
        check('plan: every item is on the page under its key, in the group its status says', !wrong.length && all.length === items.length,
          items.length + ' items, ' + all.length + ' on the page' + (wrong.length ? '; ' + wrong.join('; ') : ''));
      }
      if (had.status === 'ok') dash.setData('ai_plan', had.data);
      await wait(100);
      ER.go({area: 'overview', part: ''});
      await wait(60);
    }

    // 2b. plan history: every item has a square for each session at the plan's level, as the plan stood after it
    {
      const hist = await until(() => ER.planHistory()), rows = qa('[data-draw="plan-history"] .er-phitem');
      const prog = ER.rows('plan_progress') || [];
      if (!hist || !hist.length) skip('plan history: a square a session, as the plan stood', 'the plan has no item');
      else {
        const square = rows.length === hist.length && hist.every((h, i) => h.cells.length === hist[0].cells.length
          && rows[i].querySelectorAll('.er-phstrip i').length === h.cells.length && rows[i].querySelectorAll('.er-phstrip i.s1').length === h.on
          && rows[i].querySelector('.er-phhead a').getAttribute('href') === '#plan-' + h.r.key
          // an item that joined the plan says when in words; one never on it says so only to screen readers (its tag and squares show it)
          && (h.runs.length ? !!rows[i].querySelector('p') && rows[i].querySelector('p').textContent.trim().length > 10
            : !rows[i].querySelector('p') && rows[i].querySelector('.er-phstrip').getAttribute('aria-label').length > 10));
        const agree = hist.every((h) => {
          const g = prog.find((x) => x.key === h.r.key), first = h.runs[0];
          return g && g.states === h.cells.map((c) => c.state).join('') && (first ? g.ever === 1 && h.cells[first.from].session === g.session : g.ever === 0);
        });
        check('plan history: a square a session, as the plan stood', square && agree, hist.length + ' items, ' + (hist[0] ? hist[0].cells.length : 0) + ' sessions' + (square ? '' : '; squares off') + (agree ? '' : '; not the plan progress'));
      }
    }

    // 2c. less to read (2026-12-01): an item already working is one line with the rest folded, its chart drawn when the
    // fold opens, and no item says there is nothing to compare; an empty card of What works is left out and named in one
    // line; the session notes leave out what the match list says; the Overview's top item shows its drill and target;
    // the Shot explorer shows one view at a time, Side by side first, and a way into another view picks it
    {
      ER.go({area: 'coaching', part: ''});
      await wait(200);
      const keep = qa('#plan-keep .er-pitem'), trendRows = ER.rows('plan_trend') || [];
      const folded = keep.every((li) => li.classList.contains('er-pshort') && li.querySelector('.er-pline')
        && li.querySelector('details.er-more') && !li.querySelector('details.er-more').open && !li.querySelector('.er-ptrend svg'));
      // (2026-12-11) a trend of three sessions or more is drawn when the fold opens; in place of one of fewer, a note says
      // why there is no chart (a session counts once it had the window's trendTries of these balls)
      let drawn = true, left = true;
      const nOf = (li) => trendRows.filter((r) => 'plan-' + r.item === li.id && r.value != null).length;
      const noChart = (li) => {
        const n = li.querySelector('.er-ptrend.er-pnochart');
        return !!n && /^No chart yet: a session is a point on the chart once it had \d+ or more/.test(n.textContent) && !li.querySelector('.er-ptrend svg');
      };
      const k0 = keep.find((li) => nOf(li) >= 3), k1 = keep.find((li) => nOf(li) < 3);
      for (const [li, full] of [[k0, true], [k1, false]]) {
        if (!li) continue;
        const d = li.querySelector('details.er-more');
        d.open = true;
        if (full) drawn = !!(await until(() => li.querySelector('.er-ptrend svg'), 3000));
        else left = !!(await until(() => noChart(li), 3000));
        d.open = false;
      }
      const quiet = !/nothing to compare yet|so there is nothing to follow/.test(q('#plan').innerText);
      if (!keep.length) skip('coaching: an item already working is one line, its chart drawn when opened', 'no item is already working');
      else check('coaching: an item already working is one line, its chart drawn when opened', folded && drawn && left,
        keep.length + ' already working' + (folded ? '' : '; not folded') + (drawn ? '' : '; chart not drawn') + (left ? '' : '; under three sessions, and no note saying why'));
      check('coaching: no item says there is nothing to compare', quiet, quiet ? '' : 'says nothing to compare');

      // a chart for an item still to work on: a point for each session it has a number in (three or more), or a note
      // saying why there is none (fewer, none included: a rare kind of ball may never come often enough in one session)
      const lis = qa('#plan-items > li.er-pitem:not(.er-pfree)');
      if (!lis.length) skip('plan trend: each item still to work on has a point for each session it has a number in', 'no item is still to work on');
      else {
        const wrong = [];
        for (const li of lis) {
          const key = li.id.replace(/^plan-/, ''), n = trendRows.filter((r) => r.item === key && r.value != null).length;
          const svg = li.querySelector('.er-ptrend svg');
          if (n >= 3) {
            const pts = svg ? svg.querySelectorAll('.er-pt').length : -1;     // not the ring at the target, nor the one that follows the pointer
            if (pts !== n) wrong.push(key + ': ' + pts + ' points for ' + n + ' sessions');
          } else if (!noChart(li)) wrong.push(key + ': ' + n + ' sessions, and no note saying why there is no chart');
        }
        check('plan trend: each item still to work on has a point for each session it has a number in', !wrong.length, lis.length + ' items' + (wrong.length ? '; ' + wrong.join('; ') : ''));
      }

      const cards = ['works-serves', 'works-strokes', 'works-patterns', 'works-place'].map((id) => q('#' + id));
      const out = cards.filter((c) => c.hidden), note = q('[data-draw="wk-note"]').innerText;
      const named = out.length ? /Nothing stands out yet in:/.test(note) : !/Nothing stands out/.test(note);
      const full = cards.every((c) => c.hidden || c.querySelectorAll('.er-wk > li:not(.er-muted):not(.er-wkhead)').length > 0);
      check('what works: a card with nothing in it is left out and named in one line', named && full, out.length + ' of 4 left out');

      ER.go({area: 'review', part: 'sessions'});
      await wait(200);
      const sk = ER.sessionKey(), notes = (ER.rows('session_notes') || []).filter((r) => r.session === sk);
      const shown = qa('[data-draw="session-notes"] li').length, won = (ER.rows('matches') || []).some((m) => m.session === sk && m.result === 'Won');
      check('session report: the notes leave out the line the match list already says',
        shown === notes.filter((r) => !r.inList).length && (!won || notes.some((r) => r.inList)), shown + ' of ' + notes.length + ' notes shown');

      ER.go({area: 'overview', part: ''});
      await wait(200);
      const ov = q('[data-draw="ov-plan"]');
      // what it says follows the plan: the top item to work on, or every item working, or no item at all
      const its = planItems(), wn = planWin();
      // (the player's AI plan, when there is one, puts its own item on top even where it is already working)
      const aiTop = !ER.people() && (ER.rows('ai_plan') || []).some((a) => its.some((r) => r.key === a.key));
      const want = its.length ? (its.every((r) => r.status === 'reached') && !aiTop ? 'every item working' : 'the top item')
        : wn ? 'no item' : 'no matches at one level';
      const got = ov.querySelector('.er-pdrill') && ov.querySelector('.er-pline') ? 'the top item'
        : /Every item is as good/.test(ov.innerText) ? (its.length ? 'every item working' : 'no matches at one level')
          : /^No kind of ball stands out yet\./.test(ov.innerText.trim()) ? 'no item' : 'nothing';
      check('overview: the plan card shows the top item with its drill and number, or says why there is none', got === want, 'wants ' + want + ', shows ' + got);

      ER.go({area: 'shots', part: 'explorer'});
      await wait(300);
      const views = qa('#shots-find .er-sxlooks > [data-look]');
      const seen = () => views.filter((w) => !w.hidden && !w.classList.contains('er-sxoff'));
      const pressed = qa('#sx-look [aria-pressed="true"]');
      const startPair = seen().length === 1 && seen()[0].dataset.look === 'pair' && pressed.length === 1 && pressed[0].dataset.look === 'pair';
      const other = views.find((w) => !w.hidden && w.dataset.look !== 'pair');
      let picked = true;
      if (other) {
        ER.goto(other.querySelector('h4'));
        await wait(300);
        picked = seen().length === 1 && seen()[0] === other && q('#sx-look [data-look="' + other.dataset.look + '"]').getAttribute('aria-pressed') === 'true';
      }
      const buttons = qa('#sx-look [data-look]').every((b) => b.hidden === !!q('#shots-find .er-sxlooks > [data-look="' + b.dataset.look + '"]').hidden);
      ER.sxLook('pair');
      await wait(100);
      const back = seen().length === 1 && seen()[0].dataset.look === 'pair';
      check('shot explorer: one view at a time, Side by side first, and a way into a view picks it', startPair && picked && buttons && back,
        (startPair ? '' : 'not Side by side at first; ') + (picked ? '' : 'a way in did not pick its view; ') + (buttons ? '' : 'buttons off; ') + views.length + ' views');
      ER.go({area: 'overview', part: ''});
      await wait(60);
    }

    // 2d. a finding that finds no clear difference comes after the others as its headline alone, its bars folded with
    // its sentence; the Overview's top three put the clear ones first the same way
    {
      ER.go({area: 'tactics', part: ''});
      await wait(200);
      const rows = (ER.rows('findings') || []).filter((r) => r.key !== 'main').sort((a, b) => a.rank - b.rank);
      const cards = qa('[data-draw="findings"] article.er-key');
      const shape = (list, arts) => arts.length === list.length && arts.every((a, i) => {
        const short = a.classList.contains('er-kshort'), loose = a.querySelectorAll(':scope > .er-kfig').length;
        return short === !!list[i].flat && (short ? loose === 0 && !!a.querySelector('details.er-more .er-kfig') : true);
      });
      const order = rows.every((r, i) => !i || !rows[i - 1].flat || r.flat);
      ER.go({area: 'overview', part: ''});
      await wait(200);
      const ov = qa('[data-draw="ov-findings"] article.er-key');
      const flat = rows.filter((r) => r.flat).length;
      check('findings: one with no clear difference comes last as its headline alone, in Tactics and the Overview',
        order && shape(rows, cards) && shape(rows.slice(0, 3), ov), rows.length + ' findings, ' + flat + ' with no clear difference');
    }

    // 2e. each plan item, still to work on or already working, carries the game's ball machine preset for its ball
    // (plan_machine: one row for each item, joined by the item's key): its kind of spin and share, the numbers as in the
    // data. An item with no row has no table, no Train this, and says why in a line.
    {
      ER.go({area: 'coaching', part: ''});
      await wait(200);
      const plan = planItems();
      let bad = '', withRow = 0, without = 0;
      qa('#plan-items .er-pitem, #plan-keep .er-pitem').forEach((li) => {
        const key = li.id.replace(/^plan-/, ''), r = plan.find((x) => x.key === key), m = r && presetOf(r);
        const fold = [...li.querySelectorAll('details.er-more')].find((d) => d.querySelector('.er-bm')), drill = li.querySelector('.er-pdrill');
        if (drill && /Train this picks it for the ball machine/.test(drill.textContent) !== !!m) bad += ' ' + key + ': its drill and Train this';
        if (!m) {
          without += 1;
          const note = li.querySelector('.er-pnopreset');
          if (fold) bad += ' ' + key + ': a table and no data';
          else if (!note || !/fewer than 20 of its balls have ball machine settings/.test(note.textContent)) bad += ' ' + key + ': no reason given';
          if (li.querySelector('[data-train]')) bad += ' ' + key + ': Train this and no preset';
          return;
        }
        if (!fold) {
          bad += ' ' + key + ': no table';
          return;
        }
        withRow += 1;
        const cols = fold.querySelectorAll('.er-bm thead th').length - 1;
        const num = (sel) => [...fold.querySelectorAll(sel)].map((e) => Number(e.textContent.replace('−', '-')));
        const speed = num('.er-bm [data-field="speed"]'), tb = num('.er-bm [data-field="tb"]');
        if (cols !== 1 || speed.length !== (m.speed || m.speedSpread ? 1 : 0) || speed.some((v) => Math.abs(v - m.speed) > 0.006)
          || tb.length !== (m.tb || m.tbSpread ? 1 : 0) || tb.some((v) => Math.abs(v - m.tb) > 0.06)) bad += ' ' + key + ': numbers';
      });
      // a page drawn from data that v2.1.0 or older built has the words on Train this in the drill already
      const told = 'Train this picks it for the ball machine.', drills = () => qa('#plan-items .er-pdrill').map((d) => d.textContent.split(told).length - 1), once = drills();
      if (once.includes(1)) {
        const rows = ER.rows('plan');
        dash.setData('plan', rows.map((r) => (presetOf(r) ? Object.assign({}, r, {drill: r.drill + ' ' + told}) : r)));
        await wait(200);
        if (drills().join() !== once.join()) bad += ' older data: said ' + drills().join() + ' times';
        dash.setData('plan', rows);
        await wait(200);
      }
      if (!plan.length) skip('coaching: each plan item has its ball machine preset as in the data, or says why it has none', 'the plan has no item');
      else check('coaching: each plan item has its ball machine preset as in the data, or says why it has none', !bad,
        withRow + ' with a preset, ' + without + ' without' + bad);
    }

    // 2f. Ball machine manager: one set of picks for Train this on the plan and the list under it. Every item with a
    // preset has both, and the list has no other row; the ones still to work on start picked; a tick in either shows in
    // the other and in the summary; See its settings opens the item's settings. Then the coaching brief has its own section.
    {
      ER.go({area: 'coaching', part: ''});
      await wait(200);
      const plan = planItems();
      let fresh = true;
      try {
        fresh = localStorage.getItem('elevendash.train') === null;
      } catch (e) {
        // no storage: the picks start as the plan says all the same
      }
      const withSet = plan.filter((r) => presetOf(r));
      const ticks = (key) => qa('[data-train="' + key + '"]');
      const on = (key) => ticks(key).map((b) => b.getAttribute('aria-pressed'));
      let bad = '';
      withSet.forEach((r) => {
        const head = q('#plan-' + r.key + ' .er-phead .er-train'), row = q('#ballmachine .er-bmtick[data-train="' + r.key + '"]');
        if (!head || !row) bad += ' ' + r.key + ': no tick';
        else if (!row.querySelector('.er-bmwhat').textContent.includes(ER.F.pct(presetOf(r).share))) bad += ' ' + r.key + ': not its preset';
      });
      plan.filter((r) => !withSet.includes(r)).forEach((r) => {
        if (ticks(r.key).length) bad += ' ' + r.key + ': a tick and no preset';
      });
      const isCombo = (b) => b.dataset.train.startsWith('C-');
      const listed = qa('#ballmachine .er-bmtick').filter((b) => !isCombo(b)).length;
      if (listed !== withSet.length) bad += ' ' + listed + ' rows for ' + withSet.length + ' items with a preset';
      // the combos (plan_combos with their two presets): a row each after the plan's, none picked at first; a tick adds the
      // combo's key and its two presets to the picks, and a second takes them off again
      const combos = (ER.people() ? [] : ER.rows('plan_combos') || []).filter((c) => (ER.rows('plan_machine') || []).filter((m) => m.item === c.key).length === 2);
      const comboRows = qa('#ballmachine .er-bmtick').filter(isCombo);
      let comboOk = comboRows.length === combos.length && (!fresh || comboRows.every((b) => b.getAttribute('aria-pressed') === 'false'));
      if (combos.length) {
        const c = combos[0], n0 = ER.train().presets;
        q('#ballmachine .er-bmtick[data-train="' + c.key + '"]').click();
        await wait(60);
        comboOk = comboOk && ER.train().keys.includes(c.key) && ER.train().presets === n0 + 2;
        q('#ballmachine .er-bmtick[data-train="' + c.key + '"]').click();
        await wait(60);
        comboOk = comboOk && !ER.train().keys.includes(c.key) && ER.train().presets === n0;
      }
      check('ball machine training: each combo has a row after the plan\'s, picked only when ticked, as its two presets', comboOk,
        comboRows.length + ' rows for ' + combos.length + ' combos');
      const keepOf = (r) => r.status === 'reached';
      const aiK = new Set((ER.people() ? [] : ER.rows('ai_plan') || []).map((a) => a.key).filter((k) => withSet.some((r) => r.key === k)));
      const startOk = !fresh || withSet.every((r) => on(r.key).every((v) => v === String(aiK.size ? aiK.has(r.key) : !keepOf(r))));
      const t = withSet.find(keepOf) || withSet[0];
      let synced = true, summed = true, back = true, opened = true;
      if (t) {
        const was = on(t.key)[0], sum0 = q('#bm-sum').textContent;
        q('#ballmachine .er-bmtick[data-train="' + t.key + '"]').click();
        await wait(60);
        synced = on(t.key).every((v) => v !== was) && ER.train().keys.includes(t.key) === (was === 'false');
        summed = q('#bm-sum').textContent !== sum0;
        q('#plan-' + t.key + ' .er-train').click();
        await wait(60);
        back = on(t.key).every((v) => v === was) && q('#bm-sum').textContent === sum0;
        [...q('#ballmachine .er-bmtick[data-train="' + t.key + '"]').parentNode.querySelectorAll('.er-bmgo')].forEach((b) => b.click());
        const fold = await until(() => [...q('#plan-' + t.key).querySelectorAll('details.er-more')].find((d) => d.open && d.querySelector('.er-bm')), 2000);
        opened = !!fold;
        if (fold) fold.open = false;
        try {
          if (fresh) localStorage.removeItem('elevendash.train');
        } catch (e) {
          // nothing kept
        }
      }
      const trainName = 'ball machine training: Train this and the list are one set of picks, those still to work on picked first';
      if (!withSet.length) {
        skip(trainName, plan.length ? 'no item has a ball machine preset' : 'the plan has no item');
        // with nothing to put on the machine the section says so plainly, and nothing in it can be ticked
        const note = plan.length ? /No item of the plan has a ball machine preset yet/ : /The plan has no item yet/;
        check('ball machine training: with nothing to put on the machine the section says so in a plain note', note.test(q('#ballmachine').innerText) && !bad && !qa('[data-train]').filter((b) => !isCombo(b)).length,
          q('#ballmachine').innerText.slice(0, 200) + bad);
      } else check(trainName, !bad && startOk && synced && summed && back && opened,
        withSet.length + ' items' + bad + (startOk ? '' : '; start picks off') + (synced ? '' : '; not in step') + (summed ? '' : '; summary did not change')
          + (back ? '' : '; did not go back') + (opened ? '' : '; settings not opened'));
      const order = [...q('#plan').parentNode.children].filter((e) => e.matches('section')).map((e) => e.id);
      const placed = order.indexOf('ballmachine') === order.indexOf('plan') + 1 && order.indexOf('brief') === order.indexOf('ballmachine') + 1;
      check('coaching: the ball machine section and then the brief follow the plan', placed, placed ? '' : 'sections in order ' + order.join(','));
      const noapp = q('#bm-noapp'), bnoapp = q('#brief-noapp');
      check('coaching brief: its own section after the ball machine, saying where it is made without the app',
        seen(q('#brief h2')) && seen(noapp) && seen(bnoapp) && q('#bm-act').children.length === 0, q('#brief h2') ? q('#brief h2').innerText : 'no heading');
      ER.go({area: 'overview', part: ''});
      await wait(60);
    }

    // 3. point replays: only the month of the match on screen is unpacked, and its court draws
    const months = lazy().length;
    check('the court draws', await until(() => q('#chart-replay svg')));
    check('a point is on the table', await until(shown), shown());
    if (months) check('only one month of replays is unpacked', unpacked() === 1, unpacked() + ' of ' + months);
    {
      // the keyboard can pick a shot, and the seek bar says which shot it is at
      const said = await until(() => q('#replay-seek') && q('#replay-seek').getAttribute('aria-valuetext'), 3000);
      const who = qa('.er-rwho');
      check('replay: each shot is a button and the seek bar says which shot', who.length > 1 && who.every((b) => b.tagName === 'BUTTON') && /\d/.test(said || ''),
        who.length + ' shots, ' + said);
    }

    // 3b. the player's AI plan (ai_plan): its cues, drills and targets sit on the matching plan items, Add to game
    // picks them by default, and with the plan gone everything is as before. One is made here; the page's own (the
    // player's, on real data) is put back after. After the replays, as the online side unpacks a month of its own.
    {
      const had = dash.data('ai_plan'), area0 = ER.area(), part0 = ER.part();
      dash.setData('ai_plan', []);
      await wait(150);
      const plan = planItems(), win = planWin();
      const can = plan.filter((r) => presetOf(r));
      const order0 = () => qa('#plan-items > li, #plan-keep > li').map((e) => e.id).join(',');
      const ids0 = order0();
      if (can.length >= 2 && !ER.people()) {
        const was = (() => {
          try {
            return localStorage.getItem('elevendash.train');
          } catch (e) {
            return null;
          }
        })();
        const setTrain = (v) => {
          try {
            if (v == null) localStorage.removeItem('elevendash.train');
            else localStorage.setItem('elevendash.train', v);
          } catch (e) {
            // no storage
          }
        };
        const pickTwo = can.length > 3 ? [can[0], can[3]] : [can[0], can[1]];
        const rowFor = (r, i) => ({
          plan: 'R2', created: '2026-12-02 15:32:05', brief: 'brief-test', level: win.level, ok: true, n: i + 1, item: 'P' + (i + 1), key: r.key,
          item_title: ER.tx(r, 'title'), title: 'AI title ' + i, summary: 'sum',
          seen: ['Seen one ' + i + '.', 'Seen two ' + i + '.', 'Seen three ' + i + '.'],
          cues: JSON.stringify([{cue: 'Cue number ' + i + '. Then the rest ' + i + '.', why: 'because ' + i}]),
          drills: JSON.stringify([{name: 'Drill ' + i, setup: 'set up ' + i, sets: '3 sets', success: '8 of 10', preset: 'P' + r.rank + '-' + String(presetOf(r).kind).replace(/ /g, ''),
            preset_key: r.key, preset_kind: String(presetOf(r).kind).replace(/ /g, ''), progression: ['first step', 'second step']}]),
          targets: JSON.stringify([{metric: i === 0 ? r.key : 'm', label: 'Target label ' + i, then_pct: 60, then_tries: 40, target_pct: 70, min_tries: 30, after_pct: 65, after_tries: 10,
            lower_is_better: false, by: '', status: 'too few tries yet'}]),
        });
        // the AI lists them in plan order, the second one first in the array to check the order comes from n
        const rows = pickTwo.map(rowFor);
        const keys = pickTwo.map((r) => r.key);
        const before = (setTrain(null), ER.train().keys.join(','));
        ER.go({area: 'coaching', part: ''});
        dash.setData('ai_plan', rows.slice().reverse());
        const drawn2 = await until(() => keys.every((k) => q('#plan-' + k + ' .er-paicoach')), 4000);
        await wait(100);
        const has = keys.every((k) => {
          const li = q('#plan-' + k), c = li && li.querySelector('.er-paicoach');
          return li && li.classList.contains('er-pai') && c && c.textContent.includes('Cue number') && c.textContent.includes('first step') && li.querySelector('.er-ptag.ai') && li.querySelector('.er-paiview')
            && [...c.querySelectorAll('.er-paichip')].some((e) => /preset/.test(e.textContent))
            && !li.closest('#plan-keep');
        });
        const lead = qa('#plan-items > li').slice(0, 2).map((e) => e.id.replace('plan-', ''));
        const first = lead.join(',') === keys.join(',');
        const t0 = q('#plan-' + keys[0] + ' .er-pnow');
        const aiT = !!t0 && t0.textContent.includes('Target ' + ER.F.pct(70));
        const line = q('#plan-ai');
        const lineOk = line && !line.hidden && seen(line) && line.textContent.includes('R2');
        setTrain(null);
        dash.setData('ai_plan', rows);
        await wait(150);
        const picked = ER.train().keys.join(',');
        const grouped = !!qa('#ballmachine .er-bmgroup .er-label').find((e) => e.textContent.includes('AI') && e.textContent.includes('R2'));
        check('coaching: the AI plan leads the Training plan with its cues, drills and targets, and Add to game picks them',
          drawn2 && has && first && lineOk && picked === keys.join(',') && grouped,
          'drawn=' + !!drawn2 + ' has=' + has + ' first=' + lead.join(',') + ' want=' + keys.join(',') + ' line=' + (line ? line.textContent.slice(0, 60) : 'none') + ' picks=' + picked + ' group=' + grouped);
        check('coaching: the AI target leads on an item whose own measure it targets', aiT, t0 ? t0.textContent.slice(0, 80) : 'none');
        let onlineOk = true, onlineNote = 'no online side';
        const side2 = q('#side');
        if (side2 && !side2.hidden) {
          q('[data-side="people"]').click();
          await until(() => q('.er-page').classList.contains('er-people'), 8000);
          await wait(400);
          onlineOk = qa('.er-paicoach').length === 0 && q('#plan-ai').hidden;
          onlineNote = 'online blocks ' + qa('.er-paicoach').length;
          q('[data-side="ai"]').click();
          await until(() => !q('.er-page').classList.contains('er-people'), 8000);
          await wait(400);
          check('coaching: no AI plan on the online side', onlineOk, onlineNote);
        }
        dash.setData('ai_plan', []);
        await wait(250);
        setTrain(null);
        const gone = qa('.er-paicoach').length === 0 && q('#plan-ai').hidden && qa('#plan .er-pai').length === 0 && order0() === ids0;
        const back2 = ER.train().keys.join(',') === before;
        check('coaching: with the AI plan gone the items and the default picks are as before', gone && back2,
          'blocks ' + qa('.er-paicoach').length + ', order ' + (order0() === ids0) + ', line hidden ' + q('#plan-ai').hidden + ', picks ' + ER.train().keys.join(',') + ' was ' + before);
        setTrain(was);
      } else {
        const why = ER.people() ? 'the page is on the online side' : 'the plan has ' + can.length + ' item' + (can.length === 1 ? '' : 's') + ' with a ball machine preset, two are needed';
        skip('coaching: the AI plan leads the Training plan with its cues, drills and targets, and Add to game picks them', why);
        skip('coaching: the AI target leads on an item whose own measure it targets', why);
        skip('coaching: no AI plan on the online side', why);
        skip('coaching: with the AI plan gone the items and the default picks are as before', why);
      }
      if (had.status === 'ok') dash.setData('ai_plan', had.data);
      ER.go({area: area0, part: part0});
      await wait(150);
    }

    // 3c. a plan of no item is a state of its own, not an error: the Training plan says why in plain words, the keep-it-up
    // group, the history and the ball machine each say or hide what they cannot show, and nothing throws. The window row
    // says how many kinds of ball were compared. Made here by emptying the items and patching the count (the page's own
    // are put back after); a file whose plan really holds no item is read as built as well.
    {
      const name = 'plan with no item, or no window row: the Training plan says why, in plain words, and nothing throws';
      const SAYS = {
        0: 'No kind of ball stands out yet. A kind needs 30 balls to be compared with your other balls that came just as fast, and none has that many yet.',
        1: 'No kind of ball stands out yet. 1 kind of ball was compared with your other balls that came just as fast, and it is not clearly worse.',
        3: 'No kind of ball stands out yet. 3 kinds of ball were compared with your other balls that came just as fast, and none is clearly worse.',
      };
      const area0 = ER.area(), part0 = ER.part(), win = planWin();
      const hadPlan = dash.data('plan'), hadWin = dash.data('plan_window');
      const errors = () => errs.length + (window.__errors || []).length;
      const readOut = () => {
        const text = (sel) => (q(sel) ? q(sel).textContent.trim() : '');
        return {
          items: text('#plan-items'), keepItems: qa('#plan-keep .er-pitem').length, keepText: text('#plan-keep'),
          keepHead: q('#plan-keephead') ? q('#plan-keephead').hidden : null, cells: qa('[data-draw="plan-lead"] > div').length,
          two: !!q('[data-draw="plan-lead"]') && q('[data-draw="plan-lead"]').classList.contains('er-two'),
          overview: text('[data-draw="ov-plan"]'), history: text('[data-draw="plan-history"]'), machine: text('[data-draw="machine-pick"]'),
          ticks: qa('[data-train]').filter((b) => !b.dataset.train.startsWith('C-')).length, /* a combo needs no item */ fails: qa('.er-fail').length, elements: qa('#plan-items > li.er-pitem').length,
        };
      };
      if (!win || hadPlan.status !== 'ok' || hadWin.status !== 'ok') skip(name, win ? 'the plan is not plain data in this file' : 'the page has no window row (no matches at one level yet)');
      else {
        const e0 = errors(), bad = [];
        try {
          if (!planItems().length) {
            ER.go({area: 'coaching', part: ''});
            await wait(200);
            const o = readOut(), want = win.kindsRated === 0 ? SAYS[0] : win.kindsRated === 1 ? SAYS[1] : SAYS[3].replace('3 kinds', win.kindsRated + ' kinds');
            if (o.items !== want) bad.push('as built it says "' + o.items.slice(0, 80) + '"');
          }
          ER.go({area: 'coaching', part: ''});
          dash.setData('plan', []);
          for (const n of [0, 1, 3]) {
            dash.setData('plan_window', [Object.assign({}, win, {kindsRated: n, small: 0})]);
            await wait(350);
            const o = readOut(), at = 'kinds rated ' + n + ': ';
            if (o.items !== SAYS[n]) bad.push(at + 'the plan says "' + o.items.slice(0, 80) + '"');
            if (o.elements || o.keepItems || o.keepText) bad.push(at + 'an item or a keep-it-up line');
            if (o.keepHead !== true) bad.push(at + 'the keep-it-up head shows');
            if (o.cells !== 2 || !o.two) bad.push(at + o.cells + ' cells in the lead');
            if (o.overview !== SAYS[n]) bad.push(at + 'the overview says "' + o.overview.slice(0, 60) + '"');
            if (!/no item on the plan yet/i.test(o.history)) bad.push(at + 'the history says "' + o.history.slice(0, 60) + '"');
            if (!/The plan has no item yet/.test(o.machine) || o.ticks) bad.push(at + 'the ball machine says "' + o.machine.slice(0, 60) + '"');
            if (/\bAI\b|[Ll]evel/.test(o.items + o.overview + o.history + o.machine.replace(/At level \d+/g, ''))) bad.push(at + 'a note names the AI or a level');
            if (o.fails) bad.push(at + 'something failed to load');
          }
          // a plan whose clear kinds are all worth too little says so, and names them without "Also"
          dash.setData('plan_window', [Object.assign({}, win, {kindsRated: 3, small: 1, items: 0})]);
          await wait(350);
          {
            const o = readOut(), at = 'only small kinds: ', note = q('[data-draw="plan-small"]');
            if (!o.items.startsWith('No kind of ball is worth a place on the plan yet') || o.overview !== o.items) bad.push(at + 'the plan says "' + o.items.slice(0, 80) + '"');
            if (note && !note.hidden && /^Also/.test(note.textContent)) bad.push(at + 'the note starts with Also');
          }
          // no window row either (no matches at one level yet): the page keeps what it showed before, and nothing fails
          dash.setData('plan_window', []);
          await wait(350);
          {
            const o = readOut(), at = 'no window row: ';
            if (!/^Lately you play every item about as well as balls that came just as fast\./.test(o.items) || o.elements) bad.push(at + 'the plan says "' + o.items.slice(0, 60) + '"');
            if (!/^Nothing here yet/.test(o.keepText) || o.keepHead !== false) bad.push(at + 'the keep-it-up group says "' + o.keepText.slice(0, 40) + '"');
            if (o.cells) bad.push(at + o.cells + ' cells in the lead');
            if (!/^Lately you play every item about as well as balls that came just as fast\./.test(o.overview)) bad.push(at + 'the overview says "' + o.overview.slice(0, 60) + '"');
            if (!/No sessions to show yet/.test(o.history)) bad.push(at + 'the history says "' + o.history.slice(0, 60) + '"');
            if (!/^No item of the plan has a ball machine preset yet/.test(o.machine) || o.ticks) bad.push(at + 'the ball machine says "' + o.machine.slice(0, 60) + '"');
            if (o.fails) bad.push(at + 'something failed to load');
          }
        } catch (e) {
          bad.push('threw ' + e);
        } finally {
          dash.setData('plan_window', hadWin.data);
          dash.setData('plan', hadPlan.data);
          await wait(350);
        }
        const back = readOut(), items = (hadPlan.data || []).length;
        if (back.elements + back.keepItems !== items) bad.push('the items did not come back: ' + (back.elements + back.keepItems) + ' of ' + items);
        if (back.keepHead !== (items === 0)) bad.push('the keep-it-up head is ' + (back.keepHead ? 'hidden' : 'shown') + ' with ' + items + ' items');
        if (errors() !== e0) bad.push('errors: ' + errs.concat(window.__errors || []).slice(e0).join(' | ').slice(0, 200));
        check(name, !bad.length, bad.join('; ') || 'empty plan with kinds rated 0, 1 and 3, and with no window row');
      }
      ER.go({area: area0, part: part0});
      await wait(150);
    }

    // 3d. the plan's top line is a ladder of what the page lists: the points lost a match and the ball each ended on, the
    // part lost beyond the usual (the items' extra added up), what the plan wins back (their worth added up) and, when the
    // window has it, the wins that would bring; the kinds worth too little for the plan are named under the items. Read on
    // the page's own plan, then with the wins left out and with a made-up small list (the page's own are put back after).
    {
      const name = "plan's top line: a ladder of what the page lists, and the kinds worth little named under the items";
      const area0 = ER.area(), part0 = ER.part(), win = planWin(), items = planItems();
      const SMALL = ER.ds('plan_small'), WIN = ER.ds('plan_window');
      const hadSmall = dash.data(SMALL), hadWin = dash.data(WIN);
      const lead = () => qa('[data-draw="plan-lead"] > div').map((d) => d.textContent);
      const note = () => q('[data-draw="plan-small"]');
      if (!win || !items.length || hadSmall.status !== 'ok' || hadWin.status !== 'ok') skip(name, win ? 'the plan has no item in this file' : 'the page has no window row');
      else {
        const bad = [];
        try {
          ER.go({area: 'coaching', part: ''});
          await wait(250);
          const c = lead(), add = (f) => items.filter((r) => r.status === 'working').reduce((a, r) => a + Math.max(r[f], 0), 0);
          if (c.length !== 3) bad.push(c.length + ' cells');
          else {
            if (!c[0].startsWith('Points lost a match' + ER.fmt1(win.lostPerMatch) + 'of ' + ER.fmt1(win.recentPerMatch))) bad.push('first cell: ' + c[0].slice(0, 60));
            if (!c[1].startsWith('Beyond your usual' + ER.fmt1(win.beyond)) || Math.abs(win.beyond - add('extra')) > 0.06) bad.push('beyond: ' + win.beyond + ' against ' + add('extra').toFixed(2));
            if (!c[2].startsWith('The plan wins back+' + ER.fmt1(win.totalGain)) || Math.abs(win.totalGain - add('gain')) > 0.06) bad.push('worth: ' + c[2].slice(0, 60));
            if ((win.moreWins != null) !== c[2].includes('more wins in 100 matches')) bad.push('wins: ' + win.moreWins + ' / ' + c[2].slice(0, 120));
            // short: a label, a number and one line a cell, and every item's balls in one line
            if (c.some((t) => t.length > 140)) bad.push('a cell runs to ' + Math.max(...c.map((t) => t.length)) + ' characters');
            const fl = qa('#plan-items .er-pfacts');
            if (fl.length !== qa('#plan-items > li.er-pitem').length || fl.some((p) => !/more points lost than usual/.test(p.textContent))) bad.push(fl.length + ' fact lines');
            if (!(win.totalGain <= win.beyond + 0.05 && win.beyond <= win.lostPerMatch)) bad.push('the rungs do not step down');
          }
          const ends = ['lostServe', 'lostReturns', 'lostSlow', 'lostFast', 'lostChops', 'lostOther'].reduce((a, f) => a + win[f], 0);
          if (Math.abs(ends - win.lostPerMatch) > 0.35) bad.push('the endings add up to ' + ends.toFixed(1) + ', not ' + win.lostPerMatch);
          dash.setData(WIN, [Object.assign({}, win, {moreWins: null})]);
          dash.setData(SMALL, [{key: 'R-B-M-l-n', rank: 1, gain: 0.02, title: 'Returns of serves: middle, heavy backspin, long', short: 'Serve heavy backspin middle long'},
            {key: 'R-B-B-l-n', rank: 2, gain: 0.02, title: 'Returns of serves: backhand side, heavy backspin, long', short: 'Serve heavy backspin BH long'}]);
          await wait(350);
          if (lead()[2] && /more wins/.test(lead()[2])) bad.push('wins shown with none in the window');
          const one = note() && !note().hidden ? note().textContent : '';
          if (one !== 'Also worse, but worth under ' + win.minGain + ' points a match: Returns of serves: middle, heavy backspin, long; Returns of serves: backhand side, heavy backspin, long.') bad.push('the note says "' + one.slice(0, 200) + '"');
          dash.setData(SMALL, []);
          await wait(350);
          if (!note() || !note().hidden) bad.push('the note shows with no kind in it');
        } catch (e) {
          bad.push('threw ' + e);
        } finally {
          dash.setData(WIN, hadWin.data);
          dash.setData(SMALL, hadSmall.data);
          await wait(350);
        }
        if (note() && note().hidden !== !(hadSmall.data || []).length) bad.push('the note did not come back');
        check(name, !bad.length, bad.join('; ') || 'three short rungs that step down, the endings adding up, a fact line an item, and the note for two kinds and none');
      }
      ER.go({area: area0, part: part0});
      await wait(150);
    }

    // 3d2. kinds worse lately sit beside the plan, never in it: one muted line names them, and hides with no row, with no
    // dataset (a build made before they were found) and while they load, never printing "undefined". Rows are made up.
    {
      const name = "plan: a line beside the items names the kinds worse lately, and hides with no rows or no dataset";
      const area0 = ER.area(), part0 = ER.part(), LAT = ER.ds('plan_lately');
      const had = dash.data(LAT), items0 = q('#plan-items').textContent;
      const line = () => q('[data-draw="plan-lately"]');
      const say = () => line() && !line().hidden ? line().textContent : null;
      const bad = [];
      const realData = dash.data;
      try {
        ER.go({area: 'coaching', part: ''});
        await wait(250);
        dash.setData(LAT, [{key: 'R-B-M-l-n', rank: 1, gain: 0.2, rate: 30, usual: 18, title: 'Returns of serves: middle, heavy backspin, long', short: 'Serve heavy backspin middle long'},
          {key: 'R-B-B-l-n', rank: 2, gain: 0.1, rate: 25, usual: 15, title: 'Returns of serves: backhand side, heavy backspin, long', short: 'Serve heavy backspin BH long'}]);
        await wait(350);
        const want = 'Lately worse than balls just as fast, not yet over all your matches: Returns of serves: middle, heavy backspin, long; Returns of serves: backhand side, heavy backspin, long.';
        if (say() !== want) bad.push('with two kinds: "' + String(say()).slice(0, 200) + '"');
        if (q('#plan-items').textContent !== items0) bad.push('the plan changed with the kinds');
        dash.setData(LAT, []);
        await wait(350);
        if (say() !== null) bad.push('shown with no row');
        for (const status of ['missing', 'loading']) {
          dash.setData(LAT, [{key: 'R-B-M-l-n', rank: 1, gain: 0.2, rate: 30, usual: 18, title: 'x', short: 'Serve heavy backspin middle long'}]);
          await wait(350);
          dash.data = (id) => id === LAT ? {status, data: []} : realData.call(dash, id);
          dash.draw('plan-lately');
          await wait(100);
          if (say() !== null || /undefined/.test(line() ? line().textContent : '')) bad.push('shown for a dataset that is ' + status + ': "' + String(say()).slice(0, 100) + '"');
          dash.data = realData;
        }
      } catch (e) {
        bad.push('threw ' + e);
      } finally {
        dash.data = realData;
        dash.setData(LAT, had.data || []);
        await wait(350);
      }
      check(name, !bad.length, bad.join('; ') || 'the two names in one line, hidden with no row, with no dataset and while loading');
      ER.go({area: area0, part: part0});
      await wait(150);
    }

    // 3e. your own serve is on no item: a line under the items says so, with the points a match its faults cost when
    // there are any, and hides when the build has no such number. Read on the page's own window, then with made-up numbers.
    {
      const name = "plan: a line under the items says the serve is not on it, with what its faults cost";
      const area0 = ER.area(), part0 = ER.part(), win = planWin(), WIN = ER.ds('plan_window');
      const hadWin = dash.data(WIN);
      const line = () => q('[data-draw="plan-serve"]');
      if (!win || hadWin.status !== 'ok') skip(name, 'the page has no window row');
      else {
        const bad = [];
        const say = () => line() && !line().hidden ? line().textContent : null;
        try {
          ER.go({area: 'coaching', part: ''});
          await wait(250);
          const cost = (n) => 'Your own serve is not on the plan: it compares balls that came at you.' + (n > 0 ? ' You lose ' + ER.fmt1(n) + ' points a match to serve faults.' : '');
          if (win.lostServe != null && say() !== cost(win.lostServe)) bad.push('own data says "' + String(say()).slice(0, 160) + '"');
          dash.setData(WIN, [Object.assign({}, win, {lostServe: 2.3})]);
          await wait(350);
          if (say() !== cost(2.3)) bad.push('with 2.3: "' + String(say()).slice(0, 160) + '"');
          dash.setData(WIN, [Object.assign({}, win, {lostServe: 0})]);
          await wait(350);
          if (say() !== cost(0)) bad.push('with none lost: "' + String(say()).slice(0, 160) + '"');
          const old = Object.assign({}, win);
          delete old.lostServe;
          dash.setData(WIN, [old]);
          await wait(350);
          if (line() && !line().hidden) bad.push('shown for a build without the number');
        } catch (e) {
          bad.push('threw ' + e);
        } finally {
          dash.setData(WIN, hadWin.data);
          await wait(350);
        }
        check(name, !bad.length, bad.join('; ') || 'the line with the number, without it at none lost, and hidden for a build without it');
      }
      ER.go({area: area0, part: part0});
      await wait(150);
    }

    // 4. shot explorer: each kind of ball's two buttons pick exactly its balls (its sidespin too); again on the online side
    q('#shots').scrollIntoView();
    await until(() => qa('.er-sxlist tbody tr').length);
    const kindsMatch = async () => {
    let groups = 0, sided = 0;
    const wrong = [];
    for (const scope of ['recent', 'all']) {
      const b = q(`#sx-scope [data-scope="${scope}"]`);
      if (!b) continue;
      b.click();
      await wait(120);
      const gs = ER.shots.groups();
      const lis = qa('.er-sxgroups > li:not(.er-muted)');
      if (lis.length !== gs.length) wrong.push(scope + ': ' + lis.length + ' rows for ' + gs.length + ' kinds');
      sided += gs.filter((g) => g.curve === 'bB' || g.curve === 'fF').length;
      for (let i = 0; i < Math.min(gs.length, lis.length); i++) {
        lis[i].querySelectorAll('button')[0].click();
        await wait(40);
        const c = ER.shots.chosen();
        const failed = c.base.filter((r) => !r.ok).length;
        const a = c.base.length === gs[i].balls && failed === gs[i].ballsFailed && c.list.length === failed && c.list.every((r) => !r.ok);
        lis[i].querySelectorAll('button')[1].click();
        await wait(40);
        const c2 = ER.shots.chosen();
        const ok = a && c2.list.length === gs[i].balls - gs[i].ballsFailed && c2.list.every((r) => r.ok);
        groups += 1;
        if (!ok) wrong.push(scope + ' ' + (i + 1));
      }
    }
    q('#sx-clear').click();
    await wait(120);
    return {groups, sided, wrong};
    };
    {
      const k = await kindsMatch();
      check('shot explorer: kinds of ball match their filters', k.wrong.length === 0,
        k.groups + ' checked, ' + k.sided + ' by sidespin' + (k.wrong.length ? '; wrong: ' + k.wrong.join(', ') : ''));
    }
    {
      // Their stroke: chops and pushes on their own (any ball sent with backspin), and with Drive or loop every rally ball
      const sel = q('#sx-came'), role = q('#sx-role');
      if (!sel) {
        check('shot explorer: Their stroke picks chops and pushes, and with Drive or loop makes up every rally ball', false, 'no Their stroke filter');
      } else {
        const set = async (el, v) => { el.value = v; el.dispatchEvent(new Event('change')); await wait(60); };
        await set(role, 'A');
        const base0 = ER.shots.chosen().base, all = base0.length;
        const none = base0.filter((r) => r.inShot === '-').length;       // the log has no state after their hit: no stroke
        await set(sel, 'CP');
        const cp = ER.shots.chosen().base;
        const rows = qa('.er-sxlist tbody tr');
        const said = rows.length > 0 && rows.every((tr) => /Chop|Push/.test(tr.children[2].textContent));
        // a goal on the balls picked keeps the stroke too (else it would count every rally ball)
        const goalOpt = q('#goal-measure option[value="ball"]');
        const goal = !!goalOpt && /Chop or push/.test(goalOpt.textContent);
        await set(sel, 'DL');
        const rest = ER.shots.chosen().base;
        const opts = [...sel.options].map((o) => o.value).join(',');
        check('shot explorer: Their stroke picks chops and pushes, and with Drive or loop makes up every rally ball',
          opts === ',DL,D,L,CP' && cp.length > 0 && cp.every((r) => r.inShot === 'C' || r.inShot === 'P') && said && goal
          && rest.every((r) => !!r.inShot && 'DL'.includes(r.inShot)) && cp.length + rest.length + none === all,
          cp.length + ' chops and pushes + ' + rest.length + ' others + ' + none + ' not measured of ' + all + ' rally balls' + (said ? '' : '; the list does not say Chop or Push')
          + (goal ? '' : '; a goal on these balls leaves the stroke out'));
        q('#sx-clear').click();
        await wait(120);
      }
    }
    // 4b. after you attack: the lines add up, and a line lists exactly its attacks
    {
      const s0 = ER.shots.chosen(), c = ER.shots.attackSum(s0);
      const sums = c.out + c.backWon + c.backLost + c.miss === c.n && c.ok + c.nmiss + c.nx === c.back && c.n === s0.attacks.length;
      const fair = s0.attacks.every((a) => a.r.role !== 'S' && a.r.speed >= ER.defs().fast && 'DL'.includes(a.r.shot))
        && new Set(s0.attacks.map((a) => a.r.pt)).size === c.n;
      check('after you attack: the lines add up', sums && fair, c.n + ' points');
      const bars = qa('[data-draw="sx-attack"] .er-sxpick');
      if (c.n >= 5) {
        const k = ['out', 'backWon', 'backLost', 'miss'].findIndex((x) => c[x] > 0);
        const kind = ['out', 'backWon', 'backLost', 'miss'][k];
        bars[k].click();
        await wait(80);
        const l = ER.shots.chosen().list;
        const listed = bars.length === 4 && l.length === c[kind] && !q('#sx-only-wrap').hidden && ER.shots.state.only === kind;
        q('#sx-only-clear').click();
        await wait(80);
        const back = ER.shots.chosen().list.length === s0.base.length && q('#sx-only-wrap').hidden;
        check('after you attack: a line lists its attacks, and back', listed && back, kind + ' ' + c[kind]);
      } else {
        check('after you attack: a line lists its attacks, and back', q('#sx-attack-wrap').hidden, 'too few attacks: hidden');
      }
    }

    // 4b2. where your shots land: the parts add up, and a row lists exactly its shots
    {
      const s0 = ER.shots.chosen(), c = ER.shots.landSum(s0);
      const sum = (g, vs) => vs.reduce((a, v) => a + c.get(g + ':' + v).n, 0);
      const cells = ['L', 'M', 'R'].flatMap((x) => ['s', 'h', 'l'].map((d) => x + d));
      const adds = c.n === s0.lands.length && sum('cell', cells) === c.n && sum('dep', ['s', 'h', 'l']) === c.n && sum('col', ['L', 'M', 'R']) === c.n
        && sum('dir', ['x', 'd', 'm', 'c']) === c.n && s0.lands.every((r) => r.ok && r.role !== 'S' && r.lz > 0);
      check('where your shots land: the parts add up', adds, c.n + ' shots');
      const picks = qa('[data-draw="sx-land-rows"] .er-sxpick');
      if (c.n >= 5) {
        const i = picks.findIndex((b) => !b.disabled);
        picks[i].click();
        await wait(80);
        const only = ER.shots.state.only, [, g, v] = only.split(':');
        const l = ER.shots.chosen().list;
        const listed = picks.length === 10 && l.length === c.get(g + ':' + v).n && l.length > 0 && !q('#sx-only-wrap').hidden;
        q('#sx-only-clear').click();
        await wait(80);
        const back = ER.shots.chosen().list.length === s0.base.length && q('#sx-only-wrap').hidden;
        check('where your shots land: a row lists its shots, and back', listed && back, only + ' ' + l.length);
      } else {
        check('where your shots land: a row lists its shots, and back', q('#sx-land-wrap').hidden, 'too few shots: hidden');
      }
    }

    // 4b3. your speed, spin and timing: the bands add up, and a row lists exactly its shots
    {
      const s0 = ER.shots.chosen(), c = ER.shots.hitSum(s0);
      const sum = (g, vs) => vs.reduce((a, v) => a + c.get(g + ':' + v).n, 0);
      const cells = [0, 1, 2, 3, 4, 5].flatMap((x) => [0, 1, 2, 3].map((y) => '' + x + y));
      const unmeasured = s0.hits.filter((r) => r.kind === '-').length;       // no spin kind: in no cell of the map
      const adds = c.n === s0.hits.length && sum('spd', [0, 1, 2, 3, 4, 5]) === c.n && sum('cell', cells) === c.n - unmeasured && sum('rise', ['r', 'f']) <= c.n
        && sum('since', [0, 1, 2, 3, 4]) <= c.n && c.ok === s0.hits.filter((r) => r.ok).length && s0.hits.every((r) => r.shot !== 'X' && r.role !== 'S');
      check('speed, spin and timing: the bands add up', adds, c.n + ' shots');
      const picks = qa('[data-draw="sx-hit-rows"] .er-sxpick');
      if (c.n >= 5) {
        const i = picks.findIndex((b) => !b.disabled);
        picks[i].click();
        await wait(80);
        const only = ER.shots.state.only, [, g, v] = only.split(':');
        const l = ER.shots.chosen().list;
        const listed = picks.length === 13 && l.length === c.get(g + ':' + v).n && l.length > 0 && !q('#sx-only-wrap').hidden;
        q('#sx-only-clear').click();
        await wait(80);
        const back = ER.shots.chosen().list.length === s0.base.length && q('#sx-only-wrap').hidden;
        check('speed, spin and timing: a row lists its shots, and back', listed && back, only + ' ' + l.length);
      } else {
        check('speed, spin and timing: a row lists its shots, and back', q('#sx-hit-wrap').hidden, 'too few shots: hidden');
      }
    }

    // 4b4. these shots over time: every step holds all the shots, and a dot lists its shots
    {
      const s0 = ER.shots.chosen();
      let bad = '', seen = '';
      for (const step of ['month', 'week', 'session']) {
        q(`#sx-time-step [data-per="${step}"]`).click();
        await wait(60);
        const t = ER.shots.timeSum(ER.shots.chosen()), rows = t.rows;
        const adds = rows.reduce((a, c) => a + c.n, 0) === s0.base.length && rows.reduce((a, c) => a + c.ok, 0) === t.ok
          && rows.every((c, i) => !i || rows[i - 1].date <= c.date) && rows.every((c) => c.lo <= c.rate + 1e-9 && c.rate <= c.hi + 1e-9);
        // one period: no chart and no steps; two: the steps and the line, no chart (fewer than three points)
        const pressed = q('#sx-time-step [aria-pressed="true"]');
        const drawn = q('#sx-time-wrap').hidden === rows.length < 2 && qa('[data-draw="sx-time"] circle').length === (rows.length < 3 ? 0 : rows.length)
          && !!pressed && pressed.dataset.per === t.step;
        if (!adds || !drawn) bad += ' ' + step;
        seen += ' ' + rows.length;
      }
      check('over time: every step holds all the shots', !bad, 'dots:' + seen + (bad ? '; wrong:' + bad : ''));
      const t = ER.shots.timeSum(ER.shots.chosen());
      if (t.rows.length > 2) {
        qa('[data-draw="sx-time"] rect')[0].dispatchEvent(new MouseEvent('click', {bubbles: true}));
        await wait(80);
        const only = ER.shots.state.only, l = ER.shots.chosen().list;
        const listed = only === 'T:per:' + t.rows[0].key && l.length === t.rows[0].n && !q('#sx-only-wrap').hidden;
        q('#sx-only-clear').click();
        await wait(80);
        const back = ER.shots.chosen().list.length === s0.base.length && q('#sx-only-wrap').hidden;
        check('over time: a dot lists its shots, and back', listed && back, only + ' ' + l.length);
      } else {
        check('over time: a dot lists its shots, and back', q('#sx-time-wrap').hidden || q('[data-draw="sx-time"]').classList.contains('er-few'),
          t.rows.length + ' periods: no chart');
      }
    }

    // 4b5. side by side: a landed shot and a miss on two tables, their clocks tied at your contact
    {
      const pair = ER.replay.pair, list = pair.list();
      if (!list || !list.length) {
        check('side by side: two tables in step', q('#sx-pair-go').disabled, 'no pair to show here');
      } else {
        // the pair is open from the start: no click needed
        for (let i = 0; i < 40 && qa('[data-draw="sx-pair"] svg').length < 2 && !q('[data-draw="sx-pair"] p'); i += 1) await wait(150);
        const atStart = pair.state.on && q('#sx-pair-go').hidden;
        const p = pair.state, two = qa('[data-draw="sx-pair"] svg.er-r3d').length === 2 && p.sides.length === 2;
        let tied = false, fair = false;
        if (two) {
          q('#sx-pair-play').click();
          await wait(40);
          if (p.playing) q('#sx-pair-play').click();
          const seek = q('#sx-pair-seek');
          seek.value = String(Math.round(1000 * (0 - p.lo) / (p.hi - p.lo)));
          seek.dispatchEvent(new Event('input', {bubbles: true}));
          await wait(40);
          tied = p.sides.every((c) => Math.abs(c.t - c.hit) < 0.01 && c.from <= c.hit && c.hit < c.to && c.hits.length === 2 && c.hits[1].you && !c.hits[0].you);
          fair = p.sides[0].rec.ok && !p.sides[1].rec.ok && p.sides[0].rec !== p.sides[1].rec && !q('#sx-pair-ctl').hidden;
        }
        // Open this point brings up the shot's own match before its replay
        let opened = !two;
        if (two) {
          const want = p.sides[1].rec;
          qa('[data-draw="sx-pair"] .er-pairside button')[1].click();
          opened = !!(await until(() => ER.matchKey() === want.m.key && shown() === want.pt.key, 10000));
          if (ER.viewer && ER.viewer.isOpen()) ER.viewer.close();
          await wait(200);
        }
        q('#sx-pair-hide').click();
        await wait(60);
        const closed = !qa('[data-draw="sx-pair"] svg').length && q('#sx-pair-ctl').hidden && !q('#sx-pair-go').hidden;
        check('side by side: two tables in step', atStart && two && tied && fair && opened && closed, list.length + ' pairs' + (atStart ? '' : '; not open at the start') + (two ? '' : '; not drawn') + (tied ? '' : '; clocks apart') + (opened ? '' : '; its point did not open') + (closed ? '' : '; not closed'));
      }
    }

    {
      // spin kinds and sidespin are the build's (names.py): the page reads its numbers from the definitions dataset,
      // any backspin is light and heavy together, and sidespin is a filter of its own. After side by side: a filter
      // that picks nothing closes the pair of tables
      const set = async (el, v) => { el.value = v; el.dispatchEvent(new Event('change')); await wait(60); };
      const spin = q('#sx-spin'), curve = q('#sx-curve');
      const fromData = !!ER.defs && ER.defs() !== ER.DEFS_DEFAULT && ER.defs().version === 2;
      if (!spin || !curve) {
        check('shot explorer: spin kinds and sidespin come from the build', false, 'no spin or sidespin filter');
      } else {
        await set(spin, 'bB');
        const both = ER.shots.chosen().base;
        await set(spin, 'b');
        const light = ER.shots.chosen().base.length;
        await set(spin, 'B');
        const heavy = ER.shots.chosen().base.length;
        await set(spin, '');
        // the sidespin filter picks exactly the balls whose class says sidespin (the demo has some: test_build pins it;
        // the game's AI puts none on the ball, so on a player's AI side this can be 0)
        // light (lower case) and heavy (upper case) sidespin, by how far it bends the ball: the ball that came in your
        // view, and your own shot as you see it
        const base0 = ER.shots.chosen().base;
        const want = base0.filter((r) => 'bBfF'.includes(r.cls[4])).length, wantHeavy = base0.filter((r) => 'BF'.includes(r.cls[4])).length;
        const mine = q('#sx-mycurve'), wantMine = base0.filter((r) => 'LR'.includes(r.sk)).length;
        const copts = [...curve.options].map((o) => o.value).join(',');
        const mopts = mine ? [...mine.options].map((o) => o.value).join(',') : '';
        await set(curve, 'bBfF');
        const sided = ER.shots.chosen().base;
        await set(curve, 'BF');
        const heavySide = ER.shots.chosen().base.length;
        await set(curve, '');
        let mineHeavy = -1;
        if (mine) {
          await set(mine, 'LR');
          mineHeavy = ER.shots.chosen().base.filter((r) => 'LR'.includes(r.sk)).length === ER.shots.chosen().base.length
            ? ER.shots.chosen().base.length : -2;
          await set(mine, '');
        }
        check('shot explorer: spin kinds and sidespin come from the build',
          fromData && both.every((r) => 'bB'.includes(r.cls[0])) && light + heavy === both.length
          && copts === ',n,bBfF,bf,BF,bB,fF' && mopts === ',n,lrLR,lr,LR,lL,rR'
          && sided.every((r) => 'bBfF'.includes(r.cls[4])) && sided.length === want && heavySide === wantHeavy && mineHeavy === wantMine,
          `${both.length} backspin balls (${light} light, ${heavy} heavy), ${sided.length} of ${want} with sidespin (${heavySide} heavy), `
          + `${mineHeavy} of your shots with heavy sidespin` + (fromData ? '' : '; definitions not read from the data'));
        q('#sx-clear').click();
        await wait(120);
      }
    }


    // 4c. patterns that win points: every pattern holds its points, a row lists them, and the way back leads to the card
    {
      let bad = '', rowsSeen = 0, opened = false;
      for (const who of ['serve', 'recv']) {
        for (const steps of who === 'serve' ? [2, 3] : [2, 3, 4]) {
          q(`#pat-who [data-who="${who}"]`).click();
          q(`#pat-steps [data-steps="${steps}"]`).click();
          await wait(60);
          const s = ER.shots.patterns();
          const fair = s.who === who && s.steps === steps && s.n <= s.served && s.won <= s.n
            && s.rows.every((c) => c.n >= 10 && c.pts.length === c.n && c.pts.filter((o) => o.pt.won).length === c.won
              && c.key.split('|').length === steps && c.pts.every((o) => (o.pt.served === 'You') === (who === 'serve')))
            && s.ranked.every((c) => c.n >= 30) && s.rows.reduce((a, c) => a + c.n, 0) <= s.n;
          const trs = qa('.er-pat tbody tr');
          if (!fair || trs.length !== Math.min(10, s.rows.length)) bad += ` ${who}${steps}`;
          rowsSeen += s.rows.length;
          if (trs.length && !opened) {
            trs[0].click();
            await wait(80);
            const first = ER.shots.patterns().rows.find((c) => c.key === ER.shots.patState.open);
            const listed = first && !q('#pat-points-wrap').hidden && qa('[data-draw="pat-points"] tr').length === Math.min(25, first.n);
            q('#pat-close').click();
            await wait(60);
            if (!listed || !q('#pat-points-wrap').hidden) bad += ` list:${who}${steps}`;
            opened = true;
          }
        }
      }
      check('patterns: each holds its points, and a row lists them', !bad, rowsSeen + ' patterns' + (bad ? '; wrong:' + bad : ''));
    }

    // 4c2. what works for you: the lists hold only what the rules allow, and a line opens its card
    {
      const w = ER.shots.works();
      const fair = w.serves.length <= 3 && w.serves.every((c, i) => c.n >= 30 && c.won * w.serve.n > w.serve.won * c.n && (!i || w.serves[i - 1].lo >= c.lo))
        && w.strokes.length <= 6 && w.strokes.every((k) => k.best.n >= 20 && k.rest.n >= 20 && k.gap > 0)
        && w.pats.length === 2 && w.pats.every((p) => p.rows.length <= 3 && p.rows.every((c) => c.move > 0 && c.n >= 30))
        && w.place.every((c) => c.wonMove > 0) && w.pace.every((c) => c.wonMove > 0) && w.att.won <= w.att.n && w.att.rest.n >= 0;
      const lis = (n) => qa(`[data-draw="${n}"] > li`).length;
      const drawn = lis('wk-serves') === Math.max(1, w.serves.length) && lis('wk-strokes') === Math.max(1, w.strokes.length)
        && lis('wk-patterns') === w.pats.reduce((a, p) => a + 1 + Math.max(1, p.rows.length), 0) && lis('wk-place') >= 1 && !!q('[data-draw="wk-note"]').textContent;
      check('what works: the lists hold only what the rules allow', fair && drawn,
        [w.serves.length, w.strokes.length, w.pats[0].rows.length, w.pats[1].rows.length, w.place.length + w.pace.length].join(' '));
      const btn = q('[data-draw="wk-strokes"] button') || q('[data-draw="wk-place"] button');
      if (btn) {
        btn.click();
        await wait(80);
        const f = ER.shots.filters, opened = !f.shot && !f.out && !f.depth && !f.pace && ER.shots.chosen().base.length > 0;
        q('#sx-clear').click();
        await wait(80);
        check('what works: a line opens its card', opened && !ER.shots.state.only && !ER.shots.filters.level, 'filters set and cleared');
      } else {
        check('what works: a line opens its card', true, 'no line to open here');
      }
    }

    // 4d. then and now: each stretch is earlier matches at the same levels, and every measure has its row
    {
      const sel = q('#then-mode');
      let bad = '', seen = 0;
      for (const mode of ['weeks4', 'same', 'before']) {
        sel.value = mode;
        sel.dispatchEvent(new Event('change'));
        await wait(60);
        const t = ER.thenNow(), a = t.a;
        if (!a.n) continue;
        const first = a.rows[0], lv = new Set(a.levels);
        const fair = t.mode === mode && t.then.every((r) => lv.has(r.level) && (r.date < first.date || (r.date === first.date && r.start <= first.start)))
          && (mode !== 'same' || t.then.length <= a.n) && (!t.rows || (t.rows.length === 12 && t.sum.pts === t.then.reduce((x, r) => x + r.points, 0)));
        // the table holds the measures that moved clearly (as they are or against the same balls), the fold the rest
        const mv = (r) => r.g !== 0 || !!(r.same && r.same.g), up = t.rows ? t.rows.filter(mv).length : 0;
        const drawn = qa('[data-draw="then-rows"] tr').length === up && qa('[data-draw="then-rest"] tbody tr').length === (t.rows ? 12 - up : 0)
          && q('#then-table').hidden === !up;
        if (!fair || !drawn) bad += ' ' + mode;
        seen += t.then.length;
      }
      check('then and now: earlier matches at the same levels, a row for each measure, the clear moves on top', !bad, seen + ' matches then' + (bad ? '; wrong:' + bad : ''));
    }

    // 4e. training journal: an entry is kept, marked on the charts, opens its before and since, and goes again
    {
      const kept = ['account', 'browser', 'workspace'].includes(ER.notes.where());
      if (!kept) {
        check('journal: an entry is kept, marked and compared', q('#journal-add').disabled, 'notes cannot be kept here: the form is off');
      } else {
        const days = ER.rows('days'), day = days[Math.floor(days.length / 2)].date, before = ER.journal.list().length;
        q('#journal-date').value = day;
        q('#journal-kind').value = 'equipment';
        q('#journal-text').value = 'Page test entry';
        q('#journal-form').dispatchEvent(new Event('submit', {cancelable: true, bubbles: true}));
        await wait(200);
        const list = ER.journal.list(), e = list.find((x) => x.text === 'Page test entry');
        const li = () => qa('[data-draw="journal-list"] > li');
        const added = list.length === before + 1 && !!e && e.kind === 'equipment' && e.date === day && li().length === list.length
          && qa('#chart-progress .er-jmark').length >= 1 && q('#journal-text').value === '';
        li().find((x) => x.textContent.includes('Page test entry')).querySelector('[data-act="effect"]').click();
        await wait(150);
        const t = ER.journalEffect();
        const fair = !!t && t.since.every((r) => r.date >= day) && t.before.every((r) => r.date < day) && !q('#journal-effect').hidden
          && (t.rows ? t.rows.length === 12 && qa('[data-draw="journal-effect-rows"] tr').length === 12 : q('#journal-effect-table').hidden);
        const del = () => li().find((x) => x.textContent.includes('Page test entry')).querySelector('[data-act="remove"]');
        del().click();
        await wait(60);
        del().click();
        await wait(200);
        const gone = ER.journal.list().length === before && q('#journal-effect').hidden && qa('#chart-progress .er-jmark').length === before;
        check('journal: an entry is kept, marked and compared', added && fair && gone,
          (t ? t.before.length + ' matches before, ' + t.since.length + ' since' : 'no comparison') + (added ? '' : '; not added') + (fair ? '' : '; wrong table') + (gone ? '' : '; not removed'));
      }
    }

    // 4f. session goals: a goal is kept, judged on the session shown from its own counts, and goes again
    {
      const kept = ['account', 'browser', 'workspace'].includes(ER.notes.where());
      if (!kept) {
        check('goals: kept, judged on the session, removed', q('#goal-add').disabled, 'notes cannot be kept here: the form is off');
      } else {
        const before = ER.goals.list().length, li = () => qa('[data-draw="session-goals"] > li');
        ER.shots.apply1('role', 'A');
        ER.shots.apply1('spin', 't');
        await wait(80);
        const add = async (m, t) => {
          q('#goal-measure').value = m;
          q('#goal-target').value = String(t);
          q('#goal-form').dispatchEvent(new Event('submit', {cancelable: true, bubbles: true}));
          await wait(200);
        };
        const ballOn = !q('#goal-measure option[value="ball"]').disabled;
        await add('retOk', 1);
        await add('ball', 100);
        q('#sx-clear').click();
        await wait(80);
        const s = ER.sessionRow(), rows = ER.goals.forSession(s), a = rows.find((r) => r.g.m === 'retOk'), b = rows.find((r) => r.g.m === 'ball');
        const today = a && a.g.from, counts = a && a.on === (a.g.from <= s.date);
        const sums = ER.rows('match_sums'), keys = new Set(ER.rows('matches').filter((m) => m.session === s.key && (m.vs === 'AI') === !ER.people()).map((m) => m.key));
        const ret = sums.filter((r) => keys.has(r.key)).reduce((x, r) => [x[0] + r.retOk, x[1] + r.ret], [0, 0]);
        const fair = ballOn && rows.length === before + 2 && !!a && !!b && counts && b.g.q.role === 'A' && b.g.q.spin === 't' && Object.keys(b.g.q).length === 2
          && (!a.on || (a.k === ret[0] && a.n === ret[1] && (a.n < 10 ? a.met === null : a.met === true)))
          && (!b.on || (b.k <= b.n && (b.n < 10 ? b.met === null : b.met === (b.k === b.n)))) && li().length === rows.length;
        for (const text of [a && a.name, b && b.name]) {
          const del = () => li().find((x) => x.textContent.includes(text)).querySelector('[data-act="remove"]');
          del().click();
          await wait(60);
          del().click();
          await wait(200);
        }
        check('goals: kept, judged on the session, removed', fair && ER.goals.list().length === before,
          (a ? a.k + ' of ' + a.n + ' returns; ' : '') + (b ? b.k + ' of ' + b.n + ' balls' : '') + (fair ? '' : '; wrong') + ' (set ' + today + ', session ' + s.date + ')');
      }
    }

    // 4f1. two pages of one app, as on the phone and on the computer. The other is a second copy of this page with the
    // app's own script in it, and a stand-in for the app that takes notes as app.py does
    {
      const held = {old: {text: 'from before', at: ''}}, list = (o) => JSON.stringify(Object.entries(o).sort());
      const said = () => list(Object.fromEntries(Object.entries(held).map(([k, n]) => [k, n.text])));
      const page = await (await fetch(location.pathname)).text(), head = await (await fetch('app-head.js')).text();
      const end = page.lastIndexOf('<script>', page.indexOf('// Checks a built dashboard')), f = document.createElement('iframe');
      f.style.cssText = 'position:absolute;left:-3000px;top:0;width:1200px;height:800px';
      document.body.append(f);
      const w = f.contentWindow, d = f.contentDocument;
      d.open();
      w.__elevendashApp = {conf: {}};
      let cut = false;
      w.fetch = async (path, o) => {
        if (o.method === 'PATCH' && o.keepalive) Object.entries(JSON.parse(o.body)).forEach(([k, n]) => (n ? (held[k] = n) : delete held[k]));
        await new Promise((r) => setTimeout(r, 30));
        if (cut) throw new Error('the answer is lost');
        return new Response(JSON.stringify(o.method === 'GET' ? held : {ok: true}));
      };
      if (end > 0) d.write(page.slice(0, end).replace('</head>', () => `<script>${head}<\/script></head>`) + '</body></html>');
      d.close();
      const up = await until(() => w.ER.notes.where() === 'workspace' && d.documentElement.dataset.edDrawn, 20000);
      let both = 'the second page did not open', left = '', again = '', last = '', key = '';
      if (up) {
        delete held.old;
        held.phone = {text: 'from the phone', at: ''};
        await w.ER.notes.save('computer', 'from the computer');
        both = said();
        await w.ER.notes.save('computer', '');
        left = said();
        await w.ER.notes.save('computer', 'first');
        cut = true;
        await w.ER.notes.save('computer', 'second').catch(() => {});
        cut = false;
        await w.ER.notes.save('computer', 'first');
        again = said();
        await w.ER.notes.save('computer', '');
        // the page goes away a moment after the last letter: the note is sent at once, not after another answer
        w.ER.go({area: 'review', part: 'matches'});
        key = w.ER.matchKey();
        const box = d.getElementById('note-text');
        await until(() => box.oninput && !box.disabled);
        box.value = 'typed last';
        box.dispatchEvent(new w.Event('input'));
        w.location.replace('about:blank');
        await until(() => said().includes('typed last'), 3000);
        last = said();
      }
      f.remove();
      const phone = 'from the phone';
      check('in the app a page left open keeps the notes written on another page', both === list({phone, computer: 'from the computer'}) && left === list({phone}), both + ' mine removed: ' + left);
      check('in the app a note whose answer was lost is sent again', again === list({phone, computer: 'first'}), again);
      check('in the app a note typed just before the page closes is kept', last === list({phone, [key]: 'typed last'}), last);
    }

    // 4f2. the patches a level counts, picked beside it. The rows and the app are stand-ins: a player of many patches
    if (ER.sides().ai) {
      const rows = ER.rows, held = window.__elevendashApp, L = ER.level(), tabs = q('#level-select'), box = q('#patch-menu');
      const names = ['0.477.40', '0.475.0', '0.475.0 old AI', '0.469.0', ...Array.from({length: 26}, (_, i) => `0.${468 - 9 * i}.0`)];
      const made = names.map((patch, i) => ({key: L + '|' + patch, level: L, patch, on: +(i < 2), newAI: +(i < 4 && i !== 2), points: 90, matches: i + 1, from: '2026-01-01', to: '2026-01-02'}));
      let busy = '', kept = false;
      const sent = [], draw = async () => (tabs.replaceChildren(), ER.set({level: L}), await until(() => q('#level-select .er-tab')));
      ER.rows = (id) => (id === 'patches' ? made : rows(id));
      window.__elevendashApp = {...held, savePatches: async (level, on, reach) => {
        sent.push([level, on]);
        reach(40);
        const foot = box.querySelector('.er-patchfoot'), bar = foot.querySelector('[role=progressbar]');
        busy = [foot.innerText.trim().replace(/\s+/g, ' '), bar.getAttribute('aria-valuenow'), bar.firstChild.style.width, ticks().every((t) => t.disabled), save().hidden, document.activeElement === box].join(' ');
        shut();
        open();
        kept = !box.hidden && foot.isConnected;
        shut();             // it fails while the box is shut
        throw Error('not now');
      }};
      await draw();
      const open = () => q('[data-patches="' + L + '"]').click(), ticks = () => [...box.querySelectorAll('input')], save = () => box.querySelector('button');
      const shut = () => box.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}));
      const levels = [...tabs.querySelectorAll('.er-tab')], says = q('[data-draw="level-patches"]').textContent;
      open();
      const list = box.querySelector('.er-patchlist'), [every, ...each] = ticks(), wrong = [];
      const is = (what, ok) => ok || wrong.push(what);
      is('one button a level', levels.length === new Set(levels.map((b) => b.dataset.level)).size && tabs.querySelectorAll('.er-tabpair>.er-tab+.er-tabmore').length === 1);
      is('which count: ' + says, says === '2 of 30 patches' && each.map((t) => +t.checked).join('') === made.map((r) => r.on).join('') && every.indeterminate);
      is('the new AI marked', [...box.querySelectorAll('.er-patch')].slice(1).every((l, i) => !!l.querySelector('.er-patchai') === !!made[i].newAI));
      is('a long list scrolls, Save in view', list.scrollHeight > list.clientHeight + 100 && save().getBoundingClientRect().bottom <= box.getBoundingClientRect().bottom);
      is('nothing changed, nothing to save', save().disabled);
      each[4].click();
      is('several at once', !save().disabled && each.filter((t) => t.checked).length === 3);
      every.click();
      is('all', each.every((t) => t.checked) && !every.indeterminate);
      every.click();
      is('none cannot be saved', save().disabled && /at least one/.test(box.textContent));
      each[1].click();
      each[29].click();
      save().click();
      await until(() => /not now/.test(box.textContent), 2000);
      open();
      is('sent: ' + JSON.stringify(sent), JSON.stringify(sent) === JSON.stringify([[L, ['0.475.0', names[29]]]]));
      is('an error is said and can be tried again', /not now/.test(box.textContent) && !save().disabled && each.every((t) => !t.disabled));
      is('how far it is: ' + busy, busy === 'Rebuilding 40% 40 40% true true true');
      is('shut and opened again, still the same one', kept);
      shut();
      is('Escape closes it', box.hidden && document.activeElement === q('[data-patches="' + L + '"]'));
      delete window.__elevendashApp;
      open();
      is('in a saved file it only shows', !save() && ticks().every((t) => t.disabled) && ticks().length === 30);
      open();
      is('its opener closes it', box.hidden);
      ER.rows = rows;
      if (held) window.__elevendashApp = held;
      await draw();
      check('the patches a level counts are picked beside it', !wrong.length, wrong.join('; '));
    }

    // 4g. personal records: each is the best of its kind at the level shown, counted again here
    {
      const r = await until(() => ER.records()), d = ER.shots.data(), L = ER.level();
      const cells = qa('[data-draw="records"] > div');
      const ms = d.ms.filter((m) => m.level === L), at = new Set(ms.map((m) => m.key));
      const rally = Math.max(0, ...d.ps.filter((p) => p.won === 1 && at.has(p.match)).map((p) => p.hits));
      const fast = Math.max(0, ...d.recs.filter((x) => x.ok && x.shot !== 'X' && x.m.level === L && x.speed != null).map((x) => x.speed));
      let run = 0, best = 0;
      ms.forEach((m) => {
        run = m.result === 'Won' ? run + 1 : 0;
        best = Math.max(best, run);
      });
      const ok = r && cells.length === 4 && (r.rally ? r.rally.p.hits : 0) === rally && (r.shot ? r.shot.speed : 0) === fast && (r.run ? r.run.length : 0) === best
        && (!r.run || r.run.every((m) => m.result === 'Won' && m.level === L))
        && (!r.session || (r.session.level === L && d.ss.every((x) => x.level !== L || x.matches < 3 || x.pointRate <= r.session.pointRate)));
      check('personal records: the best of each kind', ok, r ? `rally ${rally}, shot ${fast}, run ${best}, ${cells.length} cells` : 'no records');
    }

    // 4h. your floor: one match in four of the window sits at or under it, and the chart is drawn
    {
      const f = await until(() => ER.floor());
      if (!f || !f.rows.length) {
        check('your floor: the lower quarter of the last matches', f && q('[data-draw="floor-now"]').textContent.trim().length > 10 && !q('#chart-floor svg'), 'too few matches for a run');
      } else {
        const last = f.rows[f.rows.length - 1], win = f.at.slice(-f.W), under = win.filter((x) => x.v <= last.lo).length;
        const ok = last.lo <= last.mid && under >= Math.floor(f.W / 4) && under <= Math.ceil(f.W / 2) && f.rows.length === f.at.length - f.W + 1
          && qa('#chart-floor svg path:not(.er-glow):not(.er-mesh)').length === 2 && qa('#chart-floor svg .er-pt').length === f.at.length
          && (!f.move || (f.move.a + f.move.b >= f.W / 2 - 1 && [-1, 0, 1].includes(f.move.clear)));
        check('your floor: the lower quarter of the last matches', ok, `${f.at.length} matches, ${under} of ${f.W} at or under the floor`);
      }
    }

    // 5. open a shot of another match from the list (of another month, when there is one): the match changes, its
    //    replays are unpacked, and the point asked for is the one on the table
    const list = ER.shots.chosen().list;
    const here = ER.matchKey();
    const other = list.find((r) => ER.replayId(r.m.key) !== ER.replayId(here)) || list.find((r) => r.m.key !== here);
    if (other) {
      const far = ER.replayId(other.m.key) !== ER.replayId(here);
      const before = unpacked();
      // its month may be unpacked already: Side by side, open from the start, unpacks the months of the pair it shows
      const itsMonth = () => q('script[data-ed="' + ER.replayId(other.m.key) + '"]');
      const wasPacked = !!itsMonth() && itsMonth().textContent !== '';
      const idx = list.indexOf(other);
      const rows = qa('.er-sxlist tbody tr');
      const areaWas = ER.area(), yWas = window.scrollY;
      if (idx < rows.length && rows[idx].querySelector('button')) rows[idx].querySelector('button').click();
      else ER.set({match: other.m.key}, null, {after: () => ER.replay.show(other.pt.key, other.n, true)});
      const got = await until(() => ER.matchKey() === other.m.key && shown() === other.pt.key && q('#chart-replay svg'), 10000);
      check('a shot opens its point in the replay' + (far ? ' (another month)' : ''), got, 'on the table: ' + (shown() === other.pt.key));
      // the replay comes to the list: a window over the area you are in, with the replay's own card in it
      const over = await until(() => ER.viewer && ER.viewer.isOpen() && q('#viewer #match-replay #chart-replay svg') && !q('.er-area #match-replay'), 3000);
      check('the replay opens over the area you are in', !!over && ER.area() === areaWas && seen(q('#chart-replay')), ER.area());
      q('#viewer-close').click();
      const homed = await until(() => !ER.viewer.isOpen() && q('#area-review #match #match-replay') && !q('#viewer #match-replay'), 3000);
      check('closing it puts the replay back and leaves you at the list', !!homed && ER.area() === areaWas && Math.abs(window.scrollY - yWas) < 4,
        ER.area() + ', moved ' + Math.round(window.scrollY - yWas));
      // and it can be opened where it lives, with a way back to the list
      ER.replay.show(other.pt.key, other.n, true);
      await until(() => ER.viewer.isOpen(), 3000);
      q('#viewer-home').click();
      const lives = await until(() => !ER.viewer.isOpen() && ER.area() === 'review' && seen(q('#area-review #chart-replay')) && !q('#back-btn').hidden, 3000);
      check('the replay opens in Match review, with a way back', !!lives, ER.area() + ', steps back: ' + ER.trail());
      if (far) check('the other month is unpacked when asked for', itsMonth() && itsMonth().textContent === '' && unpacked() === before + (wasPacked ? 1 : 0),
        unpacked() + ' of ' + months + (wasPacked ? '' : '; it was unpacked already'));
      await wait(300);
      if (q('#replay-play-stop') && !q('#replay-play-stop').hidden) q('#replay-play').click();
    } else {
      check('a shot opens its point in the replay', true, 'skipped: one match only');
    }

    // 5b. Play all: How points end opens each row's points, as many as its bar counts; a list plays one point after
    //     another, across matches and months, and ends with Stop, another point or the window closed
    {
      const L = ER.level(), ins = ER.rows('insights') || [];
      const btns = qa('[data-draw="end-play"]');
      const wrong = btns.filter((b) => {
        const row = ins.find((r) => r.key === L + '|' + b.dataset.end), a = ER.ends.points(b.dataset.end);
        return !row || !a || a.length !== row.n || b.classList.contains('er-gone') !== !a.some((o) => o.p.hits > 0);
      }).map((b) => b.dataset.end + ' ' + (ER.ends.points(b.dataset.end) || []).length);
      check('How points end: each Replay holds the points its bar counts', btns.length === 11 && !wrong.length, wrong.join('; ') || btns.length + ' rows');
      const listing = () => ER.replay.listing();
      // closed, and the replay's card back in its place
      const shut = async () => {
        if (ER.viewer && ER.viewer.isOpen()) ER.viewer.close();
        await until(() => (!ER.viewer || !ER.viewer.isOpen()) && !q('#viewer #match-replay'), 3000);
        await wait(300);
      };
      // the row with the shortest points, so one plays to its end soon
      const b = ['lost|aiAce', 'won|ace', 'lost|serveMiss', 'lost|returnMiss'].map((k) => q(`[data-end="${k}"]`)).find((x) => x && !x.hidden
        && ER.ends.points(x.dataset.end).filter((o) => o.p.hits > 0).length >= 3);
      if (b) {
        const items = ER.ends.points(b.dataset.end).filter((o) => o.p.hits > 0);
        b.click();
        const first = await until(() => listing() && listing().at === 0 && shown() === items[0].p.key && ER.viewer.isOpen() && seen(q('#replay-list')), 10000);
        const say = q('#replay-list-say').textContent;
        check('Replay on a bar plays its points, newest first, in the window', !!first && say.endsWith(': 1 of ' + ER.F.int(items.length))
          && !/[\u3400-\u9fff]/.test(say) && say.length > 12, say);
        let goes;
        if (matchMedia('(prefers-reduced-motion: no-preference)').matches) {
          goes = await until(() => listing() && listing().at === 1 && shown() === items[1].p.key, 15000);
          check('a point played to its end moves on to the next', !!goes, listing() ? 'at ' + listing().at : 'list ended');
        } else {
          await wait(4000);
          check('with less motion the list waits for Next', listing() && listing().at === 0, listing() ? 'at ' + listing().at : 'list ended');
        }
        const at = listing() ? listing().at : 0;
        q('#replay-list-next').click();
        const next = await until(() => listing() && listing().at === at + 1 && shown() === items[at + 1].p.key, 10000);
        q('#replay-list-stop').click();
        const stopped = await until(() => !listing() && q('#replay-list').hidden, 2000);
        check('Next in the list, and Stop ends it', !!next && !!stopped, (next ? '' : 'next did not move; ') + (stopped ? '' : 'still listing'));
        await shut();
      } else {
        check('Replay on a bar plays its points, newest first, in the window', true, 'skipped: no short points');
      }
      // a list across two months: the second point's month is unpacked and its point is the one on the table
      const sl = ER.shots.chosen().list;
      const a0 = sl[0], a1 = a0 && sl.find((r) => ER.replayId(r.m.key) !== ER.replayId(a0.m.key));
      if (a1) {
        ER.replay.playAll([a0, a1].map((r) => ({match: r.m.key, key: r.pt.key, n: r.n})), 'test', true);
        await until(() => shown() === a0.pt.key, 10000);
        q('#replay-list-next').click();
        const far = await until(() => ER.matchKey() === a1.m.key && shown() === a1.pt.key && listing() && listing().at === 1, 15000);
        check('a list goes on into another match and month', !!far, 'on the table: ' + shown() + ', listing ' + JSON.stringify(listing()));
        const another = (ER.rows('points') || []).find((p) => p.match === a1.m.key && p.key !== a1.pt.key && p.hits > 0);
        if (another) ER.replay.show(another.key, 1, true);      // another point of the match: the list ends
        const ended = await until(() => !listing() && q('#replay-list').hidden, 3000);
        ER.replay.playAll([a0, a1].map((r) => ({match: r.m.key, key: r.pt.key, n: r.n})), 'test', true);
        await until(() => listing() && shown() === a0.pt.key && ER.viewer.isOpen(), 10000);
        await shut();
        check('another point, or closing the window, ends the list', !!ended && !listing(), (ended ? '' : 'next point kept it; ') + (listing() ? 'closing kept it' : ''));
      } else {
        check('a list goes on into another match and month', true, 'skipped: one month only');
      }
      // Find shots' Play all: the whole list as filtered, from the first shot listed
      const pa = q('#sx-playall');
      if (pa && !pa.hidden) {
        pa.click();
        const got = await until(() => listing() && listing().n === ER.shots.chosen().list.length && shown() === ER.shots.chosen().list[0].pt.key, 10000);
        check('Find shots: Play all plays the list as filtered', !!got, listing() ? listing().n + ' of ' + ER.shots.chosen().list.length : 'no list');
        await shut();
      }
      if (q('#replay-play-stop') && !q('#replay-play-stop').hidden) q('#replay-play').click();
    }

    // 5c. See these tries: a plan item's tries in Find shots are the ones its "now" counts: every try of its kind (landed or
    //     not) at the plan's level in the recent window, as many as the item says and landing as often as it says
    {
      const plan = planItems(), win = planWin();
      const name = 'See these tries: Find shots holds the tries the plan counts';
      if (!plan.length) skip(name, 'the plan has no item');
      else {
        const wrong = [];
        let buttons = 0;
        for (const r of plan) {
          const b = q(`[data-see="${r.key}"]`);
          if (!r.nowTries) {
            if (b) wrong.push(r.key + ': a button for no tries');
            continue;
          }
          if (!b) {
            wrong.push(r.key + ': no button');
            continue;
          }
          buttons += 1;
          b.click();
          await wait(400);
          const s = ER.shots.chosen(), n = s.list.length, ok = s.list.filter((x) => x.ok).length;
          if (n !== r.nowTries) wrong.push(`${r.key}: ${n} of ${r.nowTries} tries`);
          else if (Math.abs(100 * ok / n - r.now) > 0.051) wrong.push(`${r.key}: ${(100 * ok / n).toFixed(1)} landed, plan ${r.now}`);
          if (ER.shots.filters.level !== String(win.level) || ER.shots.filters.period !== 'recent' || ER.shots.filters.out) wrong.push(r.key + ': filters not the plan\'s level, recent window and every try');
          if (ER.area() !== 'shots') wrong.push(r.key + ': stayed in ' + ER.area());
        }
        check(name, buttons > 0 && !wrong.length, wrong.join('; ') || buttons + ' items');
        q('#sx-clear').click();
        await wait(300);
      }
    }

    // 5d. findings that open their evidence: the lost points on your miss (as many as the finding's rows of How you lose
    //     points add up to) and the shots behind the sidespin finding (as many as it compared, landing as often). They are
    //     about the main level: with another one picked they name it, and open the same evidence
    {
      const L = ER.mainLevel(), ins = ER.rows('insights') || [], fs = ER.rows('findings') || [];
      const wrong = [];
      const mr = fs.find((r) => r.key === 'misses'), mb = q('[data-find-go="misses"]');
      const yours = ins.find((r) => r.key === L + '|lost|yourMisses');
      const from = q('#findings > p'), other = (ER.rows('matches') || []).find((m) => m.vs === 'AI' && m.level !== L), was = dash.params().level, quiet = from.hidden;
      if (!other) skip('with another level picked the findings name their own', 'matches at one level only');
      else {
        ER.go({area: 'tactics', part: 'points'});
        dash.setParams({level: other.level});
        const says = await until(() => seen(from) && !from.closest('.er-aside') && from.innerText.includes('level-' + ER.lv(L) + ' '), 3000);
        check('with another level picked the findings name their own', quiet && !!says, (quiet ? '' : 'said with its own level picked too; ') + (says ? from.innerText : 'no level named'));
      }
      if (mr) {
        const a = ER.missPoints();
        if (!mb) wrong.push('misses: no button');
        else if (!a || !yours || a.length !== yours.n) wrong.push(`misses: ${a ? a.length : '-'} points, the bars ${yours ? yours.n : '-'}`);
        else {
          mb.click();
          const play = a.filter((o) => o.p.hits > 0);
          const got = await until(() => ER.replay.listing() && ER.replay.listing().n === play.length && shown() === play[0].p.key && ER.viewer.isOpen(), 10000);
          if (!got) wrong.push('misses: the list did not start');
          ER.viewer.close();
          await until(() => !q('#viewer #match-replay'), 3000);
          await wait(300);
        }
      }
      const sr = fs.find((r) => r.key === 'sidespin'), sb = q('[data-find-go="sidespin"]');
      if (sr && sr.n === sr.nAll && sr.n) {
        if (!sb) wrong.push('sidespin: no button');
        else {
          sb.click();
          await wait(400);
          const l = ER.shots.chosen().list, ok = l.filter((x) => x.ok).length;
          if (l.length !== sr.n || Math.abs(100 * ok / l.length - sr.bar1) > 0.051) wrong.push(`sidespin: ${l.length} shots, ${(100 * ok / l.length).toFixed(1)} landed; finding ${sr.n}, ${sr.bar1}`);
          if (ER.area() !== 'shots') wrong.push('sidespin: stayed in ' + ER.area());
          q('#sx-clear').click();
          await wait(300);
        }
      } else if (sb) wrong.push('sidespin: a button for a finding that left shots out');
      check('Findings open their evidence: points and shots as counted', !wrong.length && (!!mr || !!sr), wrong.join('; ') || [mr && 'misses', sr && 'sidespin'].filter(Boolean).join(', '));
      dash.setParams({level: was});
      await wait(200);
    }

    // 6. the 3D replay, and back
    q('#replay-view [data-view="3d"]').click();
    const three = await until(() => q('#chart-replay svg.er-r3d'), 5000);
    check('the 3D replay draws', three);
    if (three) {
      const d = qa('#chart-replay svg path').map((p) => p.getAttribute('d') || '');
      check('the 3D replay has no broken paths', d.length > 5 && !d.some((s) => /NaN|Infinity|undefined/.test(s)), d.length + ' paths');
    }
    q('#replay-view [data-view="2d"]').click();
    check('back to the 2D replay', await until(() => q('#chart-replay svg') && !q('#chart-replay svg.er-r3d'), 5000));

    // 7. English only (page.py CHINESE is off): no language switch, and asking for Chinese leaves the page in English
    const cjk = (el) => /[一-鿿]/.test(el.innerText);
    const words = () => [q('#shots h2'), q('[data-draw="sx-summary"]'), q('.er-areatab'), q('#area-shots h1')];
    ER.go({area: 'shots', part: ''});
    await wait(120);
    check('English only: the language switch is hidden', q('#pref-lang').hidden && getComputedStyle(q('#pref-lang')).display === 'none');
    dash.setParams({lang: 'zh'});           // what the switch asked for
    await wait(600);
    check('English only: asking for Chinese keeps the page in English', root.lang === 'en' && !words().some(cjk),
      root.lang + ' ' + words().map((e) => e.innerText.slice(0, 20)).join(' / '));
    await wait(200);

    // 7b. one way for each thing, and no dead ends (2026-12-09): one axis rule for rate charts; every "go to a card" link
    // has the arrow; a page's headline is larger than the headings under it; each tab group slides one highlight to
    // its pressed tab; controls keep to two timings; a chart is one Tab stop whose arrow keys show its points; a Find
    // shots option says how many shots it leaves, and no shots left offers the way out; the words say what the shot
    // metrics are
    {
      const y = d3.scaleLinear(), ax = (lo, hi) => {
        const t = ER.rateAxis(y, lo, hi);
        return t ? y.domain().join('-') + '/' + (t[1] - t[0]) : 'none';
      };
      const cases = [[48, 53, '40-60/5'], [30, 72, '30-80/10'], [0, 100, '0-100/20'], [95, 100, '80-100/5']];
      check('one axis rule: steps of 10 (5 when close, 20 when wide), at least 20 points, within 0 to 100',
        cases.every(([lo, hi, want]) => ax(lo, hi) === want), cases.map(([lo, hi]) => lo + '-' + hi + ': ' + ax(lo, hi)).join(', '));

      ER.go({area: 'coaching', part: ''});
      await wait(400);
      const links = qa('.er-bmgo, .er-phhead a').filter(seen);
      const plain = links.filter((a) => !/^"\s→"$/.test(getComputedStyle(a, '::after').content) || getComputedStyle(a).textDecorationLine !== 'none');
      check('every "go to a card" link has the arrow look', !plain.length, links.length + ' links' + (plain.length ? '; ' + plain.length + ' without' : ''));
      const lede = q('#area-coaching .er-areahead h1'), h2 = qa('#area-coaching h2').find(seen);
      const ls = lede ? parseFloat(getComputedStyle(lede).fontSize) : 0, hs = h2 ? parseFloat(getComputedStyle(h2).fontSize) : 0;
      check("a page's headline is larger than the headings under it", ls && hs && ls > hs, ls + ' px over ' + hs + ' px');
      const groups = qa('.er-tabs').filter((g) => seen(g) && g.querySelector('.er-tab[aria-pressed="true"]'));
      const off = groups.filter((g) => {
        const tab = g.querySelector('.er-tab[aria-pressed="true"]'), on = tab.closest('.er-tabpair') || tab, b = getComputedStyle(g, '::before');     // a level's covers its opener too
        const m = new DOMMatrixReadOnly(b.transform === 'none' ? undefined : b.transform);
        // an area's parts: a line and the ball at the middle of the pressed tab, on its lower edge; elsewhere its fill
        const middle = on.offsetLeft + on.offsetWidth / 2, ball = getComputedStyle(g, '::after').translate.split(' ').map(parseFloat);
        const there = g.closest('.er-parts') ? Math.abs(m.e - middle) < 1 && Math.abs(ball[0] - middle) < 1 && Math.abs(ball[1] - on.offsetTop - on.offsetHeight) < 1
          : Math.abs(m.e - on.offsetLeft) <= 1 && Math.abs(parseFloat(b.width) - on.offsetWidth) <= 1;
        return !g.classList.contains('er-thumbed') || g.classList.contains('er-thnone') || !there;
      });
      check('each tab group has one highlight, on its pressed tab', groups.length && !off.length,
        groups.length + ' groups' + (off.length ? '; off: ' + off.map((g) => g.id || g.getAttribute('aria-label') || g.className).join(', ') : ''));
      if (matchMedia('(prefers-reduced-motion: no-preference)').matches) {
        const dur = (sel) => {
          const e = q(sel);
          return e ? getComputedStyle(e).transitionDuration.split(',').map((d) => parseFloat(d)) : [];
        };
        const tab = dur('.er-areatab'), ink = dur('.er-inked .er-ink.on'), pills = qa('.er-tabs.er-thmove').find((g) => !g.closest('.er-parts'));
        const pill = pills ? parseFloat(getComputedStyle(pills, '::before').transitionDuration) : 0;
        check('controls keep to two timings, 150 ms for a colour and 220 ms for a movement; the ball flies for 360', tab.length && tab.every((d) => d === 0.15) && pill === 0.22 && ink.length && ink.every((d) => d === 0.36),
          'area tab ' + tab.join(',') + ' s; a highlight ' + pill + ' s; the ball ' + ink.join(',') + ' s');
        // opened from the menu an area comes in whole; from a page tab the title and the tabs stay where they are
        const comes = (part) => {
          ER.go({area: 'progress', part});
          return ['.er-areahead', '.er-section:not(.er-off)'].map((s) => getComputedStyle(q('#area-progress > ' + s)).animationName).join('+');
        };
        ER.go({area: 'tactics', part: ''});
        const came = [comes('results'), comes('records')];
        check('a page tab leaves the title and the tabs in place', came.join() === 'er-rise+er-rise,none+er-rise', came.join(', '));
      }
      ER.go({area: 'tactics', part: 'points'});
      await wait(400);
      const text = q('#area-tactics .er-key details');
      if (text) {
        text.open = true;
        ER.go({part: 'serves'});
        await wait(400);
        ER.go({part: 'points'});
        await wait(400);
        check('an opened finding stays open', text.isConnected && text.open, text.isConnected ? (text.open ? 'open' : 'shut') : 'drawn anew');
      } else skip('an opened finding stays open', 'no finding here');

      ER.go({area: 'progress', part: ''});
      const box = await until(() => {
        const b = q('#chart-progress');
        return b && b.classList.contains('er-tipbox') && b.querySelector('svg') ? b : null;
      }, 5000);
      let tipped = false;
      if (box) {
        box.focus();
        box.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowRight', bubbles: true}));
        await wait(120);
        const t = box.querySelector(':scope > .er-tip');
        tipped = !!t && !t.hidden && t.textContent.length > 5;
        box.blur();
        await wait(60);
      }
      // a chart is a Tab stop only while it has points to step through: one day of play draws none
      if (!box && (ER.rows('days') || []).length < 2) skip('a chart is one Tab stop, and an arrow key shows a point', 'the progress chart has one day');
      else check('a chart is one Tab stop, and an arrow key shows a point', box && box.tabIndex === 0 && tipped, box ? (tipped ? 'tip shown' : 'no tip') : 'no chart stop');
      const inOrder = ['.er-glow', '[style*="er-under"]', '.er-halo', '.er-now'].map((s) => '#chart-progress ' + s).join(), painted = qa(inOrder).map((e) => e.matches('.er-now'));
      check('nothing is painted over the ball at a line\'s end', painted.includes(true) && !painted.slice(painted.indexOf(true)).includes(false), painted.map((b) => (b ? 'ball' : '-')).join(' '));

      ER.go({area: 'shots', part: 'explorer'});
      await wait(400);
      const total = ER.shots.chosen().base.length, spin = q('#sx-spin');
      const nOf = (o) => +((/\(([\d,]+)\)$/.exec(o.textContent) || [0, 'NaN'])[1].replace(/,/g, ''));
      const pick = [...spin.options].slice(1).find((o) => !o.disabled && nOf(o) > 0);
      let gives = null;
      if (pick) {
        spin.value = pick.value;
        spin.dispatchEvent(new Event('change'));
        await wait(250);
        gives = ER.shots.chosen().base.length;
      }
      check('Find shots: each option says how many shots it leaves', nOf(spin.options[0]) === total && pick && gives === nOf(pick),
        'any ' + nOf(spin.options[0]) + ' of ' + total + (pick ? '; ' + pick.value + ' says ' + nOf(pick) + ', gives ' + gives : '; no option to pick'));
      const dead = qa('.er-sxfilters select').map((s) => [s, [...s.options].find((o) => o.disabled)]).find(([, o]) => o);
      let way = 'no option leaves none';
      if (dead) {
        dead[0].value = dead[1].value;
        dead[0].dispatchEvent(new Event('change'));
        await wait(300);
        const sum = q('[data-draw="sx-summary"]'), court = sum.closest('.er-sxout').querySelector('.er-sxmap'), btn = sum.querySelector('button');
        way = /No shots match/.test(sum.textContent) && btn && !seen(court) ? '' : 'no way out' + (seen(court) ? '; empty court shown' : '');
        if (btn) {
          btn.click();
          await wait(300);
          if (!way && !(ER.shots.chosen().base.length === total && document.activeElement === q('#sx-role') && seen(court))) way = 'Clear left ' + ER.shots.chosen().base.length + ' shots';
        }
      }
      if (ER.shots.chosen().base.length !== total) {
        q('#sx-clear').click();
        await wait(300);
      }
      check('Find shots: no shots left offers the way out, and it clears every filter', !way || !dead, way || 'cleared');
      const words = q('#page').textContent;
      check('the words say what the shot metrics are', !/11hero metrics|Level avg|Online avg/.test(words) && /as 11hero\.com counts them/.test(words), '');
      // a count of one, and a stretch of one day: "1 online match and 1 point, Feb 2", not "1 online matches ... Feb 2 to Feb 2"
      const one = ER.lang() === 'zh' ? '' : ER.one('1 online matches and 1 points in 1 sessions');
      check('a count of one reads as one', !one || one === '1 online match and 1 point in 1 session', one);
      const pairs = qa('[data-draw="v"][data-f="to"]').map((to) => [to.previousSibling && to.previousSibling.previousSibling, to])
        .filter(([fr]) => fr && fr.nodeType === 1 && fr.dataset.f === 'from');
      const twice = pairs.filter(([fr, to]) => !to.hidden && fr.textContent !== '—' && fr.textContent === to.textContent);
      check('a stretch of one day reads as that day, not "Feb 2 to Feb 2"', pairs.length && !twice.length,
        pairs.length + ' stretches, ' + pairs.filter(([, to]) => to.hidden).length + ' of one day' + (twice.length ? '; twice: ' + twice[0][0].textContent : ''));
    }

    // 8. the online side, when the file has matches on both sides: the switch shows it, in its own words
    const side = q('#side');
    if (side && !side.hidden) {
      const page = q('.er-page');
      q('[data-side="people"]').click();
      const on = await until(() => page.classList.contains('er-people') && q('#chart-rating svg path') && qa('[data-draw="rating-bands"] tr').length, 8000);
      check('the switch shows the online side', on, 'rating rows: ' + qa('[data-draw="rating-bands"] tr').length);
      await wait(500);
      const scope = q('.er-scopesum[data-v="people"]');
      const said = scope ? scope.innerText.trim() : '';
      check('online: a line says what the side holds, as the AI side has', seen(scope) && /^[\d,]+ online match(es)? and [\d,]+ points?, \S/.test(said)
        && !/^1 online matches/.test(said) && !/(\w+ \d+) to \1$/.test(said), said || 'no line');
      const ms = ER.rows('matches') || [];
      check('online: only online matches are listed', ms.length > 0 && ms.every((r) => r.vs === 'Online') && ER.matchRow() && ER.matchRow().vs === 'Online', ms.length);
      for (const id of SECTIONS) {
        const s = q('#' + id);
        if (!(s && s.textContent.trim().length > 40)) check('online: section ' + id, false, s ? s.textContent.trim().length + ' characters' : 'not in the page');
      }
      check('online: nothing failed to load', qa('.er-fail').length === 0, qa('.er-fail').length);
      check('online: nothing hidden shows', showing().length === 0, showing().slice(0, 3).map((e) => e.className || e.id || e.tagName).join(', '));
      {
        // the Training plan of the online side: the ball machine plays the AI's balls, so no item carries a preset, a note
        // about one or a Train this; See these tries opens Find shots on the item's kind with no level to pick
        ER.go({area: 'coaching', part: ''});
        await wait(300);
        const its = planItems();
        const stray = qa('#plan .er-bm, #plan .er-pnopreset, #plan [data-train]').length;
        check('online: no ball machine preset, note or Train this on a plan item', stray === 0 && !seen(q('#ballmachine')), stray + ' on the plan');
        const name = 'online: See these tries opens the tries the plan counts, with no level picked';
        const it = its.find((r) => r.nowTries);
        if (!it) skip(name, its.length ? 'no item has a try' : 'the online plan has no item');
        else {
          const b = q('[data-see="' + it.key + '"]');
          if (!b) check(name, false, it.key + ': no button');
          else {
            b.click();
            await wait(400);
            const s = ER.shots.chosen(), n = s.list.length, ok = s.list.filter((x) => x.ok).length;
            check(name, n === it.nowTries && Math.abs(100 * ok / n - it.now) <= 0.051 && ER.shots.filters.level === '' && ER.shots.filters.period === 'recent',
              n + ' of ' + it.nowTries + ' tries, level "' + ER.shots.filters.level + '", period "' + ER.shots.filters.period + '"');
            q('#sx-clear').click();
            await wait(300);
          }
        }
      }
      {
        // the online misses list: each kind of ball, by the way its sidespin curves too, picks exactly its balls
        ER.go({area: 'shots', part: 'explorer'});
        await wait(300);
        await until(() => qa('.er-sxlist tbody tr').length, 8000);
        const k = await kindsMatch();
        check('online: kinds of ball match their filters', k.wrong.length === 0,
          k.groups + ' checked, ' + k.sided + ' by sidespin' + (k.wrong.length ? '; wrong: ' + k.wrong.join(', ') : ''));
      }
      // what may still name the AI or a level: the way back, the drills against the AI, and a standard you reached
      const kept = ['AI matches', 'the AI at a low level', 'the AI at a level you beat', 'above level',
        'Matches against the AI are not in these totals'];
      qa('details').forEach((d) => {
        d.open = true;
      });
      await wait(400);
      // one area is on screen at a time: read them all
      let text = '', own = '';
      for (const a of qa('.er-area')) {
        ER.go({area: a.dataset.area, part: ''});
        await wait(150);
        text += '\n' + page.innerText;
        own = own || (seen(q('#brief')) ? q('#brief').innerText : '');
      }
      check('online: your own AI stays your own AI', /own AI/i.test(own) && !/opponent/i.test(own), own.slice(0, 60));
      if (own) text = text.split(own).join('');
      ER.go({area: 'progress', part: ''});
      await wait(150);
      kept.forEach((k) => {
        text = text.split(k).join('');
      });
      const left = text.match(/.{0,30}(\bAI\b|[Ll]evel|999).{0,30}/g) || [];
      check('online: no sentence names the AI or a level', left.length === 0, left.slice(0, 3).join(' | '));
      q('[data-side="ai"]').click();
      const back = await until(() => !page.classList.contains('er-people') && ER.matchRow() && ER.matchRow().vs === 'AI', 8000);
      check('and back to the AI side', back);
      await wait(300);
    }

    // 8b. no number came out broken: no NaN, undefined, Infinity or [object in any area's text or in a drawn attribute
    {
      const bad = ['NaN', 'undefined', 'Infinity', '[object'];
      const hits = [];
      const walk = document.createTreeWalker(q('#dash-root') || document.body, NodeFilter.SHOW_TEXT);
      for (let n = walk.nextNode(); n; n = walk.nextNode()) {
        const tag = n.parentNode && n.parentNode.nodeName;
        if (tag === 'SCRIPT' || tag === 'STYLE' || tag === 'TEMPLATE') continue;
        if (bad.some((w) => n.nodeValue.includes(w))) hits.push(n.nodeValue.trim().slice(0, 60));
      }
      for (const el of qa('#dash-root [style], #dash-root svg *, #dash-root [title], #dash-root [aria-label]')) {
        for (const at of ['style', 'd', 'x', 'y', 'width', 'height', 'cx', 'cy', 'r', 'transform', 'title', 'aria-label']) {
          const v = el.getAttribute(at);
          if (v && bad.some((w) => v.includes(w))) hits.push(at + '=' + v.slice(0, 60));
        }
      }
      check('no broken numbers in the text or the drawings', hits.length === 0, hits.slice(0, 4).join(' | '));
    }

    // 8c. the look (2026-12-22): one headline a page; the score; bars, balls and rings on one scale; the misses as piles;
    // the longest rally; Older and Newer at their ends; the file's own typefaces; and the page on paper
    {
      const bare = (s) => s.toLowerCase().replace(/[^a-z0-9 ]/g, '').replace(/\s+/g, ' ').trim();
      const twice = [], bald = [];
      let pages = 0;
      for (const a of qa('.er-area')) {
        const name = a.querySelector('.er-areaname').textContent, tabs = [...a.querySelectorAll('.er-parts button[data-part]')];
        for (const [part, tab] of tabs.length ? tabs.map((b) => [b.dataset.part, b.textContent]) : [['', name]]) {
          ER.go({area: a.dataset.area, part});
          await wait(50);
          const heads = [a.querySelector('.er-areasay'), ...[...a.querySelectorAll('h2,h3')].filter((h) => seen(h) && !h.closest('.er-aside,.er-off'))].map((h) => bare(h.innerText));
          pages += 1;
          heads.forEach((w, i) => {
            if (bare(name) === w || bare(tab) === w || heads.indexOf(w) !== i) twice.push(a.dataset.area + '/' + part + ': ' + w);
          });
          a.querySelectorAll('.er-chart[data-draw]').forEach((c) => {
            if (seen(c) && !c.closest('.er-off') && !c.querySelector('svg') && !c.classList.contains('er-few')) bald.push(c.id || c.dataset.draw);
          });
        }
      }
      ER.go({area: 'shots', part: 'explorer'});
      qa('#sx-look [data-look]').forEach((b) => {
        const say = q('.er-sxlooks > [data-look="' + b.dataset.look + '"] > h4').textContent, of = (s) => bare(s).split(' ');
        if (of(b.textContent).every((w) => of(say).includes(w))) twice.push('Look at: ' + bare(say));
      });
      check('one headline a page, and no title says the menu, the tab or another title again', pages > 15 && !twice.length, pages + ' pages' + (twice.length ? '; twice: ' + twice.slice(0, 4).join(', ') : ''));
      check('no chart is left without its drawing', !bald.length, bald.join(', '));

      const scores = qa('.er-score').filter((s) => s.querySelector('.er-dash')), dim = scores.filter((s) => {
        const [you, them] = [s.querySelector('b'), s.querySelector('.er-los')].map((e) => parseFloat(e.textContent.replace(/,/g, '')));
        return Number.isFinite(you + them) && (s.classList.contains('lost') !== them > you || s.classList.contains('won') !== you > them);
      });
      // yours is blue and the other side's orange, at full strength unless that side lost
      const ink = (v) => {
        const p = q('.er').appendChild(document.createElement('i'));
        p.style.color = `var(${v})`;
        const c = getComputedStyle(p).color;
        p.remove();
        return c;
      }, [blue, orange] = ['--er-you', '--er-ai'].map(ink);
      const wrongInk = scores.filter((s) => (getComputedStyle(s.querySelector('b')).color === blue) === s.classList.contains('lost')
        || (getComputedStyle(s.querySelector('.er-los')).color === orange) === s.classList.contains('won'));
      check('in a score you are blue and the other side is orange, the loser dimmed', scores.length > 3 && !wrongInk.length, scores.length + ' scores, ' + wrongInk.length + ' wrong');
      check('a score knows the side that won, and reads "to" between its numbers', scores.length > 3 && !dim.length && scores.every((s) => s.querySelector('.er-dash').getAttribute('aria-label') === 'to'),
        scores.length + ' scores, ' + dim.length + ' wrong');

      // the bars of a list have the same length to run and their numbers stand under each other, with or without a Replay
      ER.go({area: 'tactics', part: 'points'});
      await wait(900);
      const spread = (v) => Math.max(...v) - Math.min(...v), at = (e) => e.getBoundingClientRect();
      const lists = qa('.er-bars').filter((b) => seen(b) && b.querySelector('.er-prow')).map((b) => [...b.querySelectorAll('.er-prow .er-meter')].filter((m) => m.querySelector('.er-track')));
      check('the bars of a list have the same length to run, and their numbers one column', lists.length === 2 && lists.every((l) => l.length > 3 && spread(l.map((m) => at(m.querySelector('.er-track')).width)) < 1
        && spread(l.map((m) => at(m.querySelector('.er-val')).left)) < 1), lists.map((l) => l.length + ' bars').join(', '));
      // a Replay beside a bar is named after its row as this side words it: the markup holds the other side's words too
      const sides = qa('[data-side]').filter(seen).map((b) => b.dataset.side), off = [];
      let named = 0;
      for (const s of sides.length ? sides : ['']) {
        if (s) {
          q('[data-side="' + s + '"]').click();
          await until(() => q('.er-page').classList.contains('er-people') === (s === 'people'), 8000);
          await wait(900);
        }
        qa('.er-prow button[aria-label]').filter(seen).forEach((b) => {
          const row = b.closest('.er-row').querySelector('span').innerText.replace(/\s+/g, ' ').trim(), says = b.getAttribute('aria-label');
          named += 1;
          if (says !== ER.tr('Replay these points: {0}', row)) off.push(says);
        });
      }
      if (sides.length) q('[data-side="ai"]').click();
      await until(() => !sides.length || !q('.er-page').classList.contains('er-people'), 8000);
      if (!named) skip('each Replay is named after its row, on both sides', 'no points to replay');
      else check('each Replay is named after its row, on both sides', !off.length, named + ' buttons' + (off.length ? '; ' + off.slice(0, 2).join('; ') : ''));
      // the ball ends its bar and the ring stands at what it is compared with, on one scale: 40 is twice as far as 20
      ER.go({area: 'progress', part: 'compare'});
      await wait(900);
      const pairs = qa('.er-cmp').filter((c) => seen(c) && c.querySelector('.er-ref') && !c.querySelector('.er-none')).map((c) => {
        const x0 = at(c.querySelector('.er-track')).left, fill = c.querySelector('.er-fill'), ring = c.querySelector('.er-ref');
        return [(at(fill).right - x0) / parseFloat(fill.style.width), (at(ring).left + at(ring).width / 2 - x0) / parseFloat(ring.style.left)];
      });
      if (new Set(ER.rows('matches').filter((m) => m.level === ER.level()).map((m) => m.result)).size < 2) skip('a ball and the ring it is compared with stand on one scale', 'no match won, or none lost, at this level');
      else check('a ball and the ring it is compared with stand on one scale', pairs.length > 4 && pairs.every(([a, b]) => Math.abs(a - b) * 100 < 1.5), pairs.length + ' bars');

      // the misses as piles of small balls: one ball a miss, or as many as the legend says when a pile would not fit
      ER.go({area: 'shots', part: 'misses'});
      const piles = [];
      for (const scope of ['recent', 'all']) {
        q('#sx-scope [data-scope="' + scope + '"]').click();
        await wait(250);
        const per = Number((q('[data-draw="sx-heap"]').textContent.match(/about ([\d,]+)/) || ['', '1'])[1].replace(/,/g, ''));
        qa('[data-draw="sx-groups"] > li').forEach((li) => {
          const svg = li.querySelector('.er-heap'), of = (w) => Number(((li.querySelector('.er-heaprow p') || {textContent: ''}).textContent.replace(/,/g, '').match(new RegExp('(\\d+) ' + w)) || [0, 0])[1]);
          if (!svg) return;
          const want = [of('into the net'), of('on your own side') + of('short of the net'), of('long'), of('wide'), of('not reached')].reduce((s, n) => s + (n ? Math.max(1, Math.round(n / per)) : 0), 0);
          const balls = [...svg.querySelectorAll('circle')], out = balls.filter((c) => Number(c.getAttribute('cx')) < 1.9 || Number(c.getAttribute('cx')) > 154.1 || Number(c.getAttribute('cy')) < 1.9);
          piles.push(balls.length === want && !out.length ? '' : scope + ': ' + balls.length + ' balls for ' + want + ', ' + out.length + ' outside');
        });
      }
      q('#sx-scope [data-scope="recent"]').click();
      if (!piles.length) skip('each miss is a ball in its pile, as many as the legend says', 'no kind of ball stands out');
      else check('each miss is a ball in its pile, as many as the legend says', piles.every((p) => !p), piles.length + ' rows' + (piles.some(Boolean) ? '; ' + piles.filter(Boolean).slice(0, 3).join('; ') : ''));

      // Older and Newer: the one that leads nowhere says so, does nothing and keeps the focus
      ER.go({area: 'review', part: 'sessions'});
      const days = ER.rows('sessions'), older = q('#session-prev'), newer = q('#session-next'), spent = (b) => b.getAttribute('aria-disabled') === 'true';
      if (days.length < 2) skip('Older and Newer say when there is nothing further', 'one session');
      else {
        ER.set({session: days[days.length - 1].key});
        const end = await until(() => spent(newer) && !spent(older), 3000);
        newer.focus();
        newer.click();
        await wait(100);
        const kept = ER.sessionKey() === days[days.length - 1].key && document.activeElement === newer;
        ER.set({session: days[0].key});
        const start = await until(() => spent(older) && !spent(newer), 3000);
        ER.set({session: days[days.length - 1].key});
        await until(() => spent(newer), 3000);
        check('Older and Newer say when there is nothing further, and keep the focus', !!end && kept && !!start, 'newest ' + !!end + ', kept ' + kept + ', oldest ' + !!start);
      }
      // Jump to starts with the page's headline when that stands for the first section's title, and marks one place
      window.scrollTo(0, 0);
      await wait(150);
      q('#find .er-finderbtn').click();
      const listed = qa('#find .er-findermenu button');
      check("Jump to starts with the page's headline and marks where you are", listed.length && bare(listed[0].textContent) === bare(q('#area-review .er-areasay').textContent)
        && listed.filter((b) => b.hasAttribute('aria-current')).length === 1 && listed[0].hasAttribute('aria-current'), listed.slice(0, 2).map((b) => b.textContent).join(' / '));
      q('#find .er-finderbtn').click();

      // the longest rally of the last session: its shots, counted again; it plays when asked and stops when asked
      ER.go({area: 'overview', part: ''});
      const mine = new Set(ER.rows('matches').filter((m) => m.session === days[days.length - 1].key).map((m) => m.key));
      const most = Math.max(0, ...ER.rows('points').filter((p) => mine.has(p.match)).map((p) => p.hits)), host = q('[data-draw="longest-rally"][data-scope="last"]');
      if (most < 2) skip('the longest rally: its shots counted, played and stopped when asked', 'no rally in the last session');
      else {
        const ball = await until(() => host.querySelector('.ball')), on = () => host.querySelector('.er-rpic').classList.contains('on'), where = () => ball.getAttribute('cx') + ',' + ball.getAttribute('cy');
        const play = host.querySelector('.er-rbtn'), label = () => play.querySelector('.er-swap > :not(.off)').textContent;
        await wait(1000);
        if (on()) play.click();
        const rest = where(), shut = label();
        play.click();
        const plays = await until(() => on() && where() !== rest, 2000), said = label();
        play.click();
        check('the longest rally: its shots counted, played and stopped when asked', host.querySelector('dd').textContent.startsWith(most + ' ') && !!plays && shut === 'Play the rally' && said === 'Stop' && !on() && where() === rest
          && [...host.querySelectorAll('.er-rend')].map((e) => e.textContent).join() === 'You,AI', most + ' shots; ' + shut + ', ' + said + ', at rest again ' + (where() === rest));
        // Watch in 3D: this window is in 3D, its next point too, and the view picked before is back when it closes
        const picked = () => q('#replay-view [aria-pressed="true"]').dataset.view, deep = () => picked() === '3d' && !!q('#viewer #chart-replay svg.er-r3d'), first = picked();
        [...host.querySelectorAll('.er-rbtn')].pop().click();
        const opened = await until(deep, 6000);
        q('#replay-prev').click();
        await wait(300);
        const still = deep();
        q('#viewer-close').click();
        ER.go({area: 'review', part: 'replay'});
        const back = await until(() => picked() === first && q('#match-replay #chart-replay svg') && !q('#chart-replay svg.er-r3d'), 4000);
        check('Watch in 3D opens the rally in 3D and gives your own view back when it closes', first === '2d' && !!opened && still && !!back,
          [first, 'opened ' + !!opened, 'next ' + still, 'after ' + picked() + (back ? '' : ', drawn in 3D')].join(', '));
      }

      // the typefaces are part of the file, and nothing is fetched from another place
      const plain = (f) => f.replace(/["']/g, '').trim(), faces = [...document.fonts], away = performance.getEntriesByType('resource').map((r) => r.name).filter((u) => !/^(data|blob):/.test(u) && !u.startsWith(location.origin));
      const used = ['#area-overview .er-areasay', '#area-overview .er-muted', '.er-score b'].map((s) => plain(getComputedStyle(q(s)).fontFamily.split(',')[0]));
      check("the page is set in the file's own typefaces, and nothing comes from elsewhere", new Set(used).size === 2 && used.every((u) => faces.some((f) => plain(f.family) === u)) && faces.every((f) => f.status === 'loaded') && !away.length,
        used.join(', ') + '; ' + faces.map((f) => plain(f.family) + ' ' + f.weight + ' ' + f.status).join(', ') + (away.length ? '; ' + away.slice(0, 2).join(' ') : ''));

      // a rule that looks into a box (:has) has the browser restyle the whole box at every small change inside it, and a
      // colour of its own for selected text does that for every word: a moving picture then costs five times as much
      const dear = [], look = (list) => [...list].forEach((r) => {
        if (/:has\((?!> \.er-rwho)|::selection/.test(r.selectorText || '')) dear.push(r.selectorText);
        if (r.cssRules) look(r.cssRules);
      });
      [...document.styleSheets].forEach((s) => look(s.cssRules));
      check('no style rule makes every small change dear', !dear.length, dear.slice(0, 3).join(' | '));

      // two drawings with one name: the later one would silently take the other's place, so it is an error
      const e0 = window.__errors.length;
      [0, 1].forEach(() => dash.draw('page-test', () => {}));
      const told = window.__errors.length === e0 + 1 && /share this name/.test(window.__errors[e0]);
      window.__errors.length = e0;
      check('two drawings with one name are reported', told);

      // printed from one part of one area: every area, every part under its own title, no button and no rally; then the
      // page as it was, with what was open and where it was scrolled to
      const form = q('[data-draw="ov-form"]'), tall = () => (form.querySelector('svg') || {viewBox: {baseVal: {height: 0}}}).viewBox.baseVal.height;
      form.style.width = '460px';        // as wide on paper as on screen: the height alone tells the two apart
      ER.go({area: 'shots', part: 'explorer'});
      await wait(300);
      const state = () => [ER.area(), ER.part(), bare(q('#area-shots .er-areasay').textContent), qa('.er-area').filter(seen).length, qa('.er-aside').length, root.classList.contains('pdf'), tall()].join(' | ');
      const open = () => qa('details').map((d) => +d.open).join(''), full = q('#findings .er-more');
      if (full) full.open = true;
      scrollTo(0, 900);
      const was = state(), high = tall(), folds = open(), spot = scrollY;
      window.dispatchEvent(new Event('beforeprint'));
      await wait(150);                   // the page is drawn as paper while the dialog is open: that can move it
      // A PDF is read by other programs: a colour run that repeats or lets light through is pink in Firefox and gone in
      // Windows, and so is a mask. And Firefox styles its printed copy once without the container and once with it:
      // what differs between the two loses its place or its text
      const boxes = qa('#dash-root :not(svg *)').filter((e) => e.getClientRects().length), called = (e) => e.getAttribute('class') || e.id || e.tagName;
      const runs = boxes.flatMap((e) => [null, '::before', '::after'].filter((p) => {
        const c = getComputedStyle(e, p), g = c.backgroundImage;
        return (!p || c.content !== 'none') && ((c.maskImage || c.webkitMaskImage || 'none') !== 'none'
          || (/gradient/.test(g) && (/repeating|rgba\(|\/ 0?\.\d|\/ 0\)/.test(g) || (/(^|, )repeat/.test(c.backgroundRepeat) && c.backgroundSize !== 'auto'))));
      }).map((p) => called(e) + (p || '')));
      const places = () => boxes.map((e) => {
        const r = e.getBoundingClientRect();
        return [r.left, r.top, r.width, r.height].map(Math.round) + ' ' + getComputedStyle(e).fontSize;
      });
      const held = places(), frames = boxes.filter((e) => getComputedStyle(e).containerType !== 'normal');
      frames.forEach((e) => (e.style.containerType = 'normal'));
      const free = places(), moved = boxes.map((e, i) => called(e) + ' ' + held[i] + ' to ' + free[i]).filter((s, i) => held[i] !== free[i]);
      frames.forEach((e) => (e.style.containerType = ''));
      check('on paper no colour run that a PDF reader draws wrong, and nothing follows the width', boxes.length > 1000 && frames.length > 0 && !runs.length && !moved.length,
        boxes.length + ' boxes' + (runs.length ? '; colour runs: ' + runs.slice(0, 3).join(', ') : '') + (moved.length ? '; follow the width: ' + moved.slice(-3).join(', ') : ''));
      const paper = {
        areas: qa('.er-area').filter(seen).length === 6 && !qa('.er-aside').length,
        names: qa('h1 .er-areaname').every((n) => n.offsetWidth > 1),
        parts: ['#session', '#patterns-card', '#plan', '#shots-groups', '#shots-find'].every((s) => seen(q(s))),
        buttons: !qa('.er-page .er-btn, .er-page .er-parts, .er-rbtn, .er-sxlist .er-sxgo').some(seen),
        list: !!q('.er-sxlist tbody tr') && getComputedStyle(q('.er-sxlist').closest('.er-tablewrap')).overflowX === 'visible',
        rally: !qa('[data-draw="longest-rally"]').some(seen),
        formHeight: !high || (tall() > 0 && tall() < high),
      };
      window.dispatchEvent(new Event('afterprint'));
      const lost = Object.keys(paper).filter((k) => !paper[k]);
      check('printed from a live page: every part under its own title, no controls', !lost.length, lost.length ? 'wrong: ' + lost.join(', ') : was);
      const back = await until(() => state() === was, 5000), kept = open() === folds, slid = Math.round(scrollY - spot);
      check('after printing the page is as it was: what was open, and where it was scrolled to', !!back && kept && Math.abs(slid) < 2 && spot > 0,
        back ? (kept ? '' : 'other sections open; ') + 'scrolled ' + slid + ' px' : was + ' became ' + state());
      form.style.width = '';
      ER.go({area: 'overview', part: ''});
    }

    // 9. nothing went wrong on the way
    check('no drawing errors', (window.__errors || []).length === 0, (window.__errors || []).join(' | '));
    check('no script errors', errs.length === 0, errs.join(' | '));
  };

  const start = () => run()
    .catch((e) => check('the test itself', false, String((e && e.stack) || e)))
    .then(() => fetch('/log', {method: 'POST', body: JSON.stringify({step: 'done', ua: navigator.userAgent, checks})}));
  if (document.readyState === 'complete') start();
  else window.addEventListener('load', start);
})();
