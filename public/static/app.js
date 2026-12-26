import { drawGraph, esc, getJSON, graphLegend, severityTag } from './common.js';

const $ = id => document.getElementById(id);
const PAGES = ['seniors', 'alerts', 'graph', 'reasoning', 'insights'];
const AVATARS = ['blue', 'green', 'orange', 'pink', 'teal'];
const DEFAULT_SENIOR = 'Dorothy Williams';

let current = '';  // phone of the selected senior, shared by every page
let graphKind = 'care-network';
let insightKind = 'care-plan';

const forSenior = (path, phone = current) => getJSON(`/api/${path}/${encodeURIComponent(phone)}`);
const errorBox = error => `<p class="empty-state">${esc(error.message)} Please try again in a moment.</p>`;

/** Load into an element, ignoring answers that arrive after a newer request. */
const latest = new WeakMap();
async function load(element, work, render) {
    const ticket = Symbol('request');
    latest.set(element, ticket);
    element.innerHTML = '<p class="empty-state">Loading…</p>';
    try {
        const data = await work();
        if (latest.get(element) === ticket) render(data);
    } catch (error) {
        console.error(error);
        if (latest.get(element) === ticket) element.innerHTML = errorBox(error);
    }
}

// ── Pages ──

function showPage() {
    const page = PAGES.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'seniors';
    for (const id of PAGES) $(`page-${id}`).classList.toggle('active', id === page);
    for (const link of document.querySelectorAll('.sidebar-item')) {
        const active = link.getAttribute('href') === `#${page}`;
        link.classList.toggle('active', active);
        if (active) link.setAttribute('aria-current', 'page'); else link.removeAttribute('aria-current');
    }
    if (!current) return;
    if (page === 'graph') showGraph();
    if (page === 'insights') showInsight();
}

function selectSenior(phone) {
    current = phone;
    for (const select of document.querySelectorAll('.senior-select')) select.value = phone;
    $('reasoning-steps').innerHTML = '';
    showPage();
}

// ── Seniors and alerts ──

async function loadOverview() {
    try {
        const [seniors, checkins, alerts, stats] = await Promise.all([
            getJSON('/api/seniors'), getJSON('/api/checkins/latest'), getJSON('/api/alerts'), getJSON('/api/graph/stats')]);
        renderSeniors(seniors, new Map(checkins.map(c => [c.senior_phone, c])), alerts);
        renderAlerts(alerts);
        $('stat-total').textContent = seniors.length;
        $('stat-alerts').textContent = alerts.length;
        $('stat-nodes').textContent = stats.nodes;
        $('stat-avg').textContent = `${(checkins.reduce((sum, c) => sum + c.wellness_score, 0) / checkins.length).toFixed(1)}/10`;
        const options = seniors.map(s => `<option value="${esc(s.phone)}">${esc(s.name)}</option>`).join('');
        for (const select of document.querySelectorAll('.senior-select')) select.innerHTML = options;
        selectSenior((seniors.find(s => s.name === DEFAULT_SENIOR) || seniors[0]).phone);
    } catch (error) {
        console.error(error);
        $('seniors-tbody').innerHTML = `<tr><td colspan="6">${errorBox(error)}</td></tr>`;
        $('alerts-list').innerHTML = errorBox(error);
    }
}

const STATUS = [
    { label: 'Urgent', tone: 'danger' }, { label: 'Needs attention', tone: 'danger' },
    { label: 'Follow up', tone: 'warning' }, { label: 'OK', tone: 'good' },
];
const urgency = alerts => Math.min(3, ...alerts.map(a => ['critical', 'high', 'medium'].indexOf(a.severity)));

