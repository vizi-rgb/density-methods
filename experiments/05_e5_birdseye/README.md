# E5: widok z góry

Porównanie map w obrazie z mapami w widoku z góry, prędkości km/h
(`cluster_eps_meters` badane i odrzucone, niżej). Nagrania: 3 PW (homografia z pomiaru), pomocniczo
walking_people (homografia szacowana). Cache E1 (imgsz 1280, conf 0,25,
L 30), E2 (N 15, próg bezruchu 10 px, cluster_eps 120 px), E4 dla kamery
(σ 25 px, c_max 10). Mapy bez zaniku, ostatnia klatka.

Kryteria: zgodność ze ścieżkami ruchu, poprawność przypisania prędkości.

| Sweep | Wartości | Decyzja |
|---|---|---|
| sigma | σ 0,1 / 0,25 / 0,5 / 1,0 m × c_max 5 / 10 / 20 | autor 2026-12-03: σ dla widoku z góry wyznaczyć eksperymentalnie |
| cluster_eps_m | 0,5 / 1,0 / 1,5 m | autor 2026-12-03 (propozycja z planu); **odrzucone** (autor 2026-12-03), sweep usunięty z `run.py` |

```bash
cd experiments
uv run --project ../lib python 05_e5_birdseye/run.py --sweep sigma
```

## Metoda

- Siatka widoku z góry (`BirdsEyeViewHeatmap`) to prostokąt ograniczający
  widoczne podłoże (po odcięciu pasa przy horyzoncie, `horizon_margin` 0,1),
  dopasowany do rozmiaru klatki z zachowaniem proporcji. Skala px/m zależy
  więc od kalibracji i geometrii kamery:

| Nagranie | siatka (szer. × wys.) | px/m | σ 25 px = |
|---|---|---|---|
| walking_people | 1920 × 1036 | 67,4 | 0,37 m |
| SK Fizyka | 2542 × 2160 | 59,3 | 0,42 m |
| GM Fontanna | 2962 × 2160 | 30,1 | 0,83 m |
| SK Golski | 2076 × 2160 | 53,6 | 0,47 m |

- Dlatego σ podawana w metrach i przeliczana na px siatki per nagranie
  (`σ_px = σ_m · px/m`). `BirdsEyeViewVisualizer` = `HeatmapVisualizer` na
  czarnym tle, ta sama kalibracja c_max (szczyt rozmytej linii 1 px).
- Dla porównania σ 25 px w kamerze to w miejscach trajektorii (mediana,
  poziomo): walking_people 0,25 m, SK Fizyka 0,33 m, GM Fontanna 0,13 m,
  SK Golski 0,26 m (rośnie z odległością od kamery, p90 do 0,76 m).
- Metryki pomocnicze jak w E4 (`common.frames.render_stats`).

## Wyniki runu (`results/05_e5_birdseye/<stamp>_<sweep>/`)

- `<nagranie>/compare/birdseye__directional__all.png`: **główny widok**,
  wiersze σ [m], kolumny c_max.
- `<nagranie>/camera_ref/camera__directional__all_base.png`: ta sama mapa w
  kamerze (σ 25 px, c_max 10).
- `e5_summary.csv`: 1 wiersz = (nagranie, σ, c_max): skala, σ w px, metryki
  saturacji, rozkład prędkości.

## Run: sweep σ (2026-12-03, `results/05_e5_birdseye/20261203-210246_sigma`)

48 wariantów, 3,3 min.

% saturacji wśród zabarwionych pikseli (wiersze σ, kolumny c_max):

| Nagranie | σ [m] | 5 | 10 | 20 |
|---|---|---|---|---|
| walking_people | 0,1 | 0,2 | 0 | 0 |
| | 0,25 | 0,3 | 0 | 0 |
| | 0,5 | 1,2 | 0 | 0 |
| | 1,0 | 6,3 | 0 | 0 |
| SK Fizyka | 0,1 | 1,2 | 0,4 | 0,1 |
| | 0,25 | 6,9 | 0,6 | 0,1 |
| | 0,5 | 19,1 | 1,5 | 0 |
| | 1,0 | 23,3 | 11,9 | 0 |
| GM Fontanna | 0,1 | 14,1 | 4,7 | 1,7 |
| | 0,25 | 25,0 | 12,6 | 2,9 |
| | 0,5 | 27,2 | 18,9 | 7,5 |
| | 1,0 | 33,6 | 23,3 | 11,7 |
| SK Golski | 0,1 | 1,0 | 0,1 | 0 |
| | 0,25 | 7,6 | 0,1 | 0 |
| | 0,5 | 11,8 | 1,1 | 0 |
| | 1,0 | 16,4 | 6,9 | 0 |

