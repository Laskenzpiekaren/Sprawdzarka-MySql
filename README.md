# Sprawdzarka SQL

Nauczyciel wkleja **cały poprawny SQL** (od `CREATE TABLE` do końca). Uczniowie wrzucają foldery ze zrzutami — **kolejność screenów nieważna**. Program robi OCR (Tesseract) i porównuje **treść** ze wzorcem: inne entery i spacje są OK, brak średnika albo przecinka to błąd.

## Przepływ

```
Nauczyciel: jeden tekst wzorca (CREATE TABLE … kwerendy)
Uczeń:      podfolder ze zrzutami w dowolnej kolejności
                 │
                 ▼
          OCR Tesseract ze wszystkich PNG/JPG
                 │
                 ▼
          złożenie zdań SQL (kolejność nieważna)
                 │
                 ▼
          porównanie tokenów: spacje/entery ignorowane,
          ; , ( ) obowiązkowe
                 │
                 ▼
          tabela: OK / interpunkcja / brak / błąd
```

## Start

```bash
docker compose up -d mysql
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

sprawdzarka seed          # przykładowe zadanie + foldery uczniów
sprawdzarka ui            # http://127.0.0.1:8000
```

Zrzuty ekranu wymagają Tesseract:

```bash
sudo dnf install tesseract tesseract-langpack-eng
```

Przykład w `examples/odpowiedzi/klienci/` ma pliki `.sql` (żeby dało się odpalić bez OCR). W UI można wgrać prawdziwe PNG.

## UI

1. **Nowe zadanie** — wklej `CREATE TABLE`, dane i kolejne poprawne kwerendy.
2. Na stronie zadania wgraj folder z podfolderami uczniów (`webkitdirectory`) albo skopiuj je do `data/odpowiedzi/<id>/`.
3. Wynik: wiersz na ucznia, kolumna na kwerendę, SQL odczytany z OCR pod spodem.

## CLI

```bash
sprawdzarka zadanie utworz --id klienci --schema schema.sql --dane dane.sql --wzorzec wzorzec.sql
sprawdzarka sprawdz-folder --zadanie klienci --folder data/odpowiedzi/klienci
```

W pliku wzorca kolejne kwerendy rozdziel linią `---`.
