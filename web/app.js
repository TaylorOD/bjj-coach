// BJJ Coach page. Works served by the API itself, or from another site with window.BJJ_API set.
// 1 clip, 2 clips
const plural = (k, word) => `${k} ${word}${k === 1 ? '' : 's'}`;
const API = window.BJJ_API || '';
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const stamp = t => { const h = Math.floor(t/3600), m = Math.floor(t%3600/60), s = t%60;
  return (h ? h + ':' + String(m).padStart(2,'0') : m) + ':' + String(s).padStart(2,'0'); };
const STOP = ['the','and','for','from','with','how','what','when','you','your','into','that','this','they','their',
  'them','does','should','can','are','about','there','then','would'];
const wordsOf = q => (q.toLowerCase().match(/[a-z0-9']{3,}/g) || []).filter(w => !STOP.includes(w));
let busy = false, history = [];
// the words to highlight, including every other name of the moves asked about
async function markWords(q) {
  // whole names, so "kata gatame" doesnt light up every gatame
  try { return [...wordsOf(q), ...(await (await api('/api/names?' + new URLSearchParams({q}))).json()).map(n => n.toLowerCase()).filter(n => n.length > 2)]; }
  catch { return wordsOf(q); }
}

// on a phone the filters and log out sit behind one button
// the side menu, like a chat app
const drawer = open => { $('#drawer').hidden = !open; $('#menuBtn').setAttribute('aria-expanded', open); };
$('#menuBtn').onclick = () => drawer($('#drawer').hidden);
$('#drawer').onclick = e => { if (e.target.id === 'drawer' || e.target.closest('.item')) drawer(false); };
// where videos live and what they show are picked apart, and sent together like youtube+match
const srcValue = () => [$('#source').value, $('#shows').value].filter(Boolean).join('+');
const filtered = () => $('#menuBtn').classList.toggle('on', !!(srcValue() || $('#only').value.trim() || Object.keys(matchF).length));

// who, where and when for the match clips: athlete, event, year, gi, weight and belt. theyre filters, not tags.
// one set of choices, shown in the menu and on Techniques together, kept in step
let matchF = {};
let facets = null;
const MF = [['athlete', 'Any athlete'], ['event', 'Any event'], ['year', 'Any year'], ['gi', 'Gi or no gi'],
  ['weight', 'Any weight'], ['belt', 'Any belt']];
const pretty = (k, v) => (k === 'belt' ? v.replace(/belt$/, ' belt') : v).replace(/^./, c => c.toUpperCase());
const mfRedraw = new Set();
function setMatchF(k, v) {
  if (v) matchF[k] = v; else delete matchF[k];
  document.querySelectorAll(`[data-mf="${k}"]`).forEach(e => { if (e.value !== (v || '')) e.value = v || ''; });
  document.querySelectorAll('.mfClear').forEach(b => b.hidden = !Object.keys(matchF).length);
  filtered();
}
async function fillMatchFilters(box, onChange) {
  if (!facets) {
    facets = await (await api('/api/match-filters')).json();
    $('#athleteNames').innerHTML = facets.athlete.map(a => `<option value="${esc(a.name)}">`).join('');
  }
  box.innerHTML = '';
  for (const [k, any] of MF) {
    let el;
    if (k === 'athlete') {
      el = Object.assign(document.createElement('input'), {placeholder: any, autocomplete: 'off', type: 'search'});
      el.setAttribute('list', 'athleteNames');
    } else {
      el = document.createElement('select');
      el.innerHTML = `<option value="">${any}</option>` +
        facets[k].map(o => `<option value="${esc(o.name)}">${esc(pretty(k, o.name))}</option>`).join('');
    }
    el.dataset.mf = k;
    el.title = any;
    el.setAttribute('aria-label', any);
    el.value = matchF[k] || '';
    el.addEventListener('change', () => { setMatchF(k, el.value.trim()); mfRedraw.forEach(f => f()); });
    box.append(el);
  }
  const clear = Object.assign(document.createElement('button'), {className: 'link mfClear', type: 'button', textContent: 'Clear', hidden: !Object.keys(matchF).length});
  clear.onclick = () => { MF.forEach(([k]) => setMatchF(k, '')); mfRedraw.forEach(f => f()); };
  box.append(clear);
  if (onChange) mfRedraw.add(onChange);
}
$('#source').addEventListener('change', filtered);
$('#shows').addEventListener('change', filtered);
$('#only').addEventListener('input', filtered);

let token = localStorage.getItem('bjj_token') || '';
// clip id to note, for every saved clip
let saved = new Map();
let voices = new Set();  // notes that have a recording, as c<clip> or m<moment>
let voiceTo = 'the model service';  // where Write it out sends a recording

async function api(path, opts = {}) {
  const headers = {...(opts.headers || {}), ...(token ? {Authorization: 'Bearer ' + token} : {})};
  const r = await fetch(API + path, {...opts, headers});
  if (r.status === 401 && path !== '/api/login') { showLogin(); throw new Error('log in first'); }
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
  for (const old of document.querySelectorAll('#inner .home, #inner .hello')) old.remove();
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

// mp4 plays straight from the file so you can scrub anywhere. mkv and ts come repackaged from `start`
const DIRECT = ['mp4', 'm4v', 'webm'];

// a plan playing through, so each clip moves on to the next when it ends
let queue = null;
// the clip in the player, and how to play it: lead in seconds, speed, and looping
let cur = null, looping = false, ytTime = 0;
const LEADS = [3, 5, 10, 0], SPEEDS = [1, 0.75, 0.5, 0.25];
let leadIn = LEADS.includes(+localStorage.getItem('leadIn')) && localStorage.getItem('leadIn') !== null ? +localStorage.getItem('leadIn') : 3;
let speed = 1;

// points a video element at a clip. mp4 seeks in the file, other kinds come repackaged from `from`
function loadClip(v, hit, at, autoplay = true) {
  const from = Math.max(0, (at ?? hit.start) - leadIn);
  const direct = DIRECT.includes(hit.type);
  const q = new URLSearchParams({t: token});
  if (!direct) q.set('start', from);
  v.dataset.offset = direct ? 0 : from;  // repackaged video starts its clock at `from`
  v.src = API + '/api/video/' + hit.video_id + '?' + q;
  v.onloadedmetadata = () => { if (direct) v.currentTime = from; v.playbackRate = v.id === 'vid' ? speed : 1; if (autoplay) v.play().catch(() => {}); };
  return from;
}

// public clips play in YouTube's own player. in a plan it stops at the end of the clip so the next one can start
function ytUrl(hit, from, autoplay, stopAtEnd) {
  const q = new URLSearchParams({start: Math.floor(from), autoplay: autoplay ? 1 : 0, rel: 0, enablejsapi: 1,
    origin: location.origin, playsinline: 1});
  if (stopAtEnd) q.set('end', Math.ceil(hit.end + 2));
  return 'https://www.youtube-nocookie.com/embed/' + encodeURIComponent(hit.youtube) + '?' + q;
}

function ytFrame(hit, from, autoplay, stopAtEnd) {
  const f = document.createElement('iframe');
  f.allow = 'autoplay; encrypted-media; fullscreen; picture-in-picture';
  f.allowFullscreen = true;
  f.src = ytUrl(hit, from, autoplay, stopAtEnd);
  return f;
}

// the YouTube player says when it ends and where it is, if we ask it to talk to us
const ytSay = (func, ...args) => $('#yt').contentWindow?.postMessage(JSON.stringify({event: 'command', func, args}), '*');
$('#yt').onload = () => {
  $('#yt').contentWindow?.postMessage(JSON.stringify({event: 'listening', id: 1, channel: 'widget'}), '*');
  if (speed !== 1) ytSay('setPlaybackRate', speed);
};
window.addEventListener('message', e => {
  if (!/^https:\/\/www\.youtube(-nocookie)?\.com$/.test(e.origin) || e.source !== $('#yt').contentWindow) return;
  let d; try { d = JSON.parse(e.data); } catch { return; }
  if (typeof d.info?.currentTime === 'number') { ytTime = d.info.currentTime; atTime(ytTime); }
  const state = d.event === 'onStateChange' ? d.info : d.info?.playerState;
  if (state === 0 && looping) return replay();
  if (state === 0 && queue) playStep(queue.i + 1);
});

// where the clip starts, with the lead in
const clipFrom = () => Math.max(0, cur.start - leadIn);
function seek(t) {
  if (cur.youtube) { ytSay('seekTo', t, true); ytSay('playVideo'); return; }
  const v = $('#vid'), off = Number(v.dataset.offset || 0);
  if (t < off) return loadClip(v, cur, t + leadIn);  // before the repackaged part, so fetch it again from there
  v.currentTime = t - off; v.play().catch(() => {});
}
const replay = () => cur && seek(clipFrom());
// called as the clip plays. loops back at the end, or moves a plan on to its next clip
function atTime(t) {
  if (!cur) return;
  if (looping && t >= cur.end + 0.5) return replay();
  if (!looping && queue && t >= queue.steps[queue.i].end + 2) playStep(queue.i + 1);
}
function drawTools() {
  $('#loop').classList.toggle('on', looping); $('#loop').setAttribute('aria-pressed', looping);
  $('#speed').textContent = speed + 'x';
  $('#lead').textContent = leadIn ? leadIn + 's lead in' : 'no lead in';
}
$('#replay').onclick = replay;
$('#loop').onclick = () => { looping = !looping; drawTools(); };
$('#speed').onclick = () => {
  speed = SPEEDS[(SPEEDS.indexOf(speed) + 1) % SPEEDS.length];
  $('#vid').playbackRate = speed; ytSay('setPlaybackRate', speed);
  drawTools();
};
$('#lead').onclick = () => {
  leadIn = LEADS[(LEADS.indexOf(leadIn) + 1) % LEADS.length];
  localStorage.setItem('leadIn', leadIn);
  drawTools(); replay();
};
drawTools();

function play(hit, at, inQueue) {
  if (!inQueue) queue = null;
  cur = hit; ytTime = 0;
  const v = $('#vid'), from = Math.max(0, (at ?? hit.start) - leadIn);
  $('#playing').textContent = (queue ? `${queue.i + 1} of ${queue.steps.length}: ${hit.title} / ` : '') +
    `${hit.course} / ${hit.video} at ${stamp(Math.round(from))}`;
  $('#prevStep').hidden = $('#nextStep').hidden = !queue;
  if (queue) { $('#prevStep').disabled = queue.i === 0; $('#nextStep').disabled = queue.i === queue.steps.length - 1; }
  $('#playErr').textContent = '';
  const yt = !!hit.youtube;
  v.hidden = yt; $('#yt').hidden = !yt;
  if (yt) {
    v.pause(); v.removeAttribute('src');
    $('#yt').src = ytUrl(hit, from, true, !!queue && !looping);
    $('#player').hidden = false;
    return;
  }
  $('#yt').removeAttribute('src');
  loadClip(v, hit, at);
  v.onerror = () => $('#playErr').textContent = 'this video wont play here, is the library mounted?';
  $('#player').hidden = false;
}

// a frame from 20 seconds into the clip, small and lazy so a page of results stays quick
const thumbUrl = (hit, at) => hit.youtube ? `https://i.ytimg.com/vi/${encodeURIComponent(hit.youtube)}/mqdefault.jpg` : API + '/api/thumb/' + hit.video_id + '?' + new URLSearchParams({at: Math.round((at ?? hit.start) + 20), t: token});

function thumbImg(hit) {
  const img = document.createElement('img');
  img.className = 'thumb'; img.loading = 'lazy'; img.alt = ''; img.src = thumbUrl(hit);
  img.onerror = () => img.classList.add('none');
  img.onclick = () => play(hit);
  return img;
}

function playStep(i) {
  if (!queue || i < 0 || i >= queue.steps.length) return closePlayer();
  queue.i = i;
  if (queue.folder) api(`/api/folders/${queue.folder}/played`, {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({item: queue.steps[i].item})}).catch(() => {});
  play(queue.steps[i], undefined, true);
}

$('#vid').ontimeupdate = () => { const v = $('#vid'); atTime(v.currentTime + Number(v.dataset.offset || 0)); };

function closePlayer() {
  queue = null; cur = null;
  const v = $('#vid');
  v.pause(); v.removeAttribute('src'); v.load();
  $('#yt').removeAttribute('src');
  $('#player').hidden = true;
}

async function context(hit, box, words) {
  if (box.innerHTML) { box.innerHTML = ''; box.hidden = true; return; }
  const rows = await (await api('/api/context/' + hit.id)).json();
  box.hidden = false;
  box.innerHTML = rows.map(r =>
    `<p class="${r.here ? 'here' : ''}"><a data-at="${r.start}">${stamp(r.start)}</a><span>${highlight(r.text, words)}</span></p>`).join('');
  box.querySelectorAll('a').forEach(a => a.onclick = () => play(hit, +a.dataset.at + leadIn));
}

function clipCards(hits, words, numbered) {
  const box = div('clips');
  hits.forEach((h, i) => {
    const d = div('hit');
    d.dataset.n = i + 1;
    d.innerHTML = `<div class="body"><div class="top">${h.title ? `<div class="tagTitle">${esc(cap(h.title))}<span>${esc(h.position)}, ${esc(h.kind)}</span></div>` : ''}${numbered ? `<span class="num">${i + 1}</span>` : ''}<span class="course">${esc(h.course)}</span><span class="video">${esc(h.video)}</span>
      ${h.damaged ? '<span class="bad">video is cut off</span>' : ''}
      <span class="time">${stamp(h.start)} to ${stamp(h.end)}</span></div>
      <div class="text">${highlight(h.text, words)}</div>
      <div class="actions"><button class="play">Play</button><button class="more">More context</button><button class="likeBtn">Similar</button><button class="pairBtn">In competition</button><button class="save"></button></div>
      <textarea class="noteIn" rows="1" placeholder="add a note, like: try this tuesday" hidden></textarea>
      <div class="ctx" hidden></div></div>`;
    d.prepend(thumbImg(h));
    d.querySelector('.play').onclick = () => play(h);
    if (h.example || h.lesson) {
      // These ids live outside the transcript window store.
      d.querySelector('.save').remove();
      d.querySelector('.more').remove();
      if (h.chapter) d.querySelector('.video').textContent = h.chapter;
    } else {
      saveControls(d, h);
      logButton(d.querySelector('.actions'), 'c' + h.id, d.querySelector('.actions'));
      d.querySelector('.more').onclick = () => context(h, d.querySelector('.ctx'), words);
    if (h.youtube || h.mine) d.querySelector('.actions').append(toFolder(h.id));
    d.querySelector('.likeBtn').onclick = () => moreLike(d.querySelector('.body'), h);
    d.querySelector('.pairBtn').onclick = () => otherSide(d.querySelector('.body'), h, 'Same move in competition');
    }
    box.append(d);
  });
  return box;
}

// what's known about a match, like: ADCC, 2022, no gi, Kade by points. blanks are left out
const matchLine = g => [g.event, (g.date || '').slice(0, 4), g.gi, g.result].filter(Boolean).join(', ');

// moments from real matches and short breakdowns, shown under the clips. they play on YouTube when there is a video
// a match clip or breakdown can go in a folder next to lessons, so both are there for practice
function toFolder(item) {
  const pick = Object.assign(document.createElement('select'), {className: 'toFolder'});
  pick.append(new Option('Add to folder', ''));
  let loaded = false;
  const load = async () => {
    if (loaded) return;
    loaded = true;
    for (const f of await (await api('/api/folders')).json()) pick.insertBefore(new Option(f.name, f.id), null);
    pick.append(new Option('New folder...', 'new'));
  };
  pick.onfocus = pick.onpointerdown = () => { load().catch(() => {}); };
  pick.onclick = e => e.stopPropagation();
  pick.onchange = async () => {
    let id = pick.value;
    if (id === 'new') {
      const name = prompt('Name the folder');
      if (!name || !name.trim()) { pick.value = ''; return; }
      id = (await post('/api/folders', {name: name.trim()}).then(r => r.json())).id;
      pick.insertBefore(new Option(name.trim(), id), pick.lastChild);
    }
    if (!id) return;
    await post(`/api/folders/${id}/items`, {item});
    const name = [...pick.options].find(o => o.value == id)?.text || 'the folder';
    pick.options[0].text = 'Added to ' + name;
    pick.value = '';
  };
  return pick;
}

async function examples(bot, q) {
  let list = [];
  try { list = await (await api('/api/examples?' + new URLSearchParams({q, source: srcValue(), ...matchF}))).json(); } catch { return; }
  if (!list.length) return;
  const box = div('examples');
  box.append(div('exHead', 'From real matches and breakdowns'));
  for (const h of list) {
    const d = div('hit ex');
    const tags = h.tags.filter(t => !['technique', 'concept', 'sequence'].includes(t)).slice(0, 4).map(t => '#' + t).join(' ');
    d.innerHTML = `<div class="body"><div class="top"><span class="exKind">${esc(h.course)}</span>
      ${h.youtube || h.mine ? `<span class="time">${stamp(h.mine && !h.youtube ? h.mine.start : h.start)}</span>` : ''}</div>
      <div class="exTitle">${esc(h.video)}</div>
      ${h.game ? `<div class="exGame">${esc(matchLine(h.game))}</div>` : ''}
      ${h.text ? `<div class="text">${esc(h.text)}</div>` : ''}
      ${tags ? `<div class="exTags">${esc(tags)}</div>` : ''}
      ${h.mine ? `<div class="watchOn mine"><button class="link playMine" title="${esc(h.mine.course)}">From my copy: ${esc(h.mine.video)}, ${stamp(h.mine.start)}</button></div>`
        : !h.youtube && h.outside ? watchOn(h.outside) : ''}
      ${h.youtube && h.more && h.more.length ? `<div class="exMore"><span>Also in this video</span>${h.more.map((m, i) =>
        `<button class="chip" data-i="${i}" title="${esc(m.text)}">${stamp(m.start)}</button>`).join('')}</div>` : ''}
      <div class="actions">${h.youtube || h.mine ? '<button class="play">Play</button>' : ''}${h.match ? '<button class="whole">Whole match</button>' : ''}<button class="likeBtn">Similar</button>${h.kind === 'match' ? '<button class="pairBtn">Teach me this</button>' : ''}<a class="open" href="${esc(h.url)}" target="_blank" rel="noopener">OutlierDB</a></div></div>`;
    if (h.youtube) { d.prepend(thumbImg(h)); d.querySelector('.play').onclick = () => play(h); }
    else if (h.mine) {
      d.prepend(thumbImg(h.mine));
      d.querySelectorAll('.play, .playMine').forEach(b => b.onclick = () => play(h.mine));
    }
    d.querySelector('.likeBtn').onclick = () => moreLike(d.querySelector('.body'), h);
    d.querySelector('.pairBtn')?.addEventListener('click', () => otherSide(d.querySelector('.body'), h, 'Lessons on this'));
    d.querySelector('.whole')?.addEventListener('click', () => showMatch(h.match, h.start).catch(err => add(div('err', 'that didnt work: ' + err.message))));
    d.querySelectorAll('.exMore .chip').forEach(b => b.onclick = () => {
      const m = h.more[+b.dataset.i];
      play({...h, start: m.start, end: m.end, text: m.text});
    });
    box.append(d);
  }
  bot.append(box);
}

// my own marked moments that match, found by their notes and tags
async function myMoments(bot, q, before) {
  let list = [];
  try { list = await (await api('/api/moments?' + new URLSearchParams({q}))).json(); } catch { return; }
  if (!list.length) return;
  const box = div('examples mine');
  box.append(div('exHead', 'Your moments'));
  for (const m of list) {
    const hit = {youtube: m.key, start: m.start, end: m.end, course: 'Your moments', video: m.title || 'YouTube video', text: m.note};
    const d = div('hit ex');
    d.innerHTML = `<div class="body"><div class="top"><span class="exKind">${esc(m.title || 'YouTube video')}</span>
      <span class="time">${stamp(Math.floor(m.start))} to ${stamp(Math.ceil(m.end))}</span></div>
      ${m.note ? `<div class="text">${esc(m.note)}</div>` : ''}
      ${m.tags ? `<div class="exTags">${esc(m.tags)}</div>` : ''}
      <div class="actions"><button class="play">Play</button></div></div>`;
    d.prepend(thumbImg(hit));
    d.querySelector('.play').onclick = () => play(hit);
    box.append(d);
  }
  before ? bot.insertBefore(box, before) : bot.append(box);
}

// a voice note on a saved clip or a moment. it records to the NAS, and only goes out to be written as text
// after a yes every time. the text lands in the normal note, so it can be fixed by hand
function voiceBox(item, addText) {
  const box = div('voice');
  let rec = null;
  const draw = () => {
    box.innerHTML = '';
    if (rec) {
      const stop = Object.assign(document.createElement('button'), {className: 'chip on', textContent: 'Stop recording'});
      stop.onclick = () => rec.stop();
      box.append(stop, div('note', 'Recording...'));
      return;
    }
    if (!voices.has(item)) {
      const go = Object.assign(document.createElement('button'), {className: 'chip', textContent: 'Voice note'});
      go.onclick = start;
      box.append(go);
      return;
    }
    const audio = Object.assign(document.createElement('audio'), {controls: true, preload: 'none'});
    api('/api/voice/' + item).then(r => r.blob()).then(b => audio.src = URL.createObjectURL(b)).catch(() => {});
    const row = div('voiceRow');
    const write = Object.assign(document.createElement('button'), {className: 'chip', textContent: 'Write it out'});
    write.onclick = async () => {
      if (!confirm(`Write it out sends this recording to ${voiceTo} to turn it into text. It stays on your NAS otherwise. Send it?`)) return;
      write.disabled = true; write.textContent = 'Writing...';
      try {
        const r = await api(`/api/voice/${item}/text`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({send: true})});
        const {text} = await r.json();
        if (text) await addText(text);
        write.textContent = 'Write it out';
      } catch (x) { write.textContent = 'Write it out'; box.append(div('err', x.message)); }
      write.disabled = false;
    };
    const again = Object.assign(document.createElement('button'), {className: 'link', textContent: 'Record again'});
    again.onclick = start;
    const del = Object.assign(document.createElement('button'), {className: 'link', textContent: 'Delete recording'});
    del.onclick = async () => {
      if (!confirm('Delete this recording? The written note stays.')) return;
      await api(`/api/voice/${item}/delete`, {method: 'POST'});
      voices.delete(item); draw();
    };
    row.append(write, again, del);
    box.append(audio, row);
  };
  const start = async () => {
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({audio: true}); }
    catch { box.append(div('err', 'the mic isnt available, check the browser lets this page use it')); return; }
    const type = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg'].find(t => MediaRecorder.isTypeSupported(t)) || '';
    const parts = [];
    rec = new MediaRecorder(stream, type ? {mimeType: type} : {});
    rec.ondataavailable = e => e.data.size && parts.push(e.data);
    rec.onstop = async () => {
      stream.getTracks().forEach(t => t.stop());
      const blob = new Blob(parts, {type: rec.mimeType || type || 'audio/webm'});
      rec = null;
      try {
        await api('/api/voice/' + item, {method: 'POST', headers: {'Content-Type': blob.type}, body: blob});
        voices.add(item);
      } catch (x) { box.append(div('err', x.message)); }
      draw();
    };
    rec.start();
    draw();
  };
  draw();
  return box;
}

// the Save button and note box on a clip card
function saveControls(card, hit) {
  const btn = card.querySelector('.save'), note = card.querySelector('.noteIn');
  const voice = voiceBox('c' + hit.id, async text => {
    note.value = (note.value.trim() ? note.value.trim() + ' ' : '') + text;
    note.oninput();
    await note.onchange();
  });
  note.after(voice);
  const show = () => {
    const on = saved.has(hit.id);
    btn.textContent = on ? '\u2605 Saved' : '\u2606 Save';
    btn.classList.toggle('on', on);
    note.hidden = !on;
    voice.hidden = !on;
    if (on && document.activeElement !== note) note.value = saved.get(hit.id);
  };
  btn.onclick = async () => {
    if (saved.has(hit.id)) {
      await api('/api/saved/' + hit.id + '/delete', {method: 'POST'});
      saved.delete(hit.id);
    } else {
      await api('/api/saved', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({clip_id: hit.id})});
      saved.set(hit.id, '');
    }
    show();
    if (!note.hidden) note.focus();
  };
  note.onchange = async () => {
    await api('/api/saved', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({clip_id: hit.id, note: note.value})});
    saved.set(hit.id, note.value.trim());
  };
  note.oninput = () => { note.style.height = 'auto'; note.style.height = note.scrollHeight + 2 + 'px'; };
  show();
}

