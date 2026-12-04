CHAT_UI_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>AI Paper Intelligence — Grounded Research Chat</title>
  <style>
    :root {
      --bg: #0b0f19;
      --panel: #131a2a;
      --border: #232f46;
      --accent: #6366f1;
      --accent-hover: #4f46e5;
      --text: #f1f5f9;
      --muted: #94a3b8;
      --green: #10b981;
      --amber: #f59e0b;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, 'Inter', sans-serif; }
    body { background: var(--bg); color: var(--text); display: flex; flex-direction: column; height: 100vh; }
    header {
      padding: 14px 24px; background: var(--panel); border-bottom: 1px solid var(--border);
      display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;
    }
    .brand { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 1.05rem; }
    .badge {
      font-size: 0.75rem; padding: 4px 10px; border-radius: 999px;
      background: rgba(16,185,129,0.15); color: var(--green); border: 1px solid rgba(16,185,129,0.35);
    }
    .controls { display: flex; gap: 8px; align-items: center; }
    select, .chip {
      background: #1b2438; color: var(--text); border: 1px solid var(--border);
      padding: 6px 12px; border-radius: 8px; font-size: 0.82rem; cursor: pointer;
    }
    .chip:hover { border-color: var(--accent); background: rgba(99,102,241,0.15); }
    main { flex: 1; overflow-y: auto; padding: 24px; max-width: 920px; width: 100%; margin: 0 auto; display: flex; flex-direction: column; gap: 18px; }
    .starters { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 6px; }
    .msg { padding: 16px 18px; border-radius: 14px; line-height: 1.6; font-size: 0.94rem; max-width: 92%; }
    .msg.user { background: var(--accent); color: white; align-self: flex-end; border-bottom-right-radius: 4px; }
    .msg.bot { background: var(--panel); border: 1px solid var(--border); align-self: flex-start; border-bottom-left-radius: 4px; width: 100%; }
    .msg.refusal { border-color: rgba(245,158,11,0.5); }
    .msg a { color: #818cf8; text-decoration: none; font-weight: 500; }
    .msg a:hover { text-decoration: underline; }
    .msg ul { margin: 8px 0 8px 20px; }
    .msg li { margin-bottom: 6px; }
    .citations { margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--border); display: grid; gap: 8px; }
    .cite-label { font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); font-weight: 600; }
    .cite-card {
      display: flex; justify-content: space-between; align-items: center; gap: 12px;
      padding: 8px 12px; border-radius: 8px; background: #0f1523; border: 1px solid var(--border); font-size: 0.82rem;
    }
    .cite-meta { color: var(--muted); font-size: 0.75rem; white-space: nowrap; }
    footer { padding: 16px 24px; background: var(--panel); border-top: 1px solid var(--border); }
    .input-wrap { max-width: 920px; margin: 0 auto; display: flex; gap: 10px; }
    input[type="text"] {
      flex: 1; padding: 12px 16px; border-radius: 10px; border: 1px solid var(--border);
      background: #0b0f19; color: var(--text); font-size: 0.95rem; outline: none;
    }
    input[type="text"]:focus { border-color: var(--accent); }
    button.send {
      background: var(--accent); color: white; border: none; padding: 0 22px;
      border-radius: 10px; font-weight: 600; cursor: pointer; font-size: 0.92rem;
    }
    button.send:hover { background: var(--accent-hover); }
    button.send:disabled { opacity: 0.5; cursor: not-allowed; }
  </style>
