# NOTES — obserwacje i problemy do opisania w pracy

Notatki z prac nad systemem i eksperymentami, które mają trafić do tekstu pracy
(z odnośnikiem do kodu). Każdy wpis: problem → przyczyna → rozwiązanie →
ograniczenia. Nowe wpisy dopisywać na dole.

---

## 1. Homografia: punkty kadru powyżej horyzontu (widok z góry)

Dotyczy: mapy w widoku z góry (`lib/core/heatmap/birdseye/`), nagranie
**GM Fontanna** (3840×2160). Kod: `lib/core/heatmap/birdseye/birds_eye_view_heatmap.py`
(`_visible_world_bounds`), `birds_eye_view_heatmap_builder.py` (`horizon_margin`),
test: `heatmaps-backend/tests/unit/test_birds_eye_view_bounds.py`.
Stan: zmiany niezacommitowane (working tree, 2026-11-28).

### Problem

Dla GM Fontanna wygenerowanie mapy w widoku z góry kończyło się błędem
kodowania wideo: siatka widoku z góry miała wymiary **3840 × 38518** px,
a libx264 odrzucał je (`invalid width x height`). Dla `walking_people`
problem nie występował.

### Przyczyna

Homografia odwzorowuje płaszczyznę obrazu na płaszczyznę podłoża:
`[X, Y, w]ᵀ = H·[x, y, 1]ᵀ`, położenie w terenie to `(X/w, Y/w)`.
Współrzędna jednorodna `w` jest liniową funkcją położenia piksela, a prosta
`w = 0` to **linia horyzontu** płaszczyzny podłoża w obrazie.

- Piksele na horyzoncie (`w = 0`) odwzorowują się w nieskończoność.
- Piksele powyżej horyzontu (`w < 0`, niebo, fasady budynków, korony drzew)
  dają punkty „za kamerą”: znak się odwraca i wynik nie ma sensu fizycznego.
- Blisko horyzontu głębokość rośnie jak `~1/w`, więc nawet poprawne piksele
  dają bardzo odległe punkty.

Stary kod wyznaczał zasięg siatki z obrazów trzech narożników kadru
(`(0,0)`, `(W,0)`, `(0,H)`), zakładając, że cały kadr leży na podłożu.
W GM Fontanna kamera patrzy płasko, a horyzont przechodzi przez kadr na
wysokości **y ≈ 302 px** (dla x = 1920). Górne narożniki leżą więc powyżej
horyzontu, więc rozmiar świata, a co za tym idzie siatki, wychodził ogromny
lub absurdalny. Dla `walking_people` horyzont leży poza kadrem (y ≈ −777 px),
więc cały kadr to podłoże i stary kod działał.

Dodatkowo skala siatki zależała tylko od szerokości (`scale = W / world_width`),
więc wysokość siatki nie była niczym ograniczona.

### Rozwiązanie

1. **Próbkowanie kadru zamiast trzech narożników:** siatka 65 × 37 pikseli
   równomiernie w kadrze, każdy odwzorowany przez H.
2. **Odrzucenie pikseli powyżej horyzontu:** znak `w` normalizowany względem
   piksela środka dolnej krawędzi kadru `(W/2, H)`, który zakłada się jako
   podłoże. Piksele z `w ≤ 0` są odrzucane. Jeśli żaden piksel nie zostaje,
   pojawia się błąd `Calibration maps the whole frame beyond the horizon.`
3. **Margines przy horyzoncie (`horizon_margin`, domyślnie 0,1):** zostają
   tylko piksele z `w ≥ horizon_margin · max(w)`. Ponieważ głębokość ∝ 1/w,
   ogranicza to widoczną głębokość do ok. `1/horizon_margin` (= 10×)
   odległości najbliższego widocznego podłoża. Ucina to pas tuż pod
   horyzontem, gdzie odwzorowanie jest skrajnie rozciągnięte i niedokładne.
4. **Zasięg świata** to prostokąt ograniczający pozostałe punkty (min/max
   X i Y), z przesunięciem `offset = min_corner`.
