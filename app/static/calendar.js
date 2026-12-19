(function () {
  const data = JSON.parse(document.getElementById("calendar-data").textContent);
  const dialog = document.getElementById("day-dialog");
  const title = document.getElementById("day-title");
  const entriesEl = document.getElementById("day-entries");
  const addEl = document.getElementById("day-add");
  const addTitle = document.getElementById("add-title");

  const STATE_LABEL = { planned: "planned", pending: "waiting for approval", done: "done", missed: "missed" };

  function el(tag, attrs, children) {
    const e = document.createElement(tag);
    Object.entries(attrs || {}).forEach(([k, v]) => {
      if (k === "html") e.innerHTML = v; else if (k === "text") e.textContent = v; else e.setAttribute(k, v);
    });
    (children || []).forEach(c => e.appendChild(c));
    return e;
  }

  function actionBtn(label, action, id, cls) {
    return el("button", { class: "btn small " + (cls || ""), "data-action": action, "data-id": id, text: label });
  }

  function openDay(iso) {
    hidePopup();
    const d = new Date(iso + "T00:00:00");
    const isFuture = iso > data.today;
    title.textContent = d.toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long", year: "numeric" });

    const entries = data.days[iso] || [];
    entriesEl.innerHTML = "";
    if (!entries.length) entriesEl.appendChild(el("p", { class: "muted", text: "Nothing on this day yet." }));
    const usedHabits = new Set();
    entries.forEach(e => {
      const row = el("div", { class: "entry-row" }, [
        el("span", { html: e.svg }),
        el("span", { class: "grow" }, [
          el("strong", { text: e.name }),
          ...(e.description ? [el("div", { class: "entry-desc", text: e.description })] : []),
          el("small", { class: "muted", text: STATE_LABEL[e.state] }),
        ]),
      ]);
      const actions = el("span", { class: "actions" });
      if (e.state === "pending" || e.state === "missed") actions.appendChild(actionBtn("Done", "approve", e.id, "primary"));
      if (e.state === "pending" || e.state === "done") actions.appendChild(actionBtn("Missed", "miss", e.id));
      if (e.state === "done" || e.state === "missed") actions.appendChild(actionBtn("Undo", "reset", e.id, "ghost"));
      actions.appendChild(actionBtn("Remove", "delete", e.id, "ghost"));
      row.appendChild(actions);
      entriesEl.appendChild(row);
      usedHabits.add(e.habit_id);
    });

    addEl.innerHTML = "";
    const unused = data.habits.filter(h => !usedHabits.has(h.id));
    const visible = (tags) => !window.tagFilter || window.tagFilter.isVisible(tags);
    const available = unused.filter(h => visible(h.tags));
    const filteredOut = unused.length - available.length;
    addTitle.hidden = !data.habits.length;
    if (!data.habits.length) {
      addEl.appendChild(el("p", { class: "muted", html: 'No habits yet. <a href="/habits">Create one</a>.' }));
    } else if (!unused.length) {
      addEl.appendChild(el("p", { class: "muted", text: "All habits are already on this day." }));
    }
    available.forEach(h => {
      const row = el("div", { class: "entry-row" }, [el("span", { html: h.svg }), el("span", { class: "grow", text: h.name })]);
      const actions = el("span", { class: "actions" });
      if (isFuture) {
        actions.appendChild(addBtn("Plan", h.id, iso, "planned", "primary"));
      } else {
        actions.appendChild(addBtn("Done", h.id, iso, "done", "primary"));
        actions.appendChild(addBtn("Plan", h.id, iso, "planned"));
      }
      row.appendChild(actions);
      addEl.appendChild(row);
    });
    if (filteredOut) {
      addEl.appendChild(el("p", { class: "muted small-text",
        text: `${filteredOut} habit${filteredOut === 1 ? "" : "s"} hidden by tag filter` }));
    }
    dialog.showModal();
  }

  function addBtn(label, habitId, iso, status, cls) {
    const b = el("button", { class: "btn small " + (cls || ""), text: label });
    b.addEventListener("click", async () => {
      await api("POST", "/api/entries", { habit_id: habitId, date: iso, status });
      location.reload();
    });
    return b;
  }

  // ---------- Hover popup: habit name, description and state ----------
  const popup = el("div", { id: "picto-popup", class: "picto-popup", role: "tooltip" });
  popup.hidden = true;
  document.body.appendChild(popup);
  let lastPointer = "mouse";
  document.addEventListener("pointerdown", ev => { lastPointer = ev.pointerType; }, true);
  document.addEventListener("pointermove", ev => { lastPointer = ev.pointerType; }, true);

  function hidePopup() { popup.hidden = true; popup.classList.remove("visible"); }

  function showPopup(tip) {
    if (lastPointer === "touch") return;  // a tap opens the day dialog instead
    popup.replaceChildren(
      el("strong", { text: tip.dataset.name }),
      ...(tip.dataset.desc ? [el("div", { class: "popup-desc", text: tip.dataset.desc })] : []),
      el("div", { class: "popup-state", text: STATE_LABEL[tip.dataset.state] || "" }),
    );
    popup.hidden = false;
    const r = tip.getBoundingClientRect();
    const p = popup.getBoundingClientRect();
    const gap = 8, margin = 8;
    let top = r.top - p.height - gap;
    if (top < margin) top = r.bottom + gap;  // no room above: show below
    let left = r.left + r.width / 2 - p.width / 2;
    left = Math.max(margin, Math.min(left, window.innerWidth - p.width - margin));
    popup.style.top = `${top + window.scrollY}px`;
    popup.style.left = `${left + window.scrollX}px`;
    requestAnimationFrame(() => popup.classList.add("visible"));
  }

  document.addEventListener("mouseover", ev => {
    const tip = ev.target.closest(".picto-tip");
    if (tip) showPopup(tip);
  });
  document.addEventListener("mouseout", ev => {
    const tip = ev.target.closest(".picto-tip");
    if (tip && !tip.contains(ev.relatedTarget)) hidePopup();
  });
  window.addEventListener("scroll", hidePopup, { passive: true });

  // Keep the "Needs approval" strip in step with the tag filter.
  const strip = document.getElementById("pending-strip");
  document.addEventListener("tagfilter:change", () => {
    if (!strip) return;
    const shown = strip.querySelectorAll("li[data-tags]:not(.tag-hidden)").length;
    document.getElementById("pending-count").textContent = shown;
    strip.hidden = shown === 0;
  });

  document.querySelectorAll(".calendar .day").forEach(btn =>
    btn.addEventListener("click", () => openDay(btn.dataset.date)));
  dialog.addEventListener("click", (ev) => { if (ev.target === dialog) dialog.close(); });
})();
