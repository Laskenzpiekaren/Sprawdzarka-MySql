CREATE TABLE klienci (
    id INT PRIMARY KEY,
    imie VARCHAR(100) NOT NULL,
    miasto VARCHAR(100) NOT NULL
);

CREATE TABLE zamowienia (
    id INT PRIMARY KEY,
    klient_id INT NOT NULL,
    kwota DECIMAL(10, 2) NOT NULL,
    FOREIGN KEY (klient_id) REFERENCES klienci(id)
);

INSERT INTO klienci (id, imie, miasto) VALUES
    (1, 'Anna', 'Warszawa'),
    (2, 'Bartek', 'Krakow'),
    (3, 'Celina', 'Warszawa');

INSERT INTO zamowienia (id, klient_id, kwota) VALUES
    (1, 1, 120.0),
    (2, 1, 80.0),
    (3, 2, 50.0),
    (4, 3, 300.0);

SELECT imie, miasto
FROM klienci
ORDER BY imie;

SELECT k.imie, SUM(z.kwota) AS suma
FROM klienci k
JOIN zamowienia z ON z.klient_id = k.id
WHERE k.miasto = 'Warszawa'
GROUP BY k.id, k.imie
ORDER BY suma DESC;

SELECT miasto, COUNT(*) AS ile
FROM klienci
GROUP BY miasto
ORDER BY miasto;

SELECT k.imie, z.kwota
FROM klienci k
JOIN zamowienia z ON z.klient_id = k.id
ORDER BY z.kwota DESC
LIMIT 1;
