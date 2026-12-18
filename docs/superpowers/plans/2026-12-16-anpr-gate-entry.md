# Приложение контроля въезда с распознаванием номеров — план реализации

> **Статус:** выполнен (14 задач + финальная правка `a344bf4`; 83 теста проходят). План сохранён как история реализации.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Рабочий прототип локального веб-приложения, которое распознаёт номер машины с USB-камеры, проверяет **пропуск** и подаёт команду mock-**шлагбауму**, ведя **журнал событий** с фото.

**Architecture:** Один процесс Python: FastAPI-приложение, фоновый поток конвейера (камера → распознаватель → агрегатор → **решение** → драйвер **шлагбаума** → **событие**), SQLite для **пропусков** и **событий**, JPEG-фото на диске. Адаптеры камеры, распознавателя и **шлагбаума** подключаются через протоколы и подменяются в тестах.

**Tech Stack:** Python 3.11+ (рабочая версия — 3.12 через `.python-version`), uv (окружение, зависимости, запуск), FastAPI, SQLAlchemy 2.x, SQLite, OpenCV, Jinja2, pytest + httpx.

**Spec:** `.scratch/anpr-gate-entry/spec.md`

## Global Constraints

- Python 3.11+; рабочая версия — 3.12 (`.python-version` в корне; uv скачает её сам при необходимости). Окружение и зависимости — только uv: `uv sync` создаёт `.venv` и ставит dev-группу, все команды запускаются через `uv run`; `uv.lock` коммитится, pip/venv напрямую не используются.
- Зависимости: `fastapi`, `uvicorn[standard]`, `sqlalchemy>=2.0`, `pydantic-settings`, `jinja2`, `python-multipart`, `opencv-python`, `itsdangerous`, `numpy`; dev-группа в `[dependency-groups]`: `dev = ["pytest>=8", "httpx>=0.27"]`; `fast-alpr` добавляется в Task 12 командой `uv add`.
- Работа идёт в ветке `feature/anpr-gate-entry` (создаётся в Task 1); реализация в `main` не коммитится.
- Значения по умолчанию из спеки: порог уверенности **0.7**, минимум **3** прочтения, окно агрегации **2 с**, **кулдаун** **60 с**, хранение **90 дней**. Все настраиваются через переменные `ANPR_*`.
- Один пароль **оператора** (pbkdf2-хеш в конфиге), сессионная cookie; ролей нет.
- Весь текст интерфейса — на русском.
- У **события** всегда есть направление (`entry` по умолчанию; `exit` зарезервировано). **Решение**: `opened`, `denied`, `manual_open`. Причина отказа: `not_found`, `expired`, `low_confidence`.
- Фото — JPEG в `data/photos/YYYY-MM-DD/`; в событии хранится относительный путь `YYYY-MM-DD/<имя>.jpg`.
- Драйвер **шлагбаума** в v1 — mock; реальное реле, GPIO и Raspberry Pi — вне scope.
- Все маршруты требуют авторизации, кроме `/api/health`, `/login`, `/api/login`, `/static/*`.

## Review Focus

1. **Камера отключена или кадр потерян** (`read()` → `None`, `status().ok = False`): приложение остаётся живым, статус показывает проблему, мусорных событий нет. Тест — Task 11.
2. **Драйвер шлагбаума бросает исключение** (реле недоступно): событие фиксирует ошибку, приложение продолжает работать, следующее открытие проходит. Тест — Task 8.
3. **Пропуск введён кириллицей, с пробелами или в нижнем регистре**: нормализуется при создании и матчится с латинским распознанным номером. Тест — Task 4.
4. **Граница срока действия**: `valid_until = сегодня` → пропуск действует; `valid_until = вчера` → отказ `expired`. Тесты — Task 4 и Task 8.
5. **Повтор номера после истечения кулдауна**: снова открывает; кулдаун не блокирует навсегда. Тест — Task 8.

---

### Task 1: Каркас проекта, конфиг, фабрика приложения

**Files:**
- Create: `pyproject.toml`, `.python-version`, `.gitignore`, `.env.example`; `uv.lock` создаётся `uv sync` и коммитится
- Create: `app/__init__.py`, `app/config.py`, `app/factory.py`
- Test: `tests/conftest.py`, `tests/test_health.py`

**Interfaces:**
- Consumes: ничего (первый таск).
- Produces: `Config` (поля ниже), `create_app(config: Config | None = None, *, source=None, recognizer=None, gate=None) -> FastAPI`, маршрут `GET /api/health` → `{"status": "ok"}` без авторизации.

- [ ] **Step 1: Инициализировать репозиторий и зависимости**

`git init -b main`; первым коммитом зафиксировать существующие документы: `git add .scratch GLOSSARY.md AGENTS.md docs && git commit -m "docs: спека, глоссарий, план"`; создать ветку реализации: `git switch -c feature/anpr-gate-entry`. `.gitignore` — `data/`, `.venv/`, `__pycache__/`, `.pytest_cache/`, `*.pyc`, `.env`, `.superpowers/`. `.python-version` — `3.12`. `pyproject.toml` — проект `anpr-gate`, `requires-python = ">=3.11"`, зависимости из Global Constraints, dev-группа в `[dependency-groups]`: `dev = ["pytest>=8", "httpx>=0.27"]`, `[tool.pytest.ini_options] testpaths = ["tests"]` и `pythonpath = ["."]` (проект non-package: без `[build-system]`, `uv sync` ставит только зависимости). `.env.example` — переменные `ANPR_SESSION_SECRET`, `ANPR_OPERATOR_PASSWORD_HASH`, `ANPR_DB_PATH`, `ANPR_PHOTOS_DIR`, `ANPR_CAMERA_INDEX`. Установить: `uv sync` (создаст `.venv` и `uv.lock`; `uv.lock` коммитится).

- [ ] **Step 2: Написать падающий тест здоровья**

```python
from fastapi.testclient import TestClient
from app.config import Config
from app.factory import create_app


def test_health(tmp_path):
    config = Config(db_path=tmp_path / "app.db", photos_dir=tmp_path / "photos")
    with TestClient(create_app(config)) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
```

- [ ] **Step 3: Убедиться, что тест падает**

Run: `uv run pytest tests/test_health.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.config'`.

- [ ] **Step 4: Реализовать `Config` и `create_app`**

