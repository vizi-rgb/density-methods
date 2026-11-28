# CLAUDE.md — experiments

Folder na eksperymenty z heatmapami: różne typy heatmap, przeszukiwanie
parametrów, zapis wybranych klatek wynikowych + metryk liczbowych.
Kod produkcyjny żyje w `../lib` (`density-methods`) — tutaj tylko go
**używamy**, nie kopiujemy. Jeśli eksperyment wymaga zmiany w `lib`, zmień
`lib` (osobno, świadomie), a nie forkuj klasy do `experiments/`.

## Uruchamianie

Brak osobnego venv — używamy środowiska `lib` (Python 3.13, `uv`). `lib`
instaluje `core`, `config`, `models`, `project_root` jako top-level pakiety,
więc importy działają z dowolnego katalogu:

```bash
cd experiments
uv run --project ../lib python 01_decay_sweep/run.py --video walking_people
uv run --project ../lib python -c "import core.heatmap"   # sanity check
```

- Wagi: `lib/data/weights/` (`yolo26n.pt`, `yolo26s.pt`, `yolo-crowd.pt`).
- Wideo: `lib/data/datasets/yt/` (`walking_people.mp4`, `source.mp4`). Obie
  ścieżki w gitignore — nie commitować.
- Ścieżki względem `lib` przez `from project_root import PROJECT_ROOT`
  (`PROJECT_ROOT` = katalog `lib/`, nie root repo!).
- Konfig YOLO: `lib/config/config.yaml` (`conf`, `iou`, `imgsz`, `device`,
  `weights`). Tracker: `lib/config/botsort.yaml` (`track_buffer` =
  `max_lost_frames`). Nie edytować tych plików pod eksperyment — jeśli
  eksperyment zmienia parametry detekcji, nadpisać je w kodzie eksperymentu
  i zapisać w `params.json`. Wrapper: `YOLOModel.run_prediction/run_tracking(
  ..., **overrides)` (np. `conf=`, `imgsz=`, `device=`, `verbose=False`
  mają pierwszeństwo przed `config.yaml`), `run_tracking(tracker_path=...)`
  (domyślnie `lib/config/botsort.yaml`). Wagi: `model.config["weights"] = ...`
  przed pierwszym użyciem.
- Wideo eksperymentów: `experiments/<nagranie>/` (rejestr w
  `common/videos.py`: ścieżka, homografia, ROI/tripwire).
- `config.yaml` ma `device: cpu`. Na Macu można spróbować `mps`.
- MP4 z folderu PNG: `ffmpeg -r 30 -pattern_type glob -i 'frames/*.png' -c:v libx264 -pix_fmt yuv420p out.mp4`
  (albo `lib/to-mp4.sh`, które działa na `$PWD/out/*/`).

## Pipeline (jak to złożyć)

Referencja: `lib/main.py` (wszystkie typy naraz, kamera) oraz
`heatmaps-backend/app/services/pipeline.py` (jeden typ, kamera lub
birds-eye, kompozycja AND/OR/AND_NOT). Kolejność na każdą klatkę jest
**ważna**:

```python
model = YOLOModel(str(video_path))
raw_predictions = model.run_tracking(show=False, stream=True)
adapter = StreamedPredictionsAdapterFactory.for_model(model)
metadata = DataSourceInfoReader(video_path).read()          # width, height, fps, frames

max_lost = ConfigLoader.load_tracker_config(TrackerConfig.BOTSORT)["track_buffer"]
mapper = CameraToWorldMapper(CameraInfo().get_transformation_matrix())  # lub load_homography_matrix(json)
momentum = MomentumTracker(metadata.fps, buffer_size, max_lost, mapper)

for i, raw in enumerate(raw_predictions):
    pred = adapter.to_predictions(raw)              # pred.points, pred.image
    heatmap.apply_decay()                           # 1. decay
    pts = PointUtil.clamp_points_to_heatmap_points(pred.points, metadata.width, metadata.height)
    updates = momentum.update_batch([p.track_id for p in pred.points], pts)
    heatmap.handle(updates)                         # 2. update
    lost = momentum.flush_lost_tracks_buffers({p.track_id for p in pred.points})
    heatmap.execute_track_update_batch(lost)        # 3. flush (NIE dla roi/tripwire/cluster)
    hm = heatmap.get_heatmap()[bucket]              # 2D float np.ndarray
```

