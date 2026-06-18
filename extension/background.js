/**
 * browser-bridge background service worker.
 * 
 * Bridges between the content script (in-page) and the local MCP server.
 * Also handles tab-level operations and popup communication.
 */

// Default MCP server endpoint
const DEFAULT_MCP_URL = 'http://127.0.0.1:3210';

// --- Tab Management ---

async function getAllTabs() {
  return new Promise((resolve) => {
    chrome.tabs.query({}, (tabs) => {
      resolve(tabs.map(t => ({
        id: t.id,
        title: t.title,
        url: t.url,
        active: t.active,
        windowId: t.windowId,
      })));
    });
  });
}

async function getActiveTab() {
  return new Promise((resolve) => {
    chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
      resolve(tabs[0] || null);
    });
  });
}

async function createTab(url = 'about:blank') {
  return new Promise((resolve) => {
    chrome.tabs.create({ url }, (tab) => resolve(tab));
  });
}

async function closeTab(tabId) {
  return new Promise((resolve) => {
    chrome.tabs.remove(tabId, () => resolve(true));
  });
}

async function activateTab(tabId) {
  return new Promise((resolve) => {
    chrome.tabs.update(tabId, { active: true }, (tab) => resolve(tab));
  });
}

// --- Content Script Communication ---

async function sendToTab(tabId, message) {
  return new Promise((resolve, reject) => {
    chrome.tabs.sendMessage(tabId, message, (response) => {
      if (chrome.runtime.lastError) {
        reject(new Error(chrome.runtime.lastError.message));
      } else {
        resolve(response);
      }
    });
  });
}

async function snapshotTab(tabId, maxDepth = 10) {
  return sendToTab(tabId, { action: 'snapshot', maxDepth });
}

async function getForms(tabId) {
  return sendToTab(tabId, { action: 'forms' });
}

async function clickInTab(tabId, selector) {
  return sendToTab(tabId, { action: 'click', selector });
}

async function fillInTab(tabId, selector, value) {
  return sendToTab(tabId, { action: 'fill', selector, value });
}

async function highlightInTab(tabId, selector) {
  return sendToTab(tabId, { action: 'highlight', selector });
}

async function getText(tabId) {
  return sendToTab(tabId, { action: 'getText' });
}

// --- Message Handler ---

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  (async () => {
    try {
      switch (msg.action) {
        case 'getAllTabs':
          sendResponse({ ok: true, tabs: await getAllTabs() });
          break;
        case 'getActiveTab':
          sendResponse({ ok: true, tab: await getActiveTab() });
          break;
        case 'createTab':
          sendResponse({ ok: true, tab: await createTab(msg.url) });
          break;
        case 'closeTab':
          sendResponse({ ok: true, result: await closeTab(msg.tabId) });
          break;
        case 'activateTab':
          sendResponse({ ok: true, tab: await activateTab(msg.tabId) });
          break;
        case 'snapshot':
          sendResponse(await snapshotTab(msg.tabId, msg.maxDepth));
          break;
        case 'forms':
          sendResponse(await getForms(msg.tabId));
          break;
        case 'click':
          sendResponse(await clickInTab(msg.tabId, msg.selector));
          break;
        case 'fill':
          sendResponse(await fillInTab(msg.tabId, msg.selector, msg.value));
          break;
        case 'highlight':
          sendResponse(await highlightInTab(msg.tabId, msg.selector));
          break;
        case 'getText':
          sendResponse(await getText(msg.tabId));
          break;
        default:
          sendResponse({ ok: false, error: `unknown: ${msg.action}` });
      }
    } catch (e) {
      sendResponse({ ok: false, error: e.message });
    }
  })();
  return true;
});

// --- Extension Icon Click ---

chrome.action.onClicked.addListener(async (tab) => {
  // Quick snapshot on icon click
  try {
    const result = await snapshotTab(tab.id, 5);
    console.log('[browser-bridge] Snapshot:', result?.ok ? 'ok' : 'failed');
  } catch (e) {
    console.error('[browser-bridge] Snapshot error:', e.message);
  }
});