async function showSaved() {
  const [list, plans] = await Promise.all([api('/api/saved').then(r => r.json()), api('/api/plans').then(r => r.json())]);
  saved = new Map(list.map(c => [c.id, c.note]));
  voices = new Set([...voices].filter(v => !v.startsWith('c')).concat(list.filter(c => c.voice).map(c => 'c' + c.id)));
  const bot = add(div('bot'));
  if (plans.length) {
    bot.append(div('note', 'Study plans'));
    const box = div('plans');
    for (const p of plans) {
      const row = div('planRow');
      row.innerHTML = `<span><b>${esc(p.title)}</b> <span class="note">${plural(p.count, 'clip')}, ${new Date(p.made_at * 1000).toLocaleDateString()}</span></span>`;
      const del = Object.assign(document.createElement('button'), {className: 'link', textContent: 'Delete'});
      del.onclick = async e => { e.stopPropagation(); await api('/api/plans/' + p.id + '/delete', {method: 'POST'}); row.remove(); };
      row.append(del);
      row.onclick = () => openPlan(p.id).catch(err => add(div('err', 'that didnt work: ' + err.message)));
      box.append(row);
    }
    bot.append(box);
  }
  const area = div('savedArea');
  bot.append(area);
  await drawSaved(area, list);
  bot.scrollIntoView({block: 'start'});
}

