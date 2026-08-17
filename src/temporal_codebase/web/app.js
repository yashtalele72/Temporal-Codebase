/**
 * Temporal Codebase Evolution — Visual UI
 * Single-page app JavaScript
 */

'use strict';

/* ═══════════════════════════════════════════════════════════════════
   State
   ═══════════════════════════════════════════════════════════════════ */
const State = {
  snapshots: [],          // [{id, label, timestamp, ...}]
  orderedIds: [],         // ["s1","s2",...]
  selectedId: null,
  snapshotCache: {},      // id → snapshot detail
  diffFromId: null,
  diffToId: null,
  evolution: null,        // full events array
  bubbleResult: null,
  activeTab: 'snapshot',
  pagination: { limit: 50, offset: 0, total: 0 },
};

/* ═══════════════════════════════════════════════════════════════════
   API helpers
   ═══════════════════════════════════════════════════════════════════ */
async function api(path, options = {}) {
  const res = await fetch(path, options);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.error || `HTTP ${res.status}`);
  }
  return res.json();
}

const API = {
  snapshots:      ()          => api(`/api/snapshots?limit=${State.pagination.limit}&offset=${State.pagination.offset}`),
  snapshot:       id          => api(`/api/snapshot/${id}`),
  diff:           (from, to)  => api(`/api/diff/${from}/${to}`),
  evolution:      (from, to)  => {
    const p = new URLSearchParams({ limit: State.pagination.limit, offset: State.pagination.offset });
    if (from) p.set('from', from);
    if (to)   p.set('to', to);
    return api(`/api/evolution?${p}`);
  },
  bubble:         (name, paths) => api('/api/bubble', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, paths }),
  }),
  graphSnapshot:  id          => api(`/api/graph/snapshot/${id}`),
  graphDiff:      (from, to)  => api(`/api/graph/diff/${from}/${to}`),
  graphLineage:   ()          => api(`/api/graph/lineage?limit=${State.pagination.limit}&offset=${State.pagination.offset}`),
};

/* ═══════════════════════════════════════════════════════════════════
   Event-type helpers
   ═══════════════════════════════════════════════════════════════════ */
const EVO_META = {
  ADDED:    { icon: '✦',  cls: 'added',    label: 'Added' },
  REMOVED:  { icon: '✕',  cls: 'removed',  label: 'Removed' },
  MODIFIED: { icon: '◈',  cls: 'modified', label: 'Modified' },
  MOVED:    { icon: '⇒',  cls: 'moved',    label: 'Moved' },
  SPLIT:    { icon: '⌥',  cls: 'split',    label: 'Split' },
  MERGED:   { icon: '⌘',  cls: 'merged',   label: 'Merged' },
  RENAMED:  { icon: '↻',  cls: 'renamed',  label: 'Renamed' },
};

function evoMeta(type) {
  return EVO_META[type] || { icon: '◇', cls: 'modified', label: type };
}

/* ═══════════════════════════════════════════════════════════════════
   Timeline (D3)
   ═══════════════════════════════════════════════════════════════════ */
function renderTimeline(snapshots, orderedIds) {
  const svg = document.getElementById('timeline-svg');
  const scrollArea = document.getElementById('timeline-scroll-area');
  const N = orderedIds.length;
  const pad = 60;
  const minSpacing = 80; // Ensure snapshots aren't crowded
  const W = Math.max(scrollArea.clientWidth, pad * 2 + (N > 1 ? N - 1 : 0) * minSpacing);
  const H = 56;
  const spacing = N > 1 ? (W - pad * 2) / (N - 1) : 0;
  
  svg.style.width = W + 'px';
  const CY = H / 2 + 4;

  const sel = d3.select(svg);
  sel.selectAll('*').remove();
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);

  const snapById = Object.fromEntries(snapshots.map(s => [s.id, s]));
  const xs = orderedIds.map((_, i) => pad + i * spacing);

  // Track line
  if (N > 1) {
    sel.append('line')
      .attr('class', 'tl-track')
      .attr('x1', xs[0]).attr('y1', CY)
      .attr('x2', xs[N-1]).attr('y2', CY);
  }

  // Nodes
  const nodes = sel.selectAll('.tl-node')
    .data(orderedIds)
    .enter()
    .append('g')
    .attr('class', d => `tl-node${d === State.selectedId ? ' active' : ''}`)
    .attr('id', d => `tl-node-${d}`)
    .attr('transform', (_, i) => `translate(${xs[i]},${CY})`)
    .style('cursor', 'pointer')
    .on('click', (_, d) => onSnapshotClick(d));

  // Glow ring (animated on active)
  nodes.append('circle')
    .attr('class', 'node-ring')
    .attr('r', 14)
    .attr('fill', 'none')
    .attr('stroke', '#a78bfa')
    .attr('stroke-width', 1.5)
    .attr('opacity', d => d === State.selectedId ? 0.7 : 0);

  // Outer circle
  nodes.append('circle')
    .attr('r', 9)
    .attr('fill', d => d === State.selectedId ? '#7c3aed' : '#1e2840')
    .attr('stroke', d => d === State.selectedId ? '#a78bfa' : 'rgba(255,255,255,0.15)')
    .attr('stroke-width', 2)
    .style('filter', d => d === State.selectedId ? 'drop-shadow(0 0 8px rgba(124,58,237,0.7))' : 'none');

  // Inner dot (selected)
  nodes.append('circle')
    .attr('r', 3.5)
    .attr('fill', '#fff')
    .attr('opacity', d => d === State.selectedId ? 0.9 : 0.3);

  // Label below
  nodes.append('text')
    .attr('class', 'tl-label')
    .attr('y', 20)
    .text(d => snapById[d]?.label || d);

  // Date below label
  nodes.append('text')
    .attr('class', 'tl-date')
    .attr('y', 32)
    .text(d => {
      const ts = snapById[d]?.timestamp;
      if (!ts) return '';
      return new Date(ts).toLocaleDateString('en-GB', { month: 'short', day: 'numeric' });
    });

  // Tooltip on hover
  nodes.on('mouseenter', function(event, d) {
    const snap = snapById[d];
    if (!snap) return;
    const t = d3.select(this);
    t.select('circle').transition().duration(100).attr('r', 11);
    showTooltip(event, `${snap.label} — ${snap.file_count} files, ${snap.folder_count} folders`);
  }).on('mouseleave', function(_, d) {
    d3.select(this).select('circle').transition().duration(100)
      .attr('r', 9);
    hideTooltip();
  });
}

