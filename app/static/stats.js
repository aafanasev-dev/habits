// Stats: keep the totals in step with the tag filter (only visible habits count).
(function () {
  const totalEl = document.getElementById("total-points");
  const prevEl = document.getElementById("prev-points");
  const deltaEl = document.getElementById("points-delta");
  const allFiltered = document.getElementById("all-filtered");
  const prevItems = JSON.parse(document.getElementById("stats-prev").textContent);
  const visible = (tags) => !window.tagFilter || window.tagFilter.isVisible(tags);

  function update() {
    const rows = Array.from(document.querySelectorAll(".stats-habit"));
    if (allFiltered) allFiltered.hidden = !rows.length || rows.some(r => !r.classList.contains("tag-hidden"));
    if (!totalEl) return;
    const total = rows.filter(r => !r.classList.contains("tag-hidden"))
      .reduce((sum, r) => sum + Number(r.dataset.points || 0), 0);
    const prev = prevItems.filter(i => visible(i.tags)).reduce((sum, i) => sum + i.points, 0);
    totalEl.textContent = total;
    prevEl.textContent = prev;
    const d = total - prev;
    deltaEl.textContent = d === 0 ? "±0" : (d > 0 ? `▲ ${d}` : `▼ ${-d}`);
    deltaEl.className = "delta " + (d > 0 ? "up" : d < 0 ? "down" : "");
  }
  document.addEventListener("tagfilter:change", update);
  update();
})();
