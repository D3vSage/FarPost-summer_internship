## Состав фиксируемых событий

В системе хранятся логи следующих действий:

- первый заход на сайт;
- регистрация;
- логин;
- логаут;
- создание темы;
- заход в тему;
- удаление темы;
- написание сообщения.

Для каждого события фиксируются:

- субъект действия;
- тип действия;
- сущность и её идентификатор;
- описание;
- результат выполнения;
- дата и время.

## Архитектурный подход

В системе используются:

- предметные таблицы, отражающие состояние сущностей форума;
- журнал событий, отражающий историю действий.

Он позволяет одновременно решить две задачи:

1. хранить события в виде логов;
2. обеспечивать логическую согласованность данных, на основе которых эти логи формируются.

## Основные решения

### 1. Разделение `visitor` и `forum_user`

В модели выделены две разные сущности:

- `visitor` – любой посетитель сайта;
- `forum_user` – зарегистрированный пользователь.

Это важно, потому что по ТЗ система должна поддерживать два типа поведения:

- неавторизованное;
- авторизованное.

Первый заход на сайт совершается посетителем до регистрации.  
Анонимное сообщение также относится к посетителю, а не к зарегистрированному пользователю.  
Логин, логаут, создание темы и часть сообщений относятся уже к авторизованному пользователю.

Разделение этих сущностей позволяет корректно моделировать оба сценария и не смешивать анонимную и авторизованную активность в одной таблице.

### 2. Таблица `forum_session`

Залогиненный пользователь является не атрибутом пользователя, а состоянием во времени.  
Именно поэтому в проекте введена таблица `forum_session`.

Она фиксирует:

- пользователя;
- посетителя, с чьей стороны инициирована сессия;
- момент логина;
- момент завершения сессии.

За счёт `forum_session` обеспечивается следующее:

- успешное создание темы возможно только в рамках активной авторизованной сессии;
- авторизованное сообщение может быть связано с конкретной сессией;
- логин и логаут формируют завершённый жизненный цикл авторизации;
- журнал событий перестаёт быть набором случайных записей и становится отражением реального процесса работы пользователя.

### 3. Выделение таблиц `forum_topic` и `forum_message`

Логи сами по себе фиксируют факт события, но не заменяют предметные сущности.

Поэтому темы и сообщения выделены в отдельные таблицы:

- `forum_topic` – темы форума;
- `forum_message` – сообщения форума.

Это даёт сразу несколько преимуществ:

- `entity_id` в логах ссылается на реальные записи, а не на произвольные числа;
- сообщения создаются только в существующих темах;
- удаление темы относится к реально существующей теме;
- структура данных остаётся целостной и пригодной не только для логирования, но и для аналитики.

Таким образом, журнал событий отвечает за историю действий, а предметные таблицы – за состояние самих сущностей форума.

### 4. Отдельный справочник `log_action_type`

Типы действий вынесены в отдельную таблицу `log_action_type`.

Это даёт:

- единый словарь допустимых действий;
- защиту от дублирования и опечаток;
- компактное хранение ссылок в журнале событий;
- удобство расширения модели без изменения структуры журнала.

При генерации CSV используется человекочитаемый `action_code`, а при загрузке в БД он маппится на `action_type_id`.  
Такой подход одновременно удобен и для чтения файлов, и для хранения данных в реляционной модели.

---

## Структура проекта

```text
data_engineer_romanchenko_artem/
├─ .gitignore
├─ docker-compose.yml
├─ requirements.txt
├─ README.md
├─ dataset/
│  └─ .gitkeep
├─ result/
│  └─ .gitkeep
├─ db/
│  └─ init/
│     ├─ 01_schema.sql
│     └─ 02_seed.sql
└─ scripts/
   ├─ generate_data.py
   ├─ load_data.py
   └─ aggregate.py
```

---

## Назначение компонентов

### `db/init/01_schema.sql`

Содержит полную схему базы данных: таблицы, внешние ключи, ограничения и индексы.

### `db/init/02_seed.sql`

Заполняет справочник типов действий.

### `scripts/generate_data.py`

Генерирует исходные CSV-файлы за выбранный месяц.

### `scripts/load_data.py`

Загружает сгенерированные CSV-файлы в PostgreSQL.

### `scripts/aggregate.py`

Строит итоговый агрегированный CSV по переданному периоду.

### `docker-compose.yml`

Поднимает PostgreSQL в Docker-контейнере.

---

## Порядок запуска

### 1. Поднять PostgreSQL

```bash
docker compose up -d
```

### 2. Установить зависимости

```bash
pip install -r requirements.txt
```

### 3. Сгенерировать данные

```bash
python scripts/generate_data.py --year 2026 --month 1 --seed 42
```

### 4. Загрузить данные в БД

```bash
python scripts/load_data.py
```

### 5. Построить итоговый CSV

```bash
python scripts/aggregate.py --period "2026-01-01:2026-01-31" --output result/forum_daily_aggregation.csv
```

---

## Проверка результатов

### Подключение к БД

```bash
docker compose exec db psql -U forum_user -d forum_logs
```

### Проверка количества событий каждого типа по дням

```sql
SELECT
    DATE(fel.event_time) AS day,
    lat.code,
    COUNT(*) AS cnt
FROM forum_event_log fel
JOIN log_action_type lat ON lat.id = fel.action_type_id
GROUP BY DATE(fel.event_time), lat.code
ORDER BY day, lat.code;
```

### Проверка ошибок создания темы без логина

```sql
SELECT
    DATE(fel.event_time) AS day,
    COUNT(*) AS cnt
FROM forum_event_log fel
JOIN log_action_type lat ON lat.id = fel.action_type_id
WHERE lat.code = 'create_topic'
  AND fel.is_success = FALSE
  AND fel.error_message ILIKE '%not logged in%'
GROUP BY DATE(fel.event_time)
ORDER BY day;
```

### Проверка доли анонимных сообщений

```sql
SELECT
    DATE(fel.event_time) AS day,
    COUNT(*) FILTER (WHERE fel.user_id IS NULL) AS anonymous_messages,
    COUNT(*) FILTER (WHERE fel.user_id IS NOT NULL) AS auth_messages,
    COUNT(*) AS total_messages,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE fel.user_id IS NULL) / NULLIF(COUNT(*), 0),
        2
    ) AS anonymous_pct
FROM forum_event_log fel
JOIN log_action_type lat ON lat.id = fel.action_type_id
WHERE lat.code = 'create_message'
  AND fel.is_success = TRUE
GROUP BY DATE(fel.event_time)
ORDER BY day;
```

### Проверка того, что успешные темы создаются только в рамках сессии

```sql
SELECT COUNT(*)
FROM forum_event_log fel
JOIN log_action_type lat ON lat.id = fel.action_type_id
LEFT JOIN forum_session fs ON fs.id = fel.session_id
WHERE lat.code = 'create_topic'
  AND fel.is_success = TRUE
  AND fs.id IS NULL;
```
