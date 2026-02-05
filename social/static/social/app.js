const currentPath = window.location.pathname;
document.querySelectorAll(".nav a").forEach((link) => {
  if (currentPath === link.getAttribute("href")) {
    link.classList.add("active");
  }
});

function getCookie(name) {
  const value = `; ${document.cookie}`;
  const parts = value.split(`; ${name}=`);
  if (parts.length === 2) return parts.pop().split(";").shift();
  return "";
}

const csrfToken = getCookie("csrftoken");
const escapeHtml = (value) =>
  String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");

async function loadAiInsights() {
  const target = document.getElementById("ai-insight-result");
  if (!target) return;
  target.innerHTML = "<p class='muted'>Generating insights...</p>";
  const response = await fetch("/ai/insights/", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": csrfToken,
    },
    body: JSON.stringify({}),
  });
  const data = await response.json();
  if (data.error) {
    target.textContent = data.error;
    return;
  }
  const renderPoints = (items = []) =>
    items
      .map((item) => {
        if (typeof item === "string") {
          return `<li>${escapeHtml(item)}</li>`;
        }
        const impact = item.impact ? String(item.impact).toLowerCase() : "";
        const impactLabel = impact ? escapeHtml(impact) : "";
        return `<li><strong>${escapeHtml(item.title || "Insight")}</strong>
          <span>${escapeHtml(item.detail || "")}</span>
          ${item.metric ? `<em>${escapeHtml(item.metric)}</em>` : ""}
          ${impact ? `<span class="tag ${impactLabel}">${impactLabel}</span>` : ""}
        </li>`;
      })
      .join("");

  const summary = escapeHtml(data.summary || "AI generated insights.");
  const insights = renderPoints(data.insights || []);

  target.innerHTML = `
    <div class="insight-summary">${summary}</div>
    <div class="ai-block">
      <h4>Deep Insights</h4>
      <ul class="insight-list">${insights}</ul>
    </div>
  `;
}

document.addEventListener("DOMContentLoaded", () => {
  loadAiInsights();
});

const suggestButton = document.querySelector('[data-ai="transaction-suggest"]');
if (suggestButton) {
  suggestButton.addEventListener("click", async () => {
    const description = document.getElementById("id_description")?.value || "";
    const amount = document.getElementById("id_amount")?.value || "";
    const status = document.getElementById("ai-transaction-status");
    const result = document.getElementById("ai-transaction-result");

    if (!description) {
      status.textContent = "Please add a description first.";
      return;
    }
    status.textContent = "Analyzing transaction...";
    result.innerHTML = "";

    const response = await fetch("/ai/transaction-suggest/", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken,
      },
      body: JSON.stringify({ description, amount }),
    });
    const data = await response.json();
    if (data.error) {
      status.textContent = data.error;
      return;
    }

    if (data.transaction_type) {
      const typeField = document.getElementById("id_transaction_type");
      if (typeField) typeField.value = data.transaction_type;
    }
    if (data.category_id) {
      const categoryField = document.getElementById("id_category");
      if (categoryField) categoryField.value = data.category_id;
    }
    if (data.merchant) {
      const merchantField = document.getElementById("id_merchant");
      if (merchantField) merchantField.value = data.merchant;
    }
    if (typeof data.is_recurring !== "undefined") {
      const recurringField = document.getElementById("id_is_recurring");
      if (recurringField) recurringField.checked = data.is_recurring;
    }

    status.textContent = "Applied AI suggestions.";
    result.innerHTML = `<p class="muted">Reasoning: ${data.reasoning || "Suggested based on description."}</p>`;
  });
}

const assistantForm = document.querySelector('[data-ai="assistant-form"]');
if (assistantForm) {
  const submitBtn = assistantForm.querySelector('button[type="submit"]');
  if (submitBtn) submitBtn.setAttribute("type", "button");
  submitBtn?.addEventListener("click", async () => {
    const question = document.getElementById("question")?.value || "";
    const answerTarget = document.getElementById("ai-assistant-answer");
    if (!question.trim()) {
      answerTarget.textContent = "Please enter a question.";
      return;
    }
    answerTarget.textContent = "Thinking...";
    const response = await fetch("/ai/assistant/chat/", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken,
      },
      body: JSON.stringify({ question }),
    });
    const data = await response.json();
    if (data.error) {
      answerTarget.textContent = data.error;
      return;
    }
    answerTarget.textContent = data.answer || "No response yet.";
  });
}

const chatForm = document.querySelector('[data-ai="chat-form"]');
if (chatForm) {
  const messagesBox = document.getElementById("chat-messages");
  const threadInput = document.getElementById("chat-thread-id");
  const sendBtn = chatForm.querySelector('button[type="submit"]');
  if (sendBtn) sendBtn.setAttribute("type", "button");
  sendBtn?.addEventListener("click", async () => {
    const input = document.getElementById("chat-message");
    const message = input.value.trim();
    if (!message) return;

    const userBubble = document.createElement("div");
    userBubble.className = "chat-message user";
    userBubble.innerHTML = `<div class="bubble">${escapeHtml(message)}</div>`;
    messagesBox.appendChild(userBubble);
    messagesBox.scrollTop = messagesBox.scrollHeight;
    input.value = "";

    const typing = document.createElement("div");
    typing.className = "chat-message assistant";
    typing.innerHTML = "<div class='bubble muted'>Thinking...</div>";
    messagesBox.appendChild(typing);
    messagesBox.scrollTop = messagesBox.scrollHeight;

    const response = await fetch("/ai/chat/send/", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken,
      },
      body: JSON.stringify({
        message,
        thread_id: threadInput?.value || null,
      }),
    });
    const data = await response.json();
    if (data.error) {
      typing.innerHTML = `<div class='bubble'>${escapeHtml(data.error)}</div>`;
      return;
    }
    if (data.thread_id && threadInput) {
      threadInput.value = data.thread_id;
    }
    typing.innerHTML = `<div class='bubble'>${escapeHtml(data.answer || "")}</div>`;
    messagesBox.scrollTop = messagesBox.scrollHeight;
  });
}
