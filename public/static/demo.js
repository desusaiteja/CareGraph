import { LiveCall } from './call.js';
import { drawGraph, esc, getJSON, graphLegend, moodBadge, severityTag } from './common.js';

const $ = id => document.getElementById(id);
const SAMPLE_URL = '/static/sample-call.json';

let roles = [];
let role = null;
let call = null;
let countdown = null;
let sampleRun = 0;  // changes when a sample is stopped, so its playback loop knows

const show = step => {
    for (const id of ['choose', 'call', 'result']) $(`step-${id}`).hidden = id !== step;
    window.scrollTo({ top: 0 });
};
const cueList = cues => cues.map(cue => `<li>${esc(cue)}</li>`).join('');
const firstName = () => role.senior.split(' ')[0];

// ── Choosing ──

async function setUp() {
    const hasSample = await fetch(SAMPLE_URL, { method: 'HEAD' }).then(r => r.ok, () => false);
    const instead = hasSample ? 'You can watch a sample call instead.' : 'The dashboard still shows what a call leads to.';
    try {
        const setup = await getJSON('/api/demo/roles');
        roles = setup.roles;
        $('roles').innerHTML = roles.map(r => `<label class="role"><input type="radio" name="role" value="${esc(r.id)}">
            <span class="role-body"><strong>${esc(r.title)}</strong><span class="who">${esc(r.senior)}</span><span class="sub">${esc(r.blurb)}</span></span></label>`).join('');
        $('live-actions').hidden = !setup.live;
        if (!setup.live) {
            note(setup.reason === 'region'
                ? `Live calls aren't available in your region because of our voice provider's terms. ${instead}`
                : `Live calls are switched off right now. ${instead}`);
        }
    } catch (error) {
        note(`${error.message} Please reload the page.`);
    }
    $('sample-line').hidden = !hasSample;
}

function note(text) {
    $('choose-note').hidden = !text;
    $('choose-note').textContent = text;
}

function updateButtons() {
    const ready = role && $('consent').checked;
    $('talk-btn').disabled = $('type-btn').disabled = !ready;
}

function pickRole(id) {
    role = roles.find(r => r.id === id);
    $('cue-card').hidden = false;
    $('cues').innerHTML = cueList(role.cues);
    updateButtons();
}

// ── Calling ──

async function startCall(withMicrophone) {
    note('');
    $('talk-btn').disabled = $('type-btn').disabled = true;
    call = new LiveCall();  // must happen inside the click, before anything is awaited
    const thisCall = call;
    let ticket;
    openCallScreen('Connecting…');
    try {
        const micReady = withMicrophone && await call.useMicrophone();
        if (withMicrophone && !micReady) $('call-status').dataset.note = "We couldn't use your microphone, so type your replies.";
        $('mute-btn').hidden = !micReady;
        const pass = await getJSON('/api/demo/call', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ role: role.id, voice: new URLSearchParams(location.search).get('voice') }),
        });
        ticket = pass.ticket;
        if (call !== thisCall) return;  // hung up while connecting

        call.addEventListener('connected', () => { setStatus('Connected'); startTimer(pass.max_seconds); });
        call.addEventListener('turns', () => renderTranscript(call.turns));
        call.addEventListener('speaking', ({ detail }) => {
            $('orb').classList.toggle('speaking', detail);
            setStatus(detail ? 'Grace is talking' : micReady ? 'Listening' : 'Your turn');
        });
        call.addEventListener('level', ({ detail }) => $('orb').style.setProperty('--level', detail.toFixed(2)));
        call.addEventListener('ended', ({ detail }) => finish(thisCall, ticket, detail));
        call.connect(pass);
        if (!micReady) $('say-text').focus();
    } catch (error) {
        thisCall.end();
        if (call !== thisCall) return;
        call = null;
        backToStart(error.message);
    }
}

function openCallScreen(status) {
    show('call');
    $('transcript').innerHTML = '';
    $('playing').textContent = `You're ${firstName()}`;
    $('cues-live').innerHTML = cueList(role.cues);
    $('call-timer').textContent = '';
    delete $('call-status').dataset.note;
    $('say-form').hidden = false;
    $('mute-btn').textContent = 'Mute me';
    $('mute-btn').setAttribute('aria-pressed', 'false');
    $('volume-btn').hidden = false;
    $('volume-btn').textContent = 'Silence Grace';
    $('volume-btn').setAttribute('aria-pressed', 'false');
    $('hangup-btn').textContent = 'Hang up';
    setStatus(status);
}

function setStatus(text) {
    const extra = $('call-status').dataset.note;
    $('call-status').textContent = extra ? `${text}. ${extra}` : text;
}