function updateTimelineSelection(id) {
  document.querySelectorAll('.tl-node').forEach(g => {
    const gid = g.id.replace('tl-node-', '');
    const isActive = gid === id;
    g.classList.toggle('active', isActive);
    const circles = g.querySelectorAll('circle');
    if (circles[0]) circles[0].setAttribute('opacity', isActive ? 0.7 : 0); // ring
    if (circles[1]) {
      circles[1].setAttribute('fill', isActive ? '#7c3aed' : '#1e2840');
      circles[1].setAttribute('stroke', isActive ? '#a78bfa' : 'rgba(255,255,255,0.15)');
      circles[1].style.filter = isActive ? 'drop-shadow(0 0 8px rgba(124,58,237,0.7))' : 'none';
    }
    if (circles[2]) circles[2].setAttribute('opacity', isActive ? 0.9 : 0.3);
    const label = g.querySelector('.tl-label');
    if (label) label.setAttribute('fill', isActive ? '#a78bfa' : '#94a3b8');
  });
}

/* ═══════════════════════════════════════════════════════════════════
   File tree
   ═══════════════════════════════════════════════════════════════════ */
function renderFileTree(entities, edges) {
  const container = document.getElementById('file-tree');
  container.innerHTML = '';

  // Build adjacency map
  const childMap = {};
  edges.forEach(e => {
    if (!childMap[e.parent]) childMap[e.parent] = [];
    childMap[e.parent].push(e.child);
  });
  const byId = Object.fromEntries(entities.map(e => [e.id, e]));
  const childIds = new Set(edges.map(e => e.child));
  const roots = entities.filter(e => !childIds.has(e.id));

  function buildNode(entity, depth = 0) {
    const node = document.createElement('div');
    node.className = 'tree-node';

    const children = (childMap[entity.id] || []).map(cid => byId[cid]).filter(Boolean);

    if (entity.type === 'FOLDER') {
      const details = document.createElement('details');
      details.open = depth < 2; // auto-expand top 2 levels
      const summary = document.createElement('summary');
      summary.innerHTML = `<span class="tree-icon">📁</span><span class="tree-name">${entity.name}/</span><span class="chevron">›</span>`;
      details.appendChild(summary);
      const childrenDiv = document.createElement('div');
      childrenDiv.className = 'tree-children';
      children.forEach(child => childrenDiv.appendChild(buildNode(child, depth + 1)));
      details.appendChild(childrenDiv);
      node.appendChild(details);
    } else {
      const row = document.createElement('div');
      row.className = 'tree-file';
      row.innerHTML = `<span class="tree-icon">📄</span><span class="tree-name">${entity.name}</span>`;
      row.title = entity.path;
      node.appendChild(row);
    }
    return node;
  }

  roots.forEach(root => container.appendChild(buildNode(root, 0)));
  if (roots.length === 0) {
    container.innerHTML = '<div class="empty-state"><p>No entities</p></div>';
  }
}

/* ═══════════════════════════════════════════════════════════════════
   Snapshot panel
   ═══════════════════════════════════════════════════════════════════ */
