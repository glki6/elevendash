// elevendash app (app.py): the bar above the dashboard, behind the gear button once there is a dashboard. Import asks the app to copy new logs from the Quest (or the
// files picked) and rebuild; when it has new data the page reloads, and says what came in.
(() => {
  const A = window.__elevendashApp;
  const $ = (id) => document.getElementById(id);
  const zh = () => document.documentElement.lang === 'zh-Hant';
  const DONE = 'elevendash.app.done';
  const bar = {
    imp: $('ed-import'), files: $('ed-files'), input: $('ed-file-input'), msg: $('ed-msg'), setBtn: $('ed-set-btn'),
    set: $('ed-set'), help: $('ed-help'), log: $('ed-log'), quest: $('ed-quest'), hand: $('ed-hand'), theme: $('ed-theme'),
    lang: $('ed-lang'), setMsg: $('ed-set-msg'), home: $('ed-home'), folder: $('ed-folder'), shortcut: $('ed-shortcut'),
    rebuild: $('ed-rebuild'), version: $('ed-version'), quit: $('ed-quit'), restart: $('ed-restart'), phone: $('ed-phone'), phoneOn: $('ed-phone-on'),
    phoneBody: $('ed-phone-body'), phoneUrl: $('ed-phone-url'), phoneCopy: $('ed-phone-copy'), phoneNew: $('ed-phone-new'),
    phoneStartRow: $('ed-phone-startup-row'), phoneStart: $('ed-phone-startup'), phoneMsg: $('ed-phone-msg'), phoneQr: $('ed-phone-qr'),
  };
  let last = null;            // the last status
  let seq = null;             // jobs finished when this page first asked
  let mine = false;           // this page started the running job
  let picker = null;          // the patch picker waiting for its save: {reach(percent), fail(error)}
  let timer = 0;
  let stopped = false;

  // On the welcome page what the bar says also shows under the guide's buttons, where the eye is; the bar's own line
  // is then not read out a second time.
  const gs = $('ed-guide-status');
  if (gs) {
    bar.msg.removeAttribute('role');
    bar.msg.removeAttribute('aria-live');
  }
  // A choice in a list is plain text, so it cannot hold both languages as the rest of the panel does: it holds the
  // English, data-zh the Chinese, and the page's language picks which shows.
  const pickLang = () => {
    for (const o of document.querySelectorAll('option[data-zh]')) {
      if (!o.dataset.en) o.dataset.en = o.textContent;
      o.textContent = zh() ? o.dataset.zh : o.dataset.en;
    }
  };
  pickLang();
  new MutationObserver(pickLang).observe(document.documentElement, {attributes: true, attributeFilter: ['lang']});
  // a message in both languages; the page's language picks which shows. mirror: false keeps it off the guide.
  const say = (el, en, zhText, cls, mirror) => {
    const a = document.createElement('span');
    a.dataset.l = 'en';
    a.textContent = en;
    const b = document.createElement('span');
    b.dataset.l = 'zh';
    b.lang = 'zh-Hant';
    b.textContent = zhText;
    el.replaceChildren(a, b);
    el.className = 'ed-app-msg' + (cls ? ' ' + cls : '');
    delete el.dataset.stage;
    if (gs && el === bar.msg && mirror !== false) guideSay(en, zhText, cls);
  };
  const guideSay = (en, zhText, cls) => {
    if (!gs) return;
    const said = en + '|' + (cls || '');
    if (gs.dataset.said === said) return;      // the same line again: not read out again
    gs.dataset.said = said;
    const a = document.createElement('span'), b = document.createElement('span');
    a.dataset.l = 'en';
    a.textContent = en;
    b.dataset.l = 'zh';
    b.lang = 'zh-Hant';
    b.textContent = zhText;
    gs.replaceChildren(a, b);
    gs.className = 'ed-app-msg ed-guide-status' + (cls ? ' ' + cls : '');
    gs.hidden = !en;
  };
  const NO_MATCHES = ['The logs are in, but none of them holds a finished match yet. Play a match to the end in Eleven, then import again.',
    '記錄已匯入，但還沒有一場打完的比賽。在 Eleven 打完一場比賽後再匯入。'];
  const when = (iso, z = zh()) => {
    const d = new Date(iso);
    if (isNaN(d)) return '';
    return d.toLocaleString(z ? 'zh-Hant' : undefined, {weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'});
  };
  const plural = (n, one, many) => n + ' ' + (n === 1 ? one : many);

  const idle = (s) => {
    if (!s.logs) return say(bar.msg, 'No logs yet.', '還沒有記錄。', '', false);
    if (gs && s.built && !s.matches) return say(bar.msg, NO_MATCHES[0], NO_MATCHES[1]);
    const t = s.last_import ? when(s.last_import) : '';
    // after an import the new logs are compressed in the background: the dashboard is ready, this just says so
    const p = s.packing ? [' · compressing logs in the background', ' · 正在背景壓縮記錄'] : ['', ''];
    if (t) say(bar.msg, `${plural(s.logs, 'log', 'logs')} · last import ${t}${p[0]}`, `${s.logs} 個記錄 · 上次匯入 ${t}${p[1]}`, '', false);
    else say(bar.msg, plural(s.logs, 'log', 'logs') + p[0], `${s.logs} 個記錄${p[1]}`, '', false);
  };

  const showLog = (lines, open) => {
    bar.log.textContent = (lines || []).join('\n');
    bar.log.hidden = !open || !bar.log.textContent;
    bar.log.scrollTop = bar.log.scrollHeight;
  };

  // The app was updated and builds the dashboard again by itself (app.App.outdated): a line on top of the page says so,
  // as the bar is behind the gear. Without a text it goes.
  const updating = (en) => {
    let line = $('ed-update');
    if (!en) return line && line.remove();
    if (!line) {
      line = document.createElement('p');
      line.id = 'ed-update';
      line.setAttribute('role', 'status');
      document.body.prepend(line);
    }
    if (line.textContent !== en) line.textContent = en;
  };
  // the version that made this page; none on the welcome page
  const madeBy = (document.querySelector('meta[name=generator]') || {}).content;

  const busy = (s) => {
    [bar.imp, bar.files, bar.rebuild, guide.imp, guide.check].forEach((b) => b && (b.disabled = true));
    const step = (s.lines || []).filter((l) => l.trim()).slice(-1)[0] || '';
    const what = s.kind === 'site' ? ['Redrawing the dashboard…', '正在重繪儀表板…'] : s.kind === 'rebuild' || s.kind === 'patches'
      ? ['Rebuilding from the logs…', '正在從記錄重新建立…'] : s.kind === 'restore' ? ['Restoring the backup…', '正在還原備份…']
        : s.kind === 'share' ? ['Writing the dashboard to share…', '正在寫入要分享的儀表板…']
          : s.kind === 'logs' ? ['Exporting the logs…', '正在匯出記錄…']
            : s.kind === 'book' ? ['Reading the book…', 'Reading the book…']
              : s.kind === 'update' ? ['Building your dashboard again…', 'Building your dashboard again…'] : ['Importing…', '正在匯入…'];
    if (s.kind === 'update') updating(`Updating your dashboard for version ${s.version}. It takes about a minute, or longer with many matches.`);
    if (logs.go) logs.go.disabled = true;
    if (bk.add) bk.add.disabled = true;
    // A screen reader hears the stage once, not the log's latest line on every poll: the line sits beside it, unread.
    let line = bar.msg.querySelector('.ed-step');
    if (bar.msg.dataset.stage !== what[0] || !line) {
      say(bar.msg, what[0], what[1], '', false);
      bar.msg.dataset.stage = what[0];
      line = document.createElement('span');
      line.className = 'ed-step';
      line.setAttribute('aria-hidden', 'true');
      bar.msg.appendChild(line);
    }
    line.textContent = s.done != null ? ` ${s.done}%` : step ? ' ' + step.trim() : '';
    if (picker && s.kind === 'patches') picker.reach(s.done);
    guideSay(what[0] + (s.kind === 'quest' ? ' The first import takes a minute or two.' : ''), what[1] + (s.kind === 'quest' ? '第一次匯入需要一兩分鐘。' : ''));
    showLog(s.lines, mine);
  };

  const finished = (s) => {
    const r = s.result || {};
    [bar.imp, bar.files, bar.rebuild].forEach((b) => (b.disabled = false));
    guideFree();
    showLog(s.lines, false);
    if (picker && s.kind === 'patches') {
      if (r.ok) picker.reach(100);
      else picker.fail(Error(r.message));
      picker = null;
    }
    if (r.ok && r.changed) {
      try {
        if (s.kind !== 'patches') sessionStorage.setItem(DONE, JSON.stringify(r));      // the page itself shows that one
      } catch (e) {
        // the message is lost, the reload is not
      }
      say(bar.msg, 'Done. Loading your dashboard…', '完成，正在載入儀表板…', 'ok');
      setTimeout(() => location.reload(), 300);
      return true;
    }
    bar.help.hidden = r.code !== 'unreachable' || !!gs;      // on the welcome page the guide says it, beside its buttons
    if (r.code === 'logs') {
      const what = {game: ['game lines', '比賽的行'], dashboard: ['dashboard data only', '只有儀表板資料'], full: ['every line', '每一行']}[r.keep] || ['', ''];
      const en = `Logs exported: ${r.file} (${plural(r.n.logs, 'log', 'logs')}, ${what[0]}, ${mb(r.n.bytes)} MB). Your tokens and other people's details are taken out.`;
      const zhText = `已匯出記錄：${r.file}（${r.n.logs} 個記錄，${what[1]}，${mb(r.n.bytes)} MB）。你的權杖和其他人的資料都已拿掉。`;
      say(bar.msg, en, zhText, 'ok');
      if (logs.msg) say(logs.msg, en, zhText, 'ok');
      if (mine) openSub('export/logs');
    } else if (!r.ok && s.kind === 'logs') {
      say(bar.msg, 'Not exported: ' + (r.message || 'the logs could not be read'), '未能匯出：' + (r.message || '無法讀取記錄'), 'bad');
      if (logs.msg) say(logs.msg, 'Not exported: ' + (r.message || 'the logs could not be read'), '未能匯出：' + (r.message || '無法讀取記錄'), 'bad');
    } else if (s.kind === 'book') {
      bookDone(r, s);          // one of the books picked is in, or not: the next one goes, or what happened is said
    } else if (r.code === 'shared') {
      const en = `Dashboard to share written: ${r.file} (${plural(r.n, 'match', 'matches')}). It holds those matches only, as match data.`;
      const zh = `已寫入要分享的儀表板：${r.file}（${r.n} 場比賽）。裡面只有這些比賽的比賽資料。`;
      say(bar.msg, en, zh, 'ok');
      if (share) say(share.msg, en, zh, 'ok');
      if (mine) openSub('share');
    } else if (!r.ok && s.kind === 'share') {
      say(bar.msg, 'Not shared: ' + (r.message || 'the dashboard could not be built'), '未能分享：' + (r.message || '無法建立儀表板'), 'bad');
      if (share) say(share.msg, 'Not shared: ' + (r.message || 'the dashboard could not be built'), '未能分享：' + (r.message || '無法建立儀表板'), 'bad');
    } else if (r.code === 'nothing') {
      say(bar.msg, 'No new logs on the Quest. Play a session and import again.', '頭戴裝置上沒有新記錄。打完一場再匯入。', 'ok');
      if (s.kind === 'files') say(bar.msg, 'Those logs are already in.', '這些記錄已經匯入過了。', 'ok');
    } else if (r.code === 'no_matches') {
      say(bar.msg, NO_MATCHES[0], NO_MATCHES[1], 'ok');
    } else if (r.code === 'need_quest') {
      askQuest();
    } else if (r.code === 'unreachable' && gs) {
      say(bar.msg, 'The Quest did not answer. Is Eleven still open with File Sharing on? Check the connection again, then import.',
        '頭戴裝置沒有回應。Eleven 是否還開著，檔案分享也還在執行？請再檢查一次連線，然後匯入。', 'bad');
    } else if (r.code === 'unreachable') {
      say(bar.msg, 'The Quest did not answer.', '頭戴裝置沒有回應。', 'bad');
    } else if (!r.ok && s.kind === 'restore') {
      say(bar.msg, 'Not restored: ' + (r.message || 'the file could not be read'), '未能還原：' + (r.message || '無法讀取檔案'), 'bad');
    } else if (!r.ok) {
      say(bar.msg, 'Something went wrong. The details are below.', '發生錯誤，詳情如下。', 'bad');
      showLog(s.lines, true);
    }
    return false;
  };

  // The import report: logs the last build could not read as usual, and why (health.py). Hidden until there is one;
  // Hide puts it away until the next build has something to say.
  const HID = 'elevendash.app.report';
  const two = (en, zhText) => {
    const a = document.createElement('span'), b = document.createElement('span');
    a.dataset.l = 'en';
    a.textContent = en;
    b.dataset.l = 'zh';
    b.lang = 'zh-Hant';
    b.textContent = zhText;
    return [a, b];
  };
  const showReport = (rep) => {
    const box = $('ed-report');
    if (!box) return;
    const names = rep && rep.problems ? Object.keys(rep.problems) : [];
    let hid = '';
    try {
      hid = sessionStorage.getItem(HID) || '';
    } catch (e) {
      // shown again, then
    }
    box.hidden = !names.length || hid === rep.at;
    if (box.hidden) return;
    $('ed-report-head').replaceChildren(...two(names.length === 1 ? '1 log did not read as expected' : `${names.length} logs did not read as expected`,
      `有 ${names.length} 個記錄的讀取結果不如預期`));
    $('ed-report-list').replaceChildren(...names.map((n) => {
      const li = document.createElement('li'), code = document.createElement('code');
      code.textContent = n;
      li.append(code, ': ', ...two(rep.problems[n].map((p) => p.en).join('; '), rep.problems[n].map((p) => p.zh).join('；')));
      return li;
    }));
    $('ed-report-hide').onclick = () => {
      try {
        sessionStorage.setItem(HID, rep.at);
      } catch (e) {
        // hidden for this page only
      }
      box.hidden = true;
    };
  };

  // The welcome page's guide: check the headset connection step by step (the app asks the headset for its list of
  // logs, nothing else), then import.
  const guide = {form: $('ed-guide-form'), quest: $('ed-guide-quest'), check: $('ed-guide-check'), list: $('ed-guide-checks'), imp: $('ed-guide-import')};
  let guideOk = false, checking = false;      // the last check passed; a check is running
  // the guide's buttons once a job or a check is over: Import again as soon as the connection checked out
  const guideFree = () => {
    if (!guide.imp) return;
    guide.check.disabled = checking;
    guide.imp.disabled = checking || !guideOk;
  };
  // no address to import from: ask for it where it is typed, the guide on the welcome page or Settings
  const askQuest = () => {
    if (guide.quest) {
      say(bar.msg, "Type the Quest's address above and check the connection first.", '請先在上面輸入頭戴裝置位址並檢查連線。', 'bad');
      return guide.quest.focus();
    }
    say(bar.msg, "Enter the Quest's address in Settings first.", '請先在「設定」中輸入頭戴裝置位址。', 'bad');
    openSettings(true);
  };
  const STEPS = [
    ['address', ['That is an address.', '位址格式正確。'],
      ['That does not look like an address. It is numbers with dots, then a colon and a number, such as 192.168.1.20:8090.', '這看起來不像位址。位址是用點分隔的數字，加上冒號和一個數字，例如 192.168.1.20:8090。']],
    ['reach', ['Something answers at that address.', '該位址有回應。'],
      ['Nothing answers at that address. Is the headset awake with Eleven open, and on the same Wi-Fi as this computer? Check the numbers against the headset.', '該位址沒有回應。頭戴裝置是否醒著並開著 Eleven，而且與這部電腦連上同一個 Wi-Fi？請對照頭戴裝置上的數字。']],
    ['sharing', ["It is Eleven's File Sharing.", '這是 Eleven 的檔案分享。'],
      ["Something answers there, but it is not Eleven's File Sharing. In Eleven, start it under Settings › Network Settings › File Sharing, and check the number after the colon.", '那裡有回應，但不是 Eleven 的檔案分享。請在 Eleven 的「設定 › 網路設定 › 檔案分享」啟動它，並檢查冒號後面的數字。']],
    ['logs', null, ['File Sharing is on, but the headset has no game logs yet. Play a match, then check again.', '檔案分享已啟動，但頭戴裝置上還沒有遊戲記錄。打一場比賽後再檢查一次。']],
  ];
  const PORT_BAD = ['The number after the colon is not one File Sharing uses. It is a number from 1 to 65535, such as 8090: check it against the headset.',
    '冒號後面的數字不是檔案分享會用的數字。它是 1 到 65535 之間的數字，例如 8090：請對照頭戴裝置上的數字。'];
  const showChecks = (r, pending) => {
    const by = new Map((r.steps || []).map((s) => [s.step, s]));
    guide.list.hidden = false;
    guide.list.replaceChildren(...STEPS.map(([id, ok, bad], i) => {
      const s = by.get(id), li = document.createElement('li'), mark = document.createElement('b');
      li.className = !s ? 'wait' : s.ok ? 'ok' : 'bad';
      mark.textContent = !s ? (pending && !i ? '…' : '·') : s.ok ? '✓' : '✗';
      mark.setAttribute('aria-hidden', 'true');
      const text = !s ? (pending && !i ? ['Checking… This can take a few seconds.', '正在檢查…可能需要幾秒鐘。'] : ['Not checked yet.', '尚未檢查。'])
        : !s.ok ? (id === 'address' && r.why === 'port' ? PORT_BAD : bad)
        : ok || [r.logs === 1 ? '1 game log found.' : `${r.logs} game logs found.`, `找到 ${r.logs} 個遊戲記錄。`];
      const span = document.createElement('span');
      span.append(...two(text[0], text[1]));
      li.append(mark, span);
      return li;
    }));
    if (pending) return;
    guideOk = !!r.ok;
    guide.imp.disabled = !r.ok;
    if (r.ok) guide.imp.focus();
  };
  if (guide.form) {
    guide.form.addEventListener('submit', async (e) => {
      e.preventDefault();
      checking = true;
      guide.check.disabled = true;
      guide.imp.disabled = true;
      guide.form.setAttribute('aria-busy', 'true');
      guideSay('', '');
      showChecks({steps: [], ok: false}, true);
      try {
        const r = await A.api('POST', '/api/check', {quest: guide.quest.value});
        if (r.host) guide.quest.value = r.host;
        checking = false;
        showChecks(r);
      } catch (err) {
        checking = false;
        guideOk = false;
        showChecks({steps: [], ok: false});
        say(bar.msg, 'The check could not run: ' + err.message, '無法檢查：' + err.message, 'bad');
      }
      guide.form.removeAttribute('aria-busy');
      guideFree();
    });
    guide.imp.addEventListener('click', async () => {
      guide.imp.disabled = true;
      guideSay('Starting the import…', '正在開始匯入…');
      try {
        render(await A.api('POST', '/api/settings', {quest: guide.quest.value}));
        start('quest');
      } catch (err) {
        guideFree();
        say(bar.msg, err.message, err.message, 'bad');
      }
    });
  }

  // Your data (Settings, on the computer only): a backup of the workspace, and the match data as tables
  const data = {box: $('ed-mine'), backup: $('ed-backup'), csv: $('ed-export-csv'), json: $('ed-export-json'), msg: $('ed-mine-msg'),
    restore: $('ed-restore'), restoreInput: $('ed-restore-input')};
  const mb = (n) => (n / 1048576).toFixed(n < 10485760 ? 1 : 0);
  const openSub = (sub) => A.api('POST', '/api/folder', {sub}).catch(() => {});
  data.backup.addEventListener('click', async () => {
    data.backup.disabled = true;
    say(data.msg, 'Writing the backup…', '正在寫入備份…');
    try {
      const r = await A.api('POST', '/api/backup');
      say(data.msg, `Backup written: ${r.file} (${plural(r.logs, 'log', 'logs')}, ${mb(r.bytes)} MB). It holds your account tokens: keep it on your own drives.`,
        `已寫入備份：${r.file}（${r.logs} 個記錄，${mb(r.bytes)} MB）。裡面有你的帳號權杖：請只放在自己的磁碟上。`, 'ok');
      openSub('backups');
    } catch (err) {
      say(data.msg, err.message, err.message, 'bad');
    }
    data.backup.disabled = false;
  });
  const exportAs = (format) => async () => {
    say(data.msg, 'Writing the export…', '正在寫入匯出檔…');
    try {
      const r = await A.api('POST', '/api/export', {format});
      const n = r.rows;
      say(data.msg, `Export written: ${r.dir} (${n.matches} matches, ${n.points} points, ${n.shots} shots; columns.txt says what the columns hold).`,
        `已寫入匯出檔：${r.dir}（${n.matches} 場比賽、${n.points} 分、${n.shots} 板；columns.txt 說明各欄的內容）。`, 'ok');
      openSub('export');
    } catch (err) {
      say(data.msg, err.message, err.message, 'bad');
    }
  };
  const diag = $('ed-diagnose');
  if (diag) {
    diag.addEventListener('click', async () => {
      diag.disabled = true;
      say(data.msg, 'Reading your logs for the report…', '正在讀取記錄以製作報告…');
      try {
        const r = await A.api('POST', '/api/diagnose');
        say(data.msg, `Report written: ${r.file}. Read it, then paste it into your report on GitHub (Issues).`,
          `已寫入報告：${r.file}。請先看一遍，再貼到 GitHub 的問題回報（Issues）裡。`, 'ok');
        openSub('diagnose');
      } catch (err) {
        say(data.msg, err.message, err.message, 'bad');
      }
      diag.disabled = false;
    });
  }
  data.csv.addEventListener('click', exportAs('csv'));
  data.json.addEventListener('click', exportAs('json'));

  // Export logs (Your data, on the computer only): a zip of the logs with tokens and other people's details taken
  // out, keeping game lines (the default), the dashboard's data only, or every line; of all the logs, or those picked
  const logs = {btn: $('ed-logs-btn'), box: $('ed-logs'), list: $('ed-logs-list'), go: $('ed-logs-go'), cancel: $('ed-logs-cancel'),
    msg: $('ed-logs-msg'), all: $('ed-logs-all')};
  let logRows = [];
  const logsKeep = () => (logs.box.querySelector('input[name=ed-logs-keep]:checked') || {}).value || 'game';
  const logsPicking = () => (logs.box.querySelector('input[name=ed-logs-which]:checked') || {}).value === 'pick';
  const logsPicked = () => [...logs.list.querySelectorAll('input:checked')].map((i) => i.value);
  const logsLabel = () => {
    if (!logs.go) return;
    const pick = logsPicking(), n = pick ? logsPicked().length : logRows.length;
    logs.go.replaceChildren(...(pick && !n ? two('Tick the logs to export', '請勾選要匯出的記錄')
      : two(pick ? `Export ${plural(n, 'log', 'logs')}` : `Export all ${plural(n, 'log', 'logs')}`,
        pick ? `匯出 ${n} 個記錄` : `匯出全部 ${n} 個記錄`)));
    logs.go.disabled = !n || !!(last && last.busy);
    logs.list.hidden = !pick;
  };
  const logsShow = (open) => {
    logs.box.hidden = !open;
    logs.btn.setAttribute('aria-expanded', String(open));
  };
  if (logs.btn) {
    logs.btn.addEventListener('click', async () => {
      const open = logs.box.hidden;
      logsShow(open);
      if (!open) return;
      logs.msg.textContent = '';
      logs.go.disabled = true;
      try {
        logRows = (await A.api('GET', '/api/logs')).logs;
      } catch (err) {
        return say(logs.msg, err.message, err.message, 'bad');
      }
      logs.all.replaceChildren(...two(`All ${plural(logRows.length, 'log', 'logs')}`, `全部 ${logRows.length} 個記錄`));
      const was = new Set(logsPicked());
      logs.list.replaceChildren(...logRows.map((r) => {
        const row = document.createElement('label'), box = document.createElement('input'), text = document.createElement('span');
        row.className = 'ed-app-check';
        box.type = 'checkbox';
        box.value = r.name;
        box.checked = was.has(r.name);
        text.append(...two(`${when(r.when, false)} · ${mb(r.bytes)} MB`, `${when(r.when, true)} · ${mb(r.bytes)} MB`));
        row.append(box, ' ', text);
        return row;
      }));
      logsLabel();
    });
    logs.box.addEventListener('change', logsLabel);
    logs.cancel.addEventListener('click', () => {
      logsShow(false);
      logs.btn.focus();
    });
    logs.go.addEventListener('click', async () => {
      const body = {keep: logsKeep(), lang: zh() ? 'zh' : 'en'};
      if (logsPicking()) body.logs = logsPicked();
      logs.go.disabled = true;
      say(logs.msg, 'Exporting… It takes about a second for each log.', '正在匯出…每個記錄大約需要一秒。');
      mine = true;
      try {
        const st = await A.api('POST', '/api/logs', body);
        if (st.httpStatus === 409) {
          mine = false;
          say(logs.msg, 'Something else is running. Try again when it is done.', '有其他工作正在執行，完成後再試。', 'bad');
        }
        render(st);
      } catch (err) {
        mine = false;
        say(logs.msg, 'Not exported: ' + err.message, '未能匯出：' + err.message, 'bad');
        logsLabel();
      }
      poll();
    });
  }
  if (data.restore) {
    data.restore.addEventListener('click', () => data.restoreInput.click());
    data.restoreInput.addEventListener('change', async () => {
      const file = data.restoreInput.files[0];
      data.restoreInput.value = '';
      if (!file) return;
      bar.msg.className = 'ed-app-msg';
      say(bar.msg, 'Copying the backup…', '正在複製備份…');
      mine = true;
      try {
        const s = await A.api('POST', '/api/restore', undefined, file);
        if (s.httpStatus === 409) mine = false;
        render(s);
      } catch (err) {
        mine = false;
        say(bar.msg, 'Not restored: ' + err.message, '未能還原：' + err.message, 'bad');
      }
      poll();
    });
  }

  // Share some matches (on the computer only): a button under the dashboard's "Matches you pick", which writes a
  // dashboard file of the picked matches alone, to send to a coach instead of the whole history
  let share = null;
  const shareUi = (s) => {
    const host = document.getElementById('pick-choose');
    if (!host || s.remote) return;
    if (!share) {
      const box = document.createElement('div'), btn = document.createElement('button'), note = document.createElement('small'),
        msg = document.createElement('span');
      box.className = 'ed-share';
      box.id = 'ed-share';
      btn.type = 'button';
      btn.className = 'ed-app-btn';
      btn.id = 'ed-share-btn';
      btn.append(...two('Share these matches…', '分享這些比賽…'));
      note.append(...two('Writes a dashboard file of only the matches picked above, to send to a coach. It is built as if they were all your matches: nothing of the others is in it, and no logs, tokens, account details, names or video links.',
        '寫出一個只含上面所選比賽的儀表板檔案，可傳給教練。它會當作你只有這些比賽來建立：檔案裡沒有其他比賽的任何資料，也沒有記錄、權杖、帳號資料、姓名或影片連結。'));
      msg.className = 'ed-app-msg';
      msg.setAttribute('role', 'status');
      box.append(btn, note, msg);
      host.append(box);
      share = {box, btn, msg};
      btn.addEventListener('click', async () => {
        const p = window.ER && window.ER.pick && window.ER.pick();
        const keys = p ? p.rows.map((r) => r.key) : [];
        if (!keys.length) return say(share.msg, 'Pick some matches above first.', '請先在上面選取比賽。', 'bad');
        say(share.msg, `Writing a dashboard of ${plural(keys.length, 'match', 'matches')}…`, `正在寫入 ${keys.length} 場比賽的儀表板…`);
        mine = true;
        try {
          const st = await A.api('POST', '/api/share', {matches: keys});
          if (st.httpStatus === 409) {
            mine = false;
            say(share.msg, 'Something else is running. Try again when it is done.', '有其他工作正在執行，完成後再試。', 'bad');
          }
          render(st);
        } catch (err) {
          mine = false;
          say(share.msg, 'Not shared: ' + err.message, '未能分享：' + err.message, 'bad');
        }
        poll();
      });
    }
    share.btn.disabled = !!s.busy;
  };

  // Ball machine manager (on the computer only). The dashboard's section lists what to train, the same picks as Train
  // this on the plan (window.ER.train). Add to the list below makes those items' presets one more change in In the
  // game, which lists what the game's ball machine file on the Quest holds and the changes made to it on the page;
  // Write to the Quest sends them (app.py machine_edit), Put back puts the copy kept before back. The phone gets a line
  // saying where it is.
  let mach = null, machAsked = false;
  const MACH_ZH = [
    [/^There is no ball machine file on the Quest yet/, '頭戴裝置上還沒有發球機檔案。請在 Eleven 開啟發球機，隨便儲存一次預設，然後再試。'],
    [/^The ball machine file on the Quest changed while this ran/, '執行期間頭戴裝置上的發球機檔案變了。請在 Eleven 關掉發球機選單後再試。'],
    [/^No Quest address yet/, '還沒有頭戴裝置位址：請先在「設定」中輸入。'],
    [/^An import is running/, '正在匯入，完成後再試。'],
    [/^The ball machine file is being written already/, '發球機檔案正在寫入中。'],
    [/^There is no copy of an earlier ball machine file/, '沒有可以放回的發球機檔案副本。'],
    [/^Pick at least one item to train/, '請至少選一個要訓練的項目。'],
    [/^These items have no ball machine settings/, '有些項目沒有發球機設定：請重新整理頁面後再選。'],
    [/^Nothing on the training plan needs work with ball machine settings/, '訓練計劃上需要練的項目都沒有發球機設定：請選一個已經做得好的項目。'],
  ];
  const machZh = (m) => (MACH_ZH.find(([re]) => re.test(m)) || [0, m])[1];
  const machPicks = () => (window.ER && window.ER.train ? window.ER.train() : null);
  const machState = () => {
    if (!mach || !mach.put) return;
    const t = machPicks();
    mach.put.disabled = mach.busy || !t || !t.any;
    mach.undo.disabled = mach.busy || mach.steps.length > 0;
    mach.read.disabled = mach.busy;
  };
  const machLink = (text, fn) => {
    const b = el('button', 'ed-app-link', text);
    b.type = 'button';
    b.disabled = mach.busy;
    b.addEventListener('click', fn);
    return b;
  };
  // A new name being typed where the name is (mach.naming: {key} for a preset, {id} for a drill, and text: what is
  // typed so far, kept through a redraw): the box with the whole name selected, so typing replaces it, then Save and
  // Cancel. Enter saves, Escape cancels, and the name unchanged just closes the box. A preset's number is part of it.
  const MACH_NAME = 40;
  const machNamer = (what, value) => {
    const box = el('span', 'ed-bm-namer'), inp = el('input', 'ed-bm-name'), first = mach.naming.text === undefined;
    inp.type = 'text';
    inp.maxLength = MACH_NAME;
    inp.size = Math.min(MACH_NAME, Math.max(12, value.length + 2));
    inp.value = first ? value : mach.naming.text;
    inp.setAttribute('aria-label', 'New name');
    inp.addEventListener('input', () => { mach.naming.text = inp.value; });
    setTimeout(() => {               // once it is on the page
      if (!inp.isConnected) return;
      inp.focus();
      if (first) inp.select();
    }, 0);
    mach.naming.text = inp.value;
    const to = (b) => { if (b) b.focus(); };       // the box is gone once redrawn: keep the keyboard nearby
    const stop = () => {
      mach.naming = null;
      machRender();
      to([...mach.now.querySelectorAll('[data-rename]')].find((b) => b.dataset.rename === (what.key || what.id)));
    };
    const save = () => (inp.value.trim() === value ? stop() : machSteps([Object.assign({do: 'rename', name: inp.value}, what)], () => {
      mach.naming = null;
      setTimeout(() => to(document.getElementById('ed-machine-write')), 0);
    }));
    inp.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        save();
      } else if (e.key === 'Escape') {
        e.preventDefault();
        stop();
      }
    });
    box.append(inp, ' ', machLink('Save', save), ' ', machLink('Cancel', stop));
    return box;
  };
  // What the Quest's ball machine file holds (app.py _machine_seen, machine.inventory): the plan's drills, the player's
  // own drills, their presets as the game lists them (a run of one number together) and the shots saved from play. Each
  // preset has a tick box and each drill its buttons. Changes are made on the page first (mach.steps, machine.edit's
  // steps; the list shows the file as they would leave it) and sent only by Write to the Quest.
  const machGame = (g) => {
    const parts = [];
    const part = (head, ...kids) => {
      const d = el('div', 'ed-bm-part');
      d.append(el('h4', '', head), ...kids);
      parts.push(d);
    };
    const list = (items) => {
      const ul = el('ul', 'ed-bm-nums');
      ul.append(...items);
      return ul;
    };
    const button = (text, fn) => {
      const b = el('button', 'ed-app-link', text);
      b.type = 'button';
      b.addEventListener('click', fn);
      return b;
    };
    const tick = (p) => {
      const naming = mach.naming && mach.naming.key === p.key;
      const lab = el(naming ? 'span' : 'label', 'ed-bm-tick'), box = el('input');
      box.type = 'checkbox';
      box.checked = mach.sel.has(p.key);
      box.addEventListener('change', () => {
        if (box.checked) mach.sel.add(p.key);
        else mach.sel.delete(p.key);
        if (naming) {
          mach.naming = null;
          return machRender();
        }
        machTools();
      });
      box.setAttribute('aria-label', p.name);
      lab.append(box, ' ', naming ? machNamer({key: p.key}, p.name) : p.name);
      return lab;
    };
    const row = (p, note) => {
      const li = el('li');
      li.append(tick(p));
      if (note) li.append(' ', el('small', '', note));
      return li;
    };
    const plan = arr(g.plan), drills = arr(g.drills), groups = arr(g.groups);
    part('From your training plan', plan.length
      ? list(plan.map((p) => row(p, p.drill ? (p.balls > 1 ? `in a drill of ${p.balls} that plays them in order` : 'a drill of its own')
        : p.on ? 'switched on' : 'off: switch it on in the game')))
      : el('p', '', 'None: add them from your picks above.'));
    if (g.drillsKnown) {
      part('Your drills', drills.length ? list(drills.map((d) => {
        // while it is renamed, an open drill drawn without details: a box in a summary would open and close it
        const naming = mach.naming && mach.naming.id === d.id;
        const li = el('li'), more = el(naming ? 'div' : 'details'), sum = el(naming ? 'div' : 'summary', naming ? 'ed-bm-open' : '',
          naming ? '' : d.name || 'A drill with no name');
        const ps = arr(d.presets);
        if (naming) sum.append(machNamer({id: d.id}, d.name || ''));
        sum.append(' ', el('small', '', `${plural(ps.length, 'preset', 'presets')}, ${ps.filter((x) => x.on).length} on`));
        more.open = mach.open.has(d.id);
        more.addEventListener('toggle', () => (more.open ? mach.open.add(d.id) : mach.open.delete(d.id)));
        more.append(sum);
        if (ps.length) {
          more.append(el('small', '', 'A tick switches a preset on in this drill.'), list(ps.map((x) => {
            const one = el('li'), lab = el('label', 'ed-bm-tick'), on = el('input');
            on.type = 'checkbox';
            on.checked = !!x.on;
            on.addEventListener('change', () => machSteps([{do: 'switch', id: d.id, key: x.key, on: on.checked}]));
            lab.append(on, ' ' + x.name);
            one.append(lab, ' ', button('Take out', () => machSteps([{do: 'out', id: d.id, key: x.key}])));
            return one;
          })));
        }
        const foot = el('p'), rn = button('Rename this drill', () => {
          mach.naming = {id: d.id};
          machRender();
        });
        rn.dataset.rename = d.id;
        rn.hidden = naming;
        foot.append(rn, naming ? '' : ' · ', button('Remove this drill', () => machSteps([{do: 'ungroup', id: d.id}])), ' ',
          el('small', '', 'its presets stay in your list'));
        more.append(foot);
        li.append(more);
        return li;
      })) : el('p', '', 'None of your own.'));
    }
    const rows = list(groups.map((x) => {
      const li = el('li'), ps = arr(x.presets);
      if (x.number) li.append(el('b', '', x.number), ' ');
      ps.forEach((p, i) => {
        if (i) li.append(' · ');
        li.append(tick(p));
        if (p.saved) li.append(' ', el('small', '', '(saved from play)'));
      });
      const on = ps.filter((p) => p.on).length;
      if (on) li.append(' ', el('small', '', `${on} on`));
      return li;
    }));
    const own = groups.reduce((n, x) => n + arr(x.presets).length, 0);
    const all = el('details'), sum = el('summary', '', `${plural(own, 'preset', 'presets')} of your own in the ball machine's list`);
    all.open = mach.openAll === null ? groups.length <= 12 : mach.openAll;
    all.addEventListener('toggle', () => { mach.openAll = all.open; });
    all.append(sum, own ? rows : el('p', '', 'None.'));
    part('Your presets', all);
    const foot = [g.saved ? `Shots you saved from play: ${g.saved}.` : '', "The game's built-in drills are part of the game, not of this file."];
    parts.push(el('p', 'ed-bm-foot', foot.filter(Boolean).join(' ')));
    return parts;
  };
  // The ticked presets in the order the list shows them, and what can be done with them (refilled as boxes are ticked;
  // the name box is the same element throughout, so what was typed stays).
  const machTicked = (g) => [...arr(g.plan), ...arr(g.groups).flatMap((x) => arr(x.presets))]
    .map((p) => p.key).filter((k) => mach.sel.has(k));
  const machTools = () => {
    const g = mach && (mach.view || mach.base);
    if (!g) return;
    if (mach.naming && mach.naming.key) {
      if ([...arr(g.plan), ...arr(g.groups).flatMap((x) => arr(x.presets))].some((x) => x.key === mach.naming.key)) {
        return mach.tools.replaceChildren(el('small', '', 'Type the new name in its place, number and all: Enter saves it, Escape keeps the old one.'));
      }
      mach.naming = null;
    }
    const keys = machTicked(g);
    if (!keys.length) {
      return mach.tools.replaceChildren(el('small', '', g.drillsKnown ? 'Tick presets to remove, rename or group them into a drill.'
        : 'Tick presets to remove or rename them.'));
    }
    const button = (text, fn) => {
      const b = el('button', 'ed-app-link', text);
      b.type = 'button';
      b.disabled = mach.busy;
      b.addEventListener('click', fn);
      return b;
    };
    const kids = [el('b', '', `${keys.length} ticked:`), button('Remove', () => machSteps(keys.map((key) => ({do: 'remove', key}))))];
    if (keys.length === 1) {
      const rn = button('Rename', () => {
        mach.naming = {key: keys[0]};
        machRender();
      });
      rn.dataset.rename = keys[0];
      kids.push(el('span', 'ed-bm-sep', '·'), rn);
    }
    if (g.drillsKnown) {
      kids.push(el('span', 'ed-bm-sep', '·'), mach.name, button('Make a drill', () => {
        const name = mach.name.value.trim();
        if (!name) return say(mach.msg, 'Name the new drill first.', '', 'bad');
        return machSteps([{do: 'drill', name, keys}], () => { mach.name.value = ''; });
      }));
      const drills = arr(g.drills);
      if (drills.length) {
        const pick = el('select', 'ed-bm-pick');
        pick.setAttribute('aria-label', 'Drill to put them in');
        for (const d of drills) {
          const o = el('option', '', d.name || 'A drill with no name');
          o.value = d.id;
          pick.append(o);
        }
        if (drills.some((d) => d.id === mach.into)) pick.value = mach.into;
        pick.addEventListener('change', () => { mach.into = pick.value; });
        kids.push(el('span', 'ed-bm-sep', '·'), button('Put in', () => {
          const d = drills.find((x) => x.id === pick.value);
          const have = new Set(arr(d && d.presets).map((x) => x.key)), add = keys.filter((k) => !have.has(k));
          if (!d || !add.length) return say(mach.msg, 'Those presets are in that drill already.', '', 'bad');
          return machSteps(add.map((key) => ({do: 'add', id: d.id, key})));
        }), pick);
      }
    }
    mach.tools.replaceChildren(...kids);
  };
  // The file as these changes would leave it (app.py machine_edit, nothing written), one preview at a time (mach.wait):
  // on success they become the changes (steps, acts: how many steps each action made, view, changes, and sha: the file
  // they were shown on, which Write sends back) and '' is returned; else nothing changes and the reason is returned.
  const machPreview = async (steps, acts) => {
    if (!steps.length) {
      Object.assign(mach, {steps: [], acts: [], view: null, changes: [], sha: '', result: ''});
      return '';
    }
    mach.wait = true;
    try {
      const r = await A.api('POST', '/api/machine', {action: 'edit', changes: steps});
      Object.assign(mach, {steps, acts, view: r.game, changes: arr(r.changes), sha: r.base, result: r.result});
      return '';
    } catch (err) {
      return err.message;
    } finally {
      mach.wait = false;
    }
  };
  const machSteps = async (steps, done) => {
    if (mach.busy || mach.wait) return;
    const why = await machPreview([...mach.steps, ...steps], [...mach.acts, steps.length]);
    if (why) {
      say(mach.msg, why, '', 'bad');
    } else {
      say(mach.msg, '', '');
      if (steps.some((x) => ['remove', 'drill', 'add', 'plan', 'rename'].includes(x.do))) mach.sel.clear();
      if (done) done();
    }
    machRender();
  };
  const machDrop = () => {
    Object.assign(mach, {steps: [], acts: [], view: null, changes: [], sha: '', result: '', naming: null});
    mach.sel.clear();
  };
  const machPending = () => {
    const box = el('div', 'ed-bm-pending'), row = el('div', 'ed-machine-row'), ul = el('ul', 'ed-bm-nums');
    ul.append(...mach.changes.map((c) => el('li', '', c)));
    const write = el('button', 'ed-app-btn ed-app-main', 'Write to the Quest'), back = el('button', 'ed-app-link', 'Undo the last change'),
      drop = el('button', 'ed-app-link', 'Discard the changes');
    for (const b of [write, back, drop]) {
      b.type = 'button';
      b.disabled = mach.busy;
    }
    write.id = 'ed-machine-write';
    write.addEventListener('click', machWrite);
    back.addEventListener('click', async () => {          // the last action, all the steps it made
      if (mach.busy || mach.wait || !mach.acts.length) return;
      const n = mach.acts[mach.acts.length - 1];
      const why = await machPreview(mach.steps.slice(0, -n), mach.acts.slice(0, -1));
      say(mach.msg, why, '', why ? 'bad' : '');
      machRender();
    });
    drop.addEventListener('click', () => {
      if (mach.busy || mach.wait) return;
      machDrop();
      say(mach.msg, '', '');
      machRender();
    });
    row.append(write, back, drop);
    box.append(el('h4', '', `Not written to the Quest yet: ${plural(mach.changes.length, 'change', 'changes')}`), ul, row,
      el('small', '', 'Eleven must be open with File Sharing on. A copy of the file is kept first, so Put back undoes them all.'));
    mach.pend = box;
    return box;
  };
  const machWrite = async () => {
    if (mach.busy || mach.wait || !mach.steps.length) return;
    mach.busy = true;
    machRender();
    say(mach.msg, 'Writing your changes to the ball machine file on the Quest…', '');
    try {
      const r = await A.api('POST', '/api/machine', {action: 'edit', changes: mach.steps, base: mach.sha, result: mach.result});
      machDrop();
      say(mach.msg, r.same ? 'Nothing to write: the file on the Quest holds that already.'
        : `Done: ${plural(arr(r.changes).length, 'change', 'changes')} written to the Quest, with a copy of the file before kept for Put back. ` +
          'Quit Eleven and start it again, then Practice › Ball machine.', '', 'ok');
    } catch (err) {
      mach.busy = false;
      if (err.status === 412) return mach.run('read', err.message);     // shown again on what the Quest holds now
      if (err.status === 502) say(mach.msg, 'The Quest did not answer. Is Eleven open with File Sharing on?', '', 'bad');
      else say(mach.msg, err.message, '', 'bad');
    }
    mach.busy = false;
    try {
      machShow(await A.api('GET', '/api/machine'));
    } catch (e) {
      machRender();
    }
  };
  const machRender = () => {
    const g = mach.base;
    if (!g) {
      mach.when.textContent = 'Not read yet. With Eleven open and File Sharing on, Read the Quest lists what its ball machine holds.';
      mach.list.replaceChildren();
      return machState();
    }
    mach.when.textContent = mach.view ? 'As your changes would leave it: not written to the Quest yet.'
      : g.written ? `As written on ${when(g.at, false)}. Eleven takes it when it starts: quit it and start it again.`
        : `As read from the Quest on ${when(g.at, false)}.`;
    machTools();
    mach.pend = null;
    mach.list.replaceChildren(...(mach.steps.length ? [machPending()] : []), mach.tools, ...machGame(mach.view || g));
    machState();
  };
  const machShow = (v) => {
    if (!mach || !mach.undo) return;
    mach.undo.hidden = !v.undo;
    if (v.undo) mach.undo.replaceChildren(...two(`Put back the file from ${when(v.undo, false)}`, `放回 ${when(v.undo, true)} 的檔案`));
    mach.base = v.game && Array.isArray(v.game.plan) ? v.game : null;
    machRender();
  };
  const machineUi = async (s) => {
    const host = document.getElementById('bm-act');
    if (!host || !s.built) return;
    const noapp = document.getElementById('bm-noapp');
    if (noapp) noapp.hidden = true;
    if (!mach) {
      const box = document.createElement('div');
      box.className = 'ed-share ed-bm';
      box.id = 'ed-machine';
      if (s.remote) {
        const note = document.createElement('small');
        note.append(...two("The ball machine manager is on the dashboard on your computer, where the app runs: it writes to the Quest from there.",
          '發球機管理在電腦上的儀表板裡，也就是 app 執行的地方：它從那裡寫入頭戴裝置。'));
        box.append(note);
        host.append(box);
        mach = {box};
        return;
      }
      const row = document.createElement('div'), put = document.createElement('button'), undo = document.createElement('button'),
        msg = document.createElement('span'), now = document.createElement('div');
      row.className = 'ed-machine-row';
      put.type = undo.type = 'button';
      put.className = 'ed-app-btn ed-app-main ed-bm-go';
      put.id = 'ed-machine-put';
      put.append(...two('Add to the list below', '加到下面的清單'));
      undo.className = 'ed-app-link';
      undo.id = 'ed-machine-undo';
      undo.hidden = true;
      msg.className = 'ed-app-msg';
      msg.setAttribute('role', 'status');
      now.className = 'ed-bm-now';
      now.id = 'ed-machine-now';
      const nowHead = el('div', 'ed-machine-row'), read = el('button', 'ed-app-link', 'Read the Quest'),
        whenP = el('p', 'ed-bm-when'), list = el('div', 'ed-bm-list');
      read.type = 'button';
      read.id = 'ed-machine-read';
      nowHead.append(el('h3', '', 'In the game'), read, undo);
      now.append(nowHead, whenP, list);
      row.append(put);
      box.append(row, msg, now);
      host.append(box);
      const name = el('input', 'ed-bm-name');
      name.type = 'text';
      name.maxLength = MACH_NAME;
      name.placeholder = 'New drill name';
      name.setAttribute('aria-label', 'New drill name');
      mach = {box, put, undo, read, msg, now, when: whenP, list, busy: false, wait: false, base: null, view: null, steps: [], acts: [],
        changes: [], sha: '', result: '', sel: new Set(), open: new Set(), openAll: null, into: '', naming: null, pend: null,
        tools: el('div', 'ed-bm-tools'), name};
      // Read the Quest and Put back (note: said once a read has shown the changes again). True when it went through.
      mach.run = async (action, note) => {
        if (mach.busy || mach.wait) return false;
        mach.busy = true;
        put.disabled = undo.disabled = read.disabled = true;
        say(msg, action === 'undo' ? 'Putting the earlier file back…' : 'Reading the ball machine file on the Quest…',
          action === 'undo' ? '正在放回先前的檔案…' : '正在讀取頭戴裝置上的發球機檔案…');
        let ok = false;
        try {
          const r = await A.api('POST', '/api/machine', {action});
          ok = true;
          if (action === 'read') {
            say(msg, '', '');
            const why = mach.steps.length ? await machPreview(mach.steps, mach.acts) : '';   // shown again on the file read
            if (why) {
              machDrop();
              say(msg, 'Your changes could not be made on the file as it is now, so they are dropped. ' + why, '', 'bad');
            } else if (note) {
              say(msg, note, '', 'bad');
            }
            machShow(r);
          } else {
            say(msg, 'Done: the earlier file is back on the Quest. Quit Eleven and start it again.', '完成：先前的檔案已放回頭戴裝置。請結束 Eleven 再重新開啟。', 'ok');
          }
        } catch (err) {
          if (err.status === 502) say(msg, 'The Quest did not answer. Is Eleven open with File Sharing on?', '頭戴裝置沒有回應。Eleven 是否開著，檔案分享也開著？', 'bad');
          else say(msg, err.message, machZh(err.message), 'bad');
        }
        mach.busy = false;
        machState();
        if (mach.base) machRender();
        try {
          machShow(await A.api('GET', '/api/machine'));
        } catch (e) {
          // the buttons stay as they were
        }
        return ok;
      };
      // the picked items' presets, as one more change (read from the Quest first when nothing is held yet)
      let adding = false;
      put.addEventListener('click', async () => {
        if (mach.busy || mach.wait || adding) return;
        const t = machPicks();
        if (!t || !t.any) return say(msg, 'Pick at least one item above first.', '請先在上面至少選一個項目。', 'bad');
        const same = (st) => st.do === 'plan' && [...st.items].sort().join() === [...t.keys].sort().join();
        adding = true;
        try {
          if (!mach.base && !(await mach.run('read'))) return;
          if (mach.steps.filter((st) => st.do === 'plan').slice(-1).some(same)) {
            say(msg, 'Those are in the list below already.', '', '');
          } else {
            await machSteps([{do: 'plan', items: t.keys}]);
          }
          if (mach.pend) mach.pend.scrollIntoView({block: 'nearest'});
        } finally {
          adding = false;
        }
      });
      undo.addEventListener('click', () => mach.run('undo'));
      read.addEventListener('click', () => mach.run('read'));
      document.addEventListener('er-train', machState);
      machState();
    }
    if (machAsked || !mach.put) return;
    machAsked = true;
    try {
      machShow(await A.api('GET', '/api/machine'));
    } catch (e) {
      machAsked = false;
    }
  };

  // Coaching with the player's own AI (Coaching, under Ball machine manager; app.py /api/coach, /api/plan, coach.py,
  // plans.py). Step 1: a brief to copy, in three lengths the player picks from first, each with its size for this data;
  // copying also keeps it in export/coaching with the facts it gives. Step 2: the AI's answer, a plan as JSON, pasted
  // back: the app checks it against those facts and keeps it, or gives a message to send back to the AI. Step 3: the
  // plan kept, with how its targets went on the matches since. Everything inside a plan is text an AI wrote: it is only
  // ever put on the page as text, and any field may be missing or of the wrong type. The length picked is this
  // browser's (standard until another is picked). Works on the phone too, except opening the folder.
  let brief = null;
  const LENGTHS = {         // name, who it is for
    short: ['Short', 'For a small model'],
    standard: ['Standard', 'For most AI chats'],
    detailed: ['Detailed', 'For a large model'],
  };
  const LENGTH_KEY = 'elevendash.app.briefLength';
  const lengthKept = () => {
    try {
      const k = localStorage.getItem(LENGTH_KEY);
      return k in LENGTHS ? k : 'standard';
    } catch (e) {
      return 'standard';
    }
  };
  const about = (n) => (n >= 1000 ? Math.round(n / 100) * 100 : n).toLocaleString();
  const ended = (stamp) => when(String(stamp || '').replace(' ', 'T'), false);
  const sayEn = (el, text, cls) => say(el, text, text, cls);
  // within the click: the clipboard where the page may use it (the computer), else a selected text box (the phone's link)
  const copyOld = (text) => {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.cssText = 'position:fixed;top:0;left:0;width:1px;height:1px;opacity:0';
    document.body.append(ta);
    ta.select();
    ta.setSelectionRange(0, text.length);
    let ok = false;
    try {
      ok = document.execCommand('copy');
    } catch (e) {
      ok = false;
    }
    ta.remove();
    return ok;
  };
  const copyText = (text) => (navigator.clipboard && window.isSecureContext
    ? navigator.clipboard.writeText(text).then(() => true, () => copyOld(text))
    : Promise.resolve(copyOld(text)));

  // small helpers for building the plan; text from a plan is read as a string, a list or an object only when it is one
  const el = (tag, cls, text) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null && text !== '') e.textContent = text;
    return e;
  };
  const txt = (x) => (typeof x === 'string' ? x.trim() : typeof x === 'number' && isFinite(x) ? String(x) : '');
  const arr = (x) => (Array.isArray(x) ? x : []);
  const obj = (x) => (x && typeof x === 'object' && !Array.isArray(x) ? x : {});
  const listOf = (lines, ordered) => {
    const ul = el(ordered ? 'ol' : 'ul', 'ed-plan-list');
    for (const l of lines) {
      const li = el('li');
      if (Array.isArray(l)) {
        l.forEach((part, i) => {
          if (i) li.append(document.createElement('br'));
          li.append(part);
        });
      } else {
        li.textContent = l;
      }
      ul.append(li);
    }
    return ul;
  };
  const detailsOf = (title, content) => {
    const d = el('details', 'ed-plan-more'), sum = el('summary', '', title);
    d.append(sum, content);
    return d;
  };
  const metricKey = (m) => txt(m).replace(/^M-/, '');
  // how a target went on the matches played since the plan was kept
  const sinceLine = (p) => {
    const status = txt(p.status);
    if (status === 'not played yet') return 'Not played since this plan yet.';
    const pct = txt(p.after_pct), n = txt(p.after_tries);
    return `Since this plan: ${pct ? pct + '%' : 'no figure'}${n ? ' of ' + n + ' tries' : ''}${status ? ' (' + status + ')' : ''}.`;
  };
  // a link that needs a second click: the first changes its label, which goes back after a few seconds
  const twoClick = (label, again, run) => {
    const b = el('button', 'ed-app-link', label);
    let timer = 0;
    b.type = 'button';
    b.addEventListener('click', () => {
      if (!timer) {
        b.textContent = again;
        timer = setTimeout(() => {
          timer = 0;
          b.textContent = label;
        }, 4000);
        return;
      }
      clearTimeout(timer);
      timer = 0;
      b.textContent = label;
      run(b);
    });
    return b;
  };
  // The plan now in use goes to the open page at once (runtime.js dash.setData); the app redraws the saved dashboard
  // with it too, so it is there on the next open.
  const toPage = (rows) => {
    if (Array.isArray(rows) && window.dash && typeof dash.setData === 'function') dash.setData('ai_plan', rows);
  };
  const stopPlan = async (id) => {
    if (brief.planBusy) return;
    brief.planBusy = true;
    try {
      const r = await A.api('POST', '/api/plan/withdraw', {id});
      toPage(r.page);
      brief.plans = arr(r.plans);
      brief.history = arr(r.history);
      planShow();
    } catch (err) {
      sayEn(brief.planMsg, err.message, 'bad');
    }
    brief.planBusy = false;
    briefLoad();
  };
  const planFocus = (rec, f) => {
    const sec = el('section', 'ed-plan-focus'), items = obj(rec.items), prog = arr(rec.progress);
    sec.append(el('h5', 'ed-plan-h', txt(f.title) || txt(f.plan_item) || 'Focus'));
    const item = txt(f.plan_item), known = obj(items[item]);
    if (item && txt(known.title)) sec.append(el('p', 'ed-plan-sub', item + ' · ' + txt(known.title)));
    const part = (title, node) => {
      sec.append(el('h6', 'ed-plan-h2', title), node);
    };
    const obs = arr(f.observations).map((o) => txt(obj(o).text)).filter(Boolean);
    if (obs.length) part('What the data shows (measured)', listOf(obs));
    const causes = arr(f.likely_causes).map((c) => {
      c = obj(c);
      const t = txt(c.text);
      if (!t) return null;
      const conf = txt(c.confidence), check = txt(c.how_to_check);
      const lines = [t + (conf ? ` (${conf} confidence)` : '')];
      if (check) lines.push('Check: ' + check);
      return lines;
    }).filter(Boolean);
    if (causes.length) part('Likely causes (suspected: the game logs the ball, not your body)', listOf(causes));
    const tech = arr(f.technique).map((t) => {
      t = obj(t);
      const cue = txt(t.cue), why = txt(t.why);
      return cue ? cue + (why ? ' Why: ' + why : '') : '';
    }).filter(Boolean);
    if (tech.length) part('What to change', listOf(tech));
    const drills = arr(f.drills).map(obj).filter((d) => txt(d.name) || txt(d.setup));
    if (drills.length) {
      const box = el('div', 'ed-plan-drills');
      for (const d of drills) {
        const one = el('div', 'ed-plan-drill'), name = el('b', '', txt(d.name) || 'Drill');
        const nm = el('p', 'ed-plan-name');
        nm.append(name);
        one.append(nm);
        const preset = txt(d.ball_machine_preset);
        if (preset) {
          const own = obj(items[(/^P\d+/.exec(preset) || [''])[0]]);        // the item's id, P<n>: never its key, which holds hyphens
          one.append(el('p', 'ed-plan-sub', 'Ball machine preset ' + preset + (txt(own.title)
            ? ` (${txt(own.title)}; the Ball machine manager above puts the plan's presets on your Quest)` : '')));
        }
        const body = [txt(d.setup), txt(d.sets), txt(d.success) ? 'Success: ' + txt(d.success) : ''].filter(Boolean)
          .map((x) => (/[.!?:]$/.test(x) ? x : x + '.')).join(' ');
        if (body) one.append(el('p', '', body));
        const steps = arr(d.progression).map(txt).filter(Boolean);
        if (steps.length) one.append(listOf(steps, true));
        box.append(one);
      }
      part('Drills', box);
    }
    const targets = arr(f.targets).map(obj).filter((t) => txt(t.metric));
    if (targets.length) {
      const lines = targets.map((t) => {
        const label = txt(obj(rec.labels)[t.metric]) || txt(obj(rec.labels)[metricKey(t.metric)]) || txt(t.metric);
        const now = txt(t.now_pct), aim = txt(t.target_pct), by = txt(t.by);
        const first = `${label}: ${now ? now + '% now' : 'no figure now'}${aim ? ', aim for ' + aim + '%' : ''}${by ? ' ' + by : ''}`;
        const row = prog.map(obj).find((p) => metricKey(p.metric) === metricKey(t.metric) && txt(p.focus) === item);
        return row ? [first, sinceLine(row)] : [first];
      });
      part('Targets', listOf(lines));
    }
    // where its points are from in the player's own books (plans.sources): the passage numbers the brief gave, with
    // where each is in its book, or the AI's own citations when it had the books itself
    const cited = [];
    for (const k of ['likely_causes', 'technique', 'drills']) {
      for (const x of arr(f[k]).map(obj)) {
        for (const c of (Array.isArray(x.sources) ? x.sources : [x.sources]).map(txt)) {
          if (c && !cited.includes(c)) cited.push(c);
        }
      }
    }
    const refs = obj(rec.sources);
    const from = rec.books === 'own' ? cited : cited.filter((c) => typeof refs[c] === 'string').map((c) => `${c}: ${refs[c]}`);
    if (from.length) part('From your books', listOf(from.slice(0, 12)));
    return sec;
  };
  const planStop = (rec, again, label) => twoClick(label, again, () => stopPlan(rec.id));

  // The follow-up (plans.track): how the plan in use is going and how every plan kept went in its own time (from the
  // data its brief had up to the next plan kept, or its stop). Four things kept apart: what each item asked (its
  // drills), what the logs show was done (ball machine practice), whether there are enough tries to judge, and what
  // changed (better or worse only beyond chance). Only the reading line says what a change can tell about the plan,
  // and it never credits the plan without practice in the logs. Numbers exactly as measured.
  const STATUS = {
    'reached': ['Reached the target', 'good'],
    'at target, not clearly better': ['At the target, not clearly better than before', ''],
    'better, target not reached': ['Better than before, not at the target yet', 'good'],
    'worse': ['Worse than before', 'bad'],
    'no clear change': ['No clear change from before', ''],
    'too few tries yet': ['Too early to judge', ''],
    'not played yet': ['Not played yet', ''],
    'unknown metric': ['Not a measure the dashboard knows', ''],
    'measure changed': ['Measured another way since this plan was kept: not compared', ''],
  };
  const PRACTICE = {'done': ['Practised', 'good'], 'too little': ['Too little to count', ''], 'not found': ['Not in your logs', ''],
    'not visible': ['Not visible in your logs', ''], 'not read': ['Not read yet', '']};
  const many = (n) => (typeof n === 'number' ? n.toLocaleString() : txt(n));
  const pctOf = (p) => (txt(p) ? txt(p) + '%' : 'no figure');
  const dayName = (d) => {
    const x = new Date(txt(d) + 'T00:00:00Z');
    return isNaN(x) ? txt(d) : x.toLocaleDateString(undefined, {day: 'numeric', month: 'short', timeZone: 'UTC'});
  };
  const statusOf = (t) => {
    const s = STATUS[txt(t.status)] || [txt(t.status), ''];
    return t.status === 'too few tries yet' ? [`${s[0]}: ${many(t.after_tries)} of ${many(t.min_tries)} tries`, ''] : s;
  };
  // a target's pills: one while there is no verdict (not played, too few tries), else the change and the target apart
  const verdictOf = (t) => {
    const ev = txt(t.evidence);
    if (!ev || t.status === 'unknown metric' || t.status === 'measure changed') return [statusOf(t)];          // an app started before the split
    if (ev !== 'enough') return [statusOf(t)];
    const change = {'better': ['Better than before', 'good'], 'worse': ['Worse than before', 'bad']}[txt(t.change)]
      || ['No clear change from before', ''];
    if (typeof t.target_pct !== 'number') return [change];
    return [change, t.at_target ? ['At the target', t.change === 'better' ? 'good' : ''] : ['Not at the target yet', '']];
  };
  const pill = ([words, tone]) => el('span', 'ed-follow-stat' + (tone ? ' ' + tone : ''), words);
  const labelOf = (h, t) => txt(t.label) || txt(obj(h.labels)[metricKey(t.metric)]) || txt(t.metric);
  const numsOf = (h, t) => {
    const parts = [`Before: ${pctOf(t.then_pct)}${txt(t.then_tries) ? ' of ' + many(t.then_tries) + ' tries' : ''}`];
    if (t.status !== 'unknown metric' && t.status !== 'measure changed') {
      parts.push(`${h.newest ? 'since' : 'in its time'}: ${t.after_tries ? pctOf(t.after_pct) + ' of ' + many(t.after_tries) + ' tries' : 'no tries'}`);
    }
    if (txt(t.target_pct)) parts.push(`target: ${pctOf(t.target_pct)}${txt(t.by) ? ' ' + txt(t.by) : ''}, judged after ${many(t.min_tries)} tries`);
    return parts.join(' · ') + '.';
  };
  const workedOn = (h) => arr(obj(h.plan).focus).map(obj)
    .map((f) => txt(obj(obj(h.items)[txt(f.plan_item)]).title) || txt(f.title) || txt(f.plan_item)).filter(Boolean);
  const periodOf = (h) => {
    const lvl = txt(h.level), span = !h.first ? '' : h.first === h.last ? ` on ${dayName(h.first)}`
      : `, ${dayName(h.first)} to ${dayName(h.last)}`;
    const head = h.newest ? `Since ${txt(h.id)} (your matches after ${ended(h.created)})`
      : `In its time (your matches after ${ended(h.created)}${h.upto ? ' up to ' + ended(h.upto) : ''})`;
    const played = h.matches ? `${plural(h.matches, 'match', 'matches')} at level ${lvl}${span}` : `no matches at level ${lvl}${h.newest ? ' yet' : ''}`;
    const other = h.other_matches ? `, and ${plural(h.other_matches, 'match', 'matches')} at other levels or against the game's other AI, which its targets do not count` : '';
    return `${head}: ${played}${other}.`;
  };
  // A target's number since the plan as it stood after each match (plans.runs), drawn as the Training plan draws its
  // own (index.template.html trend): a line, what it was before (dotted) and the target (dashed); its last point is
  // the number judged. Drawn with the page's d3 and helpers.
  const drawRuns = (box, width, h, t) => {
    const d3 = window.d3, ER = window.ER, pts = arr(t.runs).map(obj).filter((p) => typeof p.pct === 'number' && txt(p.match));
    if (!d3 || !ER || typeof ER.svg !== 'function' || !pts.length) return;
    const W = Math.max(220, width), H = 118, label = labelOf(h, t), id = txt(h.id);
    const svg = ER.svg(box, W, H, `${label}: the number since ${id} after each match at level ${txt(h.level)}`);
    const then = typeof t.then_pct === 'number' ? t.then_pct : null, aim = typeof t.target_pct === 'number' ? t.target_pct : null;
    const vals = pts.map((p) => p.pct).concat([then, aim].filter((v) => v !== null));
    const lo = d3.min(vals), hi = d3.max(vals), pad = (hi - lo) * 0.15 || 2;
    const y = d3.scaleLinear().domain([Math.max(0, lo - pad), Math.min(100, hi + pad)]).nice(3);
    const ticks = y.ticks(3), tf = (v) => v + '%', last = pts[pts.length - 1];
    const tw = (s, cls) => (typeof ER.textW === 'function' ? ER.textW(svg, s, cls) : s.length * 7);
    const ml = Math.ceil(d3.max(ticks, (v) => tw(tf(v)))) + 8;
    const mr = Math.ceil(Math.max(tw(tf(last.pct), 'er-strong'), aim === null ? 0 : tw('target'), then === null ? 0 : tw('before'))) + 13;
    const m = {t: 8, r: mr, b: 20, l: ml};
    y.range([H - m.b, m.t]);
    const x = d3.scalePoint().domain(pts.map((p) => p.match)).range([m.l + 4, W - m.r]);
    const px = (p) => (pts.length === 1 ? (m.l + W - m.r) / 2 : x(p.match)), py = (p) => y(p.pct);
    ticks.forEach((v) => {
      svg.append('line').attr('x1', m.l).attr('x2', W - m.r).attr('y1', y(v)).attr('y2', y(v)).style('stroke', 'var(--cds-chart-grid)');
      svg.append('text').attr('x', m.l - 6).attr('y', y(v)).attr('text-anchor', 'end').attr('dominant-baseline', 'middle').attr('class', 'er-num').text(tf(v));
    });
    svg.append('text').attr('x', m.l).attr('y', H - 4).attr('text-anchor', 'start').text(dayName(pts[0].date));
    if (pts.length > 1 && last.date !== pts[0].date) svg.append('text').attr('x', W - m.r).attr('y', H - 4).attr('text-anchor', 'end').text(dayName(last.date));
    const said = [py(last)];        // the number now is labelled first; a reference line's word only where it fits
    const ref = (v, word, dash, color, w) => {
      if (v === null) return;
      svg.append('line').attr('x1', m.l).attr('x2', W - m.r).attr('y1', y(v)).attr('y2', y(v))
        .style('stroke', color).style('stroke-width', w).style('stroke-dasharray', dash).style('stroke-linecap', 'round');
      if (said.every((s) => Math.abs(s - y(v)) >= 13)) {
        svg.append('text').attr('x', W - m.r + 9).attr('y', y(v)).attr('dominant-baseline', 'middle').text(word);
        said.push(y(v));
      }
    };
    ref(aim, 'target', '5 4', 'var(--color-fg)', 1.5);
    ref(then, 'before', '1 4', 'var(--color-fg-muted)', 2);
    svg.append('path').datum(pts).attr('d', d3.line().x(px).y(py))
      .style('fill', 'none').style('stroke', ER.YOU || 'var(--chart-0)').style('stroke-width', 2).style('stroke-linejoin', 'round').style('stroke-linecap', 'round');
    (pts.length <= 40 ? pts : [last]).forEach((p) => {        // a long run is a line, its last match marked
      svg.append('circle').attr('cx', px(p)).attr('cy', py(p)).attr('r', 4)
        .style('fill', 'var(--color-panel)').style('stroke', ER.YOU || 'var(--chart-0)').style('stroke-width', 2);
    });
    svg.append('text').attr('x', px(last) + 9).attr('y', py(last)).attr('dominant-baseline', 'middle').attr('class', 'er-strong er-num').text(tf(last.pct));
    if (typeof ER.tip !== 'function') return;
    const tip = ER.tip(box);
    const ring = svg.append('circle').attr('r', 6.5).style('fill', 'none').style('stroke', 'var(--color-fg)').style('stroke-width', 1.5).style('display', 'none');
    svg.append('rect').attr('x', m.l).attr('y', 0).attr('width', Math.max(0, W - m.l - m.r + 8)).attr('height', H - m.b).style('fill', 'transparent')
      .on('pointermove pointerdown', (evt) => {
        const [qx] = d3.pointer(evt);
        const p = d3.least(pts, (q) => Math.abs(px(q) - qx));
        ring.attr('cx', px(p)).attr('cy', py(p)).style('display', null);
        tip.show(evt, [`Up to your match of ${ended(p.match)}`, `${tf(p.pct)} of ${many(p.tries)} tries since ${id}`]);
      })
      .on('pointerleave', () => {
        tip.hide();
        ring.style('display', 'none');
      });
  };
  // drawn once the box has a width (its area or fold may be shut), and again when the width changes
  const drawSeen = (box, draw) => {
    let w = 0;
    const go = () => {
      const now = box.clientWidth;
      if (!now || now === w) return;
      w = now;
      box.replaceChildren();
      draw(box, now);
    };
    if (window.ResizeObserver) {
      const ro = new ResizeObserver(go);
      ro.observe(box);
      brief.watch.push(ro);
    }
    requestAnimationFrame(go);
  };
  const targetCard = (h, t, grouped) => {
    const card = el('div', 'ed-follow-t'), text = el('div', 'ed-follow-text'), item = txt(t.focus);
    const known = obj(obj(h.items)[item]), pills = el('div', 'ed-follow-pills');
    text.append(el('b', '', labelOf(h, t)));
    if (item && !grouped) text.append(el('small', 'ed-follow-item', item + (txt(known.title) ? ' · ' + txt(known.title) : '')));
    pills.append(...verdictOf(t).map(pill));
    text.append(pills, el('p', 'ed-follow-nums', numsOf(h, t)));
    if (txt(t.reading)) text.append(el('p', 'ed-follow-reading', txt(t.reading)));
    card.append(text);
    if (arr(t.runs).length) {
      const side = el('div', 'ed-follow-side'), chart = el('div', 'ed-follow-chart');
      const key = [`The number since ${txt(h.id)} after each match`];
      if (typeof t.target_pct === 'number') key.push('dashed: the target');
      if (typeof t.then_pct === 'number') key.push('dotted: before');
      side.append(chart, el('small', 'ed-follow-key', key.join(' · ')));
      card.append(side);
      drawSeen(chart, (box, w) => drawRuns(box, w, h, t));
    }
    return card;
  };
  // the charts as a table: one row a match, one column a target, each the number since the plan up to that match
  const runTable = (h) => {
    const ts = arr(h.targets).map(obj).filter((t) => arr(t.runs).length);
    const keys = [...new Set(ts.flatMap((t) => arr(t.runs).map((p) => txt(obj(p).match))))].filter(Boolean).sort();
    if (!keys.length) return null;
    const wrap = el('div', 'ed-follow-tablewrap'), table = el('table', 'ed-follow-table'), head = el('tr');
    head.append(el('th', '', 'Up to your match of'), ...ts.map((t) => el('th', '', labelOf(h, t))));
    const thead = el('thead'), tbody = el('tbody');
    thead.append(head);
    for (const k of keys) {
      const tr = el('tr');
      tr.append(el('th', '', ended(k)));
      for (const t of ts) {
        const p = arr(t.runs).map(obj).find((q) => q.match === k);
        tr.append(el('td', '', p ? `${pctOf(p.pct)} of ${many(p.tries)}` : '–'));
      }
      tbody.append(tr);
    }
    table.append(thead, tbody);
    wrap.append(table);
    return detailsOf('Match by match, as a table', wrap);
  };
  // what an item of the plan asked, and what the logs show was done: the practice behind its targets
  const workOf = (w) => {
    const dl = el('dl', 'ed-follow-work'), done = el('dd');
    done.append(pill(PRACTICE[txt(w.state)] || [txt(w.state), '']), ' ' + txt(w.done_text));
    dl.append(el('dt', '', 'Asked'), el('dd', '', txt(w.asked_text)), el('dt', '', 'Done'), done);
    return dl;
  };
  // the targets of each item under what it asked and what was done; targets of no item listed (or an app started
  // before the split) at the end
  const byItem = (h, draw) => {
    const out = [], ts = arr(h.targets).map(obj), work = arr(h.work).map(obj), seen = new Set();
    for (const w of work) {
      const box = el('div', 'ed-follow-focus'), mine = ts.filter((t) => txt(t.focus) === txt(w.item));
      mine.forEach((t) => seen.add(t));
      box.append(el('h6', 'ed-follow-fh', [txt(w.item), txt(w.title)].filter(Boolean).join(' · ')), workOf(w), ...draw(mine, true));
      out.push(box);
    }
    const rest = ts.filter((t) => !seen.has(t));
    if (rest.length) out.push(...draw(rest, false));
    return out;
  };
  const followNow = (h) => {
    const box = el('div', 'ed-follow');
    box.id = 'ed-follow';
    box.append(el('h5', 'ed-plan-h', 'How it is going'), el('p', 'ed-follow-when', periodOf(h)));
    if (!arr(h.targets).length) box.append(el('p', '', 'This plan set no targets to measure.'));
    box.append(...byItem(h, (ts, grouped) => ts.map((t) => targetCard(h, t, grouped))));
    const table = runTable(h);
    if (table) box.append(table);
    return box;
  };
  const pastPlan = (h) => {
    const one = el('div', 'ed-plan-old'), id = txt(h.id), names = workedOn(h);
    one.append(el('p', 'ed-follow-past', `${id}, kept ${when(h.saved_at, false)}${names.length ? ': it worked on ' + names.join(' and ') : ''}.`));
    const state = [], next = h.ended_by && h.ended_by !== 'stopped' ? txt(h.ended_by) : '';
    if (next) state.push(`It was your newest plan until ${next} was kept${h.used ? '.' : `; you stopped it ${when(h.withdrawn, false)}.`}`);
    else if (!h.used) state.push(`Stopped ${when(h.withdrawn, false)}.`);
    if (h.used) state.push('Still used: the next brief tells your AI how it went since.');
    one.append(el('p', 'ed-follow-when', state.join(' ') + ' ' + periodOf(h)));
    if (h.ok === false) one.append(el('p', 'ed-plan-warn', 'Kept although it did not pass the checks.'));
    const words = (t) => verdictOf(t).map((v, i) => (i ? v[0].charAt(0).toLowerCase() + v[0].slice(1) : v[0])).join(', ');
    const line = (t) => [`${labelOf(h, t)}: ${words(t)}.`, numsOf(h, t)]
      .concat(txt(t.reading) ? [txt(t.reading)] : []);
    one.append(...byItem(h, (ts) => (ts.length ? [listOf(ts.map(line))] : [])));
    const whole = el('div', 'ed-plan-whole'), plan = obj(h.plan);
    if (txt(plan.summary)) whole.append(el('p', 'ed-plan-summary', txt(plan.summary)));
    arr(plan.focus).map(obj).forEach((f) => whole.append(planFocus(noSince(h), f)));
    if (whole.childNodes.length) one.append(detailsOf('The whole plan, as your AI wrote it', whole));
    if (h.used) one.append(planStop(h, 'Click again to stop using ' + id, 'Stop using it'));
    return one;
  };
  const noSince = (h) => Object.assign({}, h, {progress: []});      // in the whole plan, no "since" line: the lines above say it
  const planHead = (rec) => {
    const out = el('div', 'ed-plan-top');
    out.append(el('p', 'ed-plan-line', `${txt(rec.id)}, from your AI on ${txt(rec.brief)} (your matches up to ${ended(rec.created)}), ` +
      `kept ${when(rec.saved_at, false)}.`));
    if (rec.ok === false) {
      const warn = el('p', 'ed-plan-warn', 'Kept although it did not pass the checks.');
      out.append(warn);
      const errs = arr(rec.errors).map(txt).filter(Boolean);
      if (errs.length) out.append(detailsOf('The problems', listOf(errs)));
    }
    return out;
  };
  const planShow = () => {
    const host = brief.plansBox, plans = brief.plans, hist = arr(brief.history).map(obj);
    brief.watch.forEach((ro) => ro.disconnect());
    brief.watch = [];
    host.replaceChildren();
    const now = hist.find((h) => h.newest), past = hist.filter((h) => !h.newest);
    const pastFold = () => {
      const box = el('div', 'ed-plan-older');
      if (past.length) {
        box.id = 'ed-plan-history';
        past.forEach((h) => box.append(pastPlan(h)));
        return detailsOf(`Your earlier plans and how they went (${past.length})`, box);
      }
      if (hist.length || plans.length < 2) return null;
      // an app started before the follow-up gives no history: the plans still used, as it lists them
      for (const o of plans.slice(1).map(obj)) {
        const one = el('div', 'ed-plan-old'), id = txt(o.id), sum = txt(obj(o.plan).summary);
        one.append(el('p', '', `${id}, kept ${when(o.saved_at, false)}${sum ? ': ' + sum : ''}`));
        const lines = arr(o.progress).map(obj).map((p) => `${txt(p.label) || txt(p.metric)}: ${sinceLine(p)}`);
        if (lines.length) one.append(listOf(lines));
        one.append(planStop(o, 'Click again to stop using ' + id, 'Stop using it'));
        box.append(one);
      }
      return detailsOf(`Earlier plans (${plans.length - 1})`, box);
    };
    if (!plans.length) {
      host.append(el('p', 'ed-brief-none', past.length ? 'No plan in use: copy a brief, give it to your AI, and paste its answer above.'
        : 'No plan kept yet. Copy a brief, give it to your AI, and paste its answer above.'));
      const fold = pastFold();
      if (fold) host.append(fold);
      return;
    }
    // In short here: the Training plan carries its cues, drills and targets. The whole plan, as the AI wrote it (the
    // likely causes are only there), stays shut until asked for.
    const rec = obj(plans[0]), plan = obj(rec.plan), rid = txt(rec.id), focus = arr(plan.focus).map(obj);
    host.append(planHead(rec));
    const names = focus.map((f) => txt(obj(obj(rec.items)[txt(f.plan_item)]).title) || txt(f.title) || txt(f.plan_item)).filter(Boolean);
    if (names.length) {
      host.append(el('p', 'ed-plan-works', `It works on ${names.join(' and ')}, and leads the Training plan: its items come ` +
        'first there, with its cues, drills and targets, and the Ball machine manager picks them.'));
    }
    if (now && txt(now.id) === rid) host.append(followNow(now));
    const whole = el('div', 'ed-plan-whole');
    if (txt(plan.summary)) whole.append(el('p', 'ed-plan-summary', txt(plan.summary)));
    // with the follow-up above, the whole plan has no "since" lines of its own
    focus.forEach((f) => whole.append(planFocus(now && txt(now.id) === rid ? noSince(rec) : rec, f)));
    if (txt(plan.not_measurable)) {
      whole.append(el('h6', 'ed-plan-h2', 'What the data cannot show'), el('p', '', txt(plan.not_measurable)));
    }
    host.append(detailsOf('The whole plan, as your AI wrote it', whole));
    const warns = arr(rec.warnings).map(txt).filter(Boolean);
    if (warns.length) host.append(detailsOf(`${plural(warns.length, 'note', 'notes')} from the checks`, listOf(warns)));
    const row = el('div', 'ed-machine-row'), go = el('button', 'ed-app-btn', 'Show it on the Training plan');
    go.type = 'button';
    go.addEventListener('click', () => {
      const line = document.getElementById('plan-ai');
      const there = line && !line.hidden ? line : document.getElementById('plan');
      if (!there) return;
      if (window.ER && typeof ER.goto === 'function') ER.goto(there);
      else there.scrollIntoView({behavior: 'smooth', block: 'start'});
    });
    row.append(go, planStop(rec, 'Click again to stop using ' + rid, 'Stop using this plan'));
    host.append(row);
    const fold = pastFold();
    if (fold) host.append(fold);
  };
  const briefShow = () => {
    const v = brief.v;
    if (!v) return;
    const b = obj(v.brief);
    for (const [k, size] of Object.entries(brief.sizes)) {
      const n = obj(v.sizes)[k];
      size.textContent = typeof n === 'number' ? `about ${about(n)} words` : '';
    }
    const name = (LENGTHS[v.length] || [])[0];
    brief.copyLabel.textContent = name ? `Copy the ${name.toLowerCase()} brief` : 'Copy the brief';
    const at = ended(b.stamp), words = (b.words || 0).toLocaleString();
    brief.state.textContent = b.saved ? `Kept as ${b.name}, up to your match that ended ${at} (${words} words).`
      : `Up to your match that ended ${at} (${words} words). Copying keeps it as ${b.name}.`;
    // how it brings in the player's own coaching books (books.py)
    const shelf = obj(b.books), nb = typeof shelf.books === 'number' ? shelf.books : 0, np = shelf.passages || 0;
    brief.books.textContent = shelf.mode === 'own'
      ? 'Your books: it asks your AI to cite the books it already has' + (brief.remote ? '.' : ' (Your coaching books, above).')
      : !nb ? (brief.remote ? '' : 'Add your own coaching books above and it brings in passages from them for your AI to cite.')
        : np ? `It holds ${plural(np, 'passage', 'passages')} from your ${nb === 1 ? 'book' : nb + ' books'} that fit your weak spots.`
          : nb === 1 ? 'Your book had no passages on these weak spots.' : `None of your ${nb} books had passages on these weak spots.`;
    brief.books.hidden = !brief.books.textContent;
    brief.text.textContent = b.text || '';
    if (brief.folder) brief.folder.hidden = !b.saved;
    brief.copy.disabled = brief.busy || brief.loading;
    if (last) brief.askUi(last);
    const now = JSON.stringify([v.plans || [], v.history || []]);
    if (now !== brief.plansSeen) {
      brief.plansSeen = now;
      brief.plans = arr(v.plans);
      brief.history = arr(v.history);
      planShow();
    }
  };
  const briefLoad = async () => {
    const length = brief.length, ask = ++brief.asked;
    brief.loading = brief.copy.disabled = brief.askBtn.disabled = true;
    try {
      const v = await A.api('GET', '/api/coach?length=' + encodeURIComponent(length));
      if (ask !== brief.asked) return;         // another length was picked meanwhile: its answer is the one to show
      brief.v = v;
      brief.loading = false;
      briefShow();
    } catch (err) {
      if (ask !== brief.asked) return;
      brief.loading = false;
      brief.v = null;                          // nothing to copy at the length picked; asked again after an import
      brief.copy.disabled = true;
      sayEn(brief.msg, err.message, 'bad');
    }
  };
  const briefUi = (s) => {
    const host = document.getElementById('brief-act');
    if (!host || !s.built) return;
    if (brief) {
      if (!brief.v && !brief.busy && !s.busy) briefLoad();       // asked during an import: ask again once it is done
      brief.askUi(s);
      return;
    }
    const noapp = document.getElementById('brief-noapp');
    if (noapp) noapp.hidden = true;
    const box = el('div', 'ed-share ed-bm ed-brief'), step1 = el('div', 'ed-brief-step'), step2 = el('div', 'ed-brief-step'),
      step3 = el('div', 'ed-brief-step');
    box.id = 'ed-brief';
    // step 1: the length first, three choices each with its size for this data, then the brief of the one picked to copy
    const pick = el('fieldset', 'ed-brief-len'), legend = el('legend', '', '1. Copy a brief');
    pick.id = 'ed-brief-len';
    pick.append(legend);
    const sizes = {}, length = lengthKept();
    for (const [k, [name, who]] of Object.entries(LENGTHS)) {
      const opt = el('label', 'ed-brief-opt'), input = el('input'), text = el('span', 'ed-brief-opt-text'),
        size = el('span', 'ed-brief-size');
      input.type = 'radio';
      input.name = 'ed-brief-length';
      input.value = k;
      input.checked = k === length;
      text.append(el('b', '', name), size, el('small', '', who));
      opt.append(input, text);
      pick.append(opt);
      sizes[k] = size;
      input.addEventListener('change', () => {
        if (!input.checked || brief.length === k) return;
        brief.length = k;
        try {
          localStorage.setItem(LENGTH_KEY, k);
        } catch (e) {
          // this page only
        }
        msg.replaceChildren();
        msg.className = 'ed-app-msg';
        briefLoad();
      });
    }
    const state = el('p', 'ed-brief-state'), shelf = el('p', 'ed-brief-state ed-brief-books'), row = el('div', 'ed-machine-row'), copy = el('button', 'ed-app-btn ed-app-main ed-bm-go'),
      copyLabel = el('span'), msg = el('span', 'ed-app-msg'), read = el('details', 'ed-brief-read'),
      text = el('pre', 'ed-brief-text');
    state.id = 'ed-brief-state';
    copy.type = 'button';
    copy.id = 'ed-brief-copy';
    copy.disabled = true;
    copyLabel.textContent = `Copy the ${LENGTHS[length][0].toLowerCase()} brief`;
    copy.append(copyLabel);
    // Ask my AI: the brief sent to the AI connected below (model.py), and its answer checked here as if pasted
    const askBtn = el('button', 'ed-app-btn', 'Ask my AI'), askStop = el('button', 'ed-app-link', 'Stop waiting');
    askBtn.type = askStop.type = 'button';
    askBtn.id = 'ed-brief-ask';
    askStop.id = 'ed-brief-ask-stop';
    askBtn.hidden = askStop.hidden = true;
    // said by the button too (the Connect fold is shut, and the phone has none): the phone hears only local or not
    const askOnline = el('p', 'ed-brief-state ed-ask-online');
    askOnline.id = 'ed-ask-online';
    askOnline.hidden = true;
    row.append(copy, askBtn, askStop);
    let folder = null;
    if (!s.remote) {          // where it is kept is the computer's business
      folder = el('button', 'ed-app-link', 'Open the folder');
      folder.type = 'button';
      folder.id = 'ed-brief-folder';
      folder.hidden = true;
      folder.addEventListener('click', () => openSub('export/coaching'));
      row.append(folder);
    }
    msg.setAttribute('role', 'status');
    text.tabIndex = 0;
    read.append(el('summary', '', 'Read it here'), text);
    shelf.hidden = true;
    // Your coaching books, folded above step 1: they are what the brief brings passages from (on the computer only)
    if (!s.remote && bk.box) {
      const fold = el('details', 'ed-brief-read ed-books-fold'), head = el('summary', '', 'Your coaching books');
      fold.id = 'ed-books-fold';
      bk.count = el('span', 'ed-books-count');
      head.append(bk.count);
      fold.append(head, bk.box);
      if (bk.head) bk.head.hidden = true;          // the fold's own line says it
      step1.append(fold);
    }
    step1.append(pick, state, shelf, row, askOnline, msg, read);
    // Connect your AI (on the computer only): any OpenAI-style chat server, on this computer or online. Saved with
    // the app's settings; the key is sent once and never shown again. New text here is English only.
    let ai = null;
    if (!s.remote) {
      const input = (type, hint, size) => {
        const i = el('input');
        i.type = type;
        i.setAttribute('autocomplete', 'off');
        i.spellcheck = false;
        if (hint) i.placeholder = hint;
        if (size) i.size = size;
        return i;
      };
      const field = (label, box, cls, extra) => {
        const l = el('label', 'ed-app-field' + (cls ? ' ' + cls : ''));
        l.append(el('span', '', label), box);
        if (extra) l.append(extra);
        return l;
      };
      const fold = el('details', 'ed-brief-read ed-speech ed-ai'), set = el('div', 'ed-app-set ed-speech-set'),
        actions = el('div', 'ed-app-actions');
      ai = {fold, url: input('text', 'http://127.0.0.1:11434/v1'), model: input('text', 'its name', 16), key: input('password', '', 16),
        keySet: el('small', '', 'A key is saved: type another to replace it'), save: el('button', 'ed-app-btn ed-app-main', 'Save and try'),
        forget: el('button', 'ed-app-link', 'Remove'), msg: el('span', 'ed-app-msg'), online: el('small', 'ed-ai-online'), dirty: false};
      fold.id = 'ed-ai';
      ai.url.id = 'ed-ai-url';
      ai.model.id = 'ed-ai-model';
      ai.key.id = 'ed-ai-key';
      ai.url.setAttribute('inputmode', 'url');
      ai.save.type = ai.forget.type = 'button';
      ai.save.id = 'ed-ai-save';
      ai.forget.id = 'ed-ai-forget';
      ai.keySet.hidden = ai.forget.hidden = ai.online.hidden = true;
      ai.msg.setAttribute('role', 'status');
      actions.append(ai.save, ai.forget);
      set.append(field('Address', ai.url, 'ed-app-wide'), field('Model', ai.model), field('Key, if it needs one', ai.key, '', ai.keySet), actions);
      fold.append(el('summary', '', 'Connect your AI'), set, ai.msg, ai.online, el('small', '',
        'To send the brief from here instead of copying it: any server that takes OpenAI\'s chat requests ' +
        '(…/v1/chat/completions). Ollama, LM Studio and llama.cpp\'s server run a model on your own computer; online ones ' +
        '(OpenAI, OpenRouter, Groq and others) need a key. Once it is saved, Ask my AI sends it the brief and, when its ' +
        'answer does not pass the checks, the fix message once: the same text you would paste. A model on your own ' +
        'computer needs a context length that holds the brief and its answer, about 1.5 tokens a word (some 18,000 ' +
        'for Standard); some servers start at 4,096 and cut the rest without saying, and Ask my AI tells you when it ' +
        'sees that. The key stays on this computer and is left out of backups and bug reports.'));
      [ai.url, ai.model, ai.key].forEach((x) => x.addEventListener('input', () => (ai.dirty = true)));
      const aiSave = async (body) => {
        const st = await A.api('POST', '/api/settings', body);
        ai.dirty = false;
        render(st);
        return st;
      };
      ai.save.addEventListener('click', async () => {
        const body = {ai_url: ai.url.value, ai_model: ai.model.value};
        if (ai.key.value) body.ai_key = ai.key.value;
        ai.save.disabled = true;
        ai.msg.replaceChildren();
        try {
          const st = await aiSave(body);
          ai.key.value = '';          // saved: the box says a key is kept, and never shows it again
          if (!st.ai || !st.ai.on) {
            sayEn(ai.msg, 'Saved: no AI connected.', 'ok');
          } else {
            sayEn(ai.msg, 'Saved. Asking it to say ready (loading a model can take a minute)…');
            const r = await A.api('POST', '/api/ai/try');
            if (r.ok) sayEn(ai.msg, `Saved, and it answers ("${txt(r.reply)}"). Ask my AI is beside Copy, above.`, 'ok');
            else sayEn(ai.msg, `Saved, but it did not work: ${txt(r.error)}`, 'bad');
          }
        } catch (err) {
          sayEn(ai.msg, err.message, 'bad');
        }
        ai.save.disabled = false;
      });
      ai.forget.addEventListener('click', async () => {
        ai.msg.replaceChildren();
        try {
          await aiSave({ai_forget: true});
          ai.url.value = ai.model.value = ai.key.value = '';      // the boxes keep what was typed while focus is in them
          msg.replaceChildren();          // what the last ask said is about an AI no longer connected
          msg.className = 'ed-app-msg';
          sayEn(ai.msg, 'Removed. Copy and paste the brief as before.', 'ok');
        } catch (err) {
          sayEn(ai.msg, err.message, 'bad');
        }
      });
      step1.append(fold);
    }

    // step 2: the AI's answer pasted back
    const paste = el('textarea', 'ed-plan-paste'), prow = el('div', 'ed-machine-row'),
      check = el('button', 'ed-app-btn ed-app-main ed-bm-go', 'Check the plan'), pmsg = el('span', 'ed-app-msg'),
      res = el('div', 'ed-plan-result');
    paste.id = 'ed-plan-paste';
    paste.rows = 6;
    paste.placeholder = "Paste your AI's whole answer here";
    paste.setAttribute('aria-label', "Your AI's plan");
    paste.spellcheck = false;
    check.type = 'button';
    check.id = 'ed-plan-check';
    check.disabled = true;
    pmsg.setAttribute('role', 'status');
    prow.append(check);
    step2.append(el('h4', 'ed-brief-h', '2. Paste your AI’s plan'), paste, prow, pmsg, res);

    // step 3: the plan kept
    const plansBox = el('div', 'ed-plan');
    plansBox.id = 'ed-plan';
    plansBox.setAttribute('aria-live', 'polite');
    step3.append(el('h4', 'ed-brief-h', 'Your plan'), plansBox);
    box.append(step1, step2, step3);
    host.append(box);
    brief = {box, sizes, state, books: shelf, remote: !!s.remote, copy, copyLabel, folder, msg, read, text, length, v: null, busy: false, loading: false,
      asked: 0, plans: [], history: [], watch: [], plansSeen: null, plansBox, planMsg: pmsg, planBusy: false,
      askBtn, askStop, askOnline, askSeq: null, askSeen: false, askUi: () => {}};
    planShow();

    const checkState = () => {
      check.disabled = brief.checking || !paste.value.trim();
    };
    paste.addEventListener('input', checkState);
    // the clipboard where the page may use it, else the text selected for Ctrl+C; says so in `out`
    const copyOrSelect = async (what, pre, out, done) => {
      if (await copyText(what)) return say(out, done, done, 'ok');
      if (pre.closest('details')) pre.closest('details').open = true;
      getSelection().selectAllChildren(pre);
      sayEn(out, 'This browser would not copy it: the text is selected, so press Ctrl+C.', 'bad');
    };
    const kept = (r, asked) => {
      let t = `It passes the checks and is kept as ${r.kept}.`;
      if (asked) t = `Your AI's plan passes the checks${r.rounds > 1 ? ' after one fix' : ''} and is kept as ${r.kept}.`;
      if (r.ok === false) t = `Kept as ${r.kept}, although it did not pass the checks.`;
      const n = arr(r.warnings).length;
      if (r.ok !== false && n) t += ` The checks left ${plural(n, 'note', 'notes')} on it: see below.`;
      if (Array.isArray(r.page) && r.page.length) t += ' The Training plan and the Ball machine manager now follow it.';
      toPage(r.page);
      sayEn(pmsg, t, 'ok');
      res.replaceChildren();
      paste.value = '';
      checkState();
      briefLoad();
    };
    const send = async (keep) => {
      const body = {text: paste.value};
      if (keep) body.keep = true;
      brief.checking = check.disabled = true;
      sayEn(pmsg, keep ? 'Keeping it…' : 'Checking the plan…');
      let r = null;
      try {
        r = await A.api('POST', '/api/plan', body);
      } catch (err) {
        sayEn(pmsg, err.message, 'bad');
      }
      brief.checking = false;
      checkState();
      if (!r) return;
      if (r.kept) return kept(r);
      problems(r, false);
    };
    // a plan that did not pass: its problems, and what to do next. asked: it came from Ask my AI, which sent the fix
    // message itself, so its answer is put in the box to edit, and the next step is to ask again rather than paste.
    const problems = (r, asked) => {
      pmsg.replaceChildren();
      pmsg.className = 'ed-app-msg';
      res.replaceChildren();
      const errs = arr(r.errors).map(txt).filter(Boolean), n = plural(errs.length, 'problem', 'problems');
      res.append(el('p', 'ed-app-msg bad', asked
        ? `${n}: your AI's plan does not match the facts in the brief${r.rounds > 1 ? ', even after the fix message went back to it once' : ''}. ` +
          'Its answer is in the box above: correct it there and press Check the plan, ask your AI again, or keep it anyway.'
        : `${n}: the plan does not match the facts in the brief yet. ` +
          'Copy the message below, paste it back to your AI, and paste its new answer here.'));
      const fixRow = el('div', 'ed-machine-row'), fixMsg = el('span', 'ed-app-msg'), fix = el('pre', 'ed-brief-text');
      if (asked) {
        const again = el('button', 'ed-app-btn', 'Ask again');
        again.type = 'button';
        again.addEventListener('click', () => askGo());
        fixRow.append(again);
      } else {
        const fixBtn = el('button', 'ed-app-btn', 'Copy the fix message');
        fixBtn.type = 'button';
        fix.textContent = txt(r.fix);
        fix.tabIndex = 0;
        fixBtn.addEventListener('click', () => copyOrSelect(txt(r.fix), fix, fixMsg, 'Copied. Paste it into your AI chat.'));
        fixRow.append(fixBtn);
      }
      if (r.plan !== null && r.plan !== undefined) {
        const anyway = el('button', 'ed-app-link', 'Keep it anyway');
        anyway.type = 'button';
        anyway.addEventListener('click', () => {
          anyway.disabled = true;
          send(true).then(() => {
            anyway.disabled = false;
          });
        });
        fixRow.append(anyway);
      }
      res.append(fixRow, fixMsg);
      if (!asked) res.append(fix);
      if (errs.length) res.append(detailsOf('The problems', listOf(errs)));
      if (txt(r.note)) res.append(el('p', 'ed-plan-sub', txt(r.note)));
    };
    check.addEventListener('click', () => {
      if (!brief.checking && paste.value.trim()) send(false);
    });

    copy.addEventListener('click', async () => {
      const v = brief.v, b = v && v.brief;
      if (!b || brief.busy || brief.loading) return;
      brief.busy = copy.disabled = true;
      const copying = copyText(b.text);        // first, while the click still counts as the person's own
      msg.replaceChildren();
      msg.className = 'ed-app-msg';
      const copied = await copying;
      try {
        const r = await A.api('POST', '/api/coach', {length: v.length});
        v.brief = r;
        if (brief.v === v) briefShow();
        if (r.text !== b.text) {        // new matches came in since this page asked: the copy is the older brief
          sayEn(msg, 'There are newer matches than this page showed: press Copy again for the newer brief.', 'bad');
        } else if (!copied) {
          read.open = true;
          getSelection().selectAllChildren(text);
          sayEn(msg, 'This browser would not copy it: the brief is selected below, so press Ctrl+C.', 'bad');
        } else {
          sayEn(msg, `Copied and kept as ${r.name}. Paste it into your own AI chat (ChatGPT, Claude, Gemini or another), ` +
            'then paste its whole answer below.', 'ok');
        }
      } catch (err) {
        sayEn(msg, copied ? 'Copied, but not kept: ' + err.message : err.message, 'bad');
      }
      brief.busy = false;
      copy.disabled = !brief.v || brief.loading;
    });

    // Ask my AI: started here, followed through the status (s.ask: busy, stage, seq, seconds), its result fetched once
    // it ends. A page opened while one runs follows it too, and shows its result.
    const took = (n) => (n >= 60 ? `${Math.floor(n / 60)} min ${n % 60} s` : `${n} s`);
    const askSay = (a) => {
      const t = {brief: 'Getting the brief ready…', checking: 'Checking its answer…',
        asking: `Waiting for your AI's answer (${took(a.seconds || 0)}). A model on your own computer can take minutes.`,
        fixing: `Its answer did not pass the checks, so the fix message went back to it. Waiting for its new answer (${took(a.seconds || 0)}).`}[a.stage];
      if (t) sayEn(msg, t);
    };
    const askGo = async () => {
      if (!brief.v || brief.loading || brief.busy || askBtn.disabled) return;
      askBtn.disabled = true;
      msg.replaceChildren();
      msg.className = 'ed-app-msg';
      pmsg.replaceChildren();
      res.replaceChildren();
      try {
        const a = await A.api('POST', '/api/ask', {length: brief.length});
        brief.askSeen = true;
        if (a.busy) askSay(a);
      } catch (err) {
        sayEn(msg, err.message, 'bad');
        askBtn.disabled = false;
        return;
      }
      poll();
    };
    const askDone = async () => {
      brief.askSeen = false;
      let a;
      try {
        a = await A.api('GET', '/api/ask');
      } catch (err) {
        return sayEn(msg, err.message, 'bad');
      }
      const r = obj(a.result);
      if (r.stopped) return sayEn(msg, 'Stopped waiting for your AI.');
      if (txt(r.error)) return sayEn(msg, txt(r.error), 'bad');
      if (!r.answer) return;
      sayEn(msg, `Sent the brief, kept as ${txt(r.sent)}, to your AI${r.rounds > 1 ? ', then the fix message' : ''}. Its answer is checked below.`, 'ok');
      if (r.kept) return kept(r, true);
      paste.value = txt(r.answer);
      checkState();
      problems(r, true);
    };
    askBtn.addEventListener('click', () => askGo());
    askStop.addEventListener('click', async () => {
      askStop.disabled = true;
      try {
        await A.api('POST', '/api/ask/stop');
      } catch (err) {
        sayEn(msg, err.message, 'bad');
      }
      askStop.disabled = false;
      poll();
    });
    brief.askUi = (st) => {
      const a = obj(st.ask), v = obj(st.ai);
      askBtn.hidden = !v.on && !a.busy;
      askBtn.disabled = !!a.busy || !!st.busy || !brief.v || brief.loading || brief.busy;
      askStop.hidden = !a.busy;
      askOnline.hidden = !v.on || v.local !== false;
      askOnline.textContent = askOnline.hidden ? '' : 'Your AI may be online: Ask my AI sends it the brief, with your match ' +
        'figures and any passages from your books in it.';
      if (a.busy) {
        brief.askSeen = true;
        askSay(a);
      }
      if (brief.askSeq === null) brief.askSeq = a.seq;
      else if (a.seq !== brief.askSeq) {
        brief.askSeq = a.seq;
        if (brief.askSeen) askDone();
      }
      if (ai) {
        if (!ai.dirty && !ai.fold.contains(document.activeElement)) {
          ai.url.value = v.url || '';
          ai.model.value = v.model || '';
          ai.key.value = '';
        }
        ai.keySet.hidden = !v.key;
        ai.forget.hidden = !v.on && !v.key;
        ai.online.hidden = !v.on || v.local !== false;
        ai.online.textContent = ai.online.hidden ? '' : `This address may be on the internet: Ask my AI sends ${v.host || 'it'} the brief, ` +
          'with your match figures and any passages from your books in it.';
      }
    };
    if (!s.busy) briefLoad();
    brief.askUi(s);
  };

  // Your coaching books (on the computer only; books.py), folded above Copy a brief in Ask your own AI: the
  // books added, Add books (one or several picked at once, each read in by the app as a job), each one's title, author
  // and language to correct, Remove, and how the brief brings them in. New text here is English only.
  const bk = {box: $('ed-books'), head: $('ed-books-head'), add: $('ed-books-add'), input: $('ed-books-input'),
    none: $('ed-books-none'), list: $('ed-books-list'), mode: $('ed-books-mode'), most: $('ed-books-most'),
    pdf: $('ed-books-pdf'), msg: $('ed-books-msg'), count: null};
  let bkView = null, bkAsked = 0, bkEditing = '';
  // the books picked and not yet read in: the app reads one book at a time, so the next goes when the one before is in
  let bkQueue = null;        // {files, at, added: [{title, passages}], failed: [{name, why}], busy, ran, log}
  const FORMAT_NAME = {epub: 'EPUB', pdf: 'PDF', markdown: 'Markdown', text: 'text', md: 'Markdown', txt: 'text'};
  const booksChanged = () => {
    if (brief && !brief.busy) briefLoad();      // the brief's passages come from the books: ask for it again
  };
  const bookMeta = (b) => {
    const parts = [];
    if (txt(b.author)) parts.push(txt(b.author));
    parts.push(FORMAT_NAME[txt(b.format).toLowerCase()] || txt(b.format).toUpperCase());
    if (txt(b.language)) parts.push(txt(b.language));
    if (typeof b.pages === 'number' && b.pages > 0) parts.push(plural(b.pages, 'page', 'pages'));
    if (typeof b.passages === 'number') parts.push(plural(b.passages, 'passage', 'passages'));
    return parts.join(' · ');
  };
  const bookRow = (b) => {
    const li = el('li', 'ed-book'), name = el('span', 'ed-book-name'), btns = el('span', 'ed-book-btns'),
      edit = el('button', 'ed-app-link', 'Edit'), form = el('form', 'ed-book-edit');
    const id = txt(b.id), title = txt(b.title) || 'Untitled book';
    // Remove asks once more on the button itself: a second click within a few seconds takes the book out
    const remove = twoClick('Remove', 'Click again to remove it', async (btn) => {
      btn.disabled = true;
      try {
        const v = await A.api('POST', '/api/books', {action: 'remove', id});
        if (bkEditing === id) bkEditing = '';
        booksShow(v);
        sayEn(bk.msg, `Removed ${title}, with the passages cut from it.`, 'ok');
        booksChanged();
        bk.add.focus();
      } catch (err) {
        btn.disabled = false;
        sayEn(bk.msg, err.message, 'bad');
      }
    });
    name.append(el('b', '', title), el('span', 'ed-book-meta', bookMeta(b)));
    edit.type = 'button';
    edit.setAttribute('aria-label', 'Edit ' + title);
    remove.setAttribute('aria-label', 'Remove ' + title);
    edit.setAttribute('aria-expanded', 'false');
    btns.append(edit, remove);
    // the title, author and language: how the brief names the book, and whether English questions are widened into it
    const field = (label, value, size, hint) => {
      const f = el('label', 'ed-app-field'), input = el('input');
      input.type = 'text';
      input.value = value;
      input.size = size;
      input.autocomplete = 'off';
      input.spellcheck = false;
      f.append(el('span', '', label), input);
      if (hint) f.append(el('small', '', hint));
      return [f, input];
    };
    const [fT, iT] = field('Title', title, 30), [fA, iA] = field('Author', txt(b.author), 20),
      [fL, iL] = field('Language', txt(b.language), 4, 'A code: en, es, de…');
    const save = el('button', 'ed-app-btn ed-app-main', 'Save'), cancel = el('button', 'ed-app-link', 'Cancel'),
      acts = el('span', 'ed-app-actions');
    save.type = 'submit';
    cancel.type = 'button';
    acts.append(save, cancel);
    form.append(fT, fA, fL, acts);
    form.hidden = bkEditing !== id;
    edit.setAttribute('aria-expanded', String(!form.hidden));
    const shut = () => {
      bkEditing = '';
      form.hidden = true;
      edit.setAttribute('aria-expanded', 'false');
    };
    edit.addEventListener('click', () => {
      if (!form.hidden) return shut();
      bkEditing = id;
      form.hidden = false;
      edit.setAttribute('aria-expanded', 'true');
      iT.focus();
    });
    cancel.addEventListener('click', () => {
      shut();
      edit.focus();
    });
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      save.disabled = true;
      try {
        const v = await A.api('POST', '/api/books', {action: 'edit', id, title: iT.value, author: iA.value, lang: iL.value});
        bkEditing = '';
        booksShow(v);
        sayEn(bk.msg, `Saved: ${iT.value.trim() || title}.`, 'ok');
        booksChanged();
      } catch (err) {
        save.disabled = false;
        sayEn(bk.msg, err.message, 'bad');
      }
    });
    li.append(name, btns, form);
    return li;
  };
  const booksShow = (v) => {
    bkView = v;
    const list = arr(v.books).map(obj);
    bk.none.hidden = !!list.length;
    bk.list.hidden = !list.length;
    bk.list.replaceChildren(...list.map(bookRow));
    for (const r of bk.mode.querySelectorAll('input')) r.checked = r.value === v.mode;
    bk.most.textContent = String(v.most_mb || 200);
    bk.pdf.hidden = !!v.pdf;
    bk.input.accept = (arr(v.formats).length ? arr(v.formats) : ['.epub', '.pdf', '.md', '.markdown', '.txt'])
      .filter((f) => v.pdf || f !== '.pdf').join(',');
    bk.add.disabled = !!bkQueue || !!(last && last.busy);
    if (bk.count) bk.count.textContent = list.length ? ` · ${plural(list.length, 'book', 'books')}` : ' · none added';
  };
  const booksLoad = async () => {
    if (!bk.box || bk.box.hidden) return;
    const ask = ++bkAsked;
    try {
      const v = await A.api('GET', '/api/books');
      if (ask === bkAsked) booksShow(v);
    } catch (err) {
      if (ask === bkAsked) sayEn(bk.msg, err.message, 'bad');
    }
  };
  // every book picked has gone in or not: say which, with each one's reason, once
  const bookEnd = () => {
    const q = bkQueue, one = q.files.length === 1;
    bkQueue = null;
    const left = q.busy ? q.files.slice(q.at).map((f) => f.name) : [], parts = [];
    if (q.added.length === 1 && one) {
      parts.push(`Added ${q.added[0].title}: ${plural(q.added[0].passages, 'passage', 'passages')} to bring into your coaching brief.`);
    } else if (q.added.length) {
      const n = q.added.reduce((sum, b) => sum + (b.passages || 0), 0);
      parts.push(`Added ${plural(q.added.length, 'book', 'books')}, ${plural(n, 'passage', 'passages')} in all, to bring into your coaching brief.`);
    }
    if (q.failed.length) {
      parts.push('Not added: ' + (one ? q.failed[0].why : q.failed.map((f) => `${f.name} — ${f.why}`).join('; ')) + '.');
    }
    if (left.length) {
      parts.push(one ? 'Something else is running. Try again when it is done.'
        : `Something else is running, so ${left.length === 1 ? 'this was' : 'these were'} not added: ${left.join(', ')}. Add ${left.length === 1 ? 'it' : 'them'} when it is done.`);
    }
    const t = parts.join(' '), cls = q.failed.length || left.length ? 'bad' : 'ok';
    sayEn(bk.msg, t, cls);
    if (q.ran && !left.length) sayEn(bar.msg, t, cls);      // a book was read in: the bar says how it went, as for any job
    if (q.log) showLog(q.log, true);                         // an unexpected failure: its details
    bk.add.disabled = !!(last && last.busy);
    if (q.added.length) booksChanged();
  };
  const bookNext = (why) => {
    const q = bkQueue;
    if (why) q.failed.push({name: q.files[q.at].name, why: why.replace(/\.$/, '')});
    if (!q.busy && ++q.at < q.files.length) return void setTimeout(bookSend, 0);    // after the status that said so
    bookEnd();
  };
  const bookSend = async () => {
    const q = bkQueue, file = q.files[q.at], most = (bkView && bkView.most_mb) || 200;
    if (file.size > most * 1048576) return bookNext(`that file is larger than ${most} MB, too large for a book`);
    bk.add.disabled = true;
    sayEn(bk.msg, q.files.length > 1 ? `Adding ${q.at + 1} of ${q.files.length}: ${file.name}…` : `Copying ${file.name}…`);
    mine = true;
    let sent = false, why = '';
    try {
      const st = await A.api('POST', '/api/books/add?name=' + encodeURIComponent(file.name), undefined, file);
      sent = st.httpStatus !== 409;
      if (!sent) {
        mine = false;
        q.busy = true;
      }
      render(st);
    } catch (err) {
      mine = false;
      if (/^something else is running/i.test(err.message)) q.busy = true;
      else why = err.message;
    }
    if (!sent) bookNext(why);
    poll();
  };
  // a book job of this page's is done (from finished): note how it went, then the next book or the end
  const bookDone = (r, s) => {
    booksLoad();
    const q = bkQueue;
    if (!q) return;
    q.ran = true;
    if (r.code === 'book') {
      q.added.push({title: r.title, passages: r.passages});
      return bookNext();
    }
    if (/details are below/.test(r.message || '')) q.log = s.lines;
    bookNext(r.message || 'the book could not be read');
  };
  if (bk.box) {
    bk.add.addEventListener('click', () => bk.input.click());
    bk.input.addEventListener('change', () => {
      const files = Array.from(bk.input.files || []);
      bk.input.value = '';
      if (!files.length) return;
      if (bkQueue) return void bkQueue.files.push(...files);      // picked while others go in: they follow them
      bkQueue = {files, at: 0, added: [], failed: [], busy: false, ran: false, log: null};
      bookSend();
    });
    bk.mode.addEventListener('change', async (e) => {
      const m = e.target.value;
      try {
        booksShow(await A.api('POST', '/api/books', {action: 'mode', mode: m}));
        sayEn(bk.msg, m === 'own' ? 'Saved: the brief asks your AI to cite the books it already has.'
          : 'Saved: the brief holds passages from your books.', 'ok');
        booksChanged();
      } catch (err) {
        sayEn(bk.msg, err.message, 'bad');
        if (bkView) booksShow(bkView);
      }
    });
  }

  // The trainer (app.py /api/live, trainer.py). On, the app watches the Quest's log; after each game against the AI it
  // has one tip, and one for the whole match when it is over. This page shows each in a card at the bottom and reads
  // out the ones the player picked (this device's choice: after the match, by default). How often the app looks at
  // the log is the app's own setting (trainer_every). Works on the phone too.
  const tr = {box: $('ed-trainer'), on: $('ed-trainer-on'), say: $('ed-trainer-say'), every: $('ed-trainer-every'),
    msg: $('ed-trainer-msg'), voice: $('ed-trainer-voice'), tryIt: $('ed-trainer-try')};
  const sp = {box: $('ed-speech'), url: $('ed-speech-url'), model: $('ed-speech-model'), voice: $('ed-speech-voice'),
    voiceZh: $('ed-speech-voice-zh'), key: $('ed-speech-key'), keySet: $('ed-speech-keyset'), save: $('ed-speech-save'),
    forget: $('ed-speech-forget'), msg: $('ed-speech-msg')};
  let spDirty = false;
  const SAY = 'elevendash.app.say', SAY_OLD = 'elevendash.app.speak';
  let live = null, liveTimer = 0, liveSince = -1, liveOn = false;
  try {
    const k = localStorage.getItem(SAY);
    tr.say.value = ['match', 'game', 'off'].includes(k) ? k : localStorage.getItem(SAY_OLD) === '0' ? 'off' : 'match';
  } catch (e) {
    tr.say.value = 'match';
  }
  const LIVE_STATE = {
    starting: ['Starting…', '正在啟動…'],
    watching: ['Watching your match against the AI. A tip comes some 12 to 22 seconds after each game, and one when the match is over.',
      '正在看你和 AI 的比賽。每局結束後約 12 到 22 秒給一個提示，比賽結束時再給一個。'],
    no_match: ['Waiting for a match against the AI.', '等待和 AI 的比賽。'],
    online: ['An online match: no tips, and the log is read once a minute.', '線上比賽：不給提示，每分鐘只讀一次記錄。'],
    unreachable: ['The Quest does not answer. Is Eleven open with File Sharing on?', '頭戴裝置沒有回應。Eleven 是否開著，檔案分享也開著？'],
    error: ['The log could not be read this time. Trying again.', '這次無法讀取記錄，會再試一次。'],
  };
  // The voice that reads the tips: this device's choice, kept per language (Voice in the trainer's settings).
  // Automatic is the speech server when the app has one (speech.py), else the best voice of this device's own,
  // ranked: Taiwan Mandarin for Chinese, then voices that speak on the device, then natural-sounding ones.
  const VOICE = 'elevendash.app.voice';
  let voicePick = {}, speechOn = false, speechLocal = true;
  try {
    const v = JSON.parse(localStorage.getItem(VOICE) || '{}');
    voicePick = v && typeof v === 'object' ? v : {};
  } catch (e) {
    voicePick = {};
  }
  const lk = (v) => v.lang.replace('_', '-').toLowerCase();
  const deviceVoices = (z) => ((window.speechSynthesis && speechSynthesis.getVoices()) || []).filter((v) => lk(v).startsWith(z ? 'zh' : 'en'));
  const bestVoice = (z) => {
    const rank = (v) => (z && lk(v) === 'zh-tw' ? 8 : 0) + (v.localService ? 4 : 0) + (/natural|neural|enhanced|premium/i.test(v.name) ? 2 : 0);
    return deviceVoices(z).reduce((best, v) => (!best || rank(v) > rank(best) ? v : best), null);
  };
  const voiceChoice = (z) => {
    const pick = voicePick[z ? 'zh' : 'en'] || 'auto';
    if (speechOn && (pick === 'auto' || pick === 'server')) return {server: true};
    if (pick.startsWith('v:')) {
      const v = deviceVoices(z).find((x) => x.voiceURI === pick.slice(2));
      if (v) return {voice: v};
    }
    return {voice: bestVoice(z)};
  };
  // The speech server's sound plays in one audio element, unlocked by a tap (phones play sound only after one)
  const SILENT = 'data:audio/wav;base64,UklGRnQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YVAAAACAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgA==';
  let sound = null;
  const unlock = (always) => {
    if ((!speechOn && !always) || (sound && sound.dataset.unlocked)) return;
    sound = sound || new Audio();
    sound.src = SILENT;
    sound.play().then(() => (sound.dataset.unlocked = '1')).catch(() => {});
  };
  const SPEECH_ZH = [
    [/^No speech server is set/, () => '還沒有設定語音伺服器。'],
    [/^The speech server at (\S+) answered (\d+): check the key/, (m) => `${m[1]} 的語音伺服器回應 ${m[2]}：請檢查金鑰。`],
    [/^The speech server at (\S+) answered (\d+): check the address/, (m) => `${m[1]} 的語音伺服器回應 ${m[2]}：請檢查位址。`],
    [/^The speech server at (\S+) answered (\d+): check the model and voice/, (m) => `${m[1]} 的語音伺服器回應 ${m[2]}：請檢查模型和聲音。`],
    [/^The speech server at (\S+) answered (\d+)/, (m) => `${m[1]} 的語音伺服器回應 ${m[2]}。`],
    [/^The speech server at (\S+) did not answer within (\d+)/, (m) => `${m[1]} 的語音伺服器 ${m[2]} 秒內沒有回應。`],
    [/^The speech server at (\S+) does not answer/, (m) => `${m[1]} 的語音伺服器沒有回應。它在執行嗎？`],
    [/^The speech server at (\S+) did not send back sound/, (m) => `${m[1]} 的語音伺服器沒有傳回聲音：請檢查位址。`],
    [/^The speech server sent more than/, () => '語音伺服器傳回的內容太大，不像一段提示。'],
    [/^That speech server address is not one/, () => '這個語音伺服器位址無法使用。'],
    [/^The speech server address must start/, () => '語音伺服器位址必須以 http:// 或 https:// 開頭。'],
    [/^Put the key in the Key box/, () => '請把金鑰填在「金鑰」欄，不要放在位址裡。'],
    [/^Speech_\w+ is too long/, () => '有一欄太長，或含有無法使用的字元。'],
    [/^The app is not answering/, () => '程式沒有回應。請重新開啟 Eleven 儀表板，再重新載入此頁。'],
  ];
  const speechZh = (msg) => {
    for (const [re, f] of SPEECH_ZH) {
      const m = re.exec(msg);
      if (m) return f(m);
    }
    return machZh(msg);
  };
  const speakDevice = (text, z, v) => {
    if (!window.speechSynthesis) return;
    if (sound) sound.pause();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = v ? v.lang : z ? 'zh-TW' : 'en-US';
    if (v) u.voice = v;
    u.onerror = (e) => {
      if (live && e.error === 'not-allowed') say(live.state, 'Click or tap this page once so it may read the tips aloud.', '請在此頁點一下，才能朗讀提示。', 'bad');
    };
    speechSynthesis.cancel();
    speechSynthesis.speak(u);
  };
  const speakServer = async (text, z) => {
    if (window.speechSynthesis) speechSynthesis.cancel();
    let r;
    try {
      r = await fetch('/api/speak', {method: 'POST', cache: 'no-store', body: JSON.stringify({text, lang: z ? 'zh' : 'en'}),
        headers: {'X-Elevendash': A.conf.token, 'Content-Type': 'application/json'}});
    } catch (e) {
      throw new Error('The app is not answering. Open Eleven Dashboard again, then reload this page.');
    }
    if (!r.ok) {
      const j = await r.json().catch(() => ({}));
      throw new Error(A.plain(j.error, r.status));
    }
    const url = URL.createObjectURL(await r.blob());
    sound = sound || new Audio();
    sound.pause();
    if (sound.dataset.url) URL.revokeObjectURL(sound.dataset.url);
    sound.dataset.url = url;
    sound.src = url;
    await sound.play();
  };
  // where a problem with the voice is said: the tip card while the trainer is on, else under the trainer's settings
  const voiceSay = (en, zhText) => say(live && !live.card.hidden ? live.state : tr.msg, en, zhText, 'bad');
  const speak = (en, zhText, force) => {
    if (tr.say.value === 'off' && !force) return;
    const z = zh(), text = z ? zhText : en, c = voiceChoice(z);
    if (!c.server) return speakDevice(text, z, c.voice);
    speakServer(text, z).catch((err) => {
      if (err.name === 'NotAllowedError') {
        return voiceSay('Click or tap this page once so it may read the tips aloud.', '請在此頁點一下，才能朗讀提示。');
      }
      voiceSay('Your speech server did not read it out, so this device did. ' + err.message,
        '你的語音伺服器沒有朗讀，改由這部裝置朗讀。' + speechZh(err.message));
      speakDevice(text, z, bestVoice(z));
    });
  };
  // the Voice list: Automatic (saying what it is now), the speech server, then this device's voices for the language on screen
  const voiceList = () => {
    const sel = tr.voice, z = zh(), k = z ? 'zh' : 'en', pick = voicePick[k] || 'auto', b = bestVoice(z);
    const online = z ? ' · 線上' : ' · online';
    const opts = [['auto', (z ? '自動：' : 'Automatic: ') + (speechOn ? (z ? '你的語音伺服器' : 'your speech server') : b ? b.name : z ? '瀏覽器預設' : "the browser's own")]];
    if (speechOn) opts.push(['server', (z ? '你的語音伺服器' : 'Your speech server') + (speechLocal ? '' : online)]);
    for (const v of deviceVoices(z)) opts.push(['v:' + v.voiceURI, v.name + (v.localService ? '' : online)]);
    sel.replaceChildren(...opts.map(([value, text]) => {
      const o = document.createElement('option');
      o.value = value;
      o.textContent = text;
      return o;
    }));
    sel.value = opts.some(([value]) => value === pick) ? pick : 'auto';
  };
  const liveCard = () => {
    if (live) return live;
    const card = document.createElement('section'), head = document.createElement('div'), title = document.createElement('b'),
      again = document.createElement('button'), stop = document.createElement('button'), tip = document.createElement('p'),
      state = document.createElement('small');
    card.className = 'ed-app ed-live';
    card.id = 'ed-live';
    title.id = 'ed-live-title';
    card.setAttribute('aria-labelledby', 'ed-live-title');
    title.append(...two('Trainer', '教練'));
    again.type = stop.type = 'button';
    again.className = stop.className = 'ed-app-link';
    again.append(...two('Say it again', '再說一次'));
    stop.append(...two('Stop', '停止'));
    head.className = 'ed-live-head';
    head.append(title, again, stop);
    tip.className = 'ed-live-tip';
    tip.setAttribute('aria-live', 'polite');
    state.className = 'ed-app-msg';
    card.append(head, tip, state);
    document.body.appendChild(card);
    live = {card, tip, state, again, last: null};
    again.addEventListener('click', () => {
      unlock();
      if (live.last) speak(live.last.en, live.last.zh, true);
    });
    stop.addEventListener('click', () => setLive(false));
    return live;
  };
  const showTip = (t, aloud) => {
    const c = liveCard();
    c.last = t;
    c.again.hidden = false;
    c.tip.replaceChildren(...two(t.en, t.zh));
    if (aloud) speak(t.en, t.zh);
  };
  const showLive = (v) => {
    liveOn = !!v.on;
    tr.on.checked = liveOn;
    if (!liveOn) {
      if (live) live.card.hidden = true;
      return;
    }
    const c = liveCard();
    c.card.hidden = false;
    const tips = v.tips || [];
    if (liveSince < 0) {         // the first look from this page: show the latest tip, but what was said before is not read out again
      liveSince = tips.length ? tips[tips.length - 1].id : 0;
      if (tips.length) showTip(tips[tips.length - 1], false);
    } else if (tips.length) {
      // the card shows the newest tip; what is read out is the newest of the kind the player picked
      liveSince = tips[tips.length - 1].id;
      showTip(tips[tips.length - 1], false);
      const want = tips.filter((t) => (t.kind || 'game') === tr.say.value);
      if (want.length) speak(want[want.length - 1].en, want[want.length - 1].zh);
    }
    if (!c.last) {
      c.again.hidden = true;
      c.tip.replaceChildren(...two('No tip yet: the first comes some 12 to 22 seconds after a game ends.', '還沒有提示：第一局結束後約 12 到 22 秒就會有。'));
    }
    if (!c.state.classList.contains('bad') || v.state === 'watching') {
      const st = LIVE_STATE[String(v.state).startsWith('error') ? 'error' : v.state] || LIVE_STATE.starting;
      say(c.state, st[0], st[1], v.state === 'unreachable' ? 'bad' : '');
    }
  };
  const pollLive = async () => {
    clearTimeout(liveTimer);
    try {
      showLive(await A.api('GET', '/api/live?since=' + Math.max(0, liveSince)));
    } catch (e) {
      // the app has stopped: the bar says so
    }
    if (liveOn) liveTimer = setTimeout(pollLive, 3000);
  };
  const setLive = async (on) => {
    if (on) {
      unlock();
      speak('Trainer on.', '教練已開啟。');      // this click lets the page speak later, when a tip comes
    }
    try {
      const v = await A.api('POST', '/api/live', {on});
      liveSince = -1;
      if (live) live.last = null;
      showLive(v);
      if (on) pollLive();
    } catch (err) {
      tr.on.checked = liveOn;
      say(bar.msg, err.message, machZh(err.message), 'bad');
    }
  };
  tr.on.addEventListener('change', () => setLive(tr.on.checked));
  tr.say.addEventListener('change', () => {
    try {
      localStorage.setItem(SAY, tr.say.value);
    } catch (e) {
      // this page only
    }
    unlock();
    if (tr.say.value !== 'off') speak('Tips will be read out ' + (tr.say.value === 'match' ? 'after the match.' : 'after each game.'),
      tr.say.value === 'match' ? '比賽結束後會朗讀提示。' : '每局結束後會朗讀提示。');      // and lets the page speak later
  });
  const SAMPLE = ["This is how the trainer's tips will sound.", '教練的提示聽起來會是這樣。'];
  tr.voice.addEventListener('change', () => {
    voicePick[zh() ? 'zh' : 'en'] = tr.voice.value;
    try {
      localStorage.setItem(VOICE, JSON.stringify(voicePick));
    } catch (e) {
      // this page only
    }
    tr.msg.replaceChildren();
    unlock();
    speak(SAMPLE[0], SAMPLE[1], true);
  });
  tr.tryIt.addEventListener('click', () => {
    tr.msg.replaceChildren();
    unlock();
    speak(SAMPLE[0], SAMPLE[1], true);
  });
  if (window.speechSynthesis) {
    speechSynthesis.getVoices();      // some browsers load their voices on the first ask, and say so when they have
    speechSynthesis.addEventListener('voiceschanged', voiceList);
  }
  voiceList();
  new MutationObserver(voiceList).observe(document.documentElement, {attributes: true, attributeFilter: ['lang']});

  // The speech server (computer only): saved with the app's settings; the key is sent once and never shown again
  [sp.url, sp.model, sp.voice, sp.voiceZh, sp.key].forEach((el) => el.addEventListener('input', () => (spDirty = true)));
  const speechUi = (s) => {
    const v = s.speech || {};
    const was = speechOn;
    speechOn = !!v.on;
    speechLocal = v.local !== false;
    sp.box.hidden = !!s.remote;
    if (!s.remote && !spDirty && !sp.box.contains(document.activeElement)) {
      sp.url.value = v.url || '';
      sp.model.value = v.model || '';
      sp.voice.value = v.voice || '';
      sp.voiceZh.value = v.voice_zh || '';
      sp.key.value = '';
    }
    sp.keySet.hidden = !v.key;
    sp.forget.hidden = !v.on && !v.key;
    if (was !== speechOn) voiceList();
  };
  const speechSave = async (body) => {
    const s = await A.api('POST', '/api/settings', body);
    spDirty = false;
    render(s);
    return s;
  };
  sp.save.addEventListener('click', async () => {
    unlock(true);
    sp.msg.replaceChildren();
    const body = {speech_url: sp.url.value, speech_model: sp.model.value, speech_voice: sp.voice.value, speech_voice_zh: sp.voiceZh.value};
    if (sp.key.value) body.speech_key = sp.key.value;
    try {
      const s = await speechSave(body);
      if (!s.speech || !s.speech.on) return say(sp.msg, 'Saved: no speech server.', '已儲存：沒有語音伺服器。', 'ok');
      say(sp.msg, 'Saved. Trying it…', '已儲存。試聽中…', '');
      const z = zh();
      await speakServer(z ? SAMPLE[1] : SAMPLE[0], z);
      const own = String(voicePick[z ? 'zh' : 'en'] || 'auto').startsWith('v:');      // a voice of this device's picked under Voice
      say(sp.msg, 'Saved, and it works.' + (own ? ' Pick Automatic under Voice to have the tips use it.' : ''),
        '已儲存，可以用。' + (own ? '在「聲音」選「自動」，提示就會用它。' : ''), 'ok');
    } catch (err) {
      if (err.name === 'NotAllowedError') return say(sp.msg, 'Saved. Press Try it to hear it.', '已儲存。按「試聽」來聽聽看。', 'ok');
      say(sp.msg, err.message, speechZh(err.message), 'bad');
    }
  });
  sp.forget.addEventListener('click', async () => {
    sp.msg.replaceChildren();
    try {
      await speechSave({speech_forget: true});
      say(sp.msg, 'Removed. The tips use this device\'s voices again.', '已移除。提示又改用這部裝置的聲音。', 'ok');
    } catch (err) {
      say(sp.msg, err.message, speechZh(err.message), 'bad');
    }
  });
  tr.every.addEventListener('change', async () => {
    tr.msg.replaceChildren();
    try {
      render(await A.api('POST', '/api/settings', {trainer_every: tr.every.value}));
      say(tr.msg, 'Saved.', '已儲存。', 'ok');
    } catch (err) {
      say(tr.msg, err.message, machZh(err.message), 'bad');
    }
  });

  const render = (s) => {
    last = s;
    shareUi(s);
    machineUi(s);
    briefUi(s);
    speechUi(s);
    tr.box.hidden = !s.quest || !s.logs;
    if (document.activeElement !== tr.every && s.settings) tr.every.value = s.settings.trainer_every;
    if (!!s.trainer !== liveOn) {          // turned on or off in another tab, or on before this page opened
      if (s.trainer) {
        liveOn = true;
        pollLive();
      } else {
        showLive({on: false});
      }
    }
    data.box.hidden = !!s.remote || !s.logs;
    if (data.restore) data.restore.parentNode.hidden = !!s.remote || !!s.logs;
    data.csv.hidden = data.json.hidden = !s.built;
    if (bk.box) {
      const was = bk.box.hidden;
      bk.box.hidden = !!s.remote || !s.built;      // the books feed the coaching brief, which needs a dashboard
      bk.add.disabled = !!s.busy || !!bkQueue;
      if (was && !bk.box.hidden) booksLoad();
    }
    showReport(s.report);
    if (guide.quest && s.quest && !guide.quest.value && document.activeElement !== guide.quest) guide.quest.value = s.quest;
    // on the phone the bar leaves out what only makes sense at the computer: its folders, shortcuts and the phone link
    bar.home.textContent = s.home || '';
    bar.home.parentElement.hidden = bar.folder.hidden = !s.home;
    if (s.home) document.querySelectorAll('.ed-home-text').forEach((el) => (el.textContent = s.home));
    bar.phone.hidden = !!s.remote || !s.matches;      // the phone link is for a dashboard, so it waits for one
    bar.quit.hidden = bar.restart.hidden = !!s.remote;
    bar.quest.closest('label').hidden = !!s.remote;   // the computer's Quest address is set at the computer
    if (gs) bar.imp.hidden = true;                      // the welcome page imports from its guide
    bar.version.textContent = 'elevendash ' + s.version;
    bar.shortcut.hidden = !s.shortcut;
    bar.rebuild.hidden = !s.logs;
    if (document.activeElement !== bar.quest && bar.set.hidden) {
      bar.quest.value = s.quest || '';
      bar.hand.value = s.settings.hand;
      bar.theme.value = s.settings.theme;
      bar.lang.value = s.settings.lang;
    }
    if (s.busy) return busy(s);
    // another version's page, and the app has its own by now: whoever built it, and whenever this page asks
    if (madeBy && s.page && madeBy !== 'elevendash ' + s.page) return location.reload();
    const failed = s.kind === 'update' && s.result && !s.result.ok;
    updating(failed && 'Your dashboard could not be updated, so it shows what it showed before. The gear menu says why.');
    if (failed && seq === null) seq = -1;      // it failed before this page first asked: say why all the same
    if (logs.btn && !logs.box.hidden) logsLabel();
    if (seq !== null && s.seq !== seq && (mine || s.kind === 'update')) {
      seq = s.seq;
      const done = finished(s);
      mine = false;
      if (done) return;
    } else {
      const other = seq !== null && s.seq !== seq && s.result && s.result.ok && s.result.changed;
      seq = s.seq;
      [bar.imp, bar.files, bar.rebuild].forEach((b) => (b.disabled = false));
      guideFree();
      if (other) return say(bar.msg, 'New data came in from another tab. Reload this page to see it.', '另一個分頁匯入了新資料，重新載入此頁即可看到。', 'ok');
      if (!bar.msg.classList.contains('bad') && !bar.msg.classList.contains('ok')) idle(s);
    }
  };

  const poll = async () => {
    clearTimeout(timer);
    try {
      const s = await A.api('GET', '/api/status');
      stopped = false;
      render(s);
      timer = setTimeout(poll, s.busy ? 800 : s.ask && s.ask.busy ? 1000 : s.packing ? 4000 : 30000);
    } catch (e) {
      if (!stopped) {
        stopped = true;
        [bar.imp, bar.files, bar.rebuild].forEach((b) => (b.disabled = true));
        say(bar.msg, 'The app has stopped. Open Eleven Dashboard again to import.', '程式已停止。請重新開啟 Eleven 儀表板再匯入。', 'bad');
        if (picker) picker.fail(Error('The app has stopped. Open Eleven Dashboard again.'));
      }
      timer = setTimeout(poll, 30000);
    }
  };

  const start = async (source) => {
    bar.help.hidden = true;
    bar.msg.className = 'ed-app-msg';
    mine = true;
    try {
      const s = await A.api('POST', '/api/import', {source});
      if (s.httpStatus === 409) mine = false;      // another tab's job: follow it, it is not ours to report
      render(s);
    } catch (e) {
      mine = false;
      say(bar.msg, 'Could not start: ' + e.message, '無法開始：' + e.message, 'bad');
    }
    poll();
  };

  bar.imp.addEventListener('click', () => {
    if (last && !last.quest) return askQuest();
    start('quest');
  });
  bar.rebuild.addEventListener('click', () => start('rebuild'));
  bar.files.addEventListener('click', () => bar.input.click());
  bar.input.addEventListener('change', async () => {
    const files = [...bar.input.files];
    bar.input.value = '';
    if (!files.length) return;
    const ok = files.filter((f) => /^ALL-\d{2}\.\d{2}\.\d{4}\.\d{1,2}\.\d{2}\.\d{2}\.(AM|PM)\.log$/.test(f.name));
    if (!ok.length) {
      return say(bar.msg, 'Those are not game logs. They are named like ALL-11.17.2026.3.31.58.PM.log.',
        '這些不是遊戲記錄。遊戲記錄的檔名像 ALL-11.17.2026.3.31.58.PM.log。', 'bad');
    }
    [bar.imp, bar.files].forEach((b) => (b.disabled = true));
    try {
      for (let i = 0; i < ok.length; i++) {
        say(bar.msg, `Copying ${i + 1} of ${ok.length}…`, `正在複製第 ${i + 1} 個，共 ${ok.length} 個…`);
        await A.api('POST', '/api/upload?name=' + encodeURIComponent(ok[i].name), undefined, ok[i]);
      }
    } catch (e) {
      [bar.imp, bar.files].forEach((b) => (b.disabled = false));
      return say(bar.msg, 'Copying failed: ' + e.message, '複製失敗：' + e.message, 'bad');
    }
    start('files');
  });

  // the phone link (Settings, on the computer only): a second address on this computer's Tailscale IP
  let phoneTimer = 0;
  const showPhone = (v) => {
    clearTimeout(phoneTimer);
    bar.phoneOn.checked = v.on;
    bar.phoneBody.hidden = bar.phoneQr.hidden = !v.listening;
    bar.phoneUrl.textContent = v.url;
    bar.phoneQr.innerHTML = v.qr;              // an SVG this app drew itself (qr.py)
    bar.phoneStartRow.hidden = !v.startup_possible;
    bar.phoneStart.checked = v.startup;
    if (v.on && !v.listening) {
      if (v.error) say(bar.phoneMsg, `Not ready: ${v.error}. Is Tailscale on? Trying again every half minute.`, `尚未就緒：${v.error}。Tailscale 開著嗎？每半分鐘會再試一次。`, 'bad');
      else say(bar.phoneMsg, 'Starting…', '正在啟動…');
      if (!bar.set.hidden) phoneTimer = setTimeout(loadPhone, 3000);
    } else if (!bar.phoneMsg.classList.contains('ok')) {
      bar.phoneMsg.textContent = '';
    }
  };
  const loadPhone = async () => {
    if (last && last.remote) return;
    try {
      showPhone(await A.api('GET', '/api/phone'));
    } catch (e) {
      say(bar.phoneMsg, e.message, e.message, 'bad');
    }
  };
  const setPhone = async (body, en, z) => {
    bar.phoneMsg.className = 'ed-app-msg';
    try {
      const v = await A.api('POST', '/api/phone', body);
      if (en) say(bar.phoneMsg, en, z, 'ok');
      showPhone(v);
    } catch (e) {
      say(bar.phoneMsg, e.message, e.message, 'bad');
      loadPhone();
    }
  };
  bar.phoneOn.addEventListener('change', () => setPhone({on: bar.phoneOn.checked}));
  bar.phoneNew.addEventListener('click', () => setPhone({new_key: true}, 'New link made. Scan the code again on your phone.', '已建立新連結。請在手機上再掃描一次。'));
  bar.phoneStart.addEventListener('change', () => setPhone({startup: bar.phoneStart.checked},
    bar.phoneStart.checked ? 'It will start when you sign in to Windows.' : 'It will no longer start with Windows.',
    bar.phoneStart.checked ? '登入 Windows 時會自動啟動。' : '不再隨 Windows 啟動。'));
  bar.phoneCopy.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(bar.phoneUrl.textContent);
      say(bar.phoneMsg, 'Link copied.', '已複製連結。', 'ok');
    } catch (e) {
      getSelection().selectAllChildren(bar.phoneUrl);
    }
  });

  const openSettings = (focusQuest) => {
    bar.set.hidden = false;
    bar.setBtn.setAttribute('aria-expanded', 'true');
    loadPhone();
    if (focusQuest) bar.quest.focus();
  };
  bar.setBtn.addEventListener('click', () => {
    const open = bar.set.hidden;
    if (open && last) render(last);
    bar.set.hidden = !open;
    bar.setBtn.setAttribute('aria-expanded', String(open));
    bar.setMsg.textContent = '';
    bar.phoneMsg.textContent = '';
    bar.phoneMsg.className = 'ed-app-msg';
    if (open) loadPhone();
  });
  bar.set.addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      const body = {hand: bar.hand.value, theme: bar.theme.value, lang: bar.lang.value};
      if (!(last && last.remote)) body.quest = bar.quest.value;     // the app refuses the Quest address from the phone
      const s = await A.api('POST', '/api/settings', body);
      say(bar.setMsg, 'Saved.', '已儲存。', 'ok');
      if (s.started) {
        mine = true;
        bar.set.hidden = true;
        bar.setBtn.setAttribute('aria-expanded', 'false');
      }
      render(s);
      poll();
    } catch (err) {
      say(bar.setMsg, err.message, err.message, 'bad');
    }
  });
  // the patches one AI level counts, from the picker beside it: the level is worked out again and the page reloads, so
  // the promise ends only when that fails
  A.savePatches = async (level, on, reach) => {
    const s = await A.api('POST', '/api/settings', {patches: {[level]: on}});
    mine = true;
    return new Promise((_, fail) => {
      picker = {reach, fail};
      render(s);
      poll();
    });
  };
  bar.folder.addEventListener('click', () => A.api('POST', '/api/folder').catch((err) => say(bar.setMsg, err.message, err.message, 'bad')));
  bar.quit.addEventListener('click', async () => {
    try {
      await A.api('POST', '/api/quit');
      clearTimeout(timer);
      stopped = true;
      [bar.imp, bar.files, bar.rebuild].forEach((b) => (b.disabled = true));
      say(bar.setMsg, 'Stopped. Open Eleven Dashboard again to use it.', '已結束。要使用時請重新開啟 Eleven 儀表板。', 'ok');
      say(bar.msg, 'The app has stopped.', '程式已停止。', 'bad');
    } catch (err) {
      say(bar.setMsg, err.message, err.message, 'bad');
    }
  });
  // Restart: the app stops and starts a new one on the same address (app.py start_again); this page waits for the
  // new one (its /api/hello answers with another process id) and reloads, which gives it the new app's key.
  bar.restart.addEventListener('click', async () => {
    let old;
    try {
      old = (await A.api('POST', '/api/restart')).pid;
    } catch (err) {
      return say(bar.setMsg, err.message, machZh(err.message), 'bad');
    }
    clearTimeout(timer);
    stopped = true;
    [bar.imp, bar.files, bar.rebuild, bar.restart, bar.quit].forEach((b) => (b.disabled = true));
    say(bar.setMsg, 'Restarting…', '正在重新啟動…', '');
    say(bar.msg, 'Restarting the app…', '正在重新啟動程式…', '');
    const until = Date.now() + 45000;
    const look = async () => {
      try {
        const h = await (await fetch('/api/hello', {cache: 'no-store'})).json();
        if (h.pid && h.pid !== old) return location.reload();
      } catch (e) {
        // not up yet
      }
      if (Date.now() < until) return setTimeout(look, 700);
      say(bar.setMsg, 'The app did not start again. Open Eleven Dashboard to start it.', '程式沒有重新啟動。請開啟 Eleven 儀表板來啟動它。', 'bad');
      say(bar.msg, 'The app has stopped.', '程式已停止。', 'bad');
    };
    setTimeout(look, 800);
  });
  bar.shortcut.addEventListener('click', async () => {
    try {
      await A.api('POST', '/api/shortcut');
      say(bar.setMsg, 'Added to the Start menu and the desktop.', '已加到開始功能表和桌面。', 'ok');
    } catch (err) {
      say(bar.setMsg, err.message, err.message, 'bad');
    }
  });

  // The gear. On the dashboard the bar sits behind a button beside the theme and language switches, and opens as a
  // panel under it with the settings already open. A page without those switches (the welcome page) keeps the bar
  // where it is. What the bar says while it is put away shows as a short note under the button, and a dot on the
  // button says there is something to read.
  const head = $('ed-app'), prefs = document.querySelector('#dash-root .er-prefs');
  let gear = null, note = null, noteTimer = 0, said = '';
  const place = (el) => {
    const r = gear.getBoundingClientRect(), w = document.documentElement.clientWidth, narrow = w <= 520;
    const top = Math.max(8, Math.round(r.bottom + 8)), dock = document.querySelector('.er-bot');       // the phone's menu: no height where it is not shown
    el.style.top = top + 'px';
    el.style.right = (narrow ? 8 : Math.max(8, Math.round(w - r.right))) + 'px';
    el.style.left = narrow ? '8px' : '';
    el.style.maxHeight = Math.max(160, window.innerHeight - top - 12 - (dock ? dock.offsetHeight : 0)) + 'px';
  };
  const unsay = () => {
    clearTimeout(noteTimer);
    if (note) note.remove();
    note = null;
  };
  // the gear's name, with the dot said in words for a screen reader
  const name = () => {
    if (!gear) return;
    const dot = gear.classList.contains('ed-dot');
    const t = zh() ? '匯入與設定' : 'Import and settings';
    gear.setAttribute('aria-label', t + (dot ? (zh() ? '，有新訊息' : ', something to read') : ''));
    gear.title = t;
  };
  const flag = () => {
    if (!gear) return;
    const rep = $('ed-report'), text = bar.msg.textContent;
    const loud = bar.msg.classList.contains('ok') || bar.msg.classList.contains('bad');
    gear.classList.toggle('ed-dot', head.hidden && ((rep && !rep.hidden) || !bar.help.hidden || bar.msg.classList.contains('bad') || !!(last && last.busy)));
    name();
    if (!head.hidden || !loud || text === said) return;
    said = text;
    unsay();
    note = document.createElement('div');
    note.className = 'ed-app ed-app-note' + (bar.msg.classList.contains('bad') ? ' bad' : '');
    note.setAttribute('role', 'status');
    note.append(...[...bar.msg.childNodes].map((n) => n.cloneNode(true)));
    note.addEventListener('click', unsay);
    document.body.appendChild(note);
    place(note);
    noteTimer = setTimeout(unsay, 12000);
  };
  // what can take the keyboard in the open panel, in order
  const stops = () => [...head.querySelectorAll('button,input,select,textarea,a[href],summary,[tabindex]:not([tabindex="-1"])')]
    .filter((el) => !el.disabled && el.getClientRects().length);
  const pop = (open) => {
    if (!gear) return;
    head.hidden = !open;
    gear.setAttribute('aria-expanded', String(open));
    if (open) {
      unsay();
      said = bar.msg.textContent;
      place(head);
      if (last) render(last);
      openSettings(false);
      // the panel sits elsewhere in the page, so the keyboard goes into it with it
      const first = stops()[0];
      if (first) first.focus();
    }
    flag();
  };
  if (head && prefs) {
    gear = document.createElement('button');
    gear.type = 'button';
    gear.id = 'ed-gear';
    gear.className = 'er-btn er-ibtn ed-gear';
    gear.setAttribute('aria-controls', 'ed-app');
    gear.setAttribute('aria-expanded', 'false');
    gear.innerHTML = '<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round">'
      + '<path d="M6.71 3.17L6.87 1.40L9.13 1.40L9.29 3.17L10.51 3.67L11.87 2.53L13.47 4.13L12.33 5.49L12.83 6.71L14.60 6.87L14.60 9.13L12.83 9.29L12.33 10.51L13.47 11.87L11.87 13.47L10.51 12.33L9.29 12.83L9.13 14.60L6.87 14.60L6.71 12.83L5.49 12.33L4.13 13.47L2.53 11.87L3.67 10.51L3.17 9.29L1.40 9.13L1.40 6.87L3.17 6.71L3.67 5.49L2.53 4.13L4.13 2.53L5.49 3.67Z"/>'
      + '<circle cx="8" cy="8" r="2.1"/></g></svg>';
    name();
    new MutationObserver(name).observe(document.documentElement, {attributes: true, attributeFilter: ['lang']});
    prefs.appendChild(gear);
    head.classList.add('ed-app-pop');
    head.hidden = true;
    gear.addEventListener('click', () => pop(head.hidden));
    document.addEventListener('pointerdown', (e) => {
      if (!head.hidden && !head.contains(e.target) && !gear.contains(e.target)) pop(false);
    });
    document.addEventListener('keydown', (e) => {
      if (head.hidden) return;
      if (e.key === 'Escape') {
        pop(false);
        gear.focus();
        return;
      }
      if (e.key !== 'Tab' || e.altKey || e.ctrlKey || e.metaKey) return;
      // Tab runs from the gear through the panel and on to what follows the gear; Shift+Tab runs back the same way
      const all = stops(), at = all.indexOf(document.activeElement);
      if (document.activeElement === gear && !e.shiftKey && all.length) {
        e.preventDefault();
        all[0].focus();
      } else if (at === 0 && e.shiftKey) {
        e.preventDefault();
        gear.focus();
      } else if (at === all.length - 1 && !e.shiftKey) {
        pop(false);
        gear.focus();          // the Tab itself then moves on from the gear
      }
    });
    window.addEventListener('resize', () => {
      if (!head.hidden) place(head);
      if (note) place(note);
    });
    new MutationObserver(flag).observe(head, {subtree: true, childList: true, attributes: true, attributeFilter: ['hidden', 'class']});
  }

  // The welcome page's own look and language switches, like the dashboard's, kept as the settings it opens with.
  const wTheme = $('ed-w-theme'), wLang = $('ed-w-lang');
  // the language switches only while Chinese is shown (page.py CHINESE); the page is in English otherwise
  if (wLang) wLang.hidden = !A.conf.zh;
  if ($('ed-lang-field')) $('ed-lang-field').hidden = !A.conf.zh;
  if (wTheme && wLang) {
    const root = document.documentElement;
    const look = () => {
      const light = root.dataset.theme === 'light', z = zh();
      wTheme.textContent = z ? (light ? '深色' : '淺色') : (light ? 'Dark' : 'Light');
      wTheme.setAttribute('aria-label', z ? (light ? '切換到深色' : '切換到淺色') : (light ? 'Switch to the dark look' : 'Switch to the light look'));
      wLang.textContent = z ? 'Eng' : '中';
      wLang.lang = z ? 'en' : 'zh-Hant';
      wLang.setAttribute('aria-label', z ? '切換到英文' : 'Switch to Chinese');
    };
    const keep = async (body) => {
      if (body.theme && bar.theme) bar.theme.value = body.theme;
      if (body.lang && bar.lang) bar.lang.value = body.lang;
      try {
        await A.api('POST', '/api/settings', body);
      } catch (err) {
        // the page has switched; it opens as before next time
      }
    };
    wTheme.addEventListener('click', () => {
      const t = root.dataset.theme === 'light' ? 'dark' : 'light';
      root.dataset.theme = t;
      keep({theme: t});
    });
    wLang.addEventListener('click', () => {
      const l = zh() ? 'en' : 'zh';
      root.lang = l === 'zh' ? 'zh-Hant' : 'en';
      keep({lang: l});
    });
    look();
    new MutationObserver(look).observe(root, {attributes: true, attributeFilter: ['lang', 'data-theme']});
  }

  // the session report's first lines (app.py headline), in Chinese
  const WON = {Matches: '贏得場數', Games: '贏得局數', Points: '得分'};
  const zhHead = (lines) => lines.map((l) => {
    let m = l.match(/^SESSION (\d+): (\S+) (\S+) to (\S+), (.*)$/);
    if (m) {
      const vs = m[5] === 'online' ? '線上比賽' : m[5].replace(/^AI at level (\d+)$/, '對 AI，等級 $1').replace(/^AI at (.+)$/, '對 AI，$1');
      return `第 ${m[1]} 節：${m[2]} ${m[3]} 至 ${m[4]}，${vs}`;
    }
    m = l.match(/^(Matches|Games|Points) won (\d+) of (\d+) \((.*)\)$/);
    return m ? `${WON[m[1]]} ${m[2]} / ${m[3]}（${m[4]}）` : l;
  }).join(' · ');

  // after a reload that an import caused: say what came in
  try {
    const r = JSON.parse(sessionStorage.getItem(DONE) || 'null');
    sessionStorage.removeItem(DONE);
    if (r) {
      const head = (r.headline || []).join(' · ');
      const n = r.new || 0;
      const en = (n ? `Imported ${plural(n, 'log', 'logs')}. ` : 'Rebuilt. ') + head;
      const z = (n ? `已匯入 ${n} 個記錄。` : '已重新建立。') + zhHead(r.headline || []);
      say(bar.msg, en, z, 'ok');
    }
  } catch (e) {
    // nothing to say
  }
  poll();
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) poll();
  });
})();