function startTimer(seconds) {
    const endsAt = Date.now() + seconds * 1000;
    const tick = () => {
        const left = Math.max(0, Math.round((endsAt - Date.now()) / 1000));
        $('call-timer').textContent = `${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')} left`;
    };
    clearInterval(countdown);
    tick();
    countdown = setInterval(tick, 1000);
}

const bubble = turn => `<p class="bubble ${turn.role}"><span class="speaker">${turn.role === 'agent' ? 'Grace' : esc(firstName())}</span>${esc(turn.text.trim())}</p>`;

function renderTranscript(turns) {
    const box = $('transcript');
    box.innerHTML = turns.map(bubble).join('');
    box.scrollTop = box.scrollHeight;
}

async function finish(endedCall, ticket, reason) {
    clearInterval(countdown);
    $('orb').classList.remove('speaking');
    if (call !== endedCall) return;
    call = null;
    const turns = mergeTurns(endedCall.turns);
    if (reason === 'failed') return backToStart("The call didn't connect. Please try again.");
    if (!turns.some(t => t.role === 'senior')) return backToStart("We didn't hear you, so there's no check-in to show. Try again, or type your replies.");
    showWorking();
    try {
        const result = await getJSON('/api/demo/result', {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ticket, turns }),
        });
        renderResult(result, turns);
    } catch (error) {
        $('result').innerHTML = `<h1>We couldn't read that call</h1><p class="lead">${esc(error.message)}</p>`;
    }
}

/** Join neighbouring turns by the same speaker and stay inside the server's limits. */
function mergeTurns(turns) {
    const merged = [];
    for (const { role: speaker, text } of turns) {
        const clean = text.trim();
        if (!clean) continue;
        if (merged.at(-1)?.role === speaker) merged.at(-1).text += ` ${clean}`;
        else merged.push({ role: speaker, text: clean });
    }
    let room = 11000;
    return merged.slice(0, 120).map(t => {
        const text = t.text.slice(0, Math.max(0, Math.min(3900, room)));
        room -= text.length;
        return { ...t, text };
    }).filter(t => t.text);
}

function backToStart(message) {
    show('choose');
    note(message);
    updateButtons();
}

// ── Result ──

function showWorking() {
    show('result');
    $('result').innerHTML = '<h1>Reading the call…</h1><p class="lead">Finding symptoms, checking the graph and working out who should know.</p>';
}

function renderResult(result, turns, sample = false) {
    const { checkin, alerts, trace } = result;
    const name = result.senior.split(' ')[0];
    const start = text => esc(text[0].toUpperCase() + text.slice(1));  // for the start of a sentence
    const meds = { true: 'Taken', false: 'Missed' }[checkin.medication_taken] ?? 'Not sure';
    const notified = [...new Map(alerts.flatMap(a => a.notify).map(c => [c.name, c])).values()];
    const links = [
        ...trace.side_effects.map(m => `<li><strong>${start(m.symptom)}</strong> is a known side effect of <strong>${esc(m.medication)}</strong>, which ${esc(name)} takes.</li>`),
        ...Object.entries(Object.groupBy(trace.conditions, c => c.symptom)).map(([symptom, rows]) => `<li><strong>${start(symptom)}</strong> can point to ${rows.map(r => esc(r.condition.toLowerCase())).join(' or ')}.</li>`),
        ...(trace.doctors.length ? [`<li>Doctors who could help: ${[...new Map(trace.doctors.map(d => [d.name, d])).values()].slice(0, 3).map(d => `${esc(d.name)} (${esc(d.specialty.toLowerCase())})`).join(', ')}.</li>`] : []),
    ];
    $('result').innerHTML = `
        ${sample ? '<p class="notice">This is a sample call we recorded, not a live one.</p>' : ''}
        <h1>${esc(name)}'s check-in</h1>
        <p class="lead">${esc(checkin.summary)}</p>
        <div class="stats-row">
            <div class="stat-card"><div class="stat-label">Mood</div>${moodBadge(checkin.mood)}</div>
            <div class="stat-card"><div class="stat-label">Wellness</div><div class="stat-value">${checkin.wellness_score}/10</div></div>
            <div class="stat-card"><div class="stat-label">Medications</div><div class="stat-value">${meds}</div></div>
            <div class="stat-card"><div class="stat-label">Symptoms</div><div>${checkin.symptoms.map(esc).join(', ') || 'None'}</div></div>
        </div>
        <h2 class="section-title">Alerts</h2>
        ${alerts.map(a => `<div class="alert-card ${esc(a.severity)}"><div class="grow">${severityTag(a.severity)} ${esc(a.message)}</div></div>`).join('') || '<p>Nothing to worry about, so no alerts.</p>'}
        ${notified.length ? `<p class="sub">In real use, CareGraph would tell ${notified.map(c => `${esc(c.name)} (${esc(c.relation)})`).join(' and ')}. Nobody is contacted in this demo.</p>` : ''}
        <h2 class="section-title">What changed in the graph</h2>
        ${links.length ? `<ul class="plain-list">${links.join('')}</ul>` : '<p>No symptoms this time, so there are no new health links.</p>'}
        <div id="result-graph" class="graph-container"></div>
        <div class="graph-legend">${graphLegend([...new Set(result.graph.nodes.map(n => n.type))])}<span class="legend-item"><span class="legend-line"></span> From this call</span></div>
        <details><summary>Transcript</summary><div class="transcript">${turns.map(bubble).join('')}</div></details>
        <p class="sub">${result.read_by === 'gemini' ? 'Read by Gemini' : 'Read by our backup rules, because the AI was busy'}. Graph from ${result.graph_source === 'neo4j' ? 'Neo4j' : 'a saved copy'}.
            ${sample ? '' : "We didn't save this call. Reload or leave the page and it's gone."} Not medical advice.</p>`;
    show('result');
    drawGraph($('result-graph'), result.graph);
}

