select
    k.imie,
    sum(z.kwota) as suma
from   klienci   k
join zamowienia z
    on z.klient_id = k.id
where
    k.miasto = 'Warszawa'
group by k.id, k.imie
order by suma desc
;
