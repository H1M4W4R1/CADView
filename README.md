# CADView

Przeglądarka STEP, STP i STL dla Windows x64. Uruchom `dist\CADView.exe`, przeciągnij plik do okna lub użyj Ctrl+O. Można też przekazać ścieżkę jako pierwszy argument programu.

| Sterowanie | Działanie |
| --- | --- |
| PPM na części w drzewie lub w widoku 3D | Ukrycie, tryb ducha, izolacja lub pokazanie wszystkich części |
| PPM na pustym tle | Pokazanie wszystkich części z pełnym kryciem |
| Przeciąganie PPM | Zoom |
| LPM | Wybór jednej części w modelu lub drzewie |
| Ctrl + LPM | Dodanie części do zaznaczenia lub jej odznaczenie w obu widokach |
| Przeciąganie LPM | Obrót |
| Przeciąganie środkowym przyciskiem | Przesuwanie |
| Kółko | Zoom |
| F | Dopasowanie widocznych części |
| Esc | Usunięcie zaznaczenia |

PPM na zaznaczonej części otwiera menu dla całego zaznaczenia. PPM na części spoza wyboru zaznacza tylko ją. Izolacja pozostawia widoczne wszystkie wybrane części. Polecenie „Pokaż wszystkie części” przywraca cały model.

Kliknij symbol po prawej stronie części lub grupy albo naciśnij spację na wybranym wierszu, aby przełączyć widoczność. Kolejne stany to ● widoczna, ◐ duch (25% krycia) i ○ niewidoczna. Symbol ◒ oznacza grupę o różnych stanach. Kliknięcie go pokazuje wszystkie części grupy. Przycisk w prawym dolnym rogu pokazuje aktualny tryb podświetlenia zaznaczenia. Kliknięcie przełącza między bryłą a siatką. Kostka pozwala wybrać kierunek kamery przez kliknięcie ściany, krawędzi lub narożnika. Przycisk pod kostką pokazuje aktywną projekcję. Kłódka w prawym górnym rogu blokuje wyłącznie swobodny obrót myszą. Kostka, zoom, przesuwanie i zaznaczanie pozostają dostępne.

## Przekroje

Kliknij przełącznik w lewym dolnym rogu widoku 3D. LPM zmienia tryb w kolejności Brak → XY → XZ → YZ → Brak. PPM na przełączniku otwiera suwak położenia płaszczyzny i przycisk odwracania strony. Każdy przekrój pamięta ustawienia do wczytania kolejnego modelu.

Jasnoszare wypełnienie oznacza materiał w płaszczyźnie cięcia. Otwory pozostają puste. Przy otwartych lub uszkodzonych siatkach kontur może nie wyznaczać poprawnego obszaru materiału. Cięcie nie zmienia pliku źródłowego.
## Uruchomienie ze źródeł i budowanie

PowerShell, Python 3.12 x64, sterownik graficzny z obsługą OpenGL.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe -m unittest discover
.\.venv\Scripts\python.exe build.py
```

PyInstaller tworzy pojedynczy plik `dist\CADView.exe` z ikoną generowaną z cadview.svg. Przy uruchomieniu biblioteki są rozpakowywane do katalogu tymczasowego.






## Pomiary wydajności

Uruchom ` .\.venv\Scripts\python.exe benchmark.py ` z katalogu projektu. Skrypt tworzy w build/benchmark złożenie STEP z 80 wystąpieniami sfery i binarny STL z 180 000 trójkątów. Wczytywanie mierzy od otwarcia pliku do otrzymania siatek (mediana trzech prób po rozgrzewce). Czas przekroju obejmuje aktualizację płaszczyzny XY i obliczenie wypełnienia dla 40 położeń po pierwszym cięciu. Pomiar nie obejmuje rysowania klatki ani startu EXE.

