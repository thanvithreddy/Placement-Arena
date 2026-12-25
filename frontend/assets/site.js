/**
 * Placement Arena — Shared Site Utilities
 * - Privacy-first Analytics tracker
 * - Cookie & LocalStorage Consent Banner
 * - Standardized Footer with real contact address & legal links
 */
(function () {
  const CONSENT_KEY = 'pa_cookie_consent_v1';
  const ANALYTICS_KEY = 'pa_analytics_events';

  // 1. Lightweight Built-in Analytics Tracker
  window.paTrack = function (eventName, payload = {}) {
    try {
      const events = JSON.parse(localStorage.getItem(ANALYTICS_KEY) || '[]');
      events.push({
        event: eventName,
        path: window.location.pathname,
        ts: new Date().toISOString(),
        ...payload,
      });
      if (events.length > 50) events.splice(0, events.length - 50);
      localStorage.setItem(ANALYTICS_KEY, JSON.stringify(events));
      if (typeof window.gtag === 'function') {
        window.gtag('event', eventName, payload);
      }
    } catch (_) {}
  };

  // Track initial page view
  window.paTrack('page_view', { title: document.title });

  // 2. Cookie & Storage Consent Banner
  function renderCookieBanner() {
    if (localStorage.getItem(CONSENT_KEY)) return;
    const banner = document.createElement('div');
    banner.className = 'pa-cookie-banner';
    banner.setAttribute('role', 'dialog');
    banner.setAttribute('aria-label', 'Cookie and storage preferences');
    banner.innerHTML = `
      <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div class="text-xs text-slate-600 leading-relaxed">
          <strong class="text-slate-900">Cookies &amp; Session Storage:</strong>
          We use essential storage for secure exam authentication and proctoring telemetry.
          <a href="/privacy/index.html" class="text-indigo-700 font-semibold underline hover:text-indigo-900">Privacy Policy</a>.
        </div>
        <div class="flex items-center gap-2 shrink-0">
          <button type="button" id="pa-cookie-essential" class="px-3 py-1.5 text-xs font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-lg transition">Essential Only</button>
          <button type="button" id="pa-cookie-accept" class="px-3.5 py-1.5 text-xs font-bold text-white bg-indigo-700 hover:bg-indigo-800 rounded-lg transition">Accept All</button>
        </div>
      </div>
    `;
    document.body.appendChild(banner);
    document.getElementById('pa-cookie-accept').addEventListener('click', () => {
      localStorage.setItem(CONSENT_KEY, 'all');
      window.paTrack('cookie_consent', { choice: 'all' });
      banner.remove();
    });
    document.getElementById('pa-cookie-essential').addEventListener('click', () => {
      localStorage.setItem(CONSENT_KEY, 'essential');
      banner.remove();
    });
  }

  // 3. Shared Footer (only injected if #pa-site-footer placeholder exists)
  function renderFooter() {
    const mount = document.getElementById('pa-site-footer');
    if (!mount) return;
    mount.innerHTML = `
      <footer class="mt-16 border-t border-slate-200 bg-white">
        <div class="max-w-7xl mx-auto px-4 sm:px-6 py-10 grid grid-cols-1 md:grid-cols-4 gap-8 text-xs text-slate-600">
          <div class="space-y-2.5">
            <div class="flex items-center gap-2.5">
              <img src="/assets/favicon.svg" alt="Placement Arena logo" class="w-7 h-7 rounded-lg" />
              <span class="font-display font-extrabold text-sm text-slate-900">Placement Arena</span>
            </div>
            <p class="leading-relaxed text-slate-500">
              Enterprise-grade campus placement assessment platform for institutions and independent learners.
            </p>
          </div>
          <div class="space-y-2">
            <h4 class="font-bold text-slate-900 uppercase tracking-wider text-[11px]">Platform</h4>
            <ul class="space-y-1.5">
              <li><a href="/dashboard/index.html" class="hover:text-indigo-700">Student Dashboard</a></li>
              <li><a href="/leaderboard/index.html" class="hover:text-indigo-700">Leaderboard</a></li>
              <li><a href="/communication/index.html" class="hover:text-indigo-700">AI Speaking Lab</a></li>
              <li><a href="/translate/index.html" class="hover:text-indigo-700">Language Translator</a></li>
            </ul>
          </div>
          <div class="space-y-2">
            <h4 class="font-bold text-slate-900 uppercase tracking-wider text-[11px]">Legal</h4>
            <ul class="space-y-1.5">
              <li><a href="/privacy/index.html" class="hover:text-indigo-700">Privacy Policy</a></li>
              <li><a href="/terms/index.html" class="hover:text-indigo-700">Terms of Service</a></li>
              <li><a href="/login/index.html#register-institution" class="hover:text-indigo-700">Register Institution</a></li>
            </ul>
          </div>
          <div class="space-y-2">
            <h4 class="font-bold text-slate-900 uppercase tracking-wider text-[11px]">Contact Address</h4>
            <address class="not-italic leading-relaxed text-slate-500">
              Placement Arena EdTech Pvt. Ltd.<br/>
              4th Floor, Hive Tech Park, Madhapur<br/>
              Hyderabad, Telangana 500081, India<br/>
              <a href="mailto:support@placementarena.in" class="text-indigo-700 font-semibold hover:underline">support@placementarena.in</a>
            </address>
          </div>
        </div>
        <div class="border-t border-slate-100 py-4 px-4 sm:px-6 text-center text-[11px] text-slate-400">
          &copy; ${new Date().getFullYear()} Placement Arena EdTech Pvt. Ltd. All rights reserved.
        </div>
      </footer>
    `;
  }

  document.addEventListener('DOMContentLoaded', () => {
    renderFooter();
    renderCookieBanner();
  });
})();
