// Runs docs/failsleuth.js under node and prints the results as JSON
// (used by tests/test_demo.py to check the browser demo against the Python package).
const fs = require('fs');
const path = require('path');
const DOCS = path.join(__dirname, '..', 'docs');
const P = require(path.join(DOCS, 'failsleuth.js'));
const DATA = require(path.join(DOCS, 'data.js'));

function err(e) { return e instanceof P.InputError ? { error: e.message } : { error: 'UNEXPECTED ' + (e.stack || e) }; }

const job = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const out = { version: P.VERSION, sample: DATA.files, expected: DATA.expected, runs: [], helpers: {} };
for (const run of job.runs || []) {
  try {
    const context = P.parseContextText(run.context === undefined ? null : run.context);
    const inputs = { junit: run.junit, context: context };
    const state = P.start(inputs, Object.assign({}, run.options || {}, { review: 'interrupt' }), run.decisions === undefined ? null : run.decisions);
    const waiting = state.waiting.slice();
    const payload = state.payload || null;
    const report = P.finish(state, run.reviewer === undefined ? null : run.reviewer);
    out.runs.push({ waiting, payload, trace: state.trace, report, text: P.renderText(report),
      markdown: P.renderMarkdown(report), github: P.renderGithub(report), json: P.renderJson(report) });
  } catch (e) {
    out.runs.push(err(e));
  }
}
const h = job.helpers || {};
out.helpers.messages = (h.messages || []).map((m) => P.normalizeMessage(m));
out.helpers.paths = (h.paths || []).map((p) => P.normPath(p));
out.helpers.frames = (h.frames || []).map((t) => P.parseFrames(t));
out.helpers.ids = (h.ids || []).map((x) => P.testIdentity(x[0], x[1], x[2]));
out.helpers.hashes = (h.hashes || []).map((s) => P.fnv1a(s));
out.helpers.truncs = (h.truncs || []).map((x) => P.trunc(x[0], x[1]));
out.helpers.history = (h.history || []).map((x) => P.historyKind(x[0], x[1]));
out.helpers.xml = (h.xml || []).map((x) => { try { return P.parseXml(x, 'doc.xml'); } catch (e) { return err(e); } });
process.stdout.write(JSON.stringify(out));
