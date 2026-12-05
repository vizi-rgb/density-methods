# E7: wydajność (3 izolowane fazy)

Rozdzielczości: 4K (SK Golski, 3840×2160, 618 kl.) i Full HD (walking_people,
1920×1080, 341 kl.). Pozostałe PW mają tę samą rozdzielczość, różnice
niewielkie, więc pomijane (decyzja autora 2026-12-04). 3 przebiegi na
(fazę, nagranie, wariant), każdy w osobnym procesie pod `/usr/bin/time -l`
(szczytowa pamięć = maximum resident set size).

```bash
cd experiments
uv run --project ../lib python 07_e7_performance/run.py                        # wszystkie fazy, 3 przebiegi
uv run --project ../lib python 07_e7_performance/run.py --phases detect        # jedna faza
uv run --project ../lib python 07_e7_performance/run.py --phases algo --variants cam_cluster,all
# smoke: --reps 1 --max-frames 30 --pause 0
```

Uruchamiać na świeżo uruchomionym komputerze, bez innych obciążeń, na zasilaczu.
Między procesami `--pause 5` s. Szacunek całości: ~45–60 min (najdłużej
wizualizacja 4K, ~5 min na przebieg).

## Fazy

| Faza | Wejście | Mierzone (na klatkę) | Poza pomiarem |
|---|---|---|---|
| `detect` | wideo, bez cache | YOLO: `next()` na strumieniu `predict` (dekodowanie + preprocess + inference + postprocess z `raw.speed`, dekodowanie/reszta = różnica); tracking BoT-SORT osobno | wagi, przygotowanie predyktora i rozgrzewka (jeden `predict` na pierwszej klatce) |
| `vis` | cache detekcji (E1) | jedna mapa na widok: rysowanie (rozmycie, colormap, nakładka) i zapis PNG osobno; kamera directional/all, z góry directional/all | tracking, mapy, dekodowanie klatki, kasowanie PNG |
| `algo` | cache detekcji + tracki policzone przed pętlą | `MomentumTracker` + mapy wariantu (decay, handle, flush) + `get_heatmap()` (+ logika) | detekcja, tracking, wizualizacja, zapis |

Czas rysowania i zapisu mapy jest prawie stały (obraz stałego rozmiaru), więc
koszt N map ≈ N × koszt jednej. Zapis do cache systemu plików (bez `fsync`),
więc mierzy głównie kodowanie PNG. Zostaje ostatnia klatka z przebiegu 1.

## Warianty algorytmów (`algo`)

| Wariant | Co |
|---|---|
| `momentum` | sam `MomentumTracker` (prędkość, kierunek, homografia), bez mapy |
| `cam_directional` | kamera, directional |
| `bev_directional` | z góry, directional |
| `cam_speed10` | kamera, prędkość ≥ 10 km/h (jeden filtr) |
| `bev_speed10` | z góry, prędkość ≥ 10 km/h |
| `cam_cluster` | kamera, grupy (DBSCAN, eps 120 px) |
| `bev_cluster` | z góry, grupy (DBSCAN, eps 1,0 m, domyślne `lib`) |
| `cam_directional_decay10` | kamera, directional z zanikiem T½ 10 s |
| `cam_logic_up_and_speed10` | kamera: `HeatmapLogic(up).and_(prędkość ≥ 10 km/h)` co klatkę |
| `all` | wszystko, co system liczy dla PW: directional, speed (slow ≤ 2 / fast ≥ 3,5 km/h), cluster, oba widoki (bez ROI/tripwire, PW ich nie ma) |

Każdy wariant ma własny `MomentumTracker`, więc koszt ruchu wchodzi w każdy
wariant. `momentum` pozwala go odjąć.

**Uwaga do directional:** klasa directional w `lib` zawsze liczy wszystkie 6
map (up / down / left / right / static / all). Czas „directional all” to więc
koszt wyliczenia wszystkich map kierunkowych, nie samej `all`. To celowa
decyzja projektowa: operator może szybko przełączać się między filtrami bez
utraty kontekstu (mapy pozostałych kierunków są już policzone od początku
nagrania).

## Wyniki

Pliki runu: `e7_<faza>_runs.csv` (1 wiersz = proces), `e7_<faza>_table.csv`
(średnia ± std po przebiegach), `plots/{detect,vis,algo}.png`, per proces
`per_frame.csv`, `summary.json`, `time_l.txt`. W `algo` dodatkowo `maps_mb`
(pamięć tablic map) i korelacja czasu klatki z liczbą punktów.

Wcześniejszy smoke wersji „wszystko naraz” (20 kl., `results/07_e7_performance/20261204-224051_stages_f20`):
wizualizacja + zapis wszystkich map = 94–98% czasu klatki (GM Fontanna 4K,
20 map: 2,5 s + 2,1 s na klatkę; YOLO ~50 ms, algorytmy ~55 ms). Stąd podział
na fazy.

