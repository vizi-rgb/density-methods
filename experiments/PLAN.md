# PLAN eksperymentów

Źródło: `density-methods-thesis/EE-dyplom/tekst/eksperymenty.tex`
(sec:eksp-plan, tab:eksp-plan, tab:eksp-kryteria) + wartości bazowe z
`system.tex` (tab:param-*). Ten plik = plan + postęp. Aktualizować po każdym
runie (status, ścieżka runu, wybrana wartość, wniosek w 1 linii).

Legenda: `[ ]` todo · `[~]` w toku · `[x]` zrobione · `[!]` blokada / decyzja autora

## Zasady wspólne (z protokołu, sec:eksp-metodyka)

- Jeden parametr zmieniany naraz, reszta = wartości bazowe danego etapu.
- E1→E2→E3→E4 **sekwencyjnie**: wybrana wartość z etapu zastępuje bazową w
  kolejnych etapach (sekcja „Wybrane wartości” niżej). E5–E7 na wartościach z E1–E4.
- Reguła wyboru klatek ustalona **przed** oceną:
  - mapy bez zaniku: ostatnia klatka nagrania,
  - mapy z zanikiem: klatki **co 5 s** + ostatnia klatka (walking_people
    13,6 s → 3 klatki, PW ~30 s → 7 klatek). Decyzja autora 2026-12-01.
- Ocena jakościowa (QRI) robi autor: spełnione / częściowo / niespełnione +
  argumentacja. Moja rola: wygenerować klatki, zestawienia (grid wariantów obok
  siebie) i metryki pomocnicze, nie wystawiać ocen.
- Ilościowo w pracy tylko: fps i szczytowa pamięć (E7). Inne metryki
  (masa mapy, % pokrycia, liczba tracków, ID switches proxy, długość tracków)
  = pomocnicze, do uzasadnienia wyboru wartości; zapisywać, ale nie są
  „miarą pracy”.
- Nie badane (stałe w kodzie): τ (5 px / 0,05 m), min_samples DBSCAN = 2,
  próg zerowania 0,01, grubość odcinka 1 px.
- Poza zakresem: YOLO26 vs YOLO-CROWD, zliczanie przejść.

## Nagrania

| Nagranie | Plik | Homografia | Zakres klatek | ROI / tripwire | Status |
|---|---|---|---|---|---|
| walking_people | `experiments/walking_people/walking_people.mp4` (= `lib/data/datasets/yt/walking_people.mp4`, ta sama suma md5; 1920×1080, 25 fps, 341 kl.) | szacowana 15×6 m, `experiments/walking_people/homography.json` (= `CameraInfo`) | całe | `lib/main.py` (polygon, tripwire) | [x] dostępne |
| SK Fizyka | `experiments/sk_fizyka/sk_fizyka_426.mp4` (3840×2160, 20 fps, 604 kl.) | `experiments/sk_fizyka/homography.json` (3840×2160, ~40×10 m) | całe | `[!]` (potrzebne dopiero dla map roi/tripwire) | [x] dostępne |
| GM Fontanna | `experiments/gm_fontanna/gm_fontanna_426.mp4` (3840×2160, 20 fps, 620 kl.) | `experiments/gm_fontanna/homography.json` (3840×2160, 14×14 m) | całe | `[!]` (j.w.) | [x] dostępne |
| SK Golski | `experiments/sk_golski/sk_golski_426.mp4` (3840×2160, 20 fps, 618 kl.) | `experiments/sk_golski/homography.json` (3840×2160, ~37×9 m) | całe | `[!]` (j.w.) | [x] dostępne |

Rejestr nagrań w kodzie: `experiments/common/videos.py` (ścieżka, homografia,
opcjonalnie polygon/tripwire). Zakres klatek: całe nagrania (decyzja autora
2026-11-28).

Zmiana planu (2026-11-28): nagranie Komin Brama zastąpione przez SK Fizyka.

Metadane PW (rozdzielczość, fps, liczba klatek) → do tab:eksp-dane w pracy.

## Wartości bazowe (start E1, z system.tex)

| Grupa | Parametr | Bazowo |
|---|---|---|
| detekcja | weights / imgsz / conf / iou / device | YOLO26n / 640 / 0,25 / 0,7 / cpu |
| tracking | track_buffer (= L = max_lost_frames) | 30 (progi BoT-SORT stałe: high 0,3 / low 0,1 / new 0,4) |
| ruch | N (momentum_buffer_size) | 15 |
| ruch | filtry prędkości | slow [0; 2], fast [3,5; ∞) km/h |
| mapy | half_life_time | brak |
| mapy | cluster_eps / cluster_eps_meters | 80 px / 1,0 m |
| wizualizacja | sigma / fixed_max / alpha / colormap | 25 / 3 / 0,5 / JET |

Rozbieżność rozstrzygnięta (2026-11-24): baza E1 = wartości z pracy
(`conf=0.25`, `imgsz=640`). `lib/config/config.yaml` (`conf: 0.1`,
`imgsz: 1280`) to lokalne testy autora, eksperymenty go ignorują i nadpisują
parametry detekcji w kodzie.

## Wybrane wartości (przenoszone dalej)