</head>
<body>
  <header>
    <div class="brand">
      <span>🧠 Self-Updating AI Paper Intelligence</span>
      <span id="stats-badge" class="badge">Connecting...</span>
    </div>
    <div class="controls">
      <label style="font-size:0.8rem;color:var(--muted);">Category:</label>
      <select id="cat-filter">
        <option value="">All AI/ML Categories</option>
        <option value="cs.AI">cs.AI (Artificial Intelligence)</option>
        <option value="cs.LG">cs.LG (Machine Learning)</option>
        <option value="cs.CV">cs.CV (Computer Vision)</option>
        <option value="cs.CL">cs.CL (Computation & Language)</option>
      </select>
      <a href="/docs" target="_blank" class="chip" style="text-decoration:none;">Swagger API ↗</a>
    </div>
  </header>

  <main id="chat-box">
    <div class="msg bot">
      <strong>Welcome!</strong> I answer questions strictly grounded in daily arXiv papers ingested via <strong>Apache Airflow → PostgreSQL → Weaviate Hybrid Search</strong>.<br/>
      Click a quick prompt below or ask anything about the indexed research:
      <div class="starters" style="margin-top:12px;">
        <button class="chip" onclick="askPreset('Give me a summary of any 3 recent papers')">📄 Summarize 3 newest papers</button>
        <button class="chip" onclick="askPreset('What techniques are recent papers proposing to improve reasoning or efficiency in large models?')">⚡ LLM Reasoning & Efficiency</button>
        <button class="chip" onclick="askPreset('Summarize the latest Computer Vision and multimodal papers')">👁️ Computer Vision Digest</button>
        <button class="chip" onclick="askPreset('How do I bake a sourdough pizza crust at home?')">🛡️ Test Anti-Hallucination Guardrail</button>
      </div>
    </div>
  </main>

  <footer>
    <form class="input-wrap" onsubmit="sendMessage(event)">
      <input id="user-input" type="text" placeholder="Ask for a paper digest, compare methods, or search a topic..." autocomplete="off" />
      <button id="send-btn" class="send" type="submit">Ask</button>
    </form>
  </footer>

  <script>
    const chatBox = document.getElementById('chat-box');
    const inputEl = document.getElementById('user-input');
    const sendBtn = document.getElementById('send-btn');
    const catSelect = document.getElementById('cat-filter');
    const badgeEl = document.getElementById('stats-badge');
    const chatHistory = [];

    async function loadStats() {
      try {
        const res = await fetch('/stats');
        const data = await res.json();
        const total = data.summary?.total_papers ?? 0;
        const embedded = data.summary?.embedded_papers ?? 0;
        badgeEl.textContent = `${embedded}/${total} Papers Indexed • Hybrid RAG Live`;
      } catch {
        badgeEl.textContent = 'API Online';
      }
    }
    loadStats();

    function formatMarkdown(md) {
      let html = md
        .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
        .replace(/\\[\\[(.*?)\\]\\((https?:\\/\\/[^\\s)]+)\\)\\]/g, '<a href="$2" target="_blank">[$1]</a>')
        .replace(/\\[(.*?)\\]\\((https?:\\/\\/[^\\s)]+)\\)/g, '<a href="$2" target="_blank">$1 ↗</a>')
        .replace(/\\*\\*(.*?)\\*\\*/g, '<strong>$1</strong>');

      const lines = html.split('\\n');
      let out = '', inList = false;
      for (const line of lines) {
        const trimmed = line.trim();
        if (trimmed.startsWith('* ') || trimmed.startsWith('- ')) {
          if (!inList) { out += '<ul>'; inList = true; }
          out += `<li>${trimmed.slice(2)}</li>`;
        } else {
          if (inList) { out += '</ul>'; inList = false; }
          if (trimmed) out += `<p style="margin-bottom:8px;">${trimmed}</p>`;
        }
      }
      if (inList) out += '</ul>';
      return out;
    }

    function appendMessage(role, text, citations = [], grounded = true) {
      const div = document.createElement('div');
      div.className = `msg ${role}` + (role === 'bot' && !grounded ? ' refusal' : '');
      if (role === 'user') {
        div.textContent = text;
      } else {
        let inner = formatMarkdown(text);
        if (citations && citations.length > 0) {
          inner += `<div class="citations"><div class="cite-label">Grounded Sources (${citations.length} arXiv Papers)</div>`;
          for (const c of citations) {
            inner += `<div class="cite-card">
              <a href="${c.arxiv_url}" target="_blank">[${c.arxiv_id}] ${c.title}</a>
              <span class="cite-meta">${c.primary_category} • score ${c.score}</span>
            </div>`;
          }
          inner += `</div>`;
        }
        div.innerHTML = inner;
      }
      chatBox.appendChild(div);
      chatBox.scrollTop = chatBox.scrollHeight;
      return div;
    }

    function askPreset(q) {
      inputEl.value = q;
      sendMessage(new Event('submit'));
    }

    async function sendMessage(e) {
      e.preventDefault();
      const question = inputEl.value.trim();
      if (!question) return;

      inputEl.value = '';
      sendBtn.disabled = true;
      appendMessage('user', question);
      const loadingDiv = appendMessage('bot', 'Searching Weaviate & synthesizing grounded citations...');

      try {
        const payload = {
          question,
          top_k: 5,
          category: catSelect.value || null,
          history: chatHistory.slice(-4)
        };
        const res = await fetch('/digest', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        });
        const data = await res.json();
        loadingDiv.remove();

        if (!res.ok) {
          appendMessage('bot', `Error: ${data.detail || 'Request failed'}`, [], false);
        } else {
          appendMessage('bot', data.answer, data.citations, data.grounded);
          chatHistory.push({ role: 'user', content: question });
          chatHistory.push({ role: 'assistant', content: data.answer });
        }
      } catch (err) {
        loadingDiv.remove();
        appendMessage('bot', `Network error: ${err}`, [], false);
      } finally {
        sendBtn.disabled = false;
        inputEl.focus();
      }
    }
  </script>
</body>
</html>
"""
