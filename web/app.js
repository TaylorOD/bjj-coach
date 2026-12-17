// BJJ Coach page. Works served by the API itself, or from another site with window.BJJ_API set.
const API = window.BJJ_API || '';
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const stamp = t => { const h = Math.floor(t/3600), m = Math.floor(t%3600/60), s = t%60;
  return (h ? h + ':' + String(m).padStart(2,'0') : m) + ':' + String(s).padStart(2,'0'); };
const STOP = ['the','and','for','from','with','how','what','when','you','your','into','that','this','they','their',
  'them','does','should','can','are','about','there','then','would'];
const wordsOf = q => (q.toLowerCase().match(/[a-z0-9']{3,}/g) || []).filter(w => !STOP.includes(w));
let busy = false;

async function api(path, opts = {}) {
  const r = await fetch(API + path, opts);
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch {}
    throw new Error(msg);
  }
  return r;
}

function highlight(text, words) {
  const out = esc(text);
  if (!words.length) return out;
  const re = new RegExp('\\b(' + words.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|') + ')\\w*', 'gi');
  return out.replace(re, '<mark>$&</mark>');
}

function add(el) {
  const hello = $('.hello'); if (hello) hello.remove();
  $('#inner').append(el);
  $('#log').scrollTop = $('#log').scrollHeight;
  return el;
}

function div(cls, text) {
  const d = document.createElement('div');
  d.className = cls;
  if (text !== undefined) d.textContent = text;
  return d;
}

async function context(hit, box, words) {
  if (box.innerHTML) { box.innerHTML = ''; box.hidden = true; return; }
  const rows = await (await api('/api/context/' + hit.id)).json();
  box.hidden = false;
  box.innerHTML = rows.map(r =>
    `<p class="${r.here ? 'here' : ''}"><a>${stamp(r.start)}</a><span>${highlight(r.text, words)}</span></p>`).join('');
}

function clipCards(hits, words, numbered) {
  const box = div('clips');
  hits.forEach((h, i) => {
    const d = div('hit');
    d.dataset.n = i + 1;
    d.innerHTML = `<div class="top">${numbered ? `<span class="num">${i + 1}</span>` : ''}<span class="course">${esc(h.course)}</span><span class="video">${esc(h.video)}</span>
      ${h.damaged ? '<span class="bad">video is cut off</span>' : ''}
      <span class="time">${stamp(h.start)} to ${stamp(h.end)}</span></div>
      <div class="text">${highlight(h.text, words)}</div>
      <div class="actions"><button class="more">More context</button></div>
      <div class="ctx" hidden></div>`;
    d.querySelector('.more').onclick = () => context(h, d.querySelector('.ctx'), words);
    box.append(d);
  });
  return box;
}

async function search(q) {
  add(div('me', q));
  const bot = add(div('bot'));
  const t0 = performance.now();
  const hits = await (await api('/api/search?' + new URLSearchParams({q, only: $('#only').value.trim()}))).json();
  bot.append(div('note', `${hits.length} spots in ${Math.round(performance.now() - t0)} ms`), clipCards(hits, wordsOf(q), false));
}

async function send(fn) {
  const q = $('#q').value.trim();
  if (!q || busy) return;
  busy = true;
  document.querySelectorAll('footer button').forEach(b => b.disabled = true);
  $('#q').value = ''; grow();
  try { await fn(q); }
  catch (err) { add(div('err', 'that didnt work: ' + err.message)); }
  busy = false;
  document.querySelectorAll('footer button').forEach(b => b.disabled = false);
  $('#q').focus();
}

function grow() { const t = $('#q'); t.style.height = 'auto'; t.style.height = Math.min(t.scrollHeight + 2, 160) + 'px'; }
$('#q').oninput = grow;
$('#q').onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); $('#f').requestSubmit(); } };
$('#f').onsubmit = e => { e.preventDefault(); send(search); };

api('/api/info').then(r => r.json()).then(i => $('#info').textContent = i.videos.toLocaleString() + ' videos');
