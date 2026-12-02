# MonoGrid Editions — Autonomous Zero-Guessing Publishing Engine

Deterministična, 100 % legalna in 0 € založniška tovarna za evropske knjižne izdaje logičnih ugank (**Amazon KDP Print-on-Demand, DE + EN**) ter hiperpovezane **E-Ink PDF** izdaje (**Polar.sh**).

* **Interaktivni spletni spremljevalec (GitHub Pages):** https://goran-mla.github.io/monogrid-editions/
* **Založba & EU-GPSR:** Goran Mladenović s.p., Savinjsko nabrežje 6, 3000 Celje, Slovenia

## Kaj zgradi en sam zagon (0 € v GitHub Actions)
Iz ene same YAML specifikacije (`config/volumes/*.yaml`) motor samodejno ustvari:
1. **200 matematično preverjenih ugank** (`100 Rundweg / Loop` + `100 Brückenrätsel / Bridges`) z determinističnim *Human-Rule* reševalcem (brez ugibanja) + neodvisnim **Glucose3 SAT** dokazom enoličnosti.
2. **Amazon KDP tiskane notranjosti (DE + EN)** — 6×9", zrcalni robovi za vezavo, čista vektorska K-črna, evropska knjižna tipografija (*IBM Plex Serif* + *IBM Plex Sans*), avtomatski *Impressum + EU-GPSR* na 2. strani, ilustrirani vodiči, 200 nalog + 200 rešitev.
3. **Dinamične knjižne naslovnice (DE + EN)** — dvobarvna evropska knjižna estetika (globoka pruska modrina `#1B3142` + topel krem knjižni vložek `#F5EFE2` + medeninasti okvir `#B5893D`), samodejno izračunana širina hrbta glede na točno število strani in debelino krem papirja + KDP ISBN polje.
4. **Hiperpovezane E-Ink izdaje (DE + EN)** — 407 strani, 1.412 preverjenih internih povezav (1-klik Kazalo ↔ Naloga ↔ Rešitev), nativno 3:4 razmerje za reMarkable / Kindle Scribe / Supernote + brezplačen 9-stranski testni PDF.
5. **Interaktivni GitHub Pages spremljevalec (`docs/`)** — igralna vzorčna naloga v brskalniku, postopni logični namigi za vseh 200 nalog brez spoilerjev, prenos brezplačnega E-Ink testa in povezava na Polar.sh.
6. **Fail-Fast QA & IP Linter** — gradnja se samodejno prekine ob kakršnikoli napaki v matematiki, PDF dimenzijah, pokvarjeni povezavi, premajhnem gumbu za pisalo ali prepovedani blagovni znamki (*Slitherlink, Hashi, Picross, Binairo, KenKen, Gitterrätsel, Verlag* ...).

## Operativni čeklist lastnika (≤ 15 min za objavo novega zvezka)
1. **Prenesi gotov paket** iz zavihka **GitHub Releases** (`vol01-v1.0` -> `monogrid-vol01-release-bundle.zip`).
2. **Amazon KDP (Print-on-Demand — 0 € tiska in 0 € zaloge):**
   * Naloži `vol01_loop_bridges_kdp_interior_de.pdf` + `vol01_loop_bridges_kdp_cover_de.pdf` (za Amazon.de) ter `_en.pdf` (za Amazon.com / .co.uk).
   * Skopiraj naslov, podnaslov, opis in 7 ključnih besed iz `metadata/kdp_metadata_de.yaml` in `kdp_metadata_en.yaml`.
   * Označi **No** za *AI-generated content* (100 % deterministični matematični algoritmi + vektorski Typst) in **No** za *Low-content* (brezplačen KDP ISBN + *Look Inside*).
   * Nastavi fiksno ceno **11,95 € (DE)** / **\$11.95 (US)** / **£9.95 (UK)** ter **Matte** zaključek naslovnice in **Cream** papir.
3. **Polar.sh (Merchant of Record — globalni DDV urejen avtomatsko):**
   * Ustvari digitalni izdelek za **6,90 €** z opisom iz `metadata/polar_listing.yaml` in naloži `vol01_loop_bridges_eink_full_de.pdf` + `vol01_loop_bridges_eink_full_en.pdf`.
   * Prilepi svoj končni Polar.sh checkout link v `config/publisher.toml` (`polar_checkout_url`) — GitHub Actions bo samodejno posodobil gumb na spletni strani.
