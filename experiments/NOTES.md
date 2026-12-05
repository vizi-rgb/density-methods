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

### GM Fontanna: niekorzystna geometria kamery (E5, 2026-12-03)

Uwaga autora: homografia dla GM Fontanna jest niekorzystna. Duża część kadru
to okolice horyzontu (drzewa, daleki plan), a interesujący obszar (plac z
trasą biegu) zajmuje tylko wąski pas kadru. Liczby:

- horyzont przy y ≈ 302 px, trajektorie osób w y 666–2160 px (1–99 percentyl),
- kalibracja 14×14 m, trajektorie w terenie ok. 18×18 m (x −5,6…12,5 m,
  y 2,4…20,3 m), a siatka widoku z góry po odcięciu marginesu horyzontu
  (`horizon_margin` 0,1) obejmuje ok. 98×72 m,
- osoby zajmują ~5% powierzchni siatki, skala tylko 30 px/m (pozostałe
  nagrania 54–67 px/m). σ = 25 px to tu 0,83 m (inne nagrania 0,37–0,47 m).

Skutek: mapa z góry dla GM Fontanna to mały obszar ruchu na dużym, pustym
tle, z niższą rozdzielczością w metrach. Możliwe poprawki (poza zakresem):
większy `horizon_margin` dla tej kamery, zakres siatki z obszaru kalibracji
lub z zasięgu trajektorii zamiast z widocznego podłoża, albo inne ustawienie
kamery (bardziej z góry). Do wspomnienia w pracy jako ograniczenie nagrania.

Zestawienie kamera vs widok z góry (E5, run `20261203-222647_views`), ocena
autora: mapa z góry dla GM Fontanna słabej jakości. Trzy przyczyny:
trudność wyznaczenia homografii na tym kadrze, tor biegu ucięty przez
kadr kamery (stopy poza dolną krawędzią przycinane do ostatniego wiersza),
linia horyzontu widoczna w kadrze. Na pozostałych PW widok z góry dobrze
pokrywa się z kamerą i uzupełnia ją (dalekie stojące osoby, osobne tory).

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

## 4. Zanik: próg zerowania 0,01 nie działa w nagraniach ~30 s

**Problem.** W E3 (`results/03_e3_decay/20261201-224809_half_life`) % niezerowych
pikseli mapy jest identyczny dla T½ brak / 5 / 10 / 20 s na wszystkich nagraniach.
Zanik nie usuwa starych śladów z mapy, tylko je przygasza.

**Przyczyna.** Pojedynczy ślad (wartość 1) po czasie t ma wartość 2^(−t / T½).
Spada poniżej progu zerowania 0,01 dopiero po t = T½ · log2(100) ≈ 6,64 · T½,
czyli 33 s dla T½ 5 s. Najdłuższe nagranie (SK Golski) ma 30,9 s. Najmniejsza
niezerowa wartość na ostatniej klatce przy T½ 5 s: 0,014 (PW), 0,153
(walking_people).

**Skutek.** Widoczne „znikanie” śladu zależy od wizualizacji, nie od progu:
wartość jest praktycznie niewidoczna, gdy jest mała względem c_max (σ rozmywa
ją dodatkowo). Przy c_max = 3 i T½ 20 s pojedyncze ślady z początku nagrania są
nadal ≥ 0,3 (10% c_max) na końcu nagrania.

**Do pracy.** Próg zerowania (stała w kodzie, nie badana) ma znaczenie tylko dla
długich strumieni (zużycie pamięci / liczba niezerowych pikseli w czasie), nie
dla wyglądu map w nagraniach testowych. Ocena zaniku = ocena wizualna przy
ustalonym c_max (zależność E3 ↔ E4).

## 5. Prędkość: bufor liczy punkty, nie klatki (błąd w `lib`, naprawiony w E5)

Błąd w obliczaniu prędkości w `MomentumTracker`: przerwy w tracku zawyżały
prędkość. Wykryty podczas sprawdzania realistyczności prędkości w E5
(widok z góry) i **naprawiony na tym etapie** (2026-12-03, decyzja
autora). Od E5 wszystkie runy liczą prędkość poprawnie.

### Problem

E5 (`results/05_e5_birdseye/20261203-222647_views/speed`): na PW pojedyncze
prędkości do 189 km/h (SK Fizyka), p99 38,5 km/h.

### Przyczyna

