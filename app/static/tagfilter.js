// Tag filter panel shared by the Habits and Calendar pages.
// Any element with data-tags='["a","b"]' is shown or hidden by the chips in #tag-panel.
// The choice is kept in localStorage as the set of *hidden* tags, so new tags show by default.
window.tagFilter = (function () {
  const KEY = "tagFilter";
  const panel = document.getElementById("tag-panel");
  const allBtn = panel && panel.querySelector("[data-tag-all]");
  const untaggedBtn = panel && panel.querySelector("[data-tag-untagged]");
  const tagBtns = panel ? Array.from(panel.querySelectorAll("[data-tag]")) : [];

  function load() {
    try {
      const s = JSON.parse(localStorage.getItem(KEY) || "{}");
      return { hidden: new Set(Array.isArray(s.hidden) ? s.hidden : []), hideUntagged: !!s.hideUntagged };
    } catch (e) {
      return { hidden: new Set(), hideUntagged: false };
    }
  }
  const state = load();

  function save() {
    try {
      localStorage.setItem(KEY, JSON.stringify({ hidden: Array.from(state.hidden), hideUntagged: state.hideUntagged }));
    } catch (e) {}
  }

  // Without a panel (the user has no tags) everything is visible.
  function isVisible(tags) {
    if (!panel) return true;
    if (!tags || !tags.length) return !state.hideUntagged;
    return tags.some(t => !state.hidden.has(t));
  }

  function tagsOf(el) {
    try { return JSON.parse(el.dataset.tags || "[]"); } catch (e) { return []; }
  }

  function apply() {
    document.querySelectorAll("[data-tags]").forEach(el => {
      el.classList.toggle("tag-hidden", !isVisible(tagsOf(el)));
    });
    if (panel) {
      tagBtns.forEach(b => b.setAttribute("aria-pressed", String(!state.hidden.has(b.dataset.tag))));
      untaggedBtn.setAttribute("aria-pressed", String(!state.hideUntagged));
      allBtn.setAttribute("aria-pressed", String(allOn()));
    }
    document.dispatchEvent(new CustomEvent("tagfilter:change"));
  }

  function allOn() {
    return !state.hideUntagged && tagBtns.every(b => !state.hidden.has(b.dataset.tag));
  }

  if (panel) {
    // Forget hidden tags that no longer exist, so they don't come back hidden if re-created.
    const known = new Set(tagBtns.map(b => b.dataset.tag));
    state.hidden.forEach(t => { if (!known.has(t)) state.hidden.delete(t); });

    panel.addEventListener("click", ev => {
      const b = ev.target.closest(".tag-chip");
      if (!b) return;
      if (b === allBtn) {
        if (allOn()) {
          tagBtns.forEach(t => state.hidden.add(t.dataset.tag));
          state.hideUntagged = true;
        } else {
          state.hidden.clear();
          state.hideUntagged = false;
        }
      } else if (b === untaggedBtn) {
        state.hideUntagged = !state.hideUntagged;
      } else {
        const t = b.dataset.tag;
        if (state.hidden.has(t)) state.hidden.delete(t); else state.hidden.add(t);
      }
      save();
      apply();
    });
  }

  apply();
  return { isVisible, apply };
})();