function renderSnapshotPanel(snapInfo, detail) {
  const panel = document.getElementById('tab-snapshot');
  const snap = detail.snapshot;
  const entities = detail.entities;
  const files = entities.filter(e => e.type === 'FILE');
  const folders = entities.filter(e => e.type === 'FOLDER');

  const date = new Date(snap.timestamp).toLocaleDateString('en-GB', {
    year: 'numeric', month: 'long', day: 'numeric'
  });

  panel.innerHTML = `
    <div class="snap-header">
      <div>
        <div class="snap-title">${snap.label}</div>
        <div class="snap-meta">${snap.id} · ${snap.branch || 'main'} · ${date}</div>
        ${snap.parent_ids?.length ? `<div class="snap-meta" style="margin-top:2px">parents: ${snap.parent_ids.join(', ')}</div>` : ''}
      </div>
    </div>

    <div class="stats-row">
      <div class="stat-card">
        <div class="stat-value">${entities.length}</div>
        <div class="stat-label">Entities</div>
      </div>
      <div class="stat-card">
        <div class="stat-value">${files.length}</div>
        <div class="stat-label">Files</div>
      </div>
      <div class="stat-card">
        <div class="stat-value">${folders.length}</div>
        <div class="stat-label">Folders</div>
      </div>
    </div>

    <div class="entity-list">
      <div class="entity-list-title">All Entities</div>
      ${entities.map(e => `
        <div class="entity-row">
          <span class="entity-type-pill ${e.type === 'FILE' ? 'pill-file' : 'pill-folder'}">${e.type}</span>
          <span class="entity-path">${e.path}</span>
          ${e.content_hash ? `<span class="entity-hash">${e.content_hash.slice(0, 10)}</span>` : ''}
        </div>
      `).join('')}
    </div>
  `;
}

/* ═══════════════════════════════════════════════════════════════════
   Diff panel
   ═══════════════════════════════════════════════════════════════════ */
function renderDiffPanel(diff) {
  const container = document.getElementById('diff-content');
  const s = diff.summary;

  function rows(list, cls, prefix, pathFn) {
    return list.map(item => {
      const p = pathFn(item);
      return `<div class="diff-row diff-row-${cls}">
        <span class="diff-prefix">${prefix}</span>
        <span class="diff-path">${p}</span>
      </div>`;
    }).join('');
  }

  const changedRows = diff.content_changed.map(({from: ea, to: eb}) => `
    <div class="diff-row diff-row-changed">
      <span class="diff-prefix">◈</span>
      <span class="diff-path">${ea.path}</span>
      <span class="diff-arrow-inline">→</span>
      <span class="diff-path" style="color:var(--text-muted);font-size:11px">${ea.content_hash} → ${eb.content_hash}</span>
    </div>
  `).join('');

  const moveRows = diff.path_changes.map(pc => {
    const cls = pc.type === 'RENAMED' ? 'renamed' : 'moved';
    const prefix = pc.type === 'RENAMED' ? '↻' : '⇒';
    return `<div class="diff-row diff-row-${cls}">
      <span class="diff-prefix">${prefix}</span>
      <span class="diff-path">${pc.from.path}</span>
      <span class="diff-arrow-inline">→</span>
      <span class="diff-path">${pc.to.path}</span>
      <span class="diff-conf">${pc.type} ${(pc.confidence*100).toFixed(0)}%</span>
    </div>`;
  }).join('');

  const total = s.added + s.removed + s.content_changed + s.path_changes;
  if (total === 0) {
    container.innerHTML = '<div class="empty-state-center"><p>No changes between these snapshots</p></div>';
    return;
  }

  container.innerHTML = `
    <div class="diff-summary-row">
      ${s.added     ? `<div class="diff-stat diff-stat-added">   <span>+${s.added}</span>   <span>Added</span></div>` : ''}
      ${s.removed   ? `<div class="diff-stat diff-stat-removed"> <span>-${s.removed}</span> <span>Removed</span></div>` : ''}
      ${s.content_changed ? `<div class="diff-stat diff-stat-changed"><span>~${s.content_changed}</span><span>Modified</span></div>` : ''}
      ${s.path_changes    ? `<div class="diff-stat diff-stat-moved">  <span>⇒${s.path_changes}</span><span>Moved/Renamed</span></div>` : ''}
      <div class="diff-stat diff-stat-same"><span>${s.unchanged}</span><span>Unchanged</span></div>
    </div>

    ${moveRows     ? `<div><div class="diff-section-title" style="color:var(--c-moved)">Moves & Renames</div>${moveRows}</div>` : ''}
    ${rows(diff.added, 'added', '✦', e => e.path) ? `<div><div class="diff-section-title" style="color:var(--c-added)">Added</div>${rows(diff.added, 'added', '✦', e => e.path)}</div>` : ''}
    ${rows(diff.removed, 'removed', '✕', e => e.path) ? `<div><div class="diff-section-title" style="color:var(--c-removed)">Removed</div>${rows(diff.removed, 'removed', '✕', e => e.path)}</div>` : ''}
    ${changedRows ? `<div><div class="diff-section-title" style="color:var(--c-modified)">Content Changed</div>${changedRows}</div>` : ''}
  `;
}

/* ═══════════════════════════════════════════════════════════════════
   Evolution panel
   ═══════════════════════════════════════════════════════════════════ */