`app/config.py`: `class Config(BaseSettings)` с полями и дефолтами: `camera_index: int = 0`, `camera_width: int = 1280`, `camera_height: int = 720`, `confidence_threshold: float = 0.7`, `aggregation_window_seconds: float = 2.0`, `aggregation_min_reads: int = 3`, `cooldown_seconds: float = 60.0`, `retention_days: int = 90`, `session_secret: str = "dev-secret-change-me"`, `operator_password_hash: str = ""`, `db_path: Path = Path("data/app.db")`, `photos_dir: Path = Path("data/photos")`, `gate_driver: str = "mock"`; `model_config = SettingsConfigDict(env_prefix="ANPR_", env_file=".env", extra="ignore")`.

`app/factory.py`: `create_app` создаёт FastAPI, сохраняет `config` и переданные адаптеры в `app.state` (пока не используются), регистрирует `GET /api/health`. Lifespan пока пустой.

- [ ] **Step 5: Убедиться, что тест проходит, закоммитить**

Run: `uv run pytest tests/test_health.py -v` → PASS.
Run: `git add -A && git commit -m "chore: каркас проекта, конфиг, health"`.

---

### Task 2: Нормализация номера

**Files:**
- Create: `app/normalization.py`
- Test: `tests/test_normalization.py`

**Interfaces:**
- Consumes: ничего.
- Produces: `normalize_plate(text: str) -> str` — верхний регистр, кириллические двойники → латиница, всё кроме `A-Z0-9` отбрасывается.

- [ ] **Step 1: Написать падающие тесты**

```python
import pytest
from app.normalization import normalize_plate

@pytest.mark.parametrize("raw, expected", [
    ("а123вс77", "A123BC77"),
    ("А 123 ВС 77", "A123BC77"),
    ("о123ор77", "O123OP77"),
    ("a123bc77", "A123BC77"),
    ("А123ВС77!", "A123BC77"),
    ("АБВ", "AB"),
    ("", ""),
])
def test_normalize_plate(raw, expected):
    assert normalize_plate(raw) == expected
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `uv run pytest tests/test_normalization.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.normalization'`.

- [ ] **Step 3: Реализовать `normalize_plate`**

Таблица замен: А→A, В→B, Е→E, К→K, М→M, Н→H, О→O, Р→P, С→C, Т→T, У→Y, Х→X. Остальные кириллические буквы отбрасываются (в российских номерах их нет).

- [ ] **Step 4: Убедиться, что тесты проходят, закоммитить**

Run: `uv run pytest tests/test_normalization.py -v` → PASS.
Run: `git add -A && git commit -m "feat: нормализация номера"`.

---

### Task 3: Аутентификация оператора

**Files:**
- Create: `app/auth.py`, `app/api/__init__.py`, `app/api/auth.py`
- Modify: `app/factory.py` (SessionMiddleware + роутер), `tests/conftest.py` (фикстуры `config`, `client_anon`, `client`)
- Test: `tests/test_auth.py`

**Interfaces:**
- Consumes: `Config.session_secret`, `Config.operator_password_hash`.
- Produces: `hash_password(password: str) -> str` (формат `pbkdf2_sha256$200000$<salt_hex>$<hash_hex>`), `verify_password(password: str, stored: str) -> bool`, зависимость `require_operator(request: Request) -> None` (401 без сессии); маршруты `POST /api/login {"password": str}`, `POST /api/logout`, `GET /api/me` → `{"operator": true}`.

- [ ] **Step 1: Написать падающие тесты**

```python
def test_login_and_logout(client_anon):
    client = client_anon
    assert client.get("/api/me").status_code == 401
    assert client.post("/api/login", json={"password": "wrong"}).status_code == 401
    assert client.post("/api/login", json={"password": "secret"}).status_code == 200
    assert client.get("/api/me").json() == {"operator": True}
    assert client.post("/api/logout").status_code == 200
    assert client.get("/api/me").status_code == 401
```

Фикстура `client_anon` в `conftest.py`: `Config` с `operator_password_hash=hash_password("secret")`, `create_app(config)`, `with TestClient(app)`; `client` — то же плюс логин перед `yield`.

- [ ] **Step 2: Убедиться, что тест падает**

Run: `uv run pytest tests/test_auth.py -v`
Expected: FAIL — 404 на `/api/me`.

- [ ] **Step 3: Реализовать auth**

`hash_password`/`verify_password` на `hashlib.pbkdf2_hmac("sha256", ...)` + `hmac.compare_digest`. В `create_app` добавить `SessionMiddleware(secret_key=config.session_secret, session_cookie="session", same_site="lax", https_only=False)`. `require_operator` — `HTTPException(401)`, если `request.session.get("operator")` ложно. Роутер `auth_router` подключается без зависимости; `/api/me` — с `Depends(require_operator)`.

- [ ] **Step 4: Убедиться, что тесты проходят, закоммитить**

Run: `uv run pytest tests/test_auth.py -v` → PASS.
Run: `git add -A && git commit -m "feat: вход оператора по паролю"`.

---

### Task 4: Пропуска — модель, сервис, CRUD API

**Files:**
- Create: `app/db.py`, `app/models.py`, `app/services/__init__.py`, `app/services/permits.py`, `app/api/permits.py`
- Modify: `app/factory.py` (движок, init_db, сервисы в `app.state`, роутер)
- Test: `tests/test_permits_api.py`

**Interfaces:**
- Consumes: `Config.db_path`, `normalize_plate`, `require_operator`.
- Produces: модели `Permit` (`id`, `plate_normalized` unique, `valid_from`, `valid_until`, `note`, `created_at`) и `Event` (поля в Task 6); `PermitService(sessionmaker)` с методами `create(plate, valid_from=None, valid_until=None, note=None)`, `list()`, `update(permit_id, changes: dict)`, `delete(permit_id)`, `get_by_plate(plate_normalized)`, `is_active(permit, on_date: date) -> bool`; исключения `DuplicatePermit`, `PermitNotFound`; API `GET/POST /api/permits`, `PATCH/DELETE /api/permits/{permit_id}`; поля ответа `PermitOut`: `id`, `plate_normalized`, `valid_from`, `valid_until`, `note`, `created_at`.

- [ ] **Step 1: Написать падающие тесты**

