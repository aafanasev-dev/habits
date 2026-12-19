// Shared helpers.
window.api = async function (method, url, body) {
  const res = await fetch(url, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
    credentials: "same-origin",
  });
  if (res.status === 401) { location.href = "/login"; throw new Error("Not signed in"); }
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const data = await res.json();
      msg = typeof data.detail === "string" ? data.detail
        : Array.isArray(data.detail) ? data.detail.map(d => d.msg).join("; ") : msg;
    } catch (e) {}
    toast(msg, true);
    throw new Error(msg);
  }
  return res.status === 204 ? null : res.json();
};

window.toast = function (text, isError) {
  const el = document.createElement("div");
  el.className = "toast" + (isError ? " error" : "");
  el.textContent = text;
  document.body.appendChild(el);
  setTimeout(() => el.remove(), 3500);
};

// Two-step confirmation for destructive buttons: first click arms, second click runs.
window.confirmClick = function (btn) {
  if (btn.dataset.armed) return true;
  btn.dataset.armed = "1";
  const label = btn.textContent;
  btn.textContent = "Sure?";
  setTimeout(() => { delete btn.dataset.armed; btn.textContent = label; }, 2500);
  return false;
};

// Entry action buttons anywhere on the page (pending strip, day dialog).
document.addEventListener("click", async (ev) => {
  const btn = ev.target.closest("button[data-action]");
  if (!btn) return;
  const { action, id } = btn.dataset;
  if (action === "delete") {
    if (!confirmClick(btn)) return;
    await api("DELETE", `/api/entries/${id}`);
  } else {
    const body = btn.dataset.level ? { level_id: Number(btn.dataset.level) } : undefined;
    await api("POST", `/api/entries/${id}/${action}`, body);
  }
  location.reload();
});

// Theme switch: Auto (follow the OS) -> Light -> Dark -> Auto. Saved per browser.
(function () {
  const btn = document.getElementById("theme-toggle");
  if (!btn) return;
  const order = [null, "light", "dark"];
  const names = { null: "Auto", light: "Light", dark: "Dark" };
  const root = document.documentElement;
  function label() {
    const t = root.dataset.theme || null;
    const text = `Theme: ${names[t]} (click to change)`;
    btn.title = text;
    btn.setAttribute("aria-label", text);
  }
  btn.addEventListener("click", () => {
    const next = order[(order.indexOf(root.dataset.theme || null) + 1) % order.length];
    if (next) root.dataset.theme = next;
    else delete root.dataset.theme;
    try {
      if (next) localStorage.setItem("theme", next);
      else localStorage.removeItem("theme");
    } catch (e) {}
    label();
  });
  label();
})();
