(function () {
  document.getElementById("allow-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    await api("POST", "/api/admin/allowed", { email: ev.target.elements.email.value.trim() });
    location.reload();
  });

  document.getElementById("invite-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const inv = await api("POST", "/api/admin/invites", { note: ev.target.elements.note.value.trim() || null });
    await copy(inv.url);
    location.reload();
  });

  async function copy(text) {
    try {
      await navigator.clipboard.writeText(text);
      toast("Invite link copied");
    } catch (e) {
      // Clipboard API needs https or localhost; fall back to a selectable prompt-free toast.
      toast(text);
    }
  }

  document.addEventListener("click", async (ev) => {
    const b = ev.target.closest("button");
    if (!b) return;
    const d = b.dataset;
    if (d.copy) return copy(d.copy);
    if (d.ban) { await api("POST", `/api/admin/users/${d.ban}/ban`); return location.reload(); }
    if (d.unban) { await api("POST", `/api/admin/users/${d.unban}/unban`); return location.reload(); }
    if (d.removeUser) {
      if (!confirmClick(b)) return;
      await api("DELETE", `/api/admin/users/${d.removeUser}`);
      return location.reload();
    }
    if (d.removeEmail) {
      if (!confirmClick(b)) return;
      await api("DELETE", `/api/admin/allowed/${encodeURIComponent(d.removeEmail)}`);
      return location.reload();
    }
    if (d.revoke) {
      if (!confirmClick(b)) return;
      await api("DELETE", `/api/admin/invites/${d.revoke}`);
      return location.reload();
    }
  });
})();