Prędkości [km/h] (wszystkie punkty tracków z ID):

| Nagranie | p10 | mediana | p90 | p99 | > 20 km/h |
|---|---|---|---|---|---|
| walking_people | 0,3 | 2,9 | 3,9 | 6,9 | 0% |
| SK Fizyka | 0,1 | 3,3 | 21,5 | 38,5 | 15,4% |
| GM Fontanna | 0,1 | 0,7 | 19,5 | 25,0 | 8,6% |
| SK Golski | 0,2 | 5,0 | 20,0 | 26,1 | 10,0% |

### Obserwacje (do oceny autora)

- W widoku z góry ta sama σ w metrach daje dużo więcej saturacji na GM
  Fontanna niż na pozostałych PW: ruch skupiony na małym obszarze
  (~18×18 m) siatki 98×72 m, gęsty bieg (NOTES §1).
- Jak w E4: wyższa σ wymaga wyższego c_max. σ 0,1 m przy 54–67 px/m daje
  tory ruchu (jak σ 5 px w kamerze), σ 1,0 m scala sąsiednie ścieżki.
- Prędkości na PW: p90 ~20 km/h, p99 do 38,5 km/h (SK Fizyka). Bieg to
  ~10–15 km/h, więc część wartości to prawdopodobnie błąd odwzorowania
  daleko od kamery lub skoki pozycji (do sprawdzenia w punkcie „rozkład
  prędkości” E5).

### Wnioski (autor, 2026-12-03)

- Widok z góry: dobrze wyglądają mapy **σ 0,1 m, c_max 5** (walking_people
  7 px, SK Fizyka 6 px, GM Fontanna 3 px, SK Golski 5 px siatki).
- Uwaga (interpretacja, do potwierdzenia przez autora): w kamerze σ 5 px
  autor odrzucił jako „tory ruchu” (E4), a w widoku z góry podobnie wąska
  σ (3–7 px) wygląda dobrze. Możliwe wyjaśnienie: widok z góry pokazuje
  tory w metrach bez zniekształcenia perspektywy, więc ma inny cel niż
  mapa w kamerze.

## Run: sweep cluster_eps_meters (2026-12-03, `results/05_e5_birdseye/20261203-211114_cluster_eps_m`)

eps 0,5 / 1,0 / 1,5 m, mapy grup „2”, „3” w widoku z góry. W kamerze eps
120 px (E2) jako odniesienie (`camera_ref/`).

Mapy grup przy wybranym dla `all` ustawieniu (σ 0,1 m, c_max 5) są prawie
puste: masa map grup to 1–3% masy `all`. Dlatego każdą mapę grup
narysowano w 4 wariantach (`--group-vis`): σ 0,1 m / c_max 5 (= `all`),
σ 0,1 m / c_max 1, σ 0,25 m / c_max 1, σ 0,25 m / c_max 2.
`<nagranie>/compare/birdseye__cluster__{2,3}.png`: wiersze eps, kolumny
warianty rysowania.

Masa mapy (= liczba punktów osoba × klatka w grupie danej wielkości):

| Nagranie | mapa | 0,5 m | 1,0 m | 1,5 m | kamera 120 px |
|---|---|---|---|---|---|
| walking_people | 2 | 858 | 2456 | 2650 | 2178 |
| | 3 | 27 | 1218 | 2019 | 1218 |
| SK Fizyka | 2 | 296 | 812 | 1444 | 1130 |
| | 3 | 9 | 387 | 873 | 669 |
| GM Fontanna | 2 | 808 | 3268 | 3496 | 3012 |
| | 3 | 33 | 687 | 1272 | 1119 |
| SK Golski | 2 | 484 | 680 | 858 | 592 |
| | 3 | 9 | 138 | 300 | 180 |

### Obserwacje (do oceny autora)

- eps 0,5 m: grupy 3-osobowe prawie nie występują (9–33 punkty), osoby
  idące obok siebie są zwykle dalej niż 0,5 m (środki stóp).
