# Kaspi.kz Merchant & Pay FastAPI Client (v2.1)

Асинхронный FastAPI-сервис и Python SDK для интеграции с реальной экосистемой **Kaspi Магазина** и **Kaspi Pay**:
- **Kaspi Merchant API v2** (`https://kaspi.kz/shop/api/v2`, формат `application/vnd.api+json`, аутентификация `X-Auth-Token`)
- **Асинхронный XML-прайс (`kaspishopping.xsd`)** с защитой от оверселла (`safety_buffer`)
- **Локальный HTTPS API терминала Kaspi Smart POS (`:8080`)** с `actualize` и проверкой возврата на исходный платёжный рельс
- **Сверка клиринга Kaspi Pay** по реальным кодам КНП трёх юрлиц (`190`, `851`, `858`, `421`, `841`, `342`) и классификация всех 10 типов оплаты из `pay.kaspi.kz/sales` по 4 платёжным рельсам

---

## Архитектура интеграции

```mermaid
flowchart LR
    ERP["1С / МойСклад / CRM"] --> API["kaspi-merchant-fastapi"]
    API -->|"REST JSON:API + X-Auth-Token"| MC["kaspi.kz/shop/api/v2/orders"]
    API -->|"XML Feed (kaspishopping.xsd)"| FEED["Парсер каталога mc.shop.kaspi.kz"]
    API -->|"Local HTTPS :8080 (accessToken)"| POS["Kaspi Smart POS (LAN)"]
    PAY["pay.kaspi.kz/account (КНП 190/851/858/421)"] -->|"Сверка выписки"| API
```

---

## Что исправлено и добавлено в v2.0

1. **Исправлена спецификация Kaspi Merchant API v2 (`kaspi_merchant/api.py`):**
   - Заменён неверный `Authorization: Bearer` на реальный **`X-Auth-Token`** и `Content-Type: application/vnd.api+json`.
   - Пагинация `page[number]` переведена на 0-индексацию (`ge=0`), как требует Kaspi API.
   - Добавлены отсутствующие методы `get_orders`, `get_order_by_order_code`, `get_order_entries`, `get_order_entry`, `get_entry_product`, `get_entry_point_of_service`, `accept_order`, `assemble_order` (`numberOfSpace`), `complete_order` (`X-Security-Code` / `X-Send-Code`), `cancel_order`, `get_product`, `get_reviews`.
   - Подключён единый `httpx.AsyncClient` через FastAPI `lifespan` (без утечки соединений) и корректный `JSONResponse` обработчик ошибок.
2. **Генератор XML-прайса (`kaspi_merchant/xml_feed.py`, `POST /feed/xml`):**
   - Генерирует валидный `<kaspi_catalog>` по схеме `http://kaspi.kz/kaspishopping.xsd` (`storeId`, `stockCount`, `cityprices`).
   - Поддерживает `safety_buffer` для защиты от оверселла в промежутках между polling-заборами XML.
3. **Клиент Kaspi Smart POS (`kaspi_merchant/smart_pos.py`):**
   - Локальный HTTPS-клиент к терминалу на порту `:8080` (`register`, `create_payment`, `get_status`, `actualize` для защиты от двойного списания, `refund` с проверкой совпадения платёжного рельса).
4. **Клиринг и эквайринг Kaspi Pay (`kaspi_merchant/clearing.py`, `POST /clearing/reconcile`, `GET /clearing/reference`):**
   - Раскладка выписки `pay.kaspi.kz/account` по трём юрлицам: **АО "KASPI BANK"** (`190`, `421`, `841`), **ТОО "Kaspi Pay"** (`851`), **АО "Kaspi.kz"** (`858`).
   - Расчёт чистой выручки и эффективной комиссии + маппинг 10 типов оплаты из `pay.kaspi.kz/sales` в 4 рельса (`CLOSED_LOOP_ON_US`, `BIOMETRIC_ALAQAN`, `INTERBANK_QR_NBK`, `OPEN_LOOP_IPS_CARD`).
5. **Надёжность, возвраты и SLA-мониторинг v2.1 (`kaspi_merchant/sla.py`, `api.py`):**
   - Автоматический retry с экспоненциальным backoff и поддержкой `Retry-After` на `429 Too Many Requests` и `502/503/504`.
   - Безопасный инкрементальный polling `fetch_orders_since()` с 10-минутным перекрытием окна и дедупликацией по `order.id`.
   - Поддержка возвратов (`GET /orders/returns/pending`, `POST /orders/{order_id}/accept-return`) и контроль 3-дневного дедлайна проверки возврата из Kaspi Postomat.
   - `POST /analytics/sla-health` - оценка риска зоны "Плохо" / блокировки Магазина по официальным порогам (`отмены < 3%`, `просрочки < 10%`, `брак < 2%`, `рейтинг >= 4.0`).

---

## Быстрый старт

```bash
git clone https://github.com/Abylaiski/kaspi-merchant-fastapi.git
cd kaspi-merchant-fastapi
python -m venv venv
venv\Scripts\activate  # Linux/macOS: source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Укажите в `.env` токен из Кабинета продавца (`mc.shop.kaspi.kz` -> `Настройки` -> `Токен API`):

```env
AUTH_TOKEN=ваш_x_auth_token
```

Запуск сервера и автотестов:

```bash
uvicorn kaspi_merchant.main:app --reload
pytest -v
```

Документация Swagger UI: `http://127.0.0.1:8000/docs`

---

## Лицензия

Open-source проект для автоматизации работы мерчантов. Не является официальным продуктом Kaspi.kz.
