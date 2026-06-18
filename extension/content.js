/**
 * browser-bridge content script.
 * 
 * Injected into every page. Provides:
 * - DOM snapshot with semantic structure
 * - Element highlighting for agent targeting
 * - Form field detection
 * - Text extraction
 * 
 * Communicates with the background service worker via chrome.runtime messaging.
 * The background worker bridges to the local MCP server via WebSocket or HTTP.
 */

(() => {
  'use strict';

  // Prevent double-injection
  if (window.__browserBridgeInjected) return;
  window.__browserBridgeInjected = true;

  // --- DOM Snapshot ---

  function buildSnapshot(maxDepth = 10) {
    function walk(node, depth) {
      if (depth > maxDepth) return null;

      const tag = node.tagName ? node.tagName.toLowerCase() : '';
      const role = node.getAttribute ? (node.getAttribute('role') || '') : '';
      const ariaLabel = node.getAttribute ? (node.getAttribute('aria-label') || '') : '';
      const name = node.getAttribute ? (node.getAttribute('name') || '') : '';
      const id = node.id || '';
      const cls = node.className ? (typeof node.className === 'string' ? node.className : '').substring(0, 100) : '';
      const href = node.href || '';
      const type = node.type || '';
      const placeholder = node.placeholder || '';
      const value = node.value || '';
      const text = (node.childNodes && node.childNodes.length === 1 && node.childNodes[0].nodeType === 3)
        ? node.textContent.trim().substring(0, 200) : '';
      const isVisible = node.offsetParent !== null || node.tagName === 'BODY';
      const rect = node.getBoundingClientRect ? {
        x: Math.round(node.getBoundingClientRect().x),
        y: Math.round(node.getBoundingClientRect().y),
        w: Math.round(node.getBoundingClientRect().width),
        h: Math.round(node.getBoundingClientRect().height),
      } : null;

      const result = {
        tag,
        role: role || tag,
        id,
        cls,
        text,
        href,
        type,
        placeholder,
        name,
        ariaLabel,
        value,
        visible: isVisible,
        rect,
      };

      const children = [];
      for (const child of (node.children || [])) {
        const cw = walk(child, depth + 1);
        if (cw) children.push(cw);
      }
      if (children.length) result.children = children;
      return result;
    }
    return walk(document.body, 0);
  }

  // --- Form Detection ---

  function getFormFields() {
    const fields = [];
    const inputs = document.querySelectorAll('input, textarea, select');
    for (const el of inputs) {
      const label = el.labels?.[0]?.textContent?.trim()
        || el.getAttribute('aria-label')
        || el.getAttribute('placeholder')
        || el.getAttribute('name')
        || el.id
        || '';
      fields.push({
        tag: el.tagName.toLowerCase(),
        type: el.type || 'text',
        name: el.name || '',
        id: el.id || '',
        label: label.substring(0, 100),
        value: el.value || '',
        placeholder: el.placeholder || '',
        rect: el.getBoundingClientRect ? {
          x: Math.round(el.getBoundingClientRect().x),
          y: Math.round(el.getBoundingClientRect().y),
          w: Math.round(el.getBoundingClientRect().width),
          h: Math.round(el.getBoundingClientRect().height),
        } : null,
      });
    }
    return fields;
  }

  // --- Element Highlighting ---

  let highlightEl = null;

  function highlightElement(selector) {
    clearHighlight();
    const el = document.querySelector(selector);
    if (!el) return false;
    const rect = el.getBoundingClientRect();
    highlightEl = document.createElement('div');
    highlightEl.style.cssText = `
      position: fixed;
      left: ${rect.x}px;
      top: ${rect.y}px;
      width: ${rect.width}px;
      height: ${rect.height}px;
      border: 3px solid #fbbf24;
      background: rgba(251, 191, 36, 0.15);
      z-index: 2147483647;
      pointer-events: none;
      border-radius: 4px;
      box-sizing: border-box;
    `;
    document.body.appendChild(highlightEl);
    return true;
  }

  function clearHighlight() {
    if (highlightEl) {
      highlightEl.remove();
      highlightEl = null;
    }
  }

  // --- Message Handler ---

  chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
    try {
      switch (msg.action) {
        case 'snapshot':
          sendResponse({ ok: true, tree: buildSnapshot(msg.maxDepth || 10) });
          break;
        case 'forms':
          sendResponse({ ok: true, fields: getFormFields() });
          break;
        case 'highlight':
          sendResponse({ ok: highlightElement(msg.selector) });
          break;
        case 'clearHighlight':
          clearHighlight();
          sendResponse({ ok: true });
          break;
        case 'getText':
          sendResponse({ ok: true, text: document.body.innerText.substring(0, 5000) });
          break;
        case 'getTitle':
          sendResponse({ ok: true, title: document.title, url: location.href });
          break;
        case 'click':
          const clickEl = document.querySelector(msg.selector);
          if (clickEl) { clickEl.click(); sendResponse({ ok: true }); }
          else sendResponse({ ok: false, error: 'element not found' });
          break;
        case 'fill':
          const fillEl = document.querySelector(msg.selector);
          if (fillEl) {
            fillEl.value = msg.value;
            fillEl.dispatchEvent(new Event('input', { bubbles: true }));
            fillEl.dispatchEvent(new Event('change', { bubbles: true }));
            sendResponse({ ok: true });
          } else sendResponse({ ok: false, error: 'element not found' });
          break;
        case 'scroll':
          if (msg.selector) {
            const scrollEl = document.querySelector(msg.selector);
            if (scrollEl) scrollEl.scrollBy(0, msg.amount || 500);
          } else {
            window.scrollBy(0, msg.amount || 500);
          }
          sendResponse({ ok: true });
          break;
        case 'eval':
          try {
            const result = eval(msg.code);
            sendResponse({ ok: true, result: String(result) });
          } catch (e) {
            sendResponse({ ok: false, error: e.message });
          }
          break;
        default:
          sendResponse({ ok: false, error: `unknown action: ${msg.action}` });
      }
    } catch (e) {
      sendResponse({ ok: false, error: e.message });
    }
    return true; // keep channel open for async
  });
})();
