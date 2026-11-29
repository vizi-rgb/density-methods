# E1: detekcja i śledzenie

Parametry: `imgsz`, `conf` (detekcja YOLO), `track_buffer` (= L,
`max_lost_frames`). Jeden zmieniany naraz, sekwencyjnie: imgsz → conf → tb
(wybrana wartość przechodzi dalej). Nagrania: walking_people + 3 PW (całe).
Kryteria (pracy): artefakty błędów detekcji/śledzenia, ciągłość trajektorii.
Ocena jakościowa = autor; tu klatki, zestawienia i metryki pomocnicze.

| Sweep | Wartości | Stałe |
|---|---|---|
| imgsz | 640 / 960 / 1280 / 1920 | conf 0,25, tb 30 |
| conf | 0,10 / 0,15 / 0,25 / 0,40 (wariant A: progi BoT-SORT stałe) | wybrany imgsz, tb 30 |
| track_buffer | 1 / 5 / 10 / 20 / 30 | wybrane imgsz, conf |

```bash
cd experiments
uv run --project ../lib python 01_e1_detection/run.py --sweep imgsz
uv run --project ../lib python 01_e1_detection/run.py --sweep conf --imgsz <wybrany>
uv run --project ../lib python 01_e1_detection/run.py --sweep track_buffer --imgsz <..> --conf <..>
# kontrolnie: tracker z fuse_score=False (botsort.yaml bez zmian)
uv run --project ../lib python 01_e1_detection/run.py --sweep conf --imgsz 1280 --no-fuse-score
```

## Metoda

- YOLO (yolo26n, CPU, iou 0,7) raz na (nagranie, imgsz) z `conf_min = 0,10`
  → `results/_cache/det/`. Każdy brakujący cache budowany w osobnym procesie
  (`common/build_cache.py`), więc fps YOLO i szczytowy RSS dotyczą tylko
  tego imgsz.
- conf = filtr `conf > c` na cache, track_buffer = BoT-SORT offline.
  Zgodność z `model.track()` potwierdzona w E0 (`00_e0_infra/README.md`).
- Mapy bez zaniku, wartości bazowe (N 15, σ 25, c_max 3, α 0,5).

## Wyniki runu (`results/01_e1_detection/<stamp>_<sweep>/`)

- `e1_summary.csv`: 1 wiersz = (nagranie, konfiguracja): detekcje/klatkę,
  tracki/klatkę, unikalne ID, mediana/p90 długości tracka, tracki < 1 s,
  tracki z przerwami, klatki bez tracków, mediana prędkości, fps YOLO,
  szczytowy RSS runu YOLO, masa i pokrycie mapy `all`.
- `<nagranie>/<config>/`: `per_frame.csv`, `tracks.csv`, `summary.json`,
  `maps_last.npz` (surowe mapy z ostatniej klatki → E4 bez ponownego liczenia),
  `frames/yolo/<idx>.png` (co 5 s + ostatnia), `frames/<mapa>/<last>.png`
  (`camera/directional/all`, `birdseye/directional/all`, `camera/speed/{slow,fast}`,
  `camera/cluster/2`), `plots/`.
- `<nagranie>/compare/`: te same klatki, wszystkie konfiguracje obok siebie.
- `plots/<nagranie>_{det_tracks,track_lengths,bars}.png`.

## Run: sweep imgsz (2026-11-28, `results/01_e1_detection/20261128-233444_imgsz`)

conf 0,25, tb 30, CPU (Apple), 16 konfiguracji, 24 min, 2,4 GB.