// an open folder: a playlist in my order. it remembers the last clip I played, on any device
function folderList(f, redraw) {
  const box = div('plan folderList');
  const start = Math.max(0, f.items.findIndex(it => it.item === f.last));
  const playFrom = i => { queue = {steps: f.items, i, folder: f.id}; playStep(i); };
  const head = div('planHead');
  const mins = Math.round(f.items.reduce((t, s) => t + s.end - s.start, 0) / 60);
  head.innerHTML = `<div class="note">${plural(f.items.length, 'clip')}, about ${plural(Math.max(1, mins), 'minute')}</div>`;
  const go = Object.assign(document.createElement('button'), {className: 'primary',
    textContent: f.last && start > 0 ? `Pick up at ${start + 1}` : 'Play folder'});
  go.onclick = () => playFrom(start);
  head.append(go);
  if (f.last && start > 0) {
    const top = Object.assign(document.createElement('button'), {className: 'link', textContent: 'From the start'});
    top.onclick = () => playFrom(0);
    head.append(top);
  }
  box.append(head);
  const send = (path, body) => api(`/api/folders/${f.id}/${path}`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  f.items.forEach((it, i) => {
    const row = div('step' + (it.item === f.last ? ' last' : '')), img = thumbImg(it);
    img.onclick = () => playFrom(i);
    row.append(div('stepN', String(i + 1)), img);
    const body = div('stepBody');
    const title = it.mine ? it.video : (it.title || it.video || it.course);
    body.innerHTML = `<b>${esc(title)}</b>${it.note ? `<div>${esc(it.note)}</div>` : ''}
      <div class="note">${it.mine ? 'Your moment, ' : ''}${esc(it.mine ? '' : it.course + ', ')}${stamp(Math.floor(it.start))}${it.item === f.last ? ', last played' : ''}</div>`;
    const tools = div('folderTools');
    const btn = (label, off, fn) => {
      const b = Object.assign(document.createElement('button'), {className: 'link', textContent: label, disabled: off});
      b.onclick = async () => { b.disabled = true; await fn(); redraw(); };
      tools.append(b);
    };
    btn('Up', i === 0, () => send('move', {item: it.item, to: i - 1}));
    btn('Down', i === f.items.length - 1, () => send('move', {item: it.item, to: i + 1}));
    btn('Remove', false, () => send('items/delete', {item: it.item}));
    body.append(tools);
    row.append(body);
    box.append(row);
  });
  return box;
}

// folders in Saved: chips to look at one folder, and a Folders button on each clip to put it in several
async function drawSaved(area, list, open = null) {
  const folders = await (await api('/api/folders')).json();
  area.innerHTML = '';
  const bar = div('folderBar');
  const chip = (label, on, fn) => {
    const b = Object.assign(document.createElement('button'), {className: 'chip' + (on ? ' on' : ''), textContent: label});
    b.onclick = fn;
    bar.append(b);
  };
  chip(`All saved ${list.length}`, open === null, () => drawSaved(area, list));
  for (const f of folders) chip(`${f.name} ${f.count}`, open === f.id, () => drawSaved(area, list, f.id));
  chip('New folder', false, async () => {
    const name = prompt('Name the folder');
    if (!name || !name.trim()) return;
    try {
      const {id} = await (await api('/api/folders', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({name: name.trim()})})).json();
      drawSaved(area, list, id);
    } catch (x) { area.append(div('err', x.message)); }
  });
  area.append(bar);
  let shown = list;
  if (open !== null) {
    const f = await (await api('/api/folders/' + open)).json();
    const head = div('folderHead');
    head.innerHTML = `<span class="note">${f.items.length ? `${f.items.length} in ${esc(f.name)}` : `Nothing in ${esc(f.name)} yet. Use Folders on a saved clip, or Add to folder on a match clip or one of your moments.`}</span>`;
    const del = Object.assign(document.createElement('button'), {className: 'link', textContent: 'Delete folder'});
    del.onclick = async () => {
      if (!confirm(`Delete the folder ${f.name}? Its clips and notes stay in Saved.`)) return;
      await api(`/api/folders/${open}/delete`, {method: 'POST'});
      drawSaved(area, await (await api('/api/saved')).json());
    };
    head.append(del);
    area.append(head);
    if (f.items.length) area.append(folderList(f, () => drawSaved(area, list, open)));
    return;
  } else {
    area.append(div('note', list.length ? `${plural(list.length, 'saved clip')}, newest first` : 'Nothing saved yet. Tap Save on any clip to keep it here.'));
  }
  if (!shown.length) return;
  const cards = clipCards(shown, [], false);
  cards.querySelectorAll('.hit').forEach((card, i) => {
    const c = shown[i];
    const btn = Object.assign(document.createElement('button'), {className: 'folderBtn', textContent: c.folders?.length ? `Folders ${c.folders.length}` : 'Folders'});
    btn.onclick = () => {
      const old = card.querySelector('.folderPick');
      if (old) { old.remove(); return; }
      const pick = div('folderPick');
      if (!folders.length) pick.append(div('note', 'No folders yet. Make one with New folder above.'));
      for (const f of folders) {
        const lab = document.createElement('label');
        lab.innerHTML = `<input type="checkbox"${c.folders?.includes(f.id) ? ' checked' : ''}> ${esc(f.name)}`;
        lab.querySelector('input').onchange = async e => {
          await api(`/api/folders/${f.id}/items${e.target.checked ? '' : '/delete'}`, {method: 'POST',
            headers: {'Content-Type': 'application/json'}, body: JSON.stringify({item: 'c' + c.id})});
          c.folders = e.target.checked ? [...(c.folders || []), f.id] : (c.folders || []).filter(x => x !== f.id);
          btn.textContent = c.folders.length ? `Folders ${c.folders.length}` : 'Folders';
        };
        pick.append(lab);
      }
      card.querySelector('.actions').after(pick);
    };
    card.querySelector('.actions').append(btn);
  });
  area.append(cards);
}

// the home page: chips to filter by position and kind, and a shelf of the best clips for each position
const cap = s => s.charAt(0).toUpperCase() + s.slice(1);
const filter = {position: '', kind: ''};

async function showHome() {
  const box = $('#inner .home .browse');
  if (!box) return;
  const picked = filter.position || filter.kind;
  const r = await (await api('/api/browse?' + new URLSearchParams({...filter, only: $('#only').value.trim(), source: srcValue()}))).json();
  box.innerHTML = '';
  if (!r.tagged) {
    box.append(div('note center', 'Shelves of the best clips show up here once the clips are tagged.'));
    return;
  }
  $('#inner .home .new')?.toggleAttribute('hidden', !!picked);
  $('#inner .home .today')?.toggleAttribute('hidden', !!picked);
  if (picked) {
    const head = div('shelfHead');
    const back = Object.assign(document.createElement('button'), {className: 'link', textContent: '\u2190 All shelves'});
    back.onclick = () => { filter.position = filter.kind = ''; showHome(); };
    head.append(Object.assign(document.createElement('b'), {textContent: cap(filter.position || KIND_LABEL[filter.kind] || filter.kind)}), back);
    box.append(head, chips('position', r.counts.positions), chips('kind', r.counts.kinds),
      div('note', `${plural(r.clips.length, 'clip')}, best first`), clipCards(r.clips, [], false));
    return;
  }
  // a different order every visit, like flipping through channels
  const shelves = [...r.shelves];
  for (let i = shelves.length - 1; i > 0; i--) { const k = Math.floor(Math.random() * (i + 1)); [shelves[i], shelves[k]] = [shelves[k], shelves[i]]; }
  shelves.forEach(s => box.append(shelf(s)));
}

const KIND_LABEL = {takedown: 'takedowns', submission: 'submissions', sweep: 'sweeps', pass: 'passes', escape: 'escapes'};

async function showNew() {
  const box = $('#inner .home .new');
  if (!box) return;
  const clips = await (await api('/api/new')).json();
  box.innerHTML = '';
  if (clips.length) box.append(shelf({label: "what's new", clips}, true));
}

function chips(key, counts) {
  const row = div('chips');
  const opts = [['', 0], ...Object.entries(counts).filter(([k, n]) => n || filter[key] === k)];
  for (const [k, n] of opts) {
    const b = document.createElement('button');
    b.className = 'chip' + (filter[key] === k ? ' on' : '');
    b.textContent = k ? cap(k) : key === 'position' ? 'All positions' : 'Everything';
    if (n) b.append(Object.assign(document.createElement('span'), {textContent: n}));
    b.onclick = () => { filter[key] = k; showHome(); };
    row.append(b);
  }
  return row;
}

function shelf(s, fresh) {
  const d = div('shelf'), head = div('shelfHead'), row = div('row');
  head.append(Object.assign(document.createElement('b'), {textContent: cap(s.label || s.position)}));
  if (!fresh) {
    const all = Object.assign(document.createElement('button'), {className: 'link', textContent: 'See all'});
    all.onclick = () => {
      filter.position = s.position || ''; filter.kind = s.kind || '';
      showHome().then(() => $('#log').scrollTop = 0);
    };
    head.append(all);
  }
  for (const c of s.clips) {
    const t = div('tile'), pic = div('tileImg'), img = thumbImg(c);
    img.onclick = null;
    pic.append(img);
    t.append(pic, div('tileTitle', cap(c.title)), div('tileCourse', fresh ? c.course.replace(/^YouTube \/ /, '') : c.course));
    t.onclick = () => play(c);
    row.append(t);
  }
  d.append(head, row);
  return d;
}