function renderSeniors(seniors, checkins, alerts) {
    const rows = seniors.map(s => ({ s, checkin: checkins.get(s.phone), level: urgency(alerts.filter(a => a.senior_phone === s.phone)) }));
    rows.sort((a, b) => a.level - b.level);
    $('seniors-tbody').innerHTML = rows.map(({ s, checkin, level }, i) => {
        const contact = s.emergency_contacts[0];
        const initials = s.name.split(' ').map(w => w[0]).join('').slice(0, 2);
        const { label, tone } = STATUS[level];
        return `<tr>
            <td><div class="name-cell"><div class="avatar avatar-${AVATARS[i % AVATARS.length]}" aria-hidden="true">${esc(initials)}</div>
                <div class="name-info"><div class="name">${esc(s.name)}</div>${contact ? `<div class="sub">${esc(contact.relation)}: ${esc(contact.name)}</div>` : ''}</div></div></td>
            <td class="nowrap"><span class="status-badge ${tone}"><span class="dot"></span> ${label}</span></td>
            <td class="nowrap">${checkin ? `${checkin.wellness_score}/10` : '–'}</td>
            <td class="said">“${esc(checkin?.transcript)}”</td>
            <td class="small">${s.medications.map(esc).join('<br>')}</td>
            <td><div class="row-actions"><button class="btn btn-small" data-open="graph" data-phone="${esc(s.phone)}">Graph</button>
                <button class="btn btn-small" data-open="insights" data-phone="${esc(s.phone)}">Insights</button></div></td>
        </tr>`;
    }).join('');
}

function renderAlerts(alerts) {
    $('alert-badge').hidden = !alerts.length;
    $('alert-badge').textContent = alerts.length;
    $('alerts-list').innerHTML = alerts.map(a => `<div class="alert-card ${esc(a.severity)}">
        <div class="grow">${severityTag(a.severity)} ${esc(a.message)}</div>
        <button class="btn btn-small" data-open="graph" data-phone="${esc(a.senior_phone)}">See graph</button></div>`).join('')
        || '<p class="empty-state">No alerts today.</p>';
}

// ── Graph view ──

function showGraph() {
    const container = $('graph-container');
    return load(container, () => forSenior(`graph/${graphKind}`), graph => {
        if (graph.nodes.length < 2) {
            $('graph-legend').innerHTML = '';
            container.innerHTML = '<p class="empty-state">No symptoms this week, so there are no doctors to suggest.</p>';
            return;
        }
        drawGraph(container, graph);
        $('graph-legend').innerHTML = graphLegend([...new Set(graph.nodes.map(n => n.type))]);
    });
}

// ── Insights ──