| Nagranie | imgsz | det/kl. | tracki/kl. | unikalne ID | mediana tracka [s] | tracki < 1 s | fps YOLO | szczyt RSS [MB] |
|---|---|---|---|---|---|---|---|---|
| walking_people | 640 | 23,6 | 20,3 | 70 | 2,9 | 39% | 56,5 | 504 |
| | 960 | 30,6 | 27,3 | 77 | 3,8 | 26% | 34,5 | 556 |
| | 1280 | 36,1 | 33,6 | 89 | 3,9 | 25% | 22,7 | 629 |
| | 1920 | 41,1 | 38,4 | 111 | 3,6 | 32% | 12,0 | 831 |
| SK Fizyka | 640 | 6,9 | 5,4 | 48 | 2,7 | 33% | 54,8 | 879 |
| | 960 | 9,6 | 7,7 | 59 | 3,0 | 25% | 33,1 | 931 |
| | 1280 | 13,3 | 11,4 | 76 | 1,9 | 39% | 22,1 | 1001 |
| | 1920 | 16,4 | 13,3 | 114 | 1,0 | 51% | 11,7 | 1204 |
| GM Fontanna | 640 | 15,5 | 12,7 | 103 | 2,4 | 20% | 53,8 | 873 |
| | 960 | 21,2 | 18,9 | 123 | 2,8 | 27% | 33,3 | 923 |
| | 1280 | 24,0 | 21,6 | 125 | 3,0 | 19% | 22,1 | 996 |
| | 1920 | 27,2 | 25,0 | 165 | 2,6 | 38% | 11,8 | 1186 |
| SK Golski | 640 | 6,5 | 5,7 | 45 | 3,5 | 31% | 54,7 | 875 |
| | 960 | 7,9 | 6,9 | 49 | 3,4 | 31% | 33,5 | 928 |
| | 1280 | 8,9 | 7,9 | 74 | 1,1 | 49% | 22,3 | 995 |
| | 1920 | 9,8 | 9,1 | 58 | 4,3 | 28% | 11,8 | 1196 |

fps YOLO = 1000 / średnia (preprocess + inference + postprocess) z `raw.speed`,
bez dekodowania wideo. Szczyt RSS = `ru_maxrss` procesu budującego dany cache
(osobny proces na cache). Cache 640 dla walking_people i GM Fontanna
przebudowano po runie w czystym procesie (pierwotnie powstały w procesie E0,
RSS zawyżony o ~100–150 MB). Detekcje bitowo identyczne, w tabeli fps/RSS
z nowego cache.

Obserwacje (do oceny autora, bez wyboru wartości):

- Liczba detekcji i tracków na klatkę rośnie monotonicznie z imgsz (od 640
  do 1920: ×1,5–2,4). Dochodzą głównie osoby dalekie, w górnej części kadru:
  na mapach trajektorie wydłużają się w głąb sceny (SK Fizyka: biegacze przy
  dalekiej bramie od 960, GM Fontanna: dalsza ścieżka od 960).
- Koszt: fps YOLO 54–57 → 33–35 → 22–23 → 12 (≈ ∝ imgsz²), RSS +~330 MB
  (640 → 1920).
- Fragmentacja nie maleje z imgsz: odsetek tracków < 1 s i liczba
  unikalnych ID rosną przy 1280/1920 (SK Fizyka 1920: 51%, mediana tracka
  1,0 s). Krótkie tracki mają niski conf (mediana ~0,45 vs ~0,8 dla
  długich) i dają tylko 1,4–5% punktów, więc mało wpływają na masę map.
  Przy 1920 na walking_people i GM Fontanna krótkie tracki nie są mniejsze
  od długich, czyli to raczej fragmentacja / fałszywe detekcje niż dalekie
  osoby (do obejrzenia: `compare/yolo_*.png`).
- GM Fontanna 1280/1920: nasycona plama w grupie stojących osób (gęsta
  grupa, drgające boxy) — artefakt widoczny w `compare/camera__directional__all_614.png`.
- Mediana prędkości SK Fizyka skacze (6,3 / 8,9 / 3,3 / 4,1 km/h): przy
  wyższym imgsz dochodzą dalekie, wolniejsze/stojące osoby i zmienia się
  mieszanka, nie tylko jakość pomiaru.
- Klatek bez tracków: 0 we wszystkich konfiguracjach.

### Decyzja: imgsz = 1280 (autor, 2026-11-29)