```python
from datetime import date, timedelta

def test_create_permit_normalizes_cyrillic(client):
    r = client.post("/api/permits", json={"plate": "а 123 вс 77"})
    assert r.status_code == 201
    assert r.json()["plate_normalized"] == "A123BC77"

def test_duplicate_permit_conflict(client):
    client.post("/api/permits", json={"plate": "А123ВС77"})
    r = client.post("/api/permits", json={"plate": "A123BC77"})
    assert r.status_code == 409

def test_update_and_delete_permit(client):
    pid = client.post("/api/permits", json={"plate": "A123BC77"}).json()["id"]
    r = client.patch(f"/api/permits/{pid}", json={"valid_until": "2030-12-31"})
    assert r.status_code == 200
    assert r.json()["valid_until"] == "2030-12-31"
    assert client.delete(f"/api/permits/{pid}").status_code == 204
    assert client.get("/api/permits").json() == []

def test_permit_validity_boundaries(client):
    service = client.app.state.permits
    today = date.today()
    active = service.create("A123BC77", valid_until=today)
    expired = service.create("B456CD77", valid_until=today - timedelta(days=1))
    assert service.is_active(active, today) is True
    assert service.is_active(expired, today) is False

def test_permits_require_auth(client_anon):
    assert client_anon.get("/api/permits").status_code == 401
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `uv run pytest tests/test_permits_api.py -v`
Expected: FAIL — 404 на `/api/permits`.

- [ ] **Step 3: Реализовать БД, сервис и API**

`app/db.py`: `create_engine(f"sqlite:///{config.db_path}")` с `connect_args={"check_same_thread": False}` и `PRAGMA journal_mode=WAL`; `init_db(engine)` — `Base.metadata.create_all`; `sessionmaker`. В lifespan: создать каталоги `db_path.parent` и `photos_dir`, движок, таблицы, `app.state.permits = PermitService(sessionmaker)`; на shutdown — `engine.dispose()`.

`PermitService`: каждый метод открывает сессию из `sessionmaker`; `create` нормализует номер, проверяет дубликат (409), валидирует `valid_until >= valid_from` (400). `update` применяет только переданные ключи из `{"plate", "valid_from", "valid_until", "note"}` (null допустим). `is_active`: `(valid_from is None or valid_from <= on_date) and (valid_until is None or on_date <= valid_until)` — обе границы включительно.

`app/api/permits.py`: Pydantic-модели `PermitCreate`, `PermitPatch` (`model_dump(exclude_unset=True)`), `PermitOut`; маппинг исключений в 404/409/400; все маршруты под `Depends(require_operator)`.

- [ ] **Step 4: Убедиться, что тесты проходят, закоммитить**

Run: `uv run pytest tests/test_permits_api.py -v` → PASS.
Run: `git add -A && git commit -m "feat: пропуска — хранение и CRUD API"`.

---

### Task 5: CSV-импорт пропусков

**Files:**
- Modify: `app/services/permits.py`, `app/api/permits.py`
- Test: `tests/test_permits_csv.py`

**Interfaces:**
- Consumes: `PermitService.create`, `normalize_plate`.
- Produces: `PermitService.import_csv(data: bytes) -> ImportReport`; `ImportReport(added: int, duplicates: int, errors: list[CsvRowError])`; `CsvRowError(line: int, message: str)`; маршрут `POST /api/permits/import` (multipart, поле `file`) → JSON `{"added": int, "duplicates": int, "errors": [{"line": int, "message": str}]}`.

- [ ] **Step 1: Написать падающие тесты**

```python
def upload(client, data: bytes, name="permits.csv"):
    return client.post("/api/permits/import", files={"file": (name, data, "text/csv")})

def test_import_utf8_with_header(client):
    data = "номер,с,по,примечание\nА123ВС77,,,\nB456CD77,2026-01-01,2026-12-31,гость\n".encode("utf-8")
    r = upload(client, data)
    assert r.status_code == 200
    assert r.json() == {"added": 2, "duplicates": 0, "errors": []}

def test_import_counts_duplicates(client):
    data = "A123BC77,,\nа123вс77,,\n".encode("utf-8")
    r = upload(client, data)
    assert r.json()["added"] == 1
    assert r.json()["duplicates"] == 1

def test_import_reports_bad_date_line(client):
    data = "A123BC77,01.13.2026,,\n".encode("utf-8")
    r = upload(client, data)
    assert r.json()["added"] == 0
    assert r.json()["errors"][0]["line"] == 1

def test_import_cp1251_and_bom(client):
    data = "номер,с,по,примечание\nА123ВС77,,,гость\n".encode("cp1251")
    assert upload(client, data).json()["added"] == 1
    bom = "\ufeffA999AA99,,,\n".encode("utf-8")
    assert upload(client, bom).json()["added"] == 1
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `uv run pytest tests/test_permits_csv.py -v`
Expected: FAIL — 404 на `/api/permits/import`.

- [ ] **Step 3: Реализовать импорт**

Декодирование: сначала `utf-8-sig`, при `UnicodeDecodeError` — `cp1251`. Заголовок определяется по первой ячейке: `strip().lower()` в `{"номер", "plate", "number"}` — пропускается. Колонки: 0 — номер, 1 — «с», 2 — «по», 3 — примечание. Даты: `date.fromisoformat` или `%d.%m.%Y`; пусто — `None`; ошибка — `CsvRowError` с физическим номером строки (1-based). Дубликаты считаются и по БД, и внутри файла. Пустой номер после нормализации — ошибка строки.

- [ ] **Step 4: Убедиться, что тесты проходят, закоммитить**

Run: `uv run pytest tests/test_permits_csv.py -v` → PASS.
Run: `git add -A && git commit -m "feat: CSV-импорт пропусков"`.

---

### Task 6: События и фото — сервис и API

**Files:**
- Create: `app/interfaces.py`, `app/services/events.py`, `app/photos.py`, `app/api/events.py`
- Modify: `app/models.py` (модель `Event`, если не создана в Task 4), `app/factory.py` (сервис + роутер)
- Test: `tests/test_events_api.py`, `tests/test_photos.py`

**Interfaces:**
- Consumes: `Config.photos_dir`, `normalize_plate`, `require_operator`.
- Produces: `app/interfaces.py` — `Frame(image: np.ndarray)`, `PlateRead(text: str, confidence: float, bbox: tuple[int, int, int, int] | None = None)`, `GateResult(ok: bool, detail: str = "")`, протоколы `FrameSource` (`read()/close()/status()`), `PlateRecognizer` (`read(frame)`), `GateDriver` (`open()/status()`); модель `Event` (`id`, `created_at`, `direction` default `"entry"`, `plate_raw`, `plate_normalized`, `confidence`, `decision`, `reason`, `permit_id`, `photo_path`, `gate_ok`, `gate_detail`); `EventService(sessionmaker).create(*, decision, direction="entry", plate_raw=None, plate_normalized=None, confidence=None, reason=None, permit_id=None, photo_path=None, gate_ok=None, gate_detail=None, created_at=None) -> Event`, `.list(limit=50, plate=None, date_from=None, date_to=None) -> list[Event]`; `save_photo(frame: Frame, photos_dir: Path, now: datetime | None = None) -> str`; API `GET /api/events` (фильтры `limit`, `plate`, `date_from`, `date_to`) и `GET /photos/{day}/{filename}` (JPEG, авторизация); `EventOut` с полями модели, даты в ISO.