// one clip a day, at the top of the home page
async function showToday(given) {
  const box = $('#inner .home .today');
  if (!box) return;
  const c = given || await (await api('/api/daily')).json();
  box.innerHTML = '';
  if (!c) return;
  const d = div('todayCard'), img = thumbImg(c), body = div('todayBody');
  body.innerHTML = `<div class="note">Today's clip, ${esc(c.why)}</div><b>${esc(cap(c.title))}</b>
    <div class="note">${esc(c.mine ? 'Your moment' : c.course)}, ${stamp(Math.floor(c.start))}</div>
    <div class="actions"><button class="primary play">Play</button>${c.mine ? '' : '<button class="save"></button>'}</div>
    ${c.mine ? '' : '<textarea class="noteIn" rows="1" placeholder="add a note, like: try this tuesday" hidden></textarea>'}
    <button class="link snooze">Not this one, snooze it a week</button>`;
  body.querySelector('.play').onclick = () => play(c);
  body.querySelector('.snooze').onclick = async () => {
    const next = await (await api('/api/daily/snooze', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({item: c.item})})).json();
    showToday(next || null);
  };
  d.append(img, body);
  if (!c.mine) saveControls(d, c);
  logButton(body.querySelector('.actions'), c.item, body.querySelector('.actions'));
  box.append(d);
}

// two instructors on one topic, each with their own player, to watch how they do it differently
async function showCompare() {
  const people = await (await api('/api/people')).json();
  const bot = add(div('bot'));
  const opts = sel => people.map(p => `<option${p.name === sel ? ' selected' : ''}>${esc(p.name)}</option>`).join('');
  const f = document.createElement('form');
  f.className = 'compareForm';
  f.innerHTML = `<input name="topic" placeholder="a topic, like: knee cut pass" required>
    <select name="a">${opts(people[0]?.name)}</select><span class="note">vs</span><select name="b">${opts(people[1]?.name)}</select>
    <button class="primary">Compare</button>`;
  f.topic.value = $('#q').value.trim();
  const out = div('compare');
  f.onsubmit = async e => {
    e.preventDefault();
    out.innerHTML = '<div class="note">looking...</div>';
    const q = {topic: f.topic.value.trim(), a: f.a.value, b: f.b.value};
    const r = await (await api('/api/compare?' + new URLSearchParams({...q, source: srcValue()}))).json();
    out.innerHTML = '';
    const words = await markWords(q.topic);
    for (const name of [q.a, q.b]) out.append(side(name, r[name] || [], words));
  };
  bot.append(f, out);
  bot.scrollIntoView({block: 'start'});
  if (f.topic.value) f.requestSubmit(); else f.topic.focus();
}

function side(name, hits, words) {
  const d = div('side');
  d.append(Object.assign(document.createElement('b'), {textContent: name}));
  if (!hits.length) { d.append(div('note', 'nothing from them on this')); return d; }
  const holder = div('sideMedia'), err = div('err');
  // a file plays in a video tag, a public clip in YouTube's player. starting one pauses the other side
  const show = (h, autoplay) => {
    err.textContent = '';
    if (autoplay) document.querySelectorAll('.side').forEach(o => { if (o !== d) o.pauseSide?.(); });
    if (h.youtube) {
      holder.replaceChildren(ytFrame(h, Math.max(0, h.start - 3), autoplay, false));
      return;
    }
    const v = document.createElement('video');
    v.controls = true; v.playsInline = true; v.preload = 'metadata'; v.poster = thumbUrl(h);
    v.onerror = () => err.textContent = 'this video wont play here';
    v.onplay = () => document.querySelectorAll('.side').forEach(o => { if (o !== d) o.pauseSide?.(); });
    holder.replaceChildren(v);
    loadClip(v, h, undefined, autoplay);
  };
  d.pauseSide = () => {
    const m = holder.firstChild;
    if (m?.tagName === 'VIDEO') m.pause();
    else m?.contentWindow?.postMessage(JSON.stringify({event: 'command', func: 'pauseVideo', args: []}), '*');
  };
  d.append(holder, err);
  const list = div('sideList');
  hits.forEach((h, i) => {
    const row = div('sideClip' + (i ? '' : ' on'));
    row.innerHTML = `<div class="note">${esc(h.course)}, ${stamp(h.start)}</div><div>${highlight(h.text.slice(0, 180), words)}...</div>`;
    row.onclick = () => {
      list.querySelectorAll('.on').forEach(x => x.classList.remove('on'));
      row.classList.add('on');
      show(h, true);
    };
    list.append(row);
  });
  d.append(list);
  show(hits[0], false);
  return d;
}

// my own YouTube videos: paste a link, any kind, and it opens here ready to watch
async function showLinks(url) {
  const bot = add(div('bot'));
  const f = document.createElement('form');
  f.className = 'linkForm';
  f.innerHTML = `<input name="url" inputmode="url" autocomplete="off" placeholder="paste a YouTube link" required>
    <button class="primary">Open</button>`;
  const err = div('err'), out = div('source'), mine = div('sourceList');
  f.onsubmit = async e => {
    e.preventDefault();
    err.textContent = '';
    try {
      const src = await (await api('/api/sources', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({url: f.url.value.trim()})})).json();
      f.url.value = '';
      openSource(out, src, src.start);
      listSources(mine, out);
    } catch (x) { err.textContent = x.message; }
  };
  bot.append(f, err, out, mine);
  bot.scrollIntoView({block: 'start'});
  await listSources(mine, out);
  if (url) { f.url.value = url; f.requestSubmit(); } else f.url.focus();
}

// a moment's details in a line, like: half guard, armbar (juji gatame), they react with overhook (whizzer), finish, ends in mount.
// what I typed shows next to the usual name when they differ
function detailLine(m) {
  const named = x => x.said && x.said.toLowerCase() !== x.name ? `${x.name} (${x.said})` : x.name;
  return [m.from_pos, (m.moves || []).map(named).join(' and '), m.reaction ? 'they react with ' + named(m.reaction) : '',
    m.result, m.to_pos ? 'ends in ' + m.to_pos : ''].filter(Boolean).join(', ');
}

// things that broke: my YouTube links that went away and saved clips we cant find. notes are never dropped
// the practice log: watched, tried in training, or revisit, with what failed
const LOG_WORDS = {watched: 'Watched', tried: 'Tried it', revisit: 'Revisit'};

function logBox(item, done) {
  const box = div('logBox');
  let status = '';
  box.innerHTML = `<div class="logChips">${Object.entries(LOG_WORDS).map(([k, v]) => `<button class="chip" data-s="${k}">${v}</button>`).join('')}</div>
    <textarea class="failedIn" rows="2" placeholder="what failed, like: lost the underhook when he came up" hidden></textarea>
    <div class="logRow"><button class="primary logSave" disabled>Log it</button><span class="note"></span></div>`;
  const failed = box.querySelector('.failedIn'), save = box.querySelector('.logSave');
  box.querySelectorAll('.logChips .chip').forEach(c => c.onclick = () => {
    status = c.dataset.s;
    box.querySelectorAll('.logChips .chip').forEach(x => x.classList.toggle('on', x === c));
    failed.hidden = status === 'watched';
    save.disabled = false;
    if (!failed.hidden) failed.focus();
  });
  save.onclick = async () => {
    save.disabled = true;
    try {
      await api('/api/log', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({item, status, failed: failed.hidden ? '' : failed.value})});
      box.innerHTML = `<div class="note">Logged: ${LOG_WORDS[status]}${!failed.hidden && failed.value.trim() ? ', ' + esc(failed.value.trim()) : ''}</div>`;
      done && done(status);
    } catch (x) { save.disabled = false; box.querySelector('.logRow .note').textContent = x.message; }
  };
  return box;
}

function logButton(host, item, after) {
  const b = Object.assign(document.createElement('button'), {className: 'logBtn', textContent: 'Log'});
  b.onclick = () => {
    const old = after.parentNode.querySelector(':scope > .logBox');
    if (old) { old.remove(); return; }
    after.after(logBox(item, () => b.textContent = 'Logged'));
  };
  host.append(b);
  return b;
}

// which techniques show up together in the match clips. counts by clip and by match, each one opens its clips.
// the library is highlights, so no win rates
// chapters of my instructionals tagged with the move, so the teaching sits next to what happens in matches
function taughtList(r) {
  const box = div('taught');
  const head = div('taughtHead');
  head.innerHTML = `Taught in my instructionals <span class="note">${r.lessons} chapters, the best one from each video</span>`;
  box.append(head);
  // my folders have Copy 1 and Watched in them, which isnt part of the course name
  const course = c => (c.course || '').split(' / ').filter(p => !/^(copy \d+|watched)$/i.test(p.trim())).join(' / ');
  for (const c of r.taught) {
    const row = div('taughtRow');
    row.innerHTML = `<button class="link">${esc(c.title)}</button>
      <span class="note">${esc(course(c))}${course(c) ? ', ' : ''}${esc(c.video)} at ${stamp(c.start)}</span>`;
    row.querySelector('button').onclick = () => play(c);
    box.append(row);
  }
  return box;
}

async function showTogether(start) {
  const bot = add(div('bot together'));
  bot.append(div('sectionHead', 'Techniques together'));
  const f = document.createElement('form');
  f.className = 'togetherForm';
  f.innerHTML = `<input name="move" placeholder="a technique, like: kimura" autocomplete="off"><button class="primary">Look</button>`;
  const out = div('');
  const fb = div('matchFilters togetherFilters');
  bot.append(f, fb, out);
  const look = async move => {
    f.move.value = move;
    out.innerHTML = '<div class="note">counting...</div>';
    const r = await (await api('/api/together?' + new URLSearchParams({move, ...matchF}))).json();
    out.innerHTML = '';
    if (r.top) {
      out.append(div('note', 'Pick one to see what shows up with it. These are the techniques in the most matches.'));
      const chips = div('togetherTop');
      for (const t of r.top) {
        const b = Object.assign(document.createElement('button'), {className: 'chip', textContent: `${t.move} ${t.matches}`});
        b.onclick = () => look(t.move);
        chips.append(b);
      }
      out.append(chips);
      return;
    }
    if (r.missing) { out.append(div('note', r.missing)); return; }
    const head = div('togetherHead');
    head.innerHTML = `<b>${esc(cap(r.move))}</b> <span class="note">in ${r.clips} clips from ${r.matches} matches</span>
      ${r.also.length ? `<div class="note">Also tagged as ${esc(r.also.join(', '))}, so those are left out below</div>` : ''}
      <div class="note">How often each one shows up with it. Same clip means both are in one clip. Same match means both happen somewhere in the match. These are highlights, so there are no win rates.</div>`;
    out.append(head);
    if (r.taught?.length) out.append(taughtList(r));
    for (const w of r.with) {
      const row = div('togetherRow');
      row.innerHTML = `<button class="link name">${esc(w.move)}</button>
        <button class="chip" data-by="clips"${w.clips ? '' : ' disabled'}>${w.clips} same clip</button>
        <button class="chip" data-by="matches">${w.matches} same match</button>`;
      row.querySelector('.name').onclick = () => look(w.move);
      row.querySelectorAll('[data-by]').forEach(b => b.onclick = () => {
        row.querySelectorAll('[data-by]').forEach(x => x.classList.toggle('on', x === b && !b.classList.contains('on')));
        clipList(row, b.dataset.by, '/api/together/clips?' + new URLSearchParams({a: r.move, b: w.move, by: b.dataset.by, ...matchF}),
          b.dataset.by === 'clips' ? `${r.move} and ${w.move} in one clip` : `matches with ${r.move} and ${w.move}`,
          x => {
            const shown = b.dataset.by === 'clips' ? x.items.length : new Set(x.items.map(i => i.match)).size;
            return {items: x.items, about: x.total > shown ? `first ${shown} of ${x.total}` : ''};
          });
      });
      out.append(row);
    }
  };
  f.onsubmit = e => { e.preventDefault(); look(f.move.value.trim()).catch(fail); };
  // the menu has the same filters, so a change there redraws this too, while it's on the page
  const redraw = () => { if (bot.isConnected) look(f.move.value.trim()).catch(fail); else mfRedraw.delete(redraw); };
  await fillMatchFilters(fb, redraw);
  bot.scrollIntoView({block: 'start'});
  await look(start || '');
}