Wybór między 960 a 1280: 640 daje za mało detekcji (dalekie osoby
niewykryte), 1920 za mały fps. Porównanie 960 → 1280 (conf 0,25, tb 30):

| Nagranie | Detekcje/kl. | w tym conf ≥ 0,4 | Tracki ≥ 2 s | % punktów w trackach ≥ 2 s | fps YOLO |
|---|---|---|---|---|---|
| walking_people | 30,6 → 36,1 | 25,3 → 32,3 | 47 → 59 | 94,2 → 95,9 | 34,5 → 22,7 |
| SK Fizyka | 9,6 → 13,3 | 7,1 → 10,3 | 35 → 37 | 92,3 → 94,1 | 33,1 → 22,1 |
| GM Fontanna | 21,2 → 24,0 | 18,3 → 20,9 | 79 → 85 | 95,7 → 95,3 | 33,3 → 22,1 |
| SK Golski | 7,9 → 8,9 | 6,7 → 7,8 | 28 → 28 | 93,9 → 90,0 | 33,5 → 22,3 |

Uzasadnienie:

- Dodatkowe detekcje przy 1280 są w większości pewne (conf ≥ 0,4, powyżej
  `new_track_thresh`), a nie słabe/fałszywe.
- Liczba długich trajektorii (≥ 2 s) rośnie lub się nie zmienia, mapy sięgają
  głębiej w kadr (osoby wykrywane wyżej w obrazie).
- Wzrost fragmentacji (więcej tracków < 1 s) to głównie dodatkowe krótkie
  tracki obok istniejących, a nie rozpad dotychczasowych trajektorii: udział
  punktów w długich trackach zostaje ~94–96% (wyjątek: SK Golski 93,9 → 90,0%).
- Kryteria E1 dotyczą jakości (artefakty, ciągłość trajektorii); koszt
  (fps YOLO −33%: 33 → 22) mierzy E7.
- Ryzyka do obserwacji w dalszych etapach: SK Golski (więcej krótkich
  tracków), GM Fontanna (nasycona plama w gęstej grupie stojących osób).

Odrzucenie 1920 (porównanie 1280 → 1920):

| Nagranie | Detekcje/kl. | Tracki ≥ 2 s | Tracki < 1 s | % punktów w trackach ≥ 2 s | fps YOLO | szczyt RSS [MB] |
|---|---|---|---|---|---|---|
| walking_people | 36,1 → 41,1 | 59 → 65 | 22 → 35 | 95,9 → 95,2 | 22,7 → 12,0 | 629 → 831 |
| SK Fizyka | 13,3 → 16,4 | 37 → 46 | 30 → 58 | 94,1 → 91,2 | 22,1 → 11,7 | 1001 → 1204 |
| GM Fontanna | 24,0 → 27,2 | 85 → 91 | 24 → 62 | 95,3 → 95,8 | 22,1 → 11,8 | 996 → 1186 |
| SK Golski | 8,9 → 9,8 | 28 → 38 | 36 → 16 | 90,0 → 95,3 | 22,3 → 11,8 | 995 → 1196 |

1920 nie jest gorszy jakościowo (więcej długich tracków, SK Golski nawet
lepiej). Odrzucony z powodu **kosztu przy malejącym zysku**, nie jakości:

1. **Malejący zysk.** Każdy krok imgsz kosztuje coraz więcej fps, a daje
   coraz mniej nowych detekcji (koszt YOLO rośnie ≈ z imgsz², a dalekich
   osób do „odzyskania” jest coraz mniej):

   | Krok | Przyrost detekcji/kl. | Spadek fps YOLO | Szczyt RSS |
   |---|---|---|---|
   | 960 → 1280 | +13–38% | −33% (33 → 22) | +~70 MB |
   | 1280 → 1920 | +10–23% | −47% (22 → 12), ~2× wolniej | +~200 MB |

   Wzrost liczby długich trajektorii przy 1280 → 1920 (+6 do +10 na
   nagranie) jest podobny do kroku 960 → 1280, ale za blisko dwukrotnie
   wyższą cenę obliczeniową.
