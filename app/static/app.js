const state = {
  mode: "gateway",
  config: null,
  chats: JSON.parse(localStorage.getItem("ntms_chats") || "[]"),
  activeChatId: null,
  sending: false,
};

const el = (id) => document.getElementById(id);

function escapeHtml(text) {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function formatMarkdown(text) {
  let html = escapeHtml(text);
  html = html.replace(/```([\s\S]*?)```/g, (_, code) => `<pre><code>${code.trim()}</code></pre>`);
  html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
  html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  html = html.replace(/\n/g, "<br>");
  return html;
}

function saveChats() {
  localStorage.setItem("ntms_chats", JSON.stringify(state.chats.slice(0, 25)));
}

function getActiveChat() {
  return state.chats.find((c) => c.id === state.activeChatId) || null;
}

function updateModeUI() {
  el("mode-gateway-btn").classList.toggle("active", state.mode === "gateway");
  el("mode-direct-btn").classList.toggle("active", state.mode === "direct");
  el("composer-route-hint").textContent =
    state.mode === "gateway" ? "Via AI Gateway" : "Direct Foundry";

  const cfg = state.config;
  if (!cfg) return;
  if (state.mode === "gateway") {
    const p = cfg.gateway_profiles.find((x) => x.id === cfg.active_gateway_id);
    el("active-profile-chip").textContent = p ? `${p.name} • ${p.model}` : "Gateway not configured";
  } else {
    const p = cfg.direct_profiles.find((x) => x.id === cfg.active_direct_id);
    el("active-profile-chip").textContent = p ? `${p.name} • ${p.deployment}` : "Direct not configured";
  }
}

function renderHistory() {
  const container = el("chat-history");
  container.innerHTML = "";
  for (const chat of state.chats) {
    const btn = document.createElement("button");
    btn.className = `history-item ${chat.id === state.activeChatId ? "active" : ""}`;
    btn.textContent = chat.title || "New chat";
    btn.onclick = () => {
      state.activeChatId = chat.id;
      renderChat();
      renderHistory();
    };
    container.appendChild(btn);
  }
}

function renderChat() {
  const chat = getActiveChat();
  const welcome = el("welcome-screen");
  const container = el("messages-container");
  if (!chat || chat.messages.length === 0) {
    welcome.classList.remove("hidden");
    container.classList.add("hidden");
    container.innerHTML = "";
    return;
  }

  welcome.classList.add("hidden");
  container.classList.remove("hidden");
  container.innerHTML = "";

  for (const m of chat.messages) {
    const row = document.createElement("div");
    row.className = `msg ${m.role}`;
    if (m.role === "user") {
      row.innerHTML = `<div class="msg-bubble-user">${escapeHtml(m.content)}</div>`;
    } else {
      const meta = m.meta
        ? `<div class="msg-meta">
             <span>${m.meta.mode === "gateway" ? "AI Gateway" : "Direct Foundry"}</span>
             <span>• ${escapeHtml(m.meta.profile_name || "")}</span>
             <span>• ${escapeHtml(m.meta.model || "")}</span>
             <span>• ${m.meta.latency_ms} ms</span>
             ${m.meta.usage ? `<span>• ${m.meta.usage.total_tokens} tokens</span>` : ""}
           </div>`
        : "";
      row.innerHTML = `
        <div class="msg-avatar">✦</div>
        <div class="msg-body">${formatMarkdown(m.content)}${meta}</div>
      `;
    }
    container.appendChild(row);
  }
  el("chat-scroll").scrollTop = el("chat-scroll").scrollHeight;
}

async function sendPrompt(text) {
  const prompt = text.trim();
  if (!prompt || state.sending) return;

  let chat = getActiveChat();
  if (!chat) {
    chat = { id: `c-${Date.now()}`, title: prompt.slice(0, 36), messages: [] };
    state.chats.unshift(chat);
    state.activeChatId = chat.id;
  }
  chat.messages.push({ role: "user", content: prompt });
  saveChats();
  renderHistory();
  renderChat();

  el("prompt-input").value = "";
  el("prompt-input").style.height = "auto";
  state.sending = true;
  el("send-btn").disabled = true;

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        mode: state.mode,
        messages: chat.messages.map((m) => ({ role: m.role, content: m.content })),
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Request failed");

    chat.messages.push({
      role: "assistant",
      content: data.reply,
      meta: {
        mode: data.mode,
        profile_name: data.profile_name,
        model: data.model,
        latency_ms: data.latency_ms,
        usage: data.usage,
      },
    });
  } catch (err) {
    chat.messages.push({ role: "assistant", content: `⚠️ ${err.message}` });
  } finally {
    state.sending = false;
    el("send-btn").disabled = false;
    saveChats();
    renderChat();
  }
}

