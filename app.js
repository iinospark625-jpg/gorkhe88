/* =========================================================
   GORKHE UI / UX — Vanilla JavaScript Application
   Exact implementation of the 5 reference screens:
   1. Dashboard (dash.jpeg)
   2. Report Scam (scam reports.jpeg)
   3. Message Scanner (message scanner.jpeg)
   4. Link Scanner (link scanner.jpeg)
   5. Settings (setting.jpeg)
   ========================================================= */

(() => {
  'use strict';

  const API_BASE = window.location.protocol === 'file:' ? 'http://127.0.0.1:8000' : '';
  const FEED_DEFAULT_LIMIT = 10;

  const DEFAULT_PROFILE = {
    fullName: 'Pratik Shrestha',
    role: 'Community Member / Verified Reporter',
    location: 'Kathmandu, Nepal',
    email: 'pratik.shrestha@gorkhe.com',
    phone: '+977 984-1234567',
    organization: 'Nepal Tech Community',
    language: 'English (Nepal)',
    anonymity: 'Always prompt before public feed',
    accountType: 'Free Community Account (Verified Reporter)',
    twoFactor: true,
    avatar: 'assets/avatar-profile.png',
  };

  const state = {
    totalScamsReported: 0,
    totalReportedToday: 0,
    reports: [],
    reportsTotal: 0,
    reportsTotalPages: 1,
    profile: { ...DEFAULT_PROFILE },
    notifications: [],
  };

  let currentRoute = 'dashboard';
  let activeFilter = 'All';
  let searchOpen = false;
  let searchQuery = '';
  let visibleCount = FEED_DEFAULT_LIMIT;
  let activePage = 1;
  let draftProfile = { ...state.profile };
  let selectedReportFile = null;
  let pendingAvatarFile = null;
  let selectedPlatforms = new Set();
  let selectedSeverity = 'Low Risk';
  let lastMessageScan = null;
  let lastLinkScan = null;
  let liveEventSource = null;
  let searchDebounceTimer = null;

  async function apiRequest(path, options = {}) {
    const res = await fetch(`${API_BASE}${path}`, options);
    const contentType = res.headers.get('content-type') || '';
    const data = contentType.includes('application/json') ? await res.json() : null;
    if (!res.ok) {
      let msg = 'Request failed.';
      if (data && typeof data.detail === 'string') {
        msg = data.detail;
      } else if (data && Array.isArray(data.detail) && data.detail[0]?.msg) {
        msg = data.detail[0].msg;
      }
      throw new Error(msg);
    }
    return data;
  }

  function resolveAssetUrl(url) {
    if (!url) return 'assets/avatar-profile.png';
    if (url.startsWith('/api/')) return `${API_BASE}${url}`;
    return url;
  }

  async function fetchReportsFromApi() {
    const params = new URLSearchParams({
      category: activeFilter,
      page: String(activePage),
      limit: String(visibleCount),
    });
    if (searchQuery.trim()) params.set('q', searchQuery.trim());
    const data = await apiRequest(`/api/reports?${params.toString()}`);
    state.reports = data.items;
    state.reportsTotal = data.total;
    state.reportsTotalPages = data.totalPages;
    state.totalScamsReported = data.totalScamsReported;
    state.totalReportedToday = data.totalReportedToday;
  }

  async function fetchNotificationsFromApi() {
    state.notifications = await apiRequest('/api/notifications');
  }

  async function fetchSettingsFromApi() {
    const profile = await apiRequest('/api/settings');
    state.profile = { ...profile, avatar: resolveAssetUrl(profile.avatar) };
    draftProfile = { ...state.profile };
  }

  function connectLiveStream() {
    if (liveEventSource) return;
    try {
      liveEventSource = new EventSource(`${API_BASE}/api/reports/stream`);
      liveEventSource.addEventListener('report_created', async (e) => {
        try {
          const payload = JSON.parse(e.data);
          if (typeof payload.totalScamsReported === 'number') {
            state.totalScamsReported = payload.totalScamsReported;
          }
          if (typeof payload.totalReportedToday === 'number') {
            state.totalReportedToday = payload.totalReportedToday;
          }
          if (payload.notification) {
            state.notifications.unshift(payload.notification);
            renderNotifications();
          }
          if (currentRoute === 'dashboard') {
            await fetchReportsFromApi();
            renderDashboard(document.getElementById('mainContent'));
          }
        } catch (_) { /* ignore malformed SSE payload */ }
      });
      liveEventSource.addEventListener('report_updated', async () => {
        if (currentRoute === 'dashboard') {
          try {
            await fetchReportsFromApi();
            renderDashboard(document.getElementById('mainContent'));
          } catch (_) { /* ignore transient error */ }
        }
      });
    } catch (_) { /* EventSource unsupported */ }
  }

  /* ----- Utility Helpers ----- */
  function escapeHtml(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatNumber(n) {
    return Number(n).toLocaleString('en-US');
  }

  function showToast(message, type = 'info') {
    const container = document.getElementById('toastContainer');
    const toast = document.createElement('div');
    toast.className = `toast ${type === 'success' ? 'toast-success' : type === 'danger' ? 'toast-danger' : ''}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = '0';
      toast.style.transition = 'opacity 0.2s ease';
      setTimeout(() => toast.remove(), 220);
    }, 3200);
  }

  function openModal(title, bodyHtml) {
    document.getElementById('modalTitle').textContent = title;
    document.getElementById('modalBody').innerHTML = bodyHtml;
    document.getElementById('modalBackdrop').classList.remove('hidden');
  }

  function closeModal() {
    document.getElementById('modalBackdrop').classList.add('hidden');
  }

  /* ----- Crisp inline icons for feed rows (matching dash.jpeg) ----- */
  function getRowIcon(type) {
    switch (type) {
      case 'sms':
        return `<span class="row-icon" style="background:rgba(218,62,74,0.16);border:1px solid rgba(218,62,74,0.34);">
          <svg viewBox="0 0 20 20" width="14" height="14" fill="none">
            <path d="M10 3v1.2M4.8 5.2l.8.8M15.2 5.2l-.8.8M6 13.5V10a4 4 0 0 1 8 0v3.5" stroke="#ff6b72" stroke-width="1.6" stroke-linecap="round"/>
            <rect x="4.5" y="13.5" width="11" height="2.6" rx="1" fill="#e14c54"/>
          </svg>
        </span>`;
      case 'link':
        return `<span class="row-icon" style="color:#a4b8d1;">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/>
            <path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>
          </svg>
        </span>`;
      case 'whatsapp':
        return `<span class="row-icon">
          <svg viewBox="0 0 24 24" width="19" height="19">
            <circle cx="12" cy="12" r="10" fill="#25d366"/>
            <path d="M16.6 14.3c-.2-.1-1.4-.7-1.6-.8-.2-.1-.4-.1-.5.1-.2.2-.6.8-.8.9-.1.2-.3.2-.5.1-.2-.1-1-.4-1.9-1.2-.7-.6-1.2-1.4-1.3-1.6-.1-.2 0-.4.1-.5l.4-.4c.1-.1.2-.2.2-.4.1-.1 0-.3 0-.4l-.7-1.7c-.2-.4-.4-.4-.5-.4h-.5c-.2 0-.4.1-.6.3-.2.2-.8.8-.8 1.9 0 1.1.8 2.2.9 2.4.1.2 1.6 2.5 3.9 3.5.5.2 1 .4 1.3.5.5.2 1 .1 1.4.1.4-.1 1.4-.6 1.6-1.1.2-.5.2-1 .1-1.1-.1-.1-.3-.2-.5-.3z" fill="#fff"/>
          </svg>
        </span>`;
      case 'email':
        return `<span class="row-icon">
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none">
            <rect x="2.5" y="5" width="19" height="14" rx="2" fill="#e6ecf5"/>
            <path d="M3 6l9 7 9-7" stroke="#5d6f8a" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
          </svg>
        </span>`;
      case 'phone':
        return `<span class="row-icon" style="color:#9eb0c9;">
          <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
            <path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.127.96.361 1.903.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.907.339 1.85.573 2.81.7A2 2 0 0 1 22 16.92z"/>
          </svg>
        </span>`;
      case 'facebook':
        return `<span class="row-icon">
          <svg viewBox="0 0 24 24" width="19" height="19">
            <circle cx="12" cy="12" r="10" fill="#1877f2"/>
            <path d="M13.5 19v-6h2l.3-2.3h-2.3V9.2c0-.7.2-1.1 1.2-1.1H16V6c-.2 0-1-.1-1.9-.1-1.9 0-3.1 1.1-3.1 3.2v1.6H9V13h2v6h2.5z" fill="#fff"/>
          </svg>
        </span>`;
      case 'crypto':
        return `<span class="row-icon">
          <svg viewBox="0 0 24 24" width="19" height="19">
            <circle cx="12" cy="12" r="10" fill="#f5b82e"/>
            <text x="12" y="16" text-anchor="middle" fill="#4f3300" font-size="11.5" font-weight="800" font-family="Inter,Arial,sans-serif">₿</text>
          </svg>
        </span>`;
      case 'messenger':
        return `<span class="row-icon">
          <svg viewBox="0 0 24 24" width="19" height="19">
            <circle cx="12" cy="12" r="10" fill="#0099ff"/>
            <path d="M7.5 14.3l3.1-3.4 2.1 1.8 3.8-3.4-3.1 3.4-2.1-1.8-3.8 3.4z" fill="#fff" stroke="#fff" stroke-width="0.6" stroke-linejoin="round"/>
          </svg>
        </span>`;
      default:
        return getRowIcon('link');
    }
  }

  /* ----- Navigation & Header Sync ----- */
  function syncHeaderAvatar() {
    const img = document.getElementById('headerAvatarImg');
    if (img) img.src = state.profile.avatar || 'assets/avatar-profile.png';
  }

  function renderNotifications() {
    const list = document.getElementById('notifList');
    if (!state.notifications.length) {
      list.innerHTML = `<div class="notif-empty">No new alerts</div>`;
      return;
    }
    list.innerHTML = state.notifications.map((n) => `
      <div class="notif-item">
        <strong>${escapeHtml(n.title)}</strong>
        <span>${escapeHtml(n.text)}</span>
      </div>
    `).join('');
  }

  function closeMobileSidebar() {
    document.getElementById('sidebar').classList.remove('open');
    document.getElementById('sidebarBackdrop').classList.add('hidden');
    document.getElementById('mobileMenuBtn').setAttribute('aria-expanded', 'false');
  }

  function navigate(route) {
    const valid = ['dashboard', 'report', 'message-scanner', 'link-scanner', 'settings'];
    currentRoute = valid.includes(route) ? route : 'dashboard';
    if (window.location.hash !== `#${currentRoute}`) {
      history.replaceState(null, '', `#${currentRoute}`);
    }
    document.querySelectorAll('.nav-item').forEach((item) => {
      item.classList.toggle('active', item.dataset.route === currentRoute);
    });
    closeMobileSidebar();
    renderCurrentView();
    window.scrollTo({ top: 0, behavior: 'auto' });
  }

  function renderCurrentView() {
    const main = document.getElementById('mainContent');
    switch (currentRoute) {
      case 'dashboard':
        renderDashboard(main);
        fetchReportsFromApi()
          .then(() => {
            if (currentRoute === 'dashboard') renderDashboard(main);
          })
          .catch(() => {});
        break;
      case 'report':
        renderReportScam(main);
        break;
      case 'message-scanner':
        renderMessageScanner(main);
        break;
      case 'link-scanner':
        renderLinkScanner(main);
        break;
      case 'settings':
        renderSettings(main);
        break;
    }
  }

  /* =========================================================
     View 1: Dashboard (dash.jpeg)
     ========================================================= */
  function renderDashboard(container) {
    const shown = state.reports;
    const totalMatching = state.reportsTotal;
    const totalPages = Math.max(1, state.reportsTotalPages || 1);
    const chips = ['All', 'Phishing Links', 'SMS Scams', 'Financial Fraud', 'Social Media'];
    const showingStart = shown.length ? (activePage - 1) * visibleCount + 1 : 0;
    const showingEnd = shown.length ? showingStart + shown.length - 1 : 0;
    const pageNumbers = Array.from({ length: Math.min(3, totalPages) }, (_, i) => i + 1);

    container.innerHTML = `
      <div class="stat-card" role="status">
        <span class="stat-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path>
            <line x1="12" y1="9" x2="12" y2="13"></line>
            <line x1="12" y1="17" x2="12.01" y2="17"></line>
          </svg>
        </span>
        <div>
          <div class="stat-label">Scams Reported:</div>
          <div class="stat-value" id="totalScamsValue">${formatNumber(state.totalScamsReported)}</div>
        </div>
      </div>

      <h1 class="section-heading">LATEST PUBLIC SCAM REPORTS</h1>

      <section class="feed-card" aria-label="Live Scam Reports Feed">
        <div class="feed-header">
          <div class="feed-title-group">
            <span class="feed-title">LIVE SCAM REPORTS FEED</span>
            <span class="feed-dot">·</span>
            <span class="feed-subtitle">Real-time Community Alerts</span>
          </div>
          <span class="live-badge"><span class="live-pulse"></span>LIVE</span>
        </div>

        <div class="feed-toolbar">
          <div class="filter-group">
            <button type="button" class="search-toggle-btn ${searchOpen ? 'active' : ''}" id="searchToggleBtn" aria-label="Search scam reports">
              <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round">
                <circle cx="11" cy="11" r="7"></circle>
                <line x1="20" y1="20" x2="16.2" y2="16.2"></line>
              </svg>
            </button>
            ${searchOpen ? `<input type="search" class="feed-search-input" id="feedSearchInput" placeholder="Search reports..." value="${escapeHtml(searchQuery)}" />` : ''}
            ${chips.map((c) => `
              <button type="button" class="chip ${activeFilter === c ? 'active' : ''}" data-filter="${escapeHtml(c)}">${escapeHtml(c)}</button>
            `).join('')}
          </div>
          <div class="today-count">Total Reported Today: <strong>${formatNumber(state.totalReportedToday)}</strong></div>
        </div>

        <div class="feed-list" id="feedList">
          ${shown.length ? shown.map((r) => `
            <article class="feed-row ${r.blocked ? 'is-blocked' : ''}" data-id="${escapeHtml(r.id)}">
              <div class="feed-row-main">
                ${getRowIcon(r.iconType)}
                <p class="feed-row-text">
                  <strong>${escapeHtml(r.typeLabel)}</strong> ${escapeHtml(r.headline)}${r.meta.map((m) => `<span class="sep">·</span>${escapeHtml(m)}`).join('')}
                </p>
              </div>
              <div class="feed-row-actions">
                <button type="button" class="btn-row btn-view" data-action="view" data-id="${escapeHtml(r.id)}">View Details</button>
                <button type="button" class="btn-row btn-block ${r.blocked ? 'blocked' : ''}" data-action="block" data-id="${escapeHtml(r.id)}">${r.blocked ? 'Blocked' : 'Block'}</button>
              </div>
            </article>
          `).join('') : `<div class="feed-empty">No matching reports found.</div>`}
        </div>

        <div class="feed-footer">
          <div class="feed-count">
            Showing ${showingStart}–${showingEnd} of ${formatNumber(activeFilter === 'All' && !searchQuery ? state.totalReportedToday : totalMatching)} reports ·
            <button type="button" class="load-more-btn" id="loadMoreBtn">Load More Reports</button>
          </div>
          <nav class="pagination" aria-label="Pagination">
            <button type="button" class="page-btn" data-page="${activePage - 1}" ${activePage <= 1 ? 'disabled' : ''} aria-label="Previous page">&lsaquo;</button>
            ${pageNumbers.map((p) => `<button type="button" class="page-btn ${activePage === p ? 'active' : ''}" data-page="${p}">${p}</button>`).join('')}
            ${totalPages > 3 ? `<span class="page-ellipsis">...</span><button type="button" class="page-btn ${activePage === totalPages ? 'active' : ''}" data-page="${totalPages}">${totalPages}</button>` : ''}
            <button type="button" class="page-btn" data-page="${activePage + 1}" ${activePage >= totalPages ? 'disabled' : ''} aria-label="Next page">&rsaquo;</button>
          </nav>
        </div>
      </section>
    `;

    // Bind events
    document.getElementById('searchToggleBtn').addEventListener('click', async () => {
      searchOpen = !searchOpen;
      if (!searchOpen) {
        searchQuery = '';
        activePage = 1;
        await fetchReportsFromApi().catch((err) => showToast(err.message, 'danger'));
      }
      renderDashboard(container);
      if (searchOpen) {
        const input = document.getElementById('feedSearchInput');
        if (input) input.focus();
      }
    });

    const searchInput = document.getElementById('feedSearchInput');
    if (searchInput) {
      searchInput.addEventListener('input', (e) => {
        searchQuery = e.target.value;
        activePage = 1;
        const pos = e.target.selectionStart;
        clearTimeout(searchDebounceTimer);
        searchDebounceTimer = setTimeout(async () => {
          try {
            await fetchReportsFromApi();
            renderDashboard(container);
            const ref = document.getElementById('feedSearchInput');
            if (ref) {
              ref.focus();
              ref.setSelectionRange(pos, pos);
            }
          } catch (err) {
            showToast(err.message, 'danger');
          }
        }, 180);
      });
    }

    container.querySelectorAll('.chip').forEach((btn) => {
      btn.addEventListener('click', async () => {
        activeFilter = btn.dataset.filter;
        activePage = 1;
        visibleCount = FEED_DEFAULT_LIMIT;
        try {
          await fetchReportsFromApi();
          renderDashboard(container);
        } catch (err) {
          showToast(err.message, 'danger');
        }
      });
    });

    container.querySelectorAll('[data-action="view"]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        try {
          const report = await apiRequest(`/api/reports/${encodeURIComponent(btn.dataset.id)}`);
          const evidenceRow = report.evidenceUrl
            ? `<dt>Evidence</dt><dd><a class="text-link" href="${escapeHtml(resolveAssetUrl(report.evidenceUrl))}" target="_blank" rel="noopener">${escapeHtml(report.evidenceName || 'Download attachment')}</a></dd>`
            : '';
          openModal('Scam Report Details', `
            <dl class="detail-kv">
              <dt>Type</dt><dd>${escapeHtml(report.typeLabel.replace(':', ''))}</dd>
              <dt>Category</dt><dd>${escapeHtml(report.category)}</dd>
              <dt>Summary</dt><dd>${escapeHtml(report.headline)}</dd>
              <dt>Source / Sender</dt><dd>${escapeHtml(report.source || 'Unknown')}</dd>
              <dt>Severity</dt><dd>${escapeHtml(report.severity || 'Medium')}</dd>
              <dt>Details</dt><dd>${escapeHtml(report.details || report.meta.join(' · '))}</dd>
              ${evidenceRow}
              <dt>Status</dt><dd>${report.blocked ? 'Blocked by you' : escapeHtml(report.meta[report.meta.length - 1] || 'Active')}</dd>
            </dl>
            <div class="modal-actions">
              <button type="button" class="btn-secondary" id="modalCloseInner">Close</button>
              <button type="button" class="btn-row btn-block ${report.blocked ? 'blocked' : ''}" id="modalBlockBtn" style="height:36px;padding:0 16px;font-size:13px;">${report.blocked ? 'Unblock' : 'Block Source'}</button>
            </div>
          `);
          document.getElementById('modalCloseInner').addEventListener('click', closeModal);
          document.getElementById('modalBlockBtn').addEventListener('click', async () => {
            await toggleBlockReport(report.id);
            closeModal();
          });
        } catch (err) {
          showToast(err.message, 'danger');
        }
      });
    });

    container.querySelectorAll('[data-action="block"]').forEach((btn) => {
      btn.addEventListener('click', () => toggleBlockReport(btn.dataset.id));
    });

    document.getElementById('loadMoreBtn').addEventListener('click', async () => {
      if (showingEnd < totalMatching) {
        visibleCount = Math.min(100, visibleCount + 5);
        try {
          await fetchReportsFromApi();
          renderDashboard(container);
        } catch (err) {
          showToast(err.message, 'danger');
        }
      } else {
        showToast('All loaded reports are currently visible.');
      }
    });

    container.querySelectorAll('.page-btn').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const p = Number(btn.dataset.page);
        if (!Number.isFinite(p) || p < 1 || p > totalPages || p === activePage) return;
        activePage = p;
        try {
          await fetchReportsFromApi();
          renderDashboard(container);
        } catch (err) {
          showToast(err.message, 'danger');
        }
      });
    });
  }

  async function toggleBlockReport(id) {
    try {
      const updated = await apiRequest(`/api/reports/${encodeURIComponent(id)}/block`, {
        method: 'PATCH',
      });
      await fetchReportsFromApi();
      renderCurrentView();
      showToast(
        updated.blocked ? `Blocked ${updated.typeLabel.replace(':', '')} source.` : `Unblocked ${updated.typeLabel.replace(':', '')} source.`,
        updated.blocked ? 'danger' : 'info'
      );
    } catch (err) {
      showToast(err.message, 'danger');
    }
  }

  /* =========================================================
     View 2: Report a Scam (scam reports.jpeg)
     ========================================================= */
  function renderReportScam(container) {
    const platforms = ['SMS', 'WhatsApp', 'Facebook', 'Telegram', 'Email', 'Website', 'Viber'];
    const severities = ['Low Risk', 'Medium', 'High', 'Critical'];

    container.innerHTML = `
      <div class="page-header">
        <h1 class="page-title">REPORT A SCAM</h1>
        <p class="page-subtitle">Help protect the community by reporting fraudulent activity, phishing, or cyber scams in real-time.</p>
      </div>

      <form class="panel-card form-stack" id="reportForm" novalidate>
        <h2 class="panel-title" style="margin-bottom:2px;">Scam Details</h2>

        <div class="form-row form-row-report-top">
          <div class="form-group">
            <label class="form-label" for="scamCategory">Scam Category</label>
            <div class="select-wrap">
              <select id="scamCategory" class="form-control">
                <option value="Phishing Link">Phishing Link</option>
                <option value="SMS Scams">SMS Scams</option>
                <option value="Financial Fraud">Financial Fraud</option>
                <option value="Social Media">Social Media</option>
                <option value="Voice Phishing">Voice Phishing</option>
                <option value="Crypto Scam">Crypto Scam</option>
              </select>
            </div>
          </div>

          <div class="form-group">
            <label class="form-label" for="scamTitle">Scam Title / Brief Description</label>
            <div class="input-with-hint">
              <input id="scamTitle" type="text" class="form-control" autocomplete="off" />
              <div class="input-hint-overlay" id="scamTitleHint">
                <span class="hint-example">Inland Revenue Dept - Fake Tax Refund SMS</span>
                <span class="hint-sub">Summarize the scam briefly...</span>
              </div>
            </div>
          </div>
        </div>

        <div class="form-group">
          <label class="form-label" for="scamSource">Scam Source / Sender</label>
          <input id="scamSource" type="text" class="form-control" placeholder="Phone number, URL, email address, or social media handle, e.g., +977-9801... or http://..." />
        </div>

        <div class="form-group">
          <label class="form-label" for="scamContent">Scam Content / Message Text</label>
          <textarea id="scamContent" class="form-control" placeholder="Paste the message, text, link, or scam details here..."></textarea>
        </div>

        <div class="form-group">
          <label class="form-label">Evidence / Screenshot</label>
          <div class="dropzone" id="evidenceDropzone">
            <div class="dropzone-left">
              <span class="dropzone-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path>
                  <polyline points="17 8 12 3 7 8"></polyline>
                  <line x1="12" y1="3" x2="12" y2="15"></line>
                </svg>
              </span>
              <div>
                <div class="dropzone-title">Upload screenshot, chat transcript, or image (Max 5MB)</div>
                <div class="dropzone-sub">Drag and drop or browse files</div>
              </div>
            </div>
            <button type="button" class="browse-btn" id="browseFilesBtn">Browse Files</button>
            <input type="file" id="evidenceFileInput" accept="image/*,.pdf,.txt" hidden />
          </div>
          <div id="filePreviewSlot"></div>
        </div>

        <div class="report-meta-row">
          <div class="form-group">
            <label class="form-label">Target / Affected Platform</label>
            <div class="platform-pills" id="platformPills">
              ${platforms.map((p) => `
                <button type="button" class="platform-pill ${selectedPlatforms.has(p) ? 'active' : ''}" data-platform="${p}">${p}</button>
              `).join('')}
            </div>
          </div>

          <div class="form-group">
            <label class="form-label">Estimated Severity</label>
            <div class="severity-group" id="severityGroup" role="radiogroup" aria-label="Estimated Severity">
              ${severities.map((s) => `
                <button type="button" class="severity-option ${selectedSeverity === s ? 'active' : ''}" data-severity="${s}" role="radio" aria-checked="${selectedSeverity === s}">
                  <span class="radio-dot" aria-hidden="true"></span>
                  <span>${s}</span>
                </button>
              `).join('')}
            </div>
          </div>
        </div>

        <label class="checkbox-row">
          <input type="checkbox" id="reportAnonymous" checked />
          <span>Report anonymously to public feed (hide my identity)</span>
        </label>

        <button type="submit" class="btn-submit-full btn-danger-full">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path>
            <line x1="12" y1="9" x2="12" y2="13"></line>
            <line x1="12" y1="17" x2="12.01" y2="17"></line>
          </svg>
          <span>SUBMIT REPORT TO COMMUNITY FEED</span>
        </button>

        <p class="form-helper-text">Your report will immediately alert users in the Live Scam Feed</p>
      </form>
    `;

    // Hint overlay toggle for Scam Title
    const titleInput = document.getElementById('scamTitle');
    const titleHint = document.getElementById('scamTitleHint');
    const syncHint = () => {
      titleHint.style.display = titleInput.value.length ? 'none' : 'flex';
    };
    titleInput.addEventListener('input', syncHint);
    titleInput.addEventListener('focus', () => { titleHint.style.opacity = '0.55'; });
    titleInput.addEventListener('blur', () => { titleHint.style.opacity = '1'; syncHint(); });

    // File upload / drag-and-drop
    const fileInput = document.getElementById('evidenceFileInput');
    const dropzone = document.getElementById('evidenceDropzone');
    const browseBtn = document.getElementById('browseFilesBtn');
    const previewSlot = document.getElementById('filePreviewSlot');

    function renderFilePreview() {
      if (!selectedReportFile) {
        previewSlot.innerHTML = '';
        return;
      }
      const kb = Math.max(1, Math.round(selectedReportFile.size / 1024));
      previewSlot.innerHTML = `
        <div class="file-preview">
          <span>${escapeHtml(selectedReportFile.name)} (${kb} KB)</span>
          <button type="button" class="file-remove-btn" id="removeEvidenceBtn" aria-label="Remove file">&times;</button>
        </div>
      `;
      document.getElementById('removeEvidenceBtn').addEventListener('click', () => {
        selectedReportFile = null;
        fileInput.value = '';
        renderFilePreview();
      });
    }

    function handleFile(file) {
      if (!file) return;
      if (file.size > 5 * 1024 * 1024) {
        showToast('File exceeds the 5MB limit.', 'danger');
        return;
      }
      selectedReportFile = file;
      renderFilePreview();
    }

    browseBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      fileInput.click();
    });
    dropzone.addEventListener('click', () => fileInput.click());
    fileInput.addEventListener('change', () => handleFile(fileInput.files[0]));
    dropzone.addEventListener('dragover', (e) => {
      e.preventDefault();
      dropzone.classList.add('drag-over');
    });
    dropzone.addEventListener('dragleave', () => dropzone.classList.remove('drag-over'));
    dropzone.addEventListener('drop', (e) => {
      e.preventDefault();
      dropzone.classList.remove('drag-over');
      handleFile(e.dataTransfer.files[0]);
    });
    renderFilePreview();

    // Platform multi-select pills
    document.getElementById('platformPills').querySelectorAll('.platform-pill').forEach((pill) => {
      pill.addEventListener('click', () => {
        const p = pill.dataset.platform;
        if (selectedPlatforms.has(p)) selectedPlatforms.delete(p);
        else selectedPlatforms.add(p);
        pill.classList.toggle('active');
      });
    });

    // Severity segmented selector
    document.getElementById('severityGroup').querySelectorAll('.severity-option').forEach((opt) => {
      opt.addEventListener('click', () => {
        selectedSeverity = opt.dataset.severity;
        document.getElementById('severityGroup').querySelectorAll('.severity-option').forEach((el) => {
          const isAct = el.dataset.severity === selectedSeverity;
          el.classList.toggle('active', isAct);
          el.setAttribute('aria-checked', String(isAct));
        });
      });
    });

    // Submit handler
    document.getElementById('reportForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const category = document.getElementById('scamCategory').value;
      const title = document.getElementById('scamTitle').value.trim();
      const source = document.getElementById('scamSource').value.trim();
      const content = document.getElementById('scamContent').value.trim();
      const anonymous = document.getElementById('reportAnonymous').checked;

      if (!title && !source && !content) {
        showToast('Please enter scam title, source, or message content.', 'danger');
        return;
      }

      const formData = new FormData();
      formData.append('category', category);
      formData.append('title', title);
      formData.append('source', source);
      formData.append('content', content);
      formData.append('severity', selectedSeverity);
      formData.append('anonymous', String(anonymous));
      Array.from(selectedPlatforms).forEach((p) => formData.append('platforms', p));
      if (selectedReportFile) formData.append('evidence', selectedReportFile);

      try {
        await apiRequest('/api/reports', { method: 'POST', body: formData });
        selectedReportFile = null;
        selectedPlatforms.clear();
        activePage = 1;
        await Promise.all([fetchReportsFromApi(), fetchNotificationsFromApi()]);
        renderNotifications();
        showToast('Report submitted to Live Scam Feed.', 'success');
        navigate('dashboard');
      } catch (err) {
        showToast(err.message, 'danger');
      }
    });
  }

  /* =========================================================
     View 3: Message Scanner (message scanner.jpeg)
     ========================================================= */
  function renderScanResultHtml(result) {
    if (!result) return '';
    return `
      <div class="scan-result verdict-${result.verdict}" role="region" aria-label="Scan results">
        <div class="scan-result-header">
          <span class="scan-verdict-badge">${escapeHtml(result.label)}</span>
          <span class="scan-score">Risk Score: ${result.score}/100</span>
        </div>
        <ul class="scan-findings">
          ${result.indicators.map((i) => `<li>${escapeHtml(i)}</li>`).join('')}
        </ul>
      </div>
    `;
  }

  function renderMessageScanner(container) {
    container.innerHTML = `
      <div class="page-header">
        <h1 class="page-title">MESSAGE SCANNER</h1>
        <p class="page-subtitle">Scan suspicious SMS, emails, WhatsApp messages, or chat transcripts for fraud, phishing, scams, and malicious intent.</p>
      </div>

      <section class="panel-card scanner-card-message">
        <h2 class="panel-title" style="margin-bottom:0;">Scan Details</h2>

        <div class="form-group message-source-wrap">
          <label class="form-label" for="msgSource">Message Source / Platform</label>
          <div class="select-wrap">
            <select id="msgSource" class="form-control">
              <option value="SMS">SMS</option>
              <option value="WhatsApp">WhatsApp</option>
              <option value="Email">Email</option>
              <option value="Facebook">Facebook</option>
              <option value="Telegram">Telegram</option>
              <option value="Viber">Viber</option>
            </select>
          </div>
        </div>

        <div class="form-group message-content-group">
          <label class="form-label" for="msgContent">Message Content</label>
          <textarea id="msgContent" class="form-control" placeholder="Paste the suspicious SMS text, email body, or chat transcript here to scan for phishing, fraud, malicious links, or social engineering tricks..."></textarea>
        </div>

        <label class="checkbox-row">
          <input type="checkbox" id="msgAutoReport" checked />
          <span>Report automatically to Live Scam Feed if verified as a threat</span>
        </label>

        <button type="button" class="btn-submit-full btn-blue-full" id="scanMessageBtn">SCAN MESSAGE</button>

        <p class="form-helper-text">Powered by Gorkhe AI threat intelligence and live community database.</p>
      </section>

      <div id="msgScanResult">${renderScanResultHtml(lastMessageScan)}</div>
    `;

    document.getElementById('scanMessageBtn').addEventListener('click', async () => {
      const content = document.getElementById('msgContent').value.trim();
      const source = document.getElementById('msgSource').value;
      const autoReport = document.getElementById('msgAutoReport').checked;

      if (!content) {
        showToast('Paste a message to scan first.', 'danger');
        return;
      }

      try {
        lastMessageScan = await apiRequest('/api/scan/message', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ source, content, autoReport }),
        });
        document.getElementById('msgScanResult').innerHTML = renderScanResultHtml(lastMessageScan);

        if (lastMessageScan.autoReported) {
          state.totalScamsReported = lastMessageScan.totalScamsReported ?? state.totalScamsReported + 1;
          state.totalReportedToday = lastMessageScan.totalReportedToday ?? state.totalReportedToday + 1;
          await fetchNotificationsFromApi();
          renderNotifications();
          showToast('Threat verified and added to Live Scam Feed.', 'danger');
        } else {
          showToast(`Scan complete — ${lastMessageScan.label}.`, lastMessageScan.verdict === 'safe' ? 'success' : 'info');
        }
      } catch (err) {
        showToast(err.message, 'danger');
      }
    });
  }

  /* =========================================================
     View 4: Link Scanner (link scanner.jpeg)
     ========================================================= */
  function renderLinkScanner(container) {
    container.innerHTML = `
      <div class="page-header">
        <h1 class="page-title">LINK SCANNER</h1>
        <p class="page-subtitle">Scan URLs, domain names, shortened links, or suspicious websites to detect phishing, malware, scams, or malicious redirects.</p>
      </div>

      <section class="panel-card scanner-card-link">
        <h2 class="panel-title" style="margin-bottom:0;">Scan Details</h2>

        <div class="form-group">
          <label class="form-label" for="linkInput">Target URL / Website Link</label>
          <input id="linkInput" type="url" class="form-control cyan-focus" placeholder="https:// or paste suspicious link here... (e.g., http://free-gift-festival.net/claim)" />
        </div>

        <label class="checkbox-row">
          <input type="checkbox" id="linkAutoReport" checked />
          <span>Report automatically to Live Scam Feed if verified as malicious</span>
        </label>

        <button type="button" class="btn-submit-full btn-cyan-full" id="scanLinkBtn">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"></path>
            <path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"></path>
          </svg>
          <span>SCAN LINK</span>
        </button>

        <p class="form-helper-text">Powered by Gorkhe AI link verification engine and real-time community threat intelligence.</p>
      </section>

      <div id="linkScanResult">${renderScanResultHtml(lastLinkScan)}</div>
    `;

    const doScan = async () => {
      const urlVal = document.getElementById('linkInput').value.trim();
      const autoReport = document.getElementById('linkAutoReport').checked;

      if (!urlVal) {
        showToast('Enter a URL or website link to scan.', 'danger');
        return;
      }

      try {
        lastLinkScan = await apiRequest('/api/scan/link', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ url: urlVal, autoReport }),
        });
        document.getElementById('linkScanResult').innerHTML = renderScanResultHtml(lastLinkScan);

        if (lastLinkScan.autoReported) {
          state.totalScamsReported = lastLinkScan.totalScamsReported ?? state.totalScamsReported + 1;
          state.totalReportedToday = lastLinkScan.totalReportedToday ?? state.totalReportedToday + 1;
          await fetchNotificationsFromApi();
          renderNotifications();
          showToast('Malicious link reported to Live Scam Feed.', 'danger');
        } else {
          showToast(`Scan complete — ${lastLinkScan.label}.`, lastLinkScan.verdict === 'safe' ? 'success' : 'info');
        }
      } catch (err) {
        showToast(err.message, 'danger');
      }
    };

    document.getElementById('scanLinkBtn').addEventListener('click', doScan);
    document.getElementById('linkInput').addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        doScan();
      }
    });
  }

  /* =========================================================
     View 5: Settings (setting.jpeg)
     ========================================================= */
  function renderSettings(container) {
    const p = draftProfile;
    const checkSvg = `<svg viewBox="0 0 16 16" width="11" height="11" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 8.5 6.5 12 13 4.5"></polyline></svg>`;

    container.innerHTML = `
      <div class="page-header">
        <h1 class="page-title">SETTINGS</h1>
        <p class="page-subtitle">Manage your personal account, security preferences, and notification settings.</p>
      </div>

      <section class="panel-card settings-card">
        <div class="settings-tabs">
          <button type="button" class="tab-pill">
            <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"></path>
              <circle cx="12" cy="7" r="4"></circle>
            </svg>
            <span>User Profile</span>
          </button>
        </div>

        <h2 class="settings-section-title">Profile Information</h2>

        <div class="profile-summary">
          <div class="profile-identity">
            <div class="profile-avatar-lg">
              <img src="${escapeHtml(p.avatar)}" alt="${escapeHtml(p.fullName)}" id="settingsAvatarPreview" />
            </div>
            <div>
              <div class="profile-name" id="profileNameHeading">${escapeHtml(p.fullName)}</div>
              <div class="profile-role">${escapeHtml(p.role)}</div>
              <div class="profile-location">
                <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"></path>
                  <circle cx="12" cy="10" r="3"></circle>
                </svg>
                <span>${escapeHtml(p.location)}</span>
              </div>
            </div>
          </div>

          <button type="button" class="btn-secondary" id="changePhotoBtn">
            <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"></path>
              <circle cx="12" cy="13" r="4"></circle>
            </svg>
            <span>Change Photo</span>
          </button>
          <input type="file" id="avatarFileInput" accept="image/*" hidden />
        </div>

        <div class="settings-grid">
          <div class="form-group">
            <label class="form-label" for="setFullName">Full Name</label>
            <input id="setFullName" type="text" class="form-control cyan-focus" value="${escapeHtml(p.fullName)}" />
          </div>

          <div class="form-group">
            <label class="form-label" for="setEmail">Email Address</label>
            <div class="input-with-check">
              <input id="setEmail" type="email" class="form-control cyan-focus" value="${escapeHtml(p.email)}" />
              <span class="verified-check" title="Verified">${checkSvg}</span>
            </div>
          </div>

          <div class="form-group">
            <label class="form-label" for="setPhone">Phone Number</label>
            <div class="input-with-check">
              <input id="setPhone" type="tel" class="form-control cyan-focus" value="${escapeHtml(p.phone)}" />
              <span class="verified-check" title="Verified">${checkSvg}</span>
            </div>
          </div>

          <div class="form-group">
            <label class="form-label" for="setOrg">Organization / Community</label>
            <div class="input-with-check">
              <input id="setOrg" type="text" class="form-control cyan-focus" value="${escapeHtml(p.organization)}" style="padding-right:14px;" />
              <span class="optional-hint" id="orgOptionalHint" style="${p.organization === 'Nepal Tech Community' ? '' : 'display:none;'}">(Optional)</span>
            </div>
          </div>

          <div class="form-group">
            <label class="form-label" for="setLang">Language / Region</label>
            <div class="select-wrap">
              <select id="setLang" class="form-control cyan-focus">
                <option value="English (Nepal)" ${p.language === 'English (Nepal)' ? 'selected' : ''}>English (Nepal)</option>
                <option value="Nepali (नेपाली)" ${p.language === 'Nepali (नेपाली)' ? 'selected' : ''}>Nepali (नेपाली)</option>
                <option value="English (Global)" ${p.language === 'English (Global)' ? 'selected' : ''}>English (Global)</option>
              </select>
            </div>
          </div>

          <div class="form-group">
            <label class="form-label" for="setAnon">Report Anonymity Default</label>
            <div class="select-wrap">
              <select id="setAnon" class="form-control cyan-focus">
                <option value="Always prompt before public feed" ${p.anonymity === 'Always prompt before public feed' ? 'selected' : ''}>Always prompt before public feed</option>
                <option value="Always report anonymously" ${p.anonymity === 'Always report anonymously' ? 'selected' : ''}>Always report anonymously</option>
                <option value="Show verified reporter badge" ${p.anonymity === 'Show verified reporter badge' ? 'selected' : ''}>Show verified reporter badge</option>
              </select>
            </div>
          </div>
        </div>

        <h2 class="settings-section-title" style="margin-bottom:12px;">Account Activity &amp; Security</h2>

        <div class="security-grid">
          <div class="form-group">
            <label class="form-label" for="setAccountType">Account Type</label>
            <input id="setAccountType" type="text" class="form-control" value="${escapeHtml(p.accountType)}" readonly />
          </div>

          <div class="form-group">
            <label class="form-label" for="setPassword">Password</label>
            <div class="password-inline">
              <input id="setPassword" type="password" class="form-control" value="••••••••••••" readonly />
              <button type="button" class="btn-secondary" id="changePasswordBtn">Change Password</button>
            </div>
          </div>
        </div>

        <div class="twofa-row">
          <span class="twofa-label">Two-Factor Authentication (2FA)</span>
          <span class="badge-enabled">${checkSvg}<span>${p.twoFactor ? 'Enabled' : 'Disabled'}</span></span>
        </div>

        <div class="settings-footer">
          <button type="button" class="btn-secondary" id="discardChangesBtn">Discard Changes</button>
          <button type="button" class="btn-save" id="saveChangesBtn">
            <svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <polyline points="2.5 8.5 6.2 12.2 13.5 4"></polyline>
            </svg>
            <span>SAVE CHANGES</span>
          </button>
        </div>
      </section>
    `;

    // Bind live draft updates
    const orgInput = document.getElementById('setOrg');
    const orgHint = document.getElementById('orgOptionalHint');
    orgInput.addEventListener('input', () => {
      draftProfile.organization = orgInput.value;
      orgHint.style.display = orgInput.value === 'Nepal Tech Community' ? '' : 'none';
    });

    document.getElementById('setFullName').addEventListener('input', (e) => {
      draftProfile.fullName = e.target.value;
      document.getElementById('profileNameHeading').textContent = e.target.value || 'User';
    });
    document.getElementById('setEmail').addEventListener('input', (e) => { draftProfile.email = e.target.value; });
    document.getElementById('setPhone').addEventListener('input', (e) => { draftProfile.phone = e.target.value; });
    document.getElementById('setLang').addEventListener('change', (e) => { draftProfile.language = e.target.value; });
    document.getElementById('setAnon').addEventListener('change', (e) => { draftProfile.anonymity = e.target.value; });

    // Avatar photo change
    const avatarInput = document.getElementById('avatarFileInput');
    document.getElementById('changePhotoBtn').addEventListener('click', () => avatarInput.click());
    avatarInput.addEventListener('change', () => {
      const file = avatarInput.files[0];
      if (!file) return;
      if (file.size > 5 * 1024 * 1024) {
        showToast('File exceeds the 5MB limit.', 'danger');
        return;
      }
      pendingAvatarFile = file;
      const reader = new FileReader();
      reader.onload = () => {
        draftProfile.avatar = reader.result;
        document.getElementById('settingsAvatarPreview').src = reader.result;
      };
      reader.readAsDataURL(file);
    });

    // Change Password modal
    document.getElementById('changePasswordBtn').addEventListener('click', () => {
      openModal('Change Password', `
        <div class="form-group">
          <label class="form-label" for="pwCurrent">Current Password</label>
          <input id="pwCurrent" type="password" class="form-control cyan-focus" placeholder="Enter current password" />
        </div>
        <div class="form-group">
          <label class="form-label" for="pwNew">New Password</label>
          <input id="pwNew" type="password" class="form-control cyan-focus" placeholder="Enter new password (min 8 characters)" />
        </div>
        <div class="modal-actions">
          <button type="button" class="btn-secondary" id="pwCancelBtn">Cancel</button>
          <button type="button" class="btn-save" id="pwConfirmBtn">Update Password</button>
        </div>
      `);
      document.getElementById('pwCancelBtn').addEventListener('click', closeModal);
      document.getElementById('pwConfirmBtn').addEventListener('click', async () => {
        const currentPassword = document.getElementById('pwCurrent').value;
        const newPassword = document.getElementById('pwNew').value;
        if (!currentPassword) {
          showToast('Enter your current password.', 'danger');
          return;
        }
        if (newPassword.length < 8) {
          showToast('New password must be at least 8 characters.', 'danger');
          return;
        }
        try {
          await apiRequest('/api/settings/password', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ currentPassword, newPassword }),
          });
          closeModal();
          showToast('Password updated successfully.', 'success');
        } catch (err) {
          showToast(err.message, 'danger');
        }
      });
    });

    // Discard & Save
    document.getElementById('discardChangesBtn').addEventListener('click', () => {
      pendingAvatarFile = null;
      draftProfile = { ...state.profile };
      renderSettings(container);
      showToast('Unsaved changes discarded.');
    });

    document.getElementById('saveChangesBtn').addEventListener('click', async () => {
      try {
        const updated = await apiRequest('/api/settings', {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            fullName: draftProfile.fullName,
            email: draftProfile.email,
            phone: draftProfile.phone,
            organization: draftProfile.organization,
            language: draftProfile.language,
            anonymity: draftProfile.anonymity,
          }),
        });
        let latestProfile = updated;
        if (pendingAvatarFile) {
          const avForm = new FormData();
          avForm.append('avatar', pendingAvatarFile);
          const avRes = await apiRequest('/api/settings/avatar', { method: 'POST', body: avForm });
          latestProfile = avRes.profile;
          pendingAvatarFile = null;
        }
        state.profile = { ...latestProfile, avatar: resolveAssetUrl(latestProfile.avatar) };
        draftProfile = { ...state.profile };
        syncHeaderAvatar();
        showToast('Settings saved successfully.', 'success');
      } catch (err) {
        showToast(err.message, 'danger');
      }
    });
  }

  /* ----- Bootstrap Events ----- */
  async function init() {
    document.querySelectorAll('[data-route]').forEach((el) => {
      el.addEventListener('click', (e) => {
        e.preventDefault();
        navigate(el.dataset.route);
      });
    });

    // Mobile sidebar toggle
    const menuBtn = document.getElementById('mobileMenuBtn');
    const sidebar = document.getElementById('sidebar');
    const backdrop = document.getElementById('sidebarBackdrop');
    menuBtn.addEventListener('click', () => {
      const open = sidebar.classList.toggle('open');
      backdrop.classList.toggle('hidden', !open);
      menuBtn.setAttribute('aria-expanded', String(open));
    });
    backdrop.addEventListener('click', closeMobileSidebar);

    // Notification popover
    const notifBtn = document.getElementById('notificationBtn');
    const notifPopover = document.getElementById('notifPopover');
    notifBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      const willOpen = notifPopover.classList.contains('hidden');
      notifPopover.classList.toggle('hidden', !willOpen);
      notifBtn.setAttribute('aria-expanded', String(willOpen));
    });
    document.getElementById('markReadBtn').addEventListener('click', async () => {
      try {
        await apiRequest('/api/notifications', { method: 'DELETE' });
        state.notifications = [];
        renderNotifications();
      } catch (err) {
        showToast(err.message, 'danger');
      }
    });
    document.addEventListener('click', (e) => {
      if (!notifPopover.contains(e.target) && e.target !== notifBtn) {
        notifPopover.classList.add('hidden');
        notifBtn.setAttribute('aria-expanded', 'false');
      }
    });

    // Modal close handlers
    document.getElementById('modalCloseBtn').addEventListener('click', closeModal);
    document.getElementById('modalBackdrop').addEventListener('click', (e) => {
      if (e.target === e.currentTarget) closeModal();
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        closeModal();
        closeMobileSidebar();
        notifPopover.classList.add('hidden');
      }
    });

    // Hydrate state from backend API
    try {
      await Promise.all([
        fetchReportsFromApi(),
        fetchNotificationsFromApi(),
        fetchSettingsFromApi(),
      ]);
      connectLiveStream();
    } catch (err) {
      showToast(`Backend unavailable: ${err.message}`, 'danger');
    }

    syncHeaderAvatar();
    renderNotifications();

    // Initial route from hash
    const initialHash = window.location.hash.replace('#', '');
    navigate(initialHash || 'dashboard');
    window.addEventListener('hashchange', () => {
      const r = window.location.hash.replace('#', '');
      if (r && r !== currentRoute) navigate(r);
    });
  }

  document.addEventListener('DOMContentLoaded', init);
})();
