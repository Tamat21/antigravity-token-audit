# antigravity-token-audit

**Русский** | [English](./README.en.md)

[![Google Antigravity](https://img.shields.io/badge/Google%20Antigravity-On--Demand%20Skill-4285F4?style=flat-square)](https://github.com/Tamat21/antigravity-token-audit)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=flat-square)](./LICENSE)
[![CI](https://img.shields.io/badge/CI-Python%203.12-2EA043?style=flat-square)](./.github/workflows/ci.yml)
[![Python 3 Stdlib](https://img.shields.io/badge/Python-3%20Stdlib%20Only-3776AB?style=flat-square)](./skills/token-audit/scripts/audit_sessions.py)
[![Zero Overhead](https://img.shields.io/badge/Always--On%20Rules-0%20%7C%20Hooks%200-1A7F37?style=flat-square)](#что-проверяет-скрипт)

On-demand скилл и read-only Python CLI для аудита расхода токенов, сбросов Prompt Cache и статического веса первого хода в Google Antigravity.

Не добавляет always-on правил и хуков (`0` накладных расходов в обычных чатах). За ~2 секунды разбирает локальные `transcript.jsonl` / `transcript_full.jsonl` и конфиги `~/.gemini/`, показывая реальные утечки квоты и сравнение «до / после» установки любого плагина.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/audit-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="./assets/audit-light.svg">
  <img alt="Схема диагностики antigravity-token-audit для Google Antigravity" src="./assets/audit-dark.svg" width="100%">
</picture>

## Что проверяет скрипт

1. Баланс квоты: некэшированный вход (`1x`), чтения кэша (`0.1x`), выход (`5x`), медиана/p90 первого хода, число ручных `/compact` и автокомпакций `CHECKPOINT`.
2. Глубина контекста: сколько ходов и токенов ушло в `0–50K`, `50–100K`, `100–150K`, `150–250K`, `250–400K` и `400K+`.
3. Причины сбросов кэша: переключения моделей в Plan Mode, фоновые сообщения `[Message]`, протухание TTL (`>=1 мин` / `>=5 мин`), ошибки API и чтение картинок при `>=150K`.
4. Сигналы лишних трат: повторные чтения файлов (включая после компакции), дочитывание spill-файлов, холостые ходы только с `update_focus`/`update_steps`, перезапись существующих файлов `>80` строк через `write_file(Overwrite=true)`, ошибки и переливы Code Mode.
5. Диета первого хода: вес `GEMINI.md`, `rules/*.md`, frontmatter скиллов и список тяжёлых простаивающих MCP из `mcp_config.json`, которые можно перенести в `codemode-mcp.json`.
6. Сравнение `Before vs After`: флаг `--compare-date YYYY-MM-DD` делит сессии на «до» и «после» и считает изменение взвешенной стоимости хода.

## Установка и запуск

Требования: Google Antigravity и Python 3 (только стандартная библиотека).

**Windows (PowerShell):**

```powershell
$pluginsDir = Join-Path $HOME ".gemini\config\plugins"
New-Item -ItemType Directory -Force -Path $pluginsDir | Out-Null
git clone https://github.com/Tamat21/antigravity-token-audit.git (Join-Path $pluginsDir "token-audit")
Set-Location (Join-Path $pluginsDir "token-audit")
python -m unittest discover -s test -v
```

**macOS / Linux:**

```bash
mkdir -p ~/.gemini/config/plugins
git clone https://github.com/Tamat21/antigravity-token-audit.git ~/.gemini/config/plugins/token-audit
cd ~/.gemini/config/plugins/token-audit
python3 -m unittest discover -s test -v
```

Примеры прямого запуска CLI:

```bash
# Аудит последних 14 дней в Markdown
python skills/token-audit/scripts/audit_sessions.py --days 14

# Замер «до / после» даты установки плагина
python skills/token-audit/scripts/audit_sessions.py --days 30 --compare-date 2026-12-01

# Полный JSON-отчёт по всем сессиям
python skills/token-audit/scripts/audit_sessions.py --days 0 --json
```

## Серия скиллов экономии токенов для Google Antigravity

| Репозиторий | Задача | Подтверждённый эффект |
| :--- | :--- | :--- |
| [antigravity-codemode](https://github.com/Tamat21/antigravity-codemode) | QuickJS WASM REPL и ленивый MCP-шлюз | `−24.9%` ходов, `−12.6%` квоты, `~2.7–4.1 ч` за 10 дней |
| [antigravity-lean-coding](https://github.com/Tamat21/antigravity-lean-coding) | Минимальные полные правки и запрет перезаписи больших файлов целиком | `−18.6%` стоимости, `−20.5%` времени, `−32.7%` кода и тестов |
| [antigravity-read-guard-lite](https://github.com/Tamat21/antigravity-read-guard-lite) | Тихий `PreToolUse`-хук на `read_file` (вкл. широкие диапазоны и spill-файлы) | `−5–8%` квоты и `~1–1.5 ч` авто (`−10–15%` с `/compact`) |
| [antigravity-cache-shield](https://github.com/Tamat21/antigravity-cache-shield) | Защита Prompt Cache: Plan Mode `>=80K`, картинки `>=150K`, баннер TTL | `−5.4–7.6%` квоты авто (до `−10.1%` с TTL-подсказками) |
| [antigravity-ast-grep](https://github.com/Tamat21/antigravity-ast-grep) | Tree-sitter `outline`, AST-поиск и пакетные codemod без MCP | `−35–60` ходов, `~8–15M` кэша и `~16–30 мин` за 7 дней |
| [antigravity-lean-review](https://github.com/Tamat21/antigravity-lean-review) | On-demand ревью diff, аудит репо (поломки вне diff) и учёт `shortcut:` | `100%` багов вне diff (vs `78%`), `~5–15 мин/нед`, 0 правил в `AGENTS.md` |
| [antigravity-token-audit](https://github.com/Tamat21/antigravity-token-audit) | On-demand профайлер сессий, MCP-диета и замер «до / после» | Read-only аудит за 2 с, `0` правил в `AGENTS.md`, `0` хуков |

## Лицензия

MIT — см. [LICENSE](./LICENSE).
