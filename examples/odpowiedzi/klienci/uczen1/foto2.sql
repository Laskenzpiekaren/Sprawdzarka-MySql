create table klienci (
    id int primary key,
    imie varchar(100) not null,
    miasto varchar(100) not null
);


create table zamowienia (
    id int primary key,
    klient_id int not null,
    kwota decimal(10, 2) not null,
    foreign key (klient_id) references klienci(id)
);