| Parametr | Wybrane | Etap | Run | Uzasadnienie |
|---|---|---|---|---|
| imgsz | **1280** | E1 | `results/01_e1_detection/20261128-233444_imgsz` | vs 960: więcej pewnych detekcji (conf ≥ 0,4) i długich trajektorii, mapy głębiej w kadr, udział punktów w długich trackach ~bez zmian; 1920 odrzucony z powodu kosztu (fps YOLO 12, +~200 MB) przy malejącym zysku. Szczegóły: `01_e1_detection/README.md` |
| conf | **0,25** (= baza) | E1 | `results/01_e1_detection/20261129-182810_conf` | przy stałych progach BoT-SORT (`fuse_score: True`) conf 0,10 / 0,15 / 0,25 dają identyczne tracki i mapy (detekcje < 0,3 nie wpływają na tracker, NOTES §3); 0,40 pogarsza ciągłość (więcej tracków < 1 s i z przerwami); wybrano wartość z pracy. Szczegóły: `01_e1_detection/README.md` |
| track_buffer / L | **30** (= baza) | E1 | `results/01_e1_detection/20261129-212549_track_buffer` | ciągłość rośnie z L na wszystkich nagraniach (walking_people: ID 125 → 89, mediana tracka 1,64 → 3,88 s przy L 1 → 30), krzywa płaska przy 20–30; tracki/klatkę ~bez zmian (+1–4%); fragmentacja SK Golski (~49% tracków < 1 s) nie zależy od L. Szczegóły: `01_e1_detection/README.md` |
| N | **15** (= baza) | E2 | `results/02_e2_motion/20261129-231542_static` | ocena autora na mapach `static` / `moving`; N i próg bezruchu dobierane razem (próg dotyczy przemieszczenia w oknie N). Szczegóły: `02_e2_motion/README.md` |
| próg bezruchu | **10 px** (baza 5 px) | E2 | `results/02_e2_motion/20261129-231542_static` | przy N 15: 2 px odpada (drgania kamery walking_people), 10 px wybrane przez autora; ograniczenie: próg w px zależy od rozdzielczości, fps i perspektywy. Szczegóły: `02_e2_motion/README.md` |
| progi prędkości | slow ≤ 2, fast ≥ 3,5 km/h (= baza) | – | – | nie badane (decyzja autora 2026-11-29: trudne do weryfikacji); w E2 zamiast nich próg bezruchu |
| cluster_eps | **120 px** (baza 80 px) | E2 | `results/02_e2_motion/20261201-201742_cluster_eps` | najlepsze mapy grup na PW (4K, priorytet); na walking_people (1080p) losowe smugi wzdłuż ścieżek. eps w px zależy od rozdzielczości. Szczegóły: `02_e2_motion/README.md` |
| half_life_time | **zależne od celu**: 5 s (chwilowe natężenie) / 10 s (trasy) / brak lub 20 s (długi okres) | E3 | `results/03_e3_decay/20261201-224809_half_life` | brak jednej najlepszej wartości, zależy od zagęszczenia sceny i celu analizy; PW: 5 s przejrzysta, bez głównej trasy, czerwień = nagłe zagęszczenie; 10 s najczęstsze trasy (bieg GM Fontanna); 20 s za dużo czerwonych tras. Szczegóły: `03_e3_decay/README.md` |
| sigma | **25 px** (= baza; zależne od sceny i celu, dobre też 40) | E4 | `results/04_e4_visualization/20261203-200127_sigma_cmax` | σ 5 = tory ruchu, nie mapa ciepła; σ i c_max powiązane (wyższa σ, wyższe c_max); PW bez zaniku: 25/5, 25/10, 40/10 dobre, GM Fontanna też 40/20. Szczegóły: `04_e4_visualization/README.md` |
| fixed_max | **10** (baza 3; zależne od sceny, dobre 5–20) | E4 | `results/04_e4_visualization/20261203-200127_sigma_cmax` | jedyna para dobra na wszystkich PW wg autora: σ 25 / c_max 10; c_max 3 przesyca gęste sceny (GM Fontanna 26% zabarwionych w saturacji przy σ 25), c_max 50 bez koloru w górnej połowie skali |
| σ / c_max widok z góry | **0,1 m / 5** | E5 | `results/05_e5_birdseye/20261203-210246_sigma` | σ w metrach (skala siatki 30–67 px/m per nagranie); wybór autora na mapach z góry. Szczegóły: `05_e5_birdseye/README.md` |
| cluster_eps_meters | **odrzucone** (`lib` domyślnie 1,0 m) | E5 | `results/05_e5_birdseye/20261203-211114_cluster_eps_m` | sweep 0,5 / 1,0 / 1,5 m nic nie wnosi (autor); jedyne jako tako poprawne mapy grup: σ 0,1 m, c_max 1. Szczegóły: `05_e5_birdseye/README.md` |

## E0: infrastruktura

Kod: `common/` + `00_e0_infra/run.py`, opis i wyniki w `00_e0_infra/README.md`.

- [x] `common/`: cache detekcji przed trackerem (klucz: wideo + weights + imgsz + conf_min + iou + zakres klatek) + BoT-SORT offline na cache (track_buffer, conf jako parametry)
- [x] parametryzacja trackera bez ruszania `lib/config/botsort.yaml`: `YOLOModel.run_tracking(tracker_path=..., **overrides)` (zmiana w `lib`, domyślnie stary YAML), offline: `tracking.tracker_config(**overrides)`
- [x] `common/`: odtwarzanie pipeline'u z cache (wszystkie typy map, kamera + birds-eye) — `pipeline.HeatmapSuite`, `replay.run_config`
- [x] `common/`: zapis runu (`params.json` z git SHA/dirty, `env.json`, `metrics.csv`, `summary.json`, `frames/`)
- [x] `common/`: grid porównawczy wariantów (`frames.grid`, `frames.compare_grid_from_dirs`)
- [x] metryki trackingu: unikalne track_id, rozkład długości tracków, detekcje/klatkę, tracki < 1 s, tracki z przerwami (proxy fragmentacji), nowe/zgubione ID per klatka
- [x] dane poboczne każdego runu: `per_frame.csv` (detekcje, pasma conf względem progów trackera, tracki, czasy YOLO z cache vs tracker vs nasze moduły, RSS, statystyki każdej mapy), `summary.json`, `env.json`, `tracks.csv` (brak pyarrow → CSV), `maps_last.npz`, wykresy w `plots/`
- [x] klatki: `Results.plot()` (= `raw.plot()`) + overlay każdej mapy
- [x] smoke test na walking_people (`--max-frames 50`)
- [x] test zgodności offline == `model.track()`: walking_people 341 kl. (conf 0,25/tb 30, 0,10/1, 0,40/1, 0,15/20), GM Fontanna 615 kl. (0,25/30) — ID identyczne, współrzędne ≤ 2,4e-4 px (1 ULP float32)
- [x] poprawki `lib` (NOTES.md §2): pusta klatka z homografią, punkty bez ID (track_id 0)