2. **fps poniżej tempa nagrań.** Przy 1920 sam YOLO (bez trackera, map,
   rysowania i dekodowania wideo) osiąga ~12 fps, mniej niż 20 fps nagrań PW
   (i 25 fps walking_people): przetwarzanie ~1,7× wolniejsze od czasu
   rzeczywistego jeszcze przed naszymi modułami. Przy 1280 sam YOLO (~22 fps)
   mieści się w 20 fps, choć pełny potok z mapami już nie (pomiar w E7).
3. **Więcej szumu.** Na 3 z 4 nagrań przybywa krótkich tracków (< 1 s):
   GM Fontanna 24 → 62, SK Fizyka 30 → 58, walking_people 22 → 35.
4. **Pamięć.** Szczytowy RSS procesu YOLO +~200 MB (4K: ~1000 → ~1200 MB).

fps YOLO = 1000 / średnia (preprocess + inference + postprocess) z
`raw.speed`, CPU, yolo26n; nie jest to fps całego potoku (ten mierzy E7).

Do wyboru imgsz przez autora: `compare/yolo_<idx>.png` (ramki co 5 s),
`compare/camera__directional__all_<last>.png`, `plots/<nagranie>_*.png`.

## Run: sweep conf (2026-11-29, `results/01_e1_detection/20261129-182810_conf`)

imgsz 1280, tb 30, 16 konfiguracji (cache z sweepu imgsz, bez ponownego YOLO).

Detekcje/klatkę (średnio):

| Nagranie | 0,10 | 0,15 | 0,25 | 0,40 |
|---|---|---|---|---|
| walking_people | 43,5 | 40,1 | 36,1 | 32,3 |
| SK Fizyka | 20,3 | 16,6 | 13,3 | 10,3 |
| GM Fontanna | 30,9 | 27,8 | 24,0 | 20,9 |
| SK Golski | 12,6 | 10,4 | 8,9 | 7,8 |

**conf 0,10 / 0,15 / 0,25 dają identyczne tracki** (`tracks.csv` bajt
w bajt, więc i mapy). Przyczyna: detekcje ze score < 0,3 nie wpływają na
BoT-SORT, bo etap 2 ByteTrack jest martwy przy `fuse_score: True`
(NOTES §3). Przy conf 0,10 to 20–40% detekcji na klatkę (pasmo 0,1–0,3),
widocznych na `frames/yolo/`, ale nieużywanych przez tracker.

Jedyna realna zmiana, 0,25 → 0,40:

| Nagranie | Tracki < 1 s | Tracki z przerwami | Mediana tracka [s] |
|---|---|---|---|
| walking_people | 24,7% → 28,1% | 50 → 64 | 3,88 → 3,56 |
| SK Fizyka | 39,5% → 40,8% | 48 → 48 | 1,90 → 1,80 |
| GM Fontanna | 19,2% → 24,0% | 75 → 85 | 3,00 → 3,00 |
| SK Golski | 48,7% → 57,1% | 35 → 37 | 1,05 → 0,65 |

0,40 wycina pasmo 0,3–0,4, które przedłużało istniejące trajektorie.

### Kontrolnie: `fuse_score: False` (`results/01_e1_detection/20261129-191533_conf_nofuse`)

Etap 2 ożywa, conf zaczyna mieć znaczenie (niższy = lepsza ciągłość).
fuse włączony / wyłączony:

| Nagranie | conf | Tracki z przerwami | Tracki < 1 s [%] | Mediana tracka [s] |
|---|---|---|---|---|
| walking_people | 0,10 | 50 / 23 | 24,7 / 20,7 | 3,88 / 4,52 |
| walking_people | 0,25 | 50 / 41 | 24,7 / 20,2 | 3,88 / 4,64 |
| SK Fizyka | 0,10 | 48 / 31 | 39,5 / 28,8 | 1,90 / 3,10 |
| SK Fizyka | 0,25 | 48 / 52 | 39,5 / 36,4 | 1,90 / 2,10 |
| GM Fontanna | 0,10 | 75 / 40 | 19,2 / 16,7 | 3,00 / 3,22 |
| GM Fontanna | 0,25 | 75 / 68 | 19,2 / 19,5 | 3,00 / 3,05 |
| SK Golski | 0,10 | 35 / 30 | 48,7 / 41,4 | 1,05 / 1,48 |
| SK Golski | 0,25 | 35 / 40 | 48,7 / 47,3 | 1,05 / 1,10 |

