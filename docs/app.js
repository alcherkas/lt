/* Литовские карточки: колоды, поиск, Leitner-прогресс. */
(function () {
  "use strict";

  const PERSONS = ["aš", "tu", "jis, ji", "mes", "jūs", "jie, jos"];
  const GROUPS = { 1: "I спряжение (-a)", 2: "II спряжение (-i)", 3: "III спряжение (-o)" };
  const CASE_ROWS = [
    ["nom", "Vardininkas (кто? что?)"],
    ["gen", "Kilmininkas (кого? чего?)"],
    ["dat", "Naudininkas (кому? чему?)"],
    ["acc", "Galininkas (кого? что?)"],
    ["ins", "Įnagininkas (кем? чем?)"],
    ["loc", "Vietininkas (где?)"],
    ["voc", "Šauksmininkas (обращение)"],
  ];
  const DECK_LABELS = {
    all: "Все",
    verbs: "Глаголы",
    nouns: "Существительные",
    adjectives: "Прилагательные",
    function_words: "Служебные",
  };
  const POS_RU = {
    verb: "глагол", noun: "сущ.", adj: "прил.", adv: "нареч.",
    pron: "местоим.", num: "числит.", prep: "предлог", conj: "союз",
    particle: "частица", intj: "межд.", det: "детерм.", phrase: "фраза",
  };
  // подгруппы колоды «Служебные»
  const SUB_GROUPS = [
    ["all", "Все"],
    ["adv", "Наречия"],
    ["pron", "Местоимения"],
    ["num", "Числительные"],
    ["prep", "Предлоги"],
    ["conj", "Союзы"],
    ["particle", "Частицы"],
    ["other", "Прочее"],
  ];
  const SUB_MAIN = new Set(["adv", "pron", "num", "prep", "conj", "particle"]);
  const subOf = (c) => (SUB_MAIN.has(c.pos) ? c.pos : "other");

  // Интервальное повторение (Лейтнер): ящики 1..8 с растущими интервалами.
  // На карточку — 2 байта по её стабильному номеру c.n из
  // data/card_registry.json: старшие 4 бита — ящик, младшие 12 бит — день
  // срока повторения (дни от 2026-01-01, хватает до 2037). base64 в
  // localStorage под ключом lt-srs-v1.
  const SRS_KEY = "lt-srs-v1";
  const EPOCH = Date.UTC(2026, 0, 1);
  const BOX_DAYS = [0, 0, 1, 2, 4, 7, 14, 30, 60]; // индекс = ящик
  const MAX_BOX = 8;
  const KNOWN_BOX = 5; // с этого ящика (интервал ≥ 7 дней) считаем «изучено»

  const today = () => Math.max(0, Math.floor((Date.now() - EPOCH) / 864e5));

  let srs = new Uint16Array(0);
  try {
    const raw = localStorage.getItem(SRS_KEY);
    if (raw) {
      const b = Uint8Array.from(atob(raw), (ch) => ch.charCodeAt(0));
      srs = new Uint16Array(b.length >> 1);
      for (let i = 0; i < srs.length; i++) srs[i] = b[2 * i] | (b[2 * i + 1] << 8);
    }
  } catch (e) {}

  const getBox = (n) => (srs[n] || 0) >> 12;
  const getDue = (n) => (srs[n] || 0) & 0xfff;
  const isDue = (n, day) => getBox(n) > 0 && getDue(n) <= day;
  function setSrs(n, box, due) {
    if (n >= srs.length) {
      const grown = new Uint16Array(n + 64);
      grown.set(srs);
      srs = grown;
    }
    srs[n] = (box << 12) | (due & 0xfff);
  }
  const saveProgress = () => {
    try {
      let end = srs.length;
      while (end > 0 && srs[end - 1] === 0) end--; // хвост нулей не храним
      let s = "";
      for (let i = 0; i < end; i++)
        s += String.fromCharCode(srs[i] & 0xff, srs[i] >> 8);
      localStorage.setItem(SRS_KEY, btoa(s));
    } catch (e) {}
  };

  // одноразовая миграция старых форматов (v2 битовый, v1 JSON)
  (function migrateOld() {
    try {
      if (localStorage.getItem(SRS_KEY)) return;
      const t = today();
      const seed = (bucket, n) => {
        if (bucket === 1) setSrs(n, 1, t);           // учил → повторить сегодня
        else if (bucket === 2) setSrs(n, KNOWN_BOX, t); // знал → в дальний ящик
      };
      const v2 = localStorage.getItem("lt-cards-v2");
      const v1 = localStorage.getItem("lt-cards-v1");
      if (v2) {
        const bytes = Uint8Array.from(atob(v2), (ch) => ch.charCodeAt(0));
        for (let n = 0; n < bytes.length * 4; n++)
          seed((bytes[n >> 2] >> ((n & 3) * 2)) & 3, n);
      } else if (v1) {
        const byId = new Map();
        for (const deck of Object.values(window.DECKS || {}))
          for (const c of deck) byId.set(c.id, c.n);
        const NUM = { learning: 1, known: 2 };
        for (const [id, rec] of Object.entries(JSON.parse(v1) || {})) {
          const n = byId.get(id);
          if (n != null && NUM[rec && rec.b]) seed(NUM[rec.b], n);
        }
      } else return;
      saveProgress();
      localStorage.removeItem("lt-cards-v2");
      localStorage.removeItem("lt-cards-v1");
    } catch (e) {}
  })();

  const state = {
    deck: "all",
    sub: "all",
    search: "",
    shuffle: false,
    mode: "review", // review — по срокам повторения; all — все подряд
    queue: [],
    idx: 0,
  };

  const allCards = () => {
    const d = window.DECKS || {};
    if (state.deck === "all") {
      return ["verbs", "nouns", "adjectives", "function_words"]
        .flatMap((k) => d[k] || []);
    }
    let cards = d[state.deck] || [];
    if (state.deck === "function_words" && state.sub !== "all") {
      cards = cards.filter((c) => subOf(c) === state.sub);
    }
    return cards;
  };

  function buildQueue() {
    let cards = allCards();
    const q = state.search.trim().toLowerCase();
    if (q) {
      cards = cards.filter((c) =>
        c.plain.includes(q) ||
        (c.ru || "").toLowerCase().includes(q) ||
        (c.forms || []).some((f) => f.includes(q)));
      state.queue = cards;
    } else if (state.mode === "review") {
      // к сроку — первыми (самые просроченные и «трудные» ящики вперёд),
      // затем новые в частотном порядке; остальные ждут своего дня
      const day = today();
      const due = cards.filter((c) => isDue(c.n, day))
        .sort((a, b) => (getDue(a.n) - getDue(b.n)) || (getBox(a.n) - getBox(b.n)));
      const fresh = cards.filter((c) => getBox(c.n) === 0);
      state.queue = due.concat(fresh);
    } else {
      state.queue = cards.slice();
    }
    if (state.shuffle) {
      const a = state.queue.slice();
      for (let i = a.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [a[i], a[j]] = [a[j], a[i]];
      }
      state.queue = a;
    }
    state.idx = Math.min(state.idx, Math.max(0, state.queue.length - 1));
  }

  const esc = (s) => String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

  function frontBadges(c) {
    const b = [];
    if (c.tag) b.push(c.tag);
    if (c.grp) {
      b.push(POS_RU[c.pos] || c.pos);
      return b;
    }
    if (c.pos === "verb" && c.group) b.push(GROUPS[c.group]);
    if (c.pos === "noun") {
      const g = c.g === "f" ? "ж." : c.g === "m" ? "м." : null;
      const end = (c.plain.match(/(as|is|ys|ius|us|uo|a|ė)$/) || [])[0];
      if (g) b.push(g + (end ? ", -" + end : ""));
    }
    if (c.pos !== "verb" && c.pos !== "noun" && c.pos !== "adj")
      b.push(POS_RU[c.pos] || c.pos);
    if (c.gov) b.push(c.gov);
    return b;
  }

  function tenseTable(pres, past, fut) {
    const rows = PERSONS.map((p, i) => `
      <tr><td class="person">${p}</td>
        <td>${esc(pres[i])}</td><td>${esc(past[i])}</td><td>${esc(fut[i])}</td>
      </tr>`).join("");
    return `<table>
      <thead><tr><th></th><th>Esamasis</th><th>Būtasis</th><th>Būsimasis</th></tr></thead>
      <tbody>${rows}</tbody></table>`;
  }

  function backContent(c) {
    let html = "";
    if (c.grp) {
      const head = c.grp.head.some(Boolean)
        ? `<thead><tr>${c.grp.head.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead>`
        : "";
      const rows = c.grp.rows.map((r) =>
        `<tr>${r.map((cell, i) =>
          `<td${i === 0 ? ' class="person"' : ""}>${esc(cell)}</td>`).join("")}</tr>`
      ).join("");
      html = `<table>${head}<tbody>${rows}</tbody></table>`;
      if (c.en) html += `<div class="hint en-hint">англ.: ${esc(c.en)}</div>`;
      return html;
    }
    if (c.pos === "verb" && c.pres) {
      if (c.parts)
        html += `<div class="parts">${esc(c.parts[0])} — ${esc(c.parts[1])} — ${esc(c.parts[2])}</div>`;
      html += tenseTable(c.pres, c.past, c.fut);
      if (c.refl && c.refl.tenses) {
        html += `<details class="refl"><summary>${esc(c.refl.lt)}${c.refl.ru ? " — " + esc(c.refl.ru) : ""}</summary>` +
          tenseTable(c.refl.tenses.pres, c.refl.tenses.past, c.refl.tenses.fut) +
          `</details>`;
      } else if (c.refl) {
        html += `<div class="hint">возвр.: ${esc(c.refl.lt)}${c.refl.ru ? " — " + esc(c.refl.ru) : ""}</div>`;
      }
    } else if (c.pos === "noun" && c.cases) {
      const rows = CASE_ROWS.map(([k, label]) => `
        <tr><td class="person" title="${label}">${label.split(" ")[0]}</td>
          <td>${esc(c.cases.sg[k] || "—")}</td><td>${esc(c.cases.pl[k] || "—")}</td></tr>`).join("");
      html += `<table>
        <thead><tr><th></th><th>vienaskaita</th><th>daugiskaita</th></tr></thead>
        <tbody>${rows}</tbody></table>`;
      if (c.fem) html += `<div class="hint">ж. р.: ${esc(c.fem.lt)}</div>`;
    } else if (c.pos === "adj") {
      if (c.af) {
        html += `<table><thead><tr><th></th><th>vyriška</th><th>moteriška</th></tr></thead><tbody>
          <tr><td class="person">vns.</td><td>${esc(c.af.m_sg || c.lt)}</td><td>${esc(c.af.f_sg || "—")}</td></tr>
          <tr><td class="person">dgs.</td><td>${esc(c.af.m_pl || "—")}</td><td>${esc(c.af.f_pl || "—")}</td></tr>
        </tbody></table>`;
      }
      if (c.comp)
        html += `<div class="parts">${esc(c.plain)} → ${esc(c.comp)} → ${esc(c.sup)}</div>`;
    }
    if (!html) {
      html = `<div class="simpleback">${esc(c.ru || "")}</div>`;
      if (c.en) html += `<div class="hint">англ.: ${esc(c.en)}</div>`;
    } else if (c.en) {
      html += `<div class="hint en-hint">англ.: ${esc(c.en)}</div>`;
    }
    return html;
  }

  function renderCard() {
    const holder = document.getElementById("card-holder");
    const counter = document.getElementById("counter");
    const c = state.queue[state.idx];
    if (!c) {
      const msg = (!state.search.trim() && state.mode === "review")
        ? "🎉 На сегодня всё повторено.<br>Режим «Все» покажет карточки вне расписания."
        : "Ничего не найдено";
      holder.innerHTML = `<div class="empty">${msg}</div>`;
      counter.textContent = "0 / 0";
      updateStats();
      return;
    }
    counter.textContent = `${state.idx + 1} / ${state.queue.length}`;
    const badges = frontBadges(c)
      .map((b) => `<div class="badge">${esc(b)}</div>`).join("");
    const unv = c.ru_unverified
      ? `<span class="unv" title="перевод сгенерирован моделью">· непроверено</span>` : "";
    const fem = c.fem ? ` / ${esc(c.fem.lt)}` : "";
    const refl = c.refl ? ` / ${esc(c.refl.lt)}` : "";
    holder.innerHTML = `
      <div class="card-scene" id="scene">
        <div class="card">
          <div class="side front">
            <div class="inf">${esc(c.lt)}${fem}${refl}</div>
            ${c.ipa ? `<div class="ipa">${esc(c.ipa)}</div>` : ""}
            <div class="ru">${esc(c.ru || "—")}${unv}</div>
            <div class="badges">${badges}</div>
          </div>
          <div class="side back">
            <div class="inf">${esc(c.lt)} <span>— ${esc(c.ru || "")}</span></div>
            ${backContent(c)}
          </div>
        </div>
      </div>`;
    const scene = document.getElementById("scene");
    scene.addEventListener("click", (ev) => {
      if (ev.target.closest("details")) return;
      scene.classList.toggle("flipped");
    });
    updateStats();
  }

  function updateStats() {
    const cards = allCards();
    const day = today();
    let due = 0, fresh = 0, known = 0;
    for (const c of cards) {
      const b = getBox(c.n);
      if (b === 0) fresh++;
      else {
        if (getDue(c.n) <= day) due++;
        if (b >= KNOWN_BOX) known++;
      }
    }
    document.getElementById("stats").textContent =
      `повторить ${due} · новых ${fresh} · изучено ${known} · всего ${cards.length}`;
  }

  function grade(good) {
    const c = state.queue[state.idx];
    if (!c) return;
    const t = today();
    if (good) {
      // новый — через день; дальше интервал растёт с каждым ящиком
      const box = getBox(c.n);
      const next = box === 0 ? 2 : Math.min(box + 1, MAX_BOX);
      setSrs(c.n, next, t + BOX_DAYS[next]);
      saveProgress();
      state.queue.splice(state.idx, 1); // до следующего срока не показываем
      if (state.idx >= state.queue.length) state.idx = 0;
    } else {
      // «ещё раз»: короткий ящик, срок сегодня — и повтор через 8 карточек
      setSrs(c.n, 1, t);
      saveProgress();
      const [card] = state.queue.splice(state.idx, 1);
      state.queue.splice(Math.min(state.idx + 8, state.queue.length), 0, card);
    }
    renderCard();
  }

  function move(delta) {
    if (!state.queue.length) return;
    state.idx = (state.idx + delta + state.queue.length) % state.queue.length;
    renderCard();
  }

  function renderSubPills() {
    const holder = document.getElementById("subdecks");
    holder.innerHTML = "";
    if (state.deck !== "function_words") return;
    const cards = (window.DECKS || {}).function_words || [];
    for (const [key, label] of SUB_GROUPS) {
      const n = key === "all"
        ? cards.length
        : cards.filter((c) => subOf(c) === key).length;
      if (!n) continue;
      const btn = document.createElement("button");
      btn.className = "deck-pill sub-pill" + (key === state.sub ? " active" : "");
      btn.textContent = `${label} · ${n}`;
      btn.addEventListener("click", () => {
        state.sub = key;
        state.idx = 0;
        renderSubPills();
        buildQueue();
        renderCard();
      });
      holder.appendChild(btn);
    }
  }

  function selectDeck(deck) {
    state.deck = deck;
    state.sub = "all";
    state.idx = 0;
    document.querySelectorAll("#decks .deck-pill").forEach((el) =>
      el.classList.toggle("active", el.dataset.deck === deck));
    renderSubPills();
    buildQueue();
    renderCard();
  }

  function init() {
    const pills = document.getElementById("decks");
    const meta = window.DECKS_META || { decks: {} };
    for (const key of ["all", "verbs", "nouns", "adjectives", "function_words"]) {
      const btn = document.createElement("button");
      btn.className = "deck-pill" + (key === "all" ? " active" : "");
      btn.dataset.deck = key;
      const n = key === "all"
        ? Object.values(meta.decks).reduce((a, b) => a + b, 0)
        : meta.decks[key] || 0;
      btn.textContent = `${DECK_LABELS[key]} · ${n}`;
      btn.addEventListener("click", () => selectDeck(key));
      pills.appendChild(btn);
    }
    const searchEl = document.getElementById("search");
    if (searchEl) {
      searchEl.addEventListener("input", (e) => {
        state.search = e.target.value;
        state.idx = 0;
        buildQueue();
        renderCard();
      });
    }
    document.getElementById("shuffle").addEventListener("click", (e) => {
      state.shuffle = !state.shuffle;
      e.target.classList.toggle("active", state.shuffle);
      state.idx = 0;
      buildQueue();
      renderCard();
    });
    const modeBtn = document.getElementById("mode");
    modeBtn.classList.add("active");
    modeBtn.addEventListener("click", () => {
      state.mode = state.mode === "review" ? "all" : "review";
      modeBtn.textContent = state.mode === "review" ? "Повторение" : "Все";
      modeBtn.classList.toggle("active", state.mode === "review");
      state.idx = 0;
      buildQueue();
      renderCard();
    });
    document.getElementById("prev").addEventListener("click", () => move(-1));
    document.getElementById("next").addEventListener("click", () => move(1));
    document.getElementById("again").addEventListener("click", () => grade(false));
    document.getElementById("know").addEventListener("click", () => grade(true));
    document.addEventListener("keydown", (e) => {
      if (e.target.tagName === "INPUT") return;
      if (e.key === "ArrowLeft") move(-1);
      else if (e.key === "ArrowRight") move(1);
      else if (e.key === " ") {
        e.preventDefault();
        const s = document.getElementById("scene");
        if (s) s.classList.toggle("flipped");
      } else if (e.key === "1") grade(false);
      else if (e.key === "2") grade(true);
    });
    // свайпы
    let x0 = null;
    document.addEventListener("touchstart", (e) => { x0 = e.touches[0].clientX; });
    document.addEventListener("touchend", (e) => {
      if (x0 == null) return;
      const dx = e.changedTouches[0].clientX - x0;
      if (Math.abs(dx) > 60) move(dx < 0 ? 1 : -1);
      x0 = null;
    });
    buildQueue();
    renderCard();
  }

  document.addEventListener("DOMContentLoaded", init);
})();