`MomentumTracker` (`lib/core/momentum/momentum.py`) liczy prędkość jako
przemieszczenie od najstarszego punktu bufora (do N punktów) do bieżącego,
dzielone przez `len(history) / fps`. Bufor trzyma **punkty**, a track może
zniknąć na do `max_lost_frames` (L = 30) klatek i wrócić z tym samym ID
(BoT-SORT). Wtedy rzeczywisty czas między punktami jest dłuższy niż
liczba punktów / fps, więc prędkość jest zawyżona (do L razy dla jednej
przerwy). Mediana z ostatnich N wartości (`_get_stabilized_speed`) tłumi
większość skoków, ale nie wszystkie.

Skala: 10–28% punktów z ID ma przerwę w oknie N. Przeliczenie z czasem z
numerów klatek: max 189 → 53 km/h (SK Fizyka), 95 → 73 km/h (GM Fontanna),
udział > 40 km/h 0,72% → 0,09%, p99 SK Fizyka 38,5 → 31,3 km/h.

Ten sam błąd miała prędkość w px/s (`speed_px_per_s`), bo korzysta z tego
samego bufora. Kierunek (`direction_label`) nie zależy od czasu (tylko od
przemieszczenia w oknie i progu bezruchu), więc błąd go nie dotyczył.

### Rozwiązanie (zastosowane 2026-12-03, decyzja autora)

`MomentumTracker` trzyma obok bufora punktów bufor numerów klatek
(`id_frame_tracker`), licznik `frame_idx` rośnie raz na klatkę na końcu
`flush_lost_tracks_buffers`. Czas okna = różnica numerów klatek. Bez
przerw wynik bez zmian; przy wygaszaniu zgubionego tracka poprawiona
pomyłka o jeden (N punktów = N − 1 odstępów).

Weryfikacja (`results/05_e5_birdseye/20261203-231157_views/speed`): prędkość
z `lib` = przeliczenie z numerów klatek (≤ 1,5·10⁻⁶ km/h). Max 189 → 53 km/h
(SK Fizyka), > 40 km/h ≤ 0,09% punktów. Zmieniają się tylko mapy prędkości:
`slow` +2 do +19%, `fast` −0,4 do −7% masy. Ograniczenie: zależy od wywołania
`flush_lost_tracks_buffers` dokładnie raz na klatkę (tak robią `lib/main.py`,
backend i `experiments/common/pipeline.py`).

Pozostałe wysokie prędkości: biegacze ~16–17,5 km/h (mediana tracka) są
realne wg autora (drugie okrążenie najszybszej czołówki). Ogon do 53–73 km/h
to skoki pozycji, m.in. osoba wychodząca z kadru (niżej).

### Wpływ na wcześniejsze etapy

- E1–E4: wnioski bez zmian. Oceniane były mapy kierunkowe (`directional`:
  `all`, `static`, `moving`) i mapy grup (`cluster`), a te nie zależą od
  prędkości. Porównanie runu `views` przed i po poprawce: masa tych map
  identyczna.
- Progi prędkości (slow / fast) nie były badane (decyzja autora, E2), więc
  żaden wybór parametru nie opierał się na błędnej prędkości.
- Kolumny prędkości w `tracks.csv` i `e5_summary.csv` runów sprzed
  poprawki (E1–E5 do `20261203-222647_views` włącznie) są liczone starą
  metodą. Aktualne wartości: run `20261203-231157_views`.

### Do wspomnienia w pracy

- Błąd wykryty dzięki sprawdzeniu realistyczności prędkości w km/h po
  homografii (rozkład, p99, max). Sama mediana z N wartości ukrywała go w
  typowych statystykach (p90 prawie bez zmian), widoczny był w ogonie.
- Poprawka: czas z numerów klatek zamiast liczby punktów. Ogólna zasada:
  przy trackerze, który utrzymuje ID przez przerwy (`max_lost_frames`),
  czas trzeba liczyć z indeksu klatki, nie z liczby obserwacji.

### Drugi efekt: osoba wychodząca z kadru

Na GM Fontanna 32% punktów > 20 km/h ma dół ramki na dolnej krawędzi
kadru. Stopy poza kadrem, więc środek dołu ramki przesuwa się w górę
tułowia. Ten sam efekt tworzy czerwony pas na dolnej krawędzi map (E5).

## 6. Ultralytics Heatmap: normalizacja min-max wygasza trasy ruchu (E6)

Run: `results/06_e6_ultralytics/20261203-232740_compare`.

### Problem

W `ultralytics.solutions.Heatmap` (8.4.37) na mapie widoczne są prawie
wyłącznie osoby stojące; trasy ruchu (biegacze PW, przechodnie
walking_people) zostają w najniższej, ciemnoniebieskiej części skali.

### Przyczyna

- Mapa tylko rośnie: każdy track dodaje +2 w kole wpisanym w ramkę w każdej
  klatce, bez zaniku.
