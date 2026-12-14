/* failsleuth in the browser: a line-by-line port of the Python package (src/failsleuth).
   tests/test_demo.py runs it under node and checks it produces exactly what Python produces. */
(function (root) {
  'use strict';
  var VERSION = '0.1.0';

  function InputError(message) { this.name = 'InputError'; this.message = message; }
  InputError.prototype = Object.create(Error.prototype);
  InputError.prototype.constructor = InputError;

  // ---- util ------------------------------------------------------------------------------
  function isObj(v) { return v !== null && typeof v === 'object' && !Array.isArray(v); }
  function isStr(v) { return typeof v === 'string'; }
  function given(v) { return v !== undefined && v !== null; }
  function truthy(v) {
    if (!given(v) || v === false || v === 0 || v === '') return false;
    if (Array.isArray(v)) return v.length > 0;
    if (isObj(v)) return Object.keys(v).length > 0;
    return true;
  }
  function has(o, k) { return Object.prototype.hasOwnProperty.call(o, k); }
  function getOr(o, k, d) { return has(o, k) ? o[k] : d; }
  function pad2(n) { return n < 10 ? '0' + n : String(n); }
  function plural(n, word, many) { return n + ' ' + (n === 1 ? word : (many || word + 's')); }
  function fmt2(x) { return x.toFixed(2); }
  function strip(s) { return s.replace(/^[ \t]+|[ \t]+$/g, ''); }
  function rstripDots(s) { return s.replace(/\.+$/, ''); }
  function trunc(s, n) {
    var cps = Array.from(s);
    if (cps.length <= n) return s;
    return cps.slice(0, n - 3).join('').replace(/[ \t]+$/, '') + '...';
  }
  function utf8(s) {
    if (typeof TextEncoder !== 'undefined') return Array.from(new TextEncoder().encode(s));
    return Array.from(unescape(encodeURIComponent(s))).map(function (c) { return c.charCodeAt(0); });
  }
  function fnv1a(s) {
    var h = 0x811c9dc5;
    utf8(s).forEach(function (b) { h = Math.imul((h ^ b) >>> 0, 0x01000193) >>> 0; });
    var hex = h.toString(16);
    while (hex.length < 8) hex = '0' + hex;
    return hex;
  }
  function isWhole(v) { return typeof v === 'number' && isFinite(v) && Number.isInteger(v); }
  function dirname(p) { var k = p.lastIndexOf('/'); return k === -1 ? '' : p.slice(0, k); }
  function basename(p) { return p.slice(p.lastIndexOf('/') + 1); }
  function ownerFor(path, owners) {
    var best = -1, team = null;
    Object.keys(owners).forEach(function (prefix) {
      if (path.indexOf(prefix) === 0 && prefix.length > best) { best = prefix.length; team = owners[prefix]; }
    });
    return team;
  }
  function firstLine(s) {
    var lines = s.split('\n');
    for (var i = 0; i < lines.length; i++) if (strip(lines[i])) return strip(lines[i]);
    return '';
  }
  function uniq(items) { var out = []; items.forEach(function (x) { if (out.indexOf(x) === -1) out.push(x); }); return out; }
  function startsWith(s, p, at) { return s.substr(at || 0, p.length) === p; }

  // ---- xml -------------------------------------------------------------------------------
  var NAME = /[A-Za-z_:][A-Za-z0-9_:.\-]*/y;
  var REF = /&(?:#x([0-9A-Fa-f]+)|#([0-9]+)|([A-Za-z]+));/y;
  var ENTITIES = { lt: '<', gt: '>', amp: '&', quot: '"', apos: "'" };
  var WS = ' \t\n';
  function matchAt(re, s, i) { re.lastIndex = i; var m = re.exec(s); return m ? { m: m, end: re.lastIndex } : null; }

  function parseXml(text, label) {
    label = label || 'XML';
    if (text.charAt(0) === '\ufeff') text = text.slice(1);
    text = text.split('\r\n').join('\n').split('\r').join('\n');
    var n = text.length, i = 0, stack = [], rootEl = null;
    function fail(msg, pos) {
      var line = text.slice(0, pos).split('\n').length;
      throw new InputError(label + ': not well-formed XML: ' + msg + ' (line ' + line + ')');
    }
    function decode(raw, pos) {
      var out = '', j = 0;
      for (;;) {
        var amp = raw.indexOf('&', j);
        if (amp === -1) return out + raw.slice(j);
        out += raw.slice(j, amp);
        var r = matchAt(REF, raw, amp);
        if (!r) fail('bare & (write &amp;)', pos);
        var m = r.m;
        if (m[3] !== undefined) {
          if (!has(ENTITIES, m[3])) fail('unknown entity &' + m[3] + ';', pos);
          out += ENTITIES[m[3]];
        } else {
          var cp = m[1] !== undefined ? parseInt(m[1], 16) : parseInt(m[2], 10);
          if (cp === 0 || cp > 0x10ffff || (cp >= 0xd800 && cp <= 0xdfff)) fail('bad character reference', pos);
          out += String.fromCodePoint(cp);
        }
        j = r.end;
      }
    }
    function addText(chunk, pos) {
      if (stack.length) stack[stack.length - 1].text += decode(chunk, pos);
      else if (chunk.replace(/[ \t\n]+/g, '')) fail('text outside the root element', pos);
    }
    function skipWs(j) { while (j < n && WS.indexOf(text.charAt(j)) !== -1) j++; return j; }
    while (i < n) {
      var lt = text.indexOf('<', i), end, j, m;
      if (lt === -1) { addText(text.slice(i), i); break; }
      if (lt > i) addText(text.slice(i, lt), i);
      if (startsWith(text, '<!--', lt)) {
        end = text.indexOf('-->', lt + 4);
        if (end === -1) fail('unclosed comment', lt);
        i = end + 3; continue;
      }
      if (startsWith(text, '<![CDATA[', lt)) {
        end = text.indexOf(']]>', lt + 9);
        if (end === -1) fail('unclosed CDATA section', lt);
        if (!stack.length) fail('CDATA outside the root element', lt);
        stack[stack.length - 1].text += text.slice(lt + 9, end);
        i = end + 3; continue;
      }
      if (startsWith(text, '<?', lt)) {
        end = text.indexOf('?>', lt + 2);
        if (end === -1) fail('unclosed processing instruction', lt);
        i = end + 2; continue;
      }
      if (startsWith(text, '<!', lt)) fail('DOCTYPE and other declarations are not allowed', lt);
      if (startsWith(text, '</', lt)) {
        m = matchAt(NAME, text, lt + 2);
        if (!m) fail('bad closing tag', lt);
        var cname = m.m[0];
        j = skipWs(m.end);
        if (j >= n || text.charAt(j) !== '>') fail('bad closing tag </' + cname + '>', lt);
        if (!stack.length || stack[stack.length - 1].tag !== cname) fail('unexpected closing tag </' + cname + '>', lt);
        stack.pop();
        i = j + 1; continue;
      }
      m = matchAt(NAME, text, lt + 1);
      if (!m) fail('bad start tag', lt);
      if (rootEl !== null && !stack.length) fail('more than one root element', lt);
      var tag = m.m[0];
      var el = { tag: tag, attrs: {}, children: [], text: '' };
      var closed;
      j = m.end;
      for (;;) {
        var k = j;
        j = skipWs(j);
        if (j >= n) fail('unclosed start tag <' + tag + '>', lt);
        if (startsWith(text, '/>', j)) { closed = true; j += 2; break; }
        if (text.charAt(j) === '>') { closed = false; j += 1; break; }
        var am = matchAt(NAME, text, j);
        if (j === k || !am) fail('bad attribute in <' + tag + '>', j);
        var aname = am.m[0];
        j = skipWs(am.end);
        if (j >= n || text.charAt(j) !== '=') fail('attribute ' + aname + ' has no value', j);
        j = skipWs(j + 1);
        if (j >= n || '"\''.indexOf(text.charAt(j)) === -1) fail('attribute ' + aname + ' is not quoted', j);
        end = text.indexOf(text.charAt(j), j + 1);
        if (end === -1) fail('attribute ' + aname + ' is not closed', j);
        var raw = text.slice(j + 1, end);
        if (raw.indexOf('<') !== -1) fail("'<' in attribute " + aname, j);
        if (has(el.attrs, aname)) fail('duplicate attribute ' + aname, j);
        el.attrs[aname] = decode(raw, j);
        j = end + 1;
      }
      if (stack.length) stack[stack.length - 1].children.push(el);
      else rootEl = el;
      if (!closed) stack.push(el);
      i = j;
    }
    if (stack.length) fail('unclosed element <' + stack[stack.length - 1].tag + '>', n);
    if (rootEl === null) fail('no root element', n);
    return rootEl;
  }

  // ---- junit -----------------------------------------------------------------------------
  var FAILING = ['failed', 'error', 'passed_on_retry'];
  var HARD = ['failed', 'error'];
  var TYPE_PREFIX = /^([A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception|Failure|Timeout|Exit|Interrupt|Violation))(?::|$)/;
  var E_LINE = /^E[ \t]+([^ \t].*)$/;
  var FRAME_PY = /^[ \t]*File "([^"]+)", line [0-9]+, in ([A-Za-z_<][A-Za-z0-9_<>.]*)/;
  var FRAME_PYTEST = /^([^ \t:"]+\.py):[0-9]+: in ([A-Za-z_<][A-Za-z0-9_<>.]*)/;
  var FRAME_PYTEST_LAST = /^([^ \t:"]+\.py):[0-9]+: ([A-Za-z_][A-Za-z0-9_.]*)$/;
  var STDLIB = /(?:^|\/)lib\/python[0-9.]*\//;
  var DRIVE = /^[A-Za-z]:\//;
  var UPPER = /^[A-Z]/;

  function normPath(path) {
    var p = strip(path).split('\\').join('/');
    var markers = ['site-packages/', 'dist-packages/'];
    for (var i = 0; i < markers.length; i++) {
      var k = p.indexOf(markers[i]);
      if (k !== -1) return ['<lib>/' + p.slice(k + markers[i].length), true];
    }
    var m = STDLIB.exec(p);
    if (m) return ['<stdlib>/' + p.slice(m.index + m[0].length), true];
    if (p.charAt(0) === '<') return [p, true];
    if (p.charAt(0) === '/' || DRIVE.test(p)) {
      var found = [p.indexOf('/src/'), p.indexOf('/tests/'), p.indexOf('/test/')].filter(function (x) { return x !== -1; });
      if (found.length) return [p.slice(Math.min.apply(null, found) + 1), false];
      return [p, false];
    }
    while (p.slice(0, 2) === './') p = p.slice(2);
    return [p, false];
  }
  function parseFrames(text) {
    var frames = [];
    text.split('\n').forEach(function (line) {
      var m = FRAME_PY.exec(line) || FRAME_PYTEST.exec(line), func = null;
      if (m) func = m[2];
      else { m = FRAME_PYTEST_LAST.exec(line); if (m) func = ''; }
      if (m && func !== null) {
        var np = normPath(m[1]);
        frames.push({ path: np[0], func: func, lib: np[1] });
      }
    });
    return frames;
  }
  function testIdentity(name, classname, file) {
    var parts = classname ? classname.split('.').filter(function (p) { return p; }) : [];
    var cls = [];
    while (parts.length && UPPER.test(parts[parts.length - 1])) cls.unshift(parts.pop());
    var path;
    if (file) path = normPath(file)[0];
    else if (parts.length) path = parts.join('/') + '.py';
    else path = '';
    var head = path || cls.join('.');
    if (path && cls.length) head = path + '::' + cls.join('::');
    return [head ? head + '::' + name : name, path];
  }
  function failureInfo(el, kind) {
    var attrs = el.attrs, body = el.text;
    el.children.forEach(function (c) { if (c.tag === 'stackTrace') body += '\n' + c.text; });
    var rawMsg = getOr(attrs, 'message', '');
    var msg = firstLine(rawMsg), lines, i, m;
    if (!msg) {
      lines = body.split('\n');
      for (i = 0; i < lines.length; i++) { m = E_LINE.exec(lines[i]); if (m) { msg = strip(m[1]); break; } }
    }
    if (!msg) msg = firstLine(body);
    var etype = strip(getOr(attrs, 'type', ''));
    if (!etype) { m = TYPE_PREFIX.exec(msg); etype = m ? m[1] : kind; }
    var parts = etype.split('.');
    var short = parts[parts.length - 1] || etype;
    var prefixes = [etype + ':', short + ':'];
    for (i = 0; i < prefixes.length; i++) {
      if (startsWith(msg, prefixes[i])) { msg = strip(msg.slice(prefixes[i].length)); break; }
    }
    return { type: etype, short_type: short, message: msg, detail: rawMsg + '\n' + body, frames: parseFrames(body) };
  }
  function readCase(el, suite, source, k) {
    var attrs = el.attrs;
    var name = strip(getOr(attrs, 'name', ''));
    if (!name) throw new InputError(source + ': test case ' + k + ' has no name');
    var classname = strip(getOr(attrs, 'classname', ''));
    var ident = testIdentity(name, classname, getOr(attrs, 'file', ''));
    var kids = {};
    el.children.forEach(function (c) { if (!has(kids, c.tag)) kids[c.tag] = c; });
    var count = { flakyFailure: 0, flakyError: 0, rerunFailure: 0, rerunError: 0 };
    el.children.forEach(function (c) { if (has(count, c.tag)) count[c.tag] += 1; });
    var info = null, status;
    if (has(kids, 'failure')) { status = 'failed'; info = failureInfo(kids.failure, 'failure'); }
    else if (has(kids, 'error')) { status = 'error'; info = failureInfo(kids.error, 'error'); }
    else if (has(kids, 'skipped')) status = 'skipped';
    else if (has(kids, 'flakyFailure') || has(kids, 'flakyError')) {
      status = 'passed_on_retry';
      var tag = has(kids, 'flakyFailure') ? 'flakyFailure' : 'flakyError';
      info = failureInfo(kids[tag], tag === 'flakyFailure' ? 'failure' : 'error');
    } else status = 'passed';
    var output = el.children.filter(function (c) { return c.tag === 'system-out' || c.tag === 'system-err'; })
      .map(function (c) { return c.text; }).join('\n');
    var rec = {
      id: ident[0], name: name, classname: classname, file: ident[1], suite: suite, source: source, status: status,
      retry_failures: count.flakyFailure + count.flakyError, reruns: count.rerunFailure + count.rerunError, output: output
    };
    if (info) Object.keys(info).forEach(function (key) { rec[key] = info[key]; });
    return rec;
  }
  function readJunit(source, xml) {
    var rootEl = parseXml(xml, source);
    if (rootEl.tag !== 'testsuites' && rootEl.tag !== 'testsuite') {
      throw new InputError(source + ': the root element is <' + rootEl.tag + '>, not <testsuites> or <testsuite>');
    }
    var stem = source.slice(source.lastIndexOf('/') + 1);
    if (stem.slice(-4) === '.xml') stem = stem.slice(0, -4);
    var tests = [], suites = [];
    function walk(el, suite) {
      el.children.forEach(function (c) {
        if (c.tag === 'testsuite') {
          var nm = strip(getOr(c.attrs, 'name', '')) || suite;
          if (suites.indexOf(nm) === -1) suites.push(nm);
          walk(c, nm);
        } else if (c.tag === 'testcase') {
          tests.push(readCase(c, suite, source, tests.length + 1));
        }
      });
    }
    if (rootEl.tag === 'testsuite') {
      var top = strip(getOr(rootEl.attrs, 'name', '')) || stem;
      suites.push(top);
      walk(rootEl, top);
    } else walk(rootEl, strip(getOr(rootEl.attrs, 'name', '')) || stem);
    return [tests, suites];
  }

  // ---- context ---------------------------------------------------------------------------
  var KEYS = ['run', 'environment', 'logs', 'commits', 'history', 'owners'];
  var RUN_KEYS = ['id', 'pipeline', 'branch', 'commit', 'url'];
  var HISTORY_WORDS = { p: 'P', pass: 'P', passed: 'P', ok: 'P', success: 'P', f: 'F', fail: 'F', failed: 'F',
    failure: 'F', error: 'F', s: 'S', skip: 'S', skipped: 'S' };
  var GOOD_STATUS = ['up', 'ok', 'healthy', 'running', 'available', 'installed', 'present'];
  function emptyContext() {
    return { present: false, run: {}, environment: { runner: null, owner: null, services: {} }, logs: {}, commits: [], history: {}, owners: {} };
  }
  function strMap(value, what) {
    if (!isObj(value)) throw new InputError(what + ' must be an object');
    var out = {};
    Object.keys(value).forEach(function (k) {
      if (!isStr(value[k])) throw new InputError(what + '.' + k + ' must be a string');
      out[k] = value[k];
    });
    return out;
  }
  function optStr(value, what) {
    if (!given(value)) return null;
    if (!isStr(value)) throw new InputError(what + ' must be a string');
    return strip(value) || null;
  }
  function historyOf(value, tid) {
    if (isStr(value)) {
      var out = strip(value).toUpperCase();
      for (var i = 0; i < out.length; i++) if ('PFS'.indexOf(out.charAt(i)) === -1) throw new InputError('history for ' + tid + ' may only use P, F and S');
      return out;
    }
    if (Array.isArray(value)) {
      return value.map(function (v) {
        var w = isStr(v) && has(HISTORY_WORDS, strip(v).toLowerCase()) ? HISTORY_WORDS[strip(v).toLowerCase()] : null;
        if (w === null) throw new InputError('history for ' + tid + ' has an entry that is not pass, fail or skip');
        return w;
      }).join('');
    }
    throw new InputError('history for ' + tid + ' must be a string like PPFP or a list');
  }
  function dropDot(s) { return s.slice(0, 2) === './' ? s.slice(2) : s; }
  function normalizeContext(ctx, warnings) {
    var out = emptyContext();
    if (!given(ctx)) return out;
    if (!isObj(ctx)) throw new InputError('the context bundle must be an object');
    out.present = true;
    Object.keys(ctx).forEach(function (k) { if (KEYS.indexOf(k) === -1) warnings.push('context: ignored unknown key ' + k); });
    var run = ctx.run;
    if (given(run)) {
      if (!isObj(run)) throw new InputError('run must be an object');
      RUN_KEYS.forEach(function (k) { var v = optStr(run[k], 'run.' + k); if (v !== null) out.run[k] = v; });
    }
    var env = ctx.environment;
    if (given(env)) {
      if (!isObj(env)) throw new InputError('environment must be an object');
      out.environment.runner = optStr(env.runner, 'environment.runner');
      out.environment.owner = optStr(env.owner, 'environment.owner');
      if (given(env.services)) {
        var services = strMap(env.services, 'environment.services');
        Object.keys(services).forEach(function (k) {
          if (strip(k)) out.environment.services[strip(k).toLowerCase()] = strip(services[k]).toLowerCase();
        });
      }
    }
    var logs = ctx.logs;
    if (given(logs)) {
      if (!isObj(logs)) throw new InputError('logs must be an object keyed by test id or job:<suite>');
      Object.keys(logs).forEach(function (k) {
        var v = logs[k];
        if (Array.isArray(v) && v.every(isStr)) v = v.join('\n');
        if (!isStr(v)) throw new InputError('logs.' + k + ' must be a string or a list of lines');
        out.logs[k] = v;
      });
    }
    var commits = ctx.commits;
    if (given(commits)) {
      if (!Array.isArray(commits)) throw new InputError('commits must be a list, newest first');
      var seen = {};
      commits.forEach(function (c, idx) {
        var n = idx + 1;
        if (!isObj(c)) throw new InputError('commit ' + n + ' must be an object');
        var sha = optStr(c.sha, 'commit ' + n + ' sha');
        if (!sha) throw new InputError('commit ' + n + ' has no sha');
        if (has(seen, sha)) throw new InputError('commit ' + sha + ' is listed twice');
        seen[sha] = true;
        var files = getOr(c, 'files', []);
        if (!Array.isArray(files) || !files.every(isStr)) throw new InputError('commit ' + sha + ': files must be a list of paths');
        out.commits.push({
          sha: sha,
          message: optStr(c.message, 'commit ' + sha + ' message') || '',
          author: optStr(c.author, 'commit ' + sha + ' author') || 'unknown',
          files: files.filter(function (f) { return strip(f); }).map(function (f) { return dropDot(strip(f)); })
        });
      });
    }
    var hist = ctx.history;
    if (given(hist)) {
      if (!isObj(hist)) throw new InputError('history must be an object keyed by test id');
      Object.keys(hist).forEach(function (k) { out.history[k] = historyOf(hist[k], k); });
    }
    if (given(ctx.owners)) {
      var owners = strMap(ctx.owners, 'owners');
      Object.keys(owners).forEach(function (k) { if (strip(k)) out.owners[dropDot(strip(k))] = strip(owners[k]); });
    }
    return out;
  }
  function parseContextText(text) {
    if (!given(text) || !text.trim()) return null;
    try { return JSON.parse(text); } catch (e) { throw new InputError('context is not valid JSON: ' + e.message); }
  }

  // ---- inputs ----------------------------------------------------------------------------
  function loadInputs(inputs, warnings) {
    if (!isObj(inputs) || !Array.isArray(inputs.junit)) throw new InputError('inputs must hold a list of JUnit reports');
    if (!inputs.junit.length) throw new InputError('give at least one JUnit XML report');
    var tests = [], index = {}, names = [];
    inputs.junit.forEach(function (doc, idx) {
      var n = idx + 1;
      if (!isObj(doc) || !isStr(doc.xml)) throw new InputError('JUnit report ' + n + ' has no XML text');
      var name = isStr(doc.name) && doc.name ? doc.name : 'report-' + n + '.xml';
      names.push(name);
      var found = readJunit(name, doc.xml)[0];
      if (!found.length) warnings.push(name + ': no test cases');
      found.forEach(function (rec) {
        if (has(index, rec.id)) {
          warnings.push('test ' + rec.id + ' appears more than once; kept the last result');
          tests[index[rec.id]] = rec;
        } else { index[rec.id] = tests.length; tests.push(rec); }
      });
    });
    var ctx = normalizeContext(inputs.context, warnings);
    var notes = [], suites = {};
    tests.forEach(function (t) { suites[t.suite] = true; });
    tests.forEach(function (t) {
      t.log = getOr(ctx.logs, t.id, '');
      t.job_log = getOr(ctx.logs, 'job:' + t.suite, '');
      t.history = getOr(ctx.history, t.id, null);
    });
    if (!ctx.present) notes.push('No context bundle: no commit attribution, run history or environment checks.');
    var stray = Object.keys(ctx.history).filter(function (k) { return !has(index, k); });
    if (stray.length) notes.push('history has ' + stray.length + ' entries for tests that are not in the reports');
    var strayLogs = Object.keys(ctx.logs).filter(function (k) {
      return !has(index, k) && !(k.slice(0, 4) === 'job:' && has(suites, k.slice(4)));
    });
    if (strayLogs.length) notes.push('logs has ' + strayLogs.length + ' entries that match no test or suite');
    var run = {};
    Object.keys(ctx.run).forEach(function (k) { run[k] = ctx.run[k]; });
    run.reports = names;
    run.context = ctx.present;
    return { run: run, tests: tests, context: ctx, notes: notes };
  }

  // ---- fingerprint -----------------------------------------------------------------------
  var NO = '[^ \\t\\n\'"),:;]';
  var NORMALIZERS = [
    [/[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:[.,][0-9]+)?)?(?:Z|[+-][0-9]{2}:?[0-9]{2})?/g, '<ts>'],
    [/[0-9]{4}-[0-9]{2}-[0-9]{2}/g, '<date>'],
    [/[0-9]{1,2}:[0-9]{2}:[0-9]{2}(?:[.,][0-9]+)?/g, '<time>'],
    [/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}/g, '<uuid>'],
    [new RegExp('(?:/private)?(?:/tmp|/var/tmp|/var/folders)(?:/' + NO + '*)?', 'g'), '<tmp>'],
    [new RegExp('[A-Za-z]:\\\\' + NO + '*\\\\(?:Temp|tmp)\\\\' + NO + '*', 'g'), '<tmp>'],
    [new RegExp('pytest-of-' + NO + '*', 'g'), '<tmp>'],
    [/0x[0-9a-fA-F]+/g, '<hex>'],
    [/[0-9]{1,3}(?:\.[0-9]{1,3}){3}(?::[0-9]{1,5})?/g, '<ip>'],
    [/(?<=[A-Za-z\]]):[0-9]{2,5}(?![0-9])/g, ':<port>'],
    [/(?<![A-Za-z0-9_])[0-9a-f]{8,}(?![A-Za-z0-9_])/g, '<hex>'],
    [/[0-9]+(?:\.[0-9]+)?/g, '<n>'],
    [/[ \t]+/g, ' ']
  ];
  function normalizeMessage(msg) {
    NORMALIZERS.forEach(function (p) { msg = msg.replace(p[0], function () { return p[1]; }); });
    return trunc(msg.replace(/^ +| +$/g, ''), 160);
  }
  function frameText(f) { return f ? f.path + (f.func ? ':' + f.func : '') : ''; }
  function appFrame(frames) { for (var i = frames.length - 1; i >= 0; i--) if (!frames[i].lib) return frames[i]; return null; }
  function fingerprintKey(rec) {
    var where = rec.frames.length ? frameText(rec.frames[rec.frames.length - 1]) : '';
    return rec.short_type + '|' + normalizeMessage(rec.message) + '|' + where;
  }
  function clusterFailures(tests) {
    var keys = [], groups = {};
    tests.forEach(function (rec) {
      if (FAILING.indexOf(rec.status) === -1) return;
      var key = fingerprintKey(rec);
      if (!has(groups, key)) { groups[key] = []; keys.push(key); }
      groups[key].push(rec);
    });
    return keys.map(function (key, idx) {
      var recs = groups[key], first = recs[0], app = appFrame(first.frames), libPath = '';
      for (var i = first.frames.length - 1; i >= 0; i--) if (first.frames[i].lib) { libPath = first.frames[i].path; break; }
      var stack = [];
      recs.forEach(function (r) { r.frames.forEach(function (f) { if (!f.lib) stack.push(f.path); }); });
      return {
        id: 'C' + pad2(idx + 1), fingerprint: fnv1a(key), type: first.short_type, full_type: first.type,
        message: normalizeMessage(first.message), example: trunc(first.message, 200),
        where: first.frames.length ? frameText(first.frames[first.frames.length - 1]) : '',
        app_frame: frameText(app), app_path: app ? app.path : '', app_func: app ? app.func : '',
        tests: recs.map(function (r) { return r.id; }),
        test_files: uniq(recs.filter(function (r) { return r.file; }).map(function (r) { return r.file; })),
        stack_files: uniq(stack), lib_frame: libPath
      };
    });
  }

  // ---- classify --------------------------------------------------------------------------
  function table(rows) { return rows.map(function (r) { return [r[0], new RegExp(r[1])]; }); }
  var TABLES = {
    env: table([
      ['connection refused', 'connection refused|econnrefused|error 111'],
      ['DNS failure', 'name or service not known|temporary failure in name resolution|getaddrinfo|could not resolve host|nodename nor servname'],
      ['out of memory', 'out of memory|outofmemory|memoryerror|cannot allocate memory|oomkilled|killed by signal 9'],
      ['disk full', 'no space left on device|disk full|enospc'],
      ['missing browser', "executable doesn't exist|browser (?:is )?not (?:installed|found)|chromedriver|geckodriver|failed to launch (?:the )?browser"],
      ['unavailable service', 'service unavailable|503 service|connection reset by peer|server closed the connection unexpectedly'],
      ['job timeout', 'exceeded the maximum execution time|job (?:was )?cancelled after|job timed out']
    ]),
    data: table([
      ['unique constraint', 'duplicate key|unique constraint|uniqueviolation|integrityerror'],
      ['missing fixture', "fixture '[^']+' not found"],
      ['missing test record', 'doesnotexist|matching query does not exist|no such (?:row|record)|record not found|no row was found'],
      ['seed data', 'seed data|seeded']
    ]),
    timing: table([
      ['timeout', 'timed out|timeouterror|timeout expired|deadline exceeded'],
      ['async', 'asyncio|event loop|wait_for'],
      ['race', 'race condition|flaky|intermittent|sleep\\(']
    ])
  };
  var CLASSES = ['regression', 'flaky', 'environment', 'test_data', 'unknown'];
  function scan(text, name) { return TABLES[name].filter(function (r) { return r[1].test(text); }).map(function (r) { return r[0]; }); }
  function historyKind(h, min) {
    if (h === null || h === undefined) return 'none';
    var runs = h.split('S').join('');
    var k = runs.indexOf('F');
    if (k !== -1 && runs.slice(k).indexOf('P') !== -1) return 'intermittent';
    if (k !== -1) return 'broken';
    return runs.length >= min ? 'green' : 'short';
  }
  function countChar(s, ch) { return s.split(ch).length - 1; }
  function overlap(commit, cluster) {
    var tests = cluster.test_files;
    var stack = cluster.stack_files.filter(function (p) { return tests.indexOf(p) === -1; });
    var dirs = tests.concat(stack).map(dirname).filter(function (d) { return d; });
    var score = 0, direct = 0, reasons = [];
    commit.files.forEach(function (f) {
      if (stack.indexOf(f) !== -1) { score += 3; direct += 1; reasons.push(f + ' is in the failing stack (+3)'); }
      else if (tests.indexOf(f) !== -1) { score += 2; direct += 1; reasons.push(f + ' is a failing test file (+2)'); }
      else if (dirs.indexOf(dirname(f)) !== -1) { score += 1; reasons.push(f + ' is next to a failing file (+1)'); }
    });
    return [score, direct, reasons];
  }
  function classifyCluster(cluster, byId, ctx, opts) {
    var recs = cluster.tests.map(function (t) { return byId[t]; });
    var failText = recs.map(function (r) { return r.type + '\n' + r.detail; }).join('\n').toLowerCase();
    var logText = recs.map(function (r) { return r.log + '\n' + r.output; }).join('\n').toLowerCase();
    var jobText = recs.map(function (r) { return r.job_log; }).join('\n').toLowerCase();
    var n = recs.length;
    var spread = plural(n, 'test') + ' in ' + plural(cluster.test_files.length, 'file') + ' share fingerprint ' + cluster.fingerprint;
    var ev = [], signal = null, services = [], cls, conf;
    var envMsg = scan(failText, 'env'), envLog = scan(logText, 'env');
    if (!envMsg.length && !envLog.length && scan(jobText, 'env').indexOf('job timeout') !== -1) envLog = ['job timeout'];
    var data = scan(failText, 'data');
    if (!data.length) data = scan(logText, 'data');
    var timing = scan(failText, 'timing');
    var kinds = recs.map(function (r) { return historyKind(r.history, opts.history_min); });
    if (envMsg.length || envLog.length) {
      cls = 'environment';
      signal = (envMsg.length ? envMsg : envLog)[0];
      ev.push('matches the ' + signal + ' signature' + (envMsg.length ? '' : ' in the CI log'));
      Object.keys(ctx.environment.services).forEach(function (name) {
        var status = ctx.environment.services[name];
        if (GOOD_STATUS.indexOf(status) === -1 && (failText.indexOf(name) !== -1 || logText.indexOf(name) !== -1)) services.push(name + ': ' + status);
      });
      if (services.length) ev.push('environment reports ' + services.join(', '));
      conf = services.length ? 0.9 : 0.75;
      ev.push(spread);
    } else if (data.length) {
      cls = 'test_data'; signal = data[0]; conf = 0.85;
      ev.push('matches the ' + signal + ' signature');
      ev.push(spread);
    } else {
      var retried = recs.filter(function (r) { return r.status === 'passed_on_retry'; });
      var inter = recs.filter(function (r, i) { return kinds[i] === 'intermittent'; });
      var touching = ctx.commits.filter(function (c) { return overlap(c, cluster)[1]; });
      if (retried.length || inter.length) {
        cls = 'flaky';
        conf = retried.length && inter.length ? 0.9 : (inter.length ? 0.8 : 0.75);
        inter.forEach(function (r) {
          var runs = r.history.split('S').join('');
          ev.push(r.id + ': intermittent history ' + r.history + ' (' + countChar(runs, 'F') + ' of ' + runs.length + ' earlier runs failed)');
        });
        retried.forEach(function (r) { ev.push(r.id + ': passed on retry after ' + plural(r.retry_failures, 'failed attempt')); });
      } else if (touching.length) {
        cls = 'regression';
        if (kinds.every(function (k) { return k === 'green'; })) {
          conf = 0.9;
          var shortest = Math.min.apply(null, recs.map(function (r) { return r.history.split('S').join('').length; }));
          ev.push('newly failing: every test passed its last ' + shortest + ' runs');
        } else if (kinds.indexOf('broken') !== -1) {
          conf = 0.7; ev.push('some tests were already failing before this run');
        } else {
          conf = 0.65; ev.push('little or no run history for these tests');
        }
        touching.forEach(function (c) { ev.push('commit ' + c.sha + ' by ' + c.author + ' touched the failing stack or test files'); });
        if (timing.length) ev.push('also matches the ' + timing[0] + ' signature, but the history was green until a commit touched it');
      } else if (timing.length) {
        cls = 'flaky'; signal = timing[0]; conf = 0.5;
        ev.push('matches the ' + signal + ' signature, a common flaky pattern; no history to confirm it');
      } else {
        cls = 'unknown'; conf = 0.3;
        ev.push('no environment, test-data or timing signature, no flaky history, and no recent commit touches the stack');
        if (kinds.every(function (k) { return k === 'green'; })) ev.push('newly failing: the history was green');
      }
    }
    recs.forEach(function (r) { if (r.reruns) ev.push(r.id + ' failed again on ' + plural(r.reruns, 'rerun')); });
    var out = {};
    Object.keys(cluster).forEach(function (k) { out[k] = cluster[k]; });
    out.classification = cls; out.confidence = conf; out.evidence = ev; out.signal = signal; out.services = services;
    out.history = kinds; out.candidates = []; out.suspect = null;
    return out;
  }
  function classifyAll(clusters, tests, ctx, opts) {
    var byId = {};
    tests.forEach(function (t) { byId[t.id] = t; });
    return clusters.map(function (c) { return classifyCluster(c, byId, ctx, opts); });
  }
  function attributeCluster(cluster, ctx) {
    if (cluster.classification !== 'regression' && cluster.classification !== 'test_data') return cluster;
    var scored = [];
    ctx.commits.forEach(function (c, i) {
      var o = overlap(c, cluster);
      if (o[0]) scored.push({ score: o[0], i: i, direct: o[1], reasons: o[2], c: c });
    });
    scored.sort(function (a, b) { return (b.score - a.score) || (a.i - b.i); });
    var candidates = scored.map(function (s) {
      return { sha: s.c.sha, author: s.c.author, message: s.c.message, score: s.score, reasons: s.reasons };
    });
    var suspect = null;
    for (var j = 0; j < scored.length; j++) {
      var s = scored[j];
      if (!s.direct) continue;
      var hits = s.c.files.filter(function (f) { return cluster.stack_files.indexOf(f) !== -1 || cluster.test_files.indexOf(f) !== -1; });
      var team = ownerFor(hits[0], ctx.owners);
      if (team === null && cluster.app_path) team = ownerFor(cluster.app_path, ctx.owners);
      suspect = { sha: s.c.sha, author: s.c.author, message: s.c.message, score: s.score, files: hits, team: team };
      break;
    }
    var out = {};
    Object.keys(cluster).forEach(function (k) { out[k] = cluster[k]; });
    out.candidates = candidates; out.suspect = suspect;
    return out;
  }

  // ---- drafts ----------------------------------------------------------------------------
  var KIND = { regression: 'bug', test_data: 'bug', environment: 'infra_ticket', flaky: 'quarantine', unknown: 'investigate' };
  var KIND_LABEL = { bug: 'Bug report', infra_ticket: 'Infra ticket', quarantine: 'Quarantine', investigate: 'Investigation' };
  var SEVERITIES = ['low', 'medium', 'high', 'critical'];
  var WORDS = { approve: 'approve', approved: 'approve', yes: 'approve', y: 'approve', ok: 'approve',
    reject: 'reject', rejected: 'reject', no: 'reject', n: 'reject', edit: 'edit', edited: 'edit', modify: 'edit' };
  var EDITABLE = ['severity', 'owner', 'title'];
  function spotOf(cluster, firstTest) {
    if (cluster.app_func) return cluster.app_func;
    if (cluster.app_path) return basename(cluster.app_path);
    return firstTest;
  }
  function reproTest(tid, file) { return tid.indexOf('::') !== -1 && file.slice(-3) === '.py' ? 'pytest "' + tid + '"' : 'rerun ' + tid; }
  function filesText(files) { return files.length <= 3 ? files.join(', ') : files.slice(0, 3).join(', ') + ' and ' + (files.length - 3) + ' more'; }
  function ruleDraft(n, cluster, byId, ctx) {
    var cls = cluster.classification, kind = KIND[cls], tests = cluster.tests;
    var recs = tests.map(function (t) { return byId[t]; });
    var count = tests.length, first = recs[0], ctype = cluster.type;
    var example = rstripDots(trunc(cluster.example, 120));
    var verb = count === 1 ? 'fails' : 'fail';
    var owners = ctx.owners, env = ctx.environment, sus = cluster.suspect;
    var spot = spotOf(cluster, first.name);
    var testOwner = first.file ? ownerFor(first.file, owners) : null;
    var appOwner = cluster.app_path ? ownerFor(cluster.app_path, owners) : null;
    var repro = recs.slice(0, 3).map(function (r) { return reproTest(r.id, r.file); });
    var title, summary, suggestion, owner, severity;
    if (cls === 'regression') {
      title = ctype + ' in ' + spot + (sus ? ' after ' + sus.sha : '');
      summary = plural(count, 'test') + ' started failing with ' + ctype + ': ' + example + '.';
      if (cluster.app_frame) summary += ' The stack ends in ' + cluster.app_frame + '.';
      if (sus) {
        summary += ' Commit ' + sus.sha + ' by ' + sus.author + ' ("' + sus.message + '") changed ' + filesText(sus.files) +
          ', which ' + (sus.files.length === 1 ? 'is' : 'are') + ' in the failing stack or test files.';
        suggestion = 'Fix or revert ' + sus.sha + ', then rerun the affected tests.';
        repro.push('git checkout ' + sus.sha + '~1 and rerun: the tests should pass before ' + sus.sha);
      } else suggestion = 'Find the change that broke ' + spot + '.';
      owner = (sus && sus.team) || appOwner || testOwner || 'unowned';
      severity = count >= 3 ? 'high' : 'medium';
    } else if (cls === 'test_data') {
      title = 'Test data collision: ' + cluster.signal + ' in ' + spot;
      summary = plural(count, 'test') + ' ' + verb + ' with ' + ctype + ': ' + example + '. The ' + cluster.signal +
        ' points at shared or colliding test data, not product code.';
      if (sus) summary += ' Commit ' + sus.sha + ' by ' + sus.author + ' ("' + sus.message + '") changed ' + filesText(sus.files) + '.';
      suggestion = 'Give each test its own data (unique values per test, or a rollback per test), then rerun them together.';
      repro.push('run these tests in one session to reproduce the collision; alone each one may pass');
      owner = (sus && sus.team) || testOwner || appOwner || 'unowned';
      severity = 'medium';
    } else if (cls === 'environment') {
      var subject = null;
      if (cluster.services.length) subject = cluster.services[0].split(':')[0];
      else if (cluster.lib_frame) { var lp = cluster.lib_frame.split('/'); subject = lp.length > 1 ? lp[1] : lp[0]; }
      title = 'CI environment: ' + cluster.signal + (subject ? ' (' + subject + ')' : '');
      var runner = env.runner;
      summary = plural(count, 'test') + ' in ' + plural(cluster.test_files.length, 'file') + ' ' + verb + ' with ' + ctype + ': ' +
        example + '. This is a ' + cluster.signal + ' on the CI runner' + (runner ? ' ' + runner : '') + ', not a product bug.';
      if (cluster.services.length) summary += ' The environment reports ' + cluster.services.join(', ') + '.';
      suggestion = 'Restore ' + (subject || 'the environment') + ' on the runner and rerun the job; no code change is needed.';
      repro.push('check ' + (subject || 'the environment') + ' on ' + (runner || 'the runner') + ' before rerunning');
      owner = env.owner || 'ci-infra';
      severity = count >= 5 ? 'high' : 'medium';
    } else if (cls === 'flaky') {
      title = count === 1 ? 'Quarantine flaky test ' + first.name : 'Quarantine ' + count + ' flaky tests (' + first.name + ' and ' + (count - 1) + ' more)';
      var why;
      if (cluster.history.indexOf('intermittent') !== -1) why = 'failed intermittently in earlier runs';
      else if (recs.some(function (r) { return r.status === 'passed_on_retry'; })) why = 'passed on retry';
      else why = 'failed with a timing signature';
      summary = plural(count, 'test') + ' ' + why + ' (' + ctype + ': ' + example + '). Quarantine keeps the pipeline ' +
        'green while the owner fixes it; do not delete the test.';
      owner = testOwner || appOwner || 'unowned';
      suggestion = 'Mark it flaky or move it to the quarantine job, and open a fix ticket for ' + owner + '.';
      repro.push('rerun it 20 times in a loop to measure the flake rate');
      severity = 'low';
    } else {
      title = 'Investigate ' + ctype + ' in ' + spot;
      summary = plural(count, 'test') + ' ' + verb + ' with ' + ctype + ': ' + example + '. No rule matched, so this needs a person to look at it.';
      suggestion = 'Read the failure and assign an owner.';
      owner = appOwner || testOwner || 'unowned';
      severity = 'low';
    }
    var knownFlaky = kind === 'quarantine' && cluster.history.every(function (k) { return k === 'intermittent'; });
    var reason;
    if (knownFlaky) reason = null;
    else if (kind === 'quarantine') reason = 'quarantining a test that was stable before this run';
    else reason = KIND_LABEL[kind] + ' drafts are reviewed before they are marked ready to file';
    return {
      id: 'D' + pad2(n), cluster: cluster.id, kind: kind, classification: cls, title: title, summary: summary,
      severity: severity, owner: owner, tests: tests.slice(), evidence: cluster.evidence.slice(),
      suspect: sus ? { sha: sus.sha, author: sus.author, message: sus.message } : null,
      suggestion: suggestion, repro: repro, needs_review: !knownFlaky, review_reason: reason,
      status: knownFlaky ? 'auto' : 'pending', decision: null, decided_by: knownFlaky ? 'policy' : null,
      note: '', changes: {}, writer: 'rules'
    };
  }
  function normalizeDecisions(raw) {
    if (!given(raw)) return {};
    if (isObj(raw) && has(raw, 'decisions')) {
      raw = raw.decisions;
      if (!given(raw)) return {};
    }
    if (isObj(raw)) { var copy = {}; Object.keys(raw).forEach(function (k) { copy[k] = raw[k]; }); return copy; }
    if (Array.isArray(raw)) {
      var out = {};
      raw.forEach(function (item) {
        if (!isObj(item)) throw new InputError('each decision in a list must be an object with a draft id');
        var did = has(item, 'draft') ? item.draft : item.id;
        if (!isStr(did) || !did) throw new InputError('each decision in a list needs a draft id');
        var rest = {};
        Object.keys(item).forEach(function (k) { if (k !== 'draft' && k !== 'id') rest[k] = item[k]; });
        out[did] = rest;
      });
      return out;
    }
    throw new InputError('decisions must be an object or a list');
  }
  function applyDecisions(drafts, decisions, by, warnings) {
    var out = [], log = [];
    drafts.forEach(function (d) {
      if (!has(decisions, d.id)) { out.push(d); return; }
      var raw = decisions[d.id];
      var extra = isObj(raw) ? raw : {};
      var word = isStr(raw) ? raw : (has(extra, 'decision') ? extra.decision : null);
      var decision = isStr(word) && has(WORDS, strip(word).toLowerCase()) ? WORDS[strip(word).toLowerCase()] : null;
      if (decision === null && !given(word) && EDITABLE.some(function (f) { return given(extra[f]); })) decision = 'edit';
      if (decision === null) {
        warnings.push(by + ': unknown decision for ' + d.id + '; use approve, reject or edit');
        out.push(d); return;
      }
      var changes = {}, bad = false;
      if (decision === 'edit') {
        EDITABLE.forEach(function (field) {
          var v = extra[field];
          if (!given(v)) return;
          if (!isStr(v) || !strip(v)) { warnings.push(by + ': ' + field + ' for ' + d.id + ' must be a non-empty string'); bad = true; return; }
          v = strip(v);
          if (field === 'severity') {
            v = v.toLowerCase();
            if (SEVERITIES.indexOf(v) === -1) { warnings.push(by + ': severity for ' + d.id + ' must be low, medium, high or critical'); bad = true; return; }
          }
          if (v !== d[field]) changes[field] = [d[field], v];
        });
        if (bad) { out.push(d); return; }
        if (!Object.keys(changes).length) {
          warnings.push(by + ': edit for ' + d.id + ' changes nothing; treated as approve');
          decision = 'approve';
        }
      }
      var note = extra.note;
      note = isStr(note) ? strip(note) : '';
      var status = { approve: 'approved', edit: 'edited', reject: 'rejected' }[decision];
      var nd = {};
      Object.keys(d).forEach(function (k) { nd[k] = d[k]; });
      nd.status = status; nd.decision = decision; nd.decided_by = by; nd.note = note;
      nd.changes = Object.assign({}, d.changes, changes);
      Object.keys(changes).forEach(function (f) { nd[f] = changes[f][1]; });
      out.push(nd);
      log.push({ draft: d.id, decision: decision, by: by, note: note, changes: changes });
    });
    var known = drafts.map(function (d) { return d.id; });
    Object.keys(decisions).filter(function (k) { return known.indexOf(k) === -1; }).sort().forEach(function (k) {
      warnings.push(by + ': no draft ' + k + '; ignored');
    });
    return [out, log];
  }
  var FINAL = { pending: 'draft', auto: 'ready_to_file', approved: 'ready_to_file', edited: 'ready_to_file', rejected: 'rejected' };
  function finalizeDrafts(drafts) {
    return drafts.map(function (d) { var nd = {}; Object.keys(d).forEach(function (k) { nd[k] = d[k]; }); nd.status = FINAL[d.status]; return nd; });
  }

  // ---- graph -----------------------------------------------------------------------------
  var NODES = ['load_inputs', 'fingerprint', 'classify', 'attribute', 'draft_reports', 'human_review', 'finalize', 'report'];
  var DEFAULT_OPTIONS = { fail_on: 'any', history_min: 3, review: 'none', writer: 'rules' };
  function optionsWithDefaults(options) {
    var out = {};
    Object.keys(DEFAULT_OPTIONS).forEach(function (k) { out[k] = DEFAULT_OPTIONS[k]; });
    Object.keys(options || {}).forEach(function (k) { if (given(options[k])) out[k] = options[k]; });
    if (['any', 'regression', 'never'].indexOf(out.fail_on) === -1) throw new InputError('fail_on must be any, regression or never');
    if (!isWhole(out.history_min) || out.history_min < 1) throw new InputError('history_min must be a whole number of at least 1');
    if (['none', 'interrupt'].indexOf(out.review) === -1) throw new InputError('review must be none or interrupt');
    return out;
  }
  function reviewPayload(state, waiting) {
    return {
      question: 'Approve, reject or edit each draft before it is marked ready to file',
      run: state.run,
      pending: waiting.map(function (d) {
        return { draft: d.id, kind: d.kind, cluster: d.cluster, classification: d.classification, title: d.title,
          severity: d.severity, owner: d.owner, tests: d.tests.length, reason: d.review_reason };
      })
    };
  }
  function start(inputs, options, decisions) {
    var opts = optionsWithDefaults(Object.assign({}, options || {}, { review: options && options.review ? options.review : 'interrupt' }));
    var state = { inputs: inputs, options: opts, decisions: normalizeDecisions(decisions), trace: [], paused: false, waiting: [], payload: null };
    var warnings = [];
    var data = loadInputs(inputs, warnings);
    state.run = data.run; state.tests = data.tests; state.context = data.context; state.notes = data.notes; state.warnings = warnings;
    state.trace.push('load_inputs');
    state.clusters = clusterFailures(state.tests);
    state.trace.push('fingerprint');
    if (!state.clusters.length) return finishReport(state);
    state.clusters = classifyAll(state.clusters, state.tests, state.context, opts);
    state.trace.push('classify');
    var wanted = state.clusters.some(function (c) { return c.classification === 'regression' || c.classification === 'test_data'; });
    if (wanted && state.context.commits.length) {
      state.clusters = state.clusters.map(function (c) { return attributeCluster(c, state.context); });
      state.trace.push('attribute');
    }
    var byId = {};
    state.tests.forEach(function (t) { byId[t.id] = t; });
    state.drafts = state.clusters.map(function (c, i) { return ruleDraft(i + 1, c, byId, state.context); });
    state.trace.push('draft_reports');
    state.review = [];
    if (Object.keys(state.decisions).length || state.drafts.some(function (d) { return d.status === 'pending'; })) {
      state.warnings = state.warnings.slice();
      var res = applyDecisions(state.drafts, state.decisions, 'decisions file', state.warnings);
      state.drafts = res[0]; state.review = res[1];
      var waiting = state.drafts.filter(function (d) { return d.status === 'pending'; });
      state.reviewed = true;
      if (waiting.length && opts.review === 'interrupt') {
        state.paused = true;
        state.waiting = waiting.map(function (d) { return d.id; });
        state.payload = reviewPayload(state, waiting);
        return state;
      }
      state.trace.push('human_review');
    }
    return finishPlan(state);
  }
  function finishPlan(state) {
    state.drafts = finalizeDrafts(state.drafts);
    state.trace.push('finalize');
    return finishReport(state);
  }
  function finishReport(state) {
    state.report = buildReport(state);
    state.trace.push('report');
    state.paused = false;
    return state;
  }
  function finish(state, reviewer) {
    if (!state.paused) return state.report;
    var answer = normalizeDecisions({ decisions: truthy(reviewer) ? reviewer : {} });
    var res = applyDecisions(state.drafts, answer, 'reviewer', state.warnings);
    state.drafts = res[0]; state.review = state.review.concat(res[1]);
    state.trace.push('human_review');
    state.paused = false;
    finishPlan(state);
    return state.report;
  }
  function buildReport(state) {
    var opts = state.options, tests = state.tests, clusters = state.clusters || [], drafts = state.drafts || [];
    var count = { passed: 0, failed: 0, error: 0, skipped: 0, passed_on_retry: 0 };
    tests.forEach(function (t) { count[t.status] += 1; });
    var byClass = {};
    CLASSES.forEach(function (k) { byClass[k] = 0; });
    clusters.forEach(function (c) { byClass[c.classification] += 1; });
    var inCluster = {};
    clusters.forEach(function (c) { c.tests.forEach(function (t) { inCluster[t] = c.id; }); });
    var failing = count.failed + count.error;
    var pending = drafts.filter(function (d) { return d.status === 'draft'; }).length;
    var status = !clusters.length ? 'green' : (pending ? 'awaiting_review' : 'triaged');
    var fail;
    if (opts.fail_on === 'any') fail = failing > 0;
    else if (opts.fail_on === 'regression') fail = byClass.regression > 0;
    else fail = false;
    var summary = {
      tests: tests.length, passed: count.passed, failed: count.failed, errors: count.error, skipped: count.skipped,
      passed_on_retry: count.passed_on_retry, failing: failing, analyzed: Object.keys(inCluster).length,
      clusters: clusters.length, by_class: byClass, drafts: drafts.length,
      needs_review: drafts.filter(function (d) { return d.needs_review; }).length, pending: pending,
      ready: drafts.filter(function (d) { return d.status === 'ready_to_file'; }).length,
      rejected: drafts.filter(function (d) { return d.status === 'rejected'; }).length, status: status, fail: fail
    };
    var failures = tests.filter(function (t) { return has(inCluster, t.id); }).map(function (t) {
      return { id: t.id, status: t.status, hard: HARD.indexOf(t.status) !== -1, cluster: inCluster[t.id], type: t.type, message: t.message };
    });
    return {
      tool: 'failsleuth', version: VERSION, run: state.run, summary: summary,
      options: { fail_on: opts.fail_on, history_min: opts.history_min, writer: opts.writer },
      clusters: clusters, drafts: drafts, review: state.review || [], failures: failures,
      notes: state.notes || [], warnings: state.warnings || []
    };
  }

  // ---- render ----------------------------------------------------------------------------
  var DECIDED = { approve: 'approved', edit: 'edited', reject: 'rejected' };
  var STATUS = { ready_to_file: 'ready to file', draft: 'draft, waiting for review', rejected: 'rejected' };
  function classesText(byClass) {
    var parts = CLASSES.filter(function (k) { return byClass[k]; }).map(function (k) { return byClass[k] + ' ' + k; });
    return parts.length ? ' (' + parts.join(', ') + ')' : '';
  }
  function listText(items, n) {
    n = n || 4;
    return items.length <= n ? items.join(', ') : items.slice(0, n).join(', ') + ' and ' + (items.length - n) + ' more';
  }
  function statusLine(report) {
    var s = report.summary;
    if (s.status === 'green') return 'GREEN: no failures in ' + plural(s.tests, 'test');
    return (s.fail ? 'FAIL' : 'OK') + ': ' + plural(s.failing, 'failing test') + ' in ' + plural(s.clusters, 'cluster') + '; ' +
      plural(s.drafts, 'draft') + ', ' + s.ready + ' ready to file, ' + s.rejected + ' rejected (' + s.pending + ' waiting for review)';
  }
  function runLine(run) {
    var parts = [run.pipeline || 'CI run'];
    if (run.branch) parts.push('branch ' + run.branch);
    if (run.commit) parts.push('commit ' + run.commit);
    return (run.id ? 'Run ' + run.id + ': ' : 'Run: ') + parts.join(', ');
  }
  function testsLine(s) {
    return 'Tests: ' + s.tests + ' total, ' + s.passed + ' passed, ' + s.failed + ' failed, ' + s.errors + ' errors, ' +
      s.skipped + ' skipped, ' + s.passed_on_retry + ' passed on retry';
  }
  function draftStatus(d) {
    var text = STATUS[d.status];
    if (d.decided_by === 'policy') return text + ' (known flaky; no review needed)';
    if (d.decision === 'reject') return text + ' by ' + d.decided_by;
    if (d.decision) return text + ' (' + DECIDED[d.decision] + ' by ' + d.decided_by + ')';
    return text;
  }
  function changesText(d) { return Object.keys(d.changes).map(function (k) { return k + ' ' + d.changes[k][0] + ' -> ' + d.changes[k][1]; }).join('; '); }
  function suspectText(c) {
    var s = c.suspect;
    return s.sha + ' by ' + s.author + ' "' + s.message + '" (score ' + s.score + (s.team ? ', ' + s.team : '') + ')';
  }
  function others(c) { var sha = c.suspect ? c.suspect.sha : null; return c.candidates.filter(function (x) { return x.sha !== sha; }); }
  function renderText(report) {
    var s = report.summary, run = report.run;
    var lines = ['failsleuth ' + report.version, runLine(run),
      'Reports: ' + run.reports.join(', ') + '; context bundle: ' + (run.context ? 'yes' : 'no'), testsLine(s)];
    if (s.clusters) {
      lines.push('Clusters: ' + s.clusters + classesText(s.by_class) + ' covering ' + plural(s.analyzed, 'test'));
      lines.push('', 'Clusters');
      report.clusters.forEach(function (c) {
        lines.push('  ' + c.id + ' ' + c.classification + ' ' + fmt2(c.confidence) + ', ' + plural(c.tests.length, 'test') + ': ' + c.type + (c.where ? ' at ' + c.where : ''));
        lines.push('      ' + c.message);
        lines.push('      fingerprint ' + c.fingerprint);
        if (c.suspect) lines.push('      suspect: ' + suspectText(c));
        var rest = others(c);
        if (rest.length) lines.push('      other candidates: ' + rest.map(function (x) { return x.sha + ' by ' + x.author + ' (score ' + x.score + ')'; }).join(', '));
        c.evidence.forEach(function (e) { lines.push('      - ' + e); });
        lines.push('      tests: ' + listText(c.tests));
      });
    }
    if (report.drafts.length) {
      lines.push('', 'Drafts (nothing is filed; these are drafts for a person to file)');
      report.drafts.forEach(function (d) {
        lines.push('  ' + d.id + ' ' + d.kind + ' [' + d.severity + '] owner ' + d.owner + ': ' + draftStatus(d));
        lines.push('      ' + d.title);
        lines.push('      ' + d.summary);
        lines.push('      next: ' + d.suggestion);
        lines.push('      repro: ' + d.repro.join('; '));
        if (Object.keys(d.changes).length) lines.push('      changes: ' + changesText(d));
        if (d.note) lines.push('      note: ' + d.note);
        if (d.status === 'draft' && d.review_reason) lines.push('      waiting: ' + d.review_reason);
      });
    }
    if (report.notes.length) { lines.push('', 'Notes'); report.notes.forEach(function (x) { lines.push('  - ' + x); }); }
    if (report.warnings.length) { lines.push('', 'Warnings'); report.warnings.forEach(function (x) { lines.push('  - ' + x); }); }
    lines.push('', statusLine(report));
    return lines.join('\n') + '\n';
  }
  var BT = String.fromCharCode(96);
  function code(s) { return BT + s.split(BT).join("'") + BT; }
  function cell(s) { return s.split('|').join('\\|'); }
  function renderMarkdown(report) {
    var s = report.summary, run = report.run;
    var lines = ['## failsleuth: ' + statusLine(report), '',
      runLine(run) + '. Reports: ' + run.reports.map(code).join(', ') + '. ' + testsLine(s) + '.'];
    if (s.clusters) {
      lines.push('', '### Clusters' + classesText(s.by_class), '',
        '| Cluster | Class | Confidence | Tests | Signature | Suspect |', '| --- | --- | --- | --- | --- | --- |');
      report.clusters.forEach(function (c) {
        var sig = code(c.type) + (c.where ? ' at ' + code(c.where) : '');
        var sus = c.suspect ? code(c.suspect.sha) + ' ' + c.suspect.author : '';
        lines.push('| ' + c.id + ' | ' + c.classification + ' | ' + fmt2(c.confidence) + ' | ' + c.tests.length + ' | ' + cell(sig) + ' | ' + cell(sus) + ' |');
      });
      report.clusters.forEach(function (c) {
        lines.push('', '#### ' + c.id + ' ' + c.classification + ': ' + code(c.message), '');
        if (c.suspect) lines.push('- **Suspect commit:** ' + suspectText(c));
        var rest = others(c);
        if (rest.length) lines.push('- **Other candidates:** ' + rest.map(function (x) { return code(x.sha) + ' (score ' + x.score + ')'; }).join(', '));
        lines.push('- **Evidence:** ' + c.evidence.join('; '));
        lines.push('- **Tests:** ' + c.tests.map(code).join(', '));
      });
    }
    if (report.drafts.length) {
      lines.push('', '### Drafts', '', 'Nothing is filed; these are drafts for a person to file.');
      report.drafts.forEach(function (d) {
        lines.push('', '#### ' + d.id + ' ' + d.kind + ' (' + d.severity + ', ' + d.owner + '): ' + d.title, '',
          '*Status: ' + draftStatus(d) + '*', '', d.summary, '',
          '- **Next step:** ' + d.suggestion, '- **Repro:** ' + d.repro.map(code).join('; '));
        if (Object.keys(d.changes).length) lines.push('- **Changes:** ' + changesText(d));
        if (d.note) lines.push('- **Note:** ' + d.note);
      });
    }
    if (report.notes.length) { lines.push('', '### Notes', ''); report.notes.forEach(function (x) { lines.push('- ' + x); }); }
    if (report.warnings.length) { lines.push('', '### Warnings', ''); report.warnings.forEach(function (x) { lines.push('- ' + x); }); }
    return lines.join('\n') + '\n';
  }
  function renderGithub(report) {
    var s = report.summary;
    var lines = ['### failsleuth: ' + statusLine(report), '', testsLine(s) + '.'];
    if (s.clusters) {
      lines.push('', '| Cluster | Class | Tests | Suspect | Draft |', '| --- | --- | --- | --- | --- |');
      var drafts = {};
      report.drafts.forEach(function (d) { drafts[d.cluster] = d; });
      report.clusters.forEach(function (c) {
        var d = has(drafts, c.id) ? drafts[c.id] : null;
        var sus = c.suspect ? code(c.suspect.sha) : '';
        var dr = d ? d.id + ' ' + d.kind + ', ' + STATUS[d.status] : '';
        lines.push('| ' + c.id + ' | ' + c.classification + ' ' + fmt2(c.confidence) + ' | ' + c.tests.length + ' | ' + sus + ' | ' + cell(dr) + ' |');
      });
      report.drafts.forEach(function (d) {
        lines.push('', '<details><summary>' + d.id + ' ' + d.kind + ' (' + d.severity + '): ' + cell(d.title) + '</summary>', '',
          d.summary, '', '- Owner: ' + d.owner, '- Next step: ' + d.suggestion, '- Tests: ' + d.tests.map(code).join(', '), '', '</details>');
      });
    }
    return lines.join('\n') + '\n';
  }
  function renderJson(report) { return JSON.stringify(report, null, 2) + '\n'; }

  var api = {
    VERSION: VERSION, InputError: InputError, NODES: NODES, CLASSES: CLASSES, DEFAULT_OPTIONS: DEFAULT_OPTIONS,
    parseXml: parseXml, readJunit: readJunit, normalizeContext: normalizeContext, parseContextText: parseContextText,
    loadInputs: loadInputs, normalizeMessage: normalizeMessage, normPath: normPath, parseFrames: parseFrames,
    testIdentity: testIdentity, clusterFailures: clusterFailures, historyKind: historyKind, fnv1a: fnv1a, trunc: trunc,
    normalizeDecisions: normalizeDecisions, optionsWithDefaults: optionsWithDefaults, start: start, finish: finish,
    renderText: renderText, renderMarkdown: renderMarkdown, renderGithub: renderGithub, renderJson: renderJson,
    statusLine: statusLine, fmt2: fmt2
  };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.FailSleuth = api;
})(this);
