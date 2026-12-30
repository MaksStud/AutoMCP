[English](README.md) | **Українська**

# AutoMCP

Перетворює файл OpenAPI на [MCP](https://modelcontextprotocol.io)-сервер. Кожна операція API стає тулом (tool), який може
викликати AI-агент, наприклад Claude Code. Писати тули вручну не треба.

Крім того, LLM може підготувати сервер для агентів. Вона працює один раз, під час генерації, і ніколи під час роботи
сервера:

- **кращі описи**, написані після спроб на справжньому API;
- **складені тули**, які роблять кілька викликів API за один;
- **промпти**, готові запити, які людина запускає як команди.

**Зміст:** [Швидкий старт](#швидкий-старт) · [Як це працює](#як-це-працює) · [Підключення клієнта](#підключення-клієнта) ·
[Налаштування сервера](#налаштування-сервера) · [Налаштування LLM](#налаштування-llm) · [Сценарії](#сценарії) ·
[Довідка з команд](#довідка-з-команд) · [Формат файлу тулів](#формат-файлу-тулів) ·
[Розв'язання проблем](#розвязання-проблем) · [Розробка](#розробка)

## Швидкий старт

Потрібні Python 3.10+ і файл OpenAPI 3 твого API у форматі JSON (не YAML). LLM тут не потрібна.

Усі приклади в цьому README використовують вигаданий API магазину `https://api.example.com`. Підстав замість них свою
адресу, файл і назви тулів.

**1. Встанови.** На PyPI пакета AutoMCP ще немає, тому встановлюй із GitHub у нову папку:

```bash
mkdir shop-mcp && cd shop-mcp
python3 -m venv .venv && source .venv/bin/activate
pip install "git+https://github.com/MaksStud/AutoMCP.git"
```

**2. Поклади в папку `openapi.json`.** API магазину вміє повернути замовлення й клієнта та створити замовлення:

```json
{
  "openapi": "3.0.3",
  "info": {"title": "Shop", "version": "1.0"},
  "paths": {
    "/orders/{orderId}": {
      "get": {
        "operationId": "getOrder",
        "summary": "Get an order",
        "parameters": [{"name": "orderId", "in": "path", "required": true, "schema": {"type": "integer"}}],
        "responses": {"200": {"description": "OK", "content": {"application/json": {"schema": {
          "type": "object",
          "properties": {"id": {"type": "integer"}, "customerId": {"type": "integer"}, "status": {"type": "string"}}
        }}}}}
      }
    },
    "/customers/{customerId}": {
      "get": {
        "operationId": "getCustomer",
        "summary": "Get a customer",
        "parameters": [{"name": "customerId", "in": "path", "required": true, "schema": {"type": "integer"}}],
        "responses": {"200": {"description": "OK", "content": {"application/json": {"schema": {
          "type": "object",
          "properties": {"id": {"type": "integer"}, "name": {"type": "string"}}
        }}}}}
      }
    },
    "/orders": {
      "post": {
        "operationId": "createOrder",
        "summary": "Create an order",
        "requestBody": {"required": true, "content": {"application/json": {"schema": {
          "type": "object",
          "properties": {"customerId": {"type": "integer"}, "product": {"type": "string"}},
          "required": ["customerId", "product"]
        }}}},
        "responses": {"201": {"description": "Created"}}
      }
    }
  }
}
```

Кожна операція стає одним тулом. `operationId` дає назву, `summary` дає опис, а параметри стають аргументами; тіло запиту
передається аргументом `body`.

**3. Створи `main.py`** з налаштуваннями сервера:

```bash
automcp init --openapi-file openapi.json --base-url https://api.example.com
```

**4. Збери `tools.json`,** файл, з якого сервер бере тули:

```bash
automcp generate tools
```

```
Generated 3 tools.
```

**5. Подивися на тули:**

```bash
automcp tools
```

| Tool | Operation | Access | Description |
|---|---|---|---|
| getOrder | GET /orders/{orderId} | read | Get an order |
| getCustomer | GET /customers/{customerId} | read | Get a customer |
| createOrder | POST /orders | write | Create an order |

**6. Спробуй один.** Команда надсилає справжній запит `GET https://api.example.com/orders/5` і друкує відповідь API:

```bash
automcp call getOrder '{"orderId": 5}'
```

```json
{"id": 5, "customerId": 12, "status": "shipped"}
```

**7. Запусти сервер:**

```bash
automcp serve --http
```

Він слухає на `http://127.0.0.1:8080`. Залиш його працювати й [підключи клієнта](#підключення-клієнта). Потім запитай
агента «Який статус замовлення 5?», і він сам викличе `getOrder`.

## Як це працює

```
openapi.json ──generate──▶ tools.json ──serve──▶ MCP-сервер ◀──▶ агент
                               ▲                     │
                  LLM (за бажанням, лише             ▼
                  під час generate)               твій API
```

| Файл | Що це | Зберігати в git |
|---|---|---|
| `openapi.json` | Опис твого API | так |
| `main.py` | Налаштування сервера; його створює `automcp init` | так |
| `tools.json` | Усе, що бачить агент: тули, складені тули, промпти. Генерується, але його можна правити | так |
| `.env` | Модель LLM і ключі | **ні** |

`automcp` запускає `main.py` з поточної папки, тому викликай його звідти. Командам не потрібен запущений сервер: кожна
робить свою роботу й завершується, а працювати далі лишається тільки `serve`. Сервер читає `tools.json` на старті, тому
**перезапускай його після кожної зміни файлу**.

## Підключення клієнта

### HTTP: сервер запускаєш ти, клієнти підключаються до нього

Запусти його командою `automcp serve --http`, а потім для Claude Code:

```bash
claude mcp add --transport http shop http://127.0.0.1:8080
```

або в `.mcp.json` свого проєкту:

```json
{
  "mcpServers": {
    "shop": { "type": "http", "url": "http://127.0.0.1:8080" }
  }
}
```

> **Увага:** сервер не вимагає від клієнтів входу. Кожен, хто має до нього доступ, може викликати твій API з `headers`,
> які ти задав. Залиш стандартний хост `127.0.0.1`, дай [кожному користуватися своїм
> токеном](#спільний-сервер-де-в-кожного-свій-токен) або постав перед сервером власну автентифікацію.

### stdio: клієнт запускає сервер сам

Використовуй абсолютні шляхи, бо клієнт може запустити сервер з іншої папки:

```json
{
  "mcpServers": {
    "shop": {
      "command": "/path/to/shop-mcp/.venv/bin/python",
      "args": ["/path/to/shop-mcp/main.py", "serve", "--stdio"]
    }
  }
}
```

З тієї ж причини шляхи до файлів у `main.py` не мають залежати від поточної папки, як показано в
[наступному розділі](#налаштування-сервера).

## Налаштування сервера

Усі налаштування лежать у `main.py`:

```python
from pathlib import Path

from auto_mcp import AutoMCP

FOLDER = Path(__file__).resolve().parent

if __name__ == "__main__":
    AutoMCP(
        name="Shop",
        is_server=True,
        openapi_file=str(FOLDER / "openapi.json"),
        tools_file=str(FOLDER / "tools.json"),
        base_url="https://api.example.com",
    ).run()
```

| Параметр | За замовчуванням | Опис |
|---|---|---|
| `is_server` | обов'язковий | Стандартний транспорт: `True` для HTTP, `False` для stdio |
| `openapi_file` | обов'язковий | Шлях до файлу OpenAPI у JSON |
| `base_url` | `http://localhost:8000` | Адреса API, який викликають тули; `servers` з файлу OpenAPI не використовується |
| `tools_file` | `None` | Шлях до `tools.json`; потрібен командам `generate` |
| `headers` | `None` | Заголовки для кожного запиту до API, наприклад для авторизації |
| `forward_headers` | `None` | Заголовки, які має надіслати кожен HTTP-клієнт і які йдуть далі до API; див. [нижче](#спільний-сервер-де-в-кожного-свій-токен) |
| `host`, `port` | `127.0.0.1`, `8080` | Адреса HTTP-сервера |
| `name` | `auto_mcp` | Назва сервера, яку бачить клієнт |
| `allow_remote_refs` | `False` | Дозволити завантажувати `$ref` з файлу OpenAPI через HTTP(S); локальні файли працюють завжди |

Без `tools_file` тули будуються з файлу OpenAPI на кожному старті, без покращених описів, складених тулів і промптів. З ним
зміна файлу OpenAPI не може непомітно змінити те, що бачить агент.

### API, якому потрібен токен

Тримай токен у `.env` і завантажуй цей файл до того, як читаєш змінну:

```python
import os

from dotenv import load_dotenv

from auto_mcp import AutoMCP

if __name__ == "__main__":
    load_dotenv()
    AutoMCP(
        is_server=False,
        openapi_file="openapi.json",
        tools_file="tools.json",
        base_url="https://api.example.com",
        headers={"Authorization": f"Bearer {os.environ['API_TOKEN']}"},
    ).run()
```

### Спільний сервер, де в кожного свій токен

З `headers` усі користуються API під одним токеном. Щоб кожен користувався своїм, перелічи заголовки, які сервер бере від
MCP-клієнта й передає до API без змін:

```python
AutoMCP(
    is_server=True,
    openapi_file="openapi.json",
    tools_file="tools.json",
    base_url="https://api.example.com",
    forward_headers=["Authorization"],
).run()
```

Кожна людина задає свій токен в MCP-клієнті на своєму комп'ютері, а не в чаті. Далі клієнт сам надсилає його з кожним
запитом. У Claude Code є два способи.

**Командою**, лише для себе:

```bash
claude mcp add --transport http shop https://mcp.example.com --header "Authorization: Bearer your-token"
```

**Через `.mcp.json`**, який уся команда може тримати в git, бо самого токена в ньому немає:

```json
{
  "mcpServers": {
    "shop": {
      "type": "http",
      "url": "https://mcp.example.com",
      "headers": {"Authorization": "Bearer ${SHOP_TOKEN}"}
    }
  }
}
```

Кожен задає свій `SHOP_TOKEN` перед запуском Claude Code:

```bash
export SHOP_TOKEN=your-token
claude
```

- Інший заголовок працює так само, наприклад `forward_headers=["X-API-Key"]`.
- Без заголовка тул не викликається, а агент дізнається, якого заголовка бракує. Сервер ніколи не бере замість нього інший
  токен.
- Список тулів і промптів видно всім; токен потрібен лише для викликів.
- `automcp call`, `automcp generate descriptions` і stdio не мають HTTP-клієнта, тому використовують `headers`.

> **Увага:** через сервер проходять токени всіх людей. Постав його за HTTPS і запускай лише там, де йому можна довірити
> токени. Це не вхід через OAuth, який описує специфікація MCP.

## Налаштування LLM

Це потрібно лише для `generate descriptions`, `generate multi-step-tools` і `generate prompts`.

1. Встанови AutoMCP разом зі своїм провайдером; його вибирає назва в дужках:

   ```bash
   pip install "auto-mcp[google] @ git+https://github.com/MaksStud/AutoMCP.git"
   ```

   | Провайдер | Встановлення | `LLM_MODEL` починається з |
   |---|---|---|
   | Google Gemini | `auto-mcp[google]` | `google_genai:` |
   | OpenAI | `auto-mcp[openai]` | `openai:` |
   | Anthropic | `auto-mcp[anthropic]` | `anthropic:` |

   Будь-який інший провайдер, який підтримує LangChain, теж працює: встанови його пакет сам, наприклад
   `pip install langchain-mistralai`.

2. Створи `.env` поруч із `main.py`. Модель завжди записується як `провайдер:модель`:

   ```bash
   LLM_MODEL=google_genai:gemini-3.5-flash-lite
   LLM_API_KEY=your-key
   ```

`--model провайдер:модель` замінює `LLM_MODEL` для однієї команди. `LLM_API_KEY` надсилається лише провайдеру, вказаному в
`LLM_MODEL`. Без нього використовується власна змінна провайдера, наприклад `GOOGLE_API_KEY` чи `OPENAI_API_KEY`.

Провайдер LLM отримує твої тули та їхні схеми, а під час `generate descriptions` ще й справжні відповіді твого API.

## Сценарії

### Підготувати сервер для агента

Виконуй команди в такому порядку, бо кожна спирається на попередню:

```bash
automcp generate tools               # тули з файлу OpenAPI, без LLM
automcp generate descriptions        # кращі описи
automcp generate multi-step-tools    # кілька викликів API в одному тулі
automcp generate prompts             # команди для людей
automcp check                        # чи все придатне до роботи?
automcp serve --http
```

Обов'язкова лише перша команда.

### Покращити описи

```bash
automcp generate descriptions
```

Модель пробує кожен `GET`-тул на справжньому API, до 3 разів, а потім описує побачене. Решта тулів описується лише з файлу
OpenAPI. Уже описані тули пропускаються, тому команду можна запускати знову після додавання нових.

```bash
# Описати getCustomer без виклику, наприклад тому, що кожен виклик платний
automcp generate descriptions --skip-tool getCustomer

# Спробувати тули зі значеннями, які є у твоєму API
automcp generate descriptions --samples samples.json
```

У `samples.json` лежать аргументи для кожного тула:

```json
{"getOrder": [{"orderId": 5}], "getCustomer": [{"customerId": 12}]}
```

> **Увага:** з `--allow-method post` команда надсилає справжні запити `POST`, які можуть змінити дані. Використовуй це лише
> з тестовим API.

Щоб написати опис самому, зміни його в `tools.json` і додай тулу `"described": true`. Подробиці процесу:
[docs/enrich.md](docs/enrich.md).

### Зробити кілька викликів API одним тулом

Агент викликає складений тул як будь-який інший, а кроки виконує сервер. Скажи, що тобі потрібно, по одному тулу на кожен
`--task`:

```bash
automcp generate multi-step-tools --task "Показати замовлення разом з його клієнтом"
```

Результат: один тул з аргументом `orderId`. Коли агент його викликає, сервер отримує замовлення, бере з нього
`customerId`, отримує клієнта й повертає обидва. [Ось як це виглядає у файлі](#складений-тул).

Якщо завдання неможливо виконати з твоїми тулами, команда пояснить чому. Без `--task` модель сама запропонує до 5 тулів.

За замовчуванням використовуються лише `GET`-тули. Щоб кроки могли змінювати дані, дозволь метод; під час генерації нічого
не викликається:

```bash
automcp generate multi-step-tools --task "Повторити замовлення для того самого клієнта" --allow-method post
```

### Дати людям готові команди

Промпт це запит, який запускає людина; сам агент його ніколи не запускає. Сервер підставляє аргументи в текст, і агент
виконує його як звичайне повідомлення.

```bash
automcp generate prompts --task "Написати клієнту коротке повідомлення про стан його замовлення"
```

Після перезапуску сервера Claude Code пропонує промпт як `/mcp__<сервер>__<промпт>`, наприклад:

```
/mcp__shop__order_message 5
```

Агент отримує текст промпта з підставленим `5`, викликає `getOrder` і `getCustomer` та пише повідомлення.
[Ось як це виглядає у файлі](#промпт).

`--allow-method`, `--skip-tool` і запуск без `--task` працюють так само, як для складених тулів.

**Складений тул чи промпт?**

| | Складений тул | Промпт |
|---|---|---|
| Хто запускає | агент | людина |
| Хто виконує кроки | сервер, завжди однаково | агент, по одному виклику |
| Умови, цикли, висновки | ні | так |
| Економить токени | так | ні |

### Приховати тули від агента

Видали їх із `tools` у `tools.json`: чого там немає, того агент не бачить і не може викликати. Після цього `automcp check`
повідомлятиме, що їх бракує, а `automcp generate tools` поверне їх назад.

### Оновитися після зміни API

```bash
# Заміни openapi.json на нову версію, а потім:
automcp check             # що змінилося
automcp generate tools    # оновити тули; написані описи, складені тули й промпти залишаться
automcp check             # чи не використовує щось тул, якого вже немає?
git diff tools.json
```

Коли `automcp check` знаходить проблему, він завершується з кодом 1, тому працює і в CI.

### Контролювати небезпечні тули

Кожен тул повідомляє клієнту, що він робить з даними, щоб клієнт міг запитати тебе перед викликом:

| `access` | За замовчуванням для | Підказки MCP |
|---|---|---|
| `read` | `GET` | `readOnlyHint` |
| `write` | `POST` | немає |
| `destructive` | `PUT`, `PATCH`, `DELETE` | `destructiveHint` |

`generate descriptions` теж задає `access`: модель може підвищити рівень, наприклад для платежу, але не знизити. Будь-який
рівень можна задати в `tools.json`; його замінить лише `--refresh`. Складений тул такий самий небезпечний, як його
найнебезпечніший крок.

Це лише підказки: сервер не блокує виклики, а клієнт може їх ігнорувати. Щоб виклик став неможливим,
[приховай тул](#приховати-тули-від-агента).

## Довідка з команд

| Команда | Що робить | LLM | Викликає твій API |
|---|---|---|---|
| `automcp init` | Створює `main.py` | ні | ні |
| `automcp`, `automcp serve` | Запускає сервер | ні | коли викликають тул |
| `automcp tools` | Показує тули так, як їх бачить агент | ні | ні |
| `automcp call NAME [JSON]` | Викликає один тул і друкує результат | ні | **так** |
| `automcp check` | Порівнює `tools.json` з файлом OpenAPI, перевіряє складені тули й промпти | ні | ні |
| `automcp generate tools` | Збирає `tools` з файлу OpenAPI | ні | ні |
| `automcp generate descriptions` | Покращує описи, задає `access` | так | **так** |
| `automcp generate multi-step-tools` | Додає складені тули | так | ні |
| `automcp generate prompts` | Додає промпти | так | ні |

Кожна команда має `--help`. `python main.py <команда>` робить те саме, що `automcp <команда>`, крім `init`.

**`init`**

| Опція | За замовчуванням | Опис |
|---|---|---|
| `--openapi-file` | `openapi.json` | Файл OpenAPI, який записати в `main.py` |
| `--base-url` | `http://localhost:8000` | Адреса API, яку записати в `main.py` |

**`serve`**: без опцій використовує значення з `main.py`

| Опція | Опис |
|---|---|
| `--http` / `--stdio` | Транспорт |
| `--host`, `--port` | Адреса HTTP-сервера |

**`generate descriptions`, `generate multi-step-tools`, `generate prompts`**

| Опція | Команди | Опис |
|---|---|---|
| `--model provider:model` | усі три | Модель замість `LLM_MODEL` |
| `--allow-method METHOD` | усі три | Використовувати також тули цього методу, крім `get`; можна повторювати. З `descriptions` **надсилає справжні запити** |
| `--skip-tool NAME` | усі три | Не використовувати цей тул (з `descriptions`: не викликати його); можна повторювати |
| `--refresh` | усі три | Згенерувати з нуля: **замінює твої ручні правки** цієї частини |
| `--task TEXT` | `multi-step-tools`, `prompts` | Що зробити, твоїми словами, один результат на завдання; можна повторювати |
| `--max-tools N` | `multi-step-tools` | Скільки щонайбільше тулів додати без `--task`; за замовчуванням 5 |
| `--max-prompts N` | `prompts` | Скільки щонайбільше промптів додати без `--task`; за замовчуванням 5 |
| `--max-calls N` | `descriptions` | Викликів API на тул; за замовчуванням 3 |
| `--samples FILE` | `descriptions` | JSON-файл з аргументами для спроб |

## Формат файлу тулів

```json
{"tools": [], "multi_step_tools": [], "prompts": []}
```

Розділ `tools` обов'язковий, його пише `automcp generate tools`. Записи двох інших можна писати й правити вручну. Запис,
який не може працювати, сервер пропускає на старті з попередженням, а `automcp check` показує причини.

### Складений тул

```json
{
  "name": "getOrderWithCustomer",
  "description": "Get the status of an order together with its customer.",
  "inputSchema": {"type": "object", "properties": {"orderId": {"type": "integer"}}, "required": ["orderId"]},
  "steps": [
    {"id": "order", "tool": "getOrder", "arguments": {"orderId": "$input.orderId"}},
    {"id": "customer", "tool": "getCustomer", "arguments": {"customerId": "$order.customerId"}}
  ],
  "output": {"status": "$order.status", "customer": "$customer"}
}
```

Для замовлення 5 агент отримає:

```json
{"status": "shipped", "customer": {"id": 12, "name": "Anna"}}
```

- `$input.<назва>` це вхідний аргумент, `$<id кроку>` уся відповідь кроку, `$order.status` її частина, а `$orders.0.id`
  частина першого елемента списку. Посилання займає все значення, вставити його в довший текст не можна. Текст, що
  починається з `$`, записується як `$$...`.
- Без `output` агент отримує відповідь останнього кроку.
- Перший невдалий крок зупиняє виконання; агент отримує причину й виконані кроки. **Нічого не скасовується.**

### Промпт

```json
{
  "name": "order_message",
  "description": "Write a message to the customer about their order",
  "arguments": [
    {"name": "order_id", "description": "Order number", "required": true},
    {"name": "tone", "description": "For example friendly or formal", "required": false}
  ],
  "tools": ["getOrder", "getCustomer"],
  "text": "Get order {order_id} with getOrder and its customer with getCustomer. Write them a short message about the status. Tone: {tone}; if not given, friendly."
}
```

- Назва складається лише з літер латинки, цифр, `_` і `-`.
- Кожен аргумент стоїть у тексті як `{назва}`; непереданий необов'язковий аргумент стає `(not given)`.
- `tools` перелічує тули, які називає текст, зокрема складені.

## Розв'язання проблем

| Повідомлення або проблема | Що робити |
|---|---|
| `There is no main.py here` або `No such command` | Перейди в папку з `main.py` або створи його командою `automcp init` |
| `tools.json has no tools yet` | Виконай `automcp generate tools` |
| `Pass tools_file="tools.json" to AutoMCP` | Додай `tools_file` у `main.py` |
| `Missing option '--model'` | Додай `LLM_MODEL` у `.env` поточної папки |
| `Initializing ChatVertexAI requires the langchain-google-vertexai package` | У `LLM_MODEL` бракує провайдера: пиши `google_genai:gemini-...`, а не `gemini-...` |
| `Initializing ... requires the ... package` | Встанови AutoMCP [зі своїм провайдером](#налаштування-llm), наприклад `auto-mcp[google]` |
| `Option '--task' requires an argument` | Додай текст у лапках: `--task "Перевірити замовлення"` |
| `There are no tools to combine` або `There are no tools for prompts` | У твоєму API немає придатних `GET`-тулів: додай `--allow-method post` |
| `The model gave no usable ...` | Прочитай попередження над повідомленням, потім уточни завдання або спробуй сильнішу модель |
| Нові тули чи промпти не з'являються в клієнті | Перезапусти сервер, потім перепідключи клієнта (`/mcp` у Claude Code) |
| Тули повертають `401` або `403` | Передай токен у [`headers`](#api-якому-потрібен-токен) |
| `Not called: the MCP client must send these headers` | Додай [свій токен](#спільний-сервер-де-в-кожного-свій-токен) в налаштування клієнта й перепідключи його |
| `API request failed` | Перевір `base_url` і чи працює API |
| Тул повертає `500` | Помилка йде від самого API: подивися його логи |

## Що підтримується

- OpenAPI: параметри `path`, `query` і `header`; тіла JSON, form і multipart; `$ref` локальні, файлові та, за бажанням, віддалені
- MCP: `initialize`, `ping`, `tools/list`, `tools/call`, `prompts/list`, `prompts/get`
- Транспорти: stdio і Streamable HTTP із сесіями
- Аргументи перевіряються за схемою до виклику API; помилки API й мережі доходять до агента як `isError`

## Розробка

```bash
git clone https://github.com/MaksStud/AutoMCP.git && cd AutoMCP
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest                              # офлайн
python tests/agent_simulation.py    # грає роль агента на живому API Petstore; main.py має використовувати stdio
```

Відкривай pull request у `dev`; `main` приймає лише `dev`.

| Шлях | Що там |
|---|---|
| `auto_mcp/server.py` | `AutoMCP`: збирає все разом |
| `auto_mcp/cli/` | Команди `automcp` |
| `auto_mcp/protocol/` | Методи MCP поверх JSON-RPC |
| `auto_mcp/transport/` | stdio і Streamable HTTP |
| `auto_mcp/openapi/` | Завантажувач OpenAPI, тули, перевірка аргументів, клієнт API |
| `auto_mcp/tools_file/` | Читання, запис і порівняння `tools.json` |
| `auto_mcp/llm/` | Чат-модель, спільна для всіх функцій з LLM |
| `auto_mcp/descriptions/` | Генерація описів |
| `auto_mcp/multi_step/` | Складені тули: перевірка, виконання, генерація |
| `auto_mcp/prompts/` | Промпти: перевірка, підстановка, генерація |

Плани: [PLAN.md](PLAN.md).

## Ліцензія

[MIT](LICENSE)
