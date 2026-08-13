document.addEventListener('DOMContentLoaded', () => {
    const navItems = document.querySelectorAll('.nav-item');
    const views = document.querySelectorAll('.view');
    const pageTitle = document.getElementById('page-title');
    const terminalPanel = document.getElementById('terminal-panel');
    const toggleTerminalBtn = document.getElementById('toggle-terminal');
    const closeTerminalBtn = document.getElementById('close-terminal');
    const terminalOutput = document.getElementById('terminal-output');
    const terminalInput = document.getElementById('terminal-input');
    const sendBtn = document.getElementById('send-btn');
    const contextLabel = document.getElementById('terminal-context');
    const leadModal = document.getElementById('lead-modal');
    const modalClose = document.getElementById('modal-close');
    const modalCloseBtn = document.getElementById('modal-close-btn');
    const modalBrief = document.getElementById('modal-brief');
    const modalTitle = document.getElementById('modal-title');
    const modalBody = document.getElementById('modal-body');

    let allLeads = [];
    let currentLead = null;
    let currentView = 'dashboard';
    let termHistory = JSON.parse(localStorage.getItem('leadterm_history') || '[]');
    let histIdx = -1;
    let chatMode = 'internal';

    // ── Theme Toggle ──
    const themeToggle = document.getElementById('theme-toggle');
    const themeIcon = document.getElementById('theme-icon');
    const savedTheme = localStorage.getItem('leadterm_theme') || 'dark';
    document.documentElement.setAttribute('data-theme', savedTheme);
    updateThemeIcon(savedTheme);

    themeToggle.addEventListener('click', () => {
        const current = document.documentElement.getAttribute('data-theme');
        const next = current === 'dark' ? 'light' : 'dark';
        document.documentElement.setAttribute('data-theme', next);
        localStorage.setItem('leadterm_theme', next);
        updateThemeIcon(next);
    });

    function updateThemeIcon(theme) {
        if (themeIcon) themeIcon.innerHTML = theme === 'dark' ? '&#9790;' : '&#9728;';
    }

    navItems.forEach(item => {
        item.addEventListener('click', (e) => {
            e.preventDefault();
            switchView(item.dataset.view);
        });
    });

    document.querySelectorAll('.view-tabs .tab-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            filterMeetings(btn.dataset.filter);
        });
    });

    function switchView(view) {
        navItems.forEach(n => n.classList.remove('active'));
        views.forEach(v => v.classList.remove('active'));
        document.querySelector(`[data-view="${view}"]`).classList.add('active');
        document.getElementById(`view-${view}`).classList.add('active');
        currentView = view;
        const addUserModal = document.getElementById('add-user-modal');
        if (addUserModal) addUserModal.classList.remove('active');
        const titles = { dashboard: 'Dashboard', leads: 'Leads', companies: 'Companies', pipeline: 'Pipeline', analytics: 'Analytics', briefs: 'MeetingBriefs', meetings: 'Meetings', admin: 'Admin' };
        pageTitle.textContent = titles[view] || view;
        contextLabel.textContent = `Viewing: ${titles[view]}`;
        if (view === 'dashboard') loadDashboard();
        if (view === 'leads') loadLeads();
        if (view === 'companies') loadCompanies();
        if (view === 'pipeline') loadPipeline();
        if (view === 'analytics') loadAnalytics();
        if (view === 'briefs') loadBriefs();
        if (view === 'meetings') loadMeetingsView();
        if (view === 'campaigns') loadCampaignsView();
        if (view === 'admin') loadAdmin();
    }

    toggleTerminalBtn.addEventListener('click', () => {
        terminalPanel.classList.toggle('open');
        toggleTerminalBtn.classList.toggle('active');
        if (terminalPanel.classList.contains('open')) terminalInput.focus();
    });
    closeTerminalBtn.addEventListener('click', () => {
        terminalPanel.classList.remove('open');
        toggleTerminalBtn.classList.remove('active');
    });

    terminalInput.addEventListener('keydown', async (e) => {
        if (e.key === 'Enter') { e.preventDefault(); await sendChat(); }
        else if (e.key === 'ArrowUp') { e.preventDefault(); if (histIdx < termHistory.length - 1) { histIdx++; terminalInput.value = termHistory[termHistory.length - 1 - histIdx]; } }
        else if (e.key === 'ArrowDown') { e.preventDefault(); if (histIdx > 0) { histIdx--; terminalInput.value = termHistory[termHistory.length - 1 - histIdx]; } else { histIdx = -1; terminalInput.value = ''; } }
    });
    sendBtn.addEventListener('click', sendChat);

    // ── Chat Mode Toggle ──
    const modeBtns = document.querySelectorAll('.mode-btn');
    modeBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            modeBtns.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            chatMode = btn.dataset.mode;
        });
    });

    const BOT_AVATAR_SVG = `<svg width="16" height="16" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg"><rect x="8" y="12" width="36" height="28" rx="4" stroke="currentColor" stroke-width="2"/><path d="M16 22L21 26L16 30" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/><line x1="25" y1="30" x2="34" y2="30" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/><path d="M44 26H50M50 26L55 21M50 26L55 31" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/><circle cx="57" cy="18" r="2.5" fill="currentColor"/><circle cx="57" cy="26" r="2.5" fill="currentColor"/><circle cx="57" cy="34" r="2.5" fill="currentColor"/></svg>`;

    async function sendChat() {
        const msg = terminalInput.value.trim();
        if (!msg) return;
        termHistory.push(msg);
        if (termHistory.length > 50) termHistory.shift();
        localStorage.setItem('leadterm_history', JSON.stringify(termHistory));
        histIdx = -1;
        terminalInput.value = '';

        const welcome = terminalOutput.querySelector('.chat-welcome');
        if (welcome) welcome.remove();

        addChatMsg(msg, 'user');

        // Slash commands are formatted instantly server-side (no LLM call),
        // so there's nothing to stream — use the plain endpoint for those.
        if (msg.startsWith('/')) {
            return sendChatBlocking(msg);
        }

        const typingId = showTyping();
        const modelSelector = document.getElementById('model-selector');
        const selectedModel = modelSelector ? modelSelector.value : 'qwen2.5:7b';

        try {
            const r = await fetch('/api/chat/stream', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ message: msg, view: currentView, model: selectedModel, mode: chatMode })
            });
            if (!r.ok || !r.body) throw new Error('stream unavailable');

            removeTyping(typingId);
            const bubble = addStreamingBotMsg();
            const reader = r.body.getReader();
            const decoder = new TextDecoder();
            let full = '';
            while (true) {
                const { done, value } = await reader.read();
                if (done) break;
                full += decoder.decode(value, { stream: true });
                bubble.innerHTML = formatBotText(full);
                scrollTerm();
            }
            if (!full.trim()) {
                bubble.parentElement.parentElement.remove();
                addChatMsg('(no response)', 'bot', 'error');
            }
        } catch (err) {
            // Streaming unavailable or failed mid-response — fall back to
            // the regular blocking endpoint so the user still gets an answer.
            removeTyping(typingId);
            const partial = terminalOutput.querySelector('.chat-msg-bot:last-child');
            if (partial && partial.querySelector('.msg-bubble-bot')?.textContent.trim()) {
                // Partial content already streamed in — leave it, don't retry.
                return;
            }
            if (partial) partial.remove();
            await sendChatBlocking(msg);
        }
    }

    async function sendChatBlocking(msg) {
        const typingId = showTyping();
        try {
            const modelSelector = document.getElementById('model-selector');
            const selectedModel = modelSelector ? modelSelector.value : 'qwen2.5:7b';
            const r = await fetch('/api/chat', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ message: msg, view: currentView, model: selectedModel, mode: chatMode })
            });
            const d = await r.json();
            removeTyping(typingId);
            addChatMsg(d.response, 'bot', d.type);
        } catch (err) {
            removeTyping(typingId);
            addChatMsg(`Error: ${err.message}`, 'bot', 'error');
        }
    }

    function addStreamingBotMsg() {
        const div = document.createElement('div');
        div.className = 'chat-msg chat-msg-bot';
        div.innerHTML = `<div class="msg-avatar">${BOT_AVATAR_SVG}</div><div class="msg-content"><div class="msg-name">Lead Terminal</div><pre class="msg-bubble-bot"></pre></div>`;
        terminalOutput.appendChild(div);
        scrollTerm();
        return div.querySelector('.msg-bubble-bot');
    }

    function addChatMsg(text, sender, type = '') {
        const div = document.createElement('div');
        div.className = `chat-msg chat-msg-${sender}`;
        if (sender === 'user') {
            div.innerHTML = `<div class="msg-bubble">${esc(text)}</div>`;
        } else {
            const bubbleClass = type === 'error' ? 'msg-bubble-bot error' : 'msg-bubble-bot';
            div.innerHTML = `<div class="msg-avatar">${BOT_AVATAR_SVG}</div><div class="msg-content"><div class="msg-name">Lead Terminal</div><pre class="${bubbleClass}">${formatBotText(text)}</pre></div>`;
        }
        terminalOutput.appendChild(div);
        scrollTerm();
    }

    // Escapes a URL for safe use inside an href="..." attribute. esc() (used
    // to escape the surrounding text) only encodes text-node characters
    // (&, <, >) per HTML serialization rules — it does NOT encode quotes,
    // which are what actually matter for breaking out of an attribute value.
    function safeAttr(url) {
        return url.replace(/"/g, '&quot;').replace(/'/g, '&#39;');
    }

    // Groups consecutive "- "/"* "/"1. " lines into <ul>/<ol> blocks.
    function renderMdLists(html) {
        const lines = html.split('\n');
        const out = [];
        let buf = [];
        let type = null;
        function flush() {
            if (!buf.length) return;
            const tag = type === 'ol' ? 'ol' : 'ul';
            out.push(`<${tag} class="md-list">${buf.map(li => `<li>${li}</li>`).join('')}</${tag}>`);
            buf = [];
            type = null;
        }
        for (const line of lines) {
            const bullet = line.match(/^\s*[-*]\s+(.+)$/);
            const numbered = line.match(/^\s*\d+\.\s+(.+)$/);
            if (bullet) {
                if (type === 'ol') flush();
                type = 'ul';
                buf.push(bullet[1]);
            } else if (numbered) {
                if (type === 'ul') flush();
                type = 'ol';
                buf.push(numbered[1]);
            } else {
                flush();
                out.push(line);
            }
        }
        flush();
        return out.join('\n');
    }

    // Small self-contained markdown-to-HTML formatter for chat responses:
    // covers headers, bold, inline/fenced code, links, bare URLs, and lists.
    // No external library — text is HTML-escaped first (esc()), and markup
    // is only ever built from that already-escaped string, so raw model
    // output can't inject HTML/script into the page.
    function formatBotText(text) {
        let escaped = esc(text);

        // Stash code/link spans behind NUL-delimited placeholders so the
        // later bold/header/list passes can't corrupt their contents.
        const stashed = [];
        const stash = (html) => { stashed.push(html); return `\u0000${stashed.length - 1}\u0000`; };

        escaped = escaped.replace(/```([\s\S]*?)```/g, (_, code) => stash(`<code class="md-block">${code.trim()}</code>`));
        escaped = escaped.replace(/`([^`\n]+)`/g, (_, code) => stash(`<code>${code}</code>`));

        escaped = escaped.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, (_, label, url) =>
            stash(`<a href="${safeAttr(url)}" target="_blank" rel="noopener noreferrer">${label}</a>`));
        escaped = escaped.replace(/(^|[\s(])(https?:\/\/[^\s<>()]+)/g, (_, pre, url) =>
            `${pre}${stash(`<a href="${safeAttr(url)}" target="_blank" rel="noopener noreferrer">${url}</a>`)}`);

        escaped = escaped.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
        escaped = escaped.replace(/^#{1,3}\s+(.+)$/gm, '<strong>$1</strong>');
        escaped = renderMdLists(escaped);

        escaped = escaped.replace(/\u0000(\d+)\u0000/g, (_, i) => stashed[Number(i)]);
        return escaped;
    }

    function showTyping() {
        const id = 'typing-' + Date.now();
        const div = document.createElement('div');
        div.className = 'chat-msg chat-msg-bot';
        div.id = id;
        div.innerHTML = `<div class="msg-avatar">${BOT_AVATAR_SVG}</div><div class="msg-content"><div class="msg-name">Lead Terminal</div><div class="msg-bubble-bot"><div class="typing-indicator"><div class="typing-dot"></div><div class="typing-dot"></div><div class="typing-dot"></div></div></div></div>`;
        terminalOutput.appendChild(div);
        scrollTerm();
        return id;
    }

    function removeTyping(id) {
        const el = document.getElementById(id);
        if (el) el.remove();
    }

    function scrollTerm() { terminalOutput.scrollTop = terminalOutput.scrollHeight; }
    // esc() is defined once, further down (used throughout this whole
    // scope via function-declaration hoisting) — see the single
    // definition near the end of the file to avoid two definitions
    // silently overriding each other.

    document.querySelectorAll('.suggestion-chip').forEach(chip => {
        chip.addEventListener('click', async () => {
            terminalInput.value = chip.dataset.cmd;
            await sendChat();
        });
    });

    async function loadDashboard() {
        document.getElementById('industry-chart').innerHTML = '<div class="skeleton-card" style="height:80px"></div>';
        document.getElementById('recent-leads').innerHTML = '<div class="skeleton-card" style="height:80px"></div>';
        try {
            const r = await fetch('/api/stats');
            const s = await r.json();
            document.getElementById('stat-total').textContent = s.total || 0;
            document.getElementById('stat-industries').textContent = Object.keys(s.industries || {}).length;
            document.getElementById('stat-turnover').textContent = Object.keys(s.confidences || {})[0] || '—';

            const chartEl = document.getElementById('industry-chart');
            chartEl.innerHTML = '';
            const maxVal = Math.max(...Object.values(s.industries || {}), 1);
            const colors = ['var(--green)', 'var(--cyan)', 'var(--amber)', 'var(--purple)', 'var(--blue)'];
            let i = 0;
            for (const [ind, count] of Object.entries(s.industries || {})) {
                chartEl.innerHTML += `<div class="analytics-bar"><div class="analytics-bar-label">${ind || 'Unknown'}</div><div class="analytics-bar-track"><div class="analytics-bar-fill" style="width:${(count/maxVal)*100}%;background:${colors[i%colors.length]}"></div></div><div class="analytics-bar-value">${count}</div></div>`;
                i++;
            }

            const recentEl = document.getElementById('recent-leads');
            recentEl.innerHTML = '';
            if (!allLeads.length) await fetchLeads();
            allLeads.slice(-5).reverse().forEach(l => {
                const stage = l.stage || 'New';
                const stageColor = stage === 'New' ? 'var(--secondary)' : stage === 'Contacted' ? 'var(--amber)' : stage === 'Meeting Scheduled' ? 'var(--green)' : 'var(--purple)';
                recentEl.innerHTML += `<div style="padding:8px 0;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;cursor:pointer" onclick="document.querySelector('[data-view=\\'leads\\']').click()"><span style="font-weight:500">${esc(l.lead?.name || '—')}</span><span style="font-size:11px;padding:2px 8px;border-radius:10px;background:${stageColor}22;color:${stageColor}">${stage}</span></div>`;
            });
            if (!allLeads.length) recentEl.innerHTML = '<div class="empty-state"><p>No leads yet.</p></div>';
        } catch { document.getElementById('stat-total').textContent = '?'; }
        loadUpcomingMeetings();
        loadCalendarStatus();
        loadCampaignStatsWidget();
        loadCsvCampaignSelect();
    }

    async function loadCampaignStatsWidget() {
        const el = document.getElementById('campaign-stats-widget');
        if (!el) return;
        el.innerHTML = '<div class="skeleton-card" style="height:60px"></div>';
        try {
            const r = await fetch('/api/campaigns');
            const d = await r.json();
            const camps = d.campaigns || [];
            document.getElementById('stat-campaigns').textContent = camps.length;
            if (!camps.length) { el.innerHTML = '<div class="empty-state"><p>No campaigns yet. Import a CSV to create one.</p></div>'; return; }
            el.innerHTML = camps.map(c => {
                const stats = c.stats || {};
                const total = stats.total_leads || 0;
                return `<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid var(--glass-border)">
                    <div><strong>${esc(c.name)}</strong> <span class="platform-badge ${c.platform}">${c.platform}</span></div>
                    <div style="text-align:right"><span style="font-weight:600">${total}</span> leads</div>
                </div>`;
            }).join('');
        } catch { el.innerHTML = '<p class="muted">Could not load campaigns</p>'; }
    }

    async function fetchLeads() {
        try { const r = await fetch('/api/leads'); const d = await r.json(); allLeads = d.leads || []; } catch { allLeads = []; }
    }

    let currentCampaignFilter = '';

    async function loadCampaignFilter() {
        const sel = document.getElementById('leads-campaign-filter');
        if (!sel) return;
        try {
            const r = await fetch('/api/campaigns');
            const d = await r.json();
            const camps = d.campaigns || [];
            sel.innerHTML = '<option value="">All Campaigns</option>' + camps.map(c => `<option value="${c.id}">${esc(c.name)}</option>`).join('');
        } catch {}
    }

    window.filterLeadsByCampaign = function(campaignId) {
        currentCampaignFilter = campaignId;
        filterLeads();
    };

    window.filterLeads = function() {
        const stage = document.getElementById('leads-stage-filter')?.value || '';
        const confidence = document.getElementById('leads-confidence-filter')?.value || '';
        const source = document.getElementById('leads-source-filter')?.value || '';
        const tier = document.getElementById('leads-turnover-filter')?.value || '';
        const search = (document.getElementById('leads-search')?.value || '').trim().toLowerCase();

        let filtered = allLeads;

        if (currentCampaignFilter) {
            filtered = filtered.filter(l => l.campaign_id === currentCampaignFilter);
        }
        if (stage) {
            filtered = filtered.filter(l => (l.stage || 'New') === stage);
        }
        if (confidence) {
            filtered = filtered.filter(l => (l.confidence || l.recommendation?.confidence || '') === confidence);
        }
        if (source) {
            filtered = source === 'organic'
                ? filtered.filter(l => !!l.meta_campaign?.is_organic)
                : filtered.filter(l => (l.meta?.platform || '') === source);
        }
        if (tier) {
            filtered = filtered.filter(l => (l.meta?.turnover_tier || '') === tier);
        }
        if (search) {
            filtered = filtered.filter(l => {
                const s = `${l.lead?.name || ''} ${l.lead?.company || ''} ${l.lead?.email || ''} ${l.lead?.phone || ''}`.toLowerCase();
                return s.includes(search);
            });
        }

        leadsFiltered = filtered;
        leadsPage = 1;
        renderLeadsTable();
    };

    let leadsFiltered = [];
    let leadsPage = 1;
    const LEADS_PAGE_SIZE = 50;

    function renderLeadsTable() {
        const tbody = document.getElementById('leads-tbody');
        const leads = leadsFiltered;
        if (!leads.length) {
            tbody.innerHTML = '<tr><td colspan="9"><div class="empty-state"><p>No leads found.</p></div></td></tr>';
            renderLeadsPagination(0, 0);
            return;
        }

        const totalPages = Math.ceil(leads.length / LEADS_PAGE_SIZE);
        if (leadsPage > totalPages) leadsPage = totalPages;
        if (leadsPage < 1) leadsPage = 1;
        const start = (leadsPage - 1) * LEADS_PAGE_SIZE;
        const pageLeads = leads.slice(start, start + LEADS_PAGE_SIZE);

        const rows = pageLeads.map(l => {
            const rec = l.recommendation;
            const confLevel = l.confidence || rec?.confidence || '';
            const confBadge = renderConfidenceBadge(confLevel);
            const stage = l.stage || 'New';
            const stageClass = `stage-${stage.toLowerCase().replace(/\s+/g, '-')}`;
            const meta = l.meta || {};
            const leadSource = meta.lead_source || '—';
            const sourceClass = leadSource.includes('FB') ? 'source-meta-fb' : leadSource.includes('IG') ? 'source-meta-ig' : '';
            const meetingStatus = meta.meeting_status || 'unknown';
            const meetingClass = meetingStatus === 'scheduled' ? 'meeting-scheduled' : meetingStatus === 'missed' ? 'meeting-missed' : '';
            const turnoverTier = meta.turnover_tier || '—';
            const tierClass = turnoverTier === 'A' ? 'tier-a' : turnoverTier === 'B' ? 'tier-b' : turnoverTier === 'C' ? 'tier-c' : '';
            return `<tr><td><strong>${esc(l.lead?.name || '—')}</strong></td><td class="company">${esc(l.lead?.company || '—')}</td><td><span class="source-badge ${sourceClass}">${esc(leadSource)}</span></td><td class="turnover">${esc(l.lead?.turnover || '—')}</td><td><span class="meeting-badge ${meetingClass}">${esc(meetingStatus)}</span></td><td><span class="tier-badge ${tierClass}">${esc(turnoverTier)}</span></td><td>${confBadge} ${esc(rec?.primary_vertical || '—')}</td><td><span class="stage-badge ${stageClass}">${stage}</span></td><td><button class="btn btn-view" onclick="openLeadModal('${l.id}')">View</button></td></tr>`;
        });
        tbody.innerHTML = rows.join('');
        renderLeadsPagination(leads.length, totalPages);
    }

    function renderLeadsPagination(total, totalPages) {
        const el = document.getElementById('leads-pagination');
        if (!el) return;
        if (!total) { el.innerHTML = ''; return; }
        let btns = `<span style="font-size:12px;color:var(--text-muted);padding:0 8px">${total} lead${total === 1 ? '' : 's'}</span>`;
        if (totalPages > 1) {
            if (leadsPage > 1) btns += `<button class="btn btn-sm" onclick="goToLeadsPage(${leadsPage - 1})">Prev</button>`;
            btns += `<span style="font-size:12px;color:var(--text-muted);padding:0 8px">${leadsPage} / ${totalPages}</span>`;
            if (leadsPage < totalPages) btns += `<button class="btn btn-sm" onclick="goToLeadsPage(${leadsPage + 1})">Next</button>`;
        }
        el.innerHTML = btns;
    }

    window.goToLeadsPage = function(page) { leadsPage = page; renderLeadsTable(); };

    async function loadLeads() {
        document.getElementById('leads-tbody').innerHTML = '<tr><td colspan="9" style="padding:6px 0"><div class="skeleton-card" style="height:36px;margin-bottom:6px"></div><div class="skeleton-card" style="height:36px;margin-bottom:6px"></div><div class="skeleton-card" style="height:36px"></div></td></tr>';
        await fetchLeads();
        await loadCampaignFilter();
        filterLeads();
    }

    async function loadCompanies() {
        const grid = document.getElementById('companies-grid');
        grid.innerHTML = Array(6).fill('<div class="skeleton-card"></div>').join('');
        await fetchLeads();
        grid.innerHTML = '';
        if (!allLeads.length) { grid.innerHTML = '<div class="empty-state"><p>No companies found.</p></div>'; return; }
        allLeads.forEach(l => {
            const rec = l.recommendation;
            const confLevel = l.confidence || rec?.confidence || '';
            const confBadge = renderConfidenceBadge(confLevel, { glow: true });
            const turnoverHtml = l.lead?.turnover ? `<div class="company-card-turnover">${esc(l.lead.turnover)}</div>` : '';
            grid.innerHTML += `<div class="company-card" onclick="openLeadModal('${l.id}')"><div class="company-card-name">${esc(l.lead?.company || '—')}</div><div class="company-card-industry">${confBadge} ${esc(l.company_profile?.industry || '—')}</div>${turnoverHtml}<div class="company-card-meta"><span>${(l.company_profile?.services||[]).length} services</span><span>${esc(l.stage || 'New')}</span></div></div>`;
        });
    }

    async function loadPipeline() {
        const stages = { 'New': 'new', 'Contacted': 'contacted', 'Meeting Scheduled': 'meeting', 'Closed': 'closed' };
        Object.values(stages).forEach(s => { document.getElementById(`pipe-${s}-cards`).innerHTML = '<div class="skeleton-card" style="height:70px"></div>'; });
        await fetchLeads();
        Object.values(stages).forEach(s => { document.getElementById(`pipe-${s}-cards`).innerHTML = ''; document.getElementById(`pipe-${s}`).textContent = '0'; });

        const stageCounts = { 'New': 0, 'Contacted': 0, 'Meeting Scheduled': 0, 'Closed': 0 };
        allLeads.forEach(l => {
            const stage = l.stage || 'New';
            const stageKey = stages[stage] || 'new';
            stageCounts[stage] = (stageCounts[stage] || 0) + 1;
            const rec = l.recommendation;
            const confLevel = l.confidence || rec?.confidence || '';
            const confBadge = renderConfidenceBadge(confLevel);
            const card = `<div class="pipe-card" onclick="openLeadModal('${l.id}')" style="cursor:pointer"><div class="pipe-card-name">${esc(l.lead?.name||'—')}</div><div class="pipe-card-company">${esc(l.lead?.company||'—')}</div><div style="display:flex;justify-content:space-between;align-items:center;margin-top:6px">${confBadge}${l.lead?.turnover?`<span class="pipe-card-turnover">${esc(l.lead.turnover)}</span>`:''}</div></div>`;
            document.getElementById(`pipe-${stageKey}-cards`).innerHTML += card;
        });

        Object.entries(stageCounts).forEach(([stage, count]) => {
            if (count === 0) document.getElementById(`pipe-${stages[stage]}-cards`).innerHTML = '<p class="muted" style="font-size:11px;text-align:center;padding:16px 0">No leads in this stage.</p>';
        });

        Object.entries(stageCounts).forEach(([stage, count]) => {
            const key = stages[stage];
            document.getElementById(`pipe-${key}`).textContent = count;
        });
    }

    async function loadAnalytics() {
        const el = document.getElementById('analytics-content');
        el.innerHTML = Array(3).fill('<div class="skeleton-card"></div>').join('');
        try {
            const r = await fetch('/api/stats');
            const s = await r.json();
            if (!Object.keys(s.industries||{}).length && !Object.keys(s.confidences||{}).length && !Object.keys(s.stages||{}).length) {
                el.innerHTML = '<div class="empty-state"><p>No data yet — ingest some leads to see analytics.</p></div>';
                return;
            }
            el.innerHTML = '';
            const colors = ['var(--green)', 'var(--cyan)', 'var(--amber)', 'var(--purple)', 'var(--blue)'];

            let indHtml = '<div class="analytics-card"><h3>Leads by Industry</h3>';
            const indMax = Math.max(...Object.values(s.industries||{}), 1);
            let ci = 0;
            for (const [ind, count] of Object.entries(s.industries||{})) {
                indHtml += `<div class="analytics-bar"><div class="analytics-bar-label">${ind||'Unknown'}</div><div class="analytics-bar-track"><div class="analytics-bar-fill" style="width:${(count/indMax)*100}%;background:${colors[ci%colors.length]}"></div></div><div class="analytics-bar-value">${count}</div></div>`;
                ci++;
            }
            el.innerHTML += indHtml + '</div>';

            let turnHtml = '<div class="analytics-card"><h3>Confidence Distribution</h3>';
            const turnMax = Math.max(...Object.values(s.confidences||{}), 1);
            ci = 0;
            const confColors = {'High': 'var(--green)', 'Medium': 'var(--amber)', 'Low': 'var(--red)'};
            for (const [conf, count] of Object.entries(s.confidences||{})) {
                turnHtml += `<div class="analytics-bar"><div class="analytics-bar-label">${conf||'Unknown'}</div><div class="analytics-bar-track"><div class="analytics-bar-fill" style="width:${(count/turnMax)*100}%;background:${confColors[conf]||colors[ci%colors.length]}"></div></div><div class="analytics-bar-value">${count}</div></div>`;
                ci++;
            }
            el.innerHTML += turnHtml + '</div>';

            let stageHtml = '<div class="analytics-card"><h3>Pipeline Stages</h3>';
            const stageMax = Math.max(...Object.values(s.stages||{}), 1);
            ci = 0;
            for (const [stage, count] of Object.entries(s.stages||{})) {
                stageHtml += `<div class="analytics-bar"><div class="analytics-bar-label">${stage||'Unknown'}</div><div class="analytics-bar-track"><div class="analytics-bar-fill" style="width:${(count/stageMax)*100}%;background:${colors[ci%colors.length]}"></div></div><div class="analytics-bar-value">${count}</div></div>`;
                ci++;
            }
            el.innerHTML += stageHtml + '</div>';
        } catch {}
    }

    window.openLeadModal = function(idOrIdx) {
        // Accepts either a lead id (string — used by rendered onclick
        // handlers, immune to allLeads being reassigned/reordered after
        // render) or a numeric array index (used by call sites that just
        // freshly computed it, e.g. right after updating allLeads in place).
        const l = typeof idOrIdx === 'string' ? allLeads.find(x => x.id === idOrIdx) : allLeads[idOrIdx];
        if (!l) return;
        currentLead = l;
        modalTitle.textContent = l.lead?.company || 'Lead Details';
        let html = '';

        const stage = l.stage || 'New';
        html += `<div class="detail-row"><div class="detail-label">Pipeline Stage</div><div class="detail-value"><select id="edit-stage" class="stage-select">
            ${['New','Contacted','Meeting Scheduled','Closed'].map(s => `<option value="${s}" ${s===stage?'selected':''}>${s}</option>`).join('')}
        </select></div></div>`;

        html += `<div class="detail-row"><div class="detail-label">Source</div><div class="detail-value">${esc(l.source || 'unknown')}</div></div>`;

        const editableFields = [
            ['name', 'Name', l.lead?.name, 'text'],
            ['phone', 'Phone', l.lead?.phone, 'text'],
            ['email', 'Email', l.lead?.email, 'email'],
            ['company', 'Company', l.lead?.company, 'text'],
            ['website', 'Website', l.lead?.website, 'url'],
            ['business_model', 'Business Model', l.lead?.business_model, 'select', ['B2B','B2C','Service Based','']],
            ['turnover', 'Turnover', l.lead?.turnover, 'text'],
            ['meeting_time', 'Meeting Time', l.lead?.meeting_time, 'text'],
            ['industry', 'Industry', l.company_profile?.industry, 'text'],
            ['location', 'Location', l.company_profile?.location, 'text'],
        ];
        editableFields.forEach(([key, label, value, type, options]) => {
            const v = esc(value || '');
            if (type === 'select') {
                html += `<div class="detail-row"><div class="detail-label">${label}</div><div class="detail-value"><select id="edit-${key}" class="edit-input">${options.map(o => `<option value="${o}" ${o===value?'selected':''}>${o||'—'}</option>`).join('')}</select></div></div>`;
            } else {
                html += `<div class="detail-row"><div class="detail-label">${label}</div><div class="detail-value"><input id="edit-${key}" type="${type}" value="${v}" class="edit-input"></div></div>`;
            }
        });

        const meta = l.meta || {};
        if (meta.lead_source || meta.meeting_status !== 'unknown' || meta.turnover_tier) {
            html += '<div class="section-title">CSV Pipeline Data</div>';
            if (meta.lead_source) html += `<div class="detail-row"><div class="detail-label">Lead Source</div><div class="detail-value"><span class="source-badge ${meta.lead_source.includes('FB') ? 'source-meta-fb' : 'source-meta-ig'}">${esc(meta.lead_source)}</span></div></div>`;
            if (meta.turnover_tier) html += `<div class="detail-row"><div class="detail-label">Turnover Tier</div><div class="detail-value"><span class="tier-badge tier-${meta.turnover_tier.toLowerCase()}">${esc(meta.turnover_tier)}</span></div></div>`;
            html += `<div class="detail-row"><div class="detail-label">Meeting Status</div><div class="detail-value"><select id="edit-meeting_status" class="edit-input"><option value="unknown" ${meta.meeting_status==='unknown'?'selected':''}>Unknown</option><option value="scheduled" ${meta.meeting_status==='scheduled'?'selected':''}>Scheduled</option><option value="missed" ${meta.meeting_status==='missed'?'selected':''}>Missed</option></select></div></div>`;
            html += `<div class="detail-row"><div class="detail-label">Meeting Date</div><div class="detail-value"><input id="edit-meeting_date" type="date" value="${esc(meta.meeting_date || '')}" class="edit-input"></div></div>`;
            if (meta.lead_freshness) html += `<div class="detail-row"><div class="detail-label">Freshness</div><div class="detail-value"><span class="freshness-badge freshness-${meta.lead_freshness}">${esc(meta.lead_freshness)}</span></div></div>`;
            if (meta.lead_age_hours) html += `<div class="detail-row"><div class="detail-label">Lead Age</div><div class="detail-value">${meta.lead_age_hours}h</div></div>`;
            if (meta.is_corporate_email) html += `<div class="detail-row"><div class="detail-label">Corporate Email</div><div class="detail-value"><span class="corp-email-badge">Yes</span></div></div>`;
            if (meta.linkedin_score > 0) html += `<div class="detail-row"><div class="detail-label">LinkedIn Score</div><div class="detail-value"><span class="linkedin-score-badge">${meta.linkedin_score}/3</span></div></div>`;
            if (meta.company_linkedin) html += `<div class="detail-row"><div class="detail-label">Company LinkedIn</div><div class="detail-value"><a href="${esc(meta.company_linkedin)}" target="_blank" class="link-external">View Profile</a></div></div>`;
            if (meta.personal_linkedin) html += `<div class="detail-row"><div class="detail-label">Personal LinkedIn</div><div class="detail-value"><a href="${esc(meta.personal_linkedin)}" target="_blank" class="link-external">View Profile</a></div></div>`;
        }

        if (l.campaign_id || l.meta_campaign) {
            const mc = l.meta_campaign || {};
            html += '<div class="section-title">Campaign Attribution</div>';
            if (mc.name || l.campaign_id) html += `<div class="detail-row"><div class="detail-label">Campaign</div><div class="detail-value">${esc(mc.name || l.campaign_id)}</div></div>`;
            if (mc.ad_name) html += `<div class="detail-row"><div class="detail-label">Ad</div><div class="detail-value">${esc(mc.ad_name)}</div></div>`;
            if (mc.adset_name) html += `<div class="detail-row"><div class="detail-label">Ad Set</div><div class="detail-value">${esc(mc.adset_name)}</div></div>`;
            if (mc.form_name) html += `<div class="detail-row"><div class="detail-label">Form</div><div class="detail-value">${esc(mc.form_name)}</div></div>`;
            if (mc.is_organic !== undefined) html += `<div class="detail-row"><div class="detail-label">Organic</div><div class="detail-value">${mc.is_organic ? 'Yes' : 'No'}</div></div>`;
        }

        const cp = l.company_profile||{};
        const an = l.analysis||{};
        if (cp.about_us) html += `<div class="section-title">Company Profile</div><div class="detail-row"><div class="detail-label">About</div><div class="detail-value"><textarea id="edit-about_us" class="edit-input edit-textarea">${esc(cp.about_us)}</textarea></div></div>`;
        if (cp.services?.length) { html += `<div class="section-title">Services</div><div class="tag-list">`; cp.services.slice(0,8).forEach(s => { html += `<span class="tag">${esc(s)}</span>`; }); html += '</div>'; }
        if (an.pain_points?.length) { html += `<div class="section-title">Pain Points</div><div class="tag-list">`; an.pain_points.forEach(p => { html += `<span class="tag tag-danger">${esc(p.title)}</span>`; }); html += '</div>'; }
        if (an.growth_opportunities?.length) { html += `<div class="section-title">Growth Opportunities</div><div class="tag-list">`; an.growth_opportunities.forEach(o => { html += `<span class="tag tag-success">${esc(o.title)}</span>`; }); html += '</div>'; }
        if (an.competitor_context?.length) { html += `<div class="section-title">Competitors</div><div class="tag-list">`; an.competitor_context.forEach(c => { html += `<span class="tag">${esc(c)}</span>`; }); html += '</div>'; }
        if (an.software_opportunity?.total_estimate) { html += `<div class="section-title">Software Opportunity</div><div class="detail-row"><div class="detail-label">Estimate</div><div class="detail-value" style="color:var(--amber);font-weight:600">${esc(an.software_opportunity.total_estimate)}</div></div>`; }

        const rec = l.recommendation;
        const confLevel = l.confidence || rec?.confidence || '';
        const confScore = l.confidence_score || rec?.confidence_score || 0;
        if (rec && rec.primary_vertical) {
            html += `<div class="section-title">Recommendation</div>`;
            html += `<div class="detail-row"><div class="detail-label">Primary</div><div class="detail-value" style="color:var(--secondary);font-weight:600">${esc(rec.primary_vertical)}</div></div>`;
            if (rec.secondary_verticals?.length) html += `<div class="detail-row"><div class="detail-label">Secondary</div><div class="detail-value">${esc(rec.secondary_verticals.join(', '))}</div></div>`;
            html += `<div class="detail-row"><div class="detail-label">Confidence</div><div class="detail-value">${renderConfidenceBadge(confLevel)} <span class="muted">(${confScore} pts)</span></div></div>`;
            if (rec.reasons?.length) {
                html += `<div style="margin-top:8px;font-size:11px;color:var(--gray)">`;
                rec.reasons.forEach(r => { html += `<div style="margin-bottom:3px">• ${esc(r)}</div>`; });
                html += '</div>';
            }
        } else if (confLevel) {
            html += `<div class="section-title">Recommendation</div>`;
            html += `<div class="detail-row"><div class="detail-label">Confidence</div><div class="detail-value">${renderConfidenceBadge(confLevel)} <span class="muted">(${confScore} pts)</span></div></div>`;
        }

        const outcome = l.outcome || '';
        html += `<div class="section-title">Meeting Outcome</div>`;
        html += `<div class="detail-row"><div class="detail-label">Outcome</div><div class="detail-value">
            <select id="edit-outcome" class="edit-input" style="display:inline-block;width:auto;margin-right:8px">
                <option value="" ${outcome===''?'selected':''}>Not set</option>
                <option value="won" ${outcome==='won'?'selected':''}>Won</option>
                <option value="lost" ${outcome==='lost'?'selected':''}>Lost</option>
                <option value="no_show" ${outcome==='no_show'?'selected':''}>No-show</option>
            </select>
            <button class="btn btn-xs" id="btn-set-outcome" onclick="setLeadOutcome()">Set Outcome</button>
        </div></div>`;
        html += `<p class="muted" style="font-size:11px;margin:2px 0 0">Recording an outcome recomputes this lead's recommendation confidence.</p>`;

        html += '<div class="section-title">Scheduled Meetings</div>';
        html += '<div id="lead-meetings-list" class="lead-meetings-list"><p class="muted" style="font-size:11px">Loading meetings...</p></div>';

        modalBody.innerHTML = html;
        loadLeadMeetings(l.id);
        leadModal.classList.add('active');
    };

    window.saveLead = async function() {
        if (!currentLead) return;
        const btn = document.getElementById('modal-save');
        btn.disabled = true;
        btn.textContent = 'Saving...';

        // Stage is intentionally excluded from `fields` — it goes through the
        // dedicated /stage endpoint below, which validates against the legal
        // stage list and logs a "stage_changed" interaction. The generic
        // /api/leads/<id> update endpoint silently ignores unknown fields,
        // so sending stage there was a no-op that never persisted.
        const newStage = document.getElementById('edit-stage')?.value || currentLead.stage;
        const fields = {
            name: document.getElementById('edit-name')?.value || '',
            phone: document.getElementById('edit-phone')?.value || '',
            email: document.getElementById('edit-email')?.value || '',
            company: document.getElementById('edit-company')?.value || '',
            website: document.getElementById('edit-website')?.value || '',
            business_model: document.getElementById('edit-business_model')?.value || '',
            turnover: document.getElementById('edit-turnover')?.value || '',
            meeting_time: document.getElementById('edit-meeting_time')?.value || '',
            industry: document.getElementById('edit-industry')?.value || '',
            location: document.getElementById('edit-location')?.value || '',
            about_us: document.getElementById('edit-about_us')?.value || '',
            meeting_status: document.getElementById('edit-meeting_status')?.value || 'unknown',
            meeting_date: document.getElementById('edit-meeting_date')?.value || '',
        };

        try {
            const r = await fetch(`/api/leads/${currentLead.id}`, {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(fields)
            });
            const d = await r.json();

            let stageOk = true;
            if (newStage && newStage !== currentLead.stage) {
                const sr = await fetch(`/api/leads/${currentLead.id}/stage`, {
                    method: 'PUT',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ stage: newStage })
                });
                const sd = await sr.json();
                stageOk = !!sd.success;
            }

            if (d.success && stageOk) {
                btn.textContent = 'Saved!';
                const idx = allLeads.findIndex(l => l.id === currentLead.id);
                if (idx !== -1) {
                    allLeads[idx].stage = newStage;
                    currentLead.stage = newStage;
                    allLeads[idx].lead.name = fields.name;
                    allLeads[idx].lead.phone = fields.phone;
                    allLeads[idx].lead.email = fields.email;
                    allLeads[idx].lead.company = fields.company;
                    allLeads[idx].lead.website = fields.website;
                    allLeads[idx].lead.business_model = fields.business_model;
                    allLeads[idx].lead.turnover = fields.turnover;
                    allLeads[idx].lead.meeting_time = fields.meeting_time;
                    allLeads[idx].company_profile.industry = fields.industry;
                    allLeads[idx].company_profile.location = fields.location;
                    allLeads[idx].company_profile.about_us = fields.about_us;
                }
                showToast('Lead saved.', 'success');
                setTimeout(() => { btn.disabled = false; btn.textContent = 'Save'; }, 1500);
            } else {
                btn.textContent = 'Error';
                showToast(d.error || 'Failed to save lead.', 'error');
                setTimeout(() => { btn.disabled = false; btn.textContent = 'Save'; }, 2000);
            }
        } catch (err) {
            btn.textContent = 'Error';
            showToast('Failed to save lead.', 'error');
            setTimeout(() => { btn.disabled = false; btn.textContent = 'Save'; }, 2000);
        }
    };

    window.setLeadOutcome = async function() {
        if (!currentLead) return;
        const btn = document.getElementById('btn-set-outcome');
        const outcome = document.getElementById('edit-outcome')?.value || '';
        btn.disabled = true;
        btn.textContent = 'Saving...';
        try {
            const r = await fetch(`/api/leads/${currentLead.id}/outcome`, {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ outcome }),
            });
            const d = await r.json();
            if (r.ok && d.success) {
                currentLead.outcome = outcome;
                currentLead.recommendation = d.recommendation;
                currentLead.confidence = d.recommendation.confidence;
                currentLead.confidence_score = d.recommendation.confidence_score;
                const idx = allLeads.findIndex(l => l.id === currentLead.id);
                if (idx !== -1) allLeads[idx] = currentLead;
                showToast(`Outcome set to "${outcome || 'not set'}" — confidence now ${d.recommendation.confidence}.`, 'success');
                if (idx !== -1) openLeadModal(idx);
            } else {
                showToast(d.error || 'Failed to set outcome.', 'error');
            }
        } catch {
            showToast('Failed to set outcome.', 'error');
        } finally {
            btn.disabled = false;
            btn.textContent = 'Set Outcome';
        }
    };

    window.enrichLead = async function() {
        if (!currentLead) return;
        const btn = document.getElementById('modal-enrich');
        btn.disabled = true;
        btn.textContent = 'Enriching...';

        try {
            const r = await fetch(`/api/enrich/${currentLead.id}`, { method: 'POST' });
            const d = await r.json();
            if (d.success) {
                btn.textContent = 'Enriched!';
                const idx = allLeads.findIndex(l => l.id === currentLead.id);
                if (idx !== -1) {
                    const updatedLead = await fetch(`/api/leads/${currentLead.id}`).then(r => r.json());
                    allLeads[idx] = updatedLead;
                    openLeadModal(idx);
                }
                showToast('Lead enriched.', 'success');
                setTimeout(() => { btn.disabled = false; btn.textContent = 'Enrich'; }, 2000);
            } else {
                btn.textContent = d.error || 'Failed';
                showToast(d.error || 'Enrichment failed.', 'error');
                setTimeout(() => { btn.disabled = false; btn.textContent = 'Enrich'; }, 3000);
            }
        } catch (err) {
            btn.textContent = 'Error';
            showToast('Enrichment failed.', 'error');
            setTimeout(() => { btn.disabled = false; btn.textContent = 'Enrich'; }, 3000);
        }
    };

    modalClose.addEventListener('click', () => leadModal.classList.remove('active'));
    modalCloseBtn.addEventListener('click', () => leadModal.classList.remove('active'));
    leadModal.addEventListener('click', (e) => { if (e.target === leadModal) leadModal.classList.remove('active'); });

    modalBrief.addEventListener('click', async () => {
        if (!currentLead) return;
        const btn = modalBrief;
        btn.disabled = true;
        btn.textContent = 'Generating...';
        try {
            const r = await fetch(`/api/brief/${currentLead.id}`, { method: 'POST' });
            const d = await r.json();
            if (d.success && d.brief_body) {
                btn.textContent = 'Brief Ready!';
                setTimeout(() => { btn.disabled = false; btn.textContent = 'Generate Brief'; }, 2000);
                currentBrief = {
                    id: d.brief_id,
                    lead_id: currentLead.id,
                    brief_title: `Meeting Brief: ${currentLead.lead?.name || ''} — ${currentLead.lead?.company || ''}`,
                    brief_body: d.brief_body,
                    post_meeting: {},
                    version: 1,
                    founder_name: currentLead.lead?.name || '',
                    company_name: currentLead.lead?.company || '',
                };
                allBriefs.unshift(currentBrief);
                renderBriefDetail();
                document.getElementById('brief-modal').classList.add('active');
            } else {
                const errMsg = d.error || 'Failed to generate brief';
                btn.textContent = errMsg.length > 40 ? 'Failed' : errMsg;
                setTimeout(() => { btn.disabled = false; btn.textContent = 'Generate Brief'; }, 4000);
            }
        } catch (err) {
            btn.textContent = 'Error: ' + (err.message || 'Network');
            setTimeout(() => { btn.disabled = false; btn.textContent = 'Generate Brief'; }, 4000);
        }
    });

    document.getElementById('global-search').addEventListener('keydown', async (e) => {
        if (e.key === 'Enter') {
            const q = e.target.value.trim();
            if (!q) return;
            switchView('leads');
            leadsFiltered = allLeads.filter(l => {
                const s = `${l.lead?.name} ${l.lead?.company} ${l.company_profile?.industry} ${l.lead?.phone} ${l.lead?.email}`.toLowerCase();
                return s.includes(q.toLowerCase());
            });
            leadsPage = 1;
            renderLeadsTable();
        }
    });

    document.getElementById('btn-export-csv')?.addEventListener('click', () => { window.open('/api/download/datasets/leads_crm.csv', '_blank'); });

    let leadsSearchDebounce = null;
    document.getElementById('leads-search')?.addEventListener('input', () => {
        clearTimeout(leadsSearchDebounce);
        leadsSearchDebounce = setTimeout(filterLeads, 250);
    });

    const webhookUrl = `${window.location.origin}/api/ingest`;
    const webhookUrlEl = document.getElementById('webhook-url');
    if (webhookUrlEl) webhookUrlEl.textContent = webhookUrl;

    async function checkWebhookStatus() {
        const dot = document.getElementById('webhook-status-dot');
        try {
            const r = await fetch('/api/stats');
            if (r.ok) { dot?.classList.add('online'); dot?.classList.remove('offline'); }
            else { dot?.classList.add('offline'); dot?.classList.remove('online'); }
        } catch { dot?.classList.add('offline'); dot?.classList.remove('online'); }
    }
    checkWebhookStatus();

    document.getElementById('btn-copy-url')?.addEventListener('click', () => {
        navigator.clipboard.writeText(webhookUrl).then(() => {
            const btn = document.getElementById('btn-copy-url');
            btn.textContent = 'Copied!';
            setTimeout(() => btn.textContent = 'Copy', 1500);
        });
    });

    document.getElementById('btn-dashboard-upload')?.addEventListener('click', () => {
        document.getElementById('dashboard-upload-input')?.click();
    });

    document.getElementById('dashboard-upload-input')?.addEventListener('change', async (e) => {
        const file = e.target.files[0];
        if (!file) return;

        const statusEl = document.querySelector('.ingestion-card:first-child .ingestion-status');
        const btn = document.getElementById('btn-dashboard-upload');

        btn.disabled = true;
        btn.textContent = 'Uploading...';
        if (statusEl) { statusEl.textContent = ''; statusEl.className = 'ingestion-status'; }

        const formData = new FormData();
        formData.append('file', file);

        try {
            const r = await fetch('/api/upload-json', { method: 'POST', body: formData });
            const d = await r.json();

            if (d.status === 'success') {
                btn.textContent = 'Uploaded!';
                if (statusEl) { statusEl.textContent = `Ingested: ${d.lead_id} (${d.recommendation?.primary_vertical || 'N/A'})`; statusEl.className = 'ingestion-status success'; }
                fetchLeads();
                loadDashboard();
            } else if (d.status === 'duplicate') {
                btn.textContent = 'Duplicate';
                if (statusEl) { statusEl.textContent = d.message; statusEl.className = 'ingestion-status error'; }
            } else {
                btn.textContent = 'Error';
                if (statusEl) { statusEl.textContent = d.message || d.error || 'Unknown error'; statusEl.className = 'ingestion-status error'; }
            }
        } catch (err) {
            btn.textContent = 'Failed';
            if (statusEl) { statusEl.textContent = err.message; statusEl.className = 'ingestion-status error'; }
        }

        setTimeout(() => { btn.disabled = false; btn.textContent = 'Choose JSON File'; }, 2500);
        e.target.value = '';
    });

    document.getElementById('btn-import-csv')?.addEventListener('click', () => {
        document.getElementById('csv-upload-input')?.click();
    });

    document.getElementById('csv-upload-input')?.addEventListener('change', async (e) => {
        const file = e.target.files[0];
        if (!file) return;
        const btn = document.getElementById('btn-import-csv');
        const statusEl = document.getElementById('csv-import-status');
        const campaignId = document.getElementById('csv-campaign-select')?.value || '';
        btn.disabled = true;
        btn.textContent = 'Importing...';
        if (statusEl) { statusEl.textContent = ''; statusEl.className = 'ingestion-status'; }
        try {
            const fd = new FormData();
            fd.append('file', file);
            if (campaignId) fd.append('campaign_id', campaignId);
            const r = await fetch('/api/import-csv', { method: 'POST', body: fd });
            const d = await r.json();
            if (r.ok && !d.error) {
                btn.textContent = 'Imported!';
                const lines = [];
                if (d.success) lines.push(`${d.success} imported`);
                if (d.duplicate) lines.push(`${d.duplicate} duplicates`);
                if (d.added) lines.push(`${d.added} new`);
                if (statusEl) { statusEl.textContent = lines.join(', ') || 'Done'; statusEl.className = 'ingestion-status success'; }
                fetchLeads();
                loadDashboard();
            } else {
                btn.textContent = 'Failed';
                if (statusEl) { statusEl.textContent = d.error || 'Import failed'; statusEl.className = 'ingestion-status error'; }
            }
        } catch (err) {
            btn.textContent = 'Error';
            if (statusEl) { statusEl.textContent = err.message; statusEl.className = 'ingestion-status error'; }
        }
        setTimeout(() => { btn.disabled = false; btn.textContent = 'Choose CSV File'; }, 3000);
        e.target.value = '';
    });

    async function loadCsvCampaignSelect() {
        const sel = document.getElementById('csv-campaign-select');
        if (!sel) return;
        try {
            const r = await fetch('/api/campaigns');
            const d = await r.json();
            const camps = d.campaigns || [];
            sel.innerHTML = '<option value="">No campaign (auto-detect from CSV)</option>' + camps.map(c => `<option value="${c.id}">${esc(c.name)}</option>`).join('');
        } catch {}
    }

    document.getElementById('btn-reload-dataset')?.addEventListener('click', async () => {
        const btn = document.getElementById('btn-reload-dataset');
        const statusEl = document.getElementById('reload-status');
        btn.disabled = true;
        btn.textContent = 'Reloading...';
        if (statusEl) { statusEl.textContent = ''; statusEl.className = 'ingestion-status'; }
        try {
            const r = await fetch('/api/reload-dataset', { method: 'POST' });
            const d = await r.json();
            if (r.ok && !d.error) {
                btn.textContent = 'Reloaded!';
                if (statusEl) { statusEl.textContent = `${d.leads} leads loaded into vector store`; statusEl.className = 'ingestion-status success'; }
            } else {
                btn.textContent = 'Failed';
                if (statusEl) { statusEl.textContent = d.error || 'Reload failed'; statusEl.className = 'ingestion-status error'; }
            }
        } catch (err) {
            btn.textContent = 'Error';
            if (statusEl) { statusEl.textContent = err.message; statusEl.className = 'ingestion-status error'; }
        }
        setTimeout(() => { btn.disabled = false; btn.textContent = 'Reload Dataset'; }, 3000);
    });

    async function checkOllama() {
        try {
            const r = await fetch('/api/ollama-status');
            const d = await r.json();
            updateOllamaUI(d.connected);
        } catch {
            updateOllamaUI(false);
        }
    }

    function updateOllamaUI(connected) {
        const input = document.getElementById('ollama-toggle-input');
        const statusText = document.getElementById('ollama-status-text');
        if (input) input.checked = connected;
        if (statusText) {
            statusText.textContent = connected ? 'Connected' : 'Disconnected';
            statusText.className = 'ollama-status-text' + (connected ? ' connected' : '');
        }
    }

    document.getElementById('ollama-toggle-input')?.addEventListener('change', async (e) => {
        const input = e.target;
        const statusText = document.getElementById('ollama-status-text');
        const action = input.checked ? 'connect' : 'disconnect';
        input.disabled = true;
        if (statusText) {
            statusText.textContent = action === 'connect' ? 'Connecting...' : 'Disconnecting...';
            statusText.className = 'ollama-status-text';
        }
        try {
            const r = await fetch('/api/ollama-toggle', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ action })
            });
            const d = await r.json();
            updateOllamaUI(d.connected);
        } catch {
            updateOllamaUI(false);
            if (statusText) {
                statusText.textContent = 'Connection failed';
                statusText.className = 'ollama-status-text error';
            }
        }
        input.disabled = false;
    });

    // ── Meeting Briefs ──
    let allBriefs = [];
    let currentBrief = null;
    let briefEditing = false;

    async function loadBriefs() {
        try {
            const r = await fetch('/api/briefs');
            if (!r.ok) {
                console.error('Briefs API error:', r.status, r.statusText);
                const text = await r.text();
                console.error('Response:', text);
            }
            const d = await r.json();
            allBriefs = d.briefs || [];
            renderBriefsGrid();
        } catch(e) {
            console.error('loadBriefs failed:', e);
            allBriefs = []; renderBriefsGrid();
        }
    }

    function renderBriefsGrid() {
        const grid = document.getElementById('briefs-grid');
        if (!grid) return;
        if (!allBriefs.length) {
            grid.innerHTML = '<div class="empty-state"><p>No meeting briefs found. Generate a brief from a lead to get started.</p></div>';
            return;
        }
        grid.innerHTML = allBriefs.map(b => {
            const sections = b.brief_body?.sections || b.brief_body || {};
            const execText = sections.executive_brief?.text || sections.executive_brief?.description || '';
            const snippet = execText.substring(0, 120) + (execText.length > 120 ? '...' : '');
            const postMeeting = b.post_meeting || {};
            const hasPostNotes = postMeeting.meeting_notes || (postMeeting.action_items && postMeeting.action_items.length);
            return `<div class="brief-card" onclick="openBriefModal('${b.id}')">
                <div class="brief-card-header">
                    <h3 class="brief-card-title">${esc(b.founder_name || 'Unknown')}</h3>
                    ${hasPostNotes ? '<span class="brief-status-badge brief-status-completed">Post-Meeting</span>' : '<span class="brief-status-badge brief-status-pending">Pre-Meeting</span>'}
                </div>
                <div class="brief-card-company">${esc(b.company_name || '')}</div>
                <div class="brief-card-date">${b.brief_date || 'No date'}</div>
                <div class="brief-card-snippet">${esc(snippet)}</div>
                <div class="brief-card-footer">
                    <span class="brief-version-badge">v${b.version || 1}</span>
                    ${b.updated_at !== b.created_at ? '<span class="brief-edited-badge">Edited</span>' : ''}
                </div>
            </div>`;
        }).join('');
    }

    window.openBriefModal = async function(briefId) {
        const brief = allBriefs.find(b => b.id === briefId);
        if (!brief) {
            try {
                const r = await fetch(`/api/briefs/${briefId}`);
                currentBrief = await r.json();
            } catch { return; }
        } else {
            currentBrief = brief;
        }
        briefEditing = false;
        renderBriefDetail();
        document.getElementById('brief-modal').classList.add('active');
    };

    function renderBriefDetail() {
        if (!currentBrief) return;
        const b = currentBrief;
        const sections = b.brief_body?.sections || b.brief_body || {};
        const postMeeting = b.post_meeting || {};

        document.getElementById('brief-modal-title').textContent = b.brief_title || 'Meeting Brief';
        document.getElementById('brief-version').textContent = `v${b.version || 1}`;

        const content = document.getElementById('brief-content');
        let html = '';

        const sectionOrder = [
            ['executive_brief', 'Executive Brief'],
            ['founder_profile', 'Founder Profile'],
            ['company_background', 'Company Background'],
            ['what_they_offer', 'What They Offer'],
            ['target_customers', 'Target Customers'],
            ['business_model', 'Business Model'],
            ['pain_points', 'Pain Points'],
            ['growth_opportunities', 'Growth Opportunities'],
            ['competitor_context', 'Competitor Context'],
            ['discovery_questions', 'Discovery Questions'],
            ['software_opportunity', 'Software Opportunity'],
            ['positioning', 'How to Position'],
            ['overall_assessment', 'Overall Assessment'],
            ['meeting_strategy', 'Meeting Strategy'],
            ['next_steps', 'Next Steps'],
        ];

        for (const [key, title] of sectionOrder) {
            const section = sections[key];
            if (!section) continue;
            html += `<div class="brief-section"><h3 class="brief-section-title">${title}</h3>`;
            if (section.text) {
                html += `<div class="brief-section-text">${formatBriefText(section.text)}</div>`;
            }
            if (section.items && Array.isArray(section.items)) {
                html += '<div class="brief-section-items">';
                section.items.forEach(item => {
                    if (typeof item === 'string') {
                        html += `<div class="brief-item">${esc(item)}</div>`;
                    } else if (item.title) {
                        html += `<div class="brief-item"><strong>${esc(item.title)}</strong>`;
                        if (item.description) html += `<p>${esc(item.description)}</p>`;
                        html += '</div>';
                    }
                });
                html += '</div>';
            }
            if (section.categories) {
                for (const [cat, questions] of Object.entries(section.categories)) {
                    html += `<div class="brief-category"><h4>${esc(cat)}</h4>`;
                    if (Array.isArray(questions)) {
                        questions.forEach(q => { html += `<div class="brief-question">• ${esc(q)}</div>`; });
                    }
                    html += '</div>';
                }
            }
            if (section.items && section.total_estimate) {
                html += `<div class="brief-estimate"><strong>Total Estimate:</strong> ${esc(section.total_estimate)}</div>`;
            }
            if (section.talking_points) {
                html += '<div class="brief-talking-points">';
                section.talking_points.forEach(tp => { html += `<div class="brief-item">• ${esc(tp)}</div>`; });
                html += '</div>';
            }
            if (section.key_insight) {
                html += `<div class="brief-insight"><strong>Key Insight:</strong> ${esc(section.key_insight)}</div>`;
            }
            html += '</div>';
        }
        content.innerHTML = html;

        const sidebar = document.getElementById('brief-sidebar');
        let sideHtml = '<div class="brief-meta-section">';
        sideHtml += `<div class="brief-meta-item"><span class="brief-meta-label">Founder</span><span class="brief-meta-value">${esc(b.founder_name || '')}</span></div>`;
        sideHtml += `<div class="brief-meta-item"><span class="brief-meta-label">Company</span><span class="brief-meta-value">${esc(b.company_name || '')}</span></div>`;
        sideHtml += `<div class="brief-meta-item"><span class="brief-meta-label">Date</span><span class="brief-meta-value">${b.brief_date || ''}</span></div>`;
        sideHtml += `<div class="brief-meta-item"><span class="brief-meta-label">Created</span><span class="brief-meta-value">${b.created_at ? b.created_at.slice(0, 10) : ''}</span></div>`;
        sideHtml += `<div class="brief-meta-item"><span class="brief-meta-label">Updated</span><span class="brief-meta-value">${b.updated_at ? b.updated_at.slice(0, 10) : ''}</span></div>`;
        sideHtml += '</div>';

        if (postMeeting.meeting_notes || (postMeeting.action_items && postMeeting.action_items.length) || postMeeting.follow_up_date || postMeeting.outcome || (postMeeting.attendees && postMeeting.attendees.length)) {
            sideHtml += '<div class="brief-meta-section"><h4>Post-Meeting Notes</h4>';
            if (postMeeting.outcome) sideHtml += `<div class="brief-meta-item"><span class="brief-meta-label">Outcome</span><span class="brief-meta-value">${esc(postMeeting.outcome)}</span></div>`;
            if (postMeeting.follow_up_date) sideHtml += `<div class="brief-meta-item"><span class="brief-meta-label">Follow-up</span><span class="brief-meta-value">${esc(postMeeting.follow_up_date)}</span></div>`;
            if (postMeeting.attendees && postMeeting.attendees.length) sideHtml += `<div class="brief-meta-item"><span class="brief-meta-label">Attendees</span><span class="brief-meta-value">${postMeeting.attendees.map(a => esc(a)).join(', ')}</span></div>`;
            if (postMeeting.action_items && postMeeting.action_items.length) {
                sideHtml += '<div class="brief-action-items"><span class="brief-meta-label">Action Items</span>';
                postMeeting.action_items.forEach(item => { sideHtml += `<div class="brief-action-item">• ${esc(item)}</div>`; });
                sideHtml += '</div>';
            }
            if (postMeeting.meeting_notes) sideHtml += `<div class="brief-action-items"><span class="brief-meta-label">Notes</span><div class="brief-action-item">${esc(postMeeting.meeting_notes)}</div></div>`;
            sideHtml += '</div>';
        }

        // Don't clobber an in-progress "Add Post-Meeting Notes" form (e.g.
        // if Regenerate is clicked while it's open) — briefEditing tracks
        // that state; the content pane above still refreshes either way.
        if (!briefEditing) {
            sidebar.innerHTML = sideHtml;
        }
    }

    function formatBriefText(text) {
        if (!text) return '';
        return esc(text).replace(/\n/g, '<br>');
    }

    document.getElementById('brief-modal-close')?.addEventListener('click', () => {
        document.getElementById('brief-modal').classList.remove('active');
    });
    document.getElementById('brief-modal-close-btn')?.addEventListener('click', () => {
        document.getElementById('brief-modal').classList.remove('active');
    });
    document.getElementById('brief-modal')?.addEventListener('click', (e) => {
        if (e.target.id === 'brief-modal') document.getElementById('brief-modal').classList.remove('active');
    });

    document.getElementById('brief-regen-btn')?.addEventListener('click', async () => {
        if (!currentBrief || !currentBrief.lead_id) return;
        const btn = document.getElementById('brief-regen-btn');
        btn.disabled = true;
        btn.textContent = 'Regenerating...';
        try {
            const r = await fetch(`/api/brief/${currentBrief.lead_id}`, { method: 'POST' });
            const d = await r.json();
            if (d.success && d.brief_body) {
                currentBrief = {
                    ...currentBrief,
                    id: d.brief_id,
                    brief_body: d.brief_body,
                    version: (currentBrief.version || 1) + 1,
                };
                const idx = allBriefs.findIndex(b => b.id === currentBrief.id);
                if (idx !== -1) allBriefs[idx] = currentBrief;
                renderBriefDetail();
                renderBriefsGrid();
                btn.textContent = 'Regenerated!';
                setTimeout(() => { btn.disabled = false; btn.textContent = 'Regenerate'; }, 2000);
            } else {
                const errMsg = d.error || 'Failed to generate brief';
                btn.textContent = errMsg.length > 40 ? 'Failed' : errMsg;
                setTimeout(() => { btn.disabled = false; btn.textContent = 'Regenerate'; }, 4000);
            }
        } catch (err) {
            btn.textContent = 'Error: ' + (err.message || 'Network');
            setTimeout(() => { btn.disabled = false; btn.textContent = 'Regenerate'; }, 4000);
        }
    });

    document.getElementById('brief-export-btn')?.addEventListener('click', () => {
        if (!currentBrief || !currentBrief.id) return;
        // Opens a standalone, print-ready HTML version of the brief in a new
        // tab — email-ready as-is, or Print > Save as PDF for a PDF copy.
        window.open(`/api/briefs/${currentBrief.id}/export`, '_blank');
    });

    document.getElementById('brief-post-btn')?.addEventListener('click', () => {
        if (!currentBrief) return;
        briefEditing = true;
        const pm = currentBrief.post_meeting || {};
        const sidebar = document.getElementById('brief-sidebar');
        let html = '<div class="brief-meta-section"><h4>Edit Post-Meeting Notes</h4>';
        html += `<div class="brief-form-group"><label>Outcome</label><select id="pm-outcome" class="edit-input"><option value="" ${!pm.outcome ? 'selected' : ''}>—</option><option value="completed" ${pm.outcome === 'completed' ? 'selected' : ''}>Completed</option><option value="cancelled" ${pm.outcome === 'cancelled' ? 'selected' : ''}>Cancelled</option><option value="rescheduled" ${pm.outcome === 'rescheduled' ? 'selected' : ''}>Rescheduled</option></select></div>`;
        html += `<div class="brief-form-group"><label>Follow-up Date</label><input type="date" id="pm-followup" class="edit-input" value="${pm.follow_up_date || ''}"></div>`;
        html += `<div class="brief-form-group"><label>Attendees (comma-separated)</label><input type="text" id="pm-attendees" class="edit-input" value="${(pm.attendees || []).join(', ')}"></div>`;
        html += `<div class="brief-form-group"><label>Action Items (one per line)</label><textarea id="pm-actions" class="edit-input edit-textarea" rows="4">${(pm.action_items || []).join('\n')}</textarea></div>`;
        html += `<div class="brief-form-group"><label>Meeting Notes</label><textarea id="pm-notes" class="edit-input edit-textarea" rows="4">${pm.meeting_notes || ''}</textarea></div>`;
        html += '</div>';
        sidebar.innerHTML = html;
        document.getElementById('brief-save-btn').style.display = '';
    });

    document.getElementById('brief-save-btn')?.addEventListener('click', async () => {
        if (!currentBrief) return;
        const pm = {
            outcome: document.getElementById('pm-outcome')?.value || '',
            follow_up_date: document.getElementById('pm-followup')?.value || '',
            attendees: (document.getElementById('pm-attendees')?.value || '').split(',').map(s => s.trim()).filter(Boolean),
            action_items: (document.getElementById('pm-actions')?.value || '').split('\n').map(s => s.trim()).filter(Boolean),
            meeting_notes: document.getElementById('pm-notes')?.value || '',
        };
        try {
            const r = await fetch(`/api/briefs/${currentBrief.id}`, {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ post_meeting: pm })
            });
            const d = await r.json();
            if (d.success) {
                currentBrief.post_meeting = pm;
                currentBrief.version = (currentBrief.version || 1) + 1;
                const idx = allBriefs.findIndex(b => b.id === currentBrief.id);
                if (idx !== -1) allBriefs[idx] = currentBrief;
                briefEditing = false;
                renderBriefDetail();
                document.getElementById('brief-save-btn').style.display = 'none';
            }
        } catch {}
    });

    document.getElementById('brief-search')?.addEventListener('keydown', async (e) => {
        if (e.key === 'Enter') {
            const q = e.target.value.trim();
            if (!q) { loadBriefs(); return; }
            try {
                const r = await fetch(`/api/briefs/search?q=${encodeURIComponent(q)}`);
                const d = await r.json();
                allBriefs = d.briefs || [];
                renderBriefsGrid();
            } catch {}
        }
    });

    document.getElementById('brief-edit-btn')?.addEventListener('click', () => {
        terminalPanel.classList.add('open');
        toggleTerminalBtn.classList.add('active');
        terminalInput.value = `/brief ${currentBrief?.company_name || ''}`;
        terminalInput.focus();
    });

    // ── Auth ──
    const loginOverlay = document.getElementById('login-overlay');
    const pinDigits = document.querySelectorAll('.pin-digit');
    const loginBtn = document.getElementById('login-btn');
    const loginError = document.getElementById('login-error');
    const userInfo = document.getElementById('user-info');
    const userAvatar = document.getElementById('user-avatar');
    const userName = document.getElementById('user-name');
    const userRole = document.getElementById('user-role');
    const navAdmin = document.getElementById('nav-admin');
    const btnLogout = document.getElementById('btn-logout');
    let currentUser = null;

    async function checkAuth() {
        try {
            const r = await fetch('/api/auth/me');
            if (r.ok) {
                const d = await r.json();
                if (d.authenticated) {
                    currentUser = d.user;
                    showLoggedIn();
                    return;
                }
            }
        } catch {}
        showLogin();
    }

    function showLogin() {
        clearPinInputs();
        loginOverlay.classList.remove('hidden');
        loginOverlay.style.display = 'flex';
        setTimeout(() => pinDigits[0]?.focus(), 100);
    }

    function showLoggedIn() {
        loginOverlay.classList.add('hidden');
        setTimeout(() => { loginOverlay.style.display = 'none'; }, 300);
        if (currentUser) {
            userInfo.style.display = 'flex';
            userAvatar.textContent = currentUser.name?.[0]?.toUpperCase() || 'U';
            userName.textContent = currentUser.name || '';
            userRole.textContent = currentUser.role || '';
            if (currentUser.role === 'admin') {
                navAdmin.style.display = '';
            }
        }
    }

    function handlePinInput(e, idx) {
        const val = e.target.value.replace(/[^0-9]/g, '');
        e.target.value = val;
        if (val && idx < pinDigits.length - 1) {
            pinDigits[idx + 1].focus();
        }
        if (idx === pinDigits.length - 1 && val) {
            attemptLogin();
        }
    }

    function handlePinKeydown(e, idx) {
        if (e.key === 'Backspace') {
            if (!e.target.value && idx > 0) {
                pinDigits[idx - 1].focus();
                pinDigits[idx - 1].value = '';
            } else {
                e.target.value = '';
            }
            e.preventDefault();
        } else if (e.key === 'ArrowLeft' && idx > 0) {
            e.preventDefault();
            pinDigits[idx - 1].focus();
        } else if (e.key === 'ArrowRight' && idx < pinDigits.length - 1) {
            e.preventDefault();
            pinDigits[idx + 1].focus();
        } else if (e.key === 'Enter') {
            attemptLogin();
        } else if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
            e.preventDefault();
        }
    }

    function clearPinInputs() {
        pinDigits.forEach(d => { d.value = ''; });
        loginError.textContent = '';
    }

    pinDigits.forEach((d, i) => {
        d.addEventListener('input', (e) => handlePinInput(e, i));
        d.addEventListener('keydown', (e) => handlePinKeydown(e, i));
        d.addEventListener('focus', () => d.select());
    });

    loginBtn?.addEventListener('click', attemptLogin);

    async function attemptLogin() {
        const pin = Array.from(pinDigits).map(d => d.value).join('');
        if (pin.length < 4) {
            loginError.textContent = 'Enter all 4 digits';
            return;
        }
        loginError.textContent = '';
        loginBtn.disabled = true;
        loginBtn.textContent = 'Signing in...';
        try {
            const r = await fetch('/api/auth/login', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ pin }),
            });
            const d = await r.json();
            if (r.ok && !d.error) {
                currentUser = d;
                showLoggedIn();
                loadDashboard();
                fetchLeads();
            } else {
                loginError.textContent = d.error || 'Invalid PIN';
                pinDigits.forEach(d => d.value = '');
                pinDigits[0].focus();
            }
        } catch (e) {
            loginError.textContent = 'Connection error';
            clearPinInputs();
            pinDigits[0].focus();
        }
        loginBtn.disabled = false;
        loginBtn.textContent = 'Sign In';
    }

    btnLogout?.addEventListener('click', async () => {
        await fetch('/api/auth/logout', { method: 'POST' });
        currentUser = null;
        userInfo.style.display = 'none';
        navAdmin.style.display = 'none';
        document.getElementById('add-user-modal').classList.remove('active');
        switchView('dashboard');
        showLogin();
    });

    // ── Admin ──
    const usersTbody = document.getElementById('users-tbody');
    const healthGrid = document.getElementById('health-grid');
    const auditTbody = document.getElementById('audit-tbody');
    const auditFilterUser = document.getElementById('audit-filter-user');
    const auditFilterAction = document.getElementById('audit-filter-action');
    const btnRefreshAudit = document.getElementById('btn-refresh-audit');
    const btnAddUser = document.getElementById('btn-add-user');
    const addUserModal = document.getElementById('add-user-modal');
    let auditOffset = 0;
    const auditLimit = 20;

    async function loadAdmin() {
        loadUsers();
        loadHealth();
        loadAuditLog();
        loadApiKeys();
    }

    const apiKeysTbody = document.getElementById('apikeys-tbody');
    const btnAddApiKey = document.getElementById('btn-add-apikey');
    const addApiKeyModal = document.getElementById('add-apikey-modal');
    const revealApiKeyModal = document.getElementById('reveal-apikey-modal');

    async function loadApiKeys() {
        if (!apiKeysTbody) return;
        try {
            const r = await fetch('/api/admin/api-keys');
            const d = await r.json();
            const keys = d.keys || [];
            apiKeysTbody.innerHTML = keys.length ? keys.map(k => `
                <tr>
                    <td>${esc(k.name)}</td>
                    <td><span style="font-family:var(--mono);font-size:11px">${esc(k.prefix || '-')}</span></td>
                    <td><span class="${k.active ? 'ok' : 'error'}">${k.active ? 'Active' : 'Revoked'}</span></td>
                    <td style="white-space:nowrap">${k.created_at ? new Date(k.created_at).toLocaleString() : '-'}</td>
                    <td style="white-space:nowrap">${k.last_used_at ? new Date(k.last_used_at).toLocaleString() : 'Never'}</td>
                    <td>
                        <button class="btn btn-xs" onclick="regenerateApiKey('${esc(k.name)}')" title="Regenerate">Regenerate</button>
                        <button class="btn btn-xs" onclick="revokeApiKey('${esc(k.name)}')" title="Revoke">Revoke</button>
                    </td>
                </tr>
            `).join('') : '<tr><td colspan="6" class="muted">No API keys yet.</td></tr>';
        } catch {}
    }

    function showRevealApiKey(key) {
        const input = document.getElementById('reveal-apikey-value');
        if (input) input.value = key;
        if (revealApiKeyModal) revealApiKeyModal.classList.add('active');
    }

    window.closeRevealApiKeyModal = function() { if (revealApiKeyModal) revealApiKeyModal.classList.remove('active'); };
    revealApiKeyModal?.addEventListener('click', (e) => { if (e.target === revealApiKeyModal) closeRevealApiKeyModal(); });

    btnAddApiKey?.addEventListener('click', () => { if (addApiKeyModal) addApiKeyModal.classList.add('active'); });
    window.closeAddApiKeyModal = function() { if (addApiKeyModal) addApiKeyModal.classList.remove('active'); };
    addApiKeyModal?.addEventListener('click', (e) => { if (e.target === addApiKeyModal) closeAddApiKeyModal(); });

    document.getElementById('btn-create-apikey')?.addEventListener('click', async () => {
        const name = document.getElementById('new-apikey-name').value.trim();
        const prefix = document.getElementById('new-apikey-prefix').value.trim();
        if (!name) return showToast('Name is required', 'error');
        try {
            const r = await fetch('/api/admin/api-keys', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ name, prefix }),
            });
            const d = await r.json();
            if (r.ok) {
                closeAddApiKeyModal();
                document.getElementById('new-apikey-name').value = '';
                document.getElementById('new-apikey-prefix').value = '';
                loadApiKeys();
                showRevealApiKey(d.key);
            } else {
                showToast(d.error || 'Failed to create API key', 'error');
            }
        } catch {}
    });

    window.regenerateApiKey = async function(name) {
        if (!(await confirmAction(`Regenerate key "${name}"? The old key will stop working immediately.`))) return;
        try {
            const r = await fetch(`/api/admin/api-keys/${encodeURIComponent(name)}/regenerate`, { method: 'POST' });
            const d = await r.json();
            if (r.ok) {
                loadApiKeys();
                showRevealApiKey(d.key);
            } else {
                showToast(d.error || 'Failed to regenerate API key', 'error');
            }
        } catch {}
    };

    window.revokeApiKey = async function(name) {
        if (!(await confirmAction(`Revoke key "${name}"? Anything using it will stop working.`))) return;
        try {
            await fetch(`/api/admin/api-keys/${encodeURIComponent(name)}`, { method: 'DELETE' });
            loadApiKeys();
        } catch {}
    };

    async function loadUsers() {
        try {
            const r = await fetch('/api/admin/users');
            const d = await r.json();
            const users = d.users || [];
            usersTbody.innerHTML = users.map(u => `
                <tr>
                    <td>${esc(u.name)}</td>
                    <td><span class="role-badge-${u.role}">${u.role}</span></td>
                    <td>${u.last_login ? new Date(u.last_login).toLocaleString() : 'Never'}</td>
                    <td>
                        <button class="btn btn-xs btn-icon-xs" onclick="deleteUser('${u.id}', '${esc(u.name)}')" title="Delete">
                            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
                        </button>
                    </td>
                </tr>
            `).join('');
            auditFilterUser.innerHTML = '<option value="">All Users</option>' + users.map(u => `<option value="${u.id}">${esc(u.name)}</option>`).join('');
        } catch {}
    }

    async function loadHealth() {
        try {
            const r = await fetch('/api/admin/system-health');
            const h = await r.json();
            healthGrid.innerHTML = `
                <div class="health-card"><div class="health-label">Total Leads</div><div class="health-value">${h.leads_count}</div></div>
                <div class="health-card"><div class="health-label">Meeting Briefs</div><div class="health-value">${h.briefs_count}</div></div>
                <div class="health-card"><div class="health-label">Audit Events</div><div class="health-value">${h.interactions_count}</div></div>
                <div class="health-card"><div class="health-label">Users</div><div class="health-value">${h.users_count}</div></div>
                <div class="health-card"><div class="health-label">ChromaDB Docs</div><div class="health-value">${h.chromadb_count}</div></div>
                <div class="health-card"><div class="health-label">Ollama</div><div class="health-value ${h.ollama_connected ? 'ok' : 'error'}">${h.ollama_connected ? 'Connected' : 'Offline'}</div></div>
                <div class="health-card"><div class="health-label">Enrichment</div><div class="health-value ${h.enrichment_status?.running ? 'warn' : 'ok'}">${h.enrichment_status?.running ? `Running (${h.enrichment_status.processed}/${h.enrichment_status.total})` : 'Idle'}</div></div>
                <div class="health-card"><div class="health-label">Regen</div><div class="health-value ${h.regen_status?.running ? 'warn' : 'ok'}">${h.regen_status?.running ? `Running (${h.regen_status.processed}/${h.regen_status.total})` : 'Idle'}</div></div>
            `;
        } catch {}
    }

    async function loadAuditLog() {
        const uid = auditFilterUser?.value || '';
        const action = auditFilterAction?.value || '';
        try {
            const params = new URLSearchParams({ limit: auditLimit, offset: auditOffset });
            if (uid) params.set('user_id', uid);
            if (action) params.set('action', action);
            const r = await fetch(`/api/admin/audit-log?${params}`);
            const d = await r.json();
            const logs = d.logs || [];
            const total = d.total || 0;
            auditTbody.innerHTML = logs.map(l => `
                <tr>
                    <td style="white-space:nowrap">${new Date(l.created_at).toLocaleString()}</td>
                    <td>${esc(l.user_name || l.user_id || '-')}</td>
                    <td><span style="font-family:var(--mono);font-size:11px">${esc(l.action)}</span></td>
                    <td style="max-width:300px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(l.details || '')}</td>
                    <td style="font-family:var(--mono);font-size:11px">${esc(l.ip_address || '-')}</td>
                </tr>
            `).join('');
            const totalPages = Math.ceil(total / auditLimit);
            const currentPage = Math.floor(auditOffset / auditLimit) + 1;
            const pagination = document.getElementById('audit-pagination');
            if (pagination && totalPages > 1) {
                let btns = '';
                if (currentPage > 1) btns += `<button class="btn btn-sm" onclick="auditPage(${(currentPage - 2) * auditLimit})">Prev</button>`;
                btns += `<span style="font-size:12px;color:var(--text-muted);padding:0 8px">${currentPage} / ${totalPages}</span>`;
                if (currentPage < totalPages) btns += `<button class="btn btn-sm" onclick="auditPage(${currentPage * auditLimit})">Next</button>`;
                pagination.innerHTML = btns;
            } else if (pagination) {
                pagination.innerHTML = '';
            }
        } catch {}
    }

    window.auditPage = function(off) { auditOffset = off; loadAuditLog(); };

    btnRefreshAudit?.addEventListener('click', () => { auditOffset = 0; loadAuditLog(); });
    auditFilterUser?.addEventListener('change', () => { auditOffset = 0; loadAuditLog(); });
    auditFilterAction?.addEventListener('change', () => { auditOffset = 0; loadAuditLog(); });

    btnAddUser?.addEventListener('click', () => { addUserModal.classList.add('active'); });
    window.closeAddUserModal = function() { addUserModal.classList.remove('active'); };
    addUserModal?.addEventListener('click', (e) => { if (e.target === addUserModal) closeAddUserModal(); });

    document.getElementById('btn-create-user')?.addEventListener('click', async () => {
        const name = document.getElementById('new-user-name').value.trim();
        const pin = document.getElementById('new-user-pin').value;
        const role = document.getElementById('new-user-role').value;
        if (!name || pin.length !== 4) return showToast('Name and 4-digit PIN required', 'error');
        try {
            const r = await fetch('/api/admin/users', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ name, pin, role }),
            });
            const d = await r.json();
            if (r.ok) {
                closeAddUserModal();
                document.getElementById('new-user-name').value = '';
                document.getElementById('new-user-pin').value = '';
                loadUsers();
            } else {
                showToast(d.error || 'Failed to create user', 'error');
            }
        } catch {}
    });

    window.deleteUser = async function(uid, name) {
        if (!(await confirmAction(`Delete user "${name}"?`))) return;
        try {
            await fetch(`/api/admin/users/${uid}`, { method: 'DELETE' });
            loadUsers();
        } catch {}
    };

    let scheduleMode = 'new';
    let scheduleMeetingId = null;

    // Single source of truth for rendering a meeting as HTML across the
    // three places it appears (dashboard widget, lead-detail list, full
    // Meetings view) — previously three separately-maintained blocks that
    // each reimplemented date/time formatting and status/action logic.
    function renderMeetingCard(m, context) {
        const dt = new Date(m.scheduled_at);
        const isPast = dt < new Date();

        if (context === 'dashboard') {
            const dateStr = dt.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
            const timeStr = dt.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
            return `<div class="meeting-widget-item">
                <div class="meeting-widget-info">
                    <div class="meeting-widget-name">${esc(m.lead_name)}</div>
                    <div class="meeting-widget-company">${esc(m.lead_company)}</div>
                    <div class="meeting-widget-time">${dateStr} · ${timeStr} · ${m.duration_minutes}min</div>
                </div>
                <div class="meeting-widget-actions">
                    ${m.meet_link ? `<a href="${esc(m.meet_link)}" target="_blank" class="btn btn-xs btn-primary">Join</a>` : ''}
                </div>
            </div>`;
        }

        const dateStr = dt.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' });
        const timeStr = dt.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });

        if (context === 'lead-detail') {
            const statusClass = m.status === 'scheduled' ? 'meeting-status-scheduled' : m.status === 'cancelled' ? 'meeting-status-cancelled' : 'meeting-status-completed';
            return `<div class="lead-meeting-item">
                <div class="lead-meeting-info">
                    <div class="lead-meeting-datetime">${dateStr} · ${timeStr} · ${m.duration_minutes}min</div>
                    <div class="lead-meeting-status"><span class="${statusClass}">${m.status}</span></div>
                    ${m.meet_link ? `<a href="${esc(m.meet_link)}" target="_blank" class="lead-meeting-meetlink">Join Google Meet</a>` : ''}
                </div>
                <div class="lead-meeting-actions">
                    ${m.status === 'scheduled' ? `<button class="btn btn-xs" onclick="rescheduleMeeting('${m.id}', '${m.scheduled_at}', ${m.duration_minutes}, '${esc(m.lead_name || '')}', '${esc(m.lead_company || '')}')">Reschedule</button>` : ''}
                    ${m.status === 'scheduled' ? `<button class="btn btn-xs btn-danger" onclick="cancelMeeting('${m.id}')">Cancel</button>` : ''}
                </div>
            </div>`;
        }

        // context === 'meetings-view'
        // statusClass drives the inner badge pill; cardStatusClass drives the
        // card's own left-border accent — kept as separate class names since
        // the badge classes carry shared pill styling (display, uppercase,
        // etc.) that must not leak onto the card container itself.
        let statusClass = 'meeting-status-scheduled';
        let cardStatusClass = 'card-status-scheduled';
        let statusLabel = 'Upcoming';
        if (m.status === 'completed') {
            statusClass = 'meeting-status-completed';
            cardStatusClass = 'card-status-completed';
            statusLabel = 'Completed';
        } else if (m.status === 'cancelled') {
            statusClass = 'meeting-status-cancelled';
            cardStatusClass = 'card-status-cancelled';
            statusLabel = 'Cancelled';
        } else if (m.status === 'scheduled' && isPast) {
            statusClass = 'meeting-status-completed';
            cardStatusClass = 'card-status-completed';
            statusLabel = 'Past Due';
        }

        return `<div class="meeting-card ${cardStatusClass}">
            <div class="meeting-card-header">
                <div class="meeting-card-lead">${esc(m.lead_name)}</div>
                <div class="meeting-card-status"><span class="${statusClass}">${statusLabel}</span></div>
            </div>
            <div class="meeting-card-company">${esc(m.lead_company)}</div>
            <div class="meeting-card-details">
                <div class="meeting-card-datetime">${dateStr} · ${timeStr}</div>
                <div class="meeting-card-duration">${m.duration_minutes} min</div>
            </div>
            <div class="meeting-card-actions">
                ${m.meet_link ? `<a href="${esc(m.meet_link)}" target="_blank" class="btn btn-xs btn-primary">Join Meet</a>` : ''}
                ${m.status === 'scheduled' ? `<button class="btn btn-xs" onclick="rescheduleMeeting('${m.id}', '${m.scheduled_at}', ${m.duration_minutes}, '${esc(m.lead_name || '')}', '${esc(m.lead_company || '')}')">Reschedule</button>` : ''}
                ${m.status === 'scheduled' ? `<button class="btn btn-xs btn-danger" onclick="cancelMeetingFromView('${m.id}')">Cancel</button>` : ''}
            </div>
        </div>`;
    }

    window.loadUpcomingMeetings = async function() {
        const container = document.getElementById('upcoming-meetings-list');
        if (!container) return;
        try {
            const r = await fetch('/api/meetings/upcoming-widget');
            const d = await r.json();
            if (d.meetings && d.meetings.length > 0) {
                container.innerHTML = d.meetings.map(m => renderMeetingCard(m, 'dashboard')).join('');
            } else {
                container.innerHTML = '<p class="muted" style="font-size:12px;padding:10px 0">No upcoming meetings</p>';
            }
        } catch {
            container.innerHTML = '<p class="muted" style="font-size:12px">Could not load meetings</p>';
        }
    };

    let leadMeetingsRequestToken = 0;

    window.loadLeadMeetings = async function(leadId) {
        const container = document.getElementById('lead-meetings-list');
        if (!container) return;
        // Guards against rapidly switching between lead modals: if a newer
        // call starts before this one's fetch resolves, its response is
        // stale and must not overwrite the newer lead's meeting list.
        const requestToken = ++leadMeetingsRequestToken;
        try {
            const r = await fetch(`/api/meetings/upcoming?hours=8760`);
            const d = await r.json();
            if (requestToken !== leadMeetingsRequestToken) return;
            const leadMeetings = (d.meetings || []).filter(m => m.lead_id === leadId);
            if (leadMeetings.length > 0) {
                container.innerHTML = leadMeetings.map(m => renderMeetingCard(m, 'lead-detail')).join('');
            } else {
                container.innerHTML = '<p class="muted" style="font-size:11px">No meetings scheduled. Click "Schedule Meeting" to create one.</p>';
            }
        } catch {
            if (requestToken !== leadMeetingsRequestToken) return;
            container.innerHTML = '<p class="muted" style="font-size:11px">Could not load meetings</p>';
        }
    };

    let allMeetings = [];
    let currentMeetingFilter = 'upcoming';

    window.loadMeetingsView = async function() {
        const grid = document.getElementById('meetings-grid');
        if (!grid) return;
        grid.innerHTML = Array(3).fill('<div class="skeleton-card"></div>').join('');
        try {
            const r = await fetch('/api/meetings/all');
            const d = await r.json();
            allMeetings = d.meetings || [];
            renderMeetingsGrid(currentMeetingFilter);
        } catch {
            grid.innerHTML = '<p class="muted">Could not load meetings</p>';
        }
    };

    function renderMeetingsGrid(filter) {
        const grid = document.getElementById('meetings-grid');
        if (!grid) return;
        const now = new Date();
        let filtered = allMeetings;

        if (filter === 'upcoming') {
            filtered = allMeetings.filter(m => {
                const dt = new Date(m.scheduled_at);
                return m.status === 'scheduled' && dt >= now;
            });
            filtered.sort((a, b) => new Date(a.scheduled_at) - new Date(b.scheduled_at));
        } else if (filter === 'remaining') {
            filtered = allMeetings.filter(m => m.status === 'scheduled');
            filtered.sort((a, b) => new Date(a.scheduled_at) - new Date(b.scheduled_at));
        } else if (filter === 'completed') {
            filtered = allMeetings.filter(m => m.status === 'completed');
            filtered.sort((a, b) => new Date(b.scheduled_at) - new Date(a.scheduled_at));
        } else if (filter === 'cancelled') {
            filtered = allMeetings.filter(m => m.status === 'cancelled');
            filtered.sort((a, b) => new Date(b.scheduled_at) - new Date(a.scheduled_at));
        } else {
            filtered.sort((a, b) => new Date(b.scheduled_at) - new Date(a.scheduled_at));
        }

        if (filtered.length === 0) {
            const emptyMessages = {
                upcoming: 'No upcoming meetings scheduled.',
                remaining: 'No remaining meetings.',
                completed: 'No completed meetings yet.',
                cancelled: 'No cancelled meetings.',
                all: 'No meetings found.'
            };
            grid.innerHTML = `<div class="empty-state">
                <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="3" y="4" width="18" height="18" rx="2" ry="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
                <p>${emptyMessages[filter]}</p>
            </div>`;
            return;
        }

        grid.innerHTML = filtered.map(m => renderMeetingCard(m, 'meetings-view')).join('');
    }

    window.filterMeetings = function(filter) {
        currentMeetingFilter = filter;
        document.querySelectorAll('#view-meetings .tab-btn').forEach(btn => {
            btn.classList.toggle('active', btn.dataset.filter === filter);
        });
        renderMeetingsGrid(filter);
    };

    window.cancelMeetingFromView = async function(meetingId) {
        if (!(await confirmAction('Cancel this meeting?'))) return;
        try {
            const r = await fetch(`/api/meetings/${meetingId}/cancel`, { method: 'POST' });
            if (r.ok) {
                loadMeetingsView();
                loadUpcomingMeetings();
            }
        } catch {}
    };

    window.openScheduleModal = function(meetingId, scheduledAt, duration, leadInfo) {
        // Rescheduling is keyed on meeting_id alone (see confirmSchedule's
        // reschedule branch) — it doesn't need currentLead. Only brand-new
        // meetings need a lead to attach to. Without this distinction,
        // opening the modal from the Meetings tab (no lead modal ever
        // opened) silently did nothing, or showed a stale/unrelated lead.
        if (!meetingId && !currentLead) return;

        scheduleMode = meetingId ? 'reschedule' : 'new';
        scheduleMeetingId = meetingId || null;

        const lead = leadInfo || currentLead || {};
        const name = lead.lead?.name || lead.name || '';
        const company = lead.lead?.company || lead.company || '';
        const email = lead.lead?.email || lead.email || '';

        const info = document.getElementById('schedule-lead-info');
        info.innerHTML = `<div class="schedule-lead-name">${esc(name)}</div><div class="schedule-lead-company">${esc(company)}</div>`;

        const dateInput = document.getElementById('schedule-date');
        const timeInput = document.getElementById('schedule-time');
        const durationInput = document.getElementById('schedule-duration');
        const summaryInput = document.getElementById('schedule-summary');

        if (scheduledAt) {
            const dt = new Date(scheduledAt);
            dateInput.value = dt.toISOString().split('T')[0];
            timeInput.value = dt.toTimeString().slice(0, 5);
            durationInput.value = duration || 30;
        } else {
            const mt = currentLead?.lead?.meeting_time;
            const md = currentLead?.meta?.meeting_date;
            const now = new Date();
            if (md) {
                dateInput.value = md;
            } else {
                const tomorrow = new Date(now);
                tomorrow.setDate(tomorrow.getDate() + 1);
                dateInput.value = tomorrow.toISOString().split('T')[0];
            }
            if (mt && mt.includes(':')) {
                const parsed = mt.match(/(\d{1,2}):(\d{2})/);
                if (parsed) {
                    timeInput.value = `${parsed[1].padStart(2, '0')}:${parsed[2]}`;
                } else {
                    timeInput.value = '10:00';
                }
            } else {
                timeInput.value = '10:00';
            }
            durationInput.value = 30;
        }

        summaryInput.value = `Meeting: ${name} - ${company}`;
        document.getElementById('schedule-attendees').value = email;
        document.getElementById('schedule-status').innerHTML = '';

        const confirmBtn = document.getElementById('btn-schedule-confirm');
        confirmBtn.textContent = scheduleMode === 'reschedule' ? 'Reschedule' : 'Schedule';

        document.getElementById('schedule-modal').classList.add('active');
    };

    window.closeScheduleModal = function() {
        document.getElementById('schedule-modal').classList.remove('active');
        scheduleMode = 'new';
        scheduleMeetingId = null;
    };
    document.getElementById('schedule-modal')?.addEventListener('click', (e) => {
        if (e.target.id === 'schedule-modal') closeScheduleModal();
    });

    window.confirmSchedule = async function() {
        const statusEl = document.getElementById('schedule-status');
        const btn = document.getElementById('btn-schedule-confirm');
        btn.disabled = true;
        btn.textContent = 'Processing...';

        const date = document.getElementById('schedule-date').value;
        const time = document.getElementById('schedule-time').value;
        const duration = parseInt(document.getElementById('schedule-duration').value);
        const summary = document.getElementById('schedule-summary').value;
        const attendeesStr = document.getElementById('schedule-attendees').value;
        const attendees = attendeesStr.split(',').map(e => e.trim()).filter(e => e);

        if (!date || !time) {
            statusEl.innerHTML = '<span style="color:var(--red)">Date and time are required</span>';
            btn.disabled = false;
            btn.textContent = scheduleMode === 'reschedule' ? 'Reschedule' : 'Schedule';
            return;
        }

        const scheduledAt = `${date}T${time}:00`;

        try {
            if (scheduleMode === 'reschedule' && scheduleMeetingId) {
                const r = await fetch('/api/meetings/update', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ meeting_id: scheduleMeetingId, scheduled_at: scheduledAt, duration_minutes: duration }),
                });
                const d = await r.json();
                if (r.ok) {
                    statusEl.innerHTML = '<span style="color:var(--green)">Meeting rescheduled!</span>';
                    setTimeout(() => {
                        closeScheduleModal();
                        // currentLead is only set when this was opened from a
                        // lead's own modal — rescheduling from the Meetings
                        // tab directly has no currentLead to refresh.
                        if (currentLead) loadLeadMeetings(currentLead.id);
                        if (typeof loadMeetingsView === 'function') loadMeetingsView();
                    }, 1000);
                } else {
                    statusEl.innerHTML = `<span style="color:var(--red)">${d.error || 'Failed to reschedule'}</span>`;
                }
            } else {
                const r = await fetch('/api/meetings/schedule', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ lead_id: currentLead.id, scheduled_at: scheduledAt, duration_minutes: duration, summary, attendees }),
                });
                const d = await r.json();
                if (r.ok) {
                    statusEl.innerHTML = `<span style="color:var(--green)">Meeting scheduled! ${d.meeting?.meet_link ? '<a href="' + d.meeting.meet_link + '" target="_blank" style="color:var(--secondary)">Join Meet</a>' : ''}</span>`;
                    setTimeout(() => { closeScheduleModal(); loadLeadMeetings(currentLead.id); loadUpcomingMeetings(); }, 1500);
                } else {
                    statusEl.innerHTML = `<span style="color:var(--red)">${d.error || 'Failed to schedule'}</span>`;
                }
            }
        } catch (err) {
            statusEl.innerHTML = `<span style="color:var(--red)">Error: ${err.message}</span>`;
        }
        btn.disabled = false;
        btn.textContent = scheduleMode === 'reschedule' ? 'Reschedule' : 'Schedule';
    };

    window.rescheduleMeeting = function(meetingId, scheduledAt, duration, leadName, leadCompany) {
        openScheduleModal(meetingId, scheduledAt, duration, { name: leadName || '', company: leadCompany || '' });
    };

    window.cancelMeeting = async function(meetingId) {
        if (!(await confirmAction('Cancel this meeting?'))) return;
        try {
            const r = await fetch(`/api/meetings/${meetingId}/cancel`, { method: 'POST' });
            if (r.ok) {
                loadLeadMeetings(currentLead.id);
                loadUpcomingMeetings();
            }
        } catch {}
    };

    window.loadCalendarStatus = async function() {
        const dot = document.getElementById('calendar-status-dot');
        if (!dot) return;
        try {
            const r = await fetch('/api/calendar/status');
            const d = await r.json();
            if (d.connected) {
                dot.innerHTML = '<span class="status-connected">● Calendar Connected</span>';
            } else {
                dot.innerHTML = '<span class="status-disconnected">● Calendar Offline</span>';
            }
        } catch {
            dot.innerHTML = '<span class="status-disconnected">● Calendar Offline</span>';
        }
    };

    let allCampaigns = [];
    let currentCampaignId = null;

    window.loadCampaignsView = async function() {
        const list = document.getElementById('campaigns-list');
        const detail = document.getElementById('campaign-detail');
        if (!list) return;
        list.style.display = '';
        if (detail) detail.style.display = 'none';
        currentCampaignId = null;
        list.innerHTML = Array(3).fill('<div class="skeleton-card" style="height:70px"></div>').join('');
        try {
            const r = await fetch('/api/campaigns');
            if (!r.ok) {
                console.error('Campaigns API error:', r.status, r.statusText);
            }
            const d = await r.json();
            allCampaigns = d.campaigns || [];
            renderCampaignsComparisonChart();
            renderCampaignsList();
        } catch(e) {
            console.error('loadCampaignsView failed:', e);
            list.innerHTML = '<p class="muted">Could not load campaigns</p>';
        }
    };

    function renderCampaignsComparisonChart() {
        const card = document.getElementById('campaigns-comparison-chart');
        if (!card) return;
        const withLeads = allCampaigns.filter(c => (c.stats?.total_leads || 0) > 0);
        if (withLeads.length < 2) { card.style.display = 'none'; return; }

        const colors = ['var(--green)', 'var(--cyan)', 'var(--amber)', 'var(--purple)', 'var(--blue)'];
        const max = Math.max(...withLeads.map(c => c.stats.total_leads), 1);
        const sorted = [...withLeads].sort((a, b) => b.stats.total_leads - a.stats.total_leads);
        const bars = sorted.map((c, i) => `<div class="analytics-bar"><div class="analytics-bar-label">${esc(c.name)}</div><div class="analytics-bar-track"><div class="analytics-bar-fill" style="width:${(c.stats.total_leads / max) * 100}%;background:${colors[i % colors.length]}"></div></div><div class="analytics-bar-value">${c.stats.total_leads}</div></div>`).join('');
        card.innerHTML = '<h3>Leads by Campaign</h3>' + bars;
        card.style.display = '';
    }

    function renderCampaignsList() {
        const list = document.getElementById('campaigns-list');
        if (!list) return;
        if (!allCampaigns.length) {
            list.innerHTML = '<div class="empty-state"><p>No campaigns found. Import a Meta CSV to auto-create a campaign.</p></div>';
            return;
        }
        list.innerHTML = allCampaigns.map(c => {
            const stats = c.stats || {};
            const total = stats.total_leads || 0;
            const fb = stats.fb_leads || 0;
            const ig = stats.ig_leads || 0;
            return `<div class="campaign-card" onclick="openCampaignDetail('${c.id}')">
                <div class="campaign-card-left">
                    <div class="campaign-card-name">${esc(c.name)}</div>
                    <div class="campaign-card-meta">
                        <span class="platform-badge ${c.platform}">${c.platform}</span>
                        <span>${c.form_ids?.length || 0} form(s)</span>
                        <span>${c.status}</span>
                    </div>
                </div>
                <div class="campaign-card-right">
                    <div class="campaign-stat"><div class="campaign-stat-value">${total}</div><div class="campaign-stat-label">Leads</div></div>
                    <div class="campaign-stat"><div class="campaign-stat-value">${fb}</div><div class="campaign-stat-label">FB</div></div>
                    <div class="campaign-stat"><div class="campaign-stat-value">${ig}</div><div class="campaign-stat-label">IG</div></div>
                    <span class="campaign-status ${c.status}">${c.status}</span>
                </div>
            </div>`;
        }).join('');
    }

    window.openCampaignDetail = async function(campaignId) {
        currentCampaignId = campaignId;
        const list = document.getElementById('campaigns-list');
        const detail = document.getElementById('campaign-detail');
        if (!detail) return;
        list.style.display = 'none';
        detail.style.display = '';
        detail.innerHTML = '<div class="skeleton-card" style="height:200px"></div>';
        try {
            const r = await fetch(`/api/campaigns/${campaignId}`);
            const c = await r.json();
            const stats = c.stats || {};
            const turnover = stats.turnover_distribution || {};
            const turnoverHtml = Object.entries(turnover).map(([k, v]) => `<div class="campaign-form-item"><span class="campaign-form-name">${k}</span><span class="campaign-form-id">${v} leads</span></div>`).join('');
            const stageOrder = ['New', 'Contacted', 'Meeting Scheduled', 'Closed'];
            const stageDist = stats.stage_distribution || {};
            const stageTotal = Object.values(stageDist).reduce((a, b) => a + b, 0) || 1;
            const stageHtml = stageOrder
                .filter(s => stageDist[s])
                .map(s => `<div class="campaign-form-item"><span class="campaign-form-name">${s}</span><span class="campaign-form-id">${stageDist[s]} leads (${Math.round((stageDist[s] / stageTotal) * 100)}%)</span></div>`)
                .join('');
            detail.innerHTML = `
                <div class="campaign-detail-header">
                    <div class="campaign-detail-title">${esc(c.name)}</div>
                    <div class="campaign-detail-actions">
                        <button class="btn btn-sm" onclick="loadCampaignsView()">← Back</button>
                        <button class="btn btn-sm btn-danger" onclick="deleteCampaign('${c.id}')">Delete</button>
                    </div>
                </div>
                <div class="campaign-stats-grid">
                    <div class="campaign-stat-card"><div class="value">${stats.total_leads || 0}</div><div class="label">Total Leads</div></div>
                    <div class="campaign-stat-card"><div class="value">${stats.fb_leads || 0}</div><div class="label">Facebook</div></div>
                    <div class="campaign-stat-card"><div class="value">${stats.ig_leads || 0}</div><div class="label">Instagram</div></div>
                    <div class="campaign-stat-card"><div class="value">${c.form_ids?.length || 0}</div><div class="label">Forms</div></div>
                </div>
                <div class="campaign-forms-section">
                    <h4>Conversion by Stage</h4>
                    ${stageHtml || '<p class="muted">No data</p>'}
                </div>
                <div class="campaign-forms-section">
                    <h4>Turnover Distribution</h4>
                    ${turnoverHtml || '<p class="muted">No data</p>'}
                </div>
                <div class="campaign-forms-section">
                    <h4>Lead Forms</h4>
                    ${(c.form_ids || []).map(fid => `<div class="campaign-form-item"><span class="campaign-form-name">Form</span><span class="campaign-form-id">${esc(fid)}</span></div>`).join('') || '<p class="muted">No forms</p>'}
                </div>
                <div class="campaign-forms-section">
                    <h4>Recent Leads</h4>
                    ${(stats.recent_leads || []).map(l => `<div class="campaign-form-item"><span class="campaign-form-name">${esc(l.name || 'Unknown')} — ${esc(l.company || '')}</span><span class="campaign-form-id">${esc(l.phone || '')}</span></div>`).join('') || '<p class="muted">No leads</p>'}
                </div>`;
        } catch {
            detail.innerHTML = '<p class="muted">Could not load campaign details</p>';
        }
    };

    window.deleteCampaign = async function(campaignId) {
        if (!(await confirmAction('Delete this campaign? Leads will NOT be deleted.'))) return;
        try {
            const r = await fetch(`/api/campaigns/${campaignId}`, { method: 'DELETE' });
            if (r.ok) loadCampaignsView();
        } catch {}
    };

    const addCampaignModal = document.getElementById('add-campaign-modal');
    document.getElementById('btn-create-campaign')?.addEventListener('click', () => {
        document.getElementById('new-campaign-name').value = '';
        addCampaignModal?.classList.add('active');
    });
    window.closeAddCampaignModal = function() { addCampaignModal?.classList.remove('active'); };
    addCampaignModal?.addEventListener('click', (e) => { if (e.target === addCampaignModal) closeAddCampaignModal(); });

    document.getElementById('btn-confirm-create-campaign')?.addEventListener('click', async () => {
        const name = document.getElementById('new-campaign-name').value.trim();
        if (!name) return showToast('Campaign name is required', 'error');
        try {
            const r = await fetch('/api/campaigns', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ name, platform: 'meta', status: 'active' }),
            });
            if (r.ok) { closeAddCampaignModal(); loadCampaignsView(); }
            else { const d = await r.json().catch(() => ({})); showToast(d.error || 'Failed to create campaign', 'error'); }
        } catch {}
    });

    function esc(s) {
        const d = document.createElement('div');
        d.textContent = s || '';
        return d.innerHTML;
    }

    // Shared confidence-pill renderer — single source of truth for the
    // High/Medium/Low badge, previously reimplemented separately (with
    // drifting inline styles) in the leads table, companies grid, pipeline
    // cards, and the lead detail modal.
    function renderConfidenceBadge(level, opts = {}) {
        if (!level) return '';
        const cls = ['confidence-badge', `confidence-${level.toLowerCase()}`];
        if (opts.glow) cls.push('glow');
        return `<span class="${cls.join(' ')}">${esc(level)}</span>`;
    }

    // ── Notifications: toasts + bell panel ──
    // The bell panel is rendered purely from GET /api/notifications (server
    // truth, backed by the interactions table) rather than a client-side
    // localStorage cache, so multiple sessions/devices never drift out of
    // sync with each other. Toasts are separate and purely ephemeral —
    // they're immediate local feedback for the action the current user just
    // took, not a persisted record.
    function showToast(message, type = 'info') {
        const container = document.getElementById('toast-container');
        if (!container || !message) return;
        const toast = document.createElement('div');
        toast.className = `toast ${type}`;
        toast.textContent = message;
        container.appendChild(toast);
        setTimeout(() => {
            toast.classList.add('leaving');
            setTimeout(() => toast.remove(), 200);
        }, 4000);
    }

    // Styled replacement for window.confirm() — resolves true/false instead
    // of blocking the thread, so every destructive action goes through the
    // app's own modal system instead of a native browser dialog.
    const confirmModal = document.getElementById('confirm-modal');
    let confirmResolve = null;
    function confirmAction(message, title = 'Confirm') {
        return new Promise(resolve => {
            confirmResolve = resolve;
            document.getElementById('confirm-modal-title').textContent = title;
            document.getElementById('confirm-modal-message').textContent = message;
            confirmModal.classList.add('active');
        });
    }
    function closeConfirmModal(result) {
        confirmModal.classList.remove('active');
        if (confirmResolve) { confirmResolve(result); confirmResolve = null; }
    }
    document.getElementById('confirm-modal-ok')?.addEventListener('click', () => closeConfirmModal(true));
    document.getElementById('confirm-modal-cancel')?.addEventListener('click', () => closeConfirmModal(false));
    document.getElementById('confirm-modal-close')?.addEventListener('click', () => closeConfirmModal(false));
    confirmModal?.addEventListener('click', (e) => { if (e.target === confirmModal) closeConfirmModal(false); });

    // ── Modal accessibility: Escape-to-close + focus return ──
    // Escape closes whichever modal is currently open. confirm-modal needs
    // its dedicated closer so the pending confirmAction() promise resolves
    // (false = cancelled) instead of leaving the caller awaiting forever;
    // every other modal is a plain classList toggle so a generic fallback
    // is enough.
    const escCloseHandlers = {
        'confirm-modal': () => closeConfirmModal(false),
        'add-user-modal': () => window.closeAddUserModal?.(),
        'add-apikey-modal': () => window.closeAddApiKeyModal?.(),
        'reveal-apikey-modal': () => window.closeRevealApiKeyModal?.(),
        'schedule-modal': () => window.closeScheduleModal?.(),
        'add-campaign-modal': () => window.closeAddCampaignModal?.(),
    };
    document.addEventListener('keydown', (e) => {
        if (e.key !== 'Escape') return;
        const activeOverlay = document.querySelector('.modal-overlay.active');
        if (!activeOverlay) return;
        const handler = escCloseHandlers[activeOverlay.id];
        if (handler) handler(); else activeOverlay.classList.remove('active');
    });

    // Focus return: whichever element had focus when a modal opens gets it
    // back when that modal closes — generic across all 8 modals via a
    // class-attribute observer, so no individual open/close call site needs
    // to be touched.
    let modalTriggerEl = null;
    document.querySelectorAll('.modal-overlay').forEach(overlay => {
        new MutationObserver(() => {
            if (overlay.classList.contains('active')) {
                modalTriggerEl = document.activeElement;
                overlay.querySelector('input, button, [tabindex]')?.focus();
            } else if (modalTriggerEl) {
                modalTriggerEl.focus();
                modalTriggerEl = null;
            }
        }).observe(overlay, { attributes: true, attributeFilter: ['class'] });
    });

    function timeAgo(iso) {
        if (!iso) return '';
        const diffMs = Date.now() - new Date(iso).getTime();
        const mins = Math.floor(diffMs / 60000);
        if (mins < 1) return 'just now';
        if (mins < 60) return `${mins}m ago`;
        const hours = Math.floor(mins / 60);
        if (hours < 24) return `${hours}h ago`;
        return `${Math.floor(hours / 24)}d ago`;
    }

    function renderNotificationList(items) {
        const list = document.getElementById('notification-list');
        if (!list) return;
        if (!items.length) {
            list.innerHTML = '<div class="notification-empty">No notifications yet.</div>';
            return;
        }
        list.innerHTML = items.map(n => `
            <div class="notification-item ${esc(n.type)} ${n.is_read ? '' : 'unread'}">
                <div class="notification-dot"></div>
                <div class="notification-body">
                    <div class="notification-title">${esc(n.title)}</div>
                    <div class="notification-message">${esc(n.message)}</div>
                    <div class="notification-time">${esc(timeAgo(n.created_at))}</div>
                </div>
            </div>
        `).join('');
    }

    async function refreshNotifications() {
        try {
            const r = await fetch('/api/notifications?limit=30');
            if (!r.ok) return;
            const d = await r.json();
            renderNotificationList(d.notifications || []);
            const badge = document.getElementById('notification-count');
            const count = d.unread_count || 0;
            if (badge) {
                badge.textContent = count > 99 ? '99+' : String(count);
                badge.style.display = count > 0 ? 'block' : 'none';
            }
        } catch {}
    }

    async function toggleNotificationPanel() {
        const panel = document.getElementById('notification-panel');
        if (!panel) return;
        const opening = !panel.classList.contains('active');
        panel.classList.toggle('active', opening);
        if (opening) {
            await refreshNotifications();
            try {
                await fetch('/api/notifications/read', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({}),
                });
                const badge = document.getElementById('notification-count');
                if (badge) badge.style.display = 'none';
            } catch {}
        }
    }

    async function clearNotifications() {
        try {
            await fetch('/api/notifications/read', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({}),
            });
        } catch {}
        renderNotificationList([]);
        const badge = document.getElementById('notification-count');
        if (badge) badge.style.display = 'none';
    }

    function initNotifications() {
        document.getElementById('notification-bell')?.addEventListener('click', (e) => {
            e.stopPropagation();
            toggleNotificationPanel();
        });
        document.getElementById('clear-notifications')?.addEventListener('click', (e) => {
            e.stopPropagation();
            clearNotifications();
        });
        document.addEventListener('click', (e) => {
            const wrap = document.querySelector('.notification-wrap');
            const panel = document.getElementById('notification-panel');
            if (wrap && panel && panel.classList.contains('active') && !wrap.contains(e.target)) {
                panel.classList.remove('active');
            }
        });
        refreshNotifications();
        setInterval(refreshNotifications, 60000);
    }

    checkAuth();
    checkOllama();
    fetchLeads();
    loadDashboard();
    initNotifications();
});
