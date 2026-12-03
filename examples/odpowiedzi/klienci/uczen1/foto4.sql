INSERT INTO klienci (id, imie, miasto) VALUES
    (1, 'Anna', 'Warszawa'),
    (2, 'Bartek', 'Krakow'),
    (3, 'Celina', 'Warszawa');

INSERT INTO zamowienia (id, klient_id, kwota) VALUES
    (1, 1, 120.0),
    (2, 1, 80.0),
    (3, 2, 50.0),
    (4, 3, 300.0);
