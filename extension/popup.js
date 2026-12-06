async function refresh() {
  const state = await chrome.runtime.sendMessage({ type: 'getState' });
  document.getElementById('version').textContent = `v${state.version}`;
  document.getElementById('status').textContent = state.paused
    ? 'paused'
    : (!state.paired ? 'unpaired' : `${state.lastStatus}${state.trackingEnabled ? '' : ' (disabled by org)'}`);

  const pairSection = document.getElementById('pairSection');
  const controlsSection = document.getElementById('controlsSection');
  const siteSection = document.getElementById('siteSection');

  if (!state.paired) {
    pairSection.classList.remove('hidden');
    controlsSection.classList.add('hidden');
    document.getElementById('bridgePort').value = state.bridgePort || 18765;
  } else {
    pairSection.classList.add('hidden');
    controlsSection.classList.remove('hidden');
    document.getElementById('pauseBtn').textContent = state.paused ? 'Resume' : 'Pause';

    if (state.currentDomain) {
      siteSection.classList.remove('hidden');
      document.getElementById('currentDomain').textContent = state.currentDomain;
      document.getElementById('classification').textContent = state.classification || 'other';
    } else {
      siteSection.classList.add('hidden');
    }
  }
}

document.getElementById('pairBtn').addEventListener('click', async () => {
  const pairingSecret = document.getElementById('pairingCode').value;
  const bridgePort = document.getElementById('bridgePort').value;
  await chrome.runtime.sendMessage({ type: 'pair', pairingSecret, bridgePort });
  await document.getElementById('testConnBtn').addEventListener('click', async () => {
  const res = await chrome.runtime.sendMessage({ type: 'testConnection' });
  document.getElementById('testResult').textContent = res?.message || 'Unknown';
  document.getElementById('testCode').textContent = res?.code && res.code !== 'ok' ? `Code: ${res.code}` : '';
  await refresh();
});

refresh();
});

document.getElementById('pauseBtn').addEventListener('click', async () => {
  await chrome.runtime.sendMessage({ type: 'togglePause' });
  await document.getElementById('testConnBtn').addEventListener('click', async () => {
  const res = await chrome.runtime.sendMessage({ type: 'testConnection' });
  document.getElementById('testResult').textContent = res?.message || 'Unknown';
  document.getElementById('testCode').textContent = res?.code && res.code !== 'ok' ? `Code: ${res.code}` : '';
  await refresh();
});

refresh();
});

for (const [id, mark] of [['markWorkBtn', 'work'], ['markPrivateBtn', 'private'], ['markResetBtn', 'reset']]) {
  document.getElementById(id).addEventListener('click', async () => {
    const domain = document.getElementById('currentDomain').textContent;
    if (domain) {
      await chrome.runtime.sendMessage({ type: 'markSite', domain, mark });
      await document.getElementById('testConnBtn').addEventListener('click', async () => {
  const res = await chrome.runtime.sendMessage({ type: 'testConnection' });
  document.getElementById('testResult').textContent = res?.message || 'Unknown';
  document.getElementById('testCode').textContent = res?.code && res.code !== 'ok' ? `Code: ${res.code}` : '';
  await refresh();
});

refresh();
    }
  });
}

document.getElementById('testConnBtn').addEventListener('click', async () => {
  const res = await chrome.runtime.sendMessage({ type: 'testConnection' });
  document.getElementById('testResult').textContent = res?.message || 'Unknown';
  document.getElementById('testCode').textContent = res?.code && res.code !== 'ok' ? `Code: ${res.code}` : '';
  await refresh();
});

refresh();
