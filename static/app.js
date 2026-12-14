(() => {
  const isMobileDevice =
    /Android|webOS|iPhone|iPad|iPod|BlackBerry|IEMobile|Opera Mini/i.test(navigator.userAgent) ||
    window.innerWidth <= 768;

  const deviceType = isMobileDevice ? "mobile" : "desktop";
  document.getElementById("current-device-tag").textContent =
    `Dispositivo actual: ${deviceType === "mobile" ? "Teléfono Móvil" : "Computadora"}`;

  const agentsState = new Map();
  let socket = null;

  const serverDot = document.getElementById("server-dot");
  const serverStatusText = document.getElementById("server-status-text");
  const mobileDot = document.getElementById("mobile-dot");
  const mobileCountEl = document.getElementById("mobile-count");
  const agentsSummaryEl = document.getElementById("agents-summary");
  const agentsListEl = document.getElementById("agents-list");
  const chatMessagesEl = document.getElementById("chat-messages");
  const activityLogBodyEl = document.getElementById("activity-log-body");
  const chatForm = document.getElementById("chat-form");
  const messageInput = document.getElementById("message-input");

  function connectWebSocket() {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${protocol}//${window.location.host}/ws?device=${deviceType}`;
    socket = new WebSocket(wsUrl);

    socket.onopen = () => {
      serverDot.className = "dot online";
      serverStatusText.textContent = "Conectado";
    };

    socket.onclose = () => {
      serverDot.className = "dot offline";
      serverStatusText.textContent = "Reconectando...";
      setTimeout(connectWebSocket, 2500);
    };

    socket.onerror = () => {
      socket.close();
    };

    socket.onmessage = (event) => {
      const data = JSON.parse(event.data);
      handleServerEvent(data);
    };
  }

  function handleServerEvent(event) {
    const { type, payload } = event;

    if (type === "initial_sync") {
      document.getElementById("system-title").textContent = payload.system_name;
      document.getElementById("ai-mode-badge").textContent = payload.mode_label;
      document.getElementById("local-network-url").textContent = payload.local_url;

      updateDeviceStatus(payload.devices);

      agentsState.clear();
      payload.agents.forEach((agent) => agentsState.set(agent.agent_id, agent));
      renderAgents();

      chatMessagesEl.innerHTML = "";
      if (payload.chat_history.length === 0) {
        chatMessagesEl.innerHTML =
          '<div class="empty-state">Escribe una solicitud abajo para observar cómo colaboran los 4 agentes en tiempo real.</div>';
      } else {
        payload.chat_history.forEach(appendChatMessage);
      }

      activityLogBodyEl.innerHTML = "";
      payload.activity_history.forEach(appendActivityRow);
    } else if (type === "agent_state") {
      agentsState.set(payload.agent_id, payload);
      renderAgents();
    } else if (type === "device_status") {
      updateDeviceStatus(payload);
    } else if (type === "chat_message") {
      appendChatMessage(payload);
    } else if (type === "activity_log") {
      appendActivityRow(payload);
    } else if (type === "error") {
      alert(payload.message);
    }
  }

  function updateDeviceStatus(devices) {
    const mobileCount = devices.mobile || 0;
    mobileCountEl.textContent = mobileCount;
    mobileDot.className = mobileCount > 0 ? "dot online" : "dot offline";
  }

  function renderAgents() {
    agentsListEl.innerHTML = "";
    let readyCount = 0;

    agentsState.forEach((agent) => {
      if (agent.status !== "inactivo") readyCount++;

      const card = document.createElement("div");
      card.className = `agent-card ${agent.status}`;
      card.innerHTML = `
        <div class="agent-card-top">
          <span class="agent-name">${escapeHtml(agent.name)}</span>
          <span class="status-badge ${agent.status}">${escapeHtml(agent.status)}</span>
        </div>
        <p class="agent-role">${escapeHtml(agent.role)}</p>
        <div class="agent-activity">${escapeHtml(agent.last_activity)}</div>
      `;
      agentsListEl.appendChild(card);
    });

    agentsSummaryEl.textContent = `${readyCount}/${agentsState.size} activos`;
  }

  function appendChatMessage(msg) {
    const emptyState = chatMessagesEl.querySelector(".empty-state");
    if (emptyState) emptyState.remove();

    const bubble = document.createElement("div");
    bubble.className = `message-bubble ${msg.sender_role}`;
    bubble.innerHTML = `
      <div class="message-meta">
        <span>${escapeHtml(msg.agent_name)}</span>
        <span>${escapeHtml(msg.timestamp)}</span>
      </div>
      <div>${escapeHtml(msg.text)}</div>
    `;
    chatMessagesEl.appendChild(bubble);
    chatMessagesEl.scrollTop = chatMessagesEl.scrollHeight;
  }

  function appendActivityRow(log) {
    const row = document.createElement("tr");
    row.innerHTML = `
      <td>${escapeHtml(log.timestamp)}</td>
      <td><strong>${escapeHtml(log.agent_name)}</strong></td>
      <td>${escapeHtml(log.device)}</td>
      <td>${escapeHtml(log.action)}</td>
      <td>${escapeHtml(log.result)}</td>
    `;
    activityLogBodyEl.prepend(row);
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const content = messageInput.value.trim();
    if (!content || !socket || socket.readyState !== WebSocket.OPEN) return;

    socket.send(
      JSON.stringify({
        type: "user_message",
        content,
      })
    );
    messageInput.value = "";
  });

  connectWebSocket();
})();