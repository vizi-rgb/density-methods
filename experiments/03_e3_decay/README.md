# E3: zanik

Parametr: T½ (`half_life_time`). Nagrania: walking_people + 3 PW (całe).
Cache E1 (imgsz 1280, conf 0,25, L 30), wartości E2 (N 15, próg bezruchu
10 px). Wizualizacja bazowa (σ 25, c_max 3, α 0,5).

Kryterium: zachowanie mapy w czasie. Ocenia autor na sekwencjach klatek.

Decyzje autora (2026-12-01):

| | Wartości |
|---|---|
| T½ | brak / 5 / 10 / 20 s |
| klatki | co 5 s + ostatnia |
| mapy | kamera `directional/all`, `static`, `moving` |

```bash
cd experiments
uv run --project ../lib python 03_e3_decay/run.py
```

## Metoda

- Na każdą klatkę przed dodaniem nowych punktów: mapa ×=
  0,5^(1 / (T½ · fps)), potem wartości < 0,01 zerowane (`lib`,
  `apply_decay`).
- Współczynnik na klatkę: walking_people (25 fps) 0,9945 / 0,9972 / 0,9986,
  PW (20 fps) 0,9931 / 0,9965 / 0,9983 dla T½ 5 / 10 / 20 s.

## Wyniki runu (`results/03_e3_decay/<stamp>_half_life/`)

- `<nagranie>/sequence/<mapa>.png`: **główny widok**, wiersze T½,
  kolumny czas (co 5 s + ostatnia klatka).
- `<nagranie>/compare/<mapa>_<idx>.png`: 4 warianty T½ obok siebie (2×2),
  jedna klatka.
- `plots/mass_<nagranie>.png`: masa każdej mapy w czasie per T½.
- `e3_summary.csv`: 1 wiersz = (nagranie, T½). Masa ostatniej klatki, max
  masy, średnia masa w 2. połowie nagrania, max piksela, % niezerowych.
- `<nagranie>/<config>/per_frame.csv`: masa / max / % niezerowych każdej
  mapy w każdej klatce.

## Run: 2026-12-01 (`results/03_e3_decay/20261201-224809_half_life`)

16 konfiguracji (4 T½ × 4 nagrania), 12,6 min.

Masa mapy na ostatniej klatce względem braku zaniku:

| Nagranie (długość) | mapa | T½ 5 s | T½ 10 s | T½ 20 s |
|---|---|---|---|---|
| walking_people (13,6 s) | all | 44% | 64% | 79% |
| | static | 44% | 64% | 79% |
| SK Fizyka (30,2 s) | all | 30% | 50% | 69% |
| | static | 27% | 45% | 65% |
| GM Fontanna (30,7 s) | all | 36% | 54% | 71% |
| | static | 23% | 41% | 62% |
| SK Golski (30,9 s) | all | 33% | 52% | 70% |
| | static | 25% | 43% | 62% |

Max piksela mapy `all` na ostatniej klatce (c_max = 3):

| Nagranie | brak | 5 s | 10 s | 20 s |
|---|---|---|---|---|
| walking_people | 30 | 19,7 | 24,0 | 26,8 |
| SK Fizyka | 225 | 68,3 | 111,4 | 153,9 |
| GM Fontanna | 57 | 12,1 | 25,0 | 36,3 |
| SK Golski | 49 | 32,2 | 39,5 | 43,9 |

Udział pikseli ≥ 0,3 (10% c_max) mapy `all` na ostatniej klatce:

| Nagranie | brak | 5 s | 10 s | 20 s |
|---|---|---|---|---|
| walking_people | 1,43% | 1,04% | 1,43% | 1,43% |
| SK Fizyka | 0,84% | 0,38% | 0,66% | 0,84% |
| GM Fontanna | 2,22% | 1,30% | 1,75% | 2,22% |
| SK Golski | 0,91% | 0,46% | 0,73% | 0,91% |

### Obserwacje (do oceny autora)

- Bez zaniku masa rośnie przez całe nagranie. Przy T½ 5 s masa
  stabilizuje się w spokojnych okresach (GM Fontanna 12–21 s), mapa
  pokazuje bieżący ruch.
- Masa `static` spada z zanikiem szybciej niż `all` na PW (GM Fontanna
  23% vs 36% przy T½ 5 s). Stojący odkładają ślad w jednym miejscu
  wcześnie i zostają, nowe ślady to głównie ruch.
- Max piksela (zwykle stojąca osoba: max `static` = max `all`) jest
  wielokrotnie powyżej c_max = 3 dla każdego T½. Obszary nasycone wyglądają
  tak samo z zanikiem i bez. Zanik widać głównie na słabych śladach
  (pojedyncze przejścia). Wybór c_max w E4 zmieni odbiór zaniku.
- Przy T½ 20 s udział pikseli ≥ 0,3 = jak bez zaniku: w nagraniach ~30 s
  żaden pojedynczy ślad nie spada poniżej 0,3. Na walking_people (13,6 s)
  tak samo przy T½ 10 s.
- % niezerowych pikseli jest identyczny dla każdego T½ (NOTES §4).

### Wnioski (autor, 2026-12-03)

Nie ma jednej najlepszej wartości T½. Wybór zależy od zagęszczenia sceny
i od tego, jakiej analizy oczekujemy. Ocena na nagraniach PW:

- **T½ 5 s**: mapa przejrzysta, ale nie da się z niej wskazać najczęściej
  wybieranej trasy. Dobrze pokazuje chwilowe natężenie ruchu. Kolor
  czerwony pojawia się rzadko, a jeśli się pojawi, może oznaczać nagły
  wzrost liczby osób w danym obszarze i potencjalną potrzebę reakcji
  (sytuacja niebezpieczna). Zastosowanie: monitoring na bieżąco.
- **T½ 10 s**: dobrze wizualizuje najczęstsze trasy. Na nagraniu biegu
  (GM Fontanna) wyraźnie widać najczęściej wybierane ścieżki.
- **T½ 20 s**: za długi dla tras: za dużo ścieżek jest czerwonych, nie da
  się wskazać głównej. Razem z mapą bez zaniku nadaje się do całościowej
  oceny cech ruchu tłumu w długiej perspektywie.

| Cel analizy | T½ |
|---|---|
| chwilowe natężenie, wykrywanie nagłych zagęszczeń | 5 s |
| najczęściej wybierane trasy | 10 s |
| całościowe cechy ruchu w długim okresie | brak lub 20 s |

Ograniczenie: ocena dotyczy nagrań ~30 s i c_max = 3. Przy innym c_max (E4)
granice między wariantami mogą się przesunąć (nasycenie, zob. obserwacje).
