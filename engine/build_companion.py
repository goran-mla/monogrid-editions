"""Builds the static GitHub Pages Interactive Companion (docs/) for the entire
MonoGrid Editions Trilogy (Band I + Band II + Band III — 520 verified puzzles).

Features (100% static client-side JS, €0 hosting):
- Seamless volume tabs matching each book's real clothbound cover palette:
    Band I   (#1B3142 Prussian Indigo)  — 200 Loop & Bridges hints + playable 7x7 Loop
    Band II  (#1E3A30 Botanical Pine)   — 120 Nonogram hints + playable 10x10 Nonogram with motif reveal
    Band III (#4A1F28 Burgundy Oxblood) — 200 Skyscrapers/Star Battle/Tents hints + playable 7x7 Star Battle
- DE / EN language toggle
- Free 9-page E-Ink Device-Test PDF downloads for all 3 volumes (DE & EN)
- Polar.sh E-Ink Full Edition CTA
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path


def _extract_volume_payload(vol_json: Path, dist_dir: Path, samples_dir: Path, short_key: str) -> dict:
    vol = json.loads(vol_json.read_text(encoding="utf-8"))
    vid = vol["volume_id"]
    spec = vol["spec"]
    pub = vol["publisher"]

    for lang in ("de", "en"):
        src = dist_dir / f"{vid}_eink_sample_{lang}.pdf"
        if src.exists():
            shutil.copy2(src, samples_dir / f"monogrid_{short_key}_eink_test_{lang}.pdf")

    hints_index = {}
    for p in vol["puzzles"]:
        hints_index[str(p["number"])] = {
            "id": p["id"],
            "family": p["family"],
            "rows": p["rows"],
            "cols": p["cols"],
            "tier": p["tier"],
            "hints": [{"de": h["de"], "en": h["en"]} for h in p.get("hints", [])],
        }

    # Pick one charming playable sample puzzle for this volume
    sample = None
    if short_key == "vol01":
        p = next(x for x in vol["puzzles"] if x["family"] == "loop" and x["tier"] == 1)
        sample = {
            "kind": "loop",
            "number": p["number"],
            "rows": p["rows"],
            "cols": p["cols"],
            "clues": p["clues"],
            "solution_edges": p["solution_edges"],
        }
    elif short_key == "vol02":
        p = next(x for x in vol["puzzles"] if x["family"] == "nonogram" and x["tier"] == 1)
        sample = {
            "kind": "nonogram",
            "number": p["number"],
            "rows": p["rows"],
            "cols": p["cols"],
            "row_clues": p["row_clues"],
            "col_clues": p["col_clues"],
            "solution_grid": p["solution_grid"],
            "name_de": p["name_de"],
            "name_en": p["name_en"],
        }
    elif short_key == "vol03":
        p = next(x for x in vol["puzzles"] if x["family"] == "star_battle" and x["stars"] == 1)
        sample = {
            "kind": "star_battle",
            "number": p["number"],
            "rows": p["rows"],
            "cols": p["cols"],
            "stars": p["stars"],
            "regions": p["regions"],
            "solution_grid": p["solution_grid"],
        }

    return {
        "key": short_key,
        "volume_id": vid,
        "roman": spec.get("roman_number", "I"),
        "edition_hash": vol["edition_hash"],
        "count": len(vol["puzzles"]),
        "theme_bg": spec["cover_bg_hex"],
        "accent": spec["accent_hex"],
        "price_eink_eur": spec["pricing"]["polar_eink_eur"],
        "polar_url": pub["brand"]["polar_checkout_url"],
        "title_de": spec["titles"]["de"]["title"],
        "title_en": spec["titles"]["en"]["title"],
        "sub_de": spec["titles"]["de"]["cover_sub"],
        "sub_en": spec["titles"]["en"]["cover_sub"],
        "sample": sample,
        "hints_index": hints_index,
    }


def build_trilogy_companion(docs_dir: Path) -> None:
    docs_dir.mkdir(parents=True, exist_ok=True)
    samples_dir = docs_dir / "samples"
    samples_dir.mkdir(parents=True, exist_ok=True)

    sources = [
        ("vol01", Path("build/vol01_loop_bridges.json"), Path("dist/vol01")),
        ("vol02", Path("build/vol02_nonograms.json"), Path("dist/vol02")),
        ("vol03", Path("build/vol03_pure_deduction.json"), Path("dist/vol03")),
    ]

    volumes: dict[str, dict] = {}
    for key, jpath, ddir in sources:
        if jpath.exists():
            volumes[key] = _extract_volume_payload(jpath, ddir, samples_dir, key)

    payload = {
        "imprint": "MonoGrid Editions",
        "volumes": volumes,
    }
    (docs_dir / "data.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    html = """<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>MonoGrid Editions — Interaktiver Logik-Begleiter (Band I–III)</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Serif:ital,wght@0,500;0,600;0,700;1,400;1,600&display=swap" rel="stylesheet">
  <style>
    :root {
      --paper: #f5efe2; --card: #fbf8f1; --theme: #1b3142; --theme-deep: #132431;
      --brass: #b5893d; --ink: #22252a; --muted: #5f6368; --rule: #d8d0be;
      --ok: #1f6b3b; --err: #9c2f24;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0; background: var(--paper); color: var(--ink);
      font-family: 'IBM Plex Sans', system-ui, sans-serif; line-height: 1.55;
      transition: background 0.2s ease;
    }
    .jacket-bar {
      background: var(--theme); color: var(--paper);
      border-bottom: 2px solid var(--brass);
      transition: background 0.25s ease;
    }
    .jacket-inner {
      max-width: 980px; margin: 0 auto; padding: 16px 22px;
      display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px;
    }
    .brand { font-size: 12px; letter-spacing: 2.6px; font-weight: 600; color: var(--paper); }
    .brand span { color: var(--brass); margin-left: 8px; }
    .lang-toggle button {
      background: transparent; color: #d0c8b8; border: 1px solid rgba(181,137,61,0.55);
      padding: 5px 12px; cursor: pointer; font-size: 12px; font-family: inherit; font-weight: 500;
    }
    .lang-toggle button.active { background: var(--paper); color: var(--theme); border-color: var(--paper); font-weight: 600; }
    .vol-tabs {
      max-width: 980px; margin: 22px auto 0; padding: 0 22px;
      display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px;
    }
    .vol-tab {
      background: var(--card); border: 1px solid var(--rule); padding: 12px 16px;
      text-align: left; cursor: pointer; font-family: inherit; transition: all 0.2s ease;
      border-top: 4px solid var(--tab-col, #1b3142);
    }
    .vol-tab .t-eyebrow { font-size: 10.5px; letter-spacing: 1.8px; text-transform: uppercase; color: var(--brass); font-weight: 600; }
    .vol-tab .t-name { font-family: 'IBM Plex Serif', Georgia, serif; font-size: 15.5px; font-weight: 700; color: var(--ink); margin-top: 2px; }
    .vol-tab .t-sub { font-size: 12px; color: var(--muted); margin-top: 2px; }
    .vol-tab.active {
      background: var(--tab-col, #1b3142); border-color: var(--tab-col, #1b3142); color: var(--paper);
      box-shadow: 0 4px 14px rgba(0,0,0,0.12);
    }
    .vol-tab.active .t-name { color: var(--paper); }
    .vol-tab.active .t-sub { color: #dcd5c6; }
    .wrap { max-width: 980px; margin: 0 auto; padding: 26px 22px 64px; }
    .hero { text-align: center; max-width: 700px; margin: 0 auto 28px; }
    .hero h1 {
      font-family: 'IBM Plex Serif', Georgia, serif; font-size: clamp(26px, 4vw, 36px);
      color: var(--theme); margin: 0 0 6px; font-weight: 700; line-height: 1.2;
    }
    .hero .rule-orn { width: 96px; height: 2px; background: var(--brass); margin: 12px auto; }
    .hero p { color: var(--muted); margin: 0; font-size: 14.5px; }
    .grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 22px; margin-bottom: 26px; }
    .card {
      background: var(--card); border: 1px solid var(--rule); padding: 24px;
      box-shadow: 0 2px 12px rgba(0,0,0,0.04);
    }
    .eyebrow {
      font-size: 11px; letter-spacing: 1.8px; color: var(--brass); font-weight: 600;
      text-transform: uppercase; display: block; margin-bottom: 6px;
    }
    .card h2 {
      font-family: 'IBM Plex Serif', Georgia, serif; color: var(--theme);
      margin: 0 0 8px; font-size: 19.5px; font-weight: 600;
    }
    .input-row { display: flex; gap: 8px; margin: 15px 0 12px; flex-wrap: wrap; }
    input[type="number"] {
      background: #fff; color: var(--theme); border: 1px solid var(--rule);
      font-family: 'IBM Plex Serif', serif; font-size: 16px; font-weight: 600;
      padding: 9px 12px; width: 110px;
    }
    .btn {
      background: var(--theme); color: var(--paper); border: 1px solid var(--theme);
      padding: 9px 15px; font-size: 13px; font-weight: 500; font-family: inherit;
      cursor: pointer; text-decoration: none; display: inline-flex; align-items: center; gap: 6px;
    }
    .btn:hover { opacity: 0.92; }
    .btn.brass { background: var(--brass); border-color: var(--brass); color: #fff; }
    .btn.ghost { background: transparent; color: var(--theme); border: 1px solid var(--rule); }
    .btn.ghost:hover { border-color: var(--theme); }
    .hint-meta { font-family: 'IBM Plex Serif', serif; font-style: italic; font-size: 13px; color: var(--muted); margin-bottom: 8px; }
    .hint-box {
      background: #fff; border-left: 2.5px solid var(--brass); border-top: 1px solid #ece5d5;
      border-right: 1px solid #ece5d5; border-bottom: 1px solid #ece5d5;
      padding: 11px 14px; margin-top: 9px; font-size: 14px;
    }
    .hint-step { font-size: 11px; letter-spacing: 1px; color: var(--brass); font-weight: 600; margin-bottom: 3px; }
    .board-wrap {
      background: #fff; padding: 14px; display: flex; justify-content: center;
      margin: 14px 0; border: 1px solid var(--rule); overflow-x: auto;
    }
    .status-msg { font-family: 'IBM Plex Serif', serif; font-style: italic; font-size: 14px; min-height: 22px; margin-top: 10px; }
    .status-ok { color: var(--ok); }
    .status-err { color: var(--err); }
    .cta-panel {
      background: var(--theme); color: var(--paper); border: 1px solid var(--brass);
      padding: 26px 28px; display: flex; justify-content: space-between; align-items: center;
      flex-wrap: wrap; gap: 18px; transition: background 0.25s ease;
    }
    .cta-panel h2 { font-family: 'IBM Plex Serif', serif; margin: 0 0 6px; font-size: 20px; color: var(--paper); }
    .cta-panel p { color: #dcd5c6; margin: 0; font-size: 14px; max-width: 540px; }
    .cta-panel .btn.ghost { color: var(--paper); border-color: rgba(245,239,226,0.45); }
    footer {
      margin-top: 38px; padding-top: 16px; border-top: 1px solid var(--rule);
      font-family: 'IBM Plex Serif', serif; font-style: italic; font-size: 12.5px; color: var(--muted);
      display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px;
    }
  </style>
</head>
<body>
  <div class="jacket-bar">
    <div class="jacket-inner">
      <div class="brand">MONOGRID EDITIONS <span id="topBandLabel">· BAND I–III</span></div>
      <div class="lang-toggle">
        <button id="btnDe" class="active" onclick="setLang('de')">Deutsch</button>
        <button id="btnEn" onclick="setLang('en')">English</button>
      </div>
    </div>
  </div>

  <div class="vol-tabs" id="volTabs"></div>

  <div class="wrap">
    <div class="hero">
      <h1 id="volHeading">MonoGrid Editions</h1>
      <div class="rule-orn"></div>
      <p id="volSub"></p>
    </div>

    <div class="grid-2">
      <section class="card">
        <span class="eyebrow" data-de="Buch-Begleiter (QR)" data-en="Book Companion (QR)">Buch-Begleiter (QR)</span>
        <h2 id="hintHeading">Hinweisgeber</h2>
        <p style="color:var(--muted);font-size:13.5px;margin:0;" data-de="Geben Sie die Aufgabennummer aus Ihrem Buch ein. Jeder Klick zeigt genau einen logischen Schritt ohne Spoiler." data-en="Enter the puzzle number from your book. Each click reveals one deductive step without spoilers.">Geben Sie die Aufgabennummer aus Ihrem Buch ein. Jeder Klick zeigt genau einen logischen Schritt ohne Spoiler.</p>
        <div class="input-row">
          <input id="puzzleNum" type="number" min="1" max="200" value="1">
          <button class="btn" onclick="nextHint()" data-de="Nächster Schritt" data-en="Next Logical Step">Nächster Schritt</button>
          <button class="btn ghost" onclick="resetHints()" data-de="Zurücksetzen" data-en="Reset">Zurücksetzen</button>
        </div>
        <div id="puzzleMeta" class="hint-meta"></div>
        <div id="hintsList"></div>
      </section>

      <section class="card">
        <span class="eyebrow" data-de="Leseprobe zum Ausprobieren" data-en="Live Interactive Sample">Leseprobe zum Ausprobieren</span>
        <h2 id="sampleTitle">Beispielaufgabe</h2>
        <p id="sampleInstr" style="color:var(--muted);font-size:13.5px;margin:0;"></p>
        <div class="board-wrap" id="sampleBoard"></div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="btn" onclick="checkSample()" data-de="Lösung prüfen" data-en="Check Solution">Lösung prüfen</button>
          <button class="btn ghost" onclick="clearSample()" data-de="Leeren" data-en="Clear">Leeren</button>
        </div>
        <div id="sampleStatus" class="status-msg"></div>
      </section>
    </div>

    <section class="cta-panel">
      <div>
        <span class="eyebrow" style="color:var(--brass);">E-Ink Edition · reMarkable · Kindle Scribe · Supernote</span>
        <h2 id="ctaTitle">Verlinktes E-Ink-Buch (DE + EN)</h2>
        <p data-de="Direkte 1-Klick-Navigation zwischen Inhaltsverzeichnis, Aufgabe und Lösung. Laden Sie vorab kostenlos unsere 9-Seiten-Testdatei für Ihren Stift herunter." data-en="Effortless 1-tap navigation between Contents, Puzzle, and Solution with stylus-friendly margins. Download the free 9-page device-test PDF first.">Direkte 1-Klick-Navigation zwischen Inhaltsverzeichnis, Aufgabe und Lösung. Laden Sie vorab kostenlos unsere 9-Seiten-Testdatei für Ihren Stift herunter.</p>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;">
        <a id="samplePdfLink" class="btn ghost" href="#" download data-de="Kostenloser E-Ink-Test (PDF)" data-en="Free E-Ink Test PDF">Kostenloser E-Ink-Test (PDF)</a>
        <a id="polarLink" class="btn brass" href="#" target="_blank" rel="noopener">E-Ink-Ausgabe (6,90 €)</a>
      </div>
    </section>

    <footer>
      <span id="footerHash">MonoGrid Editions</span>
      <span data-de="Eindeutig lösbar · Ohne Raten · Goran Mladenović s.p., Celje" data-en="Unique Solutions · Zero Guessing · Goran Mladenović s.p., Celje">Eindeutig lösbar · Ohne Raten · Goran Mladenović s.p., Celje</span>
    </footer>
  </div>

  <script>
    let DATA = null;
    let LANG = 'de';
    let CUR_VOL = 'vol01';
    let currentPid = '1';
    let shownHints = 0;
    let boardState = {}; // generic cell/edge state per active volume

    const FAM_NAMES = {
      loop: { de: 'Rundweg', en: 'Loop Logic' },
      bridges: { de: 'Brückenrätsel', en: 'Bridges Logic' },
      nonogram: { de: 'Nonogramm', en: 'Nonogram' },
      skyscrapers: { de: 'Hochhäuser', en: 'Skyscrapers' },
      star_battle: { de: 'Sternenschlacht', en: 'Star Battle' },
      tents: { de: 'Zeltlager', en: 'Tents & Trees' }
    };

    async function init() {
      const res = await fetch('data.json');
      DATA = await res.json();
      const params = new URLSearchParams(window.location.search);
      const qv = (params.get('vol') || '').toLowerCase();
      if (qv.includes('02') || qv.includes('nono')) CUR_VOL = 'vol02';
      else if (qv.includes('03') || qv.includes('deduc')) CUR_VOL = 'vol03';
      else CUR_VOL = 'vol01';
      renderTabs();
      selectVol(CUR_VOL);
    }

    function renderTabs() {
      const box = document.getElementById('volTabs');
      box.innerHTML = '';
      for (const key of ['vol01', 'vol02', 'vol03']) {
        const v = DATA.volumes[key];
        if (!v) continue;
        const btn = document.createElement('button');
        btn.className = 'vol-tab' + (key === CUR_VOL ? ' active' : '');
        btn.style.setProperty('--tab-col', v.theme_bg);
        btn.onclick = () => selectVol(key);
        const bandLbl = LANG === 'de' ? `BAND ${v.roman}` : `VOL. ${v.roman}`;
        btn.innerHTML = `<div class="t-eyebrow">${bandLbl} · ${v.count} ${LANG==='de'?'Aufgaben':'Puzzles'}</div>
                         <div class="t-name">${LANG==='de'?v.title_de:v.title_en}</div>
                         <div class="t-sub">${LANG==='de'?v.sub_de:v.sub_en}</div>`;
        box.appendChild(btn);
      }
    }

    function selectVol(key) {
      CUR_VOL = key;
      const v = DATA.volumes[key];
      document.documentElement.style.setProperty('--theme', v.theme_bg);
      boardState = {};
      currentPid = '1';
      shownHints = 0;
      const inp = document.getElementById('puzzleNum');
      inp.max = v.count;
      inp.value = '1';
      document.getElementById('sampleStatus').textContent = '';
      renderTabs();
      refreshView();
    }

    function setLang(l) {
      LANG = l;
      document.documentElement.lang = l;
      document.getElementById('btnDe').classList.toggle('active', l === 'de');
      document.getElementById('btnEn').classList.toggle('active', l === 'en');
      document.querySelectorAll('[data-de]').forEach(el => {
        el.textContent = el.getAttribute('data-' + l);
      });
      renderTabs();
      refreshView();
    }

    function refreshView() {
      if (!DATA) return;
      const v = DATA.volumes[CUR_VOL];
      const nr = LANG === 'de' ? 'Nr.' : 'No.';
      document.getElementById('topBandLabel').textContent = LANG === 'de' ? `· BAND ${v.roman}` : `· VOL. ${v.roman}`;
      document.getElementById('volHeading').textContent = LANG === 'de' ? v.title_de : v.title_en;
      document.getElementById('volSub').textContent = LANG === 'de' ? v.sub_de : v.sub_en;
      document.getElementById('hintHeading').textContent =
        LANG === 'de' ? `Hinweisgeber (${nr} 001–${v.count})` : `Step-by-Step Hints (${nr} 001–${v.count})`;
      document.getElementById('ctaTitle').textContent =
        LANG === 'de' ? `Alle ${v.count} Rätsel (Band ${v.roman}) als E-Ink-PDF` : `All ${v.count} Puzzles (Vol. ${v.roman}) as Hyperlinked E-Ink PDF`;
      document.getElementById('samplePdfLink').href = `samples/monogrid_${CUR_VOL}_eink_test_${LANG}.pdf`;
      document.getElementById('polarLink').href = v.polar_url;
      document.getElementById('polarLink').textContent =
        LANG === 'de' ? `E-Ink-Ausgabe (${v.price_eink_eur.toFixed(2).replace('.', ',')} €)` : `Full E-Ink Edition (€${v.price_eink_eur.toFixed(2)})`;
      document.getElementById('footerHash').textContent = `MonoGrid Editions · ${LANG==='de'?'Band':'Vol.'} ${v.roman} · Edition ${v.edition_hash}`;
      renderHints();
      renderSampleBoard();
    }

    function updatePuzzleMeta() {
      const v = DATA.volumes[CUR_VOL];
      const num = String(Math.max(1, Math.min(v.count, parseInt(document.getElementById('puzzleNum').value || '1', 10))));
      if (num !== currentPid) { currentPid = num; shownHints = 0; }
      renderHints();
    }
    document.getElementById('puzzleNum').addEventListener('change', updatePuzzleMeta);

    function nextHint() {
      updatePuzzleMeta();
      const item = DATA.volumes[CUR_VOL].hints_index[currentPid];
      if (!item) return;
      if (shownHints < item.hints.length) shownHints++;
      renderHints();
    }
    function resetHints() { shownHints = 0; renderHints(); }

    function renderHints() {
      const v = DATA.volumes[CUR_VOL];
      const item = v.hints_index[currentPid];
      if (!item) return;
      const fam = (FAM_NAMES[item.family] || {de:item.family, en:item.family})[LANG];
      const nr = LANG === 'de' ? 'Nr.' : 'No.';
      document.getElementById('puzzleMeta').textContent =
        `${nr} ${currentPid.padStart(3,'0')} · ${fam} · ${item.rows}×${item.cols} · ${LANG === 'de' ? 'Stufe' : 'Level'} ${item.tier} · ${shownHints}/${item.hints.length} ${LANG === 'de' ? 'Hinweise' : 'hints'}`;
      const list = document.getElementById('hintsList');
      list.innerHTML = '';
      for (let i = 0; i < shownHints; i++) {
        const h = item.hints[i];
        const div = document.createElement('div');
        div.className = 'hint-box';
        div.innerHTML = `<div class="hint-step">${LANG === 'de' ? 'SCHRITT' : 'STEP'} ${i+1}</div><div>${h[LANG]}</div>`;
        list.appendChild(div);
      }
    }

    function renderSampleBoard() {
      const v = DATA.volumes[CUR_VOL];
      const s = v.sample;
      const nr = LANG === 'de' ? 'Nr.' : 'No.';
      const ink = v.theme_bg;
      if (s.kind === 'loop') {
        document.getElementById('sampleTitle').textContent = `${FAM_NAMES.loop[LANG]} ${nr} ${String(s.number).padStart(3,'0')} (${s.rows}×${s.cols})`;
        document.getElementById('sampleInstr').textContent = LANG==='de'
          ? 'Klicken Sie auf Kanten: 1× = Linie, 2× = × (leer), 3× = löschen.'
          : 'Click edges between dots: 1× = line, 2× = × (empty), 3× = clear.';
        renderLoopSVG(s, ink);
      } else if (s.kind === 'nonogram') {
        document.getElementById('sampleTitle').textContent = `${FAM_NAMES.nonogram[LANG]} ${nr} ${String(s.number).padStart(3,'0')} (${s.rows}×${s.cols})`;
        document.getElementById('sampleInstr').textContent = LANG==='de'
          ? 'Klicken Sie auf Kästchen: 1× = füllen, 2× = × (leer), 3× = löschen. Entdecken Sie das versteckte Motiv!'
          : 'Click cells: 1× = fill, 2× = × (empty), 3× = clear. Reveal the hidden picture!';
        renderNonogramSVG(s, ink);
      } else if (s.kind === 'star_battle') {
        document.getElementById('sampleTitle').textContent = `${FAM_NAMES.star_battle[LANG]} ${nr} ${String(s.number).padStart(3,'0')} (${s.rows}×${s.cols})`;
        document.getElementById('sampleInstr').textContent = LANG==='de'
          ? 'Genau 1 Stern pro Zeile, Spalte & Gebiet (Sterne berühren sich nie, auch nicht diagonal). 1× = ★, 2× = ×.'
          : 'Place 1 star per row, column & bold region (stars never touch, even diagonally). 1× = ★, 2× = ×.';
        renderStarBattleSVG(s, ink);
      }
    }

    function toggleState(k) {
      boardState[k] = ((boardState[k] || 0) + 1) % 3;
      renderSampleBoard();
    }

    function renderLoopSVG(p, ink) {
      const R = p.rows, C = p.cols, cell = 36, pad = 16;
      const W = C*cell + pad*2, H = R*cell + pad*2, numH = (R+1)*C;
      let svg = `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" style="max-width:100%;height:auto;user-select:none;">`;
      for (let r=0; r<=R; r++) for (let c=0; c<C; c++) {
        const eid = r*C + c, x1 = pad+c*cell, y1 = pad+r*cell, x2 = x1+cell, st = boardState[eid]||0;
        svg += `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y1}" stroke="#d5cebe" stroke-width="1" stroke-dasharray="2,3"/>`;
        if (st===1) svg += `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y1}" stroke="${ink}" stroke-width="4" stroke-linecap="round"/>`;
        if (st===2) { const mx=(x1+x2)/2; svg += `<line x1="${mx-4}" y1="${y1-4}" x2="${mx+4}" y2="${y1+4}" stroke="#b5893d" stroke-width="1.8"/><line x1="${mx+4}" y1="${y1-4}" x2="${mx-4}" y2="${y1+4}" stroke="#b5893d" stroke-width="1.8"/>`; }
        svg += `<rect x="${x1+4}" y="${y1-9}" width="${cell-8}" height="18" fill="transparent" style="cursor:pointer" onclick="toggleState(${eid})"/>`;
      }
      for (let r=0; r<R; r++) for (let c=0; c<=C; c++) {
        const eid = numH + r*(C+1) + c, x1 = pad+c*cell, y1 = pad+r*cell, y2 = y1+cell, st = boardState[eid]||0;
        svg += `<line x1="${x1}" y1="${y1}" x2="${x1}" y2="${y2}" stroke="#d5cebe" stroke-width="1" stroke-dasharray="2,3"/>`;
        if (st===1) svg += `<line x1="${x1}" y1="${y1}" x2="${x1}" y2="${y2}" stroke="${ink}" stroke-width="4" stroke-linecap="round"/>`;
        if (st===2) { const my=(y1+y2)/2; svg += `<line x1="${x1-4}" y1="${my-4}" x2="${x1+4}" y2="${my+4}" stroke="#b5893d" stroke-width="1.8"/><line x1="${x1+4}" y1="${my-4}" x2="${x1-4}" y2="${my+4}" stroke="#b5893d" stroke-width="1.8"/>`; }
        svg += `<rect x="${x1-9}" y="${y1+4}" width="18" height="${cell-8}" fill="transparent" style="cursor:pointer" onclick="toggleState(${eid})"/>`;
      }
      for (let r=0; r<=R; r++) for (let c=0; c<=C; c++) svg += `<circle cx="${pad+c*cell}" cy="${pad+r*cell}" r="3" fill="${ink}"/>`;
      for (let r=0; r<R; r++) for (let c=0; c<C; c++) if (p.clues[r][c]!==null)
        svg += `<text x="${pad+(c+0.5)*cell}" y="${pad+(r+0.5)*cell+6}" text-anchor="middle" font-family="IBM Plex Sans,sans-serif" font-weight="600" font-size="18" fill="${ink}" pointer-events="none">${p.clues[r][c]}</text>`;
      svg += `</svg>`;
      document.getElementById('sampleBoard').innerHTML = svg;
    }

    function renderNonogramSVG(p, ink) {
      const R = p.rows, C = p.cols, cell = 24;
      const maxR = Math.max(...p.row_clues.map(a => a.length));
      const maxC = Math.max(...p.col_clues.map(a => a.length));
      const ox = maxR * 17 + 12, oy = maxC * 17 + 12;
      const W = ox + C*cell + 10, H = oy + R*cell + 10;
      let svg = `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" style="max-width:100%;height:auto;user-select:none;">`;
      // Row & col clue headers
      for (let r=0; r<R; r++) {
        const cl = p.row_clues[r];
        cl.forEach((n, idx) => {
          const x = ox - (cl.length - idx)*16 + 4, y = oy + (r+0.7)*cell;
          svg += `<text x="${x}" y="${y}" text-anchor="middle" font-family="IBM Plex Sans,sans-serif" font-weight="600" font-size="12" fill="${ink}">${n}</text>`;
        });
      }
      for (let c=0; c<C; c++) {
        const cl = p.col_clues[c];
        cl.forEach((n, idx) => {
          const x = ox + (c+0.5)*cell, y = oy - (cl.length - idx)*16 + 10;
          svg += `<text x="${x}" y="${y}" text-anchor="middle" font-family="IBM Plex Sans,sans-serif" font-weight="600" font-size="12" fill="${ink}">${n}</text>`;
        });
      }
      for (let r=0; r<R; r++) for (let c=0; c<C; c++) {
        const k = `${r}_${c}`, st = boardState[k]||0;
        const x = ox + c*cell, y = oy + r*cell;
        svg += `<rect x="${x}" y="${y}" width="${cell}" height="${cell}" fill="${st===1?ink:'#ffffff'}" stroke="#c8c2b6" stroke-width="0.7" style="cursor:pointer" onclick="toggleState('${k}')"/>`;
        if (st===2) svg += `<line x1="${x+6}" y1="${y+6}" x2="${x+cell-6}" y2="${y+cell-6}" stroke="#b5893d" stroke-width="1.6" pointer-events="none"/><line x1="${x+cell-6}" y1="${y+6}" x2="${x+6}" y2="${y+cell-6}" stroke="#b5893d" stroke-width="1.6" pointer-events="none"/>`;
      }
      // 5x5 major bold lines + outer border
      for (let r=0; r<=R; r+=5) svg += `<line x1="${ox}" y1="${oy+r*cell}" x2="${ox+C*cell}" y2="${oy+r*cell}" stroke="${ink}" stroke-width="2"/>`;
      for (let c=0; c<=C; c+=5) svg += `<line x1="${ox+c*cell}" y1="${oy}" x2="${ox+c*cell}" y2="${oy+R*cell}" stroke="${ink}" stroke-width="2"/>`;
      svg += `</svg>`;
      document.getElementById('sampleBoard').innerHTML = svg;
    }

    function renderStarBattleSVG(p, ink) {
      const R = p.rows, C = p.cols, cell = 38, pad = 12;
      const W = C*cell + pad*2, H = R*cell + pad*2;
      let svg = `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" style="max-width:100%;height:auto;user-select:none;">`;
      for (let r=0; r<R; r++) for (let c=0; c<C; c++) {
        const k = `${r}_${c}`, st = boardState[k]||0, x = pad+c*cell, y = pad+r*cell;
        svg += `<rect x="${x}" y="${y}" width="${cell}" height="${cell}" fill="#ffffff" stroke="#d5cebe" stroke-width="0.8" style="cursor:pointer" onclick="toggleState('${k}')"/>`;
        if (st===1) svg += `<text x="${x+cell/2}" y="${y+cell/2+8}" text-anchor="middle" font-size="22" fill="${ink}" pointer-events="none">★</text>`;
        if (st===2) svg += `<line x1="${x+12}" y1="${y+12}" x2="${x+cell-12}" y2="${y+cell-12}" stroke="#b5893d" stroke-width="1.8" pointer-events="none"/><line x1="${x+cell-12}" y1="${y+12}" x2="${x+12}" y2="${y+cell-12}" stroke="#b5893d" stroke-width="1.8" pointer-events="none"/>`;
      }
      // Bold region borders
      for (let r=0; r<R; r++) for (let c=0; c<C; c++) {
        const x = pad+c*cell, y = pad+r*cell, reg = p.regions[r][c];
        if (r===0 || p.regions[r-1][c]!==reg) svg += `<line x1="${x}" y1="${y}" x2="${x+cell}" y2="${y}" stroke="${ink}" stroke-width="2.6" stroke-linecap="square"/>`;
        if (r===R-1) svg += `<line x1="${x}" y1="${y+cell}" x2="${x+cell}" y2="${y+cell}" stroke="${ink}" stroke-width="2.6" stroke-linecap="square"/>`;
        if (c===0 || p.regions[r][c-1]!==reg) svg += `<line x1="${x}" y1="${y}" x2="${x}" y2="${y+cell}" stroke="${ink}" stroke-width="2.6" stroke-linecap="square"/>`;
        if (c===C-1) svg += `<line x1="${x+cell}" y1="${y}" x2="${x+cell}" y2="${y+cell}" stroke="${ink}" stroke-width="2.6" stroke-linecap="square"/>`;
      }
      svg += `</svg>`;
      document.getElementById('sampleBoard').innerHTML = svg;
    }

    function clearSample() {
      boardState = {};
      document.getElementById('sampleStatus').textContent = '';
      renderSampleBoard();
    }

    function checkSample() {
      const s = DATA.volumes[CUR_VOL].sample;
      const el = document.getElementById('sampleStatus');
      let ok = false;
      if (s.kind === 'loop') {
        const drawn = Object.entries(boardState).filter(([,v]) => v===1).map(([k]) => Number(k)).sort((a,b)=>a-b);
        ok = drawn.length === s.solution_edges.length && drawn.every((v,i)=>v===s.solution_edges[i]);
      } else {
        ok = true;
        for (let r=0; r<s.rows; r++) for (let c=0; c<s.cols; c++) {
          const want = s.solution_grid[r][c] ? 1 : 0;
          const got = (boardState[`${r}_${c}`] === 1) ? 1 : 0;
          if (want !== got) ok = false;
        }
      }
      if (ok) {
        el.className = 'status-msg status-ok';
        if (s.kind === 'nonogram') {
          const m = LANG==='de' ? s.name_de : s.name_en;
          el.textContent = LANG==='de' ? `✓ Perfekt gelöst! Das Motiv ist: „${m}“.` : `✓ Solved! Hidden picture revealed: "${m}".`;
        } else {
          el.textContent = LANG==='de' ? '✓ Perfekt gelöst! Eindeutige Lösung bestätigt.' : '✓ Solved cleanly! Exact unique solution verified.';
        }
      } else {
        el.className = 'status-msg status-err';
        el.textContent = LANG==='de'
          ? 'Noch nicht ganz vollständig – nutzen Sie links den Hinweisgeber für den nächsten Schritt.'
          : 'Not quite there yet—use the Step-by-Step Hints on the left for your next move.';
      }
    }

    init();
  </script>
</body>
</html>
"""
    (docs_dir / "index.html").write_text(html, encoding="utf-8")
    print(f"Built full 3-volume interactive companion ({len(volumes)} volumes) in {docs_dir}/")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs-dir", type=Path, default=Path("docs"))
    args = ap.parse_args()
    build_trilogy_companion(args.docs_dir)


if __name__ == "__main__":
    main()