// the weekly review at the top of the practice log, one week at a time
async function drawReview(box, week) {
  const r = await (await api('/api/review?week=' + week)).json();
  const day = d => new Date(d + 'T12:00').toLocaleDateString(undefined, {month: 'short', day: 'numeric'});
  box.innerHTML = `<div class="reviewHead"><b>${week === 0 ? 'This week' : week === 1 ? 'Last week' : 'Week of ' + day(r.from)}</b>
    <span class="note">${day(r.from)} to ${day(r.to)}</span></div>`;
  const c = r.counts;
  const stats = div('reviewStats');
  stats.innerHTML = [[r.days, r.days === 1 ? 'active day' : 'active days'],
    [c.watched, 'watched'], [c.tried, 'tried in training'], [c.revisit, 'to revisit'], [r.saved, 'saved']]
    .map(([n, t]) => `<div><b>${n}</b><span>${t}</span></div>`).join('');
  box.append(stats);
  if (r.positions.length) box.append(div('note reviewLine', 'Studied: ' + r.positions.map(([p, n]) => `${p} ${n}`).join(', ')));
  const part = (head, list, empty) => {
    box.append(div('reviewPart', head));
    if (!list.length) { box.append(div('note', empty)); return; }
    for (const e of list) {
      const row = div('reviewRow'), cl = e.clip;
      row.innerHTML = `<button class="link">${esc(cl.mine ? cl.video : cl.title ? cap(cl.title) : cl.video)}</button>
        ${e.failed ? `<span class="failed">${esc(e.failed)}</span>` : ''}`;
      row.querySelector('button').onclick = () => play(cl);
      box.append(row);
    }
  };
  part('Still to work on', r.still, 'Nothing flagged. Log a clip as Revisit, or write what failed when you try it.');
  part('Went well', r.went_well, 'Nothing tried with a clean result yet.');
  const nav = div('reviewNav');
  const btn = (label, w, on) => {
    const b = Object.assign(document.createElement('button'), {className: 'chip', textContent: label, disabled: !on});
    b.onclick = () => drawReview(box, w);
    nav.append(b);
  };
  btn('Week before', week + 1, r.any_before);
  btn('Week after', week - 1, week > 0);
  box.append(nav);
}

async function showLog() {
  const bot = add(div('bot practice'));
  bot.append(div('sectionHead', 'Practice log'));
  const body = div('');
  bot.append(body);
  bot.scrollIntoView({block: 'start'});
  const rev = div('review');
  body.append(rev);
  await drawReview(rev, 0);
  const list = await (await api('/api/log')).json();
  body.append(div('sectionHead logAll', 'Everything logged'));
  if (!list.length) {
    body.append(div('note', 'Nothing logged yet. Tap Log on any clip or one of your moments after you watch it or try it in training.'));
    return;
  }
  const tally = s => list.filter(e => e.status === s).length;
  body.append(div('note', `Last 60 days: ${tally('watched')} watched, ${tally('tried')} tried in training, ${tally('revisit')} to revisit`));
  let day = '';
  for (const e of list) {
    const d = new Date(e.at * 1000).toLocaleDateString(undefined, {weekday: 'long', month: 'short', day: 'numeric'});
    if (d !== day) { body.append(div('logDay', d)); day = d; }
    const c = e.clip, row = div('logEntry ' + e.status), img = thumbImg(c);
    const title = c.mine ? c.video : (c.title ? cap(c.title) : c.video);
    const text = div('logText');
    text.innerHTML = `<span class="logTag">${LOG_WORDS[e.status]}</span><b>${esc(title)}</b>
      ${e.failed ? `<div class="failed">Failed: ${esc(e.failed)}</div>` : ''}
      <div class="note">${c.mine ? 'Your moment, ' : esc(c.course) + ', '}${stamp(Math.floor(c.start))}</div>`;
    const tools = div('folderTools');
    const again = Object.assign(document.createElement('button'), {className: 'link', textContent: 'Log again'});
    again.onclick = () => { const o = row.querySelector('.logBox'); o ? o.remove() : text.append(logBox(c.item, () => {})); };
    const del = Object.assign(document.createElement('button'), {className: 'link', textContent: 'Delete'});
    del.onclick = async () => { await api(`/api/log/${e.id}/delete`, {method: 'POST'}); row.remove(); };
    tools.append(again, del);
    text.append(tools);
    row.append(img, text);
    body.append(row);
  }
}

async function showFixes() {
  const bot = add(div('bot fixes'));
  bot.append(div('sectionHead', 'Fix list'));
  const body = div('');
  bot.append(body);
  bot.scrollIntoView({block: 'start'});
  drawFixes(body, await (await api('/api/fixes')).json());
}

function drawFixes(box, f) {
  box.innerHTML = '';
  const head = div('fixHead');
  const when = f.checked_at ? 'checked ' + new Date(f.checked_at * 1000).toLocaleDateString() : 'not checked yet';
  head.innerHTML = `<span class="note">${f.links} YouTube ${f.links === 1 ? 'link' : 'links'}, ${esc(when)}</span>`;
  if (f.links) {
    const b = Object.assign(document.createElement('button'), {className: 'chip', textContent: 'Check links'});
    b.onclick = async () => {
      b.disabled = true; b.textContent = 'Checking...';
      try { drawFixes(box, await (await api('/api/fixes/check', {method: 'POST'})).json()); }
      catch (x) { b.disabled = false; b.textContent = 'Check links'; box.append(div('err', x.message)); }
    };
    head.append(b);
  }
  box.append(head);
  const locked = f.unreadable || [];
  if (!f.gone.length && !f.lost.length && !locked.length) { box.append(div('note fixEmpty', 'Nothing to fix.')); return; }
  if (locked.length) box.append(div('note sectionHead', 'Videos the coach cant open'));
  for (const c of locked) {
    const row = div('fixRow');
    row.innerHTML = `<b>${esc(c.course)}</b>
      <span class="note">${plural(c.videos, 'video')} wont play or show pictures, like ${esc(c.examples.join(', '))}.
      Give the apps user read access to this folder on the NAS, the same as the other courses.</span>`;
    box.append(row);
  }
  if (f.gone.length) box.append(div('note sectionHead', 'Videos that went away'));
  for (const s of f.gone) {
    const row = div('fixRow');
    row.innerHTML = `<b>${esc(s.title || s.key)}</b>
      <span class="note">removed or made private on YouTube. ${s.moments} ${s.moments === 1 ? 'moment' : 'moments'} with notes kept</span>
      <form class="linkForm"><input name="url" inputmode="url" autocomplete="off" placeholder="paste a new link for it" required><button class="primary">Fix</button></form>`;
    const form = row.querySelector('form'), err = div('err');
    form.onsubmit = async e => {
      e.preventDefault();
      try {
        await api(`/api/sources/${s.id}/relink`, {method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({url: form.url.value.trim()})});
        drawFixes(box, await (await api('/api/fixes')).json());
      } catch (x) { err.textContent = x.message; }
    };
    row.append(err);
    box.append(row);
  }
  if (f.lost.length) box.append(div('note sectionHead', 'Saved clips we cant find'));
  for (const c of f.lost) {
    const row = div('fixRow');
    row.innerHTML = `<b>${esc(c.video || 'a clip')}${c.start != null ? ', ' + stamp(c.start) : ''}</b>
      <span class="note">${esc(c.why)}</span>
      ${c.note ? `<div class="fixNote">${esc(c.note)}</div>` : ''}
      <div class="actions"><button class="drop">Remove it</button></div>`;
    row.querySelector('.drop').onclick = async () => {
      if (c.note && !confirm('Remove this saved clip and its note?')) return;
      await api(`/api/saved/${c.clip}/delete`, {method: 'POST'});
      drawFixes(box, await (await api('/api/fixes')).json());
    };
    box.append(row);
  }
}

async function listSources(box, out) {
  const list = await (await api('/api/sources')).json();
  box.innerHTML = '';
  if (!list.length) return;
  box.append(div('note', 'Your YouTube videos'));
  for (const s of list) {
    const row = div('sourceRow');
    row.innerHTML = `<img class="thumb" alt="" loading="lazy" src="https://i.ytimg.com/vi/${encodeURIComponent(s.key)}/mqdefault.jpg">
      <div><b>${esc(s.title || 'YouTube video')}</b><div class="note">${s.moments ? s.moments + ' moments' : 'no moments yet'}</div></div>`;
    row.onclick = () => openSource(out, s, 0);
    box.append(row);
  }
}

// other clips of the same move, from someone else first. tap again to hide
async function moreLike(body, h) {
  await clipList(body, 'like', '/api/like/' + encodeURIComponent(h.id) + '?' + new URLSearchParams({source: srcValue()}),
    'Similar clips', list => ({items: list, missing: 'nothing else like this'}));
}

// the other side of a clip: a lesson's move in real matches, or a match moment's move in a lesson
async function otherSide(body, h, head) {
  await clipList(body, 'pair', '/api/pair/' + encodeURIComponent(h.id) + '?' + new URLSearchParams({source: srcValue()}), head,
    r => ({items: r.items, missing: r.missing, compareWith: h,
      about: [r.moves.slice(0, 2).join(' and '), r.position && 'from ' + r.position].filter(Boolean).join(' ')}));
}

async function clipList(body, kind, url, head, shape) {
  const lists = body.querySelectorAll('.likeList');
  const mine = body.querySelector('.likeList.' + kind);
  lists.forEach(l => l.remove());
  if (mine) return;
  const box = div('likeList ' + kind);
  box.append(div('note', 'looking...'));
  body.append(box);
  let got;
  try { got = shape(await (await api(url)).json()); }
  catch (x) { box.innerHTML = ''; box.append(div('err', x.message)); return; }
  box.innerHTML = '';
  if (got.about) head += ': ' + got.about;
  if (!got.items.length) { box.append(div('note', got.missing || 'nothing found')); return; }
  box.append(div('note sectionHead', head));
  const list = got.items;
  for (const x of list) {
    const row = div('likeRow');
    row.append(thumbImg(x));
    const text = div('likeText');
    text.innerHTML = `<b>${esc(x.title ? cap(x.title) : x.chapter || x.video)}</b><span class="note">${x.example ? esc((x.text || '').slice(0, 100)) + ((x.text || '').length > 100 ? '...' : '') : esc(x.course) + ', ' + stamp(x.start)}</span>
      ${x.why ? `<span class="exTags">${esc(x.why)}</span>` : ''}`;
    row.append(text);
    if (!x.youtube && x.outside) text.insertAdjacentHTML('beforeend', watchOn(x.outside));
    const tools = div('likeTools');
    if (x.example && x.youtube && String(x.id).startsWith('x')) tools.append(toFolder(x.id));
    if (got.compareWith && (x.youtube || !x.example)) {
      const b = Object.assign(document.createElement('button'), {className: 'chip sideBtn', textContent: 'Side by side'});
      b.onclick = e => { e.stopPropagation(); sideBySide(got.compareWith, x).catch(fail); };
      tools.append(b);
    }
    if (tools.childElementCount) text.append(tools);
    row.onclick = e => {
      if (e.target.closest('a')) return;
      if (x.youtube || !x.example) play(x);
      else if (x.match) showMatch(x.match, x.start).catch(fail);
      else if (x.outside) window.open(x.outside.url, '_blank', 'noopener');
    };
    box.append(row);
  }
}