function renderEvolutionPanel(events) {
  const feed = document.getElementById('evolution-feed');

  if (!events.length) {
    feed.innerHTML = '<div class="empty-state-center"><p>No events found</p></div>';
    return;
  }

  feed.innerHTML = events.map((evt, i) => {
    const meta = evoMeta(evt.event_type);
    return `
      <div class="evo-event evo-event-${meta.cls}" style="animation-delay:${i * 25}ms">
        <div class="evo-icon">${meta.icon}</div>
        <div class="evo-body">
          <div class="evo-header-row">
            <span class="evo-type-badge badge-${meta.cls}">${meta.label}</span>
            <span class="evo-transition">${evt.snapshot_from} → ${evt.snapshot_to}</span>
          </div>
          <div class="evo-description">${evt.description}</div>
        </div>
      </div>
    `;
  }).join('');
}

/* ═══════════════════════════════════════════════════════════════════
   Bubble panel
   ═══════════════════════════════════════════════════════════════════ */
function renderBubblePanel(result) {
  const view = document.getElementById('bubble-view');
  const { bubble, membership, ordered_ids, seeded_paths } = result;

  // Summary bar (is entity present in each snapshot?)
  const barCells = ordered_ids.map(sid => {
    const hasMembers = (membership[sid] || []).length > 0;
    return `<div class="bubble-bar-cell ${hasMembers ? 'active' : ''}" title="${sid}"></div>`;
  }).join('');

  const seedInfo = seeded_paths.map(p =>
    `<code style="font-size:12px;color:var(--accent-light)">${p.path}</code> in <b>${p.snapshot}</b>`
  ).join(', ');

  const rows = ordered_ids.map(sid => {
    const members = membership[sid] || [];
    const hasMembers = members.length > 0;
    return `
      <div class="bubble-snap-row">
        <span class="bubble-snap-id ${hasMembers ? 'has-members' : ''}">${sid}</span>
        <div class="bubble-members">
          ${hasMembers
            ? members.map(m => `<span class="bubble-member-pill">📄 ${m.path}</span>`).join('')
            : `<span class="bubble-empty-pill">not present</span>`
          }
        </div>
      </div>
    `;
  }).join('');

  view.innerHTML = `
    <div class="bubble-header">
      <div class="bubble-orb"></div>
      <div>
        <div class="bubble-name">${bubble.name}</div>
        <div class="bubble-subtitle">Seeded from: ${seedInfo}</div>
      </div>
    </div>

    <div class="bubble-timeline-bar" style="padding:16px 20px 0">
      ${barCells}
    </div>
    <div style="display:flex;gap:4px;padding:4px 20px 0">
      ${ordered_ids.map(sid => `<div style="flex:1;text-align:center;font-size:10px;font-family:var(--mono);color:var(--text-muted)">${sid}</div>`).join('')}
    </div>

    <div class="bubble-grid">
      ${rows}
    </div>
  `;

  // Switch to bubble tab
  switchTab('bubble');
}

/* ═══════════════════════════════════════════════════════════════════
   Tab switching
   ═══════════════════════════════════════════════════════════════════ */
function switchTab(tab) {
  State.activeTab = tab;
  document.querySelectorAll('.tab').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.tab === tab);
  });
  document.querySelectorAll('.tab-panel').forEach(panel => {
    panel.classList.toggle('active', panel.id === `tab-${tab}`);
  });
}

/* ═══════════════════════════════════════════════════════════════════
   Modal
   ═══════════════════════════════════════════════════════════════════ */
function openBubbleModal() {
  document.getElementById('bubble-modal').classList.remove('hidden');
}
function closeBubbleModal() {
  document.getElementById('bubble-modal').classList.add('hidden');
}
window.openBubbleModal = openBubbleModal;

/* ═══════════════════════════════════════════════════════════════════
   Toast
   ═══════════════════════════════════════════════════════════════════ */
let _toastTimer = null;
function showToast(msg, type = 'success') {
  const toast = document.getElementById('toast');
  toast.textContent = msg;
  toast.className = `toast toast-${type}`;
  clearTimeout(_toastTimer);
  _toastTimer = setTimeout(() => { toast.classList.add('hidden'); }, 3500);
}

/* ═══════════════════════════════════════════════════════════════════
   Tooltip (simple)
   ═══════════════════════════════════════════════════════════════════ */
let _tip = null;
function showTooltip(event, text) {
  hideTooltip();
  _tip = document.createElement('div');
  _tip.style.cssText = `position:fixed;z-index:9999;background:rgba(10,14,30,0.95);border:1px solid rgba(255,255,255,0.1);border-radius:6px;padding:5px 10px;font-size:12px;color:#94a3b8;pointer-events:none;white-space:nowrap;`;
  _tip.textContent = text;
  document.body.appendChild(_tip);
  const rect = _tip.getBoundingClientRect();
  _tip.style.left = `${Math.min(event.clientX + 12, window.innerWidth - rect.width - 8)}px`;
  _tip.style.top  = `${event.clientY - 30}px`;
}
function hideTooltip() {
  if (_tip) { _tip.remove(); _tip = null; }
}

