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

## Не закомічено

- Обробка `httpx.HTTPError` у [auto_mcp/lifecycle.py](auto_mcp/lifecycle.py)
- `main.py` (Petstore, `is_server=False`), `petstore.json`, `tests/`

## Заплановано

- [ ] Логи кожного `tools/call` у сервері; приховати зайві логи `httpx`
- [ ] Валідація `arguments` за `inputSchema` перед викликом API
- [ ] `header`-параметри та авторизація (API key, Bearer)
- [ ] Параметри рівня шляху (`path`-level `parameters`)
- [ ] Зовнішні `$ref` (інші файли / URL)
- [ ] Streamable HTTP за специфікацією MCP (SSE) і async: ASGI + Uvicorn
- [ ] Не-JSON `requestBody` (form, multipart)
- [ ] Прибрати глобальний стан (`registry`, `tool_registry`, `api_client`), щоб можна було створити кілька `AutoMCP`
- [ ] Автоматичні тести (pytest) замість ручного симулятора
- [ ] Публікація на PyPI, README з прикладами