// a lesson next to a match, each with its own replay. starting one pauses the other, so on a phone
// (where they stack) only one plays at a time
async function sideBySide(a, b) {
  const lesson = a.example ? b : a, match = a.example ? a : b;
  const box = add(div('bot compareBox'));
  const panes = [];
  for (const [label, hit] of [['Lesson', lesson], ['In competition', match]]) {
    const pane = div('comparePane'), media = div('compareMedia'), head = div('compareHead');
    head.innerHTML = `<span class="exKind">${label}</span><b>${esc(hit.chapter || (hit.title ? cap(hit.title) : hit.video))}</b>
      <span class="note">${esc(hit.example ? matchLine(hit.game || {}) || stamp(hit.start) : hit.course + ', ' + stamp(hit.start))}</span>`;
    const again = Object.assign(document.createElement('button'), {className: 'chip', textContent: 'Replay'});
    pane.append(head, media, again);
    box.append(pane);
    panes.push({hit, media, again});
  }
  box.scrollIntoView({block: 'start'});
  const pauseOthers = me => panes.forEach(p => p !== me && p.pause?.());
  for (const p of panes) {
    const from = Math.max(0, p.hit.start - leadIn);
    if (p.hit.youtube) {
      await ytApi();
      const spot = div('');
      p.media.append(spot);
      const yt = new YT.Player(spot, {videoId: p.hit.youtube, host: 'https://www.youtube-nocookie.com',
        playerVars: {start: Math.floor(from), playsinline: 1, rel: 0},
        events: {onStateChange: e => { if (e.data === 1) pauseOthers(p); }}});
      p.pause = () => yt.pauseVideo?.();
      p.again.onclick = () => { pauseOthers(p); yt.seekTo(from, true); yt.playVideo(); };
    } else {
      const v = document.createElement('video');
      v.controls = true; v.playsInline = true; v.preload = 'metadata';
      p.media.append(v);
      loadClip(v, p.hit, undefined, false);
      v.onplay = () => pauseOthers(p);
      p.pause = () => v.pause();
      p.again.onclick = () => {
        pauseOthers(p);
        if (DIRECT.includes(p.hit.type)) { v.currentTime = from; v.play().catch(() => {}); } else loadClip(v, p.hit);
      };
    }
  }
}

// where a video plays when it isnt on YouTube: the site, the time to skip to and whether it costs money.
// the server cleans the link, so only the public page goes out
function watchOn(o, extra) {
  const when = extra || (o.at ? 'skip to ' + stamp(o.at) : '');
  return `<div class="watchOn"><a href="${esc(o.url)}" target="_blank" rel="noopener noreferrer">Watch on ${esc(o.provider)}</a>${when ? `<span>${esc(when)}</span>` : ''}${o.paid ? '<span class="paid">needs a subscription or purchase</span>' : ''}</div>`;
}

// a whole match: the video from the start, and every clip in it in order. tap one to jump there
async function showMatch(id, at) {
  const m = await (await api('/api/matches/' + encodeURIComponent(id))).json();
  closePlayer();
  const bot = add(div('bot'));
  const page = div('matchPage');
  const [p1, p2] = m.player1 && m.player2 ? [m.player1, m.player2] : (m.title.split(/\s+vs\.?\s+/i).length === 2 ? m.title.split(/\s+vs\.?\s+/i) : [m.title, '']);
  const who = p2 ? `${personLink(p1)} vs ${personLink(p2)}` : esc(m.title);
  page.innerHTML = `<div class="sourceHead"><b>${who}</b><a class="open" href="${esc(m.url)}" target="_blank" rel="noopener">OutlierDB</a></div>
    ${matchLine(m) ? `<div class="exGame">${[m.event ? `<button class="link eventLink">${esc(m.event)}</button>` : '',
      ...[(m.date || '').slice(0, 4), m.gi, m.result].filter(Boolean).map(esc)].filter(Boolean).join(', ')}</div>` : ''}`;
  page.querySelectorAll('.personLink').forEach(b => b.onclick = () => showAthlete(b.dataset.name).catch(err => add(div('err', 'that didnt work: ' + err.message))));
  page.querySelector('.eventLink')?.addEventListener('click', () => showEvent(m.event).catch(err => add(div('err', 'that didnt work: ' + err.message))));
  bot.append(page);
  let p = null;
  if (m.youtube) {
    const media = div('sourceMedia'), spot = div('');
    media.append(spot); page.append(media);
    await ytApi();
    p = new YT.Player(spot, {videoId: m.youtube, host: 'https://www.youtube-nocookie.com',
      playerVars: {start: Math.max(0, Math.floor((at ?? m.clips[0]?.start ?? 0) - leadIn)), playsinline: 1, rel: 0}});
  } else if (m.outside) {
    // not on YouTube, so it plays where it lives
    page.append(Object.assign(div(''), {innerHTML: watchOn(m.outside, m.clips.length ? 'look for the times below' : '')}));
  }
  // the exchange around a moment: step back to the setup or on to the reaction, inside this match only
  const timed = m.clips.filter(c => c.start !== null);
  let cur = Math.max(0, timed.findIndex(c => c.start === at));
  const steps = div('exchange');
  const list = div('momentList');
  list.append(div('note', m.clips.length ? `${m.clips.length} ${m.clips.length === 1 ? 'clip' : 'clips'} in this match` : 'No clips in this match yet.'));
  const rows = new Map();
  const go = (i, playIt = true) => {
    if (i < 0 || i >= timed.length) return;
    cur = i;
    const c = timed[i];
    list.querySelectorAll('.here').forEach(x => x.classList.remove('here'));
    rows.get(c)?.classList.add('here');
    if (p && playIt) { p.seekTo(Math.max(0, c.start - leadIn), true); p.playVideo(); }
    const short = x => x ? `${stamp(x.start)} ${(x.text || '').slice(0, 70)}${(x.text || '').length > 70 ? '...' : ''}` : '';
    steps.innerHTML = `<button class="chip back"${i ? '' : ' disabled'}>Step back</button>
      <span class="stepNow"><b>${stamp(c.start)}</b> ${i + 1} of ${timed.length}</span>
      <button class="chip fwd"${i < timed.length - 1 ? '' : ' disabled'}>Step forward</button>
      ${timed[i - 1] ? `<div class="stepSide note">Setup: ${esc(short(timed[i - 1]))}</div>` : ''}
      ${timed[i + 1] ? `<div class="stepSide note">Reaction: ${esc(short(timed[i + 1]))}</div>` : ''}`;
    steps.querySelector('.back').onclick = () => go(cur - 1);
    steps.querySelector('.fwd').onclick = () => go(cur + 1);
  };
  for (const c of m.clips) {
    const row = div('momentRow');
    rows.set(c, row);
    row.innerHTML = `<button class="link go"${p || c.start !== null ? '' : ' disabled'}>${c.start === null ? '--' : stamp(c.start)}</button>
      <span class="momentText">${esc(c.text || 'no note')}${c.tags.length ? `<span class="exTags">${esc(c.tags.slice(0, 5).map(t => '#' + t).join(' '))}</span>` : ''}</span>`;
    if (c.start !== null) row.querySelector('.go').onclick = () => go(timed.indexOf(c));
    list.append(row);
  }
  if (timed.length > 1) page.append(steps);
  page.append(list);
  if (timed.length) go(cur, false);
  bot.scrollIntoView({block: 'start'});
}

const personLink = name => `<button class="link personLink" data-name="${esc(name.trim())}">${esc(name.trim())}</button>`;
const fail = err => add(div('err', 'that didnt work: ' + err.message));

// one row per match: when, who against, and where. tap to open it
function matchRows(list, opponentOnly) {
  const box = div('matchRows');
  for (const g of list) {
    const row = document.createElement('button');
    row.className = 'matchRow';
    const title = opponentOnly ? 'vs ' + (g.opponent || 'unknown') : g.title;
    row.innerHTML = `<span class="mrDate">${esc((g.date || '').slice(0, 7) || '--')}</span><span class="mrTitle">${esc(title)}</span>
      <span class="mrMeta">${esc([opponentOnly ? g.event : '', g.gi, g.clips !== undefined ? plural(g.clips, 'clip') : ''].filter(Boolean).join(', '))}</span>`;
    row.onclick = () => showMatch(g.id).catch(fail);
    box.append(row);
  }
  return box;
}

// clips as a short list. a YouTube one plays, others open their match
function clipRows(list, max = 20) {
  const box = div('momentList');
  const draw = upto => {
    box.innerHTML = '';
    for (const h of list.slice(0, upto)) {
      const row = div('momentRow');
      row.innerHTML = `<button class="link go">${stamp(h.start)}</button><span class="momentText">${esc(h.text || 'no note')}
        <span class="exTags">${esc(h.game?.title || h.video)}</span></span>`;
      row.querySelector('.go').onclick = () => h.youtube ? play(h) : showMatch(h.match, h.start).catch(fail);
      box.append(row);
    }
    if (list.length > upto) {
      const more = Object.assign(document.createElement('button'), {className: 'link', textContent: `Show ${Math.min(max, list.length - upto)} more`});
      more.onclick = () => draw(upto + max);
      box.append(more);
    }
  };
  draw(max);
  return box;
}

// an athlete: every match on either side, the clips where they do the move, and the ones where its not clear who does
async function showAthlete(name) {
  const a = await (await api('/api/athletes/' + encodeURIComponent(name))).json();
  const bot = add(div('bot'));
  const page = div('matchPage');
  page.innerHTML = `<div class="sourceHead"><b>${esc(a.name)}</b><span class="note">${a.matches.length} ${a.matches.length === 1 ? 'match' : 'matches'}</span></div>
    ${a.spellings.length > 1 ? `<div class="exGame">also spelled ${esc(a.spellings.filter(x => x !== a.name).join(', '))}</div>` : ''}`;
  page.append(div('note sectionHead', 'Matches'), matchRows(a.matches, true));
  page.append(div('note sectionHead', `${a.name.split(' ')[0]} doing it, ${a.doing.length} clips`));
  page.append(a.doing.length ? clipRows(a.doing) : div('note', 'none where its clear'));
  if (a.unclear.length) {
    const more = document.createElement('details');
    more.className = 'unclear';
    more.innerHTML = `<summary class="note">${a.unclear.length} clips where its not clear who does it</summary>`;
    more.append(clipRows(a.unclear));
    page.append(more);
  }
  bot.append(page);
  bot.scrollIntoView({block: 'start'});
}

async function showEvent(name) {
  const e = await (await api('/api/events/' + encodeURIComponent(name))).json();
  const bot = add(div('bot'));
  const page = div('matchPage');
  page.innerHTML = `<div class="sourceHead"><b>${esc(e.name)}</b><span class="note">${e.matches.length} matches</span></div>`;
  page.append(matchRows(e.matches, false));
  bot.append(page);
  bot.scrollIntoView({block: 'start'});
}

// look up an athlete or event by name. close spellings count
async function showPeople() {
  const bot = add(div('bot'));
  const f = document.createElement('form');
  f.className = 'linkForm';
  f.innerHTML = `<input name="q" autocomplete="off" placeholder="an athlete or event, like Ruotolo or WNO" required><button class="primary">Find</button>`;
  const out = div('peopleOut');
  f.onsubmit = async e => {
    e.preventDefault();
    const r = await (await api('/api/people/find?' + new URLSearchParams({q: f.q.value.trim()}))).json();
    out.innerHTML = '';
    if (!r.athletes.length && !r.events.length) { out.append(div('note', 'nobody by that name')); return; }
    for (const [list, open, label] of [[r.events, showEvent, 'event'], [r.athletes, showAthlete, '']]) {
      for (const x of list) {
        const row = document.createElement('button');
        row.className = 'matchRow';
        row.innerHTML = `<span class="mrTitle">${esc(x.name)}</span><span class="mrMeta">${label ? label + ', ' : ''}${x.matches} ${x.matches === 1 ? 'match' : 'matches'}</span>`;
        row.onclick = () => open(x.name).catch(fail);
        out.append(row);
      }
    }
  };
  bot.append(f, out);
  bot.scrollIntoView({block: 'start'});
  f.q.focus();
}