/* ═══════════════════════════════════════════════════════════════════
   Event handlers
   ═══════════════════════════════════════════════════════════════════ */
async function onSnapshotClick(id) {
  if (State.selectedId === id) return;
  State.selectedId = id;
  updateTimelineSelection(id);

  // Update sidebar badge
  const badge = document.getElementById('tree-badge');
  const snap = State.snapshots.find(s => s.id === id);
  badge.textContent = snap?.label || id;
  badge.className = 'badge badge-accent';

  // Update file tree (loading skeleton)
  document.getElementById('file-tree').innerHTML = `
    <div style="padding:12px 16px;display:flex;flex-direction:column;gap:8px">
      ${[1,2,3,4].map(i => `<div class="skeleton" style="height:20px;width:${60+i*8}%"></div>`).join('')}
    </div>`;

  // Fetch snapshot detail (cached)
  try {
    if (!State.snapshotCache[id]) {
      State.snapshotCache[id] = await API.snapshot(id);
    }
    const detail = State.snapshotCache[id];

    // File tree
    renderFileTree(detail.entities, detail.edges);

    // Snapshot panel (if active)
    const snapInfo = State.snapshots.find(s => s.id === id);
    renderSnapshotPanel(snapInfo, detail);
    
    // Auto-fetch snapshot graph if visible
    if (document.querySelector('[data-view="snapshot-graph"]').classList.contains('active')) {
       loadSnapshotGraph(id);
    }

    // Auto-set diff to: prev → selected
    const idx = State.orderedIds.indexOf(id);
    if (idx > 0) {
      State.diffFromId = State.orderedIds[idx - 1];
      State.diffToId = id;
      syncDiffSelectors();
    } else if (idx === 0 && State.orderedIds.length > 1) {
      State.diffFromId = id;
      State.diffToId = State.orderedIds[1];
      syncDiffSelectors();
    }
  } catch (err) {
    showToast(`Failed to load snapshot: ${err.message}`, 'error');
  }
}

function syncDiffSelectors() {
  const fromSel = document.getElementById('diff-from');
  const toSel   = document.getElementById('diff-to');
  if (State.diffFromId) fromSel.value = State.diffFromId;
  if (State.diffToId)   toSel.value   = State.diffToId;
}

async function onRunDiff() {
  const from = document.getElementById('diff-from').value;
  const to   = document.getElementById('diff-to').value;
  if (!from || !to || from === to) {
    showToast('Select two different snapshots', 'error');
    return;
  }
  State.diffFromId = from;
  State.diffToId   = to;

  document.getElementById('diff-content').innerHTML = `
    <div style="padding:20px;display:flex;flex-direction:column;gap:8px">
      ${[1,2,3].map(() => `<div class="skeleton" style="height:36px;width:100%"></div>`).join('')}
    </div>`;

  try {
    const diff = await API.diff(from, to);
    renderDiffPanel(diff);
    
    // Auto-fetch diff graph if visible
    if (document.querySelector('[data-view="diff-graph"]').classList.contains('active')) {
       loadDiffGraph(from, to);
    }
  } catch (err) {
    showToast(`Diff failed: ${err.message}`, 'error');
  }
}

async function onLoadEvolution() {
  const from = document.getElementById('evo-filter-from').value || undefined;
  const to   = document.getElementById('evo-filter-to').value   || undefined;

  document.getElementById('evolution-feed').innerHTML = `
    <div style="padding:0 0 12px;display:flex;flex-direction:column;gap:8px">
      ${[1,2,3,4,5].map(() => `<div class="skeleton" style="height:60px;width:100%"></div>`).join('')}
    </div>`;

  try {
    const data = await API.evolution(from, to);
    State.evolution = data.events;
    renderEvolutionPanel(data.events);
  } catch (err) {
    showToast(`Failed to load evolution: ${err.message}`, 'error');
  }
}

async function onBubbleSubmit() {
  const name  = document.getElementById('bubble-name-input').value.trim();
  const paths = document.getElementById('bubble-paths-input').value
    .split('\n').map(p => p.trim()).filter(Boolean);

  if (!name)        { showToast('Enter a bubble name', 'error'); return; }
  if (!paths.length){ showToast('Enter at least one path', 'error'); return; }

  const btn = document.getElementById('btn-bubble-submit');
  btn.disabled = true;
  btn.textContent = 'Tracking…';

  try {
    const result = await API.bubble(name, paths);
    State.bubbleResult = result;
    closeBubbleModal();
    renderBubblePanel(result);
    showToast(`Bubble "${name}" tracked across ${result.ordered_ids.length} snapshots`);
  } catch (err) {
    showToast(`Bubble error: ${err.message}`, 'error');
  } finally {
    btn.disabled = false;
    btn.innerHTML = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M5 12h14M12 5l7 7-7 7"/></svg> Track Bubble`;
  }
}

/* ═══════════════════════════════════════════════════════════════════
   Populate selectors
   ═══════════════════════════════════════════════════════════════════ */
