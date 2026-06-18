/**
 * browser-bridge popup script.
 * 
 * Provides a quick UI for testing the bridge without an agent connected.
 */

async function send(action, extra = {}) {
  return new Promise((resolve) => {
    chrome.runtime.sendMessage({ action, ...extra }, (resp) => {
      resolve(resp || { ok: false, error: 'no response' });
    });
  });
}

async function getActiveTab() {
  const res = await send('getActiveTab');
  return res.tab;
}

function showResult(data) {
  const el = document.getElementById('result');
  el.textContent = typeof data === 'string' ? data : JSON.stringify(data, null, 2);
}

async function refreshTabs() {
  const res = await send('getAllTabs');
  const list = document.getElementById('tabs-list');
  if (!res.tabs || !res.tabs.length) {
    list.innerHTML = '<div class="tab-item">No tabs</div>';
    return;
  }
  list.innerHTML = res.tabs.map(t => `
    <div class="tab-item ${t.active ? 'active' : ''}" data-id="${t.id}">
      <div class="tab-title">${t.title || '(untitled)'}</div>
      <div class="tab-url">${t.url || ''}</div>
    </div>
  `).join('');
}

async function updateStatus() {
  const tab = await getActiveTab();
  const el = document.getElementById('status');
  if (tab) {
    el.textContent = `Connected — ${tab.title?.substring(0, 40) || 'active tab'}`;
    el.className = 'sub';
  } else {
    el.textContent = 'No active tab';
    el.className = 'sub error';
  }
}

// --- Event Handlers ---

document.getElementById('btn-snapshot').addEventListener('click', async () => {
  const tab = await getActiveTab();
  if (!tab) return showResult('No active tab');
  const res = await send('snapshot', { tabId: tab.id, maxDepth: 5 });
  showResult(res);
});

document.getElementById('btn-forms').addEventListener('click', async () => {
  const tab = await getActiveTab();
  if (!tab) return showResult('No active tab');
  const res = await send('forms', { tabId: tab.id });
  showResult(res);
});

document.getElementById('btn-text').addEventListener('click', async () => {
  const tab = await getActiveTab();
  if (!tab) return showResult('No active tab');
  const res = await send('getText', { tabId: tab.id });
  showResult(res.text || res);
});

document.getElementById('btn-screenshot').addEventListener('click', async () => {
  showResult('Screenshot via MCP server: use browser-bridge shot');
});

document.getElementById('btn-eval').addEventListener('click', async () => {
  const code = document.getElementById('eval-code').value.trim();
  if (!code) return;
  const tab = await getActiveTab();
  if (!tab) return showResult('No active tab');
  chrome.tabs.sendMessage(tab.id, { action: 'eval', code }, (res) => {
    if (chrome.runtime.lastError) showResult(chrome.runtime.lastError.message);
    else showResult(res);
  });
});

document.getElementById('btn-new-tab').addEventListener('click', async () => {
  await send('createTab', { url: 'about:blank' });
  refreshTabs();
});

document.getElementById('btn-close-tab').addEventListener('click', async () => {
  const tab = await getActiveTab();
  if (!tab) return;
  await send('closeTab', { tabId: tab.id });
  refreshTabs();
});

document.getElementById('tabs-list').addEventListener('click', async (e) => {
  const item = e.target.closest('.tab-item');
  if (!item) return;
  const tabId = parseInt(item.dataset.id);
  await send('activateTab', { tabId });
  refreshTabs();
});

// --- Init ---

(async () => {
  await updateStatus();
  await refreshTabs();
})();
