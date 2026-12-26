fetch('/api/graph/stats').then(r => r.ok ? r.json() : Promise.reject()).then(stats => {
    for (const key of ['seniors', 'doctors', 'nodes', 'edges']) {
        document.getElementById(`ls-${key}`).textContent = stats[key];
    }
}).catch(() => { document.getElementById('stats').hidden = true; });