function populateSelectors(snapshots) {
  const ids = snapshots.map(s => s.id);
  const labels = Object.fromEntries(snapshots.map(s => [s.id, s.label]));

  // Diff selectors
  const fromSel = document.getElementById('diff-from');
  const toSel   = document.getElementById('diff-to');
  [fromSel, toSel].forEach(sel => {
    sel.innerHTML = ids.map(id => `<option value="${id}">${labels[id]} (${id})</option>`).join('');
  });
  if (ids.length > 1) { fromSel.value = ids[0]; toSel.value = ids[1]; }
  State.diffFromId = fromSel.value;
  State.diffToId   = toSel.value;

  // Evolution filter selectors
  const evoFrom = document.getElementById('evo-filter-from');
  const evoTo   = document.getElementById('evo-filter-to');
  const blankOpt = '<option value="">All</option>';
  const optHtml = ids.map(id => `<option value="${id}">${labels[id]}</option>`).join('');
  evoFrom.innerHTML = blankOpt + optHtml;
  evoTo.innerHTML   = blankOpt + optHtml;
}

async function loadSnapshots() {
  showLoading('Loading snapshots...');
  try {
    const data = await API.snapshots();
    State.snapshots  = data.snapshots;
    State.orderedIds = data.ordered_ids;
    
    if (data.pagination) {
      State.pagination = data.pagination;
      document.getElementById('pagination-label').textContent = 
        `Page ${(State.pagination.offset / State.pagination.limit) + 1} (${State.pagination.offset + 1}-${Math.min(State.pagination.offset + State.pagination.limit, State.pagination.total)} of ${State.pagination.total})`;
      document.getElementById('btn-prev-page').disabled = State.pagination.offset === 0;
      document.getElementById('btn-next-page').disabled = State.pagination.offset + State.pagination.limit >= State.pagination.total;
    }

    renderTimeline(State.snapshots, State.orderedIds);
    populateSelectors(State.snapshots);

    if (State.orderedIds.length > 0) {
      onSnapshotClick(State.orderedIds[0]);
    }
    
    // Reload active tab data for the new page
    if (State.activeTab === 'evolution') onLoadEvolution();
    if (State.activeTab === 'lineage') loadLineageGraph();
  } catch (err) {
    console.error('Failed to load snapshots:', err);
  } finally {
    hideLoading();
  }
}

/* ═══════════════════════════════════════════════════════════════════
   Init
   ═══════════════════════════════════════════════════════════════════ */
async function init() {
  // Bind view toggles
  document.querySelectorAll('.btn-toggle').forEach(btn => {
    btn.addEventListener('click', () => {
      // Find siblings and containers
      const parent = btn.closest('.view-toggle');
      parent.querySelectorAll('.btn-toggle').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      
      const tabGroup = btn.closest('.tab-panel');
      tabGroup.querySelectorAll('.view-container').forEach(c => c.classList.remove('active'));
      document.getElementById(btn.dataset.view + '-view').classList.add('active');
      
      // Lazy load graph if selected
      if (btn.dataset.view === 'snapshot-graph') {
        loadSnapshotGraph(State.selectedId);
      } else if (btn.dataset.view === 'diff-graph') {
        loadDiffGraph(State.diffFromId, State.diffToId);
      }
    });
  });

  // Bind tab buttons
  document.querySelectorAll('.tab').forEach(btn => {
    btn.addEventListener('click', () => {
      switchTab(btn.dataset.tab);
      if (btn.dataset.tab === 'evolution' && !State.evolution) {
        onLoadEvolution();
      } else if (btn.dataset.tab === 'lineage') {
        loadLineageGraph();
      }
    });
  });

  // Bind diff controls
  document.getElementById('btn-run-diff').addEventListener('click', onRunDiff);

  // Bind evolution filter
  document.getElementById('btn-evo-filter').addEventListener('click', onLoadEvolution);

  // Bind bubble modal
  document.getElementById('btn-open-bubble').addEventListener('click', openBubbleModal);
  document.getElementById('modal-close').addEventListener('click', closeBubbleModal);
  document.getElementById('btn-modal-cancel').addEventListener('click', closeBubbleModal);
  document.getElementById('modal-backdrop').addEventListener('click', closeBubbleModal);
  document.getElementById('btn-bubble-submit').addEventListener('click', onBubbleSubmit);

  // Bind pagination controls
  document.getElementById('btn-prev-page').addEventListener('click', () => {
    State.pagination.offset = Math.max(0, State.pagination.offset - State.pagination.limit);
    loadSnapshots();
  });
  document.getElementById('btn-next-page').addEventListener('click', () => {
    State.pagination.offset += State.pagination.limit;
    loadSnapshots();
  });

  // Load snapshots
  await loadSnapshots();
}

// Re-render timeline on window resize
window.addEventListener('resize', () => {
  if (State.snapshots.length) renderTimeline(State.snapshots, State.orderedIds);
});

// Graph lazy loaders
async function loadSnapshotGraph(id) {
  if (!id) return;
  try {
    const data = await API.graphSnapshot(id);
    renderSnapshotGraph('svg-snapshot', data);
  } catch (err) { showToast('Graph error: ' + err.message, 'error'); }
}