## E1: detekcja i śledzenie

Parametry: `imgsz`, `conf`, `track_buffer` (razem z L). Nagrania: walking_people, PW.
Kryteria: artefakty błędów detekcji/śledzenia, ciągłość trajektorii.
Wyniki → sec:wyniki-detekcja, sec:wyniki-tracking.

Badane wartości (decyzja autora 2026-11-28):

| Parametr | Wartości | Bazowo |
|---|---|---|
| imgsz | 640 / 960 / 1280 / 1920 | 640 |
| conf (detekcja YOLO) | 0,10 / 0,15 / 0,25 / 0,40 | 0,25 |
| track_buffer = L | 1 / 5 / 10 / 20 / 30 | 30 |

Kolejność w E1 (sekwencyjnie, jak między etapami): sweep imgsz (conf 0,25,
tb 30) → wybór imgsz → sweep conf (wybrany imgsz, tb 30) → wybór conf →
sweep track_buffer (wybrane imgsz, conf). Na nagranie 4 + 3 + 4 = 11 nowych
konfiguracji (tb 30 = punkt odniesienia, ta sama konfiguracja co koniec
sweepu conf; punkt bazowy dzielony między sweepami imgsz i conf).

**conf detekcji vs progi BoT-SORT** (`lib/config/botsort.yaml`, stałe):
`track_high_thresh` 0,3, `track_low_thresh` 0,1, `new_track_thresh` 0,4.
Ultralytics (`trackers/byte_tracker.py`): etap 1 dopasowania bierze detekcje
≥ 0,3, etap 2 detekcje z (0,1; 0,3), nowy track tylko z detekcji ≥ 0,4.
Skutek dla sweepu conf przy stałych progach trackera:
- conf 0,10 / 0,15 / 0,25: etap 1 i zakładanie tracków **identyczne**,
  różni się tylko pula etapu 2 (podtrzymanie istniejących tracków słabymi
  detekcjami: (0,1;0,3) / [0,15;0,3) / [0,25;0,3)),
- conf 0,40: etap 2 pusty, wszystkie detekcje mogą zakładać tracki.
- Mapy biorą tylko punkty z track_id, więc różnice map między 0,10–0,25
  mogą być małe. To wynik sam w sobie (do NOTES.md), nie błąd.
- **Korekta (2026-11-29, sweep conf):** etap 2 w naszej konfiguracji nie
  działa wcale. Przy `fuse_score: True` koszt = 1 − IoU·score, próg etapu 2
  = 0,5 (na sztywno w ultralytics), więc dopasowanie wymaga IoU·score > 0,5,
  niemożliwe dla score < 0,3. conf 0,10 / 0,15 / 0,25 dają tracki identyczne
  bajt w bajt (NOTES §3). `fuse_score` zostaje True (autor: tracker poza
  zakresem badań, tracking satysfakcjonujący).
- Decyzja autora (2026-11-28): **wariant A**, sweep tylko conf detekcji,
  progi trackera stałe (= definicja parametru w pracy). W danych pobocznych
  liczność detekcji w pasmach progów trackera (≤0,1, 0,1–0,3, 0,3–0,4,
  ≥0,4) per klatka.

**track_buffer**: Ultralytics tworzy tracker z `frame_rate=30` na sztywno,
więc `max_time_lost = track_buffer` klatek niezależnie od fps nagrania
(1 / 5 / 10 / 20 kl. = 0,05 / 0,25 / 0,5 / 1,0 s przy 20 fps PW,
0,04–0,8 s przy 25 fps walking_people). L (`MomentumTracker`,
`max_lost_frames`) = ta sama wartość. Baza 30 dodana do sweepu jako punkt
odniesienia (decyzja autora 2026-11-28).

**Strategia cache (propozycja):** YOLO tylko raz na (wideo, imgsz) z
`conf=0.10` (najniższe), zapis wszystkich detekcji przed trackerem
(xyxy, conf, cls) + czasów `raw.speed`. Sweep conf = filtr cache, sweep
track_buffer = ponowny BoT-SORT offline na cache (`gmc_method: none`,
`with_reid: False`, więc tracker nie potrzebuje obrazu). 16 przebiegów YOLO
zamiast 44. Warunek: test zgodności, czyli offline (conf 0,25, tb 30) ==
`model.track()` dla tej samej konfiguracji (te same track_id, boxy) na
walking_people. YOLO26 jest end-to-end (bez NMS), więc filtr conf po fakcie
= uruchomienie z wyższym conf, dopóki nie trafia limit `max_det=300`.

Zadania:

- [x] badane wartości (2026-11-28)
- [x] decyzje (2026-11-28): conf wariant A; tb 30 w sweepie; PW całe nagrania
- [x] infrastruktura cache + test zgodności z `model.track()` (E0)
- [x] cache detekcji per (wideo, imgsz) dla wszystkich 4 imgsz × 4 nagrania (`results/_cache/det/`, każdy w osobnym procesie)
- [x] skrypt `01_e1_detection/run.py` (sweep imgsz / conf / track_buffer, `e1_summary.csv`, compare/, plots/)
- [x] sweep imgsz — wszystkie 4 nagrania (run `results/01_e1_detection/20261128-233444_imgsz`; wyniki w `01_e1_detection/README.md`)
- [x] wybór imgsz: **1280** (autor, 2026-11-29)
- [x] sweep conf — wszystkie 4 nagrania, imgsz 1280 (run `results/01_e1_detection/20261129-182810_conf`); wybór conf: **0,25** (autor, 2026-11-29)
- [x] sweep track_buffer — wszystkie 4 nagrania, imgsz 1280, conf 0,25 (run `results/01_e1_detection/20261129-212549_track_buffer`); wybór L: **30** (autor, 2026-11-29)
- [x] PW w tych samych runach co walking_people (`--videos`, domyślnie wszystkie 4)
- [x] klatki (decyzja autora 2026-11-26): dla każdej konfiguracji ramki prosto z YOLO (`raw.plot()`) + te same klatki po naszych modułach heatmap (ostatnia klatka mapy `all` bez zaniku, wybrane typy map) + zestawienie obok siebie
- [x] ~~klatki z artefaktami, wskazane przez metryki (skoki liczby detekcji, krótkie tracki, nowe ID): ramki YOLO + heatmapa~~ — niepotrzebne (autor 2026-12-04)
- [x] dane per konfiguracja: detekcje/klatkę, tracki, rozkład conf, fps (YOLO / całość), szczytowy RSS; porównawcza tabela `e1_summary.csv` (1 wiersz = 1 konfiguracja)
- [x] wybór wartości → tabela „Wybrane wartości” (imgsz 1280, conf 0,25, L 30)

Zapis wyników E1:

```
results/_cache/det/<video>_<weights>_imgsz<imgsz>_conf0.10.parquet   # detekcje przed trackerem
results/_cache/det/<...>.json                                          # params, czasy YOLO, RSS, env, git SHA
results/01_e1_detection/<YYYYMMDD-HHMMSS>_<video>_<sweep>/
  params.json  env.json  summary.json
  e1_summary.csv                  # 1 wiersz = 1 konfiguracja (imgsz, conf, tb, metryki)
  <config>/per_frame.csv  <config>/tracks.parquet  <config>/summary.json
  <config>/frames/yolo/<idx>.png  <config>/frames/<mapa>/<idx>.png
  compare/<mapa>_<idx>.png        # grid konfiguracji obok siebie, z podpisami
  plots/                          # detekcje/tracki na klatkę, hist conf, hist długości tracków
```
`<config>` = `imgsz<..>_conf<..>_tb<..>`. Po każdym runie: wiersz w Logu
niżej + checkbox.

## E2: cechy ruchu i grupy osób

Parametry: N, próg bezruchu (`static_threshold`), ε DBSCAN (`cluster_eps`). Nagrania: walking_people, PW.
Kryterium: czy mapy `static` / ruch (up+down+left+right) poprawnie oddzielają stojących od
idących, ocena autora na mapach (bez metryk). Wyniki → sec:wyniki-parametry. Wszystko z cache E1
(imgsz 1280, conf 0,25, L 30).

Zmiana planu (decyzja autora 2026-11-29): zamiast sweepu progów prędkości sweep progu bezruchu
(prędkości w km/h trudno zweryfikować bez pomiaru w terenie). Progi prędkości zostają bazowe
(slow ≤ 2, fast ≥ 3,5 km/h). Do poprawy w tekście pracy (sec:eksp-metodyka, sec:wyniki-parametry).
Próg bezruchu był stałą w `lib` (`DirectionUtil.STATIC_THRESHOLD` = 5 px, `WORLD_STATIC_THRESHOLD`
= 0,05 m), teraz parametr `MomentumTracker(static_threshold=, world_static_threshold=)`, domyślnie
bez zmian. Track jest „static”, gdy w oknie N klatek przesunął się mniej niż próg.

- [x] badane wartości (autor 2026-11-29): N 5/10/15/30, próg bezruchu 2/5/10 px (siatka 4 × 3), eps 40/80/120 px
- [x] `02_e2_motion/run.py` (`--sweep static`, `--sweep cluster_eps`; mapa `moving` liczona w `common/pipeline.py`)
- [x] sweep N × próg bezruchu — mapy `camera/directional/static` i `moving`, wszystkie 4 nagrania (run `results/02_e2_motion/20261129-231542_static`)
- [x] wybór N i progu bezruchu: **N 15, 10 px** (autor, 2026-12-01)
- [x] sweep cluster_eps — mapy grup "2", "3", N 15, 10 px (run `results/02_e2_motion/20261201-201742_cluster_eps`)
- [x] wybór cluster_eps: **120 px** (autor, 2026-12-01)
- [x] wybór wartości (N 15, próg bezruchu 10 px, cluster_eps 120 px)

## E3: zanik

Parametr: T½ (brak + wybrane wartości). Nagrania: walking_people, PW.
Kryterium: zachowanie mapy w czasie. Wyniki → sec:wyniki-parametry.

- [x] wartości (autor 2026-12-01): T½ brak / 5 / 10 / 20 s, klatki co 5 s + ostatnia, mapy kamera `directional/all`, `static`, `moving`
- [x] `03_e3_decay/run.py` (sekwencje `sequence/<mapa>.png`: wiersze T½, kolumny czas; `compare/`; `plots/mass_<nagranie>.png`)
- [x] sekwencje klatek w stałych odstępach dla każdego T½, 4 nagrania (run `results/03_e3_decay/20261201-224809_half_life`)
- [x] metryka pomocnicza: masa mapy w czasie (wykres) per T½
- [x] wybór wartości (autor 2026-12-03): zależnie od celu, 5 s / 10 s / brak lub 20 s (README E3)

## E4: wizualizacja

Parametry: σ, c_max (`fixed_max`). Nagrania: walking_people, PW.
Kryterium: czytelność mapy. Wyniki → sec:wyniki-parametry.
Tanie — tylko re-render tej samej surowej mapy (zapisać surową mapę `.npy`).