### Typy heatmap (builder → klucze `get_heatmap()`)

Wszystkie buildery są fluent (`.with_height().with_width().with_frames()
.with_fps().with_momentum_buffer_size().with_max_lost_frames()
[.with_half_life_time(s)].build()`).

| Typ | Builder (kamera) | Dodatkowe | Klucze |
|---|---|---|---|
| directional | `DirectionalHeatmapBuilder` | — | `up/down/left/right/static/all` |
| speed | `SpeedHeatmapBuilder` | `.with_speed_filter(SpeedFilter(name, min_speed, max_speed, get_speed_function=lambda u: u.speed_km_per_h))` (wiele filtrów OK) | nazwy filtrów |
| cluster | `ClusterHeatmapBuilder` | — | `"2"`, `"3"`, … (str rozmiaru grupy; brak klucza = zero) |
| roi | `RoiHeatmapBuilder` | `.with_polygon([(x,y),...])` | `inside`, `outside`, `inside->outside`, `outside->inside` |
| tripwire | `TripwireHeatmapBuilder` | `.with_tripwire(p1, p2, inside_point)` | jak roi (półpłaszczyzna z `inside_point` = inside) |

Birds-eye (widok z góry, siatka w metrach): odpowiednik
`*BirdsEyeViewHeatmapBuilder` z `lib/core/heatmap/birdseye/`, dodatkowo
`.with_camera_to_world_mapper(mapper)`. Wymiary wyniku to
`heatmap.height/width` (mała siatka, **nie** rozdzielczość wideo) —
wizualizować `BirdsEyeViewVisualizer` z `image=None`, potem ewentualnie
`cv2.resize(..., interpolation=cv2.INTER_NEAREST)`.

Klucze bucketów sprawdzać w kodzie danej klasy zanim się na nich oprzesz —
tabela to skrót.

Kompozycja: `HeatmapLogic(a).and_(b).or_(c).and_not(d).negate().result()`
(`lib/core/heatmap/logic/logic.py`).

### Wizualizacja

`HeatmapVisualizer(fixed_max, alpha, sigma, colormap=cv2.COLORMAP_JET)
.draw(heatmap, image, save_path=None) -> BGR np.ndarray`. `fixed_max` stały
(nie per-klatka), żeby klatki były porównywalne. Overlaye:
`RoiVisualizer(polygon).draw(img)`, `TripwireVisualizer(*tw.get_tripwire()).draw(img)`.

### Parametry wartych przeszukiwania

- heatmapa: `half_life_time` (s, decay), `momentum_buffer_size`,
  `max_lost_frames`, progi `SpeedFilter`, polygon/tripwire;
- wizualizacja: `sigma`, `fixed_max`, `alpha`;
- detekcja/tracking: `conf`, `iou`, `imgsz`, wagi, `track_buffer`;
- homografia: plik JSON kalibracji (`core.helpers.homography_file`).

## Konwencje pisania eksperymentów

**Zwykłe skrypty `.py`, nie notebooki.** Każdy eksperyment da się uruchomić
od zera jedną komendą, wynik deterministycznie ląduje na dysku.

### Struktura

Gotowa infrastruktura: `common/` (opis modułów w `00_e0_infra/README.md`).
Typowy run sweepu: `detection_cache.build_or_load()` → dla każdej konfiguracji
`replay.run_config(cache, video, ReplayConfig(...), run_dir / label)` →
`flat_summary()` do tabeli zbiorczej → `frames.compare_grid_from_dirs()`.
Skrypty w `NN_nazwa/run.py` dodają `experiments/` do `sys.path`
(`sys.path.insert(0, str(Path(__file__).resolve().parents[1]))`).