async function loadDiffGraph(from, to) {
  if (!from || !to || from === to) return;
  try {
    const data = await API.graphDiff(from, to);
    renderForceGraph('svg-diff', data);
  } catch (err) { showToast('Graph error: ' + err.message, 'error'); }
}

let lineageLoaded = false;
async function loadLineageGraph() {
  if (lineageLoaded) return;
  try {
    const data = await API.graphLineage();
    renderLineagePlates('svg-lineage', data);
    lineageLoaded = true;
  } catch (err) { showToast('Graph error: ' + err.message, 'error'); }
}

document.addEventListener('DOMContentLoaded', init);



/* ═══════════════════════════════════════════════════════════════════
   Graph Renderers
   ═══════════════════════════════════════════════════════════════════ */

/**
 * Render Snapshot as a Tree Graph (d3.hierarchy + d3.tree)
 */
function renderSnapshotGraph(svgId, data) {
  const svg = d3.select('#' + svgId);
  svg.selectAll('*').remove();
  if (!data || !data.root) return;

  const width = svg.node().clientWidth || 800;
  const height = svg.node().clientHeight || 600;

  const zoom = d3.zoom().scaleExtent([0.1, 4]).on('zoom', e => g.attr('transform', e.transform));
  svg.call(zoom);
  
  const g = svg.append('g');

  const root = d3.hierarchy(data.root);
  const treeLayout = d3.tree().size([height - 100, width - 200]);
  treeLayout(root);

  // Center tree
  const transform = d3.zoomIdentity.translate(100, 50).scale(1);
  svg.call(zoom.transform, transform);

  // Links
  g.selectAll('.graph-link')
    .data(root.links())
    .enter().append('path')
    .attr('class', 'graph-link')
    .attr('d', d3.linkHorizontal().x(d => d.y).y(d => d.x));

  // Nodes
  const node = g.selectAll('.graph-node')
    .data(root.descendants())
    .enter().append('g')
    .attr('class', 'graph-node')
    .attr('transform', d => `translate(${d.y},${d.x})`);

  node.append('circle')
    .attr('r', d => d.data.type === 'FOLDER' || d.data.type === 'ROOT' ? 7 : 5)
    .attr('fill', d => d.data.type === 'FOLDER' || d.data.type === 'ROOT' ? 'var(--c-modified)' : 'var(--c-moved)')
    .attr('stroke', 'var(--bg-deep)');

  node.append('text')
    .attr('dy', '0.31em')
    .attr('x', d => d.children ? -10 : 10)
    .attr('text-anchor', d => d.children ? 'end' : 'start')
    .text(d => d.data.name);
}

/**
 * Render Diff as a Force-Directed Graph
 */
function renderForceGraph(svgId, data) {
  const svg = d3.select('#' + svgId);
  svg.selectAll('*').remove();
  if (!data || !data.nodes.length) return;

  const width = svg.node().clientWidth || 800;
  const height = svg.node().clientHeight || 600;

  const zoom = d3.zoom().scaleExtent([0.1, 4]).on('zoom', e => g.attr('transform', e.transform));
  svg.call(zoom);
  
  const g = svg.append('g');

  // Copy data for d3.force
  const nodes = data.nodes.map(d => ({ ...d, id: d.node_id || d.id }));
  const links = data.links.map(d => ({ ...d, source: d.source, target: d.target }));

  const simulation = d3.forceSimulation(nodes)
    .force('link', d3.forceLink(links).id(d => d.id).distance(60))
    .force('charge', d3.forceManyBody().strength(-120))
    .force('center', d3.forceCenter(width / 2, height / 2))
    .force('x', d3.forceX(width / 2).strength(0.05))
    .force('y', d3.forceY(height / 2).strength(0.05));

  // Links
  const link = g.append('g')
    .selectAll('path')
    .data(links)
    .enter().append('path')
    .attr('class', 'graph-link')
    .attr('stroke-dasharray', d => d.type === 'MOVED' || d.type === 'RENAMED' ? '4 2' : 'none');

  // Colors based on change type
  function getNodeColor(d) {
    const c = d.change || d.type || '';
    if (c.includes('ADD')) return 'var(--c-added)';
    if (c.includes('REMOVE')) return 'var(--c-removed)';
    if (c.includes('MOD')) return 'var(--c-modified)';
    if (c.includes('MOVE') || c.includes('RENAME')) return 'var(--c-moved)';
    if (d.type === 'FOLDER' || d.type === 'ROOT') return 'var(--c-modified)';
    if (d.type === 'FILE') return 'var(--c-moved)';
    return 'var(--text-muted)';
  }

  // Nodes
  const node = g.append('g')
    .selectAll('g')
    .data(nodes)
    .enter().append('g')
    .attr('class', 'graph-node')
    .call(d3.drag()
      .on('start', e => { if (!e.active) simulation.alphaTarget(0.3).restart(); e.subject.fx = e.subject.x; e.subject.fy = e.subject.y; })
      .on('drag', e => { e.subject.fx = e.x; e.subject.fy = e.y; })
      .on('end', e => { if (!e.active) simulation.alphaTarget(0); e.subject.fx = null; e.subject.fy = null; }));

  node.append('circle')
    .attr('r', 6)
    .attr('fill', getNodeColor)
    .attr('stroke', 'var(--bg-deep)');

  node.append('text')
    .attr('x', 8)
    .attr('y', 3)
    .text(d => d.name + (d.snap ? ` (${d.snap})` : ''));

  simulation.on('tick', () => {
    link.attr('d', d => {
      // Straight lines for now
      return `M${d.source.x},${d.source.y} L${d.target.x},${d.target.y}`;
    });
    node.attr('transform', d => `translate(${d.x},${d.y})`);
  });
}