- [x] wartości (autor 2026-12-03): σ 5/15/25/40 px × c_max 3/5/10/20/50 (pełna siatka), mapa kamera `directional/all`, ostatnia klatka, T½ brak i 10 s (trasy, E3)
- [x] `04_e4_visualization/run.py` (replay raz na (nagranie, T½), potem tylko rysowanie; `compare/<T½>.png`: wiersze σ, kolumny c_max)
- [x] grid σ × c_max na ostatniej klatce, 4 nagrania (run `results/04_e4_visualization/20261203-200127_sigma_cmax`)
- [x] metryka pomocnicza: % pikseli w saturacji (255) per wariant (+ górna połowa skali, zabarwione), `e4_summary.csv`
- [x] wybór wartości (autor 2026-12-03): zależne od sceny i celu; PW bez zaniku σ 25 / c_max 5–10, σ 40 / c_max 10 (GM Fontanna do 20); dalej σ 25, c_max 10

## E5: widok z góry

Porównanie: mapy w obrazie vs widok z góry, prędkości km/h, `cluster_eps_meters` (odrzucone, autor 2026-12-03).
Nagrania: PW (homografia z pomiaru), pomocniczo walking_people.
Kryteria: zgodność ze ścieżkami ruchu, poprawność przypisania prędkości.
Wyniki → sec:wyniki-homografia.

- [x] pliki homografii JSON dla PW (format `core.helpers.homography_file`): wszystkie trzy są (`experiments/<nagranie>/homography.json`)
- [x] GM Fontanna: geometria niekorzystna (autor 2026-12-03): kadr w dużej części przy horyzoncie, plac to wąski pas; siatka ~98×72 m, ruch ~18×18 m (~5% siatki), 30 px/m (NOTES §1); przycięć do krawędzi nie sprawdzamy (autor 2026-12-03): pas na krawędzi = osoba wychodząca z kadru, stopy poza kadrem, środek dołu ramki na krawędzi kadru
- [x] mapy kamera vs birds-eye dla każdego typu (zestawienie obok siebie) (run `results/05_e5_birdseye/20261203-222647_views`, `--sweep views`)
- [x] ocena zestawienia kamera vs widok z góry (autor 2026-12-03): najlepiej oba widoki razem; trasy czytelniejsze w kamerze, stojące osoby daleko od kamery z góry (SK Fizyka); SK Golski dobra zgodność (osobne tory biegaczy, strażnik, chodnik vs trawa); GM Fontanna z góry słaba (homografia, ucięty tor, horyzont)
- [x] kierunki z góry w osiach świata kalibracji: zamierzone, zostaje; `world_static_threshold` 0,05 m zostaje (autor 2026-12-03)
- [x] rozkład prędkości km/h per nagranie (realistyczność: chód ~5, bieg ~10–15) (`05_e5_birdseye/speed.py`, `results/05_e5_birdseye/20261203-222647_views/speed`): przerwy w tracku zawyżają prędkość (NOTES §5); po korekcie biegacze ~16–17,5 km/h na 3 PW
- [x] ocena prędkości (autor 2026-12-03): tempo realne (drugie okrążenie najszybszej czołówki, średnia może być zawyżona); poprawka `lib` tak
- [x] poprawka `lib` `MomentumTracker`: czas okna z numerów klatek (run `results/05_e5_birdseye/20261203-231157_views`): prędkość = przeliczenie z klatek (≤ 1,5·10⁻⁶), zmieniają się tylko mapy prędkości (slow +2…+19%, fast −0,4…−7%)
- [x] wartości cluster_eps_meters (autor 2026-12-03): 0,5 / 1,0 / 1,5 m
- [x] σ / c_max w widoku z góry wyznaczyć eksperymentalnie (autor 2026-12-03): siatka widoku z góry dopasowana do rozmiaru klatki, skala px/m różna per nagranie (walking_people 67, SK Fizyka 59, GM Fontanna 30, SK Golski 54 px/m), więc σ w metrach: 0,1 / 0,25 / 0,5 / 1,0 m × c_max 5 / 10 / 20
- [x] `05_e5_birdseye/run.py` (`--sweep sigma`; `--sweep cluster_eps_m` usunięty po rezygnacji)
- [x] sweep σ (m) × c_max, widok z góry `directional/all`, ostatnia klatka, bez zaniku + referencja z kamery (σ 25 px, c_max 10) (run `results/05_e5_birdseye/20261203-210246_sigma`)
- [x] wybór σ / c_max dla widoku z góry: **σ 0,1 m, c_max 5** (autor 2026-12-03)
- [x] sweep cluster_eps_meters (run `results/05_e5_birdseye/20261203-211114_cluster_eps_m`; mapy grup w 4 wariantach rysowania, bo przy c_max 5 prawie puste)
- [x] wybór cluster_eps_meters (autor 2026-12-03): **rezygnacja**, sweep nic nie wnosi; jedyne jako tako poprawne: σ 0,1 m, c_max 1; mapy grup w widoku z góry nie badane dalej
- [x] rysunek kalibracji: klatka 0 PW z czworokątem homografii, wierzchołki 1–4 z punktami w metrach (`05_e5_birdseye/calibration.py`, run `results/05_e5_birdseye/20261205-121149_calibration`); x/y z EPSG:2180 zamienione przez autora przy wpisywaniu (układ projektu: (0; 0) lewy górny róg)
- [x] zestawienie: rzut kalibracji obok zrzutu z Geoportalu (`<nagranie>/geoportal.png`, autor): czerwony wielokąt pomiaru wykryty automatycznie, wierzchołki dopasowane do punktów świata (podobieństwo bez odbicia, mapa na północ = układ projektu), kadr 16:9 (`<nagranie>_pair.png`); zgodność punktów `homography.json` z geometrią mapy RMS 0,11 / 0,21 / 0,36 m (SK Fizyka / GM Fontanna / SK Golski)

## E6: porównanie z Ultralytics Heatmaps

