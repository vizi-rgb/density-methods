# E2: cechy ruchu i grupy osób

Parametry: N (`momentum_buffer_size`), próg bezruchu (`static_threshold`),
ε DBSCAN (`cluster_eps`). Nagrania: walking_people + 3 PW (całe). Wszystko
z cache E1 (imgsz 1280, conf 0,25, L 30).

Kryterium: czy mapy `static` i `moving` (= up + down + left + right)
poprawnie oddzielają stojących od idących. Ocena autora na mapach, bez
metryk.

Zmiana względem planu (decyzja autora 2026-11-29): zamiast progów prędkości
badany jest próg bezruchu. Prędkości w km/h trudno zweryfikować bez pomiaru
w terenie. Progi prędkości zostają bazowe (slow ≤ 2, fast ≥ 3,5 km/h).

| Sweep | Wartości | Stałe |
|---|---|---|
| static | N 5 / 10 / 15 / 30 × próg 2 / 5 / 10 px (siatka) | E1 |
| cluster_eps | 40 / 80 / 120 px | wybrane N i próg |

```bash
cd experiments
uv run --project ../lib python 02_e2_motion/run.py --sweep static
uv run --project ../lib python 02_e2_motion/run.py --sweep cluster_eps --n <..> --static-px <..>
```

## Metoda

- Track jest „static”, gdy w oknie ostatnich N klatek przesunął się mniej
  niż próg (`DirectionUtil.get_direction_label`). Próg był stałą w `lib`
  (5 px, 0,05 m w widoku z góry). Teraz jest parametrem
  `MomentumTracker(static_threshold=, world_static_threshold=)`, domyślnie
  bez zmian.
- Mapa `moving` liczona w `common/pipeline.py` (nie w `lib`) jako suma map
  up / down / left / right.
- Mapy bez zaniku, wizualizacja bazowa (σ 25, c_max 3, α 0,5).

## Wyniki runu (`results/02_e2_motion/<stamp>_<sweep>/`)

- `e2_summary.csv`: 1 wiersz = (nagranie, konfiguracja), w tym masa map
  `static` / `moving` i `static_share_pct`.
- `<nagranie>/<config>/`: `per_frame.csv`, `tracks.csv` (kolumna
  `direction`), `summary.json`, `maps_last.npz`, `frames/<mapa>/<last>.png`.
- `<nagranie>/compare/camera__directional__{static,moving}_<last>.png`:
  siatka, wiersze N, kolumny próg.

## Run: sweep static (2026-11-29, `results/02_e2_motion/20261129-231542_static`)

Udział `static` w masie map (`static` / (`static` + `moving`)):

| Nagranie | N 30, 2 px | N 15, 5 px (baza) | N 5, 10 px |
|---|---|---|---|
| walking_people | 0,5% | 4,6% | 32,0% |
| SK Fizyka | 1,2% | 3,4% | 5,8% |
| GM Fontanna | 0,4% | 2,7% | 6,0% |
| SK Golski | 0,3% | 1,3% | 3,7% |

Pełna siatka: `e2_summary.csv`.

### Wnioski (autor, 2026-12-01)

- **N i próg bezruchu idą w parze.** Próg dotyczy przemieszczenia w oknie N
  klatek, więc faktycznie jest progiem prędkości: v = próg / (N / fps).
  Im krótszy bufor, tym mniejszy może (i powinien) być próg. Przy krótkim
  buforze i wysokim progu idący są oznaczani jako stojący. Na walking_people
  przy N 5, 10 px widać smugi `static` wzdłuż ścieżek w dalszej części
  kadru, gdzie idący przesuwa się o kilka pikseli.

  Równoważny próg prędkości [px/s] przy 25 fps (walking_people), przy
  20 fps (PW) × 0,8:

  | N | 2 px | 5 px | 10 px |
  |---|---|---|---|
  | 5 | 10 | 25 | 50 |
  | 10 | 5 | 12,5 | 25 |
  | 15 | 3,3 | 8,3 | 16,7 |
  | 30 | 1,7 | 4,2 | 8,3 |

- **walking_people: kamera lekko drga, więc próg 2 px odpada.** Drgania
  przesuwają punkty stojących o więcej niż 2 px i stojąca grupa (lewy dół
  kadru) prawie znika z mapy `static`.
- Próg w pikselach jest jednakowy dla całego kadru, a przemieszczenie
  w pikselach maleje z odległością od kamery. Dalecy idący łatwiej wpadają
  do `static` niż bliscy.
- **Próg w pikselach zależy od rozdzielczości wideo, więc nie jest
  wiarygodnym sposobem określania bezruchu.** To samo przesunięcie osoby
  daje 2× więcej pikseli w 4K (PW, 3840 × 2160) niż w 1080p (walking_people,
  1920 × 1080). Ten sam próg oznacza więc inne zachowanie zależnie od
  nagrania, a do tego zależy od fps (okno N w klatkach) i perspektywy.
  Próg w pikselach trzeba by dobierać osobno dla każdej kamery.

### Decyzja: N = 15, próg bezruchu = 10 px (autor, 2026-12-01)

N bez zmian względem bazy (15 kl. = 0,6 s przy 25 fps, 0,75 s przy
20 fps), próg podniesiony z 5 do 10 px (≈ 16,7 px/s przy 25 fps,
13,3 px/s przy 20 fps). Ograniczenie: próg w pikselach zależy od
rozdzielczości, fps i perspektywy (wyżej).

## Run: sweep cluster_eps (2026-12-01, `results/02_e2_motion/20261201-201742_cluster_eps`)

eps 40 / 80 / 120 px, N 15, próg bezruchu 10 px (mapy grup nie zależą od N
ani progu: DBSCAN na pozycjach osób w każdej klatce, `min_samples=2`).
Mapa „k” = grupy o dokładnie k osobach (nie „k i więcej”).

Masa map z ostatniej klatki:

| Nagranie | „2”: 40 / 80 / 120 px | „3”: 40 / 80 / 120 px |
|---|---|---|
| walking_people (1080p) | 574 / 1824 / 2178 | 3 / 1386 / 1218 |
| SK Fizyka (4K) | 346 / 1006 / 1130 | 48 / 642 / 669 |
| GM Fontanna (4K) | 416 / 862 / 3012 | 3 / 153 / 1119 |
| SK Golski (4K) | 380 / 514 / 592 | 3 / 93 / 180 |

Test większych grup, GM Fontanna (`results/02_e2_motion/20261201-210036_cluster_eps_sizes4-5-8`,
`--cluster-sizes 4,5,8`). Liczba wystąpień grupy danej wielkości w klatkach:

| eps | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|
| 80 px | 431 | 51 | 0 | 0 | 0 | 0 | 0 |
| 120 px | 1506 | 373 | 206 | 19 | 6 | 9 | 0 |

- eps w pikselach ma to samo ograniczenie co próg bezruchu: zależy od
  rozdzielczości (120 px w 4K ≈ 60 px w 1080p) i perspektywy.
- Przy 40 px mapa „3” jest prawie pusta na 3 z 4 nagrań.

### Decyzja: cluster_eps = 120 px (autor, 2026-12-01)

120 px daje najlepsze mapy grup na nagraniach PW (4K). Na walking_people
(1080p) przy 120 px pojawiają się losowe smugi wzdłuż ścieżek, których być
nie powinno (przechodnie mijający się blisko siebie liczeni jako grupa).
Wybór na 120 px, bo nagrania z Politechniki mają priorytet. Dla
walking_people (i ogólnie innej rozdzielczości) eps trzeba by dobrać
osobno.