- [ ] **Step 1: Написать падающие тесты**

```python
import numpy as np
from app.interfaces import Frame
from app.photos import save_photo

def test_save_photo_writes_jpeg(tmp_path):
    path = save_photo(Frame(np.zeros((48, 64, 3), np.uint8)), tmp_path)
    file = tmp_path / path
    assert file.exists()
    assert file.suffix == ".jpg"
    assert file.read_bytes()[:2] == b"\xff\xd8"

def test_events_list_filters_and_order(client):
    events = client.app.state.events
    first = events.create(decision="denied", reason="not_found",
                          plate_raw="А123ВС77", plate_normalized="A123BC77", confidence=0.9)
    second = events.create(decision="manual_open")
    data = client.get("/api/events").json()
    assert [e["id"] for e in data] == [second.id, first.id]
    assert data[1]["reason"] == "not_found"
    assert data[1]["direction"] == "entry"
    assert client.get("/api/events", params={"plate": "а 123 вс 77"}).json()[0]["id"] == first.id

def test_photo_route_serves_and_rejects(client):
    photos_dir = client.app.state.config.photos_dir
    path = save_photo(Frame(np.zeros((48, 64, 3), np.uint8)), photos_dir)
    r = client.get(f"/photos/{path}")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert client.get("/photos/2020-01-01/missing.jpg").status_code == 404
    assert client.get("/photos/2020-01-01/..%2F..%2Fapp.db").status_code == 404
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `uv run pytest tests/test_events_api.py tests/test_photos.py -v`
Expected: FAIL — нет модулей `app.photos`, `app.services.events`.

- [ ] **Step 3: Реализовать события и фото**

`save_photo`: `cv2.imencode(".jpg", frame.image, [cv2.IMWRITE_JPEG_QUALITY, 90])`, файл `<photos_dir>/YYYY-MM-DD/<uuid4>.jpg`, вернуть относительный путь через `/` (POSIX-разделитель). `EventService.list`: сортировка `created_at DESC, id DESC`; `plate` нормализуется и сравнивается с `plate_normalized` точно; `date_from`/`date_to` — по дате `created_at`, включительно. Фото-маршрут: `day` соответствует `^\d{4}-\d{2}-\d{2}$`, имя — `^[0-9a-f-]+\.jpg$`, иначе 404; файл отдаётся `FileResponse`.

- [ ] **Step 4: Убедиться, что тесты проходят, закоммитить**

Run: `uv run pytest tests/test_events_api.py tests/test_photos.py -v` → PASS.
Run: `git add -A && git commit -m "feat: события и фото"`.

---

### Task 7: Агрегатор прочтений

**Files:**
- Create: `app/pipeline.py` (пока только `Candidate` и `Aggregator`)
- Test: `tests/test_aggregator.py`

**Interfaces:**
- Consumes: `PlateRead` из `app/interfaces.py` (создан в Task 6), `normalize_plate`.
- Produces: `Candidate(plate_normalized: str, plate_raw: str, confidence: float)`; `Aggregator(window_seconds: float, min_reads: int)` с методом `add(reads: list[PlateRead], now: float) -> Candidate | None`.

- [ ] **Step 1: Написать падающие тесты**

```python
from app.interfaces import PlateRead
from app.pipeline import Aggregator, Candidate

def test_emits_candidate_with_best_read():
    agg = Aggregator(window_seconds=2.0, min_reads=3)
    reads = [PlateRead("А123ВС77", 0.8), PlateRead("A123BC77", 0.9), PlateRead("а123вс77", 0.7)]
    assert agg.add(reads, now=10.0) == Candidate("A123BC77", "A123BC77", 0.9)

def test_two_reads_not_enough():
    agg = Aggregator(window_seconds=2.0, min_reads=3)
    assert agg.add([PlateRead("A123BC77", 0.9)] * 2, now=10.0) is None

def test_reads_outside_window_do_not_combine():
    agg = Aggregator(window_seconds=2.0, min_reads=3)
    agg.add([PlateRead("A123BC77", 0.9)] * 2, now=0.0)
    assert agg.add([PlateRead("A123BC77", 0.9)], now=3.0) is None

def test_no_reeemit_within_window():
    agg = Aggregator(window_seconds=2.0, min_reads=3)
    assert agg.add([PlateRead("A123BC77", 0.9)] * 3, now=0.0) is not None
    assert agg.add([PlateRead("A123BC77", 0.9)] * 3, now=1.0) is None
    assert agg.add([PlateRead("A123BC77", 0.9)] * 3, now=3.0) is not None
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `uv run pytest tests/test_aggregator.py -v`
Expected: FAIL — нет модуля `app.pipeline`.

- [ ] **Step 3: Реализовать агрегатор**

Буфер `deque[(now, normalized, raw, confidence)]`; при `add` выбросить записи старше `window_seconds`, добавить новые. Сгруппировать по `normalized`; если группа ≥ `min_reads` и с момента прошлой выдачи этого номера прошло ≥ `window_seconds` — вернуть `Candidate` (raw и confidence — из прочтения с максимальной уверенностью), удалить записи этой группы из буфера и запомнить время выдачи.

- [ ] **Step 4: Убедиться, что тесты проходят, закоммитить**

Run: `uv run pytest tests/test_aggregator.py -v` → PASS.
Run: `git add -A && git commit -m "feat: агрегатор прочтений номера"`.

---

### Task 8: Конвейер решений и статус

**Files:**
- Modify: `app/pipeline.py` (класс `AccessPipeline`), `app/factory.py` (запуск/остановка конвейера, роутер статуса), `tests/conftest.py` (fakes, `make_app`, `client` с подменами)
- Create: `app/api/status.py`, `tests/fakes.py`, `tests/helpers.py`
- Test: `tests/test_pipeline_api.py`, `tests/test_status.py`