/* Admin Panel */
function showAdminStatus(msg, isError = false) {
  const box = el("admin-status");
  box.textContent = msg;
  box.className = isError ? "error-banner" : "status-banner";
  box.classList.remove("hidden");
}

function renderAdminProfiles() {
  const cfg = state.config;
  if (!cfg) return;

  const gwList = el("gateway-profile-list");
  gwList.innerHTML = cfg.gateway_profiles.length ? "" : "<p style='color:var(--muted);font-size:13px;'>No AI Gateway profiles configured yet.</p>";
  for (const p of cfg.gateway_profiles) {
    const active = p.id === cfg.active_gateway_id;
    const item = document.createElement("div");
    item.className = `profile-item ${active ? "active" : ""}`;
    item.innerHTML = `
      <div>
        <strong>${escapeHtml(p.name)}</strong> ${active ? "<span>(Active)</span>" : ""}<br>
        <small style="color:var(--muted)">${escapeHtml(p.base_url)} • ${escapeHtml(p.model)} • Key: ${escapeHtml(p.api_key_masked || "none")}</small>
      </div>
      <div class="profile-actions">
        ${active ? "" : `<button class="btn-secondary" data-act="use" data-id="${p.id}">Use</button>`}
        <button class="btn-secondary" data-act="edit" data-id="${p.id}">Edit</button>
        <button class="btn-secondary" data-act="del" data-id="${p.id}">Delete</button>
      </div>
    `;
    item.querySelectorAll("button").forEach((b) => {
      b.onclick = async () => {
        const act = b.dataset.act;
        if (act === "edit") {
          el("gw-id").value = p.id;
          el("gw-name").value = p.name;
          el("gw-url").value = p.base_url;
          el("gw-model").value = p.model;
          el("gw-key").value = "";
        } else if (act === "use") {
          await activateProfile("gateway", p.id);
        } else if (act === "del") {
          await removeProfile("gateway", p.id);
        }
      };
    });
    gwList.appendChild(item);
  }

  const dirList = el("direct-profile-list");
  dirList.innerHTML = cfg.direct_profiles.length ? "" : "<p style='color:var(--muted);font-size:13px;'>No Direct Foundry profiles configured yet.</p>";
  for (const p of cfg.direct_profiles) {
    const active = p.id === cfg.active_direct_id;
    const item = document.createElement("div");
    item.className = `profile-item ${active ? "active" : ""}`;
    item.innerHTML = `
      <div>
        <strong>${escapeHtml(p.name)}</strong> ${active ? "<span>(Active)</span>" : ""}<br>
        <small style="color:var(--muted)">${escapeHtml(p.endpoint)} • ${escapeHtml(p.deployment)} • Key: ${escapeHtml(p.api_key_masked || "none")}</small>
      </div>
      <div class="profile-actions">
        ${active ? "" : `<button class="btn-secondary" data-act="use" data-id="${p.id}">Use</button>`}
        <button class="btn-secondary" data-act="edit" data-id="${p.id}">Edit</button>
        <button class="btn-secondary" data-act="del" data-id="${p.id}">Delete</button>
      </div>
    `;
    item.querySelectorAll("button").forEach((b) => {
      b.onclick = async () => {
        const act = b.dataset.act;
        if (act === "edit") {
          el("dir-id").value = p.id;
          el("dir-name").value = p.name;
          el("dir-endpoint").value = p.endpoint;
          el("dir-deployment").value = p.deployment;
          el("dir-version").value = p.api_version;
          el("dir-key").value = "";
        } else if (act === "use") {
          await activateProfile("direct", p.id);
        } else if (act === "del") {
          await removeProfile("direct", p.id);
        }
      };
    });
    dirList.appendChild(item);
  }
}

async function activateProfile(kind, id) {
  const res = await fetch("/api/admin/activate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ kind, profile_id: id }),
  });
  state.config = await res.json();
  renderAdminProfiles();
  updateModeUI();
  showAdminStatus(`Activated ${kind} profile.`);
}

