SELECT k.imie, SUM(z.kwota) AS suma
FROM klienci k
JOIN zamowienia z ON z.klient_id = k.id
WHERE k.miasto = 'Warszawa'
GROUP BY k.id, k.imie
ORDER BY suma DESC;

SELECT k.imie z.kwota
FROM klienci k
JOIN zamowienia z ON z.klient_id = k.id
ORDER BY z.kwota DESC
LIMIT 1;
