(function () {
  const form = document.getElementById("habit-form");
  const pictoInput = form.elements.pictogram;
  // Read once: on a hidden input, setting .value also overwrites defaultValue.
  const DEFAULT_PICTO = pictoInput.value;
  const cancel = document.getElementById("cancel-edit");
  const formTitle = document.getElementById("form-title");
  const items = Array.from(form.querySelectorAll(".picker-item"));

  const colorButton = document.getElementById("color-button");
  const colorPanel = document.getElementById("color-panel");
  const colorSwatch = document.getElementById("color-swatch");
  const colorName = document.getElementById("color-name");
  const options = Array.from(colorPanel.querySelectorAll(".swatch-option"));
  const originalOption = options.find(o => !o.dataset.color);
  const hexOf = Object.fromEntries(options.filter(o => o.dataset.color).map(o => [o.dataset.color, o.dataset.hex]));

  // Pictogram = form ("icon:book" or "circle") + color (palette name, or null = icon's original).
  const state = { form: "circle", color: "blue" };

  const isIcon = (f) => f.startsWith("icon:");
  function makeKey(f, c) {
    if (isIcon(f)) return c ? `${f}:${c}` : f;
    return `${f}:${c || "blue"}`;
  }
  function splitKey(key) {
    const p = key.split(":");
    if (p[0] === "icon") return { form: `icon:${p[1]}`, color: p[2] || null };
    return { form: p[0], color: p[1] || "blue" };
  }
  const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

  function render() {
    if (!isIcon(state.form) && !state.color) state.color = "blue"; // shapes have no original color
    pictoInput.value = makeKey(state.form, state.color);

    items.forEach(b => {
      const selected = b.dataset.form === state.form;
      b.classList.toggle("selected", selected);
      b.setAttribute("aria-checked", String(selected));
      // Live preview: every form in the chosen color; "Original" shows icons in their own color.
      const svg = b.querySelector("svg");
      svg.style.color = state.color ? hexOf[state.color] : (b.dataset.hex || hexOf.blue);
    });

    const selectedItem = items.find(b => b.dataset.form === state.form);
    if (state.color) {
      colorSwatch.className = "swatch";
      colorSwatch.style.background = hexOf[state.color];
      colorName.textContent = cap(state.color);
    } else {
      colorSwatch.className = "swatch original";
      colorSwatch.style.background = selectedItem ? selectedItem.dataset.hex : "";
      colorName.textContent = "Original";
    }
    originalOption.disabled = !isIcon(state.form);
    originalOption.title = isIcon(state.form) ? "Original color" : "Shapes have no original color";
    options.forEach(o => o.setAttribute("aria-selected", String((o.dataset.color || null) === state.color)));
    if (typeof refreshLevelPreviews === "function") refreshLevelPreviews();
  }

  function setKey(key) {
    Object.assign(state, splitKey(key));
    render();
  }

  form.addEventListener("click", (ev) => {
    const b = ev.target.closest(".picker-item");
    if (!b) return;
    state.form = b.dataset.form;
    render();
  });

  // ---- Color dropdown panel ----
  function openPanel() {
    colorPanel.hidden = false;
    colorButton.setAttribute("aria-expanded", "true");
    const current = options.find(o => (o.dataset.color || null) === state.color && !o.disabled) || options.find(o => !o.disabled);
    current && current.focus();
  }
  function closePanel(focusButton) {
    colorPanel.hidden = true;
    colorButton.setAttribute("aria-expanded", "false");
    if (focusButton) colorButton.focus();
  }
  colorButton.addEventListener("click", () => (colorPanel.hidden ? openPanel() : closePanel(false)));
  colorPanel.addEventListener("click", (ev) => {
    const o = ev.target.closest(".swatch-option");
    if (!o || o.disabled) return;
    state.color = o.dataset.color || null;
    render();
    closePanel(true);
  });
  colorPanel.addEventListener("keydown", (ev) => {
    const enabled = options.filter(o => !o.disabled);
    const i = enabled.indexOf(document.activeElement);
    const cols = 4;
    const moves = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: cols, ArrowUp: -cols };
    if (ev.key in moves) {
      ev.preventDefault();
      const next = enabled[Math.min(enabled.length - 1, Math.max(0, i + moves[ev.key]))];
      next && next.focus();
    } else if (ev.key === "Escape") {
      ev.preventDefault();
      ev.stopPropagation();  // close only the dropdown, not the whole editor
      closePanel(true);
    } else if (ev.key === "Tab") {
      closePanel(false);
    }
  });
  document.addEventListener("click", (ev) => {
    if (!colorPanel.hidden && !ev.target.closest(".color-select")) closePanel(false);
  });

  // ---- Levels editor: 1..10 rows of alias / points / glow ----
  const levelRows = document.getElementById("level-rows");
  const levelTpl = document.getElementById("level-row-tpl");
  const addLevelBtn = document.getElementById("add-level");
  const MAX_LEVELS = 10;

  function previewSvg(glow) {
    const selected = items.find(b => b.dataset.form === state.form);
    if (!selected) return "";
    const svg = selected.querySelector("svg").cloneNode(true);
    svg.classList.add("picto");
    if (glow) { svg.classList.add("glow"); svg.style.setProperty("--glow", glow); }
    return svg.outerHTML;
  }

  function rowGlow(row) {
    return row.querySelector(".lv-noglow").checked ? null : row.querySelector(".lv-color").value;
  }

  function refreshLevelPreviews() {
    const rows = Array.from(levelRows.children);
    rows.forEach((row, i) => {
      row.querySelector(".level-preview").innerHTML = previewSvg(rowGlow(row));
      row.querySelector(".lv-alias").placeholder = `Level ${i + 1}`;
      row.querySelector(".lv-color").disabled = row.querySelector(".lv-noglow").checked;
      row.querySelector(".lv-remove").disabled = rows.length === 1;
    });
    addLevelBtn.disabled = rows.length >= MAX_LEVELS;
  }

  function addLevelRow(lvl) {
    const row = levelTpl.content.firstElementChild.cloneNode(true);
    lvl = lvl || {};
    if (lvl.id) row.dataset.id = lvl.id;
    row.querySelector(".lv-alias").value = lvl.alias || "";
    row.querySelector(".lv-points").value = lvl.points ?? "";
    row.querySelector(".lv-color").value = lvl.glow_color || "#fdd835";
    row.querySelector(".lv-desc").value = lvl.description || "";
    row.querySelector(".lv-tags").value = (lvl.tags || []).join(", ");
    // New levels start without glow; existing ones keep theirs.
    row.querySelector(".lv-noglow").checked = lvl.id ? !lvl.glow_color : !lvl.glow_color && lvl.glow !== true;
    levelRows.appendChild(row);
    return row;
  }

  function setLevels(levels) {
    levelRows.replaceChildren();
    (levels && levels.length ? levels : [{}]).forEach(addLevelRow);
    refreshLevelPreviews();
  }

  function levelsPayload() {
    return Array.from(levelRows.children).map(row => {
      const pts = row.querySelector(".lv-points").value.trim();
      return {
        ...(row.dataset.id ? { id: Number(row.dataset.id) } : {}),
        alias: row.querySelector(".lv-alias").value.trim() || null,
        points: pts === "" ? null : Number(pts),
        glow_color: rowGlow(row),
        description: row.querySelector(".lv-desc").value.trim() || null,
        tags: row.querySelector(".lv-tags").value.split(",").map(t => t.trim()).filter(Boolean),
      };
    });
  }

  addLevelBtn.addEventListener("click", () => {
    if (levelRows.children.length >= MAX_LEVELS) return;
    const row = addLevelRow({ glow: true });
    refreshLevelPreviews();
    row.querySelector(".lv-alias").focus();
  });
  levelRows.addEventListener("click", (ev) => {
    const rm = ev.target.closest(".lv-remove");
    if (!rm || levelRows.children.length <= 1) return;
    rm.closest(".level-edit-row").remove();
    refreshLevelPreviews();
  });
  levelRows.addEventListener("input", refreshLevelPreviews);
  levelRows.addEventListener("change", refreshLevelPreviews);

  // ---- Tags editor ----
  const tagInput = document.getElementById("tag-input");
  const tagChips = document.getElementById("tag-chips");
  let tags = [];

  function renderTags() {
    tagChips.replaceChildren(...tags.map((t, i) => {
      const chip = document.createElement("span");
      chip.className = "tag-token";
      chip.textContent = t;
      const x = document.createElement("button");
      x.type = "button";
      x.className = "tag-remove";
      x.setAttribute("aria-label", `Remove tag ${t}`);
      x.textContent = "×";
      x.addEventListener("click", () => { tags.splice(i, 1); renderTags(); tagInput.focus(); });
      chip.appendChild(x);
      return chip;
    }));
  }
  function setTags(list) { tags = (list || []).slice(); renderTags(); }
  function commitTagInput() {
    const name = tagInput.value.replace(/,/g, " ").split(/\s+/).filter(Boolean).join(" ");
    tagInput.value = "";
    if (!name) return;
    if (!tags.some(t => t.toLowerCase() === name.toLowerCase())) tags.push(name.slice(0, 50));
    renderTags();
  }
  tagInput.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" || ev.key === ",") {
      ev.preventDefault();
      commitTagInput();
    } else if (ev.key === "Backspace" && !tagInput.value && tags.length) {
      tags.pop();
      renderTags();
    }
  });
  // Picking a suggestion from the datalist fires "input" with the full value.
  tagInput.addEventListener("input", (ev) => {
    if (ev.inputType === "insertReplacementText" || ev.inputType === undefined) commitTagInput();
  });
  tagInput.addEventListener("blur", commitTagInput);
  document.getElementById("tag-editor").addEventListener("click", (ev) => {
    if (ev.target.id === "tag-editor" || ev.target.id === "tag-chips") tagInput.focus();
  });

  // Empty-state line when the tag filter hides every habit.
  const allFiltered = document.getElementById("all-filtered");
  document.addEventListener("tagfilter:change", () => {
    const rows = Array.from(document.querySelectorAll(".list li[data-tags]"));
    allFiltered.hidden = !rows.length || rows.some(r => !r.classList.contains("tag-hidden"));
  });

  // ---- Save / edit ----
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    commitTagInput();
    const f = form.elements;
    const body = {
      name: f.name.value.trim(),
      description: f.description.value.trim(),
      pictogram: f.pictogram.value,
      levels: levelsPayload(),
      tags,
    };
    if (f.id.value) await api("PATCH", `/api/habits/${f.id.value}`, body);
    else await api("POST", "/api/habits", body);
    location.reload();
  });

  // ---- Editor panel: hidden by default; "+" shows it above the list, Edit right below a habit ----
  const editor = document.getElementById("habit-editor");
  const editorTop = document.getElementById("editor-top");
  const addBtn = document.getElementById("add-habit");
  let mode = null;        // null (closed) | "new" | "edit"
  let editingLi = null;   // the habit row being edited
  let editorRow = null;   // temporary <li> holding the editor under that row

  function resetForm() {
    form.reset();
    form.elements.id.value = "";
    setKey(DEFAULT_PICTO);
    setTags([]);
    setLevels([]);
    tagInput.value = "";
  }

  function detach() {
    if (!colorPanel.hidden) closePanel(false);
    editorTop.appendChild(editor);
    if (editorRow) { editorRow.remove(); editorRow = null; }
    if (editingLi) { editingLi.classList.remove("editing"); editingLi = null; }
  }

  function show() {
    editor.hidden = false;
    addBtn.setAttribute("aria-expanded", String(mode === "new"));
    addBtn.setAttribute("aria-label", mode === "new" ? "Close new habit" : "New habit");
    editor.scrollIntoView({ behavior: "smooth", block: "nearest" });
    form.elements.name.focus({ preventScroll: true });
  }

  function openNew() {
    detach();
    resetForm();
    mode = "new";
    formTitle.textContent = "New habit";
    show();
  }

  function openEdit(btn) {
    const h = JSON.parse(btn.dataset.edit);
    detach();
    resetForm();
    const f = form.elements;
    f.id.value = h.id;
    f.name.value = h.name;
    f.description.value = h.description || "";
    setLevels(h.levels);
    setKey(h.pictogram);
    setTags(h.tags);
    mode = "edit";
    formTitle.textContent = "Edit habit";
    editingLi = btn.closest("li");
    editingLi.classList.add("editing");
    editorRow = document.createElement("li");
    editorRow.className = "editor-row";
    editorRow.appendChild(editor);
    editingLi.after(editorRow);
    show();
  }

  function closeEditor() {
    detach();
    resetForm();
    mode = null;
    editor.hidden = true;
    addBtn.setAttribute("aria-expanded", "false");
    addBtn.setAttribute("aria-label", "New habit");
  }

  addBtn.addEventListener("click", () => (mode === "new" ? closeEditor() : openNew()));
  cancel.addEventListener("click", closeEditor);
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && mode && colorPanel.hidden) closeEditor();
  });

  document.addEventListener("click", async (ev) => {
    const edit = ev.target.closest("[data-edit]");
    const archive = ev.target.closest("[data-archive]");
    const restore = ev.target.closest("[data-restore]");
    if (edit) {
      if (mode === "edit" && editingLi === edit.closest("li")) closeEditor();
      else openEdit(edit);
    } else if (archive) {
      if (!confirmClick(archive)) return;
      await api("DELETE", `/api/habits/${archive.dataset.archive}`);
      location.reload();
    } else if (restore) {
      await api("PATCH", `/api/habits/${restore.dataset.restore}`, { archived: false });
      location.reload();
    }
  });

  setLevels([]);
  setKey(pictoInput.value);
  // First visit: no habits yet, so show the editor straight away.
  if (!document.querySelector("#habit-list > li") && !document.body.classList.contains("readonly")) openNew();
})();
