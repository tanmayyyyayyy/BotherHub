const envSelect = document.getElementById('env-select');
const pageSummary = document.getElementById('page-summary');
const actionBtn = document.getElementById('context-action-btn');
const searchForm = document.getElementById('quick-search-form');
const quickQuery = document.getElementById('quick-query');
const resultBox = document.getElementById('result-box');

let currentTabUrl = '';
let detectedMode = 'web';

function showResult(html) {
  resultBox.innerHTML = html;
  resultBox.classList.remove('hidden');
}

async function getOrCreateProfileId(apiBase) {
  const key = `botherhub_ext_pid_${apiBase}`;
  const stored = await chrome.storage.local.get(key);
  if (stored[key]) return stored[key];

  const res = await fetch(`${apiBase}/profiles`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      guest: true,
      label: 'Chrome Extension',
      profile_type: 'individual',
      objective: 'news',
      country: 'in',
      language: 'en',
    }),
  });
  if (!res.ok) throw new Error('Could not initialize extension profile.');
  const profile = await res.json();
  await chrome.storage.local.set({ [key]: profile.id });
  return profile.id;
}

async function detectCurrentTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  currentTabUrl = tab?.url || '';
  if (!currentTabUrl.startsWith('http')) {
    pageSummary.textContent = 'Open any YouTube, Amazon, or web page to analyze it.';
    actionBtn.disabled = true;
    return;
  }

  if (currentTabUrl.includes('youtube.com/watch') || currentTabUrl.includes('youtu.be/')) {
    detectedMode = 'youtube_video';
    pageSummary.textContent = `YouTube Video detected — ready to audit real engagement vs bots.`;
    actionBtn.textContent = 'Run Truth Engagement Audit';
    actionBtn.disabled = false;
  } else if (currentTabUrl.includes('amazon.') && /\/(?:dp|gp\/product)\/[A-Z0-9]{10}/i.test(currentTabUrl)) {
    detectedMode = 'amazon_product';
    pageSummary.textContent = `Amazon Product detected — check live stock & availability.`;
    actionBtn.textContent = 'Check Live Stock & Price';
    actionBtn.disabled = false;
  } else {
    detectedMode = 'web';
    pageSummary.textContent = tab?.title || currentTabUrl;
    actionBtn.textContent = 'Search Related Signals';
    actionBtn.disabled = false;
  }
}

actionBtn.addEventListener('click', async () => {
  const apiBase = envSelect.value;
  actionBtn.disabled = true;
  showResult('Running live BotherHub check…');
  try {
    const profileId = await getOrCreateProfileId(apiBase);
    if (detectedMode === 'youtube_video') {
      const res = await fetch(`${apiBase}/creators/truth-engagement`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ profile_id: profileId, video_url: currentTabUrl }),
      });
      const d = await res.json();
      const score = d.truth_score ?? '—';
      const pillCls = d.truth_score !== null && d.truth_score < 40 ? 'is-bad' : 'is-pill';
      showResult(`
        <span class="ext-pill ${pillCls}">${d.verdict} (${score}/100)</span>
        <div><b>Genuine Discussion:</b> ${d.comment_audit?.genuine_discussion_pct ?? '—'}%</div>
        <div><b>Buyer-Intent Signals:</b> ${d.comment_audit?.buyer_intent_pct ?? '—'}%</div>
        <div><b>Bot / Spam:</b> ${d.comment_audit?.bot_spam_pct ?? '—'}%</div>
        <p style="margin:6px 0 0;color:#475569">${d.honesty_note || ''}</p>
      `);
    } else if (detectedMode === 'amazon_product') {
      const res = await fetch(`${apiBase}/products/stock-check`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ profile_id: profileId, query_or_url: currentTabUrl }),
      });
      const d = await res.json();
      const pillCls =
        d.availability === 'out_of_stock' ? 'is-bad' : d.availability === 'low_stock' ? 'is-warn' : '';
      showResult(`
        <span class="ext-pill ${pillCls}">${d.availability_text || d.availability}</span>
        <div><b>${d.title || d.asin}</b></div>
        <div>ASIN: ${d.asin || '—'} · Price: ${d.price || '—'}</div>
      `);
    } else {
      const q = (pageSummary.textContent || '').slice(0, 80);
      const res = await fetch(`${apiBase}/research`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ profile_id: profileId, query: q, mode: 'web' }),
      });
      const d = await res.json();
      showResult(`<b>${d.synthesis?.answer_headline || 'Results ready'}</b><p style="margin:6px 0 0">${d.sources?.length || 0} live sources found.</p>`);
    }
  } catch (err) {
    showResult(`<span class="ext-pill is-bad">Error</span><div>${err.message}</div>`);
  } finally {
    actionBtn.disabled = false;
  }
});

searchForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  const q = quickQuery.value.trim();
  if (q.length < 2) return;
  const apiBase = envSelect.value;
  showResult('Searching live web…');
  try {
    const profileId = await getOrCreateProfileId(apiBase);
    const res = await fetch(`${apiBase}/research`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ profile_id: profileId, query: q, mode: 'web' }),
    });
    const d = await res.json();
    const top = (d.sources || []).slice(0, 3).map((s) => `<li><a href="${s.url}" target="_blank">${s.title}</a></li>`).join('');
    showResult(`<b>${d.synthesis?.answer_headline || 'Summary'}</b><ul style="padding-left:16px;margin:6px 0 0">${top}</ul>`);
  } catch (err) {
    showResult(`<span class="ext-pill is-bad">Error</span><div>${err.message}</div>`);
  }
});

void detectCurrentTab();