Mapa systemu bez zaniku vs `ultralytics.solutions.Heatmap`, ten sam model detektora.
Nagrania: wszystkie. Kryteria: ciągłość trajektorii, zgodność ze ścieżkami ruchu.

- [x] ustawienia modułu Ultralytics (decyzja autora 2026-12-03): `colormap=cv2.COLORMAP_JET` (domyślny DEEPGREEN), `region=None`, `classes=[0]`, `conf=0.25`, `iou=0.7`, tracker YAML z E1, `line_width=1` (przy `region=None` bez wpływu), `imgsz=1280` przez `track_add_args` (brak pola w `SolutionConfig`); porównanie nakładki 0,5/0,5 z ich wyjścia
- [x] skrypt Ultralytics Heatmaps (te same imgsz/conf/tracker co wybrane w E1): `06_e6_ultralytics/run.py` (`uv run --with shapely`); tracki identyczne z replayem na cache (kontrola w runie)
- [x] zestawienie ostatnich klatek: system vs Ultralytics, per nagranie: `results/06_e6_ultralytics/20261203-232740_compare/compare/`; ocena: autor

## E7: wydajność

Zmiana planu (autor 2026-12-04): pełny potok z zapisem wszystkich map co klatkę
trwałby ~7,5 h (wizualizacja + zapis = 94–98% czasu klatki), więc 3 izolowane
fazy, tylko 4K (SK Golski) i Full HD (walking_people); pozostałe PW mają tę samą
rozdzielczość. 3 przebiegi, każdy w osobnym procesie, średnia ± std, szczytowa
pamięć `/usr/bin/time -l`. Nie mierzyć wczytania wag ani ffmpeg. Bez zaniku
(poza wariantem T½ 10 s). Szczegóły: `07_e7_performance/README.md`.

- [x] narzędzie pomiaru pamięci: `/usr/bin/time -l` (maximum resident set size), decyzja autora 2026-11-24
- [x] skrypt `07_e7_performance/run.py`, fazy:
  - `detect`: YOLO + BoT-SORT bez cache, czasy osobno (dekodowanie / preprocess / inference / postprocess / tracking)
  - `vis`: rysowanie i zapis PNG jednej mapy na widok (kamera i z góry directional/all), mapy z cache poza pomiarem; czas na mapę ~stały
  - `algo`: tylko algorytmy na cache detekcji i trackach, bez wizualizacji i zapisu; warianty: sam momentum, directional (kamera, z góry), prędkość ≥ 10 km/h (kamera, z góry), grupy (kamera, z góry), directional z T½ 10 s, logika up AND ≥ 10 km/h, wszystkie mapy naraz
  - uwaga do pracy: directional liczy zawsze 6 map (celowo, operator przełącza filtry bez utraty kontekstu), więc „directional all” = koszt wszystkich map kierunkowych
- [x] run: 3 przebiegi (run `results/07_e7_performance/20261204-233510_detect_vis_algo`, 72 procesy, 31,5 min, `caffeinate`)
- [x] tabele: detect (ms/kl. etapów, fps, RSS), vis (ms na mapę: rysowanie, zapis, rozmiar PNG), algo (ms/kl. wariantu, pamięć map, RSS) — `07_e7_performance/README.md`
- [ ] tekst pracy: `eksperymenty.tex` l. 48 i 219 opisują pełny potok z zapisem wszystkich wariantów, nieaktualne po zmianie planu (3 fazy, 2 nagrania); wydajność potoku = suma czasów etapów, omówiona w pracy (autor 2026-12-05)

## Log

