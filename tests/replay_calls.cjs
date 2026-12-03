// The point replay's landing call for each track, worked out by the page's own code: parse, flights, landing and
// verdict are cut out of index.template.html and run here, so a test can hold them against landing.call.
// usage: node replay_calls.cjs TEMPLATE < tracks.json   (a JSON list of replay tracks; prints a list of calls)
// A call is [kind, how, corner] (see verdict() in the template), or null when the replay gives none.
const fs = require('fs');
const src = fs.readFileSync(process.argv[2], 'utf8');
const cut = (a, b) => {
  const i = src.indexOf(a), j = src.indexOf(b, i);
  if (i < 0 || j < 0) throw new Error('not found in the template: ' + a);
  return src.slice(i, j);
};
const code = [
  cut('  const parse = (track) => {', '  const matchPoints'),
  cut('  const flights = (ev) => {', '  // Where the ball is at time t in the 3D view'),
  cut('  // Where a shot came down:', '  const CALL ='),
].join('\n');
const consts = cut('  const X = 1.4,', '\n') + '\n' + cut('  const TW = 0.7625,', '\n');     // gravity; the table and the ball
const make = new Function('st', `${consts}\n${code}\nreturn {parse, flights, verdict};`);
const tracks = JSON.parse(fs.readFileSync(0, 'utf8'));
const out = tracks.map((track) => {
  const st = {ev: [], hits: [], fl: [], seg: []};
  const fn = make(st);
  const p = fn.parse(track);
  st.ev = p.ev;
  st.hits = p.hits;
  Object.assign(st, fn.flights(p.ev));
  const c = fn.verdict();
  return c ? [c.kind, c.how || '', !!c.corner] : null;
});
process.stdout.write(JSON.stringify(out));
