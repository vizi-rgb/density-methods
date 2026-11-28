# E0: infrastruktura

Cel: sprawdzić, że sweep z cache detekcji daje **to samo** co pełny
`model.track()`, i że jeden run zapisuje komplet danych (CLAUDE.md).

```bash
cd experiments
uv run --project ../lib python 00_e0_infra/run.py --video walking_people --max-frames 50   # smoke
uv run --project ../lib python 00_e0_infra/run.py --video gm_fontanna --save-frames last     # pełne
```

Kroki runu: cache detekcji (YOLO raz, `conf_min=0.10`) → test zgodności
(`compat.json`) → replay jednej konfiguracji ze wszystkimi mapami.

## Moduły `common/`

| Moduł | Co robi |
|---|---|
| `videos.py` | rejestr nagrań: ścieżka, homografia, ROI/tripwire |
| `detection_cache.py` | YOLO raz na (wideo, wagi, imgsz, iou, conf_min, zakres klatek) → `results/_cache/det/<key>.npz/.json`; detekcje przed trackerem + `raw.speed`, RSS, env, git |
| `tracking.py` | konfig trackera = `botsort.yaml` + nadpisania (plik nietknięty); `OfflineTracker` = BoT-SORT na cache, wierne odwzorowanie `on_predict_postprocess_end` |
| `compat.py` | test: offline == `model.track()` (ID identyczne, współrzędne ≤ 1e-3 px) |
| `pipeline.py` | `HeatmapSuite`: jeden `MomentumTracker` + wszystkie typy map, kamera i birds-eye; `map_stats` |
| `replay.py` | `run_config`: jedna konfiguracja → `per_frame.csv`, `tracks.csv`, `summary.json`, `maps_last.npz`, `frames/`, `plots/`; `flat_summary` → wiersz tabeli zbiorczej |
| `frames.py` | `parse_frame_list` (`last`, `every:N`, `every_s:2`), ramki YOLO (`Results.plot()`), overlay map, grid porównawczy z podpisami |
| `plots.py` | wykresy danych pobocznych |
| `runinfo.py` | `params.json` (git SHA/dirty, argv), `env.json`, RSS |

## Wyniki (2026-11-28)

| Nagranie | Klatki | Test zgodności | Max różnica | Uwagi |
|---|---|---|---|---|
| walking_people (640) | 341 | ✅ conf 0,25/tb 30; 0,10/1; 0,40/1; 0,15/20 | 1,2e-4 px | ID identyczne we wszystkich klatkach |
| gm_fontanna (640) | 615 | ✅ conf 0,25/tb 30 | 2,4e-4 px | j.w. |

Różnice współrzędnych to 1 ULP float32 (np. 1,2e-4 przy x ≈ 1000), nie
wpływają na punkt po `floor` w praktyce. Wniosek: sweep conf (filtr cache)
i track_buffer (BoT-SORT offline) można liczyć z jednego przebiegu YOLO na
(wideo, imgsz).

Wydajność replay (CPU, 640): walking_people ~26 s / 341 kl. (36 map),
GM Fontanna 4K ~77 s / 615 kl. (20 map, statystyki map co klatkę).

## Pułapki znalezione przy E0

- Licznik ID tracków w Ultralytics jest globalny (`BaseTrack._count`): dwa
  trackery w jednym procesie nie mogą działać naprzemiennie (test zgodności
  robi najpierw cały `model.track()`, potem offline; `OfflineTracker` robi
  `reset()`).
- Gdy tracker nie zwróci żadnego tracka, Ultralytics zostawia surowe
  detekcje bez ID → adapter daje punkty z `track_id = 0`. Odtworzone
  wiernie (`FrameTracks.is_track`).
- OpenCV podaje 620 klatek dla GM Fontanna, dekoder zwraca 615. Liczba
  klatek runu = to, co zwróci YOLO (`cache.n_frames`).
