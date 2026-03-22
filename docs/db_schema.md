# Схема БД AIS-трекера (Supabase / Postgres)

## Цель

Хранить информацию о судах и их AIS-позициях так, чтобы:

* быстро получать **текущие координаты** судов (для API и карты)
* хранить **историю перемещений** для аналитики / воспроизведения
* ограничивать доступ так, чтобы **компания видела только свои суда**

Схема **независима от провайдера** (AISStream / VesselFinder / MarineTraffic).
Все различия между API нормализуются на уровне микросервиса перед записью в БД.

---

## Общая схема связей

**Судно — основная сущность. Позиции — дочерние записи.
Компании связываются с судами через таблицу-связку.**

```
companies (company_id)
   |
   |  связь многие-ко-многим через company_vessels
   v
company_vessels (company_id, ship_id)  --->  vessels (ship_id, mmsi, imo, ...)
                                                  |
                                                  | 1 ко многим
                                                  v
                                     vessel_positions (история)
                                                  |
                                                  | 1 к 1 (текущее состояние)
                                                  v
                                   vessel_positions_latest (последняя позиция)
```

---

## Таблицы

### 1) `public.vessels`

**Назначение:** одна строка = одно физическое судно (внутренняя идентичность).

Основные поля:

* `ship_id (uuid PK)` — **внутренний стабильный идентификатор** (не меняется)
* `mmsi (bigint unique)` — внешний идентификатор (может измениться со временем)
* `imo (bigint, nullable)` — более стабильный идентификатор корпуса (есть не у всех)
* `name, callsign, ship_type` — метаданные судна

Связи:

* `vessel_positions.ship_id` → `vessels.ship_id`
* `vessel_positions_latest.ship_id` → `vessels.ship_id`
* `company_vessels.ship_id` → `vessels.ship_id`

---

### 2) `public.vessel_positions` — **История**

**Назначение:** история позиций судна (time-series, append-only).

Основные поля:

* `id (bigserial PK)` — уникальный идентификатор записи
* `ship_id (uuid FK)` — к какому судну относится позиция
* `ts (timestamptz)` — **время события** (когда позиция была актуальна)
* `received_at (timestamptz)` — когда сервис получил/обработал данные
* `lat / lon (double precision)` — координаты
* `sog / cog / heading / nav_status / rot` — динамика AIS
* `receiver_type (text)` — тип приёмника (`TER`, `SAT`), если известно

Примечание:

* Таблица может быстро расти → позже можно добавить даунсемплинг или ретеншн.

---

### 3) `public.vessel_positions_latest` — **Последняя позиция**

**Назначение:** хранит **текущую позицию** судна (1 строка на судно).

Поля:

* `ship_id (uuid PK + FK)` — связь один-к-одному с `vessels`
* `ts` — время последней позиции
* `received_at` — время обработки
* `lat / lon`, `sog / cog / heading / nav_status / rot`, `receiver_type`

**Инвариант:**
В таблице **не более одной строки на судно**.
Обновляется через UPSERT.

---

### 4) `public.companies`

**Назначение:** компания-клиент CRM.

Поля:

* `company_id (uuid PK)`
* `name`
* `created_at`

---

### 5) `public.company_vessels`

**Назначение:** таблица доступа / принадлежности — какие суда видит компания.

Поля:

* составной PK `(company_id, ship_id)`
* FK → `companies(company_id)`
* FK → `vessels(ship_id)`

Отвечает на вопрос:

> «Какие суда доступны компании X?»

---

## Поток данных (запись)

### При получении AIS-позиции

1. **Определить судно**

   * найти по `mmsi` (и/или `imo`)
   * если не найдено → создать запись в `vessels`
2. **Записать историю**

   * вставить строку в `vessel_positions`
3. **Обновить последнюю позицию**

   * UPSERT в `vessel_positions_latest`
   * обновлять **только если `ts` новее**, чем сохранённый

Это защищает от «отката» позиции из-за запоздалых сообщений.

---

## Чтение данных (типовые запросы)

### A) Текущая позиция судна

```sql
select *
from public.vessel_positions_latest
where ship_id = $1;
```

---

### B) Все текущие позиции компании (флот)

```sql
select l.*
from public.vessel_positions_latest l
join public.company_vessels cv on cv.ship_id = l.ship_id
where cv.company_id = $1;
```

---

### C) Позиции для карты (bbox)

```sql
select l.ship_id, l.lat, l.lon, l.ts, l.sog, l.cog, l.heading
from public.vessel_positions_latest l
join public.company_vessels cv on cv.ship_id = l.ship_id
where cv.company_id = $1
  and l.lat between $min_lat and $max_lat
  and l.lon between $min_lon and $max_lon;
```

---

### D) История судна

```sql
select *
from public.vessel_positions
where ship_id = $1
order by ts desc
limit 1000;
```

---

## Время и таймзоны

Провайдеры присылают разные форматы времени.
Микросервис обязан:

* распарсить время
* привести его к **UTC**
* сохранить в `timestamptz`

Мы храним:

* `ts` — время события
* `received_at` — время получения данных

---

## Индексы (позже)

### Рекомендуемые

```sql
-- История по судну
create index vessel_positions_ship_ts_idx
  on public.vessel_positions (ship_id, ts desc);

-- Карта (bbox)
create index vessel_positions_latest_lat_lon_idx
  on public.vessel_positions_latest (lat, lon);

-- Последние обновления
create index vessel_positions_latest_ts_idx
  on public.vessel_positions_latest (ts desc);

-- Связи компаний и судов
create index company_vessels_ship_idx
  on public.company_vessels (ship_id);

create index company_vessels_company_idx
  on public.company_vessels (company_id);
```

Важно: в текущей схеме **нет поля `active`**, поэтому индекс
`(company_id, active)` использовать нельзя без добавления колонки.

---

## Возможные улучшения в будущем

* Добавить `provider` (aisstream / vesselfinder / marinetraffic)
* Подключить PostGIS для гео-запросов
* Ретеншн/даунсемплинг истории
* История владения/доступа (start/end) при необходимости

---