- Masa map przy eps w kamerze 120 px (wybór E2) mieści się między
  eps 1,0 a 1,5 m na PW (GM Fontanna i SK Golski bliżej 1,0 m).
- W widoku z góry eps w metrach działa jednakowo w całym kadrze; w kamerze
  120 px to w metrach więcej daleko od kamery niż blisko (perspektywa).
- Mapy grup wymagają osobnego c_max (niższego niż `all`); σ 0,25 m / c_max 1
  daje czytelne plamy grup.

### Wnioski (autor, 2026-12-03)

- **Rezygnacja z `cluster_eps_meters`.** Sweep nic nie wnosi: mapy grup w
  widoku z góry nie dają użytecznej informacji przy żadnym eps.
- Jedyne jako tako poprawne wyniki: wariant rysowania **σ 0,1 m, c_max 1**.
- Skutek: sweep `--sweep cluster_eps_m` usunięty z `run.py` (wersja z
  sweepem: historia git). Run zostaje jako dokumentacja decyzji. Mapy grup
  w widoku z góry nie są dalej badane; `lib` zostaje z domyślnym 1,0 m.

## Run: kamera vs widok z góry (2026-12-03, `results/05_e5_birdseye/20261203-222647_views`; po poprawce prędkości `20261203-231157_views`)

Jedno odtworzenie na nagranie, wszystkie typy map, oba widoki, ostatnia
klatka, bez zaniku. 104 rysunki, 5,4 min.

- Rysowanie = wybrane wartości: kamera σ 25 px / c_max 10 (E4), widok z
  góry σ 0,1 m / c_max 5 (E5). Mapy grup: kamera c_max 3 (jak oceniane w
  E2), widok z góry σ 0,1 m / c_max 1 (autor, wyżej). `cluster_eps_meters`
  = 1,0 m (domyślne `lib`).
- `<nagranie>/views/<typ>.png`: **główny widok**, wiersze buckety,
  kolumny kamera | widok z góry. roi / tripwire tylko walking_people (PW
  bez zdefiniowanego ROI i tripwire).
- `e5_summary.csv`: 1 wiersz = (nagranie, mapa, widok): masa, max,
  metryki saturacji, `bev_to_cam_mass`.

Masa widok z góry / kamera:

| Mapa | walking_people | SK Fizyka | GM Fontanna | SK Golski |
|---|---|---|---|---|
| directional/all | 0,88 | 0,71 | 0,20 | 0,46 |
| directional/static | 0,46 | 0,40 | 0,40 | 0,43 |
| directional/up | 1,11 | 1,44 | 0,60 | 0,08 |
| directional/down | 0,85 | 0,09 | 0,78 | 4,05 |
| speed/fast | 0,90 | 0,68 | 0,15 | 0,45 |
| speed/slow | 0,90 | 1,12 | 0,55 | 0,62 |
| cluster/2 | 1,13 | 0,72 | 1,08 | 1,15 |
| cluster/3 | 1,00 | 0,58 | 0,61 | 0,77 |

### Obserwacje (do oceny autora)

- Masa mapy ruchu to nie liczba punktów: ruch rysowany jest linią 1 px
  między kolejnymi pozycjami, więc masa = długość drogi w px danej mapy.
  W kamerze droga blisko kamery ma dużo px, w widoku z góry px/m stałe.
  Stąd GM Fontanna 0,20 (bieg tuż przed kamerą, 30 px/m w siatce).
  Mapy punktowe (grupy) mają stosunek ~0,6–1,15.
- Kierunki nie odpowiadają sobie między widokami: w kamerze up/down/left/
  right to osie obrazu, w widoku z góry osie świata z homografii
  (`direction_label_world`). SK Fizyka: bieg „w dół” w kamerze to „w prawo”
  w widoku z góry; SK Golski down 4,05 vs up 0,08 (odwrotna orientacja osi
  świata). Nazwy bucketów w widoku z góry zależą od układu współrzędnych
  kalibracji.
- `static` w widoku z góry ma ~40–46% masy kamery na wszystkich
  nagraniach: próg bezruchu w świecie to `world_static_threshold` 0,05 m
  (baza `lib`, nie badany w E2; w kamerze 10 px). Przy N 15 / 20 fps to
  0,24 km/h, w kamerze 10 px to zwykle więcej niż 0,05 m.