**Interfaces:**
- Consumes: `FrameSource`, `PlateRecognizer`, `GateDriver`, `PlateRead`, `Frame`, `GateResult` (протоколы в `app/interfaces.py`: `read()/close()/status()` у источника; `read(frame)` у распознавателя; `open()/status()` у драйвера); `Aggregator`, `PermitService`, `EventService`, `save_photo`.
- Produces: `AccessPipeline(source, recognizer, gate, permits, events, photos_dir, config)` с `start()`, `stop()`, `running`, `manual_open()`, свойствами `last_frame`/`last_reads`; `GET /api/status` → `{"camera": {...}, "gate": {...}, "pipeline": {"running": bool, "recognizer": str | null}}`; тестовые двойники в `tests/fakes.py`; `wait_for_events(client, count=1, timeout=5.0)` в `tests/helpers.py`.

- [ ] **Step 1: Написать двойники и падающие интеграционные тесты**

`tests/fakes.py`:

```python
import queue, time
import numpy as np
from app.interfaces import Frame, GateResult, PlateRead

class FakeCamera:
    def __init__(self):
        self._queue: queue.Queue[Frame] = queue.Queue()
        self.status_value = {"ok": True, "detail": ""}
    def push(self):
        self._queue.put(Frame(image=np.zeros((48, 64, 3), np.uint8)))
    def read(self):
        try:
            return self._queue.get_nowait()
        except queue.Empty:
            return None
    def close(self):
        pass
    def status(self):
        return self.status_value

class FakeRecognizer:
    def __init__(self):
        self.plate: str | None = None
        self.confidence: float = 0.0
    def read(self, frame):
        if self.plate is None:
            return []
        return [PlateRead(text=self.plate, confidence=self.confidence, bbox=(1, 1, 20, 20))]

class FakeGateDriver:
    def __init__(self):
        self.calls: list[float] = []
        self.result = GateResult(ok=True, detail="mock opened")
        self.raise_exc: Exception | None = None
    def open(self):
        self.calls.append(time.monotonic())
        if self.raise_exc is not None:
            raise self.raise_exc
        return self.result
    def status(self):
        return {"driver": "fake", "ok": True, "detail": ""}
```

`tests/helpers.py`: `wait_for_events` опрашивает `GET /api/events?limit=50` каждые 50 мс до `count` событий или таймаута, иначе `AssertionError`.

Тесты:

```python
def test_valid_permit_opens_gate(client, fakes):
    client.post("/api/permits", json={"plate": "А123ВС77"})
    fakes.recognizer.plate = "А123ВС77"
    fakes.recognizer.confidence = 0.9
    for _ in range(5):
        fakes.camera.push()
    event = wait_for_events(client)[0]
    assert event["decision"] == "opened"
    assert event["plate_raw"] == "А123ВС77"
    assert event["plate_normalized"] == "A123BC77"
    assert event["direction"] == "entry"
    assert event["gate_ok"] is True
    assert len(fakes.gate.calls) == 1

def test_unknown_plate_denied(client, fakes):
    fakes.recognizer.plate = "X999XX99"
    fakes.recognizer.confidence = 0.9
    for _ in range(5):
        fakes.camera.push()
    event = wait_for_events(client)[0]
    assert event["decision"] == "denied"
    assert event["reason"] == "not_found"
    assert fakes.gate.calls == []

def test_expired_permit_denied(client, fakes):
    pid = client.post("/api/permits", json={"plate": "A123BC77"}).json()["id"]
    client.patch(f"/api/permits/{pid}", json={"valid_until": "2020-01-01"})
    fakes.recognizer.plate = "A123BC77"
    fakes.recognizer.confidence = 0.9
    for _ in range(5):
        fakes.camera.push()
    event = wait_for_events(client)[0]
    assert event["decision"] == "denied"
    assert event["reason"] == "expired"

def test_low_confidence_denied(client, fakes):
    client.post("/api/permits", json={"plate": "A123BC77"})
    fakes.recognizer.plate = "A123BC77"
    fakes.recognizer.confidence = 0.3
    for _ in range(5):
        fakes.camera.push()
    event = wait_for_events(client)[0]
    assert event["reason"] == "low_confidence"
    assert fakes.gate.calls == []

def test_cooldown_suppresses_repeat(client, fakes):
    client.post("/api/permits", json={"plate": "A123BC77"})
    fakes.recognizer.plate = "A123BC77"
    fakes.recognizer.confidence = 0.9
    for _ in range(5):
        fakes.camera.push()
    wait_for_events(client)
    time.sleep(0.7)  # окно агрегации тестовой конфигурации — 0.5 с
    for _ in range(5):
        fakes.camera.push()
    time.sleep(0.3)
    assert len(client.get("/api/events").json()) == 1
    assert len(fakes.gate.calls) == 1

def test_reopens_after_cooldown(config, fakes, make_app):
    config.cooldown_seconds = 0.1
    with TestClient(make_app(config)) as client:
        client.post("/api/login", json={"password": "secret"})
        client.post("/api/permits", json={"plate": "A123BC77"})
        fakes.recognizer.plate = "A123BC77"
        fakes.recognizer.confidence = 0.9
        for _ in range(5):
            fakes.camera.push()
        wait_for_events(client)
        time.sleep(0.7)
        for _ in range(5):
            fakes.camera.push()
        events = wait_for_events(client, count=2)
        assert [e["decision"] for e in events] == ["opened", "opened"]
        assert len(fakes.gate.calls) == 2

def test_gate_exception_recorded_and_system_survives(config, fakes, make_app):
    config.cooldown_seconds = 0.1
    with TestClient(make_app(config)) as client:
        client.post("/api/login", json={"password": "secret"})
        client.post("/api/permits", json={"plate": "A123BC77"})
        fakes.recognizer.plate = "A123BC77"
        fakes.recognizer.confidence = 0.9
        fakes.gate.raise_exc = RuntimeError("relay offline")
        for _ in range(5):
            fakes.camera.push()
        event = wait_for_events(client)[0]
        assert event["decision"] == "opened"
        assert event["gate_ok"] is False
        assert "relay offline" in event["gate_detail"]
        assert client.get("/api/status").status_code == 200
        fakes.gate.raise_exc = None
        time.sleep(0.7)
        for _ in range(5):
            fakes.camera.push()
        events = wait_for_events(client, count=2)
        assert events[0]["gate_ok"] is True

def test_no_frames_no_events(client, fakes):
    time.sleep(0.2)
    assert client.get("/api/events").json() == []
```

`tests/test_status.py`:

```python
def test_status_reports_pipeline(client):
    data = client.get("/api/status").json()
    assert data["camera"]["ok"] is True
    assert data["pipeline"]["running"] is True
    assert data["gate"]["driver"] == "fake"
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `uv run pytest tests/test_pipeline_api.py tests/test_status.py -v`
Expected: FAIL — нет `AccessPipeline`, `/api/status` 404.

- [ ] **Step 3: Реализовать конвейер и статус**

`AccessPipeline`: поток, цикл `while not stop: frame = source.read(); if frame is None: sleep(0.05); continue; reads = recognizer.read(frame); last_frame/last_reads = ...; candidate = aggregator.add(reads, monotonic()); if candidate: _decide(...)`.

`_decide`: если с прошлого решения по этому нормализованному номеру прошло < `config.cooldown_seconds` — выйти; записать время решения; сохранить фото; если `candidate.confidence < config.confidence_threshold` → событие `denied/low_confidence`; иначе `permit = permits.get_by_plate(...)`; нет → `denied/not_found`; `not permits.is_active(permit, date.today())` → `denied/expired`; иначе `gate.open()` в try/except (исключение → `GateResult(False, str(exc))`) и событие `opened` с `gate_ok`/`gate_detail`.

Lifespan: если переданы все три адаптера — создать `AccessPipeline` (`app.state.pipeline`), `start()`; на shutdown — `stop()`. `GET /api/status` под авторизацией: `camera` — `source.status()` или `{"ok": False, "detail": "не настроена"}`; `gate` — `gate.status()` или `{"driver": "none", "ok": False, "detail": ""}`; `pipeline` — `{"running": ..., "recognizer": type(recognizer).__name__ if recognizer else None}`.

`tests/conftest.py`: добавить `fakes` (SimpleNamespace с тремя двойниками), `make_app` (собирает `create_app(config, source=..., recognizer=..., gate=...)`), `client` — `make_app(config)` + логин.

- [ ] **Step 4: Убедиться, что тесты проходят, закоммитить**

Run: `uv run pytest tests/test_pipeline_api.py tests/test_status.py -v` → PASS (учесть время тестов с паузами).
Run: `git add -A && git commit -m "feat: конвейер решений и статус"`.

---

### Task 9: Ручное открытие

**Files:**
- Modify: `app/pipeline.py` (`manual_open`), `app/factory.py` (роутер)
- Create: `app/api/gate.py`
- Test: `tests/test_manual_open.py`

**Interfaces:**
- Consumes: `AccessPipeline.last_frame`, `EventService.create`, `GateDriver.open`.
- Produces: `AccessPipeline.manual_open() -> Event`; `POST /api/gate/open` → `{"ok": bool, "detail": str, "event_id": int}`; 503, если конвейер не собран.

- [ ] **Step 1: Написать падающие тесты**

```python
def test_manual_open_records_event(client, fakes):
    r = client.post("/api/gate/open")
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert len(fakes.gate.calls) == 1
    events = client.get("/api/events").json()
    assert events[0]["decision"] == "manual_open"
    assert events[0]["plate_normalized"] is None
    assert events[0]["gate_ok"] is True

def test_manual_open_without_pipeline(config):
    with TestClient(create_app(config)) as client:
        client.post("/api/login", json={"password": "secret"})
        assert client.post("/api/gate/open").status_code == 503

def test_manual_open_driver_error(client, fakes):
    fakes.gate.raise_exc = RuntimeError("relay offline")
    r = client.post("/api/gate/open")
    assert r.status_code == 200
    assert r.json()["ok"] is False
    assert "relay offline" in r.json()["detail"]

def test_manual_open_requires_auth(client_anon):
    assert client_anon.post("/api/gate/open").status_code == 401
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `uv run pytest tests/test_manual_open.py -v`
Expected: FAIL — 404 на `/api/gate/open`.

- [ ] **Step 3: Реализовать ручное открытие**

`manual_open`: вызвать `gate.open()` в try/except; фото — `last_frame`, если есть (иначе `photo_path=None`); событие `manual_open` с `gate_ok`/`gate_detail`; вернуть событие. Маршрут под авторизацией: 503 без `app.state.pipeline`, иначе вызвать и вернуть `{"ok": event.gate_ok, "detail": event.gate_detail or "", "event_id": event.id}`.

- [ ] **Step 4: Убедиться, что тесты проходят, закоммитить**

Run: `uv run pytest tests/test_manual_open.py -v` → PASS.
Run: `git add -A && git commit -m "feat: ручное открытие шлагбаума"`.

---

### Task 10: Веб-интерфейс и MJPEG-поток

**Files:**
- Create: `app/web/routes.py`, `app/templates/base.html`, `login.html`, `dashboard.html`, `permits.html`, `app/static/style.css`, `app/static/app.js`
- Modify: `app/factory.py` (Jinja2Templates, статика, веб-роутер), `app/pipeline.py` (`build_mjpeg_stream`)
- Test: `tests/test_web.py`

**Interfaces:**
- Consumes: `AccessPipeline.last_frame/last_reads`, `require_operator`.
- Produces: страницы `GET /login` (публичная), `GET /` и `GET /permits` (редирект на `/login` без сессии); `GET /stream` (MJPEG, 401 без сессии, 503 без конвейера); `build_mjpeg_stream(pipeline, max_frames: int | None = None) -> Iterator[bytes]` — чанки `--frame\r\nContent-Type: image/jpeg\r\n\r\n<jpeg>\r\n`.

- [ ] **Step 1: Написать падающие тесты**

