# car-finder

Powiadomienia Telegram o **nowych** ogłoszeniach z zapisanych wyszukiwań Otomoto.
Aplikacja czyta specjalną skrzynkę e-mail (AgentMail), na którą Otomoto wysyła
powiadomienia o nowych autach, deduplikuje ogłoszenia po ID i wysyła na Telegrama
tylko to, czego wcześniej nie było — bez codziennych powtórek tych samych aut.

## Jak to działa

```
AgentMail (skrzynka) ──poll co 10 min──> parser ──> resolver ──> dedupe (SQLite) ──> Telegram
```

1. **Poll** — `GET /v0/inboxes/{id}/messages?from=otomoto&after=<kursor>` (Bearer auth)
2. **Parser** — z treści maila wyciąga nazwę zapisanego wyszukiwania + ogłoszenia (tytuł, cena, link)
3. **Resolver** — trackingowy link `clicks.updates.otomoto.pl` jest **inny w każdym mailu**,
   więc jest rozwiązywany (HTTP redirects) do kanonicznego URL ogłoszenia
   `otomoto.pl/...-ID.html` — ID ogłoszenia jest kluczem deduplikacji
4. **Dedupe** — SQLite; ogłoszenie widziane wcześniej jest pomijane. Gdy resolver nie da rady,
   kluczem zapasowym jest `sha256(tytuł|cena|wyszukiwanie)`
5. **Telegram** — `sendMessage` z tytułem, ceną i linkiem. Notyfikacja idzie **przed** zapisem,
   więc awaria Telegrama nie gubi auta — następny cykl ponowi próbę

Pierwsze uruchomienie na skrzynce z historią seeduje bazę **bez** wysyłania powiadomień
(backfill, żeby nie zaspamować starymi autami). Flaga `--notify-backfill` wymusza wysyłkę.

## Co potrzebujesz

1. **AgentMail** — konto na [console.agentmail.to](https://console.agentmail.to),
   skrzynka odbierająca powiadomienia Otomoto; API key + `inbox_id`
2. **Telegram** — bot utworzony przez [@BotFather](https://t.me/BotFather) (token)
3. **Serwer Linux** (VPS) z Dockerem — albo własna maszyna z Pythonem 3.12

## Instalacja lokalna

```bash
pip install -r requirements.txt
cp .env.example .env   # uzupełnij AGENTMAIL_API_KEY, AGENTMAIL_INBOX_ID, TELEGRAM_BOT_TOKEN
```

Znalezienie chat id — wyślij `/start` do swojego bota w Telegramie, potem:

```bash
python -m car_finder.main --setup-telegram   # zapisuje TELEGRAM_CHAT_ID do .env
```

Test offline na lokalnych mailach (bez API, powiadomienia w konsoli):

```bash
python -m car_finder.main --source <katalog-z-mailami> --dry-run --notify-backfill
```

Prawdziwy cykl (jednorazowy):

```bash
python -m car_finder.main
```

## Wdrożenie (Docker)

```bash
git clone https://github.com/rafalwizen/car-finder.git && cd car-finder
cp .env.example .env   # uzupełnij zmienne (w tym TELEGRAM_CHAT_ID)
docker compose up -d --build
```

Kontener działa w pętli (`--loop`, `restart: unless-stopped`), poll co `POLL_INTERVAL`
(domyślnie 600 s). Baza SQLite leży w `./data/` po stronie hosta.

Logi:

```bash
docker compose logs -f
```

Alternatywa bez Dockera — cron co 10 minut:

```
*/10 * * * * cd /path/to/car-finder && python -m car_finder.main >> /var/log/car-finder.log 2>&1
```

## Testy

```bash
python -m pytest tests/ -v
```

## Struktura

```
car_finder/
├── agentmail.py   # klient REST AgentMail (list/get messages)
├── parser.py      # parser treści maili Otomoto
├── resolver.py    # tracking link → kanoniczny URL + ID ogłoszenia
├── store.py       # SQLite: listings, processed_messages, kursor
├── pipeline.py    # pełny cykl + dedupe + notify-before-store
├── telegram.py    # sendMessage / setup chat id
├── config.py      # env + .env
└── main.py        # CLI
```

Zmienne środowiskowe — patrz `.env.example`.
