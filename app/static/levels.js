(function () {
  function payload(form) {
    const f = form.elements;
    return { name: f.name.value.trim(), glow_color: f.no_glow.checked ? null : f.glow_color.value };
  }

  document.getElementById("level-new").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const body = payload(ev.target);
    body.sort_order = document.querySelectorAll(".level-row").length;
    await api("POST", "/api/levels", body);
    location.reload();
  });

  document.querySelectorAll(".level-row").forEach(form => {
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      await api("PATCH", `/api/levels/${form.dataset.id}`, payload(form));
      location.reload();
    });
  });

  document.addEventListener("click", async (ev) => {
    const del = ev.target.closest("[data-delete]");
    if (!del) return;
    if (!confirmClick(del)) return;
    await api("DELETE", `/api/levels/${del.dataset.delete}`);
    location.reload();
  });
})();
