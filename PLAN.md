# Auto_MCP — план

**Мета:** бібліотека, що піднімає MCP-сервер за `openapi.json`:

```python
mcp = AutoMCP(is_server=True, openapi_file="path/to/openapi.json")
mcp.run()
```

## Реалізовано

1. [X] JSON-RPC 2.0: побудова відповідей і помилок (`-32700`, `-32601`)
2. [X] `Registry` кроків MCP та базовий клас `Lifecycle`
3. [X] Кроки `initialize`, `ping`, `tools/list`, `tools/call`
4. [X] `ToolRegistry` і модель `Tool`
5. [X] `OpenAPILoader`: операції OpenAPI → тули (параметри, `requestBody`, `operationId`)
6. [X] Розгортання локальних `$ref` (з захистом від циклів)
7. [X] `ApiClient`: виклик API (`path`/`query`-параметри, JSON `body`, `isError` для статусу ≥400)
8. [X] Обробка мережевих помилок у `tools/call` (`isError: true` замість падіння)
9. [X] `AutoMCP(is_server, openapi_file, base_url, host, port)` + `run()`
1. [X] Транспорти: stdio та HTTP (`POST /` на стандартному `http.server`)
1. [X] Логи старту (тули, `base_url`, режим) у stderr
1. [X] Пакет `auto_mcp` + `pyproject.toml` (встановлюється через `pip install -e .`)
1. [X] Тест-симулятор агента `tests/agent_simulation.py` на живому Petstore (всі перевірки проходять)
1. [X] Логи кожного `tools/call`; приховані зайві логи `httpx`
1. [X] `header`-параметри та авторизація через `AutoMCP(headers={...})`
1. [X] Параметри рівня шляху (`path`-level `parameters`)

## Заплановано

1. [X] Валідація `arguments` за `inputSchema` перед викликом API
1. [X] Зовнішні `$ref` (інші файли / URL)
1. [X] Streamable HTTP за специфікацією MCP (SSE) і async: ASGI + Uvicorn
2. [X] Не-JSON `requestBody` (form, multipart)
2. [X] Прибрати глобальний стан (`registry`, `tool_registry`, `api_client`), щоб можна було створити кілька `AutoMCP`
2. [X] Автоматичні тести (pytest) замість ручного симулятора
2. [X] Автогенерація контексту за допомогою LLM: модель сама робить виклики згенерованих інструментів і описує їх (покращені описи тулів та параметрів)
2. [X] Генерація за допомогою того ж LLM простих MCP-інструментів, що спрощують роботу (високорівневі тули, які поєднують кілька викликів API в одну дію)
2. [X] LLM: позначення небезпечних тулів (`DELETE`, платежі) з підтвердженням перед викликом
2. [X] LLM: генерація MCP-промптів (`automcp generate prompts`, розділ `prompts` у файлі тулів, `prompts/list` і `prompts/get`) — готові сценарії, які запускає користувач
2. [ ] Публікація на PyPI, README з прикладами
3. [X] Файл тулів `tools_file`: сервер бере тули лише з нього, а створюють його команди `automcp generate`

 
