const style = document.createElement('style');
style.textContent = `
  #gkChat { position:fixed; right:16px; bottom:16px; width:320px; max-width:calc(100vw - 32px);
    box-sizing:border-box; padding:12px; background:#0f172a; color:#f1f5f9;
    border:1px solid #22d3ee; border-radius:12px; z-index:1000; font-family:inherit; }
  #gkChat summary { cursor:pointer; font-weight:600; }
  #chatLog { height:240px; overflow-y:auto; white-space:pre-wrap; overflow-wrap:anywhere;
    font-size:14px; margin:8px 0; }
  #gkChat select, #gkChat input { box-sizing:border-box; background:#1e293b; color:#f8fafc;
    border:1px solid #475569; border-radius:8px; padding:8px; font-size:14px; }
  #gkChat select { width:100%; margin-bottom:8px; }
  #gkChat option { background:#1e293b; color:#f8fafc; }
  #chatInput { flex:1; min-width:0; }
  #chatInput::placeholder { color:#94a3b8; }
  #chatForm { display:flex; gap:8px; }
  #chatForm button { background:#22d3ee; color:#0f172a; border:0; border-radius:8px;
    padding:8px 14px; font-weight:600; cursor:pointer; }
  #chatForm button:disabled { opacity:.5; }
`;
document.head.appendChild(style);

const box = document.createElement('div');
box.id = 'gkChat';
box.innerHTML = `<details><summary>Ask GORKHE AI</summary>
  <div id="chatLog" aria-live="polite"></div>
  <select id="chatModel" aria-label="AI model">
    <option value="gemini">Gemini</option>
    <option value="llama">Llama</option>
  </select>
  <form id="chatForm">
    <input id="chatInput" maxlength="500" placeholder="Ask about a scam..." aria-label="Question" autocomplete="off">
    <button type="submit">Send</button>
  </form>
</details>`;
document.body.appendChild(box);

const log = document.getElementById('chatLog');
const input = document.getElementById('chatInput');
const form = document.getElementById('chatForm');
const send = form.querySelector('button');

const add = (text) => {
  const p = document.createElement('p');
  p.textContent = text; // textContent prevents script injection
  log.appendChild(p);
  log.scrollTop = log.scrollHeight;
  return p;
};

form.addEventListener('submit', async (e) => {
  e.preventDefault();
  const question = input.value.trim();
  if (!question || send.disabled) return;
  input.value = '';
  send.disabled = true;
  add('You: ' + question);
  const reply = add('AI is thinking...');
  try {
    const res = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, provider: document.getElementById('chatModel').value })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Request failed.');
    reply.textContent = 'AI: ' + data.answer +
      (data.sources.length ? '\nMatched: ' + data.sources.join(', ') : '');
  } catch (err) {
    reply.textContent = 'Error: ' + err.message;
  } finally {
    send.disabled = false;
    log.scrollTop = log.scrollHeight;
  }
});