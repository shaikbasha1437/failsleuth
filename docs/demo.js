/* The interactive page around docs/failsleuth.js. */
(function () {
  'use strict';
  var P = window.FailSleuth, SAMPLE = window.FAILSLEUTH_SAMPLE;
  var $ = function (id) { return document.getElementById(id); };
  var SAMPLE_JUNIT = ['unit.xml', 'integration.xml', 'e2e.xml'];
  var state = null, report = null, fmt = 'text', usingSample = true;

  function el(tag, attrs, kids) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === 'text') e.textContent = attrs[k];
      else if (k === 'cls') e.className = attrs[k];
      else if (k.slice(0, 2) === 'on') e.addEventListener(k.slice(2), attrs[k]);
      else e.setAttribute(k, attrs[k]);
    });
    (kids || []).forEach(function (c) { if (c !== null && c !== undefined) e.appendChild(typeof c === 'string' ? document.createTextNode(c) : c); });
    return e;
  }
  function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); return node; }
  function show(id, on) { $(id).hidden = !on; }
  function plural(n, w) { return n + ' ' + w + (n === 1 ? '' : 's'); }

  // ---- inputs ---------------------------------------------------------------------------
  function addJunit(name, xml) {
    var box = el('div', { cls: 'jf' });
    var nameInput = el('input', { type: 'text', value: name || 'report.xml', 'aria-label': 'File name', spellcheck: 'false' });
    var area = el('textarea', { spellcheck: 'false', 'aria-label': 'JUnit XML' });
    area.value = xml || '';
    box.appendChild(el('div', { cls: 'row' }, [nameInput, el('button', { type: 'button', text: 'Remove', onclick: function () { box.remove(); countFiles(); } })]));
    box.appendChild(area);
    $('junit-list').appendChild(box);
    countFiles();
  }
  function countFiles() { $('file-count').textContent = plural($('junit-list').children.length, 'JUnit file'); }
  function readJunitInputs() {
    return Array.prototype.map.call($('junit-list').children, function (box) {
      return { name: box.querySelector('input').value, xml: box.querySelector('textarea').value };
    });
  }
  function isSampleInput() {
    var files = readJunitInputs();
    return files.length === 3 && files.every(function (f, i) {
      return f.name === SAMPLE_JUNIT[i] && f.xml === SAMPLE.files['junit/' + SAMPLE_JUNIT[i]];
    }) && $('context').value === SAMPLE.files['context.json'] && $('use-context').checked;
  }
  function loadSample() {
    clear($('junit-list'));
    SAMPLE_JUNIT.forEach(function (n) { addJunit(n, SAMPLE.files['junit/' + n]); });
    $('context').value = SAMPLE.files['context.json'];
    $('use-context').checked = true;
    run();
  }
  function startEmpty() {
    clear($('junit-list'));
    addJunit('report.xml', '<testsuites>\n  <testsuite name="unit">\n    <testcase classname="tests.test_example" name="test_ok" file="tests/test_example.py"/>\n  </testsuite>\n</testsuites>\n');
    $('context').value = '{\n  "commits": [],\n  "history": {},\n  "owners": {}\n}\n';
    $('editor-box').open = true;
    run();
  }
  function openFiles(ev) {
    var files = Array.prototype.slice.call(ev.target.files || []);
    if (!files.length) return;
    var xmls = files.filter(function (f) { return !/\.json$/i.test(f.name); });
    if (xmls.length) clear($('junit-list'));
    var jobs = files.map(function (f) {
      return f.text().then(function (text) { return { name: f.name, text: text, json: /\.json$/i.test(f.name) }; });
    });
    Promise.all(jobs).then(function (read) {
      read.forEach(function (f) {
        if (f.json) { $('context').value = f.text; $('use-context').checked = true; } else addJunit(f.name, f.text);
      });
      $('editor-box').open = true;
      ev.target.value = '';
      run();
    });
  }
  function options() {
    var h = Number($('history-min').value);
    return { fail_on: $('fail-on').value, history_min: h, review: 'interrupt' };
  }

  // ---- run --------------------------------------------------------------------------------
  function run() {
    $('error').hidden = true;
    usingSample = isSampleInput();
    try {
      var context = $('use-context').checked && $('context').value.trim() ? P.parseContextText($('context').value) : null;
      state = P.start({ junit: readJunitInputs(), context: context }, options(), null);
    } catch (e) {
      $('error').textContent = (e instanceof P.InputError ? 'Input problem: ' : 'Error: ') + e.message;
      $('error').hidden = false;
      ['summary-card', 'clusters-card', 'review-card', 'drafts-card', 'report-card'].forEach(function (id) { show(id, false); });
      state = null;
      drawTrace(null);
      return;
    }
    report = state.paused ? null : state.report;
    drawTrace(state);
    drawSummary();
    drawClusters();
    if (state.paused) { drawReview(); show('drafts-card', false); show('report-card', false); }
    else { show('review-card', false); drawDrafts(); }
  }

  function drawTrace(st) {
    var ol = clear($('trace'));
    P.NODES.forEach(function (name, i) {
      var cls = '';
      if (st) {
        if (st.trace.indexOf(name) !== -1) cls = 'done';
        else if (st.paused && name === 'human_review') cls = 'paused';
        else if (!st.paused) cls = 'skipped';
      }
      var li = el('li', { cls: cls, title: cls === 'skipped' ? 'not visited on this run' : (cls === 'paused' ? 'waiting at interrupt()' : '') },
        [el('span', { cls: 'n', text: String(i + 1) }), name]);
      ol.appendChild(li);
    });
  }

  function stat(n, label) { return el('div', { cls: 'stat' }, [el('b', { text: String(n) }), el('span', { text: label })]); }
  function current() {
    var tests = state.tests || [], count = { passed: 0, failed: 0, error: 0, skipped: 0, passed_on_retry: 0 };
    tests.forEach(function (t) { count[t.status] += 1; });
    return { tests: tests, count: count, clusters: state.clusters || [], drafts: state.drafts || [] };
  }
  function drawSummary() {
    var c = current();
    show('summary-card', true);
    clear($('stats'));
    var pending = c.drafts.filter(function (d) { return d.status === 'pending' || d.status === 'draft'; }).length;
    [[c.tests.length, 'tests'], [c.count.passed, 'passed'], [c.count.failed, 'failed'], [c.count.error, 'errors'],
      [c.count.skipped, 'skipped'], [c.count.passed_on_retry, 'passed on retry'], [c.clusters.length, 'clusters'],
      [c.drafts.length, 'drafts'], [pending, state.paused ? 'waiting for review' : 'left as drafts']].forEach(function (s) {
      $('stats').appendChild(stat(s[0], s[1]));
    });
    var by = {};
    c.clusters.forEach(function (x) { by[x.classification] = (by[x.classification] || 0) + 1; });
    var max = Math.max.apply(null, [1].concat(P.CLASSES.map(function (k) { return by[k] || 0; })));
    var bars = clear($('classes'));
    P.CLASSES.forEach(function (k) {
      var n = by[k] || 0;
      bars.appendChild(el('div', { cls: 'bar' }, [el('span', { text: k }),
        el('div', { cls: 'track' }, [el('div', { cls: 'fill ' + k, style: 'width:' + (100 * n / max) + '%' })]), el('b', { text: String(n) })]));
    });
    var notes = clear($('notes'));
    (state.notes || []).concat(state.warnings || []).forEach(function (n) { notes.appendChild(el('p', { cls: 'muted small', text: 'Note: ' + n })); });
  }

  function drawClusters() {
    var box = clear($('clusters'));
    var clusters = state.clusters || [];
    show('clusters-card', clusters.length > 0);
    clusters.forEach(function (c) {
      var kids = [
        el('div', { cls: 'head' }, [c.id + ' ' + c.type + ' in ' + (c.where || 'an unknown frame'),
          el('span', { cls: 'tag ' + c.classification, text: c.classification + ' ' + P.fmt2(c.confidence) })]),
        el('p', { cls: 'muted', text: c.example }),
        el('p', { text: plural(c.tests.length, 'test') + ' · fingerprint ' + c.fingerprint })
      ];
      kids.push(el('ul', {}, c.tests.map(function (t) { return el('li', {}, [el('code', { text: t })]); })));
      if (c.evidence && c.evidence.length) {
        kids.push(el('p', { cls: 'muted small', text: 'Evidence' }));
        kids.push(el('ul', {}, c.evidence.map(function (e) { return el('li', { text: e }); })));
      }
      if (c.candidates && c.candidates.length) {
        kids.push(el('p', { cls: 'muted small', text: 'Commits scored' }));
        kids.push(el('ul', {}, c.candidates.map(function (x) {
          var isSuspect = c.suspect && c.suspect.sha === x.sha;
          return el('li', { cls: 'cand' + (isSuspect ? ' suspect' : '') },
            [x.sha + ' ' + x.author + ' score ' + x.score + (isSuspect ? ' (suspect, ' + c.suspect.team + ')' : '') + ': ' + x.reasons.join('; ')]);
        })));
      } else if (c.classification === 'regression' || c.classification === 'test_data') {
        kids.push(el('p', { cls: 'muted small', text: 'No commit in the context touches these files.' }));
      }
      box.appendChild(el('div', { cls: 'cl ' + c.classification }, kids));
    });
  }

  // ---- review -----------------------------------------------------------------------------
  var SEVERITIES = ['low', 'medium', 'high', 'critical'];
  function drawReview() {
    show('review-card', true);
    $('use-sample-decisions').hidden = !usingSample;
    var box = clear($('pending'));
    state.payload.pending.forEach(function (p) {
      var name = 'd-' + p.draft;
      var sev = el('select', { 'aria-label': 'Severity for ' + p.draft }, SEVERITIES.map(function (s) {
        var o = el('option', { value: s, text: s }); if (s === p.severity) o.selected = true; return o;
      }));
      var owner = el('input', { type: 'text', value: p.owner, 'aria-label': 'Owner for ' + p.draft, spellcheck: 'false' });
      var title = el('input', { type: 'text', value: p.title, 'aria-label': 'Title for ' + p.draft });
      var edit = el('div', { cls: 'edit', hidden: 'hidden' }, [el('label', {}, ['Severity ', sev]), el('label', {}, ['Owner ', owner]),
        el('label', { cls: 'title' }, ['Title ', title])]);
      function radio(v, label) {
        var input = el('input', { type: 'radio', name: name, value: v, onchange: function () { edit.hidden = v !== 'edit'; } });
        if (v === 'undecided') input.checked = true;
        return el('label', {}, [input, ' ' + label]);
      }
      var card = el('div', { cls: 'pd', 'data-draft': p.draft }, [
        el('div', { cls: 'head', text: p.draft + ' ' + p.kind + ' [' + p.severity + '] ' + p.title }),
        el('div', { cls: 'why', text: p.cluster + ' ' + p.classification + ' · ' + plural(p.tests, 'test') + ' · owner ' + p.owner + ' · ' + p.reason }),
        el('div', { cls: 'choices' }, [radio('approve', 'approve'), radio('reject', 'reject'), radio('edit', 'edit'), radio('undecided', 'leave undecided')]),
        edit
      ]);
      card._fields = { sev: sev, owner: owner, title: title, edit: edit, original: p };
      box.appendChild(card);
    });
  }
  function setChoice(card, value, fields) {
    card.querySelector('input[value="' + value + '"]').checked = true;
    card._fields.edit.hidden = value !== 'edit';
    if (fields) {
      if (fields.severity) card._fields.sev.value = fields.severity;
      if (fields.owner) card._fields.owner.value = fields.owner;
      if (fields.title) card._fields.title.value = fields.title;
    }
  }
  function cards() { return Array.prototype.slice.call($('pending').querySelectorAll('.pd')); }
  function useSampleDecisions() {
    var d = JSON.parse(SAMPLE.files['decisions.json']).decisions;
    cards().forEach(function (card) {
      var v = d[card.getAttribute('data-draft')];
      if (v === undefined) setChoice(card, 'undecided');
      else if (typeof v === 'string') setChoice(card, v);
      else setChoice(card, v.decision, v);
    });
  }
  function collect() {
    var out = {};
    cards().forEach(function (card) {
      var id = card.getAttribute('data-draft'), f = card._fields, o = f.original;
      var v = card.querySelector('input[type=radio]:checked').value;
      if (v === 'approve' || v === 'reject') out[id] = v;
      else if (v === 'edit') {
        var d = { decision: 'edit' };
        if (f.sev.value !== o.severity) d.severity = f.sev.value;
        if (f.owner.value.trim() && f.owner.value.trim() !== o.owner) d.owner = f.owner.value.trim();
        if (f.title.value.trim() && f.title.value.trim() !== o.title) d.title = f.title.value.trim();
        out[id] = d;
      }
    });
    return out;
  }
  function resume() {
    if (!state || !state.paused) return;
    report = P.finish(state, collect());
    drawTrace(state);
    show('review-card', false);
    drawSummary();
    drawDrafts();
    $('drafts-card').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  // ---- drafts, answer key, report -----------------------------------------------------------
  var STATUS = { ready_to_file: 'ready to file', rejected: 'rejected', draft: 'draft (undecided)' };
  function drawDrafts() {
    var box = clear($('drafts'));
    var drafts = report.drafts || [];
    show('drafts-card', true);
    if (!drafts.length) box.appendChild(el('p', { cls: 'ok', text: 'No failing tests, so there is nothing to draft.' }));
    drafts.forEach(function (d) {
      var by = d.decided_by ? ' (' + (d.decision === 'edit' ? 'edited' : d.decision === 'approve' ? 'approved' : d.decision === 'reject' ? 'rejected' : 'filed') + ' by ' + d.decided_by + ')' : '';
      var kids = [
        el('div', { cls: 'head' }, [d.id + ' ' + d.kind + ' [' + d.severity + '] ' + d.title, el('span', { cls: 'st st-' + d.status, text: STATUS[d.status] + by })]),
        el('p', { cls: 'muted small', text: d.cluster + ' ' + d.classification + ' · owner ' + d.owner + (d.suspect ? ' · suspect ' + d.suspect.sha + ' by ' + d.suspect.author : '') }),
        el('p', { text: d.summary }),
        el('p', {}, [el('b', { text: 'Next: ' }), d.suggestion])
      ];
      if (d.repro && d.repro.length) kids.push(el('ul', {}, d.repro.map(function (r) { return el('li', {}, [el('code', { text: r })]); })));
      var changes = Object.keys(d.changes || {});
      if (changes.length) kids.push(el('p', { cls: 'muted small', text: 'Changed: ' + changes.map(function (k) { return k + ' ' + d.changes[k][0] + ' -> ' + d.changes[k][1]; }).join('; ') }));
      if (d.note) kids.push(el('p', { cls: 'muted small', text: 'Note: ' + d.note }));
      box.appendChild(el('div', { cls: 'dr' }, kids));
    });
    drawAnswerKey();
    show('report-card', true);
    drawReport();
  }
  function drawAnswerKey() {
    var box = clear($('answer-key'));
    if (!usingSample || !Number($('history-min').value) || Number($('history-min').value) !== 3) return;
    var exp = SAMPLE.expected, got = report.clusters || [];
    box.appendChild(el('h3', { text: 'Answer key for the sample' }));
    var rows = exp.clusters.map(function (e, i) {
      var g = got[i];
      var ok = g && g.classification === e.classification && (g.suspect ? g.suspect.sha : null) === e.suspect &&
        JSON.stringify(g.tests) === JSON.stringify(e.tests);
      return el('tr', {}, [el('td', { text: g ? g.id : '-' }), el('td', { text: e.label }),
        el('td', { text: e.classification + (e.suspect ? ', ' + e.suspect : '') }),
        el('td', { cls: ok ? 'ok' : 'bad', text: ok ? 'found' : 'missed' })]);
    });
    box.appendChild(el('table', { cls: 'key' }, [el('thead', {}, [el('tr', {}, ['Cluster', 'Planted', 'Expected', 'Result'].map(function (h) { return el('th', { text: h }); }))]),
      el('tbody', {}, rows)]));
    var blamed = got.filter(function (c) { return c.suspect && exp.not_blamed.indexOf(c.suspect.sha) !== -1; }).length;
    box.appendChild(el('p', { cls: blamed ? 'bad' : 'ok', text: blamed ? 'A decoy commit was blamed.' : 'No decoy commit was blamed (' + exp.not_blamed.join(', ') + ').' }));
  }
  function render() {
    if (fmt === 'markdown') return P.renderMarkdown(report);
    if (fmt === 'github') return P.renderGithub(report);
    if (fmt === 'json') return P.renderJson(report);
    return P.renderText(report);
  }
  function drawReport() { $('report').textContent = render(); }

  // ---- wiring ---------------------------------------------------------------------------------
  $('ver').textContent = 'v' + P.VERSION;
  $('load-sample').addEventListener('click', loadSample);
  $('clear-all').addEventListener('click', startEmpty);
  $('files').addEventListener('change', openFiles);
  $('add-junit').addEventListener('click', function () { addJunit('report' + ($('junit-list').children.length + 1) + '.xml', ''); });
  $('run').addEventListener('click', run);
  $('fail-on').addEventListener('change', run);
  $('history-min').addEventListener('change', run);
  $('use-context').addEventListener('change', run);
  $('use-sample-decisions').addEventListener('click', useSampleDecisions);
  $('approve-all').addEventListener('click', function () { cards().forEach(function (c) { setChoice(c, 'approve'); }); });
  $('reject-all').addEventListener('click', function () { cards().forEach(function (c) { setChoice(c, 'reject'); }); });
  $('resume').addEventListener('click', resume);
  Array.prototype.forEach.call(document.querySelectorAll('.tabs button[data-fmt]'), function (b) {
    b.addEventListener('click', function () {
      fmt = b.getAttribute('data-fmt');
      Array.prototype.forEach.call(document.querySelectorAll('.tabs button[data-fmt]'), function (x) { x.classList.toggle('on', x === b); });
      drawReport();
    });
  });
  $('copy').addEventListener('click', function () {
    var text = $('report').textContent;
    if (navigator.clipboard) navigator.clipboard.writeText(text).then(function () { $('copy').textContent = 'Copied'; setTimeout(function () { $('copy').textContent = 'Copy'; }, 1500); }, function () {});
  });
  loadSample();
})();
