# E6: porównanie z Ultralytics Heatmaps

Mapa systemu bez zaniku vs `ultralytics.solutions.Heatmap` (ultralytics 8.4.37),
ten sam detektor i tracker. Nagrania: wszystkie. Kryteria: ciągłość
trajektorii, zgodność ze ścieżkami ruchu. Ocena: autor, na ostatniej klatce
(reguła dla map bez zaniku).

```bash
cd experiments
uv run --project ../lib --with shapely python 06_e6_ultralytics/run.py
# smoke: --videos walking_people --max-frames 60
```

`shapely` wymagane przez Ultralytics Solutions, brak w venv `lib`;
`--with shapely` dokłada go tylko na czas uruchomienia (bez zmiany `lib/pyproject.toml`).

## Ustawienia

| | System | Ultralytics Heatmap |
|---|---|---|
| detekcja | YOLO26n, imgsz 1280, conf 0,25, iou 0,7, classes [0] (cache E1) | to samo, własne `model.track()` na każdej klatce |
| tracker | BoT-SORT, L 30 (offline na cache) | ten sam YAML (`botsort_e6.yaml` w runie) |
| mapa | camera directional `all`, punkt = środek dolnej krawędzi bboxa, N 15, próg bezruchu 10 px, bez zaniku | +2 w kole wpisanym w bbox (r = ½ krótszego boku), bez zaniku |
| normalizacja | stała: rozmycie σ 25 px, c_max 10 (E4) | min-max w każdej klatce (`cv2.NORM_MINMAX`) |
| nakładka | alpha 0,5, JET | 0,5 / 0,5, JET, tylko w klatkach z trackami |
| pozostałe | – | `region=None` (bez liczenia IN/OUT), `line_width=1` (przy `region=None` bez wpływu), `show_conf/labels` bez wpływu (ramki nie są rysowane) |

Decyzje ustawień: autor 2026-12-03. `imgsz` nie jest polem `SolutionConfig`
(`ValueError` przy podaniu), przekazywane przez `heatmap.track_add_args["imgsz"]`.
Domyślny colormap Ultralytics to `COLORMAP_DEEPGREEN`, ustawiony JET.

## Kontrola: te same tracki

Skrypt porównuje tracki Ultralytics (`hm.track_ids`, `hm.boxes`) z replayem
na cache (`track_agreement.json`). Smoke (walking_people, 60 kl.): 2220/2220
par (klatka, ID) wspólnych, różnica bboxów max 1e-4 px. Różnice map wynikają
więc tylko z budowy mapy i wizualizacji, nie z detekcji ani trackingu.

## Wyniki

Run: `results/06_e6_ultralytics/20261203-232740_compare`. Zestawienia: `compare/<nagranie>_<ostatnia klatka>.png`
(lewa: system, prawa: Ultralytics).

| Nagranie | kl. | ID (sys = UL) | pary (kl., ID) wspólne | maks. różnica bbox [px] | UL fps (YOLO + mapa) | UL max mapy | UL % niezerowych |
|---|---|---|---|---|---|---|---|
| walking_people | 341 | 89 | 11460 / 11460 | 1e-4 | 17,6 | 1044 | 61,6 |
| SK Fizyka | 602 | 76 | 6844 / 6844 | 6e-5 | 12,3 | 1078 | 44,6 |
| GM Fontanna | 615 | 125 | 13292 / 13292 | 1e-4 | 9,8 | 2386 | 48,8 |
| SK Golski | 617 | 74 | 4891 / 4891 | 2e-4 | 12,2 | 868 | 49,3 |

Tracki identyczne na wszystkich nagraniach (te same ID w każdej klatce).
fps UL tylko pomocniczo (w procesie działa też replay systemu); pomiar wydajności: E7.

Obserwacje (opis, ocena: autor):

- UL: wkład osoby = koło wielkości bboxa, więc bliskie osoby dają duże plamy,
  dalekie małe; ślad idącej osoby to ciąg nakładających się kół.
- UL: max mapy wyznaczają osoby stojące (+2 na klatkę w tym samym miejscu,
  max 868–2386 po ~30 s). Po normalizacji min-max trasy ruchu (biegacze PW,
  przechodnie walking_people) zostają w dolnej, niebieskiej części skali;
  kolor widoczny tylko przy stojących (kibice GM Fontanna, grupa walking_people).
- System: trasy biegu widoczne jako pasma (σ 25, c_max 10), stojący jako
  nasycone punkty przy stopach; czerwony pas na dolnej krawędzi PW = przycięcie
  punktów do kadru (E5, nie badane).

Rozkład wartości mapy UL na ostatniej klatce (`heatmap_last.npz`, piksele niezerowe):

| Nagranie | max | mediana | < 10% max | ≥ 50% max |
|---|---|---|---|---|
| walking_people | 1044 | 42 | 90,5% | 0,47% |
| SK Fizyka | 1078 | 50 | 91,3% | 0,16% |
| GM Fontanna | 2386 | 150 | 67,1% | 1,03% |
| SK Golski | 868 | 42 | 75,5% | 0,19% |

Typowy ślad ruchu = 4–5% max (kolor ~10–12 / 255, ciemnoniebieski). Max rośnie
z czasem (brak zaniku), więc trasy ruchu bledną coraz bardziej. UL nie ma zaniku
(`np.zeros_like(im0) * 0.99` przy inicjalizacji to mnożenie zer, brak parametru
`decay_factor` w 8.4.37).

## Ocena autora (2026-12-04)

- **Stała skala lepsza od min-max.** Mapy systemu nadają się do akumulacji
  śladów w czasie dzięki stałemu progowi (c_max) bez normalizacji min-max. W UL
  na pierwszy plan wychodzą osoby stojące, tory biegaczy są rozmyte i nie da się
  z nich wnioskować. W systemie stojący też tworzą czerwone wyspy, co jest
  poprawne (długo zwiększają wartość w jednym miejscu), a ślady biegaczy można
  stopniować po częstości wybierania trasy przez innych. Porównanie pokazuje,
  że stały współczynnik korzystnie wpłynął na mapy.
- **Punkt styku z podłożem lepszy od koła w środku ramki** (ocena częściowo
  subiektywna). Wygląda naturalniej; przy odpowiedniej przezroczystości mapa
  nakłada się na nawierzchnię (asfalt).

