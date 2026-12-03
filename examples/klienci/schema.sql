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