async function removeProfile(kind, id) {
  const res = await fetch(`/api/admin/${kind}/${id}`, { method: "DELETE" });
  state.config = await res.json();
  renderAdminProfiles();
  updateModeUI();
  showAdminStatus(`Deleted ${kind} profile.`);
}

async function testMode(mode) {
  showAdminStatus(`Testing active ${mode} connection...`);
  const res = await fetch("/api/admin/test", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mode }),
  });
  const data = await res.json();
  if (!res.ok) {
    showAdminStatus(data.detail || "Test failed", true);
    return;
  }
  showAdminStatus(`Success (${data.latency_ms} ms): "${data.reply}" via ${data.profile_name}`);
}

async function init() {
  const res = await fetch("/api/me");
  if (res.status === 401) {
    window.location.href = "/login";
    return;
  }
  const data = await res.json();
  state.config = data.config;
  el("user-name").textContent = data.username;
  el("welcome-user").textContent = data.username;
  el("user-avatar").textContent = data.username.slice(0, 1).toUpperCase();

  updateModeUI();
  renderHistory();
  renderChat();
  renderAdminProfiles();
}

el("mode-gateway-btn").onclick = () => { state.mode = "gateway"; updateModeUI(); };
el("mode-direct-btn").onclick = () => { state.mode = "direct"; updateModeUI(); };
el("toggle-sidebar-btn").onclick = () => el("sidebar").classList.toggle("collapsed");
el("theme-toggle-btn").onclick = () => {
  const cur = document.documentElement.getAttribute("data-theme");
  document.documentElement.setAttribute("data-theme", cur === "dark" ? "light" : "dark");
};

el("new-chat-btn").onclick = () => {
  state.activeChatId = null;
  renderHistory();
  renderChat();
};

el("logout-btn").onclick = async () => {
  await fetch("/api/logout", { method: "POST" });
  window.location.href = "/login";
};

document.querySelectorAll(".starter-card").forEach((card) => {
  card.onclick = () => sendPrompt(card.dataset.prompt);
});

const promptInput = el("prompt-input");
promptInput.addEventListener("input", () => {
  promptInput.style.height = "auto";
  promptInput.style.height = `${Math.min(promptInput.scrollHeight, 180)}px`;
});
promptInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendPrompt(promptInput.value);
  }
});
el("composer-form").addEventListener("submit", (e) => {
  e.preventDefault();
  sendPrompt(promptInput.value);
});

el("open-admin-btn").onclick = () => {
  el("admin-status").classList.add("hidden");
  renderAdminProfiles();
  el("admin-modal").classList.remove("hidden");
};
el("close-admin-btn").onclick = () => el("admin-modal").classList.add("hidden");

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.onclick = () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    el("tab-gateway").classList.toggle("hidden", btn.dataset.tab !== "gateway");
    el("tab-direct").classList.toggle("hidden", btn.dataset.tab !== "direct");
  };
});

el("gw-reset-btn").onclick = () => {
  el("gw-id").value = "";
  el("gw-name").value = "";
  el("gw-url").value = "";
  el("gw-model").value = "";
  el("gw-key").value = "";
};
el("dir-reset-btn").onclick = () => {
  el("dir-id").value = "";
  el("dir-name").value = "";
  el("dir-endpoint").value = "";
  el("dir-deployment").value = "";
  el("dir-version").value = "2024-10-21";
  el("dir-key").value = "";
};

el("gw-test-btn").onclick = () => testMode("gateway");
el("dir-test-btn").onclick = () => testMode("direct");

el("gateway-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const res = await fetch("/api/admin/gateway", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      id: el("gw-id").value || null,
      name: el("gw-name").value,
      base_url: el("gw-url").value,
      model: el("gw-model").value,
      api_key: el("gw-key").value,
      set_active: true,
    }),
  });
  state.config = await res.json();
  el("gw-key").value = "";
  renderAdminProfiles();
  updateModeUI();
  showAdminStatus("AI Gateway profile saved and activated.");
});

el("direct-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const res = await fetch("/api/admin/direct", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      id: el("dir-id").value || null,
      name: el("dir-name").value,
      endpoint: el("dir-endpoint").value,
      deployment: el("dir-deployment").value,
      api_version: el("dir-version").value,
      api_key: el("dir-key").value,
      set_active: true,
    }),
  });
  state.config = await res.json();
  el("dir-key").value = "";
  renderAdminProfiles();
  updateModeUI();
  showAdminStatus("Direct Foundry profile saved and activated.");
});

init();