/**
 * Render Lineage as a Left-to-Right "Plates" Graph
 */
function renderLineagePlates(svgId, data) {
  const svg = d3.select('#' + svgId);
  svg.selectAll('*').remove();
  if (!data || !data.nodes.length) return;

  const scrollArea = document.getElementById('lineage-scroll-area');
  const numSnaps = data.ordered_ids.length;
  const minColWidth = 140; // Ensure plates aren't crowded
  const width = Math.max(scrollArea.clientWidth || 1000, (numSnaps + 1) * minColWidth);
  const height = scrollArea.clientHeight || 600;

  svg.style('width', width + 'px');
  svg.style('height', height + 'px');

  const zoom = d3.zoom().scaleExtent([0.1, 4]).on('zoom', e => g.attr('transform', e.transform));
  svg.call(zoom);
  
  const g = svg.append('g');

  const colWidth = width / (numSnaps + 1);

  // Draw background plates
  const plateG = g.append('g').attr('class', 'plates');
  data.snapshots.forEach((snap, i) => {
    const cx = (i + 1) * colWidth;
    plateG.append('rect')
      .attr('x', cx - 35)
      .attr('y', 40)
      .attr('width', 70)
      .attr('height', height - 80)
      .attr('fill', 'rgba(255,255,255,0.02)')
      .attr('stroke', 'rgba(255,255,255,0.05)')
      .attr('rx', 8);
    plateG.append('text')
      .attr('x', cx)
      .attr('y', 25)
      .attr('text-anchor', 'middle')
      .attr('fill', 'var(--text-muted)')
      .style('font-family', 'var(--mono)')
      .style('font-size', '12px')
      .text(snap.label);
  });

  const nodes = data.nodes.map(d => ({ ...d, id: d.node_id || d.id }));
  const links = data.links.map(d => ({ ...d, source: d.source, target: d.target }));

  const simulation = d3.forceSimulation(nodes)
    .force('link', d3.forceLink(links).id(d => d.id).distance(30).strength(0.1))
    .force('charge', d3.forceManyBody().strength(-250))
    .force('collide', d3.forceCollide().radius(14))
    .force('x', d3.forceX(d => (d.snap_index + 1) * colWidth).strength(1)) // Lock X strictly to plate
    .force('y', d3.forceY(height / 2).strength(0.05));

  // Links as curved threads
  const link = g.append('g')
    .selectAll('path')
    .data(links)
    .enter().append('path')
    .attr('class', 'graph-link')
    .attr('stroke', 'rgba(167, 139, 250, 0.4)') // var(--accent-light) but semi-transparent
    .attr('stroke-width', 2)
    .attr('fill', 'none');

  function getNodeColor(d) {
    if (d.type === 'FOLDER' || d.type === 'ROOT') return 'var(--c-modified)';
    if (d.type === 'FILE') return 'var(--c-moved)';
    return 'var(--text-muted)';
  }

  // Nodes
  const node = g.append('g')
    .selectAll('g')
    .data(nodes)
    .enter().append('g')
    .attr('class', 'graph-node')
    .call(d3.drag()
      .on('start', e => { if (!e.active) simulation.alphaTarget(0.3).restart(); e.subject.fx = e.subject.x; e.subject.fy = e.subject.y; })
      .on('drag', e => { e.subject.fy = e.y; }) // Allow Y dragging only to maintain plates
      .on('end', e => { if (!e.active) simulation.alphaTarget(0); e.subject.fx = null; e.subject.fy = null; }));

  node.append('circle')
    .attr('r', 6)
    .attr('fill', getNodeColor)
    .attr('stroke', 'var(--bg-deep)');

  node.append('text')
    .attr('x', 10)
    .attr('y', 3)
    .text(d => d.name);

  simulation.on('tick', () => {
    link.attr('d', d => {
      // Curved thread through hole
      const dx = d.target.x - d.source.x;
      const dy = d.target.y - d.source.y;
      return `M${d.source.x},${d.source.y} C${d.source.x + dx/2},${d.source.y} ${d.target.x - dx/2},${d.target.y} ${d.target.x},${d.target.y}`;
    });
    node.attr('transform', d => `translate(${d.x},${d.y})`);
  });
}
