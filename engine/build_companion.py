"""Builds the static GitHub Pages Interactive Companion (docs/) in matching
European bookstore art direction (Warm Book Cream + Deep Prussian Indigo + Brass).
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path


def build_companion(volume_json: Path, dist_dir: Path, docs_dir: Path) -> None:
    volume = json.loads(volume_json.read_text(encoding="utf-8"))
    vid = volume["volume_id"]
    pub = volume["publisher"]
    spec = volume["spec"]

    docs_dir.mkdir(parents=True, exist_ok=True)
    samples_dir = docs_dir / "samples"
    samples_dir.mkdir(parents=True, exist_ok=True)

    for lang in ("de", "en"):
        src = dist_dir / f"{vid}_eink_sample_{lang}.pdf"
        if src.exists():
            shutil.copy2(src, samples_dir / f"monogrid_vol01_eink_test_{lang}.pdf")

    sample_loop = next(p for p in volume["puzzles"] if p["family"] == "loop" and p["tier"] == 1)
    sample_bridges = next(p for p in volume["puzzles"] if p["family"] == "bridges" and p["tier"] == 1)

    hints_index = {}
    for p in volume["puzzles"]:
        hints_index[str(p["number"])] = {
            "id": p["id"],
            "family": p["family"],
            "rows": p["rows"],
            "cols": p["cols"],
            "tier": p["tier"],
            "score": p["difficulty_score"],
            "hints": [{"rule": h["rule"], "de": h["de"], "en": h["en"]} for h in p["hints"]],
        }

    companion_data = {
        "imprint": pub["brand"]["imprint_name"],
        "edition_hash": volume["edition_hash"],
        "polar_url": pub["brand"]["polar_checkout_url"],
        "price_eink_eur": spec["pricing"]["polar_eink_eur"],
        "sample_loop": {
            "id": sample_loop["id"],
            "number": sample_loop["number"],
            "rows": sample_loop["rows"],
            "cols": sample_loop["cols"],
            "clues": sample_loop["clues"],
            "solution_edges": sample_loop["solution_edges"],
            "hints": sample_loop["hints"],
        },
        "sample_bridges": {
            "id": sample_bridges["id"],
            "number": sample_bridges["number"],
            "rows": sample_bridges["rows"],
            "cols": sample_bridges["cols"],
            "islands": sample_bridges["islands"],
            "solution_bridges": sample_bridges["solution_bridges"],
            "hints": sample_bridges["hints"],
        },
        "hints_index": hints_index,
    }
    (docs_dir / "data.json").write_text(json.dumps(companion_data, ensure_ascii=False), encoding="utf-8")

    html = """<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>MonoGrid Editions — Band I · Begleiter &amp; Hinweisgeber</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Serif:ital,wght@0,500;0,600;0,700;1,400;1,600&display=swap" rel="stylesheet">
  <style>
    :root {
      --paper: #f5efe2; --card: #fbf8f1; --navy: #1b3142; --navy-deep: #132431;
      --brass: #b5893d; --ink: #22252a; --muted: #5f6368; --rule: #d8d0be;
      --ok: #1f6b3b; --err: #9c2f24;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0; background: var(--paper); color: var(--ink);
      font-family: 'IBM Plex Sans', system-ui, sans-serif; line-height: 1.55;
    }
    .jacket-bar {
      background: var(--navy); color: var(--paper);
      border-bottom: 2px solid var(--brass);
    }
    .jacket-inner {
      max-width: 960px; margin: 0 auto; padding: 18px 22px;
      display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px;
    }
    .brand {
      font-size: 12px; letter-spacing: 2.6px; font-weight: 600; color: var(--paper);
    }
    .brand span { color: var(--brass); margin-left: 8px; }
    .lang-toggle button {
      background: transparent; color: #c7c0b0; border: 1px solid rgba(181,137,61,0.5);
      padding: 5px 12px; cursor: pointer; font-size: 12px; font-family: inherit; font-weight: 500;
    }
    .lang-toggle button.active { background: var(--paper); color: var(--navy); border-color: var(--paper); font-weight: 600; }
    .wrap { max-width: 960px; margin: 0 auto; padding: 34px 22px 64px; }
    .hero { text-align: center; max-width: 680px; margin: 0 auto 34px; }
    .hero h1 {
      font-family: 'IBM Plex Serif', Georgia, serif; font-size: clamp(28px, 4.2vw, 40px);
      color: var(--navy); margin: 0 0 8px; font-weight: 700; line-height: 1.18;
    }
    .hero .rule-orn { width: 96px; height: 2px; background: var(--brass); margin: 14px auto; }
    .hero p { color: var(--muted); margin: 0; font-size: 15px; }
    .grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(310px, 1fr)); gap: 22px; margin-bottom: 28px; }
    .card {
      background: var(--card); border: 1px solid var(--rule); padding: 24px;
      box-shadow: 0 2px 12px rgba(27,49,66,0.04);
    }
    .eyebrow {
      font-size: 11px; letter-spacing: 1.8px; color: var(--brass); font-weight: 600;
      text-transform: uppercase; display: block; margin-bottom: 6px;
    }
    .card h2 {
      font-family: 'IBM Plex Serif', Georgia, serif; color: var(--navy);
      margin: 0 0 8px; font-size: 20px; font-weight: 600;
    }
    .input-row { display: flex; gap: 8px; margin: 16px 0 12px; flex-wrap: wrap; }
    input[type="number"] {
      background: #fff; color: var(--navy); border: 1px solid var(--rule);
      font-family: 'IBM Plex Serif', serif; font-size: 16px; font-weight: 600;
      padding: 9px 12px; width: 110px;
    }
    .btn {
      background: var(--navy); color: var(--paper); border: 1px solid var(--navy);
      padding: 9px 16px; font-size: 13px; font-weight: 500; font-family: inherit;
      cursor: pointer; text-decoration: none; display: inline-flex; align-items: center; gap: 6px;
    }
    .btn:hover { background: var(--navy-deep); }
    .btn.brass { background: var(--brass); border-color: var(--brass); color: #fff; }
    .btn.ghost { background: transparent; color: var(--navy); border: 1px solid var(--rule); }
    .btn.ghost:hover { border-color: var(--navy); background: transparent; }
    .hint-meta { font-family: 'IBM Plex Serif', serif; font-style: italic; font-size: 13px; color: var(--muted); margin-bottom: 8px; }
    .hint-box {
      background: #fff; border-left: 2.5px solid var(--brass); border-top: 1px solid #ece5d5;
      border-right: 1px solid #ece5d5; border-bottom: 1px solid #ece5d5;
      padding: 11px 14px; margin-top: 9px; font-size: 14px;
    }
    .hint-step { font-size: 11px; letter-spacing: 1px; color: var(--brass); font-weight: 600; margin-bottom: 3px; }
    .board-wrap {
      background: #fff; padding: 14px; display: flex; justify-content: center;
      margin: 14px 0; border: 1px solid var(--rule);
    }
    .status-msg { font-family: 'IBM Plex Serif', serif; font-style: italic; font-size: 14px; min-height: 22px; margin-top: 10px; }
    .status-ok { color: var(--ok); }
    .status-err { color: var(--err); }
    .cta-panel {
      background: var(--navy); color: var(--paper); border: 1px solid var(--brass);
      padding: 26px 28px; display: flex; justify-content: space-between; align-items: center;
      flex-wrap: wrap; gap: 18px;
    }
    .cta-panel h2 { font-family: 'IBM Plex Serif', serif; margin: 0 0 6px; font-size: 21px; color: var(--paper); }
    .cta-panel p { color: #d8d1c3; margin: 0; font-size: 14px; max-width: 540px; }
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
      <div class="brand">MONOGRID EDITIONS <span>· BAND I</span></div>
      <div class="lang-toggle">
        <button id="btnDe" class="active" onclick="setLang('de')">Deutsch</button>
        <button id="btnEn" onclick="setLang('en')">English</button>
      </div>
    </div>
  </div>

  <div class="wrap">
    <div class="hero">
      <h1 data-de="Interaktiver Logik-Begleiter" data-en="Interactive Logic Companion">Interaktiver Logik-Begleiter</h1>
      <div class="rule-orn"></div>
      <p data-de="Reine Deduktion ohne Spoiler: Lassen Sie sich für jedes der 200 Rundweg- und Brückenrätsel genau den nächsten logischen Schritt anzeigen – oder probieren Sie direkt hier eine Beispielaufgabe aus." data-en="Pure deduction with zero spoilers: reveal one human logical step at a time for any of the 200 Loop &amp; Bridges puzzles in Vol. I, or try a live sample grid right below.">Reine Deduktion ohne Spoiler: Lassen Sie sich für jedes der 200 Rundweg- und Brückenrätsel genau den nächsten logischen Schritt anzeigen – oder probieren Sie direkt hier eine Beispielaufgabe aus.</p>
    </div>

    <div class="grid-2">
      <section class="card">
        <span class="eyebrow" data-de="Buch-Begleiter" data-en="Book Companion">Buch-Begleiter</span>
        <h2 data-de="Hinweisgeber (Nr. 001–200)" data-en="Step-by-Step Hints (No. 001–200)">Hinweisgeber (Nr. 001–200)</h2>
        <p style="color:var(--muted);font-size:13.5px;margin:0;" data-de="Geben Sie die Aufgabennummer aus Ihrem Buch ein. Jeder Klick öffnet genau einen logischen Schritt." data-en="Enter the puzzle number from your book. Each click unlocks one deductive step.">Geben Sie die Aufgabennummer aus Ihrem Buch ein. Jeder Klick öffnet genau einen logischen Schritt.</p>
        <div class="input-row">
          <input id="puzzleNum" type="number" min="1" max="200" value="1">
          <button class="btn" onclick="nextHint()" data-de="Nächster Schritt" data-en="Next Logical Step">Nächster Schritt</button>
          <button class="btn ghost" onclick="resetHints()" data-de="Zurücksetzen" data-en="Reset">Zurücksetzen</button>
        </div>
        <div id="puzzleMeta" class="hint-meta"></div>
        <div id="hintsList"></div>
      </section>

      <section class="card">
        <span class="eyebrow" data-de="Leseprobe zum Ausprobieren" data-en="Interactive Sample">Leseprobe zum Ausprobieren</span>
        <h2 id="sampleTitle">Rundweg Nr. 001 (7×7)</h2>
        <p style="color:var(--muted);font-size:13.5px;margin:0;" data-de="Klicken Sie auf Kanten zwischen Punkten: 1× = Linie, 2× = × (leer), 3× = löschen." data-en="Click edges between dots: 1× = line, 2× = × (empty), 3× = clear.">Klicken Sie auf Kanten zwischen Punkten: 1× = Linie, 2× = × (leer), 3× = löschen.</p>
        <div class="board-wrap" id="loopBoard"></div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="btn" onclick="checkSampleLoop()" data-de="Lösung prüfen" data-en="Check Loop">Lösung prüfen</button>
          <button class="btn ghost" onclick="clearSampleLoop()" data-de="Leeren" data-en="Clear">Leeren</button>
        </div>
        <div id="loopStatus" class="status-msg"></div>
      </section>
    </div>

    <section class="cta-panel">
      <div>
        <span class="eyebrow" style="color:var(--brass);">E-Ink Edition · reMarkable · Kindle Scribe · Supernote</span>
        <h2 data-de="Alle 200 Rätsel als verlinktes E-Ink-Buch (DE + EN)" data-en="All 200 Puzzles as a Hyperlinked E-Ink Edition (DE + EN)">Alle 200 Rätsel als verlinktes E-Ink-Buch (DE + EN)</h2>
        <p data-de="Direkte 1-Klick-Navigation zwischen Inhaltsverzeichnis, Aufgabe und Lösung. Laden Sie vorab kostenlos unsere 9-Seiten-Testdatei für Ihren Stift herunter." data-en="Effortless 1-tap navigation between Contents, Puzzle, and Solution with stylus-friendly margins. Download the free 9-page device-test PDF first.">Direkte 1-Klick-Navigation zwischen Inhaltsverzeichnis, Aufgabe und Lösung. Laden Sie vorab kostenlos unsere 9-Seiten-Testdatei für Ihren Stift herunter.</p>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;">
        <a id="samplePdfLink" class="btn ghost" href="samples/monogrid_vol01_eink_test_de.pdf" download data-de="Kostenloser E-Ink-Test (PDF)" data-en="Free E-Ink Test PDF">Kostenloser E-Ink-Test (PDF)</a>
        <a id="polarLink" class="btn brass" href="#" target="_blank" rel="noopener" data-de="E-Ink-Ausgabe (6,90 €)" data-en="Full E-Ink Edition (€6.90)">E-Ink-Ausgabe (6,90 €)</a>
      </div>
    </section>

    <footer>
      <span id="footerHash">MonoGrid Editions · Band I</span>
      <span data-de="Eindeutig lösbar · Ohne Raten · Goran Mladenović s.p., Celje" data-en="Unique Solutions · Zero Guessing · Goran Mladenović s.p., Celje">Eindeutig lösbar · Ohne Raten · Goran Mladenović s.p., Celje</span>
    </footer>
  </div>

  <script>
    let DATA = null;
    let LANG = 'de';
    let currentPid = '1';
    let shownHints = 0;
    const edgeState = {};

    async function init() {
      const res = await fetch('data.json');
      DATA = await res.json();
      document.getElementById('footerHash').textContent = `${DATA.imprint} · Edition ${DATA.edition_hash}`;
      document.getElementById('polarLink').href = DATA.polar_url;
      renderSampleLoop();
      updatePuzzleMeta();
    }

    function setLang(l) {
      LANG = l;
      document.documentElement.lang = l;
      document.getElementById('btnDe').classList.toggle('active', l === 'de');
      document.getElementById('btnEn').classList.toggle('active', l === 'en');
      document.querySelectorAll('[data-de]').forEach(el => {
        el.textContent = el.getAttribute('data-' + l);
      });
      document.getElementById('samplePdfLink').href = `samples/monogrid_vol01_eink_test_${l}.pdf`;
      if (DATA) {
        const p = DATA.sample_loop;
        document.getElementById('sampleTitle').textContent =
          (l === 'de' ? `Rundweg Nr. ${String(p.number).padStart(3,'0')}` : `Loop Logic No. ${String(p.number).padStart(3,'0')}`) + ` (${p.rows}×${p.cols})`;
        renderHints();
      }
    }

    function updatePuzzleMeta() {
      const num = String(Math.max(1, Math.min(200, parseInt(document.getElementById('puzzleNum').value || '1', 10))));
      if (num !== currentPid) { currentPid = num; shownHints = 0; }
      renderHints();
    }

    document.getElementById('puzzleNum').addEventListener('change', updatePuzzleMeta);

    function nextHint() {
      updatePuzzleMeta();
      const item = DATA.hints_index[currentPid];
      if (!item) return;
      if (shownHints < item.hints.length) shownHints++;
      renderHints();
    }

    function resetHints() { shownHints = 0; renderHints(); }

    function renderHints() {
      if (!DATA) return;
      const item = DATA.hints_index[currentPid];
      if (!item) return;
      const fam = item.family === 'loop' ? (LANG === 'de' ? 'Rundweg' : 'Loop Logic') : (LANG === 'de' ? 'Brückenrätsel' : 'Bridges Logic');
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

    function renderSampleLoop() {
      const p = DATA.sample_loop;
      const R = p.rows, C = p.cols, cell = 38, pad = 18;
      const W = C * cell + pad * 2, H = R * cell + pad * 2;
      const numH = (R + 1) * C;
      let svg = `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" style="max-width:100%;height:auto;user-select:none;">`;
      for (let r = 0; r <= R; r++) {
        for (let c = 0; c < C; c++) {
          const eid = r * C + c;
          const x1 = pad + c * cell, y1 = pad + r * cell, x2 = x1 + cell;
          const st = edgeState[eid] || 0;
          svg += `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y1}" stroke="#d5cebe" stroke-width="1" stroke-dasharray="2,3"/>`;
          if (st === 1) svg += `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y1}" stroke="#1b3142" stroke-width="4" stroke-linecap="round"/>`;
          if (st === 2) {
            const mx = (x1 + x2) / 2, my = y1;
            svg += `<line x1="${mx-4}" y1="${my-4}" x2="${mx+4}" y2="${my+4}" stroke="#b5893d" stroke-width="1.8"/>`;
            svg += `<line x1="${mx+4}" y1="${my-4}" x2="${mx-4}" y2="${my+4}" stroke="#b5893d" stroke-width="1.8"/>`;
          }
          svg += `<rect x="${x1+4}" y="${y1-9}" width="${cell-8}" height="18" fill="transparent" style="cursor:pointer" onclick="toggleEdge(${eid})"/>`;
        }
      }
      for (let r = 0; r < R; r++) {
        for (let c = 0; c <= C; c++) {
          const eid = numH + r * (C + 1) + c;
          const x1 = pad + c * cell, y1 = pad + r * cell, y2 = y1 + cell;
          const st = edgeState[eid] || 0;
          svg += `<line x1="${x1}" y1="${y1}" x2="${x1}" y2="${y2}" stroke="#d5cebe" stroke-width="1" stroke-dasharray="2,3"/>`;
          if (st === 1) svg += `<line x1="${x1}" y1="${y1}" x2="${x1}" y2="${y2}" stroke="#1b3142" stroke-width="4" stroke-linecap="round"/>`;
          if (st === 2) {
            const mx = x1, my = (y1 + y2) / 2;
            svg += `<line x1="${mx-4}" y1="${my-4}" x2="${mx+4}" y2="${my+4}" stroke="#b5893d" stroke-width="1.8"/>`;
            svg += `<line x1="${mx+4}" y1="${my-4}" x2="${mx-4}" y2="${my+4}" stroke="#b5893d" stroke-width="1.8"/>`;
          }
          svg += `<rect x="${x1-9}" y="${y1+4}" width="18" height="${cell-8}" fill="transparent" style="cursor:pointer" onclick="toggleEdge(${eid})"/>`;
        }
      }
      for (let r = 0; r <= R; r++) {
        for (let c = 0; c <= C; c++) {
          svg += `<circle cx="${pad + c*cell}" cy="${pad + r*cell}" r="3.1" fill="#1b3142"/>`;
        }
      }
      for (let r = 0; r < R; r++) {
        for (let c = 0; c < C; c++) {
          const cl = p.clues[r][c];
          if (cl !== null) {
            svg += `<text x="${pad + (c+0.5)*cell}" y="${pad + (r+0.5)*cell + 7}" text-anchor="middle" font-family="IBM Plex Sans, sans-serif" font-weight="600" font-size="19" fill="#1b3142" pointer-events="none">${cl}</text>`;
          }
        }
      }
      svg += `</svg>`;
      document.getElementById('loopBoard').innerHTML = svg;
    }

    function toggleEdge(eid) {
      edgeState[eid] = ((edgeState[eid] || 0) + 1) % 3;
      renderSampleLoop();
    }

    function clearSampleLoop() {
      Object.keys(edgeState).forEach(k => delete edgeState[k]);
      document.getElementById('loopStatus').textContent = '';
      renderSampleLoop();
    }

    function checkSampleLoop() {
      const drawn = Object.entries(edgeState).filter(([,v]) => v === 1).map(([k]) => Number(k)).sort((a,b)=>a-b);
      const target = DATA.sample_loop.solution_edges;
      const ok = drawn.length === target.length && drawn.every((v, i) => v === target[i]);
      const el = document.getElementById('loopStatus');
      if (ok) {
        el.className = 'status-msg status-ok';
        el.textContent = LANG === 'de' ? '✓ Perfekt gelöst! Ein eindeutiger Rundweg.' : '✓ Solved cleanly! Exact unique loop.';
      } else {
        el.className = 'status-msg status-err';
        el.textContent = LANG === 'de'
          ? `Noch nicht vollständig (${drawn.length} / ${target.length} Linien aktiv). Nutzen Sie den Hinweisgeber für Nr. 001.`
          : `Not complete yet (${drawn.length} / ${target.length} edges drawn). Try the Hint Engine for No. 001.`;
      }
    }

    init();
  </script>
</body>
</html>
"""
    (docs_dir / "index.html").write_text(html, encoding="utf-8")
    print(f"Built warm editorial GitHub Pages Interactive Companion in {docs_dir}/")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--volume", type=Path, required=True)
    ap.add_argument("--dist-dir", type=Path, required=True)
    ap.add_argument("--docs-dir", type=Path, default=Path("docs"))
    args = ap.parse_args()
    build_companion(args.volume, args.dist_dir, args.docs_dir)


if __name__ == "__main__":
    main()
