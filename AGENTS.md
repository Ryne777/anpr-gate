# AGENTS.md

Локальное приложение контроля въезда: распознавание номеров с USB-камеры, проверка **пропусков**, команда mock-**шлагбауму**, журнал **событий** с фото. Python + FastAPI, один процесс, Windows-прототип.

## Источники истины

- `.scratch/anpr-gate-entry/spec.md` — согласованное поведение и границы v1 (статус `implemented`). Меняешь поведение — сначала обнови спеку.
- `GLOSSARY.md` — канонические термины (**пропуск**, **событие**, **решение**, **кулдаун**, **ручное открытие**…). Не используй синонимы из `_Avoid_`; тексты интерфейса и сообщения — на русском, имена в коде — английские.
- `README.md` — установка, переменные `.env`, запуск, smoke-чеклист и ограничения v1.
- `docs/superpowers/plans/2026-12-16-anpr-gate-entry.md` — выполненный план (14 задач по TDD); исторический контекст реализации.

## Текущее состояние

v1 реализован и слит в `main` (`a344bf4`); ветка `feature/anpr-gate-entry` удалена. Автотесты: 83 проходят. Точка входа — `app/main.py` (`OpenCVCamera`, `FastAlprRecognizer`, `MockGateDriver`). Основные модули: `app/pipeline.py` (конвейер решений, агрегатор, MJPEG), `app/adapters/` (камера, распознаватель, mock-шлагбаум), `app/api/` (auth, permits, events, gate, status), `app/services/` (пропуска, события), `app/models.py` и `app/db.py` (SQLite), `app/web/` + `app/templates/` + `app/static/` (интерфейс), `tests/`.

## Команды

Всё — через `uv`; pip/venv напрямую не использовать.

- Установка: `uv sync` (создаёт `.venv` и `uv.lock`, ставит dev-группу)
- Все тесты: `uv run pytest -v`
- Линтер (перед коммитом): `uv run ruff check .`
- Один тест: `uv run pytest tests/test_permits_api.py::test_create_permit_normalizes_cyrillic -v`
- Запуск: `uv run uvicorn app.main:app --port 8000`
- Хеш пароля оператора: `uv run python -c "from app.auth import hash_password; print(hash_password('...'))"`
- Новая зависимость: `uv add <пакет>` (обновляет `pyproject.toml` и `uv.lock`)

## Тестирование

- Главный шов — HTTP API с подменёнными адаптерами из `tests/fakes.py` (`FakeCamera`/`FakeRecognizer`/`FakeGateDriver`); реальную камеру и модель в автотесты не подключай.
- Интеграционные тесты конвейера идут с реальными паузами и уменьшенными таймингами в `Config` (окно 0.5 с, кулдаун настраивается); не подменяй их на моки времени.
- Нормализация номера — чистые юнит-тесты без приложения.
- Перед коммитом запускай `uv run ruff check .` (правила E4/E7/E9/F) — замечаний быть не должно.

## Квирки

- v1 — только mock-шлагбаум: реальное реле, GPIO и Raspberry Pi вне scope, не добавляй их «заодно».
- Фиксированные строки состояний: решение `opened`/`denied`/`manual_open`, причина `not_found`/`expired`/`low_confidence`, направление по умолчанию `entry`.
- Все параметры — через env `ANPR_*` (значения по умолчанию в спеке и плане), не хардкодь.
- Интерпретатор — Python 3.12 из `.python-version`; `uv run` использует его автоматически. Системный Python 3.15 напрямую не вызывать.
- Окружение: Windows/pwsh 7 (`&&` работает). Агент запускает PowerShell с `-NoProfile`, консоль по умолчанию cp866, поэтому русский текст в stdout через PowerShell может искажаться (в т.ч. вывод `Get-Content`). Читай файлы инструментом `read`, создавай и правь — `write`/`edit`; для генерации текста из shell используй Python с UTF-8 или перенаправляй вывод в файл и читай его через `read`.
- `websearch` здесь отдавал HTTP 402 — для исследования используй `webfetch` напрямую (GitHub/доки).

## Agent skills

### Issue tracker

Задачи и спеки — локальные markdown-файлы в `.scratch/`. См. `docs/agents/issue-tracker.md`.

### Triage labels

Пять канонических ролей без переименований. См. `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` и `docs/adr/` в корне. См. `docs/agents/domain.md`.