// both athletes, event, date, gi or no gi and the result, for a video of a match. blanks mean not known
function drawMatch(box, src) {
  const line = [src.player1 && src.player2 ? src.player1 + ' vs ' + src.player2 : '', matchLine(src)].filter(Boolean).join(', ');
  box.innerHTML = `<summary>Match details${line ? `<span class="note">${esc(line)}</span>` : '<span class="note">not filled in</span>'}</summary>
    <form class="matchForm">
      <label>Athlete<input name="player1" autocomplete="off"></label>
      <label>Opponent<input name="player2" autocomplete="off"></label>
      <label>Event<input name="event" autocomplete="off" placeholder="like ADCC"></label>
      <label>Date<input name="date" type="date"></label>
      <label>Gi<select name="gi"><option value="">not sure</option><option value="gi">gi</option><option value="no gi">no gi</option></select></label>
      <label>Result<input name="result" autocomplete="off" placeholder="like Kade by points"></label>
      <div class="actions"><button class="primary">Save details</button><span class="note saved"></span></div>
    </form>`;
  const f = box.querySelector('form');
  for (const k of ['player1', 'player2', 'event', 'date', 'gi', 'result']) f[k].value = src[k] || '';
  f.onsubmit = async e => {
    e.preventDefault();
    const body = Object.fromEntries(['player1', 'player2', 'event', 'date', 'gi', 'result'].map(k => [k, f[k].value]));
    try {
      const got = await (await post(`/api/sources/${src.id}/match`, body)).json();
      Object.assign(src, got);
      const open = box.open; drawMatch(box, src); box.open = open;
      box.querySelector('.saved').textContent = 'saved';
    } catch (x) { f.querySelector('.saved').textContent = x.message; }
  };
}

// YouTube's own player API, so marking a moment can read the time you're at
let ytApiLoad;
const ytApi = () => ytApiLoad ||= new Promise(ok => {
  window.onYouTubeIframeAPIReady = ok;
  document.head.append(Object.assign(document.createElement('script'), {src: 'https://www.youtube.com/iframe_api'}));
});
const post = (path, body) => api(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body || {})});
const tenths = t => stamp(Math.floor(t)) + '.' + Math.floor((t % 1) * 10);

async function openSource(box, src, at) {
  box.innerHTML = '';
  const head = div('sourceHead');
  head.innerHTML = `<b>${esc(src.title || 'YouTube video')}</b>
    <a class="open" href="https://www.youtube.com/watch?v=${encodeURIComponent(src.key)}" target="_blank" rel="noopener">YouTube</a>`;
  const media = div('sourceMedia'), spot = div('');
  media.append(spot);
  const mark = div('marker'), list = div('momentList'), game = document.createElement('details');
  game.className = 'matchInfo';
  box.append(head, media, mark, list, game);
  // the whole record, so the match details are there however the video was opened
  api('/api/sources/' + src.id).then(r => r.json()).then(full => drawMatch(game, Object.assign(src, full))).catch(() => {});
  box.scrollIntoView({block: 'start'});
  await ytApi();
  const p = new YT.Player(spot, {videoId: src.key, host: 'https://www.youtube-nocookie.com',
    playerVars: {start: Math.floor(at || 0), playsinline: 1, rel: 0}});
  const now = () => p.getCurrentTime?.() || 0;
  // the moment being made or changed
  const blank = () => ({start: null, end: null, note: '', tags: '', id: null, from_pos: '', moves: [], reaction: null, to_pos: '', result: ''});
  let cur = blank(), stopAt = null, positions = [];
  setInterval(() => { if (stopAt !== null && now() >= stopAt) { p.pauseVideo(); stopAt = null; } }, 200);
  const draw = () => {
    const bad = cur.start !== null && cur.end !== null && cur.end <= cur.start;
    mark.innerHTML = `<div class="markRow"><button class="markStart">Mark start</button>
        <span class="markTime">${cur.start === null ? '--' : tenths(cur.start)}</span>
        <button class="nudge" data-k="start" data-d="-1">-1s</button><button class="nudge" data-k="start" data-d="1">+1s</button></div>
      <div class="markRow"><button class="markEnd">Mark end</button>
        <span class="markTime">${cur.end === null ? '--' : tenths(cur.end)}</span>
        <button class="nudge" data-k="end" data-d="-1">-1s</button><button class="nudge" data-k="end" data-d="1">+1s</button></div>
      ${bad ? '<div class="err">the end has to come after the start</div>' : ''}
      <textarea class="momentNote" rows="2" placeholder="what happens here, like: foot sweep off the underhook">${esc(cur.note)}</textarea>
      <input class="momentTags" autocomplete="off" placeholder="tags, like: standing, foot sweep" value="${esc(cur.tags || '')}">
      <details class="moreTags"${cur.from_pos || cur.moves.length || cur.reaction || cur.to_pos || cur.result ? ' open' : ''}>
        <summary>Positions, moves and result</summary>
        <label>Starts in <select class="fromPos">${posOpts(cur.from_pos)}</select></label>
        <label>Moves <input class="movesIn" autocomplete="off" placeholder="like: juji gatame, kimura" value="${esc(cur.moves.map(m => m.said || m.name).join(', '))}"></label>
        <label>They react with <input class="reactionIn" autocomplete="off" placeholder="like: whizzer" value="${esc(cur.reaction ? cur.reaction.said || cur.reaction.name : '')}"></label>
        <label>Ends in <select class="toPos">${posOpts(cur.to_pos)}</select></label>
        <div class="resultPick">${[['', 'Not sure'], ['attempt', 'Attempt'], ['finish', 'Finish']].map(([v, t]) =>
          `<button class="chip${cur.result === v ? ' on' : ''}" data-r="${v}">${t}</button>`).join('')}</div>
      </details>
      <div class="actions"><button class="preview"${cur.start === null || cur.end === null || bad ? ' disabled' : ''}>Preview</button>
        <button class="primary saveMoment"${cur.start === null || cur.end === null || bad ? ' disabled' : ''}>${cur.id ? 'Save changes' : 'Save moment'}</button>
        ${cur.id || cur.start !== null ? '<button class="link cancel">Cancel</button>' : ''}</div>`;
    mark.querySelector('.markStart').onclick = () => { cur.start = Math.round(now() * 10) / 10; draw(); };
    mark.querySelector('.markEnd').onclick = () => { cur.end = Math.round(now() * 10) / 10; draw(); };
    mark.querySelectorAll('.nudge').forEach(b => b.onclick = () => {
      const k = b.dataset.k;
      cur[k] = Math.max(0, Math.round(((cur[k] ?? now()) + +b.dataset.d) * 10) / 10);
      p.seekTo(cur[k], true);
      draw();
    });
    const note = mark.querySelector('.momentNote');
    note.oninput = () => cur.note = note.value;
    const tags = mark.querySelector('.momentTags');
    tags.oninput = () => cur.tags = tags.value;
    mark.querySelector('.fromPos').onchange = e => cur.from_pos = e.target.value;
    mark.querySelector('.toPos').onchange = e => cur.to_pos = e.target.value;
    mark.querySelector('.movesIn').oninput = e => cur.moves = e.target.value.split(',').map(x => x.trim()).filter(Boolean).map(x => ({said: x}));
    mark.querySelector('.reactionIn').oninput = e => cur.reaction = e.target.value.trim() ? {said: e.target.value.trim()} : null;
    mark.querySelectorAll('.resultPick .chip').forEach(b => b.onclick = () => {
      cur.result = b.dataset.r;
      mark.querySelectorAll('.resultPick .chip').forEach(x => x.classList.toggle('on', x === b));
    });
    mark.querySelector('.preview').onclick = () => { p.seekTo(cur.start, true); p.playVideo(); stopAt = cur.end; };
    mark.querySelector('.cancel')?.addEventListener('click', () => { cur = blank(); draw(); });
    mark.querySelector('.saveMoment').onclick = async () => {
      try {
        const body = {start: cur.start, end: cur.end, note: cur.note, tags: cur.tags || '', from_pos: cur.from_pos || '',
          to_pos: cur.to_pos || '', result: cur.result || '', moves: cur.moves.map(m => m.said || m.name),
          reaction: cur.reaction ? cur.reaction.said || cur.reaction.name : ''};
        await (cur.id ? post('/api/moments/' + cur.id, body) : post(`/api/sources/${src.id}/moments`, body));
        cur = blank();
        draw(); drawList();
      } catch (x) { mark.append(div('err', x.message)); }
    };
  };
  const posOpts = v => ['<option value="">not sure</option>', ...positions.map(p => `<option${p === v ? ' selected' : ''}>${esc(p)}</option>`)].join('');
  const drawList = async () => {
    const [full, folders] = await Promise.all([api('/api/sources/' + src.id).then(r => r.json()), api('/api/folders').then(r => r.json())]);
    if (!positions.length && full.positions) { positions = full.positions; draw(); }
    list.innerHTML = '';
    if (!full.moments.length) { list.append(div('note', 'No moments yet. Play it, then mark where something happens.')); return; }
    list.append(div('note', full.moments.length + (full.moments.length === 1 ? ' moment' : ' moments')));
    for (const m of full.moments) {
      const row = div('momentRow');
      row.innerHTML = `<button class="link go">${tenths(m.start)} to ${tenths(m.end)}</button>
        <span class="momentText">${esc(m.note || (detailLine(m) ? '' : 'no note'))}${detailLine(m) ? `<span class="detailLine">${esc(detailLine(m))}</span>` : ''}${m.tags ? `<span class="exTags">${esc(m.tags)}</span>` : ''}</span>
        <button class="link edit">Edit</button><button class="link del">Delete</button>
        <select class="toFolder"><option value="">Add to folder</option></select>`;
      const logAt = div('momentLog');
      row.append(logAt);
      logButton(logAt, m.id, logAt);
      row.append(voiceBox(m.id, async text => {
        await post('/api/moments/' + m.id, {note: (m.note ? m.note + ' ' : '') + text});
        drawList();
      }));
      row.querySelector('.go').onclick = () => { p.seekTo(m.start, true); p.playVideo(); stopAt = m.end; };
      row.querySelector('.edit').onclick = () => { cur = {...m}; p.seekTo(m.start, true); draw(); mark.scrollIntoView({block: 'center'}); };
      row.querySelector('.del').onclick = async () => { await post('/api/moments/' + m.id + '/delete'); drawList(); };
      const pick = row.querySelector('.toFolder');
      for (const f of folders) pick.append(new Option(f.name, f.id));
      pick.append(new Option('New folder...', 'new'));
      pick.onchange = async () => {
        let id = pick.value;
        if (id === 'new') {
          const name = prompt('Name the folder');
          if (!name || !name.trim()) { pick.value = ''; return; }
          id = (await post('/api/folders', {name: name.trim()}).then(r => r.json())).id;
        }
        if (!id) return;
        await post(`/api/folders/${id}/items`, {item: m.id});
        drawList();
      };
      list.append(row);
    }
  };
  draw(); drawList();
}

document.addEventListener('click', e => {
  const idea = e.target.closest('.idea');
  if (idea) { $('#q').value = idea.textContent; setMode('ask'); send(ask); }
  if (e.target.id === 'peopleBtn') showPeople().catch(fail);
  if (e.target.id === 'fixBtn') showFixes().catch(fail);
  if (e.target.id === 'logBtn') showLog().catch(fail);
  if (e.target.id === 'togetherBtn') showTogether().catch(fail);
  if (e.target.id === 'linkBtn') showLinks().catch(err => add(div('err', 'that didnt work: ' + err.message)));
  if (e.target.id === 'compareBtn') showCompare().catch(err => add(div('err', 'that didnt work: ' + err.message)));
});

const HOME = $('#inner').innerHTML;