const AI_NOTE = '<p class="ai-disclaimer">Written by AI for a fictional person. This is not medical advice.</p>';
const table = (heads, rows) => `<div class="table-container"><table class="data-table"><thead><tr>${heads.map(h => `<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr>${r.map(c => `<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;

const INSIGHTS = {
    'care-plan': ({ care_plan: plan, evidence }) => {
        const facts = [
            ...evidence.side_effects.map(s => `${esc(s.symptom)} is a known side effect of ${esc(s.medication)}`),
            ...evidence.interactions.map(i => `${esc(i.drug1)} interacts with ${esc(i.drug2)}`),
            ...evidence.conditions.map(c => `${c.symptoms.map(esc).join(' and ')} can point to ${esc(c.condition.toLowerCase())}`),
        ];
        const found = `<h3>What the graph found</h3>${facts.length ? `<ul class="plain-list">${facts.map(f => `<li>${f}</li>`).join('')}</ul>` : '<p>Nothing to flag this week.</p>'}`;
        if (!plan) return found;
        return `<h3>Care plan</h3><p>${esc(plan.summary)}</p><ul class="plain-list">${plan.steps.map(step => `<li>${esc(step)}</li>`).join('')}</ul>
            <p><strong>Ask the doctor:</strong> ${esc(plan.ask_the_doctor)}</p>${AI_NOTE}${found}`;
    },
    'drug-interactions': rows => rows.length ? rows.map(r => `<div class="alert-card medium"><div class="grow"><strong>${esc(r.drug1)} ↔ ${esc(r.drug2)}</strong>
        <p>${esc(r.ai_explanation || r.note)}</p></div></div>`).join('') + (rows.some(r => r.ai_explanation) ? AI_NOTE : '') : '<p>No known interactions between their medications.</p>',
    'side-effects': rows => rows.length ? rows.map(r => `<div class="alert-card medium"><div class="grow"><strong>${esc(r.medication)} → ${esc(r.symptom)}</strong>
        <p>They reported ${esc(r.symptom)}, which is a known side effect.</p></div></div>`).join('') : '<p>Nothing they reported this week matches a side effect of their medications.</p>',
    'conditions': rows => rows.length ? table(['Could point to', 'Because they reported'], rows.map(r => [`<strong>${esc(r.condition)}</strong>`, r.symptoms.map(esc).join(', ')])) : '<p>No symptoms reported this week.</p>',
    'doctors': rows => rows.length ? table(['Doctor', 'Specialty', 'Clinic', 'Can help with', 'Rating'], rows.map(d => [
        `<strong>${esc(d.name)}</strong>${d.senior_care ? ' <span class="tag">Senior care</span>' : ''}`, esc(d.specialty), `${esc(d.clinic)}<div class="sub">${esc(d.city)}</div>`, d.conditions.map(esc).join(', '), `${d.rating}/5`])) : '<p>No symptoms reported this week, so there is nobody to suggest.</p>',
    'similar-symptoms': rows => rows.length ? table(['Symptom', 'Also reported by'], rows.map(r => [esc(r.symptom), esc(r.other_senior)])) : '<p>Nobody else reported the same symptoms this week.</p>',
};

function showInsight() {
    const panel = $('insights-content');
    return load(panel, () => forSenior(`graph/${insightKind}`), data => { panel.innerHTML = INSIGHTS[insightKind](data); });
}

function search(event) {
    event.preventDefault();
    const text = $('search-text').value.trim();
    const results = $('search-results');
    if (text.length < 2) return;
    load(results, () => getJSON(`/api/search/${$('search-kind').value}/${encodeURIComponent(text)}`), rows => {
        results.innerHTML = rows.length ? table(['Senior', 'Match'], rows.map(r => [`<strong>${esc(r.name)}</strong>`, r.matched.map(esc).join(', ')]))
            : `<p class="empty-state">Nobody matches “${esc(text)}”.</p>`;
    });
}

// ── Graph reasoning ──

const STEPS = [
    { title: 'Find the senior and their medications', query: '(:Senior)-[:TAKES]->(:Medication)', path: 'seniors', show: s => `${s.name} takes ${s.medications.join(', ')}` },
    { title: 'Find what they reported this week', query: '(:Senior)-[:REPORTED]->(:Symptom)', path: 'graph/care-network', show: g => g.nodes.filter(n => n.type === 'Symptom').map(n => n.label).join(', ') || 'No symptoms' },
    { title: 'Match symptoms to medication side effects', query: '(:Senior)-[:TAKES]->(:Medication)-[:SIDE_EFFECT]->(:Symptom)<-[:REPORTED]-(:Senior)', path: 'graph/side-effects', show: rows => rows.map(r => `${r.medication} → ${r.symptom}`).join(', ') || 'No matches' },
    { title: 'Check medications against each other', query: '(:Medication)-[:INTERACTS_WITH]->(:Medication)', path: 'graph/drug-interactions', show: rows => rows.map(r => `${r.drug1} ↔ ${r.drug2}`).join(', ') || 'No interactions' },
    { title: 'See what the symptoms could point to', query: '(:Symptom)-[:SUGGESTS]->(:Condition)', path: 'graph/conditions', show: rows => rows.map(r => r.condition).join(', ') || 'Nothing' },
    { title: 'Find doctors who can help', query: '(:Condition)<-[:CAN_TREAT]-(:Doctor)', path: 'graph/doctors', show: rows => rows.slice(0, 3).map(d => `${d.name} (${d.specialty})`).join(', ') || 'Nobody needed' },
];

async function startReasoning() {
    const phone = current;
    const list = $('reasoning-steps');
    list.innerHTML = STEPS.map((step, i) => `<div class="reasoning-step"><div class="step-number">${i + 1}</div>
        <div class="step-content"><h3>${step.title}</h3><code class="step-query">${esc(step.query)}</code><p class="step-result"></p></div></div>`).join('');
    const cards = [...list.children];
    const answers = STEPS.map(step => forSenior(step.path, phone));
    answers.forEach(a => a.catch(() => {}));  // reported below, in order
    for (const [i, step] of STEPS.entries()) {
        cards[i].classList.add('active');
        let result;
        try { result = step.show(await answers[i]); } catch (error) { result = error.message; }
        await new Promise(resolve => setTimeout(resolve, 600));
        if (!cards[i].isConnected) return;  // the visitor moved on
        cards[i].querySelector('.step-result').textContent = result;
        cards[i].classList.replace('active', 'done');
    }
}

// ── Tour ──

const TOUR = [
    { page: 'seniors', title: 'Everyone at a glance', text: "Today's check-in for each senior: what they said, and how they're doing." },
    { page: 'alerts', title: 'What needs attention', text: 'Check-ins turn into alerts, most urgent first.' },
    { page: 'graph', title: 'One senior as a graph', text: 'Dorothy is dizzy. The graph links that to her Lisinopril.', run: () => { graphKind = 'care-network'; markTab('graph', graphKind); } },
    { page: 'reasoning', title: 'How it gets there', text: 'Six graph queries take us from Dorothy to a doctor who can help.', run: startReasoning },
    { page: 'insights', title: 'What to do next', text: 'The graph supplies the facts, and AI turns them into plain language.', run: () => { insightKind = 'care-plan'; markTab('insight', insightKind); } },
    { page: null, title: 'Now try it yourself', text: 'Play Dorothy, talk to the agent, and watch your words land in the graph.' },
];
let tourStep = -1;

function showTourStep(index) {
    tourStep = index;
    const step = TOUR[index];
    $('tour').hidden = !step;
    if (!step) return;
    $('tour-title').textContent = step.title;
    $('tour-text').textContent = step.text;
    $('tour-fill').style.width = `${100 * (index + 1) / TOUR.length}%`;
    $('tour-next').textContent = step.page ? 'Next' : 'Start a demo call';
    if (step.page) {
        const dorothy = [...document.querySelector('.senior-select').options].find(o => o.text === DEFAULT_SENIOR);
        if (dorothy) current = dorothy.value;
        location.hash = step.page;
        selectSenior(current);
        step.run?.();
    }
}

function markTab(kind, value) {
    for (const button of document.querySelectorAll(`[data-${kind}]`)) {
        const active = button.dataset[kind] === value;
        button.classList.toggle('active', active);
        button.setAttribute('aria-pressed', active);
    }
}

// ── Events ──

document.addEventListener('click', event => {
    const button = event.target.closest('button');
    if (!button) return;
    if (button.dataset.open) {
        current = button.dataset.phone;
        location.hash = button.dataset.open;
        selectSenior(current);
    } else if (button.dataset.graph) {
        graphKind = button.dataset.graph; markTab('graph', graphKind); showGraph();
    } else if (button.dataset.insight) {
        insightKind = button.dataset.insight; markTab('insight', insightKind); showInsight();
    }
});
for (const select of document.querySelectorAll('.senior-select')) select.addEventListener('change', () => selectSenior(select.value));
$('search-form').addEventListener('submit', search);
$('search-kind').addEventListener('change', () => { $('search-text').placeholder = $('search-kind').value === 'symptom' ? 'dizziness' : 'Lisinopril'; });
$('reasoning-btn').addEventListener('click', startReasoning);
$('tour-btn').addEventListener('click', () => showTourStep(0));
$('tour-stop').addEventListener('click', () => showTourStep(-1));
$('tour-next').addEventListener('click', () => TOUR[tourStep].page ? showTourStep(tourStep + 1) : location.assign('/demo/'));
window.addEventListener('hashchange', showPage);

markTab('graph', graphKind);
markTab('insight', insightKind);
showPage();
loadOverview();