Run: `results/07_e7_performance/20261204-233510_detect_vis_algo` (2026-12-04,
3 przebiegi × 24 konfiguracje = 72 procesy, 31,5 min). Środowisko (`env.json`):
Apple M4 Pro, 12 rdzeni, 24 GB, macOS 26.5.2, Python 3.13.12, torch 2.11.0,
ultralytics 8.4.37, OpenCV 4.13.0, `device=cpu`. Rozrzut między przebiegami
mały (std < 1,5% średniej), więc w tabelach tylko średnie.

### detect (YOLO26n, imgsz 1280, BoT-SORT; ms na klatkę)

| Nagranie | Rozdz. | Kl. | YOLO | w tym inference | preprocess | dekod. + reszta | tracking | klatka | fps | szczyt. RSS |
|---|---|---|---|---|---|---|---|---|---|---|
| walking_people | 1920×1080 | 341 | 41,3 | 38,3 | 2,3 | 0,6 | 1,13 | 42,4 | 23,6 | 785 MB |
| SK Golski | 3840×2160 | 617 | 43,0 | 38,4 | 3,0 | 1,6 | 0,49 | 43,5 | 23,0 | 1186 MB |

Inference nie zależy od rozdzielczości nagrania (obraz skalowany do 1280),
4K dokłada tylko dekodowanie i skalowanie (+1,7 ms). Tracking zależy od liczby
osób (walking_people ~34 punkty/kl., SK Golski ~8).

### vis (jedna mapa directional/all; ms na mapę)

| Nagranie | Widok | Rysowanie | Zapis PNG | Razem | PNG | szczyt. RSS |
|---|---|---|---|---|---|---|
| walking_people | kamera | 50,0 | 24,1 | 74,1 | 1,3 MB | 653 MB |
| walking_people | z góry | 13,9 | 9,0 | 22,9 | 0,3 MB | |
| SK Golski | kamera | 217,5 | 189,8 | 407,3 | 16,0 MB | 1404 MB |
| SK Golski | z góry | 26,5 | 10,3 | 36,8 | 0,15 MB | |

Jedna mapa w kamerze 4K (407 ms) kosztuje ~9× więcej niż cała detekcja
i śledzenie klatki (43,5 ms). Rysowanie skaluje się z liczbą pikseli
(FHD → 4K: ×4,3). Koszt N map ≈ N × koszt jednej.

### algo (ms na klatkę; pamięć = tablice map wariantu)

| Wariant | walking_people (FHD, ~34 pkt/kl.) | mapy | RSS | SK Golski (4K, ~8 pkt/kl.) | mapy | RSS |
|---|---|---|---|---|---|---|
| `momentum` | 0,49 | 0 MB | 460 MB | 0,12 | 0 MB | 750 MB |
| `cam_directional` | 11,64 | 47 MB | 516 MB | 10,87 | 190 MB | 972 MB |
| `bev_directional` | 11,52 | 46 MB | 512 MB | 5,99 | 103 MB | 837 MB |
| `cam_speed10` | 0,49 | 8 MB | 461 MB | 2,04 | 32 MB | 814 MB |
| `bev_speed10` | 0,74 | 8 MB | 461 MB | 1,20 | 17 MB | 751 MB |
| `cam_cluster` | 0,77 | 63 MB | 481 MB | 0,38 | 190 MB | 758 MB |
| `bev_cluster` | 1,01 | 23 MB | 470 MB | 0,44 | 34 MB | 751 MB |
| `cam_directional_decay10` | 18,36 | 47 MB | 518 MB | 37,44 | 190 MB | 970 MB |
| `cam_logic_up_and_speed10` | 13,61 (logika 1,84) | 55 MB | 561 MB | 20,33 (logika 7,44) | 221 MB | 1162 MB |
| `all` | 29,88 | 210 MB | 645 MB | 25,29 | 614 MB | 1215 MB |

Wnioski:
- Algorytmy map to ułamek kosztu potoku: wszystkie mapy naraz 25–30 ms na
  klatkę, mniej niż detekcja (42–44 ms). Wąskie gardło to wizualizacja i zapis.
- `MomentumTracker` pomijalny (0,1–0,5 ms).
- Czas map zależy od liczby osób i rozmiaru mapy: walking_people (FHD, 4×
  więcej punktów) w `all` wolniejszy niż SK Golski (4K). Korelacja czasu
  klatki z liczbą punktów 0,23–0,64 (FHD), 0,48–0,89 (4K).
- Zanik T½ 10 s to mnożenie całych tablic co klatkę: +6,7 ms (FHD),
  +26,6 ms (4K) względem directional bez zaniku, rośnie z rozdzielczością.
- Logika (up AND ≥ 10 km/h) liczona co klatkę: 1,8 ms (FHD), 7,4 ms (4K).
- Widok z góry tańszy w 4K (mniejsza siatka), w FHD ~jak kamera.
- Pamięć map: do 614 MB (`all`, 4K); szczytowy RSS procesu do 1,2 GB
  (algo) / 1,4 GB (vis 4K).