- Krawędzie: w kamerze czerwony pas na dolnej krawędzi (SK Fizyka,
  GM Fontanna): stopy poza kadrem przycięte do ostatniego wiersza
  (`clamp_points_to_heatmap_points`). Na SK Fizyka w widoku z góry
  podobna linia przy prawej krawędzi siatki (do sprawdzenia w punkcie
  „przycięcia do krawędzi”).
- GM Fontanna w widoku z góry: cały ruch na małym fragmencie siatki, σ 0,1 m
  = 3 px, mapa mało czytelna (NOTES §1, geometria).
- Mapy grup w kamerze przy c_max 3 prawie puste na PW (saturacja 0%,
  górna połowa skali ≤ 0,15% klatki).

### Wnioski (autor, 2026-12-03)

- **GM Fontanna**: mapa z góry słabej jakości. Przyczyny: trudność
  wyznaczenia homografii na tym kadrze, ucięcie toru biegu przez kadr
  kamery, linia horyzontu widoczna w kadrze (NOTES §1).
- **SK Fizyka**: w kadrze kamery słabo widać osoby stojące w lewym górnym
  rogu (daleko od kamery). Widok z góry je uwydatnia: wyraźne czerwone
  wyspy (stojące osoby).
- **SK Golski**: widoki dobrze się pokrywają. Z góry widać oddzielne tory
  biegaczy (jeden biegacz zboczył z toru i skręcił wcześniej), osobny ruch
  strażnika, osobno osoby idące chodnikiem i po trawie.
- Widok z góry daje ciekawą perspektywę, ale najlepiej działa
  **połączenie obu widoków**: trasy dobrze ogląda się naniesione na kadr
  kamery, a pojedyncze stojące osoby daleko od kamery są lepiej widoczne
  z góry (perspektywa kamery je pomniejsza, widok z góry ma stałą skalę
  w metrach).
- Kierunki w widoku z góry w osiach świata z kalibracji (nie odpowiadają
  kierunkom w kamerze): **zamierzone**, widok z góry ma przedstawiać osie
  świata. Zostaje.
- `world_static_threshold` zostaje 0,05 m (domyślne `lib`, nie badany).
- Pas na krawędzi kadru (przycięcia): nie sprawdzamy, przyczyna znana.
  Osoba wychodząca z kadru jest dalej wykrywana, ale stopy są poza kadrem,
  więc środek dolnej krawędzi ramki (punkt mapy) przesuwa się w górę
  tułowia i leży na dolnej krawędzi kadru. Kolejne takie punkty tworzą
  czerwony pas.

## Rozkład prędkości (2026-12-03, `results/05_e5_birdseye/20261203-222647_views/speed`)

`05_e5_birdseye/speed.py <run>`: analiza `tracks.csv` runu `views` (bez
ponownego odtwarzania). Wyniki: `speed/speed_summary.csv` (per nagranie),
`speed_tracks.csv` (per track), `speed_points.csv`, `plots/speed_<nagranie>.png`
(histogram punktów, histogram median tracków ≥ 2 s, prędkość vs pozycja w
kadrze).

Jak `lib` liczy prędkość (`MomentumTracker`): przemieszczenie w świecie od
najstarszego punktu bufora (do N = 15 punktów) do bieżącego, podzielone
przez **liczbę punktów** / fps, potem mediana z ostatnich N wartości.
Skrypt odtwarza tę wartość z `tracks.csv` (różnica ≤ 1,5·10⁻⁶ km/h) i liczy
wariant z czasem z **numerów klatek** („span w klatkach”).

| | walking_people | SK Fizyka | GM Fontanna | SK Golski |
|---|---|---|---|---|
| p90 / p99 / max `lib` [km/h] | 3,9 / 6,9 / 33 | 21,5 / 38,5 / 189 | 19,5 / 25,0 / 95 | 20,0 / 26,1 / 47 |
| p90 / p99 / max span w klatkach | 3,8 / 6,0 / 33 | 20,6 / 31,3 / 53 | 19,1 / 24,5 / 73 | 19,9 / 24,6 / 39 |
| > 40 km/h `lib` / span w klatkach | 0 / 0% | 0,72 / 0,09% | 0,19 / 0,08% | 0,08 / 0% |
| punkty z przerwą w oknie N | 10% | 28% | 14% | 17% |
| tracki ≥ 2 s (biegnące, mediana > 7 km/h) | 62 (0) | 42 (27) | 90 (57) | 30 (19) |
| mediana tracka ≥ 2 s: mediana / max [km/h] | 3,1 / 5,2 | 17,5 / 27,7 | 15,7 / 26,6 | 17,2 / 22,4 |
| udział punktów > 20 km/h na dolnej krawędzi kadru | 0% | 3% | 32% | 2% |

