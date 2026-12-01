// PetKeeper dashboard card. Classic script, no build step. Served by the petkeeper integration.
(() => {
  const DEFAULT_COLORS = { ok: "#43a047", due_soon: "#ffa000", overdue: "#e53935" };
  const SPECIES_ACCENT = {
    Dog: "#ff9800", Cat: "#ba68c8", Rabbit: "#a1887f", Bird: "#29b6f6", Fish: "#26c6da", Reptile: "#66bb6a",
  };
  const SPECIES_ICON = {
    Dog: "mdi:dog", Cat: "mdi:cat", Rabbit: "mdi:rabbit", Bird: "mdi:bird", Fish: "mdi:fish", Reptile: "mdi:turtle",
  };
  const CATEGORY_ICON = { vaccine: "mdi:needle", grooming: "mdi:content-cut", med: "mdi:pill", custom: "mdi:star-outline" };
  const STATUS_ICON = { ok: "mdi:check-circle", due_soon: "mdi:clock-alert-outline", overdue: "mdi:alert-circle" };
  const CATEGORIES = ["vaccine", "grooming", "med", "custom"];
  const UNITS = ["days", "weeks", "months", "years"];
  const LB_PER_KG = 2.2046226218;
  const COMPUTED = ["status", "progress", "days_left", "attention", "age", "birthday", "photo_entity", "next_meal", "meal_missed", "weight_trend", "weight_status", "food_days_left"];
  const PET_DEFAULTS = {
    meals: [], auto_feed: false, vet_id: null, appointments: [], location_entity: null,
    meal_grace_min: 60, food_id: null, weight_min: null, weight_max: null,
  };
  const FOOD_LOW_DAYS = 3;

  const esc = (v) =>
    String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const pad = (n) => String(n).padStart(2, "0");
  const today = () => {
    const d = new Date();
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  };
  const plural = (s) => (/s$|^fish$/i.test(s) ? s : `${s}s`);
  const accent = (pet) => pet.accent_color || SPECIES_ACCENT[pet.species] || "#90a4ae";
  const speciesIcon = (s) => SPECIES_ICON[s] || "mdi:paw";

  function fmtLeft(pet) {
    const d = pet.days_left;
    if (d == null) return pet.status === "overdue" ? "due" : "";
    if (d < 0) return `${-d}d late`;
    if (d < 14) return `${d}d`;
    if (d < 60) return `${Math.round(d / 7)}w`;
    return `${Math.round(d / 30)}mo`;
  }

  function dueText(item, lang) {
    if (!item.interval) return item.last_done ? `Done ${fmtDate(item.last_done, lang)}` : "One-time · not done";
    if (!item.last_done) return "Never done";
    const d = item.days_left;
    const when = d < 0 ? `${-d} day${d === -1 ? "" : "s"} late` : d === 0 ? "today" : `in ${d} day${d === 1 ? "" : "s"}`;
    return `Due ${fmtDate(item.next_due, lang)} · ${when}`;
  }

  function fmtDate(iso, lang) {
    if (!iso) return "";
    return new Date(`${iso}T00:00:00`).toLocaleDateString(lang, { month: "short", day: "numeric", year: "numeric" });
  }

  function ago(iso) {
    if (!iso) return "never";
    const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
    if (mins < 1) return "just now";
    if (mins < 60) return `${mins}m ago`;
    if (mins < 1440) return `${Math.round(mins / 60)}h ago`;
    return `${Math.round(mins / 1440)}d ago`;
  }

  async function resizePhoto(file) {
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, 512 / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL("image/jpeg", 0.85);
  }

  const STYLE = `
    :host { display: block; }
    ha-card { padding: 12px 16px 16px; }
    .head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 4px; }
    .title { font-size: 1.2em; font-weight: 500; }
    button { font: inherit; color: inherit; background: none; border: 0; padding: 0; cursor: pointer; }
    .icon-btn { width: 40px; height: 40px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; color: var(--secondary-text-color); }
    .icon-btn:hover { background: rgba(127,127,127,.15); }
    .group + .group { border-top: 1px solid var(--divider-color, rgba(127,127,127,.25)); margin-top: 8px; padding-top: 8px; }
    .ghead { font-size: .8em; text-transform: uppercase; letter-spacing: .08em; color: var(--secondary-text-color); margin: 4px 0 6px; }
    .grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
    .tile { display: flex; gap: 14px; align-items: center; width: 100%; text-align: left; border-radius: 12px; padding: 8px; }
    .tile:hover { background: rgba(127,127,127,.08); }
    .tile.small { flex-direction: column; text-align: center; gap: 6px; }
    .avatar { position: relative; flex: none; width: var(--size); height: var(--size); }
    .big .avatar { --size: 96px; } .small .avatar { --size: 76px; } .mini { --size: 56px; }
    .avatar svg { position: absolute; inset: 0; width: 100%; height: 100%; transform: rotate(-90deg); filter: drop-shadow(0 0 6px var(--accent)); }
    .avatar .pic { position: absolute; inset: 9%; border-radius: 50%; overflow: hidden; background: rgba(127,127,127,.2); display: flex; align-items: center; justify-content: center; }
    .avatar img { width: 100%; height: 100%; object-fit: cover; }
    .avatar .pic ha-icon { --mdc-icon-size: calc(var(--size) * .45); color: var(--accent); }
    .pill { position: absolute; left: 50%; bottom: -6px; transform: translateX(-50%); font-size: .72em; font-weight: 600; padding: 1px 7px; border-radius: 10px; color: #fff; white-space: nowrap; }
    .info { min-width: 0; flex: 1; }
    .small .info { width: 100%; }
    .name { font-weight: 600; font-size: 1.1em; color: var(--accent); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .big .name { font-size: 1.35em; }
    .sub { color: var(--secondary-text-color); font-size: .88em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .chips { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 4px; }
    .small .chips { justify-content: center; }
    .chip { font-size: .75em; padding: 2px 8px; border-radius: 10px; border: 1px solid currentColor; }
    .empty, .err { color: var(--secondary-text-color); padding: 16px 0; text-align: center; }
    dialog { border: 0; padding: 0; border-radius: 16px; width: min(480px, calc(100vw - 32px)); max-height: calc(100vh - 32px); background: var(--card-background-color, #1c1c1c); color: var(--primary-text-color); box-shadow: 0 8px 32px rgba(0,0,0,.5); }
    dialog::backdrop { background: rgba(0,0,0,.6); }
    .dlg { padding: 16px; }
    .dhead { display: flex; align-items: center; gap: 12px; margin-bottom: 12px; }
    .dhead .info { flex: 1; }
    .stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(90px, 1fr)); gap: 8px; margin-bottom: 12px; }
    .dlg .sub { white-space: normal; }
    .loc { font-size: .8em; color: var(--secondary-text-color); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    a { color: var(--primary-color, #03a9f4); }
    .hist { font-size: .85em; color: var(--secondary-text-color); }
    .stat { background: rgba(127,127,127,.1); border-radius: 10px; padding: 8px; text-align: center; }
    .stat b { display: block; font-size: 1.1em; }
    .stat span { font-size: .75em; color: var(--secondary-text-color); }
    h4 { margin: 14px 0 6px; font-size: .8em; text-transform: uppercase; letter-spacing: .08em; color: var(--secondary-text-color); font-weight: 500; }
    .row { display: flex; align-items: center; gap: 10px; width: 100%; padding: 8px 4px; border-radius: 8px; text-align: left; }
    button.row:hover { background: rgba(127,127,127,.1); }
    .grow { flex: 1; min-width: 0; }
    .row small { display: block; color: var(--secondary-text-color); }
    .facts { display: grid; grid-template-columns: auto 1fr; gap: 2px 12px; font-size: .9em; }
    .facts dt { color: var(--secondary-text-color); }
    .facts dd { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; }
    .actions { display: flex; gap: 8px; justify-content: flex-end; margin-top: 16px; flex-wrap: wrap; }
    .btn { padding: 8px 16px; border-radius: 20px; background: rgba(127,127,127,.15); }
    .btn.primary { background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); }
    .btn.danger { color: var(--error-color, #e53935); }
    .btn.danger.armed { background: var(--error-color, #e53935); color: #fff; }
    .btn[disabled] { opacity: .5; cursor: default; }
    .spacer { flex: 1; }
    .tabs { display: flex; border-bottom: 1px solid var(--divider-color, rgba(127,127,127,.25)); margin: 0 -16px 12px; padding: 0 8px; }
    .tab { flex: 1; padding: 10px 4px; border-bottom: 2px solid transparent; color: var(--secondary-text-color); }
    .tab.on { border-color: var(--primary-color, #03a9f4); color: var(--primary-text-color); }
    label { display: block; font-size: .8em; color: var(--secondary-text-color); margin: 8px 0 2px; }
    label.check { display: flex; align-items: center; gap: 6px; font-size: .9em; color: inherit; }
    input, select, textarea { box-sizing: border-box; width: 100%; font: inherit; color: inherit; background: rgba(127,127,127,.12); border: 1px solid transparent; border-radius: 8px; padding: 8px; }
    input:focus, select:focus, textarea:focus { outline: none; border-color: var(--primary-color, #03a9f4); }
    input[type=checkbox] { width: auto; }
    input[type=color] { padding: 2px; height: 38px; }
    .two { display: grid; grid-template-columns: 1fr 1fr; gap: 0 8px; }
    .three { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 0 8px; align-items: end; }
    .box { border: 1px solid var(--divider-color, rgba(127,127,127,.25)); border-radius: 10px; padding: 4px 10px 10px; margin-bottom: 8px; }
    .photo-edit { display: flex; align-items: center; gap: 12px; }
    .error { color: var(--error-color, #e53935); margin-top: 8px; font-size: .9em; white-space: pre-wrap; }
    .graph { width: 100%; height: 90px; }
    .graph text { fill: var(--secondary-text-color); font-size: 10px; }
  `;

  class PetKeeperCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this._view = null;
      this._mainKey = "";
      this._dialogKey = "";
    }

    static getConfigElement() {
      return document.createElement("petkeeper-card-editor");
    }

    static getStubConfig() {
      return {};
    }

    setConfig(config) {
      this._config = { show_weight_graph: false, ...config };
      this._render();
    }

    set hass(hass) {
      this._hass = hass;
      if (!this._unsub && !this._subscribing && this.isConnected) this._subscribe();
      this._render();
    }

    getCardSize() {
      return 3 + Math.ceil(this._pets().length / 2);
    }

    getGridOptions() {
      return { columns: 12, min_columns: 6 };
    }

    connectedCallback() {
      if (this._hass && !this._unsub && !this._subscribing) this._subscribe();
    }

    disconnectedCallback() {
      if (this._unsub) this._unsub();
      this._unsub = null;
    }

    async _subscribe() {
      this._subscribing = true;
      try {
        const unsub = await this._hass.connection.subscribeMessage(
          (msg) => {
            this._data = msg;
            this._error = null;
            this._render();
          },
          { type: "petkeeper/subscribe" }
        );
        if (this.isConnected) this._unsub = unsub;
        else unsub();
      } catch (err) {
        this._error = err.code === "unknown_command" ? "PetKeeper integration is not loaded." : err.message;
        this._render();
      } finally {
        this._subscribing = false;
      }
    }

    // ---------- helpers ----------
    get _admin() {
      return !!this._hass?.user?.is_admin;
    }

    get _lb() {
      return this._hass?.config?.unit_system?.mass === "lb";
    }

    _weight(kg) {
      if (kg == null) return "—";
      return `${(this._lb ? kg * LB_PER_KG : kg).toFixed(1)} ${this._lb ? "lb" : "kg"}`;
    }

    _colors() {
      return { ...DEFAULT_COLORS, ...(this._config?.colors || {}) };
    }

    _pets() {
      const pets = this._data?.pets || [];
      const only = this._config?.pets;
      if (!only?.length) return pets;
      const wanted = only.map((p) => String(p).toLowerCase());
      return pets.filter((p) => wanted.includes(p.name.toLowerCase()) || wanted.includes(p.id));
    }

    _pet(id) {
      return this._data?.pets.find((p) => p.id === id);
    }

    _location(pet) {
      const st = pet.location_entity && this._hass?.states[pet.location_entity];
      if (!st || ["unknown", "unavailable"].includes(st.state)) return null;
      return { home: "Home", not_home: "Away" }[st.state] || st.state;
    }

    _food(pet) {
      return pet.food_id ? (this._data?.foods || []).find((f) => f.id === pet.food_id) : null;
    }

    _vet(pet) {
      return pet.vet_id ? (this._data?.vets || []).find((v) => v.id === pet.vet_id) : null;
    }

    _time(iso) {
      return new Date(iso).toLocaleTimeString(this._hass?.locale?.language, { hour: "numeric", minute: "2-digit" });
    }

    _photoUrl(pet) {
      return pet.photo && pet.photo_entity ? this._hass?.states[pet.photo_entity]?.attributes.entity_picture : null;
    }

    _groups() {
      const bySpecies = new Map();
      for (const pet of this._pets()) {
        if (!bySpecies.has(pet.species)) bySpecies.set(pet.species, []);
        bySpecies.get(pet.species).push(pet);
      }
      const order = [...(this._config.species_order || []), "Dog", "Cat"];
      const rank = (s) => {
        const i = order.findIndex((o) => o.toLowerCase() === s.toLowerCase());
        return i < 0 ? order.length : i;
      };
      return [...bySpecies.entries()].sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b));
    }

    _toast(message) {
      this.dispatchEvent(new CustomEvent("hass-notification", { detail: { message }, bubbles: true, composed: true }));
    }

    // ---------- main card ----------
    _render() {
      if (!this._config || !this._hass) return;
      const key = JSON.stringify([
        this._data, this._config, this._error, this._lb, this._admin, this._pets().map((p) => [this._photoUrl(p), this._location(p)]),
      ]);
      if (key !== this._mainKey) {
        this._mainKey = key;
        this._renderMain();
      }
      this._refreshDialog();
    }

    _renderMain() {
      let body;
      if (this._error) body = `<div class="err">${esc(this._error)}</div>`;
      else if (!this._data) body = `<div class="empty">Loading…</div>`;
      else if (!this._pets().length) body = `<div class="empty">No pets yet.${this._admin ? " Tap + to add one." : ""}</div>`;
      else
        body = this._groups()
          .map(
            ([species, pets]) => `
            <div class="group">
              <div class="ghead">${esc(plural(species))}</div>
              ${pets.length === 1 ? this._tile(pets[0], "big") : `<div class="grid">${pets.map((p) => this._tile(p, "small")).join("")}</div>`}
            </div>`
          )
          .join("");

      if (!this.shadowRoot.querySelector("ha-card")) {
        this.shadowRoot.innerHTML = `<style>${STYLE}</style><ha-card><div class="head"></div><div class="body"></div></ha-card><dialog></dialog>`;
        this.shadowRoot.addEventListener("click", (e) => this._onClick(e));
        this.shadowRoot.addEventListener("input", (e) => this._onInput(e));
        this.shadowRoot.addEventListener("change", (e) => this._onInput(e));
        const dlg = this.shadowRoot.querySelector("dialog");
        dlg.addEventListener("close", () => {
          this._view = null;
          this._dialogKey = "";
        });
        // backdrop closes views, but not the editor (a stray tap would lose the draft)
        dlg.addEventListener("click", (e) => e.target === dlg && this._view?.type !== "edit" && dlg.close());
      }
      this.shadowRoot.querySelector(".head").innerHTML = `
        <div class="title">${esc(this._config.title ?? "Pets")}</div>
        ${this._admin && this._data ? `<button class="icon-btn" data-action="add-pet" title="Add pet"><ha-icon icon="mdi:plus"></ha-icon></button>` : ""}`;
      this.shadowRoot.querySelector(".body").innerHTML = body;
    }

    _avatar(pet, size, withPill = true) {
      const colors = this._colors();
      const hasCare = pet.care.some((c) => c.show_on_card !== false);
      const ring = colors[pet.status] || colors.ok;
      const c = 2 * Math.PI * 46;
      const fill = hasCare ? Math.max(0.02, pet.progress) : 0;
      const url = this._photoUrl(pet);
      const pill = withPill && hasCare ? fmtLeft(pet) : "";
      return `
        <div class="avatar ${size}" style="--accent:${esc(accent(pet))}">
          <svg viewBox="0 0 100 100" aria-hidden="true">
            <circle cx="50" cy="50" r="46" fill="none" stroke="rgba(127,127,127,.25)" stroke-width="6"/>
            <circle cx="50" cy="50" r="46" fill="none" stroke="${esc(ring)}" stroke-width="6" stroke-linecap="round"
              stroke-dasharray="${(c * fill).toFixed(1)} ${c.toFixed(1)}"/>
          </svg>
          <div class="pic">${url ? `<img src="${esc(url)}" alt="">` : `<ha-icon icon="${speciesIcon(pet.species)}"></ha-icon>`}</div>
          ${pill ? `<span class="pill" style="background:${esc(ring)}">${esc(pill)}</span>` : ""}
        </div>`;
    }

    _subtitle(pet) {
      const age = pet.age == null ? null : pet.age < 1 ? `${Math.round(pet.age * 12)} mo` : `${pet.age.toFixed(pet.age < 10 ? 1 : 0)} yrs`;
      return [pet.breed, age].filter(Boolean).join(" · ") || pet.species;
    }

    _chips(pet, max) {
      const colors = this._colors();
      const all = [
        ...(pet.meal_missed ? [{ name: "Meal missed", status: "overdue" }] : []),
        ...(pet.food_days_left != null && pet.food_days_left < FOOD_LOW_DAYS ? [{ name: "Food low", status: "due_soon" }] : []),
        ...(["low", "high"].includes(pet.weight_status) ? [{ name: `Weight ${pet.weight_status}`, status: "due_soon" }] : []),
        ...pet.attention,
      ];
      const items = all.slice(0, max);
      const more = all.length - items.length;
      return `<div class="chips">${items
        .map((a) => `<span class="chip" style="color:${esc(colors[a.status])}">${esc(a.name)}</span>`)
        .join("")}${more > 0 ? `<span class="chip">+${more}</span>` : ""}</div>`;
    }

    _tile(pet, size) {
      return `
        <button class="tile ${size}" data-action="open" data-pet="${esc(pet.id)}" style="--accent:${esc(accent(pet))}">
          ${this._avatar(pet, "")}
          <div class="info">
            <div class="name">${esc(pet.name)}${pet.birthday ? " 🎂" : ""}</div>
            <div class="sub">${esc(this._subtitle(pet))}</div>
            ${this._location(pet) ? `<div class="loc">📍 ${esc(this._location(pet))}</div>` : ""}
            ${this._chips(pet, size === "big" ? 4 : 2)}
          </div>
        </button>`;
    }

    // ---------- dialog ----------
    _open(view) {
      this._view = view;
      this._dialogKey = "";
      this._renderDialog(true);
      const dlg = this.shadowRoot.querySelector("dialog");
      if (!dlg.open) dlg.showModal();
    }

    _close() {
      this.shadowRoot.querySelector("dialog")?.close();
    }

    _refreshDialog() {
      if (this._view?.type === "detail") this._renderDialog(false);
    }

    _renderDialog(force) {
      const view = this._view;
      if (!view) return;
      let html;
      if (view.type === "edit") html = this._editHtml();
      else {
        const pet = this._pet(view.petId);
        if (!pet) return this._close();
        html = view.type === "mark" ? this._markHtml(pet) : this._detailHtml(pet);
      }
      if (!force && html === this._dialogKey) return;
      this._dialogKey = html;
      this.shadowRoot.querySelector("dialog").innerHTML = `<div class="dlg">${html}</div>`;
    }

    _dialogHead(pet, buttons) {
      return `
        <div class="dhead" style="--accent:${esc(accent(pet))}">
          ${this._avatar(pet, "mini", false)}
          <div class="info">
            <div class="name">${esc(pet.name)}${pet.birthday ? " 🎂" : ""}</div>
            <div class="sub">${esc(this._subtitle(pet))}</div>
          </div>
          ${buttons}
          <button class="icon-btn" data-action="close" title="Close"><ha-icon icon="mdi:close"></ha-icon></button>
        </div>`;
    }

    _detailHtml(pet) {
      const colors = this._colors();
      const lang = this._hass.locale?.language;
      const latest = pet.weights.at(-1);
      const stats = [
        [pet.age == null ? "—" : `${pet.age.toFixed(1)}`, "Age (yrs)"],
        [
          `${this._weight(latest?.value)}${pet.weight_trend ? ` ${pet.weight_trend > 0 ? "▲" : "▼"}${(Math.abs(pet.weight_trend) * (this._lb ? LB_PER_KG : 1)).toFixed(1)}` : ""}`,
          { low: "Weight · below goal", high: "Weight · above goal" }[pet.weight_status] || "Weight (30d)",
        ],
        [ago(pet.last_fed), pet.last_fed_by ? `Last fed · ${pet.last_fed_by}` : "Last fed"],
        ...((f) => (f && f.stock != null ? [[pet.food_days_left != null ? `${pet.food_days_left} d` : `${f.stock} ${f.unit || ""}`, `${f.name} · ${f.stock} ${f.unit || ""}`]] : []))(this._food(pet)),
        ...(pet.next_meal ? [[this._time(pet.next_meal), pet.meal_missed ? "Meal missed!" : "Next meal"]] : []),
      ];
      const graph = this._config.show_weight_graph && pet.weights.length > 1 ? this._graph(pet) : "";
      const care = pet.care
        .map(
          (c) => `
          <${this._admin ? "button" : "div"} class="row" data-action="mark" data-care="${esc(c.id)}">
            <ha-icon icon="${STATUS_ICON[c.status]}" style="color:${esc(colors[c.status])}"></ha-icon>
            <div class="grow">${esc(c.name)}<small>${esc([dueText(c, lang), c.dose].filter(Boolean).join(" · "))}</small></div>
            <ha-icon icon="${CATEGORY_ICON[c.category] || CATEGORY_ICON.custom}" style="color:var(--secondary-text-color)"></ha-icon>
          </${this._admin ? "button" : "div"}>`
        )
        .join("");
      const rows = pet.linked_rows
        .map((r) => {
          const st = this._hass.states[r.entity_id];
          const value = !st ? "unavailable" : this._hass.formatEntityState ? this._hass.formatEntityState(st) : st.state;
          return `<button class="row" data-action="more-info" data-entity="${esc(r.entity_id)}">
            <div class="grow">${esc(r.label)}</div><span>${esc(value)}</span></button>`;
        })
        .join("");
      const vet = this._vet(pet);
      const vetHtml = vet
        ? `<h4>Vet</h4><div class="row"><ha-icon icon="mdi:hospital-box-outline"></ha-icon><div class="grow">${esc(vet.name)}
            ${vet.address ? `<small>${esc(vet.address)}</small>` : ""}</div>
            ${vet.phone ? `<a href="tel:${esc(vet.phone.replace(/[^0-9+]/g, ""))}">${esc(vet.phone)}</a>` : ""}</div>`
        : "";
      const soon = Date.now() - 3600e3;
      const appts = (pet.appointments || [])
        .filter((a) => new Date(a.when).getTime() >= soon)
        .map(
          (a) => `<div class="row"><ha-icon icon="mdi:calendar-clock"></ha-icon><div class="grow">${esc(a.reason || "Vet appointment")}
            <small>${esc(`${fmtDate(a.when.slice(0, 10), lang)} ${this._time(a.when)}`)}${a.notes ? ` · ${esc(a.notes)}` : ""}</small></div></div>`
        )
        .join("");
      const sexes = { male: "Male", female: "Female" };
      const facts = [
        ["Type", pet.species],
        ["Color", pet.color],
        ["Sex", [sexes[pet.sex], pet.fixed ? (pet.sex === "female" ? "spayed" : "neutered") : ""].filter(Boolean).join(", ")],
        ["Born", fmtDate(pet.dob, lang)],
        ["Adopted", fmtDate(pet.adoption_date, lang)],
        ["Microchip", pet.microchip],
        ["Location", this._location(pet)],
        ["Notes", pet.notes],
      ].filter(([, v]) => v);
      return `
        ${this._dialogHead(pet, this._admin ? `<button class="icon-btn" data-action="edit" title="Edit"><ha-icon icon="mdi:pencil"></ha-icon></button>` : "")}
        <div class="stats">${stats.map(([v, l]) => `<div class="stat"><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join("")}</div>
        ${graph}
        ${care ? `<h4>Care</h4>${care}` : ""}
        ${vetHtml}
        ${appts ? `<h4>Appointments</h4>${appts}` : ""}
        ${rows ? `<h4>Devices</h4>${rows}` : ""}
        ${facts.length ? `<h4>Details</h4><dl class="facts">${facts.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>` : ""}
        ${pet.feed_enabled || pet.meals?.length ? `<div class="actions"><button class="btn primary" data-action="feed"><ha-icon icon="mdi:food-drumstick"></ha-icon> Feed</button></div>` : ""}`;
    }

    _graph(pet) {
      const pts = pet.weights.map((w) => [new Date(`${w.date}T00:00:00`).getTime(), this._lb ? w.value * LB_PER_KG : w.value]);
      const xs = pts.map((p) => p[0]);
      const conv = (kg) => (kg == null ? null : this._lb ? kg * LB_PER_KG : kg);
      const goals = [conv(pet.weight_min), conv(pet.weight_max)].filter((g) => g != null);
      const ys = [...pts.map((p) => p[1]), ...goals];
      const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
      const W = 300, H = 90, P = 12;
      const sx = (x) => P + ((x - x0) / (x1 - x0 || 1)) * (W - 2 * P);
      const sy = (y) => H - P - ((y - y0) / (y1 - y0 || 1)) * (H - 2 * P);
      const line = pts.map(([x, y]) => `${sx(x).toFixed(1)},${sy(y).toFixed(1)}`).join(" ");
      const color = esc(accent(pet));
      return `<svg class="graph" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Weight history">
        ${goals.map((g) => `<line x1="${P}" x2="${W - P}" y1="${sy(g).toFixed(1)}" y2="${sy(g).toFixed(1)}" stroke="var(--secondary-text-color)" stroke-dasharray="4 4" vector-effect="non-scaling-stroke"/>`).join("")}
        <polyline points="${line}" fill="none" stroke="${color}" stroke-width="2" vector-effect="non-scaling-stroke"/>
        ${pts.map(([x, y]) => `<circle cx="${sx(x).toFixed(1)}" cy="${sy(y).toFixed(1)}" r="2.5" fill="${color}"/>`).join("")}
        <text x="2" y="10">${y1.toFixed(1)}</text><text x="2" y="${H - 2}">${y0.toFixed(1)}</text>
      </svg>`;
    }

    _markHtml(pet) {
      const item = pet.care.find((c) => c.id === this._view.careId);
      if (!item) return this._detailHtml(pet);
      return `
        ${this._dialogHead(pet, "")}
        <div>Mark <b>${esc(item.name)}</b> done</div>
        <label for="mark-date">Date done</label>
        <input id="mark-date" type="date" value="${today()}" max="${today()}">
        <label for="mark-dose">Dose (optional)</label>
        <input id="mark-dose" value="${esc(item.dose || "")}" maxlength="50">
        ${(item.history || []).length ? `<h4>History</h4>${[...item.history].reverse().slice(0, 5)
          .map((h) => `<div class="hist">${esc(fmtDate(h.date, this._hass.locale?.language))}${h.dose ? ` · ${esc(h.dose)}` : ""}${h.by ? ` · ${esc(h.by)}` : ""}</div>`).join("")}` : ""}
        <div class="actions">
          <button class="btn" data-action="back">Cancel</button>
          <button class="btn primary" data-action="mark-confirm">Mark done</button>
        </div>`;
    }

    // ---------- editor ----------
    _startEdit(pet) {
      const isNew = !pet;
      let draft;
      if (isNew) {
        draft = {
          name: "", species: "Dog", breed: "", color: "", sex: "unknown", fixed: null, dob: null, adoption_date: null,
          microchip: "", notes: "", accent_color: null, weights: [], linked_rows: [], feed_enabled: false, feeder_entity: null,
          care: structuredClone(this._data.default_care.Dog), ...structuredClone(PET_DEFAULTS),
        };
      } else {
        draft = { ...structuredClone(PET_DEFAULTS), ...structuredClone(pet) };
        COMPUTED.forEach((k) => delete draft[k]);
        draft.care = draft.care.map(({ next_due, days_left, status, progress, ...c }) => c);
      }
      const vet = (this._data.vets || []).find((x) => x.id === draft.vet_id);
      this._open({ type: "edit", draft, isNew, tab: "info", careTouched: false, photo: null, error: null, vetDraft: vet ? { ...vet } : null, vetDirty: false,
        foodDraft: (this._data.foods || []).find((f) => f.id === draft.food_id) ? { ...(this._data.foods || []).find((f) => f.id === draft.food_id) } : null, foodDirty: false });
    }

    _editHtml() {
      const v = this._view;
      const d = v.draft;
      const tabs = ["info", "care", "vet", "weight", "devices"]
        .map((t) => `<button class="tab ${v.tab === t ? "on" : ""}" data-action="tab" data-tab="${t}">${t[0].toUpperCase() + t.slice(1)}</button>`)
        .join("");
      const body = { info: () => this._infoTab(d), care: () => this._careTab(d), vet: () => this._vetTab(d), weight: () => this._weightTab(d), devices: () => this._devicesTab(d) }[v.tab]();
      return `
        <div class="dhead"><div class="info"><div class="name" style="color:inherit">${v.isNew ? "Add pet" : `Edit ${esc(d.name)}`}</div></div>
          <button class="icon-btn" data-action="close" title="Close"><ha-icon icon="mdi:close"></ha-icon></button></div>
        <div class="tabs">${tabs}</div>
        ${body}
        ${v.error ? `<div class="error">${esc(v.error)}</div>` : ""}
        <div class="actions">
          ${v.isNew ? "" : `<button class="btn danger ${v.armed ? "armed" : ""}" data-action="delete">${v.armed ? "Tap again to delete" : "Delete"}</button>`}
          <span class="spacer"></span>
          <button class="btn" data-action="close">Cancel</button>
          <button class="btn primary" data-action="save" ${v.saving ? "disabled" : ""}>Save</button>
        </div>`;
    }

    _field(label, key, value, type = "text", extra = "") {
      const id = `f-${key}`;
      return `<label for="${id}">${esc(label)}</label><input id="${id}" type="${type}" data-f="${key}" value="${esc(value ?? "")}" ${extra}>`;
    }

    _infoTab(d) {
      const v = this._view;
      const pet = v.isNew ? null : this._pet(d.id);
      const photo = v.photo || (pet && this._photoUrl(pet));
      const species = this._data.species;
      return `
        <div class="photo-edit">
          <div class="avatar mini" style="--accent:${esc(d.accent_color || SPECIES_ACCENT[d.species] || "#90a4ae")}">
            <div class="pic">${photo ? `<img src="${esc(photo)}" alt="">` : `<ha-icon icon="${speciesIcon(d.species)}"></ha-icon>`}</div>
          </div>
          <div class="grow"><label for="f-photo">Photo</label><input id="f-photo" type="file" accept="image/*" data-photo></div>
        </div>
        ${this._field("Name *", "name", d.name, "text", 'required maxlength="50"')}
        <div class="two">
          <div>${this._field("Type *", "species", d.species, "text", 'list="species-list" maxlength="30"')}
            <datalist id="species-list">${species.map((s) => `<option value="${esc(s)}">`).join("")}</datalist></div>
          <div>${this._field("Breed", "breed", d.breed)}</div>
          <div>${this._field("Color", "color", d.color)}</div>
          <div><label for="f-sex">Sex</label><select id="f-sex" data-f="sex">
            ${["unknown", "male", "female"].map((s) => `<option value="${s}" ${d.sex === s ? "selected" : ""}>${s[0].toUpperCase() + s.slice(1)}</option>`).join("")}
          </select></div>
          <div>${this._field("Date of birth", "dob", d.dob, "date")}</div>
          <div>${this._field("Adoption date", "adoption_date", d.adoption_date, "date")}</div>
          <div>${this._field("Microchip", "microchip", d.microchip)}</div>
          <div>${this._field("Accent color", "accent_color", d.accent_color || SPECIES_ACCENT[d.species] || "#90a4ae", "color")}</div>
        </div>
        <label class="check"><input type="checkbox" data-f="fixed" ${d.fixed ? "checked" : ""}> Spayed / neutered</label>
        <label for="f-notes">Notes</label><textarea id="f-notes" rows="3" data-f="notes">${esc(d.notes)}</textarea>`;
    }

    _careTab(d) {
      const items = d.care
        .map(
          (c, i) => `
          <div class="box">
            <div class="two">
              <div><label for="c${i}-name">Name</label><input id="c${i}-name" data-care="${i}" data-cf="name" value="${esc(c.name)}" maxlength="50"></div>
              <div><label for="c${i}-cat">Category</label><select id="c${i}-cat" data-care="${i}" data-cf="category">
                ${CATEGORIES.map((k) => `<option ${c.category === k ? "selected" : ""}>${k}</option>`).join("")}</select></div>
              <div><label for="c${i}-last">Last done</label><input id="c${i}-last" type="date" data-care="${i}" data-cf="last_done" value="${esc(c.last_done || "")}"></div>
              <div><label for="c${i}-n">Repeat every</label><div class="two">
                <input id="c${i}-n" type="number" min="1" max="1000" data-care="${i}" data-cf="n" value="${esc(c.interval?.n ?? "")}" placeholder="once">
                <select aria-label="unit" data-care="${i}" data-cf="unit">${UNITS.map((u) => `<option ${c.interval?.unit === u ? "selected" : ""}>${u}</option>`).join("")}</select>
              </div></div>
            </div>
            <div class="two">
              <div><label for="c${i}-dose">Dose</label><input id="c${i}-dose" data-care="${i}" data-cf="dose" value="${esc(c.dose || "")}" maxlength="50" placeholder="e.g. 25 mg"></div>
              <div><label for="c${i}-notes">Notes</label><input id="c${i}-notes" data-care="${i}" data-cf="notes" value="${esc(c.notes || "")}"></div>
            </div>
            <div class="actions" style="margin-top:8px;align-items:center">
              <label class="check" style="margin:0"><input type="checkbox" data-care="${i}" data-cf="show_on_card" ${c.show_on_card !== false ? "checked" : ""}> Show on card</label>
              <span class="spacer"></span>
              <button class="btn danger" data-action="care-del" data-idx="${i}">Remove</button>
            </div>
          </div>`
        )
        .join("");
      return `${items || `<div class="empty">No care items.</div>`}
        <button class="btn" data-action="care-add"><ha-icon icon="mdi:plus"></ha-icon> Add care item</button>
        <div class="sub" style="margin-top:8px">Leave "Repeat every" empty for one-time items. Suggestions only — follow your vet's schedule.</div>`;
    }

    _vetTab(d) {
      const v = this._view;
      const vets = this._data.vets || [];
      const sel = v.vetDraft && !v.vetDraft.id ? "__new" : d.vet_id || "";
      const vd = v.vetDraft;
      const form = vd
        ? `<div class="box">
            <label for="v-name">Vet name *</label><input id="v-name" data-vf="name" value="${esc(vd.name || "")}" maxlength="80">
            <div class="two">
              <div><label for="v-phone">Phone</label><input id="v-phone" type="tel" data-vf="phone" value="${esc(vd.phone || "")}" maxlength="40"></div>
              <div><label for="v-addr">Address</label><input id="v-addr" data-vf="address" value="${esc(vd.address || "")}" maxlength="200"></div>
            </div>
            <label for="v-notes">Notes</label><input id="v-notes" data-vf="notes" value="${esc(vd.notes || "")}">
            ${vd.id ? `<div class="actions" style="margin-top:8px"><span class="sub">Shared by all pets using this vet.</span><span class="spacer"></span>
              <button class="btn danger ${v.vetArmed ? "armed" : ""}" data-action="vet-del">${v.vetArmed ? "Tap again to delete" : "Delete vet"}</button></div>` : ""}
          </div>`
        : "";
      const appts = d.appointments
        .map(
          (a, i) => `<div class="box">
            <div class="two">
              <div><label for="a${i}-when">Date &amp; time</label><input id="a${i}-when" type="datetime-local" data-appt="${i}" data-af="when" value="${esc(a.when || "")}"></div>
              <div><label for="a${i}-reason">Reason</label><input id="a${i}-reason" data-appt="${i}" data-af="reason" value="${esc(a.reason || "")}" maxlength="100" placeholder="Checkup"></div>
            </div>
            <div style="display:flex;gap:4px;align-items:end"><div class="grow"><label for="a${i}-notes">Notes</label>
              <input id="a${i}-notes" data-appt="${i}" data-af="notes" value="${esc(a.notes || "")}"></div>
              <button class="icon-btn" data-action="appt-del" data-idx="${i}" title="Remove"><ha-icon icon="mdi:delete-outline"></ha-icon></button></div>
          </div>`
        )
        .join("");
      return `
        <label for="f-vet">Vet</label>
        <select id="f-vet" data-vetsel>
          <option value="">None</option>
          ${vets.map((x) => `<option value="${esc(x.id)}" ${sel === x.id ? "selected" : ""}>${esc(x.name)}</option>`).join("")}
          <option value="__new" ${sel === "__new" ? "selected" : ""}>+ New vet…</option>
        </select>
        ${form}
        <h4>Appointments</h4>
        ${appts || `<div class="empty">No appointments.</div>`}
        <button class="btn" data-action="appt-add"><ha-icon icon="mdi:plus"></ha-icon> Add appointment</button>
        <div class="sub" style="margin-top:8px">Appointments also show in the PetKeeper calendar.</div>`;
    }

    _weightTab(d) {
      const unit = this._lb ? "lb" : "kg";
      const rows = [...d.weights]
        .map((w, i) => ({ ...w, i }))
        .sort((a, b) => b.date.localeCompare(a.date))
        .map(
          (w) => `<div class="row"><div class="grow">${esc(fmtDate(w.date, this._hass.locale?.language))}</div>
            <span>${esc(this._weight(w.value))}</span>
            <button class="icon-btn" data-action="weight-del" data-idx="${w.i}" title="Delete"><ha-icon icon="mdi:delete-outline"></ha-icon></button></div>`
        )
        .join("");
      return `
        <div class="three">
          <div><label for="w-date">Date</label><input id="w-date" type="date" value="${today()}" max="${today()}"></div>
          <div><label for="w-val">Weight (${unit})</label><input id="w-val" type="number" step="0.01" min="0.01" inputmode="decimal"></div>
          <div><button class="btn primary" data-action="weight-add" style="width:100%">Add</button></div>
        </div>
        <h4>Goal (optional)</h4>
        <div class="two">
          <div><label for="g-min">Minimum (${unit})</label><input id="g-min" type="number" step="0.1" min="0" inputmode="decimal" data-goal="weight_min" value="${d.weight_min == null ? "" : (this._lb ? d.weight_min * LB_PER_KG : d.weight_min).toFixed(1)}"></div>
          <div><label for="g-max">Maximum (${unit})</label><input id="g-max" type="number" step="0.1" min="0" inputmode="decimal" data-goal="weight_max" value="${d.weight_max == null ? "" : (this._lb ? d.weight_max * LB_PER_KG : d.weight_max).toFixed(1)}"></div>
        </div>
        <div class="sub">Outside this range, "Weight out of range" turns on.</div>
        <h4>History</h4>${rows || `<div class="empty">No weights yet.</div>`}`;
    }

    _devicesTab(d) {
      const ids = Object.keys(this._hass.states).sort();
      const feeders = ids.filter((e) => /^(button|input_button|switch|script)\./.test(e));
      const rows = d.linked_rows
        .map(
          (r, i) => `<div class="two" style="align-items:end">
            <div><label for="r${i}-l">Label</label><input id="r${i}-l" data-row="${i}" data-rf="label" value="${esc(r.label)}" maxlength="40"></div>
            <div style="display:flex;gap:4px;align-items:end"><div class="grow"><label for="r${i}-e">Entity</label>
              <input id="r${i}-e" data-row="${i}" data-rf="entity_id" value="${esc(r.entity_id)}" list="entity-list"></div>
              <button class="icon-btn" data-action="row-del" data-idx="${i}" title="Remove"><ha-icon icon="mdi:delete-outline"></ha-icon></button></div>
          </div>`
        )
        .join("");
      return `
        <datalist id="entity-list">${ids.map((e) => `<option value="${esc(e)}">`).join("")}</datalist>
        <datalist id="feeder-list">${feeders.map((e) => `<option value="${esc(e)}">`).join("")}</datalist>
        <div class="sub">Show any Home Assistant entity on this pet, e.g. a water fountain level.</div>
        ${rows}
        <div style="margin-top:8px"><button class="btn" data-action="row-add"><ha-icon icon="mdi:plus"></ha-icon> Add device row</button></div>
        <h4>Location</h4>
        ${this._field("Location entity (tracker or room sensor, optional)", "location_entity", d.location_entity, "text", 'list="entity-list"')}
        <h4>Feeding</h4>
        <label class="check"><input type="checkbox" data-f="feed_enabled" ${d.feed_enabled ? "checked" : ""}> Show Feed button</label>
        ${this._field("Feeder (button, switch or script, optional)", "feeder_entity", d.feeder_entity, "text", 'list="feeder-list"')}
        <label>Meal times</label>
        ${d.meals
          .map(
            (m, i) => `<div style="display:flex;gap:4px;align-items:center;margin-bottom:4px">
              <input type="time" aria-label="Meal time" data-meal="${i}" value="${esc(m.time || "")}">
              <input type="number" min="0" step="any" inputmode="decimal" aria-label="Portion" placeholder="Portion (${esc(this._view.foodDraft?.unit || "g")})" data-portion="${i}" value="${esc(m.portion ?? "")}">
              <button class="icon-btn" data-action="meal-del" data-idx="${i}" title="Remove"><ha-icon icon="mdi:delete-outline"></ha-icon></button></div>`
          )
          .join("")}
        <button class="btn" data-action="meal-add"><ha-icon icon="mdi:plus"></ha-icon> Add meal time</button>
        <label class="check"><input type="checkbox" data-f="auto_feed" ${d.auto_feed ? "checked" : ""} ${d.feeder_entity ? "" : "disabled"}> Press the feeder automatically at meal times</label>
        ${this._field("Meal missed after (minutes)", "meal_grace_min", d.meal_grace_min ?? 60, "number", 'min="5" max="720" step="5"')}
        <div class="sub">"Meal missed" turns on this long after a meal time if nobody pressed Feed.</div>
        ${this._foodSection(d)}`;
    }

    _foodSection(d) {
      const v = this._view;
      const foods = this._data.foods || [];
      const fd = v.foodDraft;
      const sel = fd && !fd.id ? "__new" : d.food_id || "";
      const sharers = fd?.id ? this._data.pets.filter((p) => p.food_id === fd.id && p.id !== d.id).map((p) => p.name) : [];
      const form = fd
        ? `<div class="box">
            <label for="fd-name">Food name *</label><input id="fd-name" data-ff="name" value="${esc(fd.name || "")}" maxlength="60" placeholder="Kibble">
            <div class="two">
              <div><label for="fd-stock">Food left</label><input id="fd-stock" type="number" min="0" step="any" inputmode="decimal" data-ff="stock" value="${esc(fd.stock ?? "")}" placeholder="Not tracked"></div>
              <div><label for="fd-unit">Unit</label><input id="fd-unit" data-ff="unit" value="${esc(fd.unit || "g")}" maxlength="20" placeholder="g, cups, cans"></div>
            </div>
            <div class="actions" style="margin-top:8px;align-items:center">
              <span class="sub">${sharers.length ? `Also used by ${esc(sharers.join(", "))} — changes apply to all.` : "Shared: other pets can pick this food too."}</span>
              <span class="spacer"></span>
              ${fd.id ? `<button class="btn danger ${v.foodArmed ? "armed" : ""}" data-action="food-del">${v.foodArmed ? "Tap again to delete" : "Delete food"}</button>` : ""}
            </div>
          </div>`
        : "";
      return `
        <h4>Food (optional)</h4>
        <label for="f-food">Food</label>
        <select id="f-food" data-foodsel>
          <option value="">Not tracked</option>
          ${foods.map((f) => `<option value="${esc(f.id)}" ${sel === f.id ? "selected" : ""}>${esc(f.name)}</option>`).join("")}
          <option value="__new" ${sel === "__new" ? "selected" : ""}>+ New food…</option>
        </select>
        ${form}
        <div class="sub">Each Feed takes the nearest meal's portion from this food. Pets on the same food share its stock.</div>`;
    }

    _onInput(e) {
      const v = this._view;
      if (v?.type !== "edit") return;
      const t = e.target;
      const d = v.draft;
      const val = t.type === "checkbox" ? t.checked : t.value;
      if (t.dataset.photo !== undefined && e.type === "change" && t.files?.[0]) {
        resizePhoto(t.files[0])
          .then((url) => {
            v.photo = url;
            this._renderDialog(true);
          })
          .catch(() => this._toast("Could not read that image"));
      } else if (t.dataset.f) {
        const key = t.dataset.f;
        if (key === "meal_grace_min") d[key] = parseInt(val, 10) || 60;
        else d[key] = ["dob", "adoption_date", "feeder_entity", "location_entity"].includes(key) ? val || null : val;
        if (key === "feeder_entity" && e.type === "change") this._renderDialog(true); // enables auto-feed
        if (key === "species" && v.isNew && !v.careTouched && e.type === "change") {
          d.care = structuredClone(this._data.default_care[val] || this._data.default_care.Other);
        }
      } else if (t.dataset.care) {
        v.careTouched = true;
        const c = d.care[+t.dataset.care];
        const f = t.dataset.cf;
        if (f === "n" || f === "unit") {
          const n = f === "n" ? parseInt(val, 10) : c.interval?.n;
          const unit = f === "unit" ? val : c.interval?.unit || this.shadowRoot.querySelector(`[data-care="${t.dataset.care}"][data-cf="unit"]`).value;
          c.interval = n > 0 ? { n, unit } : null;
        } else c[f] = f === "last_done" ? val || null : val;
      } else if (t.dataset.vetsel !== undefined && e.type === "change") {
        const vet = (this._data.vets || []).find((x) => x.id === val);
        d.vet_id = vet ? vet.id : null;
        v.vetDraft = val === "__new" ? { name: "", phone: "", address: "", notes: "" } : vet ? { ...vet } : null;
        v.vetDirty = val === "__new";
        v.vetArmed = false;
        this._renderDialog(true);
      } else if (t.dataset.foodsel !== undefined && e.type === "change") {
        const food = (this._data.foods || []).find((x) => x.id === val);
        d.food_id = food ? food.id : null;
        v.foodDraft = val === "__new" ? { name: "", stock: null, unit: "g" } : food ? { ...food } : null;
        v.foodDirty = val === "__new";
        v.foodArmed = false;
        this._renderDialog(true);
      } else if (t.dataset.ff) {
        v.foodDraft[t.dataset.ff] = t.dataset.ff === "stock" ? (val === "" ? null : parseFloat(val)) : val;
        v.foodDirty = true;
      } else if (t.dataset.vf) {
        v.vetDraft[t.dataset.vf] = val;
        v.vetDirty = true;
      } else if (t.dataset.appt) {
        d.appointments[+t.dataset.appt][t.dataset.af] = val;
      } else if (t.dataset.meal) {
        d.meals[+t.dataset.meal].time = val;
      } else if (t.dataset.portion) {
        d.meals[+t.dataset.portion].portion = val === "" ? null : parseFloat(val);
      } else if (t.dataset.goal) {
        const n = parseFloat(val);
        d[t.dataset.goal] = Number.isFinite(n) ? Math.round((this._lb ? n / LB_PER_KG : n) * 1000) / 1000 : null;
      } else if (t.dataset.row) {
        d.linked_rows[+t.dataset.row][t.dataset.rf] = val.trim();
      }
    }

    async _onClick(e) {
      const el = e.target.closest("[data-action]");
      if (!el) return;
      const action = el.dataset.action;
      const v = this._view;
      try {
        switch (action) {
          case "open":
            return this._open({ type: "detail", petId: el.dataset.pet });
          case "close":
            return this._close();
          case "add-pet":
            return this._startEdit(null);
          case "edit":
            return this._startEdit(this._pet(v.petId));
          case "mark":
            if (this._admin) this._open({ type: "mark", petId: v.petId, careId: el.dataset.care });
            return;
          case "back":
            return this._open({ type: "detail", petId: v.petId });
          case "mark-confirm": {
            const date = this.shadowRoot.getElementById("mark-date").value || today();
            const dose = this.shadowRoot.getElementById("mark-dose").value.trim();
            await this._hass.callService("petkeeper", "mark_done", { pet: v.petId, care_item: v.careId, date, ...(dose ? { dose } : {}) });
            return this._open({ type: "detail", petId: v.petId });
          }
          case "feed":
            await this._hass.callService("petkeeper", "feed", { pet: v.petId });
            return this._toast(`${this._pet(v.petId)?.name} fed`);
          case "more-info":
            return this.dispatchEvent(
              new CustomEvent("hass-more-info", { detail: { entityId: el.dataset.entity }, bubbles: true, composed: true })
            );
          case "tab":
            v.tab = el.dataset.tab;
            v.error = null;
            return this._renderDialog(true);
          case "care-add":
            v.careTouched = true;
            v.draft.care.push({ name: "New item", category: "custom", last_done: null, interval: { n: 1, unit: "months" }, show_on_card: true, notes: "" });
            return this._renderDialog(true);
          case "care-del":
            v.careTouched = true;
            v.draft.care.splice(+el.dataset.idx, 1);
            return this._renderDialog(true);
          case "weight-add": {
            const date = this.shadowRoot.getElementById("w-date").value;
            const val = parseFloat(this.shadowRoot.getElementById("w-val").value);
            if (!date || !(val > 0)) return this._toast("Enter a date and a weight");
            const kg = Math.round((this._lb ? val / LB_PER_KG : val) * 1000) / 1000;
            v.draft.weights = v.draft.weights.filter((w) => w.date !== date).concat({ date, value: kg });
            v.draft.weights.sort((a, b) => a.date.localeCompare(b.date));
            return this._renderDialog(true);
          }
          case "weight-del":
            v.draft.weights.splice(+el.dataset.idx, 1);
            return this._renderDialog(true);
          case "appt-add":
            v.draft.appointments.push({ when: `${today()}T09:00`, reason: "", notes: "" });
            return this._renderDialog(true);
          case "appt-del":
            v.draft.appointments.splice(+el.dataset.idx, 1);
            return this._renderDialog(true);
          case "meal-add":
            v.draft.meals.push({ time: v.draft.meals.length ? "18:00" : "07:00" });
            return this._renderDialog(true);
          case "meal-del":
            v.draft.meals.splice(+el.dataset.idx, 1);
            return this._renderDialog(true);
          case "food-del":
            if (!v.foodArmed) {
              v.foodArmed = true;
              return this._renderDialog(true);
            }
            await this._hass.callWS({ type: "petkeeper/food/delete", food_id: v.foodDraft.id });
            v.draft.food_id = null;
            v.foodDraft = null;
            v.foodArmed = false;
            return this._renderDialog(true);
          case "vet-del":
            if (!v.vetArmed) {
              v.vetArmed = true;
              return this._renderDialog(true);
            }
            await this._hass.callWS({ type: "petkeeper/vet/delete", vet_id: v.vetDraft.id });
            v.draft.vet_id = null;
            v.vetDraft = null;
            v.vetArmed = false;
            return this._renderDialog(true);
          case "row-add":
            v.draft.linked_rows.push({ label: "", entity_id: "" });
            return this._renderDialog(true);
          case "row-del":
            v.draft.linked_rows.splice(+el.dataset.idx, 1);
            return this._renderDialog(true);
          case "delete":
            if (!v.armed) {
              v.armed = true;
              this._renderDialog(true);
              setTimeout(() => {
                if (this._view === v && v.armed) {
                  v.armed = false;
                  this._renderDialog(true);
                }
              }, 3000);
              return;
            }
            await this._hass.callWS({ type: "petkeeper/pet/delete", pet_id: v.draft.id });
            return this._close();
          case "save":
            return await this._save();
        }
      } catch (err) {
        if (v?.type === "edit") {
          v.error = err.message || String(err);
          v.saving = false;
          this._renderDialog(true);
        } else this._toast(err.message || String(err));
      }
    }

    async _save() {
      const v = this._view;
      v.error = null;
      v.saving = true;
      this._renderDialog(true);
      if (v.foodDraft && v.foodDirty) {
        if (v.foodDraft.name.trim()) {
          const { id: foodId } = await this._hass.callWS({ type: "petkeeper/food/save", food: v.foodDraft });
          v.foodDraft.id = foodId;
          v.draft.food_id = foodId;
        } else if (!v.foodDraft.id) v.draft.food_id = null;
        v.foodDirty = false;
      }
      if (v.vetDraft && v.vetDirty) {
        if (v.vetDraft.name.trim()) {
          const { id: vetId } = await this._hass.callWS({ type: "petkeeper/vet/save", vet: v.vetDraft });
          v.vetDraft.id = vetId;
          v.draft.vet_id = vetId;
        } else if (!v.vetDraft.id) v.draft.vet_id = null;
        v.vetDirty = false;
      }
      const pet = {
        ...v.draft,
        linked_rows: v.draft.linked_rows.filter((r) => r.label || r.entity_id),
        meals: v.draft.meals.filter((m) => m.time),
        appointments: v.draft.appointments.filter((a) => a.when),
      };
      const { id } = await this._hass.callWS({ type: "petkeeper/pet/save", pet });
      if (v.photo) {
        v.draft.id = id;
        v.isNew = false; // a retry after a failed upload must update, not add again
        await this._hass.callWS({ type: "petkeeper/photo/upload", pet_id: id, data: v.photo.split(",")[1] });
      }
      this._open({ type: "detail", petId: id });
    }
  }

  class PetKeeperCardEditor extends HTMLElement {
    setConfig(config) {
      this._config = config;
      this._update();
    }

    set hass(hass) {
      this._hass = hass;
      this._update();
    }

    _update() {
      if (!this._hass || !this._config) return;
      if (!this._form) {
        this._form = document.createElement("ha-form");
        this._form.computeLabel = (s) =>
          ({
            title: "Title", pets: "Pets (empty = all)", species_order: "Type order", show_weight_graph: "Show weight graph",
            colors: "Ring colors", ok: "On time", due_soon: "Due soon", overdue: "Overdue",
          })[s.name] ?? s.name;
        this._form.addEventListener("value-changed", (e) => {
          this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: e.detail.value }, bubbles: true, composed: true }));
        });
        this.appendChild(this._form);
      }
      const names = Object.values(this._hass.devices || {})
        .filter((d) => d.manufacturer === "PetKeeper")
        .map((d) => d.name_by_user || d.name);
      const species = [...new Set(["Dog", "Cat", "Rabbit", "Bird", "Fish", "Reptile", ...Object.values(this._hass.devices || {})
        .filter((d) => d.manufacturer === "PetKeeper" && d.model).map((d) => d.model)])];
      this._form.hass = this._hass;
      this._form.data = this._config;
      this._form.schema = [
        { name: "title", selector: { text: {} } },
        { name: "pets", selector: { select: { multiple: true, custom_value: true, options: names } } },
        { name: "species_order", selector: { select: { multiple: true, custom_value: true, options: species } } },
        { name: "show_weight_graph", selector: { boolean: {} } },
        {
          name: "colors", type: "expandable", title: "Ring colors",
          schema: ["ok", "due_soon", "overdue"].map((name) => ({ name, selector: { text: {} } })),
        },
      ];
    }
  }

  // Card picker "By entity" (HA 2026.6+; older versions ignore it): offer the card for PetKeeper
  // entities and for the Marketplace/HACS update entity, which is the only one before any pet exists.
  function getEntitySuggestion(hass, entityId) {
    const entry = hass.entities?.[entityId];
    if (/^update\.petkeeper(_\d+)?$/.test(entityId) && ["marketplace", "hacs"].includes(entry?.platform)) {
      return { config: { type: "custom:petkeeper-card" } };
    }
    if (entry?.platform !== "petkeeper") return null;
    const device = hass.devices?.[entry.device_id];
    const name = device && (device.name_by_user || device.name);
    const all = { config: { type: "custom:petkeeper-card" }, label: "All pets" };
    return name ? [all, { config: { type: "custom:petkeeper-card", pets: [name] }, label: `${name} only` }] : all;
  }

  if (!customElements.get("petkeeper-card")) customElements.define("petkeeper-card", PetKeeperCard);
  if (!customElements.get("petkeeper-card-editor")) customElements.define("petkeeper-card-editor", PetKeeperCardEditor);
  window.customCards = window.customCards || [];
  if (!window.customCards.some((c) => c.type === "petkeeper-card")) {
    window.customCards.push({
      type: "petkeeper-card", name: "PetKeeper", preview: false,
      description: "Your pets with care reminders, weight and linked devices.",
      getEntitySuggestion,
    });
  }
})();