Pełne tabele: `e1_summary.csv` obu runów. Metryki nie mówią, czy dłuższe
tracki są poprawne (ID switchy nie mierzymy).

### Decyzja: conf = 0,25, `fuse_score: True` (autor, 2026-11-29)

Tracker poza zakresem badań, tracking satysfakcjonujący, więc
`fuse_score` zostaje. Przy tej konfiguracji conf ≤ 0,3 jest równoważny dla
map, 0,40 pogarsza ciągłość; wybrano wartość z pracy (0,25).


## Run: sweep track_buffer (2026-11-29, `results/01_e1_detection/20261129-212549_track_buffer`)

imgsz 1280, conf 0,25, L = 1 / 5 / 10 / 20 / 30 kl., 20 konfiguracji (cache,
tylko BoT-SORT offline). `track_buffer` to liczba klatek niezależnie od fps
(30 kl. = 1,2 s przy 25 fps walking_people, 1,5 s przy 20 fps PW).

| Nagranie | Unikalne ID | Mediana tracka [s] | Tracki < 1 s [%] | Tracki z przerwami |
|---|---|---|---|---|
| walking_people | 125 / 103 / 97 / 90 / 89 | 1,64 / 2,40 / 3,20 / 3,82 / 3,88 | 45,6 / 35,0 / 28,9 / 25,6 / 24,7 | 53 / 52 / 54 / 51 / 50 |
| SK Fizyka | 149 / 103 / 93 / 80 / 76 | 0,70 / 1,40 / 1,55 / 1,75 / 1,90 | 55,7 / 46,6 / 46,2 / 38,8 / 39,5 | 76 / 65 / 60 / 51 / 48 |
| GM Fontanna | 166 / 140 / 134 / 129 / 125 | 2,20 / 2,90 / 2,95 / 3,00 / 3,00 | 34,3 / 26,4 / 25,4 / 20,2 / 19,2 | 78 / 75 / 77 / 77 / 75 |
| SK Golski | 94 / 79 / 75 / 75 / 74 | 0,88 / 1,05 / 1,05 / 1,05 / 1,05 | 53,2 / 48,1 / 49,3 / 49,3 / 48,6 | 43 / 40 / 37 / 36 / 35 |

(kolejno L = 1 / 5 / 10 / 20 / 30)

- Większe L poprawia ciągłość na wszystkich nagraniach (mniej ID, dłuższe
  tracki), ale z malejącym zyskiem: najwięcej daje 1 → 5–10, 20 → 30 to
  już niewielkie zmiany, SK Golski stoi od L = 10.
- Tracki/klatkę rosną tylko o 1–4% (np. walking_people 33,1 → 33,6):
  zgubiony track nie trafia do wyjścia, więc L prawie nie zmienia liczby
  osób w klatce ani map gęstości. Wpływa na ciągłość trajektorii, czyli na
  mapy kierunkowe, prędkości, ROI/tripwire.
- L nie usuwa fragmentacji: SK Golski przy L = 30 nadal ~49% tracków < 1 s.
  Rwanie się wynika raczej z braku podtrzymania tracków słabymi detekcjami
  (`fuse_score: True`, NOTES §3) niż z czasu życia zgubionego tracka.
- ID switchy nie mierzymy: większe L zwiększa ryzyko przypięcia zgubionego
  tracka do innej osoby, czego metryki nie pokazują.

### Decyzja: track_buffer = L = 30 (autor, 2026-11-29)

Wartość bazowa: najlepsza ciągłość na wszystkich nagraniach, krzywa
wypłaszczona już przy 20–30. Wyższych wartości nie sprawdzano.
