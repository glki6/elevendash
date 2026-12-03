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

  const busy = (s) => {
    [bar.imp, bar.files, bar.rebuild, guide.imp, guide.check].forEach((b) => b && (b.disabled = true));
    const step = (s.lines || []).filter((l) => l.trim()).slice(-1)[0] || '';
    const what = s.kind === 'site' ? ['Redrawing the dashboard…', '正在重繪儀表板…'] : s.kind === 'rebuild'
      ? ['Rebuilding from the logs…', '正在從記錄重新建立…'] : s.kind === 'restore' ? ['Restoring the backup…', '正在還原備份…']
        : s.kind === 'share' ? ['Writing the dashboard to share…', '正在寫入要分享的儀表板…']
          : s.kind === 'logs' ? ['Exporting the logs…', '正在匯出記錄…'] : ['Importing…', '正在匯入…'];
    if (logs.go) logs.go.disabled = true;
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
    line.textContent = step ? ' ' + step.trim() : '';
    guideSay(what[0] + (s.kind === 'quest' ? ' The first import takes a minute or two.' : ''), what[1] + (s.kind === 'quest' ? '第一次匯入需要一兩分鐘。' : ''));
    showLog(s.lines, mine);
  };

  const finished = (s) => {
    const r = s.result || {};
    [bar.imp, bar.files, bar.rebuild].forEach((b) => (b.disabled = false));
    guideFree();
    showLog(s.lines, false);
    if (r.ok && r.changed) {
      try {
        sessionStorage.setItem(DONE, JSON.stringify(r));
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

  // Ball machine training (on the computer only). The dashboard's section lists what to train, the same picks as Train
  // this on the plan (window.ER.train). Train in game puts those items' presets in the game's ball machine file on the
  // Quest (app.py machine_put); Put back puts the copy kept before back. The phone gets a line saying where it is.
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
  };
  // the numbers the presets got in the game's ball machine, by item: 13.1–13.2 Serve to your forehand (switched on)
  const machGroups = (added) => {
    const gs = [];
    for (const p of added || []) {
      const num = p.number || String(p.name).split(' ')[0];
      const g = gs.find((x) => x.item === p.item && x.on === p.on);
      if (g) g.last = num;
      else gs.push({item: p.item, title: p.title || p.item, title_zh: p.title_zh || p.title || p.item, on: p.on, first: num, last: num, names: []});
      gs[gs.length - 1].names.push(p.name);
    }
    return gs;
  };
  const machList = (added) => {
    const ul = document.createElement('ul');
    ul.className = 'ed-bm-nums';
    for (const g of machGroups(added)) {
      const li = document.createElement('li'), b = document.createElement('b'), st = document.createElement('small');
      b.textContent = g.first === g.last ? g.first : `${g.first}–${g.last}`;
      li.title = g.names.join('\n');
      st.append(...two(g.on ? 'switched on' : 'off: switch it on in the game', g.on ? '已開啟' : '關閉：可在遊戲中開啟'));
      li.append(b, ' ', ...two(g.title, g.title_zh), ' ', st);
      ul.append(li);
    }
    return ul;
  };
  const machHead = (top, at) => {
    const after = top ? [`, after your own presets (up to ${top})`, `，在你自己的預設（到 ${top}）之後`] : ['', ''];
    return at ? [`In the game's ball machine since ${when(at, false)}${after[0]}:`, `${when(at, true)} 起在遊戲的發球機裡${after[1]}：`]
      : [`In the game's ball machine${after[0]}:`, `在遊戲的發球機裡${after[1]}：`];
  };
  const machShow = (v) => {
    if (!mach || !mach.undo) return;
    mach.undo.hidden = !v.undo;
    if (v.undo) mach.undo.replaceChildren(...two(`Put back the file from ${when(v.undo, false)}`, `放回 ${when(v.undo, true)} 的檔案`));
    const l = v.last;
    mach.now.hidden = !(l && l.added && l.added.length);
    if (mach.now.hidden) return mach.now.replaceChildren();
    const head = document.createElement('p'), h = machHead(l.top, l.at);
    head.append(...two(h[0], h[1]));
    mach.now.replaceChildren(head, machList(l.added));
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
        note.append(...two('Train in game is on the dashboard on your computer, where the app runs: it writes to the Quest from there.',
          '「在遊戲中訓練」在電腦上的儀表板裡，也就是 app 執行的地方：它從那裡寫入頭戴裝置。'));
        box.append(note);
        host.append(box);
        mach = {box};
        return;
      }
      const row = document.createElement('div'), put = document.createElement('button'), undo = document.createElement('button'),
        note = document.createElement('small'), msg = document.createElement('span'), now = document.createElement('div');
      row.className = 'ed-machine-row';
      put.type = undo.type = 'button';
      put.className = 'ed-app-btn ed-app-main ed-bm-go';
      put.id = 'ed-machine-put';
      put.append(...two('Train in game', '在遊戲中訓練'));
      undo.className = 'ed-app-link';
      undo.id = 'ed-machine-undo';
      undo.hidden = true;
      note.append(...two('Eleven must be open with File Sharing on. Afterwards quit Eleven and start it again: it reads the ball machine file when it starts. Then Practice › Ball machine. Your own presets stay, switched off, and a copy of the file is kept first.',
        'Eleven 必須開著，檔案分享也要開著。完成後請結束 Eleven 再重新開啟：它在啟動時讀取發球機檔案。然後到「練習 › 發球機」。你自己的預設會保留，但會關閉；也會先保留一份檔案副本。'));
      msg.className = 'ed-app-msg';
      msg.setAttribute('role', 'status');
      now.className = 'ed-bm-now';
      now.id = 'ed-machine-now';
      now.hidden = true;
      row.append(put, undo);
      box.append(row, note, msg, now);
      host.append(box);
      mach = {box, put, undo, msg, now, busy: false};
      const act = (action) => async () => {
        const t = machPicks();
        if (action === 'put' && (!t || !t.any)) return say(msg, 'Pick at least one item above first.', '請先在上面至少選一個項目。', 'bad');
        mach.busy = true;
        put.disabled = undo.disabled = true;
        say(msg, action === 'put' ? 'Reading the ball machine file on the Quest…' : 'Putting the earlier file back…',
          action === 'put' ? '正在讀取頭戴裝置上的發球機檔案…' : '正在放回先前的檔案…');
        try {
          const r = await A.api('POST', '/api/machine', action === 'put' ? {action, items: t.keys} : {action});
          if (action === 'put') {
            const nums = r.added.map((p) => p.number || String(p.name).split(' ')[0]);
            const span = nums.length > 1 ? `numbers ${nums[0]} to ${nums[nums.length - 1]}` : `number ${nums[0]}`;
            const spanZh = nums.length > 1 ? `${nums[0]} 到 ${nums[nums.length - 1]}` : nums[0];
            const own = r.top ? [`, after your own presets (up to ${r.top})`, `，排在你自己的預設（到 ${r.top}）之後`] : ['', ''];
            say(msg, `Done: ${plural(r.added.length, 'preset', 'presets')} in the game's ball machine as ${span}${own[0]}. ` +
              'Quit Eleven and start it again, then Practice › Ball machine.',
              `完成：${r.added.length} 個預設已放進遊戲的發球機，編號 ${spanZh}${own[1]}。請結束 Eleven 再重新開啟，然後到「練習 › 發球機」。`, 'ok');
          } else {
            say(msg, 'Done: the earlier file is back on the Quest. Quit Eleven and start it again.', '完成：先前的檔案已放回頭戴裝置。請結束 Eleven 再重新開啟。', 'ok');
          }
        } catch (err) {
          if (err.status === 502) say(msg, 'The Quest did not answer. Is Eleven open with File Sharing on?', '頭戴裝置沒有回應。Eleven 是否開著，檔案分享也開著？', 'bad');
          else say(msg, err.message, machZh(err.message), 'bad');
        }
        mach.busy = false;
        undo.disabled = false;
        machState();
        try {
          machShow(await A.api('GET', '/api/machine'));
        } catch (e) {
          // the buttons stay as they were
        }
      };
      put.addEventListener('click', act('put'));
      undo.addEventListener('click', act('undo'));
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

  // The coaching brief (Coaching, under Ball machine training): one page for a coach or an AI coaching tool (app.py
  // /api/coach, coach.py), in three lengths the player picks from first, each with its size for this data. The length
  // picked is shown here in both languages to read, and copied in one click. Copying also keeps it in export/coaching,
  // one file per data and length: named after the newest match, a new file only when there are new matches; with none,
  // the brief kept before is the one shown and copied, and the page says so. The phone copies too. The length picked
  // is this browser's (standard until another is picked).
  let brief = null;
  const BRIEF_ZH = [
    [/^an import is running/, '正在匯入，完成後再試。'],
    [/^there is no match data yet/, '還沒有比賽資料。'],
  ];
  const briefZh = (m) => (BRIEF_ZH.find(([re]) => re.test(m)) || [0, m])[1];
  const LENGTHS = {         // name, who it is for, in English and Chinese
    short: ['Short', '短版', 'For a small model, or a quick read', '給小型模型，或想快速看完'],
    standard: ['Standard', '標準版', 'For most AI tools', '給大多數 AI 工具'],
    detailed: ['Detailed', '詳細版', 'For a large model, or a coach', '給大型模型，或交給教練'],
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
  const ended = (stamp, z) => when(stamp.replace(' ', 'T'), z);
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
  const briefShow = () => {
    const v = brief.v;
    if (!v) return;
    const line = (b, z) => {        // a word count in English only: Chinese has no spaces to count by
      const at = ended(b.stamp, z), words = b.words.toLocaleString();
      if (b.saved) {
        return z ? `自 ${b.name} 之後沒有新比賽，所以這就是先前留下的那份簡報（到 ${at} 結束的比賽為止）。`
          : `No new matches since ${b.name}, so this is the brief kept before (up to your match that ended ${at}, ${words} words).`;
      }
      if (b.previous) {
        return z ? `自 ${b.previous} 之後有新比賽：這份到 ${at} 結束的比賽為止。複製時會另存為 ${b.name}。`
          : `New matches since ${b.previous}: this brief is up to your match that ended ${at} (${words} words). Copying keeps it as ${b.name}.`;
      }
      return z ? `到 ${at} 結束的比賽為止。複製時會存為 ${b.name}。`
        : `Up to your match that ended ${at} (${words} words). Copying keeps it as ${b.name}.`;
    };
    for (const [k, el] of Object.entries(brief.sizes)) {
      const n = v.sizes && v.sizes[k];
      el.replaceChildren(...(n ? two(`about ${about(n.en)} words`, `約 ${about(n.zh)} 字`) : []));
    }
    // an app started before there were lengths (its page read anew from disk) answers with the one brief it has
    brief.pick.hidden = !(v.length in LENGTHS);
    const [name, nameZh] = LENGTHS[v.length] || [];
    brief.copyLabel.replaceChildren(...(name ? two(`Copy the ${name.toLowerCase()} brief`, `複製${nameZh}簡報`)
      : two('Copy the brief', '複製簡報')));
    brief.state.replaceChildren(...two(line(v.en, false), line(v.zh, true)));
    brief.textEn.textContent = v.en.text;
    brief.textZh.textContent = v.zh.text;
    if (brief.folder) brief.folder.hidden = !(v.en.saved || v.zh.saved);
    brief.copy.disabled = brief.busy || brief.loading;
  };
  const briefLoad = async () => {
    const length = brief.length, ask = ++brief.asked;
    brief.loading = brief.copy.disabled = true;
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
      say(brief.msg, err.message, briefZh(err.message), 'bad');
    }
  };
  const briefUi = (s) => {
    const host = document.getElementById('brief-act');
    if (!host || !s.built) return;
    if (brief) {
      if (!brief.v && !brief.busy && !s.busy) briefLoad();       // asked during an import: ask again once it is done
      return;
    }
    const noapp = document.getElementById('brief-noapp');
    if (noapp) noapp.hidden = true;
    const box = document.createElement('div'), state = document.createElement('p'), row = document.createElement('div'),
      copy = document.createElement('button'), msg = document.createElement('span'), read = document.createElement('details'),
      sum = document.createElement('summary'), textEn = document.createElement('pre'), textZh = document.createElement('pre'),
      pick = document.createElement('fieldset'), legend = document.createElement('legend'),
      copyLabel = document.createElement('span');
    box.className = 'ed-share ed-bm ed-brief';
    box.id = 'ed-brief';
    // the length first: three choices, each with its size for this data, then the brief of the one picked to copy
    pick.className = 'ed-brief-len';
    pick.id = 'ed-brief-len';
    legend.append(...two('Pick a length', '選擇長度'));
    pick.append(legend);
    const sizes = {}, length = lengthKept();
    for (const [k, [name, nameZh, who, whoZh]] of Object.entries(LENGTHS)) {
      const opt = document.createElement('label'), input = document.createElement('input'), text = document.createElement('span'),
        head = document.createElement('b'), size = document.createElement('span'), for_ = document.createElement('small');
      opt.className = 'ed-brief-opt';
      input.type = 'radio';
      input.name = 'ed-brief-length';
      input.value = k;
      input.checked = k === length;
      text.className = 'ed-brief-opt-text';
      head.append(...two(name, nameZh));
      size.className = 'ed-brief-size';
      for_.append(...two(who, whoZh));
      text.append(head, size, for_);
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
    state.className = 'ed-brief-state';
    state.id = 'ed-brief-state';
    row.className = 'ed-machine-row';
    copy.type = 'button';
    copy.className = 'ed-app-btn ed-app-main ed-bm-go';
    copy.id = 'ed-brief-copy';
    copy.disabled = true;
    const [name0, nameZh0] = LENGTHS[length];
    copyLabel.append(...two(`Copy the ${name0.toLowerCase()} brief`, `複製${nameZh0}簡報`));
    copy.append(copyLabel);
    row.append(copy);
    let folder = null;
    if (!s.remote) {          // where it is kept is the computer's business
      folder = document.createElement('button');
      folder.type = 'button';
      folder.className = 'ed-app-link';
      folder.id = 'ed-brief-folder';
      folder.hidden = true;
      folder.append(...two('Open the folder', '開啟資料夾'));
      folder.addEventListener('click', () => openSub('export/coaching'));
      row.append(folder);
    }
    msg.className = 'ed-app-msg';
    msg.setAttribute('role', 'status');
    read.className = 'ed-brief-read';
    sum.append(...two('Read it here', '在這裡閱讀'));
    textEn.dataset.l = 'en';
    textZh.dataset.l = 'zh';
    textZh.lang = 'zh-Hant';
    textEn.className = textZh.className = 'ed-brief-text';
    textEn.tabIndex = textZh.tabIndex = 0;
    read.append(sum, textEn, textZh);
    box.append(pick, state, row, msg, read);
    host.append(box);
    brief = {box, pick, sizes, state, copy, copyLabel, folder, msg, read, textEn, textZh, length, v: null, busy: false,
      loading: false, asked: 0};
    copy.addEventListener('click', async () => {
      const lang = zh() ? 'zh' : 'en', v = brief.v, b = v && v[lang];
      if (!b || brief.busy || brief.loading) return;
      brief.busy = copy.disabled = true;
      const copying = copyText(b.text);        // first, while the click still counts as the person's own
      msg.replaceChildren();
      msg.className = 'ed-app-msg';
      const copied = await copying;
      try {
        const r = await A.api('POST', '/api/coach', {lang, length: v.length});
        v[lang] = r;
        if (brief.v === v) briefShow();
        if (r.text !== b.text) {        // new matches came in since this page asked: the copy is the older brief
          say(msg, 'There are newer matches than this page showed: press Copy the brief again for the newer brief.',
            '有比這頁顯示的更新的比賽：請再按一次「複製簡報」取得較新的簡報。', 'bad');
        } else if (!copied) {
          read.open = true;
          getSelection().selectAllChildren(lang === 'zh' ? textZh : textEn);
          say(msg, 'This browser would not copy it: the brief is selected below, so press Ctrl+C (or copy it from the menu).',
            '這個瀏覽器無法複製：簡報已在下方選取，請按 Ctrl+C（或從選單複製）。', 'bad');
        } else if (r.new) {
          say(msg, `Copied, and kept as a new brief: ${r.name}. Paste it into an AI coaching tool, or give it to a coach.`,
            `已複製，並另存為新的簡報：${r.name}。可貼到 AI 教練工具，或交給教練。`, 'ok');
        } else {
          say(msg, `Copied. No new matches since ${r.name}, so this is the brief kept before: no new file.`,
            `已複製。自 ${r.name} 之後沒有新比賽，所以這是先前留下的簡報：沒有寫新檔案。`, 'ok');
        }
      } catch (err) {
        say(msg, copied ? 'Copied, but not kept: ' + err.message : err.message,
          copied ? '已複製，但沒有存檔：' + briefZh(err.message) : briefZh(err.message), 'bad');
      }
      brief.busy = false;
      copy.disabled = !brief.v || brief.loading;
    });
    if (!s.busy) briefLoad();
  };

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
    showReport(s.report);
    if (guide.quest && s.quest && !guide.quest.value && document.activeElement !== guide.quest) guide.quest.value = s.quest;
    // on the phone the bar leaves out what only makes sense at the computer: its folders, shortcuts and the phone link
    bar.home.textContent = s.home || '';
    bar.home.parentElement.hidden = bar.folder.hidden = !s.home;
    if (s.home) document.querySelectorAll('.ed-home-text').forEach((el) => (el.textContent = s.home));
    bar.phone.hidden = !!s.remote || !s.matches;      // the phone link is for a dashboard, so it waits for one
    bar.quit.hidden = bar.restart.hidden = !!s.remote;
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
    if (logs.btn && !logs.box.hidden) logsLabel();
    if (seq !== null && s.seq !== seq && mine) {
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
      timer = setTimeout(poll, s.busy ? 800 : s.packing ? 4000 : 30000);
    } catch (e) {
      if (!stopped) {
        stopped = true;
        [bar.imp, bar.files, bar.rebuild].forEach((b) => (b.disabled = true));
        say(bar.msg, 'The app has stopped. Open Eleven Dashboard again to import.', '程式已停止。請重新開啟 Eleven 儀表板再匯入。', 'bad');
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
      const s = await A.api('POST', '/api/settings', {quest: bar.quest.value, hand: bar.hand.value, theme: bar.theme.value, lang: bar.lang.value});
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
    const top = Math.max(8, Math.round(r.bottom + 8));
    el.style.top = top + 'px';
    el.style.right = (narrow ? 8 : Math.max(8, Math.round(w - r.right))) + 'px';
    el.style.left = narrow ? '8px' : '';
    el.style.maxHeight = Math.max(160, window.innerHeight - top - 12) + 'px';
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