```
experiments/
  CLAUDE.md
  common/                     # wspólne helpery (cache detekcji, zapis wyników, pipeline)
  NN_nazwa/                   # NN = numer porządkowy, nazwa = co badamy
    run.py                    # argparse, uruchamialny samodzielnie
    README.md                 # hipoteza, co zmieniamy, wnioski (uzupełniane po runie)
  results/                    # gitignore — wyniki runów
    NN_nazwa/<YYYYMMDD-HHMMSS>_<tag>/
      params.json             # WSZYSTKIE parametry runu + git commit + wideo
      metrics.csv             # 1 wiersz = 1 konfiguracja (lub klatka) — tidy format
      summary.json            # metryki zagregowane
      frames/<config>/<frame_idx>.png   # tylko wybrane klatki
      *.mp4                   # opcjonalnie, tylko gdy prosi użytkownik
```

### Dane poboczne — zbierać ZAWSZE (wyników nigdy za mało)

Oprócz klatek każdy run zapisuje dane poboczne, nawet jeśli eksperyment
ich nie potrzebuje:

- `per_frame.csv` (1 wiersz = 1 klatka): `frame_idx`, `t_s` (czas w
  nagraniu), liczba detekcji YOLO (przed trackerem, z `raw.boxes`), liczba
  tracków z ID, nowe / zgubione track_id w tej klatce, min/średnia/max
  `conf` detekcji, średnia wielkość bboxa (px), czas klatki [ms] rozbity na
  detekcja+tracking (`raw.speed` z Ultralytics: preprocess/inference/
  postprocess) i nasze moduły (momentum + heatmapy + rysowanie), RSS
  procesu [MB] (`psutil.Process().memory_info().rss`), dla każdej mapy:
  masa (suma), max, % niezerowych pikseli.
- `summary.json`: liczba klatek, czas całkowity, średni fps (całość i
  osobno: tylko YOLO, tylko nasze moduły), szczytowy RSS
  (`resource.getrusage(RUSAGE_SELF).ru_maxrss`, na macOS w **bajtach**),
  liczba unikalnych track_id, rozkład długości tracków (min/mediana/p90/max),
  tracki krótsze niż 1 s (proxy fragmentacji), średnia/max detekcji na klatkę.
- `env.json`: sprzęt (`platform`, `sysctl -n machdep.cpu.brand_string`),
  wersje Pythona, torch, ultralytics, opencv, numpy, device.
- `tracks.parquet` lub `.csv`: surowe trajektorie (frame, track_id, x, y,
  conf, bbox). Pozwala na późniejsze analizy bez ponownego uruchamiania YOLO.
- Wykresy w `plots/`: detekcje i tracki na klatkę, czas klatki, RSS w czasie,
  histogram conf, histogram długości tracków, histogram prędkości km/h.

Przy runie z cache czasy/RSS YOLO bierze się z runu, który tworzył cache
(zapisane razem z cache), a nie z odtwarzania.

### Klatki wynikowe

Dla każdej wybranej klatki zapisywać zestaw:

- `frames/<config>/yolo/<idx>.png`: surowe wyjście modelu, `raw.plot()`
  (ramki, conf, track_id), bez naszych modułów,
- `frames/<config>/<heatmapa>/<idx>.png`: ta sama klatka po naszych
  modułach (overlay heatmapy),
- opcjonalnie `frames/<config>/compare/<idx>.png`: YOLO i heatmapa obok
  siebie, z podpisem parametrów.

W eksperymentach detektora (E1) obowiązkowo oba rodzaje: ramki YOLO i mapy
heatmap. W kolejnych etapach ramki YOLO tylko dla klatek z artefaktami.

### Zasady