5. **Dopasowanie do rozmiaru kadru:** `scale = min(W / world_width, H / world_height)`
   z zachowanymi proporcjami, więc siatka (i wideo) nigdy nie jest większa
   niż nagranie źródłowe. Wymiary zaokrąglane do parzystych (wymóg libx264
   / yuv420p).
6. `TripwireBirdsEyeViewHeatmap` przekazuje `horizon_margin` do wewnętrznej
   mapy ROI, więc oba mają tę samą siatkę.

Testy (`test_birds_eye_view_bounds.py`): dla kalibracji GM Fontanna siatka
mieści się w 3840×2160 i ma parzyste wymiary, czworokąt kalibracyjny leży
wewnątrz siatki (nie jest przycięty do krawędzi), a dla `walking_people`
siatka mieści się w 1920×1080.

### Ograniczenia (do wspomnienia w pracy)

- Założenie: piksel środka dolnej krawędzi kadru leży na podłożu. Dla kamer
  z czymś innym na dole kadru (np. dach, obudowa) znak `w` może zostać
  wyznaczony błędnie.
- `horizon_margin` jest heurystyką: wybór 0,1 oznacza utratę dalekiego pasa
  sceny przy horyzoncie. Nie badany w eksperymentach (stała jak τ).
- Rozwiązanie dotyczy **wymiarów siatki**. Pojedyncze punkty trajektorii,
  które wypadną poza siatkę (np. fałszywe detekcje nad horyzontem albo
  osoby w uciętym dalekim pasie), są przycinane do krawędzi siatki
  (`_project_point`: clamp), co może dawać artefakt w postaci smugi
  na brzegu mapy. Warto sprawdzić to w E5 na GM Fontanna.
- Dokładność odwzorowania i tak spada z odległością: mały błąd wskazania
  punktu w obrazie daje duży błąd w terenie daleko od kamery, co przenosi się
  na prędkości (km/h) i mapy w widoku z góry.

### Pomocnicze liczby

- GM Fontanna: horyzont przy y ≈ 302 px (x = 1920) w kadrze 3840×2160;
  przed poprawką siatka 3840 × 38518.
- walking_people: horyzont przy y ≈ −777 px (x = 960), czyli poza kadrem.

---

## 2. Odporność potoku: puste klatki i detekcje bez ID

Dotyczy: `lib/core/momentum/camera_to_world_mapper.py` (`map_batch`),
`lib/core/momentum/momentum.py` (`flush_lost_tracks_buffers`). Test:
`heatmaps-backend/tests/unit/test_momentum_edge_cases.py`. Znalezione przy
E0 (2026-11-28), poprawki niezacommitowane.

### Problem

Dwa przypadki brzegowe przerywały przetwarzanie nagrania wyjątkiem:

1. **Klatka bez żadnej osoby** przy włączonej homografii:
   `cv2.perspectiveTransform` dla pustej tablicy zwraca `None`, więc
   `map_batch([])` kończył się `AttributeError`. Na `walking_people` nie
   występuje (zawsze ktoś jest w kadrze), na nagraniach PW może.
2. **Detekcje bez ID.** Gdy BoT-SORT w danej klatce nie potwierdzi żadnego
   tracka (np. jedyna osoba właśnie weszła w kadr: nowy track jest
   niepotwierdzony do drugiego dopasowania), Ultralytics zwraca surowe
   detekcje bez ID, a adapter nadaje im `track_id = 0`. `MomentumTracker`
   ignorował takie punkty przy aktualizacji, ale liczył `0` jako track
   w licznikach zgubionych klatek. Po `max_lost_frames` klatkach próbował
   go zrzucić i rzucał `KeyError: 0` (brak bufora historii).

### Rozwiązanie

1. `map_batch` zwraca `[]` dla pustego wejścia.
2. `flush_lost_tracks_buffers` pomija `track_id = 0` (ta sama reguła co
   `_should_be_tracked` przy aktualizacji).

### Ograniczenia / do wspomnienia