- Kolor = `cv2.normalize(..., NORM_MINMAX)` w każdej klatce: max mapy = 255.
- Max wyznacza osoba stojąca (+2 w tym samym miejscu przez setki klatek:
  868–2386 po ~30 s), biegacz zostawia w pikselu kilkadziesiąt. Typowy ślad
  ruchu = 4–5% max (kolor ~10–12 / 255); 67–91% niezerowych pikseli < 10% max,
  ≤ 1% ≥ 50% max. Max rośnie z czasem, więc trasy bledną coraz bardziej.

### Rozwiązanie w systemie

Stała skala (c_max, E4) zamiast normalizacji per klatka: stojący nasycają tylko
swój punkt (czerwona wyspa, poprawnie: długo w jednym miejscu), a trasy ruchu
stopniują się po liczbie osób, które je wybrały. Punkt = styk z podłożem (środek
dolnej krawędzi ramki), nie koło wielkości ramki w jej środku.

### Do wspomnienia w pracy

- Tracki w obu systemach identyczne (te same ID i ramki w każdej klatce), więc
  różnica wynika wyłącznie z budowy mapy i wizualizacji.
- Ocena autora (2026-12-04): system lepszy pod względem obu różnic (skala, punkt).
- Ograniczenie porównania: dwie różnice naraz (normalizacja i kształt/punkt
  wkładu), zestawienie nie rozdziela ich wpływu.


## 7. Wydajność: wąskim gardłem jest wizualizacja, nie detekcja (E7)

Run: `results/07_e7_performance/20261204-233510_detect_vis_algo` (tabele:
`07_e7_performance/README.md`).

### Obserwacja

| Etap (ms na klatkę / na mapę) | Full HD (walking_people) | 4K (SK Golski) |
|---|---|---|
| detekcja + tracking (YOLO26n, imgsz 1280, CPU) | 42,4 | 43,5 |
| algorytmy: wszystkie mapy naraz | 29,9 | 25,3 |
| **jedna** mapa w kamerze: rysowanie + zapis PNG | 74,1 (50,0 + 24,1) | **407,3** (217,5 + 189,8) |
| jedna mapa z góry: rysowanie + zapis PNG | 22,9 | 36,8 |

Jedna mapa w kamerze 4K kosztuje ~9× więcej niż detekcja i śledzenie całej
klatki. Pierwszy smoke („wszystko naraz”, 20 map co klatkę) dał 94–98% czasu
klatki na wizualizację i zapis (4K: ~4,6 s na klatkę), stąd podział E7 na fazy.

### Przyczyna

- Rysowanie (`HeatmapVisualizer.draw`) działa na pełnej rozdzielczości klatki:
  rozmycie Gaussa float32 (σ 25 px, jądro ~150 px) na 8,3 Mpx, kolorowanie,
  nakładka, kopie obrazu. Koszt ∝ liczba pikseli (FHD → 4K: ×4,3), niezależny
  od liczby osób.
- Zapis PNG 4K: 16 MB na klatkę (zdjęcie z nakładką słabo się kompresuje
  bezstratnie), ~190 ms kodowania.
- Algorytmy (linie na mapie, DBSCAN, momentum) zależą od liczby osób, nie od
  rozdzielczości, wyjątek: zanik (mnożenie całych tablic co klatkę, +7 ms FHD,
  +27 ms 4K).

### Do wspomnienia w pracy

- Detekcja + tracking ~23 fps na CPU, niezależnie od rozdzielczości nagrania
  (obraz skalowany do 1280); algorytmy map mieszczą się w tym budżecie.
- Rysowanie i zapis każdej mapy co klatkę nie jest wykonalne w czasie
  rzeczywistym w 4K; liczba fps całego potoku zależy głównie od liczby
  rysowanych map i ich częstotliwości, nie od detektora.
- Wydajność całego potoku (decyzja autora 2026-12-05): suma czasów etapów
  (detekcja + tracking, algorytmy map, rysowanie i zapis × liczba map),
  omówiona w pracy; pełny potok nie mierzony wprost (3 izolowane fazy).

### Kierunek rozwoju (decyzja autora 2026-12-05)

Nie wysyłać obrazu klatki z nałożoną mapą, tylko samą warstwę mapy. Nakładkę
na obraz z kamery składa odbiorca (przeglądarka / GPU, frontend i tak ma
obraz). Warstwa mapy jest jednokanałowa, może mieć niższą rozdzielczość
(po rozmyciu σ 25 px mapa jest gładka) i w dużej części jest zerowa, więc
kompresuje się do ułamka 16 MB PNG 4K. Znika koszt nakładki i kodowania
pełnej klatki po stronie serwera.