1. **Cache detekcji.** YOLO to większość czasu. `common/detection_cache.py`
   uruchamia YOLO RAZ na (wideo, wagi, imgsz, iou, conf_min=0.10, zakres
   klatek) i zapisuje detekcje **przed trackerem** do
   `results/_cache/det/<video>_<weights>_imgsz<..>_conf0.10_iou0.70_<all|fN>.npz`
   (+ `.json`: parametry, czasy `raw.speed`, RSS, env, git). Wyższy conf =
   filtr `conf > c` na cache; tracker (dowolny `track_buffer`) = BoT-SORT
   offline (`common/tracking.py`). Zgodność z `model.track()` sprawdzona
   (`common/compat.py`, E0). Obrazy klatek nie do cache — czytać
   `cv2.VideoCapture` tylko dla klatek do zapisu.
2. **Nie zapisuj każdej klatki.** Domyślnie lista indeksów (np. co N klatek +
   ostatnia, `--save-frames 100,300,last`). Pełne wideo tylko na żądanie
   (`--video-out`).
3. **Metryki liczbowe** liczone na surowej heatmapie (przed blur/kolorami), np.:
   suma/masa, max, % pikseli > progu, entropia, liczba tracków, liczba
   aktywnych tracków na klatkę, czas przetwarzania / fps. Porównania między
   konfiguracjami: korelacja, IoU masek progowych, SSIM. Zapis do CSV
   (pandas), agregaty do JSON.
4. **`params.json` zawsze** — z `git rev-parse HEAD`, `git status --porcelain`
   (dirty?), ścieżką wideo, wszystkimi parametrami. Run bez tego jest
   bezwartościowy.
5. **Parametry przez argparse/dataclass**, nie hardcode w środku pętli.
   Siatka sweepu jako lista dictów lub `itertools.product`.
6. **Postęp przez `tqdm`**; `--max-frames N` do szybkiego smoke-testu przed
   pełnym runem.
7. **Nie modyfikuj `lib/config/*.yaml`** ani `lib/out`, `lib/results`.
8. Wykresy (matplotlib/seaborn) zapisuj jako PNG do folderu runu
   (`plots/`), nie `plt.show()`.
9. Po runie: krótkie podsumowanie liczbowe w terminalu + uzupełnij
   `README.md` eksperymentu o wnioski.

## Pułapki

- `RoiHeatmap.execute_track_update_batch()` rzuca `NotImplementedError` —
  dla roi/tripwire (tripwire dziedziczy z roi) i cluster pomijać flush.
- `PROJECT_ROOT` wskazuje na `lib/`, nie root repo.
- `metadata.fps` może być `None` dla dziwnych plików — assertować.
- Birds-eye heatmapy mają inny kształt niż klatka wideo — nie mieszać z
  `HeatmapVisualizer` + obrazem z kamery.
- `HeatmapVisualizer` cache'uje `peak_gaussian_kernel_value` pod pierwszy
  kształt — nowy visualizer na każdą zmianę `sigma`/kształtu.
- `config.yaml` ma `show: true` — zawsze `run_tracking(show=False)`.
- Licznik ID tracków Ultralytics jest globalny (`BaseTrack._count`): nie
  przeplatać dwóch trackerów w jednym procesie; nowy tracker → `reset()`.
- Ultralytics tworzy tracker z `frame_rate=30` na sztywno: `track_buffer`
  to liczba klatek, niezależnie od fps nagrania.
- `CAP_PROP_FRAME_COUNT` bywa większy niż liczba zdekodowanych klatek
  (GM Fontanna 620 vs 615) — liczbę klatek brać z cache.

## Plan i postęp

`PLAN.md` = plan E0–E7 (z rozdziału Eksperymenty pracy) + status. Czytać przed pracą, aktualizować po każdym runie (checkboxy, tabela „Wybrane wartości”, Log).

## Notatki do pracy

`NOTES.md` = problemy/obserwacje do opisania w pracy (problem, przyczyna, rozwiązanie, ograniczenia). Dopisywać, gdy w trakcie eksperymentów wyjdzie coś wartego opisania.