// a study plan: the clips in order, each with why it's there, and Play all to go through them
function renderPlan(box, plan, replace) {
  const d = div('plan');
  const mins = Math.round(plan.steps.reduce((t, s) => t + s.end - s.start, 0) / 60);
  const head = div('planHead');
  head.innerHTML = `<div><b>${esc(plan.title)}</b><div class="note">${plural(plan.steps.length, 'clip')}, about ${plural(mins, 'minute')}</div></div>`;
  const all = Object.assign(document.createElement('button'), {className: 'primary', textContent: 'Play all'});
  all.onclick = () => { queue = {steps: plan.steps, i: 0}; playStep(0); };
  head.append(all);
  d.append(head);
  plan.steps.forEach((st, i) => {
    if (st.example && !plan.steps[i - 1]?.example) d.append(div('note sectionHead planPart', 'Live examples'));
    const row = div('step'), img = thumbImg(st);
    img.onclick = () => { queue = {steps: plan.steps, i}; playStep(i); };
    row.append(div('stepN', String(i + 1)), img);
    const body = div('stepBody');
    body.innerHTML = `<b>${esc(st.title)}</b><div>${esc(st.why)}</div>
      <div class="note">${esc(st.example ? (st.game ? matchLine(st.game) + ', ' : '') + stamp(st.start) : st.course + ', ' + stamp(st.start))}</div>`;
    if (plan.id) {
      const swap = Object.assign(document.createElement('button'), {className: 'link swap', textContent: 'Swap'});
      swap.onclick = async () => {
        swap.disabled = true;
        try { renderPlan(box, await (await api(`/api/plans/${plan.id}/steps/${i}/swap`, {method: 'POST'})).json(), d); }
        catch (x) { swap.replaceWith(div('note', x.message)); }
      };
      body.append(swap);
    }
    row.append(body);
    d.append(row);
  });
  if (plan.drill) {
    const drill = div('drill');
    drill.innerHTML = `<span class="exKind">Drill</span><div>${esc(plan.drill)}</div>`;
    d.append(drill);
  }
  if (replace) replace.replaceWith(d); else box.append(d);
}

async function makePlan(q) {
  add(div('me', 'Plan: ' + q));
  const bot = add(div('bot'));
  const steps = div('steps'), box = div('answer', 'thinking...');
  bot.append(steps, box);
  const r = await api('/api/plans', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({topic: q, only: $('#only').value.trim(), source: srcValue()})});
  await lines(r, e => {
    if (e.status) { steps.append(div('', e.status)); }
    if (e.error) box.innerHTML = '<span class="err">' + esc(e.error) + '</span>';
    if (e.plan) { box.remove(); renderPlan(bot, e.plan); }
    $('#log').scrollTop = $('#log').scrollHeight;
  });
}

async function openPlan(id) {
  const plan = await (await api('/api/plans/' + id)).json();
  const bot = add(div('bot'));
  renderPlan(bot, plan);
  bot.scrollIntoView({block: 'start'});
}

async function search(q) {
  add(div('me', q));
  const bot = add(div('bot'));
  const t0 = performance.now();
  const [hits, words] = await Promise.all([
    api('/api/search?' + new URLSearchParams({q, only: $('#only').value.trim(), source: srcValue()})).then(r => r.json()),
    markWords(q)]);
  const count = div('note', hits.length ? `${hits.length} spots in ${Math.round(performance.now() - t0)} ms` : 'Nothing in your videos for this' + (srcValue() ? ' with these filters' : ''));
  bot.append(count, clipCards(hits, words, false));
  await myMoments(bot, q, count);
  await examples(bot, q);
}

function clipsSection(bot, hits, words) {
  const t = document.createElement('button');
  t.className = 'toggle';
  const cards = clipCards(hits, words, true);
  cards.hidden = true;
  const label = () => t.textContent = (cards.hidden ? 'Show the ' : 'Hide the ') + plural(hits.length, 'clip');
  label();
  t.onclick = () => { cards.hidden = !cards.hidden; label(); };
  bot.append(t, cards);
  return {cards, open() { cards.hidden = false; label(); }};
}

// answer text with **bold** and [n] turned into clickable clip numbers
function renderAnswer(text, hits) {
  let html = esc(text.replace(/<think>[\s\S]*?<\/think>\s*/g, '').trimStart());
  html = html.replace(/\*\*(.+?)\*\*/g, '<b>$1</b>');
  return html.replace(/\[(\d+(?:\s*,\s*\d+)*)\]/g, (m, nums) => nums.split(/\s*,\s*/).map(n =>
    +n >= 1 && +n <= hits.length
      ? `<span class="cite" data-n="${n}" title="${esc(hits[n-1].course + ' / ' + hits[n-1].video + ' at ' + stamp(hits[n-1].start))}">${n}</span>`
      : m).join(''));
}

function describeStep(e) {
  const a = e.args || {};
  if (e.tool === 'search_matches') return 'checked competition footage' + (a.athlete ? ' for ' + a.athlete : '');
  if (e.tool === 'search_clips') return 'searched for ' + (a.query || '') + (a.instructor ? ' in ' + a.instructor : '');
  if (e.tool === 'read_more') return 'read more of clip ' + a.clip;
  if (e.tool === 'list_courses') return 'looked at the courses' + (a.instructor ? ' for ' + a.instructor : '');
  return e.tool;
}

// reads a stream of JSON lines, calling fn for each one
async function lines(r, fn) {
  const reader = r.body.getReader(), dec = new TextDecoder();
  let buf = '';
  for (;;) {
    const {value, done} = await reader.read();
    if (done) break;
    buf += dec.decode(value, {stream: true});
    let i;
    while ((i = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, i); buf = buf.slice(i + 1);
      if (line.trim()) fn(JSON.parse(line));
    }
  }
}

function watchList(bot, hits) {
  for (const [label, include] of [['Lesson', h => h.lesson], ['In competition', h => h.example]]) {
    const group = div('watchList');
    hits.forEach((hit, i) => {
      if (!include(hit)) return;
      const btn = document.createElement('button');
      btn.append(div('num', String(i + 1)), div('watchTitle', hit.chapter || hit.video),
        div('watchTime', '▶ ' + stamp(hit.start)));
      btn.onclick = () => play(hit);
      group.append(btn);
    });
    if (group.childElementCount) bot.append(div('exHead', label), group);
  }
}

async function ask(q) {
  add(div('me', q));
  const bot = add(div('bot'));
  const steps = div('steps'), box = div('answer', 'thinking...');
  bot.append(steps, box);
  let text = '', hits = [], failed = false, checkedMatches = false;
  const r = await api('/api/chat', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({q, history, only: $('#only').value.trim(), source: srcValue()})});
  await lines(r, e => {
    if (e.tool === 'search_matches') checkedMatches = true;
    if (e.tool) { steps.append(div('', describeStep(e))); text = ''; box.textContent = 'thinking...'; }
    if (e.clips) hits = e.clips;
    if (e.text) { text += e.text; box.innerHTML = renderAnswer(text, hits); }
    if (e.error) { failed = true; box.innerHTML = '<span class="err">' + esc(e.error) + '</span>'; }
    $('#log').scrollTop = $('#log').scrollHeight;
  });
  if (!hits.length) return;
  const words = await markWords(q + ' ' + [...steps.children].map(d => d.textContent).join(' '));
  watchList(bot, hits);
  await myMoments(bot, q);
  const clips = clipsSection(bot, hits, words);
  if (!checkedMatches && $('#source').value !== 'mine' && $('#shows').value !== 'lesson') examples(bot, q);
  box.onclick = e => {
    const c = e.target.closest('.cite');
    if (!c) return;
    const hit = hits[+c.dataset.n - 1];
    if (hit.lesson || hit.example) return play(hit);
    clips.open();
    const card = clips.cards.querySelector(`[data-n="${c.dataset.n}"]`);
    $('#log').scrollTop += card.getBoundingClientRect().top - $('#log').getBoundingClientRect().top - 16;
    card.classList.add('flash'); setTimeout(() => card.classList.remove('flash'), 1500);
    play(hits[c.dataset.n - 1]);
  };
  if (!failed && text) history.push({role: 'user', content: q}, {role: 'assistant', content: text.trim()});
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
// Ask, Search or Plan, picked under the box. Enter sends with whichever is on
let mode = 'ask';
function setMode(m) {
  mode = m;
  document.querySelectorAll('.mode').forEach(b => b.classList.toggle('on', b.dataset.mode === m));
  $('#q').placeholder = {ask: 'Ask about any move or position', search: 'Search the clips for...', plan: 'Make a study plan for...'}[m];
}
document.querySelectorAll('.mode').forEach(b => b.onclick = () => { setMode(b.dataset.mode); $('#q').focus(); });
$('#f').onsubmit = e => { e.preventDefault(); send({ask, search, plan: makePlan}[mode]); };
$('#prevStep').onclick = () => queue && playStep(queue.i - 1);
$('#nextStep').onclick = () => queue && playStep(queue.i + 1);
$('#newChat2').onclick = () => $('#newChat').click();
// the title goes back to the main page, the pencil does too and starts typing
function goHome() {
  history = [];
  $('#inner').innerHTML = HOME;
  showHome().catch(() => {});
  showToday().catch(() => {});
  showNew().catch(() => {});
  $('#log').scrollTop = 0;
}
$('#homeBtn').onclick = goHome;
$('#newChat').onclick = () => { goHome(); $('#q').focus(); };

$('#only').onchange = () => showHome().catch(() => {});
// remember which videos to look in
$('#source').value = localStorage.getItem('source') || '';
$('#shows').value = localStorage.getItem('shows') || '';
filtered();
$('#source').onchange = () => { localStorage.setItem('source', $('#source').value); showHome().catch(() => {}); };
$('#shows').onchange = () => { localStorage.setItem('shows', $('#shows').value); showHome().catch(() => {}); };
$('#savedBtn').onclick = () => showSaved().catch(err => add(div('err', 'that didnt work: ' + err.message)));
$('#closePlayer').onclick = closePlayer;
$('#player').onclick = e => { if (e.target.id === 'player') closePlayer(); };
document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('#player').hidden) closePlayer(); });

function showLogin() {
  $('#login').hidden = false;
  $('#password').focus();
}

$('#loginForm').onsubmit = async e => {
  e.preventDefault();
  $('#loginErr').textContent = '';
  try {
    const r = await api('/api/login', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({password: $('#password').value})});
    token = (await r.json()).token;
    localStorage.setItem('bjj_token', token);
    $('#password').value = '';
    $('#login').hidden = true;
    start();
  } catch (err) {
    $('#loginErr').textContent = err.message;
  }
};

// light or dark. it starts out matching the device, and once you flip it that sticks on this device
const deviceDark = matchMedia('(prefers-color-scheme: dark)');
function setTheme(t) {
  if (t) document.documentElement.dataset.theme = t; else delete document.documentElement.dataset.theme;
  try { t ? localStorage.setItem('theme', t) : localStorage.removeItem('theme'); } catch (e) {}
  showTheme();
}
function showTheme() {
  const t = document.documentElement.dataset.theme;
  $('#themeSwitch').setAttribute('aria-checked', String(t ? t === 'dark' : deviceDark.matches));
}
$('#themeSwitch').onclick = () => setTheme($('#themeSwitch').getAttribute('aria-checked') === 'true' ? 'light' : 'dark');
deviceDark.addEventListener('change', showTheme);
showTheme();

$('#logout').onclick = () => {
  token = '';
  localStorage.removeItem('bjj_token');
  showLogin();
};

const start = () => Promise.all([
  fillMatchFilters($('#drawerMatch')).catch(() => {}),
  api('/api/saved').then(r => r.json()).then(list => saved = new Map(list.map(c => [c.id, c.note]))),
  api('/api/voice').then(r => r.json()).then(v => { voices = new Set(v.items); voiceTo = v.to; }).catch(() => {}),
  showHome(),
  showToday(),
  showNew().catch(() => {}),
]);
start().catch(() => {});