| Data | Etap | Run (`results/...`) | Notatka |
|---|---|---|---|
| 2026-11-24 | – | – | plan utworzony |
| 2026-11-24 | – | – | baza detekcji conf=0.25, imgsz=640; pamięć E7: `/usr/bin/time -l` |
| 2026-11-26 | – | – | każdy run zapisuje dane poboczne (detekcje, fps, RSS itd.); E1: klatki YOLO z ramkami + heatmapy |
| 2026-11-28 | – | – | homografia walking_people do JSON; NOTES.md §1: problem horyzontu w widoku z góry |
| 2026-11-28 | E1 | – | wartości: imgsz 640/960/1280/1920, conf 0,1/0,15/0,25/0,4, tb 1/5/10/20; interakcja conf z progami BoT-SORT opisana w E1 |
| 2026-11-28 | E0 | `results/00_e0_infra/20261128-232421_walking_people_imgsz640`, `..._232514_gm_fontanna_imgsz640` | infrastruktura gotowa; cache == `model.track()` (ID identyczne); poprawione 2 bugi w `lib` (NOTES §2) |
| 2026-11-28 | E1 | – | decyzje: conf wariant A, tb 30 w sweepie, PW całe; wszystkie nagrania i homografie PW dostępne; propozycja odstępu klatek z zanikiem: co 2 s |
| 2026-11-29 | E1 | `results/01_e1_detection/20261128-233444_imgsz` | sweep imgsz (16 konf.): det/kl. ×1,5–2,4 (640→1920), fps YOLO 55→12, RSS +~330 MB; fragmentacja (tracki < 1 s) rośnie przy 1280/1920; wybór imgsz: autor |
| 2026-11-29 | E1 | `results/01_e1_detection/20261128-233444_imgsz` | wybrano imgsz = 1280 (autor); uzasadnienie + tabele 960→1280 i 1280→1920 w `01_e1_detection/README.md`; następny: sweep conf przy imgsz 1280 |
| 2026-11-29 | E1 | `results/01_e1_detection/20261129-182810_conf`, `results/01_e1_detection/20261129-191533_conf_nofuse` | sweep conf (imgsz 1280, tb 30): 0,10–0,25 identyczne tracki (etap 2 BYTE martwy przez `fuse_score`), 0,40 gorsza ciągłość; kontrolnie `fuse_score: False` (lepsza ciągłość przy niskim conf), autor zostawia `fuse_score: True`; wybrano conf = 0,25; następny: sweep track_buffer (imgsz 1280, conf 0,25) |
| 2026-11-29 | E1 | `results/01_e1_detection/20261129-212549_track_buffer` | sweep track_buffer (imgsz 1280, conf 0,25, L 1/5/10/20/30): ciągłość rośnie z L z malejącym zyskiem (płasko przy 20–30), tracki/klatkę +1–4%, fragmentacja SK Golski niezależna od L; wybrano L = 30 (autor); wybór wartości E1 zakończony |
| 2026-11-29 | E2 | `results/02_e2_motion/20261129-231542_static` | zmiana planu: próg bezruchu zamiast progów prędkości (autor); próg jako parametr `MomentumTracker` w `lib`; sweep N 5/10/15/30 × próg 2/5/10 px, 4 nagrania; udział static w masie map 0,3–32%; wybór: autor na mapach |
| 2026-12-01 | E2 | `results/02_e2_motion/20261129-231542_static` | wnioski autora: N i próg bezruchu idą w parze (próg dotyczy przemieszczenia w oknie N, krótszy bufor = niższy próg); walking_people: kamera drga, 2 px odpada; zapis w `02_e2_motion/README.md`; wybór N i progu: autor |
| 2026-12-01 | E2 | `results/02_e2_motion/20261129-231542_static` | wybrano N = 15, próg bezruchu = 10 px (autor); dopisane ograniczenie: próg w px zależy od rozdzielczości (PW 4K vs walking_people 1080p); następny: sweep cluster_eps (N 15, 10 px) |
| 2026-12-01 | E2 | `results/02_e2_motion/20261201-201742_cluster_eps` | sweep cluster_eps 40/80/120 px (N 15, próg 10 px), 4 nagrania; masa mapy "2" rośnie z eps, "3" przy 40 px prawie pusta; wybór: autor na mapach |
| 2026-12-01 | E2 | `results/02_e2_motion/20261201-201742_cluster_eps`, `results/02_e2_motion/20261201-210036_cluster_eps_sizes4-5-8` | test grup 4/5/8 na GM Fontanna (eps 80: max grupa 3 os., eps 120: max 7 os.); wybrano cluster_eps = 120 px (autor): najlepsze na PW 4K, na walking_people smugi; PW priorytet; wybór wartości E2 zakończony |
| 2026-12-01 | E3 | `results/03_e3_decay/20261201-224809_half_life` | sweep T½ brak/5/10/20 s (E1 + E2 wybrane), 4 nagrania, mapy all/static/moving, klatki co 5 s; masa końcowa vs brak zaniku: 30–44% / 50–64% / 69–79%; T½ 5 s stabilizuje masę; max piksela ≫ c_max 3 (nasycenie maskuje zanik); próg zerowania 0,01 nie działa w ~30 s (NOTES §4); wybór: autor |
| 2026-12-03 | E3 | `results/03_e3_decay/20261201-224809_half_life` | wnioski autora: brak jednej najlepszej T½, zależy od zagęszczenia i celu; 5 s chwilowe natężenie (czerwień = nagłe zagęszczenie), 10 s najczęstsze trasy, 20 s / brak długi okres; zapis w `03_e3_decay/README.md`; E3 zakończony |
| 2026-12-03 | E4 | `results/04_e4_visualization/20261203-200127_sigma_cmax` | siatka σ 5/15/25/40 × c_max 3/5/10/20/50, ostatnia klatka, T½ brak i 10 s, 4 nagrania; c_max 50 bez koloru w górnej połowie skali; saturacja rośnie z σ; GM Fontanna (gęsto) σ 40/c_max 3: 43% zabarwionych w saturacji; wybór: autor |
| 2026-12-03 | E4 | `results/04_e4_visualization/20261203-200127_sigma_cmax` | wnioski autora: σ 5 = tory ruchu (odpada); wyższa σ wymaga wyższego c_max; zależne od sceny i celu; PW bez zaniku dobre 25/5, 25/10, 40/10, GM Fontanna też 40/20; dalej σ 25, c_max 10 (wspólne dla PW); E4 zakończony |
| 2026-12-03 | E5 | `results/05_e5_birdseye/20261203-210246_sigma` | siatka z góry dopasowana do klatki, skala 30–67 px/m per nagranie, więc σ w metrach; sweep σ 0,1/0,25/0,5/1,0 m × c_max 5/10/20; GM Fontanna niekorzystna geometria (NOTES §1, uwaga autora); prędkości PW p90 ~20 km/h, p99 do 38 (do sprawdzenia); wybór σ: autor |
| 2026-12-03 | E5 | `results/05_e5_birdseye/20261203-210246_sigma` | wybrano σ 0,1 m, c_max 5 dla widoku z góry (autor); następny: sweep cluster_eps_meters 0,5/1,0/1,5 m |
| 2026-12-03 | E5 | `results/05_e5_birdseye/20261203-211114_cluster_eps_m` | sweep cluster_eps_meters 0,5/1,0/1,5 m; masa grup przy 120 px w kamerze ≈ między 1,0 a 1,5 m; eps 0,5 m: grupy 3 prawie brak; mapy grup przy c_max 5 prawie puste (1–3% masy all), dodane warianty σ 0,1/0,25 m × c_max 1/2; wybór: autor |
| 2026-12-03 | E5 | `results/05_e5_birdseye/20261203-211114_cluster_eps_m` | autor: rezygnacja z cluster_eps_meters (nic nie wnosi; jedyne jako tako poprawne σ 0,1 m / c_max 1); sweep usunięty z `run.py` |
| 2026-12-03 | E5 | `results/05_e5_birdseye/20261203-222647_views` | kamera vs widok z góry, wszystkie typy (kamera σ 25/c_max 10, z góry σ 0,1 m/c_max 5, grupy c_max 3 / 1); masa = długość drogi w px (linie), nie liczba punktów; kierunki z góry w osiach świata (nie odpowiadają kamerze); static z góry ~40% masy kamery (world_static_threshold 0,05 m nie badany); pas przycięcia na dolnej krawędzi kamery; ocena: autor |
| 2026-12-03 | E5 | `results/05_e5_birdseye/20261203-222647_views` | ocena autora: najlepiej połączenie widoków (trasy w kamerze, dalekie stojące osoby z góry); GM Fontanna z góry słaba (homografia, ucięty tor, horyzont) |
| 2026-12-03 | E5 | – | autor: kierunki z góry w osiach świata zamierzone; world_static_threshold 0,05 m zostaje; przycięć do krawędzi nie sprawdzamy (osoba wychodząca z kadru, stopy poza kadrem) |
| 2026-12-03 | E5 | `results/05_e5_birdseye/20261203-222647_views/speed` | rozkład prędkości: `lib` dzieli przez liczbę punktów, nie klatek; przerwy w tracku (10–28% punktów) zawyżają, max 189 → 53 km/h po korekcie (NOTES §5); biegacze ~16–17,5 km/h na 3 PW; GM Fontanna 32% > 20 km/h na dolnej krawędzi kadru; ocena: autor |
| 2026-12-03 | E5 | `results/05_e5_birdseye/20261203-231157_views` | autor: tempo biegaczy realne (drugie okrążenie czołówki); poprawka `lib` MomentumTracker (czas z numerów klatek, NOTES §5), zweryfikowana; mapy prędkości slow +2…+19%, fast −0,4…−7%, reszta bez zmian |
| 2026-12-03 | E6 | – | ustawienia Ultralytics Heatmap (autor): JET, region None, classes [0], conf 0,25, iou 0,7, tracker E1, imgsz 1280 przez `track_add_args`, line_width 1; porównanie nakładki z ich wyjścia; ich mapa: +2 w kole wpisanym w bbox, bez zaniku, min-max co klatkę |
| 2026-12-03 | E6 | `results/06_e6_ultralytics/20261203-232740_compare` | system vs Ultralytics Heatmap, 4 nagrania, ostatnia klatka; tracki identyczne (wszystkie pary kl./ID, bbox ±2e-4 px), różnice tylko z budowy mapy; UL: max mapy od stojących (868–2386), trasy ruchu po min-max w niebieskiej części skali; ocena: autor |
| 2026-12-04 | E6 | `results/06_e6_ultralytics/20261203-232740_compare` | ocena autora: system lepszy; stała skala (c_max) zamiast min-max pozwala stopniować trasy ruchu, w UL dominują stojący (ślad ruchu ~4–5% max); punkt styku z podłożem naturalniejszy niż koło w środku ramki (częściowo subiektywnie); UL bez zaniku; NOTES §6 |
| 2026-12-04 | E7 | `results/07_e7_performance/20261204-224051_stages_f20` | smoke potoku „wszystko naraz” (20 kl.): wizualizacja + zapis PNG = 94–98% czasu klatki (4K: 2,5 s + 2,1 s/kl.), YOLO ~50 ms, algorytmy ~55 ms; pełny run ~7,5 h, odrzucone |
| 2026-12-04 | E7 | – | zmiana planu (autor): 3 izolowane fazy detect / vis / algo, SK Golski (4K) + walking_people (FHD), 10 wariantów algorytmów; skrypt gotowy, run odpala autor po restarcie |
| 2026-12-04 | E7 | `results/07_e7_performance/20261204-232858_detect_vis_algo_f30` | smoke nowego `run.py` (1 przebieg, 30 kl., 3 fazy, 2 nagrania, 10 wariantów): bez błędów, wszystkie tabele i wykresy; YOLO ~40 ms/kl. (FHD i 4K, imgsz 1280); `all` 34 ms (FHD) / 19 ms (4K) na 30 kl., zanik 4K 36 ms; liczby tylko orientacyjne, pełny run: autor |
| 2026-12-05 | E7 | `results/07_e7_performance/20261204-233510_detect_vis_algo` | pełny run (3 przebiegi, std < 1,5%): detekcja+tracking 23,6 fps FHD / 23,0 fps 4K (inference 38 ms niezależnie od rozdz.); jedna mapa kamera 74 ms FHD / 407 ms 4K (PNG 16 MB), z góry 23 / 37 ms; algorytmy `all` 30 ms FHD / 25 ms 4K (zależne od liczby osób: 34 vs 8 pkt/kl.), zanik T½ 10 s +7 / +27 ms; RSS do 1,2 GB (algo) / 1,4 GB (vis 4K); tabele w README E7 |
| 2026-12-05 | E7 | – | NOTES §7: wąskie gardło = wizualizacja i zapis (jedna mapa kamera 4K 407 ms vs detekcja 43,5 ms); autor: wydajność potoku w pracy jako suma czasów etapów; kierunek rozwoju: wysyłać samą warstwę mapy zamiast klatki z nakładką |
| 2026-12-05 | – | – | autor: mapy ROI / linii wirtualnych i złożenia logiczne poza oceną jakościową (usunięte z zakresu w `eksperymenty.tex` l. 12 i TODO); kryterium artefaktów detekcji/śledzenia pokryte istniejącymi obserwacjami (NOTES §1, §3, §5, E1 fragmentacja SK Golski, E2 drgania kamery) |
| 2026-12-05 | E5 | `results/05_e5_birdseye/20261205-121149_calibration` | rzuty punktów homografii na klatkę 0 trzech PW (czworokąt, wierzchołki z metrami) + zrzuty Geoportalu przycięte 16:9 z ponumerowanymi wierzchołkami, zestawienia obok siebie; punkty z pliku vs mapa: RMS 0,11–0,36 m |