// ── Sample call ──

async function playSample() {
    const run = ++sampleRun;
    note('');
    let sample;
    try {
        sample = await getJSON(SAMPLE_URL);
    } catch (error) {
        return note(error.message);
    }
    const previous = role;
    role = roles.find(r => r.id === sample.role) || { senior: sample.result.senior, cues: [] };
    openCallScreen('Sample call');
    $('say-form').hidden = true;
    $('mute-btn').hidden = true;
    $('hangup-btn').textContent = 'Skip to the result';
    const audio = sample.audio ? new Audio(sample.audio) : null;
    let playing = Boolean(audio);
    if (audio) await audio.play().catch(() => { playing = false; });
    $('volume-btn').onclick = () => {
        if (!audio) return;
        audio.muted = !audio.muted;
        $('volume-btn').textContent = audio.muted ? 'Unsilence Grace' : 'Silence Grace';
    };
    $('volume-btn').hidden = !playing;
    const started = performance.now();
    for (const [i, turn] of sample.turns.entries()) {
        const clock = () => playing ? audio.currentTime : (performance.now() - started) / 1000;
        while (run === sampleRun && clock() < turn.at && !(playing && audio.ended)) await new Promise(r => setTimeout(r, 100));
        if (run !== sampleRun) break;
        renderTranscript(sample.turns.slice(0, i + 1));
        $('orb').classList.toggle('speaking', turn.role === 'agent');
    }
    const lastWait = performance.now() + 6000;
    while (run === sampleRun && (playing ? !audio.ended : performance.now() < lastWait)) await new Promise(r => setTimeout(r, 100));
    audio?.pause();
    $('orb').classList.remove('speaking');
    $('volume-btn').onclick = null;
    renderResult(sample.result, sample.turns, true);
    if (previous) role = previous;
}

// ── Events ──

$('roles').addEventListener('change', event => pickRole(event.target.value));
$('consent').addEventListener('change', updateButtons);
$('talk-btn').addEventListener('click', () => startCall(true));
$('type-btn').addEventListener('click', () => startCall(false));
$('sample-btn').addEventListener('click', playSample);
$('hangup-btn').addEventListener('click', () => {
    if (!call) { sampleRun += 1; return; }
    const hungUp = call;
    if (!hungUp.turns.length) { call = null; hungUp.end(); return backToStart(''); }
    hungUp.end();
});
$('mute-btn').addEventListener('click', () => {
    const muted = $('mute-btn').getAttribute('aria-pressed') !== 'true';
    $('mute-btn').setAttribute('aria-pressed', muted);
    $('mute-btn').textContent = muted ? 'Unmute me' : 'Mute me';
    call?.setMuted(muted);
});
$('volume-btn').addEventListener('click', () => {
    if (!call) return;
    const silent = $('volume-btn').getAttribute('aria-pressed') !== 'true';
    $('volume-btn').setAttribute('aria-pressed', silent);
    $('volume-btn').textContent = silent ? 'Unsilence Grace' : 'Silence Grace';
    call.setVolume(!silent);
});
$('say-form').addEventListener('submit', event => {
    event.preventDefault();
    const text = $('say-text').value.trim();
    if (!text || !call) return;
    call.say(text);
    $('say-text').value = '';
});
$('again-btn').addEventListener('click', () => {
    $('result').innerHTML = '';  // nothing from the last call is kept
    backToStart('');
});
window.addEventListener('pagehide', () => { const open = call; call = null; open?.end(); });

setUp();
