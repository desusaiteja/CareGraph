// Shared by the dashboard and the demo call page.

export function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
}

/** Fetch JSON. Errors carry the server's own message when it sent one. */
export async function getJSON(url, options = {}) {
    const response = await fetch(url, options);
    const data = await response.json().catch(() => null);
    if (!response.ok) {
        const detail = data?.detail;
        const error = new Error(detail?.message || `Something went wrong (${response.status}).`);
        error.code = detail?.code;
        error.status = response.status;
        throw error;
    }
    showSource(response.headers.get('X-CareGraph-Source'));
    return data;
}

function showSource(source) {
    const pill = document.getElementById('data-source');
    if (!pill || !source) return;
    const live = source === 'neo4j';
    pill.className = `source-pill ${live ? 'live' : 'saved'}`;
    pill.textContent = live ? 'Live from Neo4j' : 'Saved copy (database is resting)';
}

export const MOODS = {
    happy: { label: 'Happy', tone: 'good' },
    neutral: { label: 'OK', tone: 'good' },
    sad: { label: 'Low', tone: 'warning' },
    concerning: { label: 'Needs attention', tone: 'danger' },
};

export function moodBadge(mood) {
    const { label, tone } = MOODS[mood] || { label: 'Unknown', tone: 'neutral' };
    return `<span class="status-badge ${tone}"><span class="dot"></span> ${label}</span>`;
}

export function severityTag(severity) {
    return `<span class="severity ${esc(severity)}">${esc(severity)}</span>`;
}

const NODE_STYLES = {
    Senior: ['#2563eb', 'circle'], Medication: ['#15803d', 'box'], Symptom: ['#dc2626', 'box'],
    Condition: ['#7c3aed', 'box'], FamilyMember: ['#b45309', 'box'], Service: ['#0f766e', 'box'],
    Doctor: ['#0e7490', 'box'], Clinic: ['#be185d', 'box'],
};

export function graphLegend(types = Object.keys(NODE_STYLES)) {
    return types.map(type => `<span class="legend-item"><span class="legend-dot" style="background:${NODE_STYLES[type][0]}"></span> ${type === 'FamilyMember' ? 'Family' : type}</span>`).join('');
}

/** Draw a graph with vis-network. Links marked `new` are thick and orange. */
export function drawGraph(container, graph) {
    container.textContent = '';
    const touched = new Set(graph.edges.filter(e => e.new).flatMap(e => [e.from, e.to]));
    const nodes = graph.nodes.map(node => {
        const [color, shape] = NODE_STYLES[node.type] || ['#4b5563', 'box'];
        return {
            id: node.id, label: node.label, shape, margin: 10,
            title: `${node.type}: ${node.label}`,
            color: { background: color, border: touched.has(node.id) ? '#f97316' : color, highlight: { background: color, border: '#111827' } },
            borderWidth: touched.has(node.id) ? 4 : 1,
            font: { color: '#fff', size: node.type === 'Senior' ? 16 : 13 },
            widthConstraint: { maximum: 150 },
        };
    });
    const edges = graph.edges.map((edge, id) => ({
        id, from: edge.from, to: edge.to, label: edge.label, arrows: 'to',
        width: edge.new ? 3 : 1,
        color: { color: edge.new ? '#f97316' : '#9ca3af', highlight: '#2563eb' },
        font: { size: 10, color: '#4b5563', strokeWidth: 3, strokeColor: '#fff' },
    }));
    const network = new vis.Network(container, { nodes: new vis.DataSet(nodes), edges: new vis.DataSet(edges) }, {
        layout: { randomSeed: 7 },
        physics: {
            solver: 'forceAtlas2Based',
            forceAtlas2Based: { gravitationalConstant: -110, springLength: 150, springConstant: 0.04, damping: 0.5, avoidOverlap: 0.4 },
            stabilization: { iterations: 250 },
        },
        // Page scrolling wins over graph zooming; the buttons and pinch still zoom.
        interaction: { hover: true, zoomView: false, navigationButtons: true },
        edges: { smooth: { type: 'continuous' } },
    });
    network.once('stabilizationIterationsDone', () => {
        network.setOptions({ physics: false });
        network.fit();
    });
    return network;
}
