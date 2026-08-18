ONLINE TAKMICENJE

Ovo je kompletna Flask aplikacija spremna za hosting.

NAJLAKŠE POSTAVLJANJE:
1. Napravi nalog na servisu za hosting koji podržava Python/Git (npr. Render).
2. Napravi PostgreSQL bazu.
3. Postavi ovaj projekat kao Web Service.
4. Build/Install command: pip install -r requirements.txt
5. Start command: gunicorn app:app
6. Dodaj environment variables:
   SECRET_KEY = nasumična duga tajna vrednost
   ADMIN_PASSWORD = tvoja administratorska lozinka
   DATABASE_URL = connection string PostgreSQL baze
   TIME_LIMIT_MINUTES = 20
7. Otvori dobijeni HTTPS link.
8. /admin je administratorska stranica.
9. Napravi tačno 20 pitanja, pa klikni Pokreni takmičenje.

VAŽNO:
- SQLite radi za lokalni test, ali za online rad koristi PostgreSQL.
- Ne koristi podrazumevanu ADMIN_PASSWORD u produkciji.
- Takmičari koriste početnu stranicu.
- Rang-lista je javno dostupna na /rang-lista.
