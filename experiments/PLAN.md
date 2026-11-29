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
  - mapy z zanikiem: klatki co stały odstęp czasu. Propozycja (2026-11-28):
    **co 2 s** + ostatnia klatka (walking_people ~13,6 s → 7 klatek, PW
    ~30 s → 15–16 klatek). `[!]` potwierdzić przed E3 (E1/E2 nie potrzebują).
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
| N | – | E2 | – | – |
| progi prędkości | – | E2 | – | – |
| cluster_eps | – | E2 | – | – |
| half_life_time | – | E3 | – | – |
| sigma | – | E4 | – | – |
| fixed_max | – | E4 | – | – |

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
- [ ] klatki z artefaktami, wskazane przez metryki (skoki liczby detekcji, krótkie tracki, nowe ID): ramki YOLO + heatmapa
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

Parametry: N, progi filtrów prędkości, ε DBSCAN (`cluster_eps`). Nagrania: walking_people, PW.
Kryteria: ciągłość trajektorii, poprawność przypisania ruchu do wariantów.
Wyniki → sec:wyniki-parametry. Wszystko z cache E1.

- [!] badane wartości: TODO autora (propozycja: N 5/15/30; eps 40/80/120 px)
- [ ] sweep N — mapy kierunkowe (up/down/left/right/static)
- [ ] sweep progów prędkości — slow/fast; histogram prędkości km/h jako pomoc do wyboru progów
- [ ] sweep cluster_eps — mapy grup "2", "3"
- [ ] wybór wartości

## E3: zanik

Parametr: T½ (brak + wybrane wartości). Nagrania: walking_people, PW.
Kryterium: zachowanie mapy w czasie. Wyniki → sec:wyniki-parametry.

- [!] wartości T½ i odstęp klatek: TODO autora (propozycja: brak/2/5/10 s, klatki co 2 s)
- [ ] sekwencje klatek w stałych odstępach dla każdego T½
- [ ] metryka pomocnicza: masa mapy w czasie (wykres) per T½
- [ ] wybór wartości

## E4: wizualizacja

Parametry: σ, c_max (`fixed_max`). Nagrania: walking_people, PW.
Kryterium: czytelność mapy. Wyniki → sec:wyniki-parametry.
Tanie — tylko re-render tej samej surowej mapy (zapisać surową mapę `.npy`).

- [!] wartości: TODO autora (propozycja: σ 5/15/25/40 px; c_max 1/3/5/10)
- [ ] grid σ × (c_max bazowe) i c_max × (σ bazowe) na ostatniej klatce
- [ ] metryka pomocnicza: % pikseli w saturacji (255) per wariant
- [ ] wybór wartości

## E5: widok z góry

Porównanie: mapy w obrazie vs widok z góry, prędkości km/h, `cluster_eps_meters`.
Nagrania: PW (homografia z pomiaru), pomocniczo walking_people.
Kryteria: zgodność ze ścieżkami ruchu, poprawność przypisania prędkości.
Wyniki → sec:wyniki-homografia.

- [x] pliki homografii JSON dla PW (format `core.helpers.homography_file`): wszystkie trzy są (`experiments/<nagranie>/homography.json`)
- [ ] GM Fontanna: sprawdzić artefakty przy horyzoncie (punkty przycięte do krawędzi siatki), zob. NOTES.md §1
- [ ] mapy kamera vs birds-eye dla każdego typu (zestawienie obok siebie)
- [ ] rozkład prędkości km/h per nagranie (realistyczność: chód ~5, bieg ~10–15)
- [!] wartości cluster_eps_meters: TODO autora (propozycja 0,5/1,0/1,5 m)
- [ ] sweep cluster_eps_meters

## E6: porównanie z Ultralytics Heatmaps

Mapa systemu bez zaniku vs `ultralytics.solutions.Heatmap`, ten sam model detektora.
Nagrania: wszystkie. Kryteria: ciągłość trajektorii, zgodność ze ścieżkami ruchu.

- [!] pozostałe ustawienia modułu Ultralytics (colormap, region, itd.): TODO autora
- [ ] skrypt Ultralytics Heatmaps (te same imgsz/conf/tracker co wybrane w E1)
- [ ] zestawienie ostatnich klatek: system vs Ultralytics, per nagranie

## E7: wydajność

fps (klatki / czas `perf_counter` wokół pętli) + szczytowa pamięć, 3 przebiegi, średnia + rozrzut.
Pełny potok: detekcja + tracking + wszystkie mapy + rysowanie i zapis klatek wszystkich wariantów.
**Bez cache.** Nie mierzyć wczytania wag ani ffmpeg. Nagrania: wszystkie.

- [x] narzędzie pomiaru pamięci: `/usr/bin/time -l` (maximum resident set size), decyzja autora 2026-11-24
- [ ] skrypt pełnego potoku (jak `lib/main.py`, z wartościami z E1–E4)
- [ ] 3 przebiegi × nagranie, bez innych obciążeń
- [ ] tabela: nagranie, klatki, czas, fps (śr ± std), RSS max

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