```python
def test_pages_require_login(client_anon):
    r = client_anon.get("/", follow_redirects=False)
    assert r.status_code in (302, 307)
    assert r.headers["location"] == "/login"
    assert client_anon.get("/login").status_code == 200

def test_pages_render_after_login(client):
    assert "Пульт" in client.get("/").text
    assert "Пропуска" in client.get("/permits").text

def test_stream_requires_auth(client_anon):
    assert client_anon.get("/stream").status_code == 401

def test_mjpeg_generator_yields_jpeg(client, fakes):
    fakes.camera.push()
    pipeline = client.app.state.pipeline
    deadline = time.monotonic() + 2
    while pipeline.last_frame is None and time.monotonic() < deadline:
        time.sleep(0.02)
    chunk = next(build_mjpeg_stream(pipeline, max_frames=1))
    assert b"\xff\xd8" in chunk

def test_mjpeg_placeholder_without_frames(config, fakes, make_app):
    with TestClient(make_app(config)) as client:
        chunk = next(build_mjpeg_stream(client.app.state.pipeline, max_frames=1))
        assert b"\xff\xd8" in chunk
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `uv run pytest tests/test_web.py -v`
Expected: FAIL — `/` отдаёт 404.

- [ ] **Step 3: Реализовать страницы, поток и шаблоны**

`build_mjpeg_stream`: кадр — `last_frame` с нарисованными `cv2.rectangle` и `putText` по `last_reads` (текст — нормализованный номер, латиница: `putText` не умеет кириллицу); если кадра нет — серый 640×360 с надписью `NO SIGNAL`; JPEG quality 80; пауза 0.1 с; `max_frames` ограничивает генератор.

Страницы на Jinja2: `base.html` — навигация «Пульт», «Пропуска», «Выйти»; `login.html` — форма пароля, JS `POST /api/login`, при 200 — `location.href = "/"`, при 401 — «Неверный пароль»; `dashboard.html` — `<img id="stream" src="/stream">`, кнопка `#manual-open` «Открыть вручную» (`POST /api/gate/open`), таблица событий (`GET /api/events?limit=50` каждые 2 с: время, номер, решение, причина, фото); `permits.html` — форма добавления (номер, с, по, примечание), загрузка CSV (`POST /api/permits/import`), таблица с «Изменить» (prompt-поля → `PATCH`) и «Удалить» (`DELETE`). Маппинг решений/причин на русский в `app.js`.

- [ ] **Step 4: Убедиться, что тесты проходят, закоммитить**

Run: `uv run pytest tests/test_web.py -v` → PASS.
Run: `git add -A && git commit -m "feat: веб-интерфейс и MJPEG-превью"`.

---

### Task 11: Адаптер OpenCV-камеры

**Files:**
- Create: `app/adapters/__init__.py`, `app/adapters/camera_opencv.py`
- Test: `tests/test_camera_adapter.py`

**Interfaces:**
- Consumes: `FrameSource`, `Frame`.
- Produces: `OpenCVCamera(index: int, width: int, height: int)` с `read() -> Frame | None`, `status() -> {"ok": bool, "detail": str}`, `close()`.

- [ ] **Step 1: Написать падающие тесты**

```python
import cv2, numpy as np
from app.adapters.camera_opencv import OpenCVCamera

class FakeCapture:
    def __init__(self, opened=True, frame=None):
        self.opened = opened
        self.frame = frame
        self.released = False
    def isOpened(self):
        return self.opened
    def set(self, prop, value):
        return True
    def read(self):
        return (self.frame is not None, self.frame)
    def release(self):
        self.released = True

def test_status_when_not_opened(monkeypatch):
    monkeypatch.setattr(cv2, "VideoCapture", lambda index: FakeCapture(opened=False))
    camera = OpenCVCamera(0, 1280, 720)
    assert camera.status()["ok"] is False
    assert camera.read() is None

def test_read_returns_frame(monkeypatch):
    frame = np.zeros((48, 64, 3), np.uint8)
    monkeypatch.setattr(cv2, "VideoCapture", lambda index: FakeCapture(frame=frame))
    camera = OpenCVCamera(0, 1280, 720)
    assert camera.status()["ok"] is True
    assert camera.read().image.shape == (48, 64, 3)
    camera.close()

def test_status_route_reflects_camera_problem(client, fakes):
    fakes.camera.status_value = {"ok": False, "detail": "камера не открылась"}
    data = client.get("/api/status").json()
    assert data["camera"]["ok"] is False
    assert data["camera"]["detail"] == "камера не открылась"
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `uv run pytest tests/test_camera_adapter.py -v`
Expected: FAIL — нет `app.adapters.camera_opencv`.

- [ ] **Step 3: Реализовать адаптер**

`cv2.VideoCapture(index)`; установить `CAP_PROP_FRAME_WIDTH`/`HEIGHT`; `read`: `ok, image = cap.read()` → `Frame(image)` или `None`; `status`: `{"ok": cap.isOpened(), "detail": ""}`; `close`: `cap.release()`.

- [ ] **Step 4: Убедиться, что тесты проходят, закоммитить**

Run: `uv run pytest tests/test_camera_adapter.py -v` → PASS.
Run: `git add -A && git commit -m "feat: адаптер USB-камеры"`.

---

### Task 12: Адаптер распознавания fast-alpr и замер

**Files:**
- Create: `app/adapters/recognizer_fast_alpr.py`, `scripts/bench_recognizer.py`
- Modify: `pyproject.toml`, `uv.lock` (зависимость `fast-alpr` через `uv add`)
- Test: `tests/test_recognizer_adapter.py`

**Interfaces:**
- Consumes: `PlateRecognizer`, `PlateRead`, `Frame`.
- Produces: `FastAlprRecognizer(alpr=None)` с `read(frame) -> list[PlateRead]`; скрипт `scripts/bench_recognizer.py` (ручной замер).

- [ ] **Step 1: Написать падающий тест маппинга**

```python
import numpy as np
from types import SimpleNamespace
from app.adapters.recognizer_fast_alpr import FastAlprRecognizer
from app.interfaces import Frame, PlateRead

class FakeEngine:
    def __init__(self, results):
        self.results = results
    def predict(self, image):
        return self.results

def test_maps_engine_results():
    result = SimpleNamespace(
        detector=SimpleNamespace(bounding_box=(1, 2, 30, 40)),
        ocr=SimpleNamespace(text="А123ВС77", confidence=0.93),
    )
    recognizer = FastAlprRecognizer(alpr=FakeEngine([result]))
    reads = recognizer.read(Frame(np.zeros((10, 10, 3), np.uint8)))
    assert reads == [PlateRead(text="А123ВС77", confidence=0.93, bbox=(1, 2, 30, 40))]

def test_empty_results():
    recognizer = FastAlprRecognizer(alpr=FakeEngine([]))
    assert recognizer.read(Frame(np.zeros((10, 10, 3), np.uint8))) == []
