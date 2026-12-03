select miasto, count(*) as ile
from klienci
group by miasto
order by miasto;


select
    imie,
    miasto
from   klienci
order by imie
;