### Obserwacje (do oceny autora)

- **Przerwy w tracku zawyżają prędkość** (NOTES §5). Gdy track znika na
  k klatek (do L = 30) i wraca z tym samym ID, bufor ma te same punkty, ale
  dłuższy czas. `lib` dzieli przez liczbę punktów, więc zaniża czas. Dotyczy
  10–28% punktów. Z czasem z numerów klatek max spada 189 → 53 km/h (SK
  Fizyka), 95 → 73 (GM Fontanna), > 40 km/h prawie znika, p99 SK Fizyka
  38,5 → 31,3. Mediana z N wartości tłumi większość skoków, dlatego p90 się
  prawie nie zmienia.
- Po korekcie zostaje: biegacze (tracki ≥ 2 s z medianą > 7 km/h) mają
  medianę **~16–17,5 km/h** na wszystkich trzech PW, pojedyncze tracki do
  22–28 km/h. To zgodne między trzema niezależnymi kalibracjami, ale
  szybciej niż typowy bieg amatorski (10–15 km/h). Albo realne tempo
  (krótki bieg, finisz), albo systematyczny błąd skali homografii. Wymaga
  wiedzy o biegu (autor).
- Chód na walking_people: mediana tracka ~3 km/h (typowo 4–5 km/h).
  Homografia szacowana, więc możliwe zaniżenie skali.
- GM Fontanna: 32% punktów > 20 km/h ma dół ramki na dolnej krawędzi kadru.
  To ten sam efekt co czerwony pas (osoba wychodzi z kadru, punkt przesuwa
  się w górę tułowia), więc zawyża też prędkość. Na pozostałych PW ≤ 3%.
- Prędkość a pozycja w kadrze: zależność odzwierciedla głównie to, gdzie
  w kadrze biegną biegacze, a nie błąd odwzorowania daleko od kamery
  (wykres, prawy panel).

### Wnioski (autor, 2026-12-03)

- Tempo biegaczy ~16–17,5 km/h jest **realne**: fragment obejmuje drugie
  okrążenie najszybszej czołówki biegu, więc średnia może być wyższa niż
  dla całego biegu.
- Błąd przerw w tracku: **poprawić w `lib`** (niżej).

### Poprawka `lib` (2026-12-03, run `results/05_e5_birdseye/20261203-231157_views`)

`MomentumTracker` trzyma obok bufora punktów bufor numerów klatek
(`id_frame_tracker`). Licznik klatek `frame_idx` rośnie na końcu
`flush_lost_tracks_buffers` (wywoływane raz na klatkę po `update_batch`,
już wcześniej liczyło `max_lost_frames`). Czas okna = różnica numerów
klatek zamiast `len(history)`, w `update` i przy wygaszaniu zgubionego
tracka (flush). Bez przerw wynik w `update` identyczny jak wcześniej. Przy
flush znika przy okazji pomyłka o jeden (N punktów = N − 1 odstępów, było N).

Weryfikacja (ponowny run `views`, `speed.py`): `speed_km_h` = przeliczenie z
numerów klatek (max różnica ≤ 1,5·10⁻⁶ km/h), od starej metody różni się do
183 km/h. Rozkład jak w wariancie „span w klatkach” wyżej (max 53 / 73 /
39 km/h na SK Fizyka / GM Fontanna / SK Golski, > 40 km/h ≤ 0,09%).

Zmiana masy map względem runu `20261203-222647_views` (przed poprawką):
tylko mapy prędkości. `slow` +2 do +19% (SK Fizyka, SK Golski najwięcej),
`fast` −0,4 do −7%. Mapy directional, cluster, roi, tripwire bez zmian (kierunek
liczony z przemieszczenia, bez czasu). Prędkości w `tracks.csv` /
`e5_summary.csv` runów E1–E5 sprzed poprawki liczone starą metodą.
