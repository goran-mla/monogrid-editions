"""Generates copy-paste KDP (DE & EN) and Polar.sh metadata YAML files."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from engine.ip_linter import lint_mapping


def export_metadata(volume_json: Path, page_counts: dict[str, int], out_dir: Path) -> None:
    data = json.loads(volume_json.read_text(encoding="utf-8"))
    spec = data["spec"]
    pub = data["publisher"]
    n_puzzles = len(data["puzzles"])
    families = {sec["family"] for sec in spec["sections"]}
    out_dir.mkdir(parents=True, exist_ok=True)

    for lang in ("de", "en"):
        t = spec["titles"][lang]
        pages = page_counts.get(lang, 150)
        caliper = 0.0025 if spec["paper"] == "cream" else 0.002252
        spine_in = round(pages * caliper, 4)

        bullets_html = "".join(f"<li>{b}</li>" for b in t["back_bullets"])
        desc_html = f"<p><b>{t['back_headline']}</b></p><p>{t['back_blurb']}</p><ul>{bullets_html}</ul>"

        if families == {"nonogram"}:
            cats = (
                [
                    "Bücher > Freizeit, Haus & Garten > Freizeit & Hobby > Rätsel & Quiz > Logikrätsel",
                    "Bücher > Freizeit, Haus & Garten > Freizeit & Hobby > Rätsel & Quiz > Bilderrätsel & Nonogramme",
                ]
                if lang == "de"
                else [
                    "Books > Humor & Entertainment > Puzzles & Games > Logic & Brain Teasers",
                    "Books > Humor & Entertainment > Puzzles & Games > Puzzles",
                ]
            )
        else:
            cats = (
                [
                    "Bücher > Freizeit, Haus & Garten > Freizeit & Hobby > Rätsel & Quiz > Logikrätsel",
                    "Bücher > Freizeit, Haus & Garten > Freizeit & Hobby > Spiele > Denkspiele",
                ]
                if lang == "de"
                else [
                    "Books > Humor & Entertainment > Puzzles & Games > Logic & Brain Teasers",
                    "Books > Humor & Entertainment > Puzzles & Games > Math Games",
                ]
            )

        meta = {
            "platform": "Amazon KDP Paperback",
            "marketplace_primary": "Amazon.de" if lang == "de" else "Amazon.com",
            "language": "German" if lang == "de" else "English",
            "imprint": pub["brand"]["imprint_name"],
            "edition_hash": data["edition_hash"],
            "title": t["title"],
            "subtitle": t["subtitle"],
            "series": t["series"],
            "description_html": desc_html,
            "backend_keywords_7": t["keywords"],
            "categories_suggested": cats,
            "print_specs": {
                "trim_in": f"{spec['trim_in']['width']}x{spec['trim_in']['height']}",
                "paper": spec["paper"],
                "bleed": "No bleed (interior); Full bleed (cover)",
                "interior_pages": pages,
                "cover_spine_width_in": spine_in,
                "cover_finish": "Matte",
                "ai_generated_content_disclosure": (
                    "Recommended SAFE choice: Select 'Yes' -> Text: 'Some, with extensive editing' & Translations: 'Yes' "
                    "(since an AI assistant drafted the short rule intros/DE-EN translations), Images: 'No' (100% deterministic SVG/Typst math grids). "
                    "Internal to Amazon only — invisible to buyers, zero impact on royalties/ranking. "
                    "(Select 'No' ONLY if you manually rewrite the short intro/rules text yourself.)"
                ),
                "low_content_checkbox": "No (unique solver-verified puzzles + illustrated rule tutorials -> qualifies for free KDP ISBN)",
            },
            "pricing": {
                "DE_EUR": spec["pricing"]["de_eur"],
                "US_USD": spec["pricing"]["us_usd"],
                "UK_GBP": spec["pricing"]["uk_gbp"],
                "buchpreisbindung_note": "Fixed price under German Buchpreisbindung — do not run unauthorized off-Amazon discounts.",
            },
        }

        violations = lint_mapping(meta, path=f"kdp_metadata_{lang}")
        if violations:
            raise RuntimeError(f"IP Linter failed on {lang} metadata: {violations}")

        out_file = out_dir / f"kdp_metadata_{lang}.yaml"
        out_file.write_text(yaml.safe_dump(meta, sort_keys=False, allow_unicode=True), encoding="utf-8")

    # Polar.sh Digital E-Ink Mega-Pack listing
    vol_num = spec.get("series_number", 1)
    en_title = spec["titles"]["en"]["cover_line1"] + " " + spec["titles"]["en"]["cover_line2"]
    polar_meta = {
        "platform": "Polar.sh (Merchant of Record — Global VAT handled)",
        "product_name": f"{pub['brand']['imprint_name']} — Vol. {vol_num}: {n_puzzles} {en_title} Hyperlinked E-Ink Edition (DE + EN)",
        "price_eur": spec["pricing"]["polar_eink_eur"],
        "includes": [
            "Hyperlinked E-Ink PDF (reMarkable 2 / Paper Pro / Kindle Scribe / Supernote / Boox)",
            "1-tap navigation: Contents <-> Puzzle <-> Solution <-> Back",
            "Includes both German (DE) and English (EN) editions",
            "Verified touch targets >= 32x22 pt, crisp vector E-Ink layout",
        ],
        "free_sample": "Includes free 5-page E-Ink Device-Test PDF on companion site before purchase",
    }
    viols_p = lint_mapping(polar_meta, path="polar_listing")
    if viols_p:
        raise RuntimeError(f"IP Linter failed on polar_listing: {viols_p}")
    (out_dir / "polar_listing.yaml").write_text(
        yaml.safe_dump(polar_meta, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--volume", type=Path, required=True)
    ap.add_argument("--pages-de", type=int, default=150)
    ap.add_argument("--pages-en", type=int, default=150)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()
    export_metadata(args.volume, {"de": args.pages_de, "en": args.pages_en}, args.out_dir)


if __name__ == "__main__":
    main()
