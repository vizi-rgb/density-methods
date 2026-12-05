# E4: wizualizacja

Parametry: σ (`sigma`), c_max (`fixed_max`). Nagrania: walking_people + 3 PW
(całe). Cache E1 (imgsz 1280, conf 0,25, L 30), wartości E2 (N 15, próg
bezruchu 10 px). α 0,5, colormap JET (stałe).

Kryterium: czytelność mapy. Ocenia autor.

Decyzje autora (2026-12-03):

| | Wartości |
|---|---|
| σ | 5 / 15 / 25 / 40 px |
| c_max | 3 / 5 / 10 / 20 / 50 (pełna siatka z σ) |
| T½ | brak (reguła: ostatnia klatka) + 10 s (cel „trasy” z E3) |
| mapa | kamera `directional/all`, ostatnia klatka |

```bash
cd experiments
uv run --project ../lib python 04_e4_visualization/run.py
```

## Metoda

- Surowa mapa liczona raz na (nagranie, T½), zapis `maps_last.npz`. Każdy
  wariant (σ, c_max) to tylko ponowne rysowanie `HeatmapVisualizer` z `lib`.
- `HeatmapVisualizer`: rozmycie Gaussa (σ), podział przez c_max × szczyt
  rozmytej linii 1 px, ×255, przycięcie do [0; 255], colormap. c_max =
  liczba nakładających się śladów 1 px dających pełny kolor, niezależnie
  od σ.
- Skutek kalibracji linią: ślad stojącej osoby (punkt) po rozmyciu jest
  dużo słabszy niż w surowej mapie (punkt rozmywa się w 2 wymiarach, linia
  w 1). Max surowej mapy (do 225 na SK Fizyka) nie przekłada się wprost na
  saturację.
- Metryki pomocnicze (na indeksie koloru 0–255, cała klatka):
  `lit_pct` (> 0), `ge50pct_pct` (≥ 128, górna połowa skali),
  `saturated_pct` (= 255), `saturated_of_lit_pct` (saturacja wśród
  zabarwionych), `norm_p99_of_lit`.

## Wyniki runu (`results/04_e4_visualization/<stamp>_sigma_cmax/`)

- `<nagranie>/compare/{hl_none,hl10s}.png`: **główny widok**, wiersze σ,
  kolumny c_max, w podpisie % saturacji wśród zabarwionych pikseli.
- `<nagranie>/<T½>/frames/sigma<s>_cmax<c>.png`: pojedyncze warianty.
- `e4_summary.csv`: 1 wiersz = (nagranie, T½, σ, c_max), metryki wyżej.

## Run: 2026-12-03 (`results/04_e4_visualization/20261203-200127_sigma_cmax`)

160 wariantów (4 nagrania × 2 T½ × 4 σ × 5 c_max), 6 min.

% saturacji wśród zabarwionych pikseli, bez zaniku (wiersze σ, kolumny c_max):

| Nagranie | σ | 3 | 5 | 10 | 20 | 50 |
|---|---|---|---|---|---|---|
| walking_people | 5 | 0,4 | 0,1 | 0,0 | 0 | 0 |
| | 25 | 2,5 | 0,2 | 0,0 | 0 | 0 |
| | 40 | 5,1 | 1,1 | 0,0 | 0 | 0 |
| SK Fizyka | 5 | 0,9 | 0,5 | 0,1 | 0,0 | 0 |
| | 25 | 5,3 | 2,1 | 0,1 | 0 | 0 |
| | 40 | 9,8 | 3,9 | 0,2 | 0 | 0 |
| GM Fontanna | 5 | 2,5 | 1,8 | 0,9 | 0,2 | 0 |
| | 15 | 11,9 | 4,4 | 2,2 | 0,7 | 0 |
| | 25 | 25,6 | 10,0 | 3,3 | 1,2 | 0 |
| | 40 | 43,5 | 21,4 | 5,2 | 2,0 | 0 |
| SK Golski | 5 | 1,2 | 0,7 | 0,1 | 0 | 0 |
| | 25 | 4,7 | 2,1 | 0,6 | 0 | 0 |
| | 40 | 8,8 | 3,6 | 0,8 | 0 | 0 |

Z T½ 10 s saturacja ok. 2–4× mniejsza (GM Fontanna σ 25, c_max 3: 6,4%).
Pełne tabele (też `ge50pct_pct`, `lit_pct`): `e4_summary.csv`.

### Obserwacje (do oceny autora)

- c_max 50: żaden piksel w górnej połowie skali na żadnym nagraniu, mapa
  prawie jednolicie niebieska. c_max 20: górna połowa ≤ 2,5% klatki.
- Saturacja rośnie z σ przy stałym c_max: szersze rozmycie scala sąsiednie
  ścieżki, a kalibracja linią obniża próg koloru proporcjonalnie do 1/σ.
- σ 5: na 4K pojedyncze cienkie ślady, mapa „siatki linii”, trudno
  odczytać obszary. σ 40 + c_max 3 (GM Fontanna): 43% zabarwionych
  pikseli w saturacji, trasa zlewa się w jedną czerwoną plamę.
- GM Fontanna (bieg, gęsto) wymaga wyższego c_max niż pozostałe
  nagrania przy tej samej σ: c_max zależy od zagęszczenia sceny i długości
  okna (jak T½ w E3).
- σ w px zależy od rozdzielczości (PW 4K vs walking_people 1080p): ta sama
  σ na 1080p rozmywa względnie 2× mocniej (walking_people σ 25: 86%
  klatki zabarwione vs 37–43% na PW).

### Wnioski (autor, 2026-12-03)

- σ 5 nie przedstawia mapy ciepła, tylko tory ruchu. Celem mapy jest inna
  informacja wizualna (obszary natężenia), więc σ 5 odpada.
- σ i c_max są powiązane: im wyższa σ, tym wyższe powinno być c_max.
- σ i c_max, podobnie jak T½ (E3), zależą od sceny i celu analizy.
  Obserwacje wyżej (saturacja rośnie z σ, c_max zależy od zagęszczenia,
  σ w px zależy od rozdzielczości, c_max 50 za wysokie) są poprawne.
- Dobrze wyglądające pary dla nagrań PW bez zaniku:

| Nagrania | σ / c_max |
|---|---|
| PW (SK Fizyka, SK Golski, GM Fontanna) | 25 / 5, 25 / 10, 40 / 10 |
| GM Fontanna (bieg, gęsto) | dodatkowo 40 / 20; 25 / 10 |

Wspólna para dla wszystkich PW: **σ 25, c_max 10**.