- Detekcje bez ID nie trafiają do map (świadomie: mapy budowane są z
  trajektorii). Liczbę takich klatek i punktów raportuje każdy run
  (`untracked_frames`, `untracked_points` w `summary.json`).
- Przy małym `track_buffer` (E1: 1 kl.) takich sytuacji jest więcej, bo
  tracki częściej giną i zakładane są od nowa.


## 3. BoT-SORT: drugi etap dopasowania (ByteTrack) nie działa

Dotyczy: `lib/config/botsort.yaml` (`fuse_score: True`, `track_high_thresh`
0,3, `track_low_thresh` 0,1, `new_track_thresh` 0,4, `match_thresh` 0,85),
ultralytics 8.4.37 (`trackers/byte_tracker.py`, `trackers/utils/matching.py`).
Znalezione przy sweepie conf w E1 (2026-11-29):
`results/01_e1_detection/20261129-182810_conf`.

### Obserwacja

conf detekcji 0,10 / 0,15 / 0,25 (imgsz 1280, tb 30) dają `tracks.csv`
identyczne bajt w bajt na wszystkich 4 nagraniach, choć liczba detekcji
spada o 17–35%. Zmienia się dopiero przy conf 0,40.

### Przyczyna

Tracker traktuje detekcję zależnie od jej score:

| Krok | Warunek | Koszt / próg |
|---|---|---|
| etap 1: dopasowanie do tracków | score ≥ 0,3 | `1 − IoU·score ≤ 0,85`, czyli IoU·score ≥ 0,15 |
| etap 2: podtrzymanie tracków słabymi detekcjami | 0,1 < score < 0,3 | `1 − IoU·score ≤ 0,5` (próg na sztywno w kodzie) |
| nowy track | score ≥ 0,4 | – |

Przy `fuse_score: True` etap 2 wymaga IoU·score ≥ 0,5, co dla score < 0,3
jest niemożliwe nawet przy IoU = 1. Etap 2 jest więc martwy, a detekcje
poniżej 0,3 nie mają żadnego wpływu na tracki i mapy. Empirycznie
(walking_people): 2988 kandydatów do etapu 2 przy conf 0,10, 0 dopasowań.
O tym, co trafia do map, decyduje `track_high_thresh` = 0,3, conf detekcji
tylko wtedy, gdy jest od niego wyższy.

### Sprawdzenie kontrolne: `fuse_score: False`

`run.py --no-fuse-score` (override w kodzie, YAML bez zmian):
`results/01_e1_detection/20261129-191533_conf_nofuse`. Etap 2 ożywa (631
dopasowań przy conf 0,10) i conf zaczyna mieć znaczenie: przy conf 0,10
mniej tracków z przerwami (walking_people 50 → 23, GM Fontanna 75 → 40),
dłuższa mediana tracka (SK Fizyka 1,9 → 3,1 s), mniej tracków < 1 s.
Metryki nie pokazują, czy dłuższe tracki są poprawne (ryzyko przyklejenia
do fałszywej detekcji / przeskoku na sąsiada, ID switchy nie mierzymy).
`fuse_score` zmienia też etap 1 (bez niego wystarczy IoU ≥ 0,15).

Decyzja autora: `fuse_score: True` zostaje (tracker poza zakresem badań,
tracking satysfakcjonujący), conf = 0,25.

### Do wspomnienia w pracy

- Przy domyślnych progach trackera conf detekcji ≤ 0,3 jest równoważny
  dla map; sweep conf faktycznie bada tylko obszar powyżej 0,3.
- Słabe detekcje (np. częściowo zasłonięte osoby) nie podtrzymują
  trajektorii, co sprzyja jej rwaniu się. Możliwa poprawa:
  `fuse_score: False` (poza zakresem pracy).
- Większy `track_buffer` tego nie kompensuje: sweep L w E1
  (`results/01_e1_detection/20261129-212549_track_buffer`) daje płaską
  krzywą przy L = 20–30, a SK Golski przy L = 30 nadal ma ~49% tracków
  krótszych niż 1 s. L przedłuża życie zgubionego tracka, ale nie pomaga,
  gdy detekcja jest obecna, tylko słaba.
