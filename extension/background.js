import { extractHostname } from './lib/domain.js';
import { classifyDomain } from './lib/policy.js';
import { createAccumulator, recordTick, drainAccumulator } from './lib/aggregate.js';

const DEFAULT_BRIDGE_PORT = 18765;
const FLUSH_ALARM = 'oc_flush_60s';
const SAMPLE_ALARM = 'oc_sample_15s';
const IDLE_THRESHOLD_SECONDS = 60;

async function getConfig() {
  const data = await chrome.storage.local.get(['bridgePort', 'pairingSecret', 'paused', 'policy', 'lastStatus']);
  return {
    bridgePort: data.bridgePort || DEFAULT_BRIDGE_PORT,
    pairingSecret: data.pairingSecret || '',
    paused: Boolean(data.paused),
    policy: data.policy || { work_domains: [], private_domains: [], denied_domains: [], browser_tracking_enabled: false },
    lastStatus: data.lastStatus || 'unpaired',
  };
}

async function getAcc() {
  const data = await chrome.storage.session.get(['acc']);
  return data.acc || createAccumulator(Date.now());
}

async function setAcc(acc) {
  await chrome.storage.session.set({ acc });
}

async function sampleCurrentState() {
  const cfg = await getConfig();
  let acc = await getAcc();
  const nowMs = Date.now();

  if (cfg.paused || !cfg.pairingSecret || !cfg.policy.browser_tracking_enabled) {
    acc = recordTick(acc, { nowMs, isIdle: true, isFocused: false, domain: null, classification: 'private', openTabs: 0 });
    await setAcc(acc);
    return;
  }

  const idleState = await chrome.idle.queryState(IDLE_THRESHOLD_SECONDS);
  const isIdle = idleState !== 'active';

  const allTabs = await chrome.tabs.query({});
  const nonIncognitoTabs = allTabs.filter((t) => !t.incognito);
  const openTabs = nonIncognitoTabs.length;

  let isFocused = false;
  let domain = null;
  try {
    const win = await chrome.windows.getLastFocused({ populate: true });
    if (win && win.focused && !win.incognito && Array.isArray(win.tabs)) {
      isFocused = true;
      const activeTab = win.tabs.find((t) => t.active);
      if (activeTab) {
        domain = extractHostname(activeTab.url, activeTab.incognito);
      }
    }
  } catch {
    isFocused = false;
  }

  const classification = domain ? classifyDomain(domain, cfg.policy) : 'private';
  acc = recordTick(acc, { nowMs, isIdle, isFocused, domain, classification, openTabs });
  await setAcc(acc);
}

async function fetchPolicy(cfg) {
  if (!cfg.pairingSecret) return null;
  try {
    const resp = await fetch(`http://127.0.0.1:${cfg.bridgePort}/browser/policy`, {
      method: 'GET',
      headers: { Authorization: `Bearer ${cfg.pairingSecret}` },
    });
    if (!resp.ok) {
      await chrome.storage.local.set({ lastStatus: `error:${resp.status}` });
      return null;
    }
    const policy = await resp.json();
    await chrome.storage.local.set({ policy, lastStatus: 'connected' });
    return policy;
  } catch {
    await chrome.storage.local.set({ lastStatus: 'offline' });
    return null;
  }
}

async function flushToBridge() {
  await sampleCurrentState();
  const cfg = await getConfig();
  if (!cfg.pairingSecret) return;

  await fetchPolicy(cfg);
  const updatedCfg = await getConfig();
  if (updatedCfg.paused || !updatedCfg.policy.browser_tracking_enabled) {
    await setAcc(createAccumulator(Date.now()));
    return;
  }

  const acc = await getAcc();
  const { payload, nextAcc } = drainAccumulator(acc, Date.now());
  await setAcc(nextAcc);

  const hasData = Object.keys(payload.domains).length > 0 || payload.other_seconds > 0 || payload.open_tabs > 0;
  if (!hasData) return;

  try {
    const resp = await fetch(`http://127.0.0.1:${updatedCfg.bridgePort}/browser/events`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${updatedCfg.pairingSecret}`,
      },
      body: JSON.stringify({
        ts: new Date().toISOString(),
        ...payload,
      }),
    });
    await chrome.storage.local.set({ lastStatus: resp.ok ? 'connected' : `error:${resp.status}` });
  } catch {
    await chrome.storage.local.set({ lastStatus: 'offline' });
  }
}

function ensureAlarms() {
  chrome.alarms.create(FLUSH_ALARM, { periodInMinutes: 1 });
  chrome.alarms.create(SAMPLE_ALARM, { periodInMinutes: 0.25 });
}

chrome.runtime.onInstalled.addListener(() => {
  ensureAlarms();
});

chrome.runtime.onStartup.addListener(() => {
  ensureAlarms();
});

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === FLUSH_ALARM) {
    flushToBridge();
  } else if (alarm.name === SAMPLE_ALARM) {
    sampleCurrentState();
  }
});

chrome.tabs.onActivated.addListener(() => sampleCurrentState());
chrome.windows.onFocusChanged.addListener(() => sampleCurrentState());
chrome.idle.onStateChanged.addListener(() => sampleCurrentState());

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  (async () => {
    if (msg.type === 'getState') {
      const cfg = await getConfig();
      const tabs = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
      const active = tabs[0];
      const currentDomain = active ? extractHostname(active.url, active.incognito) : null;
      const classification = currentDomain ? classifyDomain(currentDomain, cfg.policy) : null;
      sendResponse({
        paired: Boolean(cfg.pairingSecret),
        bridgePort: cfg.bridgePort,
        paused: cfg.paused,
        lastStatus: cfg.lastStatus,
        trackingEnabled: Boolean(cfg.policy.browser_tracking_enabled),
        currentDomain,
        classification,
        version: chrome.runtime.getManifest().version,
      });
    } else if (msg.type === 'pair') {
      const port = Number(msg.bridgePort) || DEFAULT_BRIDGE_PORT;
      const secret = String(msg.pairingSecret || '').trim();
      await chrome.storage.local.set({ bridgePort: port, pairingSecret: secret });
      const cfg = await getConfig();
      const policy = await fetchPolicy(cfg);
      sendResponse({ ok: Boolean(policy), lastStatus: (await getConfig()).lastStatus });
    } else if (msg.type === 'togglePause') {
      const cfg = await getConfig();
      await chrome.storage.local.set({ paused: !cfg.paused });
      sendResponse({ paused: !cfg.paused });
    } else if (msg.type === 'markSite') {
      const cfg = await getConfig();
      if (!cfg.pairingSecret || !msg.domain) {
        sendResponse({ ok: false });
        return;
      }
      try {
        const resp = await fetch(`http://127.0.0.1:${cfg.bridgePort}/browser/mark`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${cfg.pairingSecret}`,
          },
          body: JSON.stringify({ domain: msg.domain, mark: msg.mark }),
        });
        if (resp.ok) {
          await fetchPolicy(cfg);
        }
        sendResponse({ ok: resp.ok });
      } catch {
        sendResponse({ ok: false });
      }
    }
  })();
  return true;
});