```

- [ ] **Step 2: Убедиться, что тест падает**

Run: `uv run pytest tests/test_recognizer_adapter.py -v`
Expected: FAIL — нет модуля адаптера.

- [ ] **Step 3: Реализовать адаптер и скрипт замера**

`FastAlprRecognizer(alpr=None)`: при `alpr is None` лениво импортирует `fast_alpr.ALPR` с явными моделями `yolo-v9-t-384-license-plate-end2end` и `cct-xs-v2-global` (сверить имена моделей с README установленной версии пакета). `read`: `self._alpr.predict(frame.image)`, каждый результат → `PlateRead(text=result.ocr.text, confidence=result.ocr.confidence, bbox=<нормализованный bounding_box>)`; `bounding_box` бывает tuple или объектом с `x1/y1/x2/y2` — поддержать оба, приводить к `tuple[int, int, int, int]`.

`scripts/bench_recognizer.py`: открыть `OpenCVCamera`, прогнать 100 кадров, напечатать среднюю задержку, FPS и распознанные номера. Добавить `fast-alpr`: `uv add fast-alpr` (обновит `pyproject.toml` и `uv.lock`, синхронизирует `.venv`). Замер: `uv run python -m scripts.bench_recognizer`.

- [ ] **Step 4: Убедиться, что тесты проходят, закоммитить**

Run: `uv run pytest tests/test_recognizer_adapter.py -v` → PASS.
Run: `git add -A && git commit -m "feat: адаптер fast-alpr и скрипт замера"`.

---

### Task 13: Очистка старых событий и фото

**Files:**
- Modify: `app/services/events.py` (`cleanup`), `app/factory.py` (очистка при старте + ежедневная задача)
- Test: `tests/test_retention.py`

**Interfaces:**
- Consumes: `EventService`, `Config.retention_days`, `Config.photos_dir`.
- Produces: `EventService.cleanup(now: datetime, retention_days: int) -> int` — удаляет события старше срока и их фото, возвращает число удалённых событий.

- [ ] **Step 1: Написать падающие тесты**

```python
from datetime import datetime, timedelta

def test_cleanup_removes_old_events_and_photos(client):
    events = client.app.state.events
    photos_dir = client.app.state.config.photos_dir
    old_photo = photos_dir / "2020-01-01" / "old.jpg"
    old_photo.parent.mkdir(parents=True, exist_ok=True)
    old_photo.write_bytes(b"jpg")
    events.create(decision="denied", reason="not_found",
                  photo_path="2020-01-01/old.jpg",
                  created_at=datetime.now() - timedelta(days=91))
    fresh = events.create(decision="denied", reason="not_found",
                          created_at=datetime.now() - timedelta(days=89))
    removed = events.cleanup(datetime.now(), retention_days=90)
    assert removed == 1
    assert old_photo.exists() is False
    ids = [e["id"] for e in client.get("/api/events").json()]
    assert ids == [fresh.id]

def test_cleanup_tolerates_missing_photo(client):
    events = client.app.state.events
    events.create(decision="denied", reason="not_found", photo_path="2020-01-01/gone.jpg",
                  created_at=datetime.now() - timedelta(days=91))
    assert events.cleanup(datetime.now(), retention_days=90) == 1
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `uv run pytest tests/test_retention.py -v`
Expected: FAIL — нет `EventService.cleanup`.

- [ ] **Step 3: Реализовать очистку**

`cleanup`: выбрать события с `created_at < now - timedelta(days=retention_days)`; для каждого удалить файл `photos_dir / photo_path` (если есть; отсутствие — ок); удалить строки; вернуть количество. В lifespan: вызвать очистку при старте и запустить `asyncio.create_task`, который раз в 24 часа вызывает `asyncio.to_thread(events.cleanup, datetime.now(), config.retention_days)`; отменять задачу на shutdown.

- [ ] **Step 4: Убедиться, что тесты проходят, закоммитить**

Run: `uv run pytest tests/test_retention.py -v` → PASS.
Run: `git add -A && git commit -m "feat: очистка старых событий и фото"`.

---

### Task 14: Боевая сборка, README и smoke

**Files:**
- Create: `app/main.py`, `app/adapters/gate_mock.py`, `README.md`
- Test: проверка запуска (ручная, команды ниже)

**Interfaces:**
- Consumes: всё предыдущее.
- Produces: `app/main.py` с `app = create_app(Config(), source=OpenCVCamera(...), recognizer=FastAlprRecognizer(), gate=MockGateDriver())`; `MockGateDriver.open() -> GateResult(True, "команда отправлена (mock)")`, `status() -> {"driver": "mock", "ok": True, "detail": ""}`; README.

- [ ] **Step 1: Реализовать mock-драйвер и точку входа**

`MockGateDriver` хранит список команд; `open()` возвращает успех с detail «команда отправлена (mock)». `app/main.py` собирает приложение из реальных адаптеров (`OpenCVCamera` по `config.camera_index`, `FastAlprRecognizer`, `MockGateDriver`).

- [ ] **Step 2: Написать README**

Разделы: установка (поставить uv по инструкции с docs.astral.sh/uv, выполнить `uv sync`), генерация хеша пароля (`uv run python -c "from app.auth import hash_password; print(hash_password('...'))"`), переменные `.env` (`ANPR_*`), запуск (`uv run uvicorn app.main:app --host 0.0.0.0 --port 8000`), smoke-чеклист (вход, превью, добавление пропуска, показ номера камере → событие «открыто» + mock-команда, ручное открытие), выбор движка распознавания (результат замера fast-alpr; если качество на RU-номерах неудовлетворительное — адаптер Nomeroff Net), ограничения (mock-шлагбаум, только въезд, одна камера).

- [ ] **Step 3: Прогнать весь набор тестов**

Run: `uv run pytest -v`
Expected: все тесты PASS.

- [ ] **Step 4: Проверить запуск приложения**

Run: `uv run uvicorn app.main:app --port 8000` (в отдельном терминале), затем `curl.exe http://127.0.0.1:8000/api/health`.
Expected: `{"status":"ok"}`; в логах нет исключений; остановить сервер.

- [ ] **Step 5: Закоммитить**

Run: `git add -A && git commit -m "feat: боевая сборка, README и smoke-проверка"`.

---

## Проверка покрытия спеки

- Автопуск по **пропуску**, отказы `not_found`/`expired`/`low_confidence`, **кулдаун** — Task 4, 7, 8.
- **Ручное открытие** с фиксацией в **событии** — Task 9.
- **Белый список**: CRUD, CSV, сроки — Task 4, 5.
- **Журнал**: SQLite, фото, фильтры, хранение 90 дней — Task 6, 13.
- Превью с рамкой, лента событий, страницы — Task 10.
- Вход по паролю — Task 3.
- Заменяемые камера/распознаватель/**шлагбаум**, направление события, переносимость — Task 7, 8, 11, 12, 14.
- Конфиг (`ANPR_*`) — Task 1 и далее.
- Тестовые швы из спеки (HTTP API + fakes, юнит-тесты нормализации) — Task 2, 8.
