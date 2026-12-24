/*
 * OrbitLab UI adapter — the ONLY place the UI talks to the backend.
 *
 * STEP 4 — one setting: the API address lives in DEFAULT_API_BASE below.
 * Change that single constant to repoint the whole UI. Without editing code
 * it can be overridden (first set wins) by:
 *   - window.ORBITLAB_API_BASE            (browser, set before this script)
 *   - ORBITLAB_API_BASE env var           (Node / bundled builds)
 *   - VITE_API_BASE env var               (Vite builds)
 *
 * MOCK switch: ORBITLAB_USE_MOCK below (default false). Without editing code
 * it can be overridden by window.ORBITLAB_USE_MOCK, the "?mock=1" URL query
 * parameter, or the ORBITLAB_USE_MOCK / VITE_USE_MOCK env vars ("true").
 * Mock mode behaves exactly as before: createExperiment returns
 * {id: "mock-id"}, getExperiment returns {status:"success",result:{mock:true}},
 * and subscribeExperiment fires one {type:"stage_completed",stage:"mock"} event.
 *
 * Plain script, no modules: load with a normal <script src="...ui_adapter.js">
 * tag (file:// safe) or with require() from Node. Everything is exposed as
 * globalThis.OrbitLabAdapter.
 */
(function () {
  'use strict';

  // ===== THE ONE SETTING: where the backend lives =====
  // Empty means same origin (relative URLs). When this script runs from a
  // page served over http(s) with no explicit override, the page's own
  // origin is used, so no localhost port is ever hard-coded. The
  // localhost fallback below only applies to file:// and Node contexts.
  var DEFAULT_API_BASE = '';
  var LOCALHOST_FALLBACK = 'http://localhost:8000';

  // MOCK switch (kept working; mock output unchanged).
  var ORBITLAB_USE_MOCK = false;

  var STAGES = ['extract', 'interpret', 'verify', 'validate', 'compile', 'simulate', 'parse', 'explain'];

  function readEnv(name) {
    try {
      if (typeof process !== 'undefined' && process && process.env && process.env[name]) {
        return process.env[name];
      }
    } catch (e) {}
    return undefined;
  }

  function detectApiBase() {
    try {
      if (typeof window !== 'undefined' && window && window.ORBITLAB_API_BASE) {
        return window.ORBITLAB_API_BASE;
      }
    } catch (e) {}
    var fromEnv = readEnv('ORBITLAB_API_BASE') || readEnv('VITE_API_BASE');
    if (fromEnv) return fromEnv;
    if (DEFAULT_API_BASE) return DEFAULT_API_BASE;
    // Same origin when served over http(s); localhost fallback otherwise.
    try {
      if (typeof window !== 'undefined' && window && window.location &&
          /^https?:$/.test(window.location.protocol) && window.location.origin) {
        return window.location.origin;
      }
    } catch (e) {}
    return LOCALHOST_FALLBACK;
  }

  function detectMockMode() {
    try {
      if (typeof window !== 'undefined' && window) {
        if (typeof window.ORBITLAB_USE_MOCK !== 'undefined') {
          return window.ORBITLAB_USE_MOCK === true || window.ORBITLAB_USE_MOCK === 'true';
        }
        if (window.location && window.location.search) {
          var m = /[?&]mock=([^&]*)/.exec(window.location.search);
          if (m) return m[1] === '1' || m[1] === 'true';
        }
      }
    } catch (e) {}
    var flag = readEnv('ORBITLAB_USE_MOCK') || readEnv('VITE_USE_MOCK');
    if (typeof flag !== 'undefined') return flag === 'true' || flag === '1';
    return ORBITLAB_USE_MOCK;
  }

  var apiBaseOverride = null;
  var mockOverride = null;

  function getApiBase() {
    if (apiBaseOverride) return apiBaseOverride;
    return detectApiBase();
  }

  function isMockMode() {
    if (mockOverride !== null) return mockOverride;
    return detectMockMode();
  }

  function configure(opts) {
    opts = opts || {};
    if (opts.apiBase) apiBaseOverride = opts.apiBase;
    if (typeof opts.useMock !== 'undefined') mockOverride = !!opts.useMock;
  }

  function wsUrl(path) {
    return getApiBase().replace(/^http/, 'ws') + path;
  }

  function cannotReach() {
    return new Error('cannot reach the server at ' + getApiBase() + ' — is the backend running?');
  }

  function fetchImpl() {
    if (typeof fetch !== 'undefined') return fetch;
    try {
      if (typeof require !== 'undefined') return require('node-fetch');
    } catch (e) {}
    throw cannotReach();
  }

  function WebSocketImpl() {
    if (typeof WebSocket !== 'undefined') return WebSocket;
    try {
      if (typeof require !== 'undefined') return require('ws');
    } catch (e) {}
    return null;
  }

  async function checkHealth() {
    if (isMockMode()) return true;
    try {
      var res = await fetchImpl()(getApiBase() + '/api/health');
      return res.ok;
    } catch (e) {
      return false;
    }
  }

  async function exampleHeaders(original, retry) {
    const headers = { 'Content-Type': 'application/json' };
    if (typeof window !== 'undefined' && window.orbitDiagnosticsEnabled &&
        getApiBase() === window.location.origin) {
      try {
        const ticket = await window.pywebview.api.diagnostic_ticket(original);
        if (ticket) headers['X-OrbitLab-Example'] = ticket;
        if (ticket && retry) headers['X-OrbitLab-Retry'] = '1';
      } catch (_) { /* A diagnostics problem must never prevent a run. */ }
    }
    return headers;
  }

  async function createExperiment(text, original) {
    if (isMockMode()) {
      return { id: 'mock-id' };
    }
    var res;
    const headers = await exampleHeaders(original || text);
    if (typeof window !== 'undefined' && window.OrbitAccount?.hosted) {
      if (getApiBase() !== window.location.origin) throw new Error('Hosted requests require the desktop app.');
      const ticket = await window.pywebview.api.account_ticket(text);
      if (!ticket) throw new Error('Sign in again or switch to local mode.');
      headers['X-OrbitLab-Hosted'] = ticket;
    }
    try {
      res = await fetchImpl()(getApiBase() + '/api/experiments', {
        method: 'POST',
        headers: headers,
        body: JSON.stringify({ text: text })
      });
    } catch (e) {
      throw cannotReach();
    }
    if (res.status === 401) throw new Error('Sign in again or switch to local mode.');
    if (!res.ok) throw new Error('create failed ' + res.status);
    return await res.json();
  }

  async function getExperiment(id) {
    if (isMockMode()) return { status: 'success', result: { mock: true } };
    var res;
    try {
      res = await fetchImpl()(getApiBase() + '/api/experiments/' + encodeURIComponent(id));
    } catch (e) {
      throw cannotReach();
    }
    if (!res.ok) throw new Error('get failed ' + res.status);
    return await res.json();
  }

  function subscribeExperiment(id, onEvent, onError) {
    if (isMockMode()) {
      var t = setTimeout(function () {
        try {
          onEvent({ type: 'stage_completed', stage: 'mock' });
        } catch (e) {}
      }, 100);
      return { close: function () { clearTimeout(t); } };
    }
    var WS = WebSocketImpl();
    if (!WS) throw cannotReach();
    var ws;
    try {
      ws = new WS(wsUrl('/ws/experiments/' + encodeURIComponent(id)));
    } catch (e) {
      throw cannotReach();
    }
    ws.onmessage = function (ev) {
      var data = ev && ev.data !== undefined ? ev.data : ev;
      try {
        onEvent(typeof data === 'string' ? JSON.parse(data) : data);
      } catch (e) {}
    };
    ws.onerror = function () {
      if (onError) {
        try { onError(cannotReach()); } catch (e) {}
      }
    };
    return {
      close: function () { try { ws.close(); } catch (e) {} },
      _ws: ws
    };
  }

  // Convenience: create + stream events until the final result/error arrives.
  // Resolves {events, result} or {events, error}. Rejects only when the
  // server cannot be reached at all.
  function runExperiment(text, onEvent, original) {
    return createExperiment(text, original).then(function (created) {
      return new Promise(function (resolve, reject) {
        var events = [];
        var sub;
        var settled = false;
        function done(outcome) {
          if (settled) return;
          settled = true;
          try { sub.close(); } catch (e) {}
          resolve(outcome);
        }
        var pollTimer = null;
        function stopPolling() {
          try { if (pollTimer) clearInterval(pollTimer); } catch (e) {}
          pollTimer = null;
        }
        var origDone = done;
        done = function (outcome) {
          stopPolling();
          origDone(outcome);
        };
        function pollOnce(onMissing) {
          getExperiment(created.id).then(function (job) {
            if (job && job.status === 'success' && job.result) {
              done({ events: events, result: job.result, id: created.id });
            } else if (job && job.status === 'failed' && job.error) {
              done({ events: events, error: job.error, id: created.id });
            } else if (onMissing) {
              onMissing();
            }
          }).catch(function () {});
        }
        try {
          sub = subscribeExperiment(created.id, function (ev) {
            events.push(ev);
            try { if (onEvent) onEvent(ev); } catch (e) {}
            if (ev && ev.type === 'final') {
              if (ev.error) done({ events: events, error: ev.error, id: created.id });
              else done({ events: events, result: ev.result, id: created.id });
            }
          }, function () {
            // WS failed: poll immediately, then keep polling below.
            pollOnce();
          });
        } catch (e) {
          reject(e);
          return;
        }
        // If the socket drops or closes early without a final, poll the job
        // record every 2 seconds until it finishes. Safety net: give up and
        // report unreachable after 10 minutes.
        var polls = 0;
        pollTimer = setInterval(function () {
          if (settled) return;
          polls += 1;
          if (polls > 300) {
            try { sub.close(); } catch (e) {}
            stopPolling();
            reject(cannotReach());
            return;
          }
          pollOnce();
        }, 2000);
      });
    });
  }

  // Sweeps: create a sweep job, then poll GET /api/sweeps/{id} until it
  // finishes. Resolves {sweep}. Rejects only when the server is unreachable.
  async function createSweep(payload, original) {
    return fetchImpl()(getApiBase() + '/api/sweeps', {
      method: 'POST',
      headers: await exampleHeaders(original || payload.text),
      body: JSON.stringify(payload || {})
    }).then(function (res) {
      if (!res.ok) {
        return res.text().then(function (t) {
          throw new Error('sweep rejected: ' + res.status + ' ' + t);
        });
      }
      return res.json();
    });
  }
  function getSweep(id) {
    return fetchImpl()(getApiBase() + '/api/sweeps/' + encodeURIComponent(id)).then(function (res) {
      if (!res.ok) throw new Error('sweep lookup failed: ' + res.status);
      return res.json();
    });
  }
  function runSweep(payload) {
    return createSweep(payload).then(function (created) {
      return new Promise(function (resolve, reject) {
        var polls = 0;
        var timer = setInterval(function () {
          polls += 1;
          if (polls > 900) {
            clearInterval(timer);
            reject(cannotReach());
            return;
          }
          getSweep(created.id).then(function (sw) {
            if (sw && (sw.status === 'success' || sw.status === 'failed')) {
              clearInterval(timer);
              resolve({ sweep: sw, id: created.id });
            }
          }).catch(function () {});
        }, 2000);
      });
    });
  }
  async function runFollowup(payload, original, retry) {
    return fetchImpl()(getApiBase() + '/api/followups', {
      method: 'POST',
      headers: await exampleHeaders(original || payload.text, retry),
      body: JSON.stringify(payload || {})
    }).then(function (res) {
      if (!res.ok) {
        return res.text().then(function (t) {
          throw new Error('follow-up rejected: ' + res.status + ' ' + t);
        });
      }
      return res.json();
    }).then(function (created) {
      return new Promise(function (resolve, reject) {
        var polls = 0;
        var timer = setInterval(function () {
          polls += 1;
          if (polls > 900) {
            clearInterval(timer);
            reject(cannotReach());
            return;
          }
          fetchImpl()(getApiBase() + '/api/followups/' + encodeURIComponent(created.id)).then(function (r) {
            if (!r.ok) throw new Error('follow-up lookup failed: ' + r.status);
            return r.json();
          }).then(function (fr) {
            if (fr && (fr.status === 'success' || fr.status === 'failed')) {
              clearInterval(timer);
              resolve({ followup: fr, id: created.id });
            }
          }).catch(function () {});
        }, 2000);
      });
    });
  }

  var api = {
    STAGES: STAGES,
    getApiBase: getApiBase,
    isMockMode: isMockMode,
    configure: configure,
    checkHealth: checkHealth,
    createExperiment: createExperiment,
    getExperiment: getExperiment,
    subscribeExperiment: subscribeExperiment,
    runExperiment: runExperiment,
    createSweep: createSweep,
    getSweep: getSweep,
    runSweep: runSweep,
    runFollowup: runFollowup
  };

  try {
    if (typeof globalThis !== 'undefined') globalThis.OrbitLabAdapter = api;
  } catch (e) {}
  try {
    if (typeof window !== 'undefined') window.OrbitLabAdapter = api;
  } catch (e) {}
  try {
    if (typeof module !== 'undefined' && module.exports) module.exports = api;
  } catch (e) {}
})();
