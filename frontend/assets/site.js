/**
 * CodeHire — Shared Site Utilities
 * - Privacy-first Analytics tracker
 * - Cookie & LocalStorage Consent Banner
 * - Standardized Footer with contact address & legal links
 */
(function () {
  const CONSENT_KEY = 'ch_cookie_consent_v1';
  const ANALYTICS_KEY = 'ch_analytics_events';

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

  window.paTrack('page_view', { title: document.title });

  function renderCookieBanner() {
    if (localStorage.getItem(CONSENT_KEY)) return;
    const banner = document.createElement('div');
    banner.className = 'ch-cookie-banner';
    banner.setAttribute('role', 'dialog');
    banner.setAttribute('aria-label', 'Cookie and storage preferences');
    banner.innerHTML = `
      <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div class="text-xs text-gray-600 leading-relaxed">
          <strong class="text-gray-900">Cookies &amp; Storage:</strong>
          Essential browser storage is used for authentication and assessment integrity.
          <a href="/privacy/index.html" class="text-teal-700 font-medium underline hover:text-teal-900">Privacy Policy</a>.
        </div>
        <div class="flex items-center gap-2 shrink-0">
          <button type="button" id="ch-cookie-essential" class="ch-btn-secondary !min-h-[32px] !py-1 !px-3 !text-xs">Essential Only</button>
          <button type="button" id="ch-cookie-accept" class="ch-btn-primary !min-h-[32px] !py-1 !px-3.5 !text-xs">Accept</button>
        </div>
      </div>
    `;
    document.body.appendChild(banner);
    document.getElementById('ch-cookie-accept').addEventListener('click', () => {
      localStorage.setItem(CONSENT_KEY, 'all');
      window.paTrack('cookie_consent', { choice: 'all' });
      banner.remove();
    });
    document.getElementById('ch-cookie-essential').addEventListener('click', () => {
      localStorage.setItem(CONSENT_KEY, 'essential');
      banner.remove();
    });
  }

  function renderFooter() {
    const mount = document.getElementById('pa-site-footer');
    if (!mount) return;
    mount.innerHTML = `
      <footer class="mt-16 border-t border-gray-200 bg-white">
        <div class="max-w-7xl mx-auto px-4 sm:px-6 py-10 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-8 text-xs text-gray-600">
          <div class="space-y-2.5">
            <div class="flex items-center gap-2">
              <img src="/assets/favicon.svg" alt="CodeHire logo" class="w-6 h-6 rounded" />
              <span class="font-semibold text-sm text-gray-900 tracking-tight">CodeHire</span>
            </div>
            <p class="leading-relaxed text-gray-500">
              Technical assessment, coding evaluation, and communication readiness platform for institutions and candidates.
            </p>
          </div>
          <div class="space-y-2">
            <h4 class="font-semibold text-gray-900 uppercase tracking-wider text-[11px]">Workspace</h4>
            <ul class="space-y-1.5">
              <li><a href="/dashboard/index.html" class="hover:text-teal-700">Dashboard</a></li>
              <li><a href="/leaderboard/index.html" class="hover:text-teal-700">Leaderboard</a></li>
              <li><a href="/communication/index.html" class="hover:text-teal-700">Speaking Lab</a></li>
              <li><a href="/translate/index.html" class="hover:text-teal-700">Translator</a></li>
            </ul>
          </div>
          <div class="space-y-2">
            <h4 class="font-semibold text-gray-900 uppercase tracking-wider text-[11px]">Legal &amp; Onboarding</h4>
            <ul class="space-y-1.5">
              <li><a href="/privacy/index.html" class="hover:text-teal-700">Privacy Policy</a></li>
              <li><a href="/terms/index.html" class="hover:text-teal-700">Terms of Service</a></li>
              <li><a href="/login/index.html#register-institution" class="hover:text-teal-700">Register Institution</a></li>
            </ul>
          </div>
          <div class="space-y-2">
            <h4 class="font-semibold text-gray-900 uppercase tracking-wider text-[11px]">Contact</h4>
            <address class="not-italic leading-relaxed text-gray-500">
              CodeHire Assessment Systems<br/>
              4th Floor, Hive Tech Park, Madhapur<br/>
              Hyderabad, Telangana 500081, India<br/>
              <a href="mailto:support@placementarena.in" class="text-teal-700 font-medium hover:underline">support@placementarena.in</a>
            </address>
          </div>
        </div>
        <div class="border-t border-gray-100 py-4 px-4 sm:px-6 text-center text-[11px] text-gray-400">
          &copy; ${new Date().getFullYear()} CodeHire. All rights reserved.
        </div>
      </footer>
    `;
  }

  document.addEventListener('DOMContentLoaded', () => {
    renderFooter();
    renderCookieBanner();
  });
})();
