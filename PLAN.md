# Auto_MCP — план

**Мета:** бібліотека, що піднімає MCP-сервер за `openapi.json`:

```python
mcp = AutoMCP(is_server=True, openapi_file="path/to/openapi.json")
mcp.run()
```

## Реалізовано

- [X] JSON-RPC 2.0: побудова відповідей і помилок (`-32700`, `-32601`)
- [X] `Registry` кроків MCP та базовий клас `Lifecycle`
- [X] Кроки `initialize`, `ping`, `tools/list`, `tools/call`
- [X] `ToolRegistry` і модель `Tool`
- [X] `OpenAPILoader`: операції OpenAPI → тули (параметри, `requestBody`, `operationId`)
- [X] Розгортання локальних `$ref` (з захистом від циклів)
- [X] `ApiClient`: виклик API (`path`/`query`-параметри, JSON `body`, `isError` для статусу ≥400)
- [X] Обробка мережевих помилок у `tools/call` (`isError: true` замість падіння)
- [X] `AutoMCP(is_server, openapi_file, base_url, host, port)` + `run()`
- [X] Транспорти: stdio та HTTP (`POST /` на стандартному `http.server`)
- [X] Логи старту (тули, `base_url`, режим) у stderr
- [X] Пакет `auto_mcp` + `pyproject.toml` (встановлюється через `pip install -e .`)
- [X] Тест-симулятор агента `tests/agent_simulation.py` на живому Petstore (всі перевірки проходять)
- [X] Логи кожного `tools/call`; приховані зайві логи `httpx`
- [X] `header`-параметри та авторизація через `AutoMCP(headers={...})`
- [X] Параметри рівня шляху (`path`-level `parameters`)

## Заплановано

- [ ] Валідація `arguments` за `inputSchema` перед викликом API
- [ ] Зовнішні `$ref` (інші файли / URL)
- [ ] Streamable HTTP за специфікацією MCP (SSE) і async: ASGI + Uvicorn
- [ ] Не-JSON `requestBody` (form, multipart)
- [ ] Прибрати глобальний стан (`registry`, `tool_registry`, `api_client`), щоб можна було створити кілька `AutoMCP`
- [ ] Автоматичні тести (pytest) замість ручного симулятора
- [ ] Автогенерація контексту за допомогою LLM: модель сама робить виклики згенерованих інструментів і описує їх (покращені описи тулів та параметрів)
- [ ] Генерація за допомогою того ж LLM простих MCP-інструментів, що спрощують роботу (високорівневі тули, які поєднують кілька викликів API в одну дію)
- [ ] LLM: фільтрація й групування тулів за темами (зменшує контекст агента)
- [ ] LLM: пояснення помилок API з підказкою, як виправити виклик
- [ ] LLM: скорочення великих відповідей до потрібних полів
- [ ] LLM: позначення небезпечних тулів (`DELETE`, платежі) з підтвердженням перед викликом
- [ ] Публікація на PyPI, README з прикладами
