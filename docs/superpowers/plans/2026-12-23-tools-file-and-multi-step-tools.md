# Файл тулів і складені тули: план реалізації

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** сервер бере тули лише з `tools.json`, який створюють команди, і вміє виконувати складені тули, згенеровані LLM.

**Architecture:** `ToolsFile` читає й пише один файл із ключами `tools` (разом з описами) і `multi_step_tools`. `Tool` і `MultiStepTool` мають спільну базу `BaseTool` і живуть в одному `ToolRegistry`. Рецепти перевіряє один `RecipeValidator`, а виконує `MultiStepExecutor` через наявний `ApiClient`.

**Tech Stack:** Python 3.10+, Pydantic 2, Typer, httpx, jsonschema, LangChain (через `LLMService`), pytest.

**Spec:** [2026-12-23-tools-file-and-multi-step-tools-design.md](../specs/2026-12-23-tools-file-and-multi-step-tools-design.md)

## Global Constraints

- Нових залежностей немає. Тести працюють офлайн.
- Під час старту й `tools/call` запитів до LLM немає.
- Без `tools_file` тули беруться з `openapi.json`, без покращених описів і складених тулів. Параметра `AutoMCP(descriptions=...)` більше немає.
- Команди: `generate tools`, `generate multi-step-tools`, `generate descriptions`. `llm-context` видаляється без псевдоніма.
- Стиль коду: skill `code-conventions`; типи, reST-docstring для кожного методу, тексти для користувача й моделі в `auto_mcp/constants.py`.
- Гілка `feature/multi-step-tools` від `origin/dev`. Незакомічену зміну в `main.py` не чіпати й не комітити; `git add` лише за шляхами.

## Review Focus

1. Модель називає в рецепті тул, якого їй не показували (наприклад, `deletePet` без `--allow-method`): рецепт відкидається. Тест у Task 7.
2. `tools.json` зіпсований, і запускають `generate tools`: команда завершується помилкою, а не стирає рецепти. Тест у Task 3.
3. Необов'язкове поле `$input` підставлено в обов'язковий аргумент тула: валідатор відхиляє рецепт. Тест у Task 5.
4. Список у відповіді порожній, а рецепт бере `$pets.0.id`: `isError` з назвою кроку, наступний запит не йде. Тест у Task 6.
5. У файлі є невалідний ручний рецепт, і запускають `generate multi-step-tools`: запис лишається у файлі без змін. Тест у Task 7.

## Структура файлів

| Файл | Відповідальність |
| --- | --- |
| `auto_mcp/cli/generate.py` (замість `llm_context.py`) | Група `generate` |
| `auto_mcp/tools_file/file.py` | `ToolsFile`: читання й запис |
| `auto_mcp/tools_file/diff.py` | `ToolsDiff`: порівняння зі специфікацією |
| `auto_mcp/multi_step/tool.py` | `Step`, `MultiStepTool` |
| `auto_mcp/multi_step/references.py` | Розбір і підстановка посилань |
| `auto_mcp/multi_step/validator.py` | `RecipeValidator` |
| `auto_mcp/multi_step/executor.py` | `MultiStepExecutor` |
| `auto_mcp/multi_step/drafts.py` | Формат відповіді моделі та збирання рецепта |
| `auto_mcp/multi_step/service.py` | `MultiStepService`: генерація |

Кожен новий пакет має порожній `__init__.py`.

---

### Task 1: Команда `generate descriptions`

**Files:** Create `auto_mcp/cli/generate.py`; Delete `auto_mcp/cli/llm_context.py`; Modify `auto_mcp/cli/app.py`, `auto_mcp/constants.py`, `auto_mcp/server.py`; Test `tests/unit/test_commands.py`

**Interfaces:** Produces `GenerateCommands(server: Server)` з `register(app: typer.Typer) -> None` і `descriptions(...)` з тими самими опціями, що мав `LLMContextCommands.run`.

- [ ] **Step 1:** `git fetch origin && git switch -c feature/multi-step-tools origin/dev`. Зміна в `main.py` переноситься сама. Закомітити дизайн і план: `git commit -m "Add the design and plan of the tools file and multi-step tools" -- docs/superpowers/specs/2026-12-23-tools-file-and-multi-step-tools-design.md docs/superpowers/plans/2026-12-23-tools-file-and-multi-step-tools.md` (після `git add` саме цих двох файлів).
- [ ] **Step 2:** У `test_commands.py` замінити `["llm-context", "run", ...]` на `["generate", "descriptions", ...]`, назви `llm_context_run` на `generate_descriptions`. Додати тест:

```python
def test_llm_context_command_is_gone() -> None:
    """The old command name is not kept as an alias."""
    assert CliRunner().invoke(AutoMCP(False, "x.json")._cli(), ["llm-context", "run"]).exit_code == 2
```

- [ ] **Step 3:** `pytest tests/unit/test_commands.py`: FAIL, `No such command 'generate'`.
- [ ] **Step 4:** Реалізувати. `LLM_CONTEXT_HELP` → `GENERATE_HELP = "Generate the files the server reads."`; підказка в `server.py` називає `automcp generate descriptions`.
- [ ] **Step 5:** `pytest`: PASS. Коміт `Rename llm-context run to generate descriptions`.

### Task 2: Спільна база тулів і схема відповіді

**Files:** Modify `auto_mcp/openapi/tools.py`, `auto_mcp/openapi/loader.py`; Test `tests/unit/test_openapi_loader.py`

**Interfaces:** Produces:
- `BaseTool(BaseModel)`: `name`, `description`, `input_schema`, `validate_arguments`; `Tool(BaseTool)` з новим `response_schema: dict[str, Any] | None = Field(default=None, exclude=True)`
- `ToolRegistry`: `register(tool: BaseTool)`, `get(name) -> BaseTool | None`, `list_tools() -> list[BaseTool]`, `api_tools() -> list[Tool]`

- [ ] **Step 1:** Тести завантажувача, параметризовані за `responses` операції:

| `responses` | `response_schema` |
| --- | --- |
| `200` з JSON-схемою `S` | `S` з розгорнутими `$ref` |
| `404` зі схемою `E`, потім `201` зі схемою `S` | `S` |
| `2XX` зі схемою `S` | `S` |
| лише `default` зі схемою `D` | `D` |
| `200` лише з `application/xml` | `None` |
| ключа `responses` немає | `None` |

  І тест, що `tool.model_dump(by_alias=True)` має рівно ключі `name`, `description`, `inputSchema`.
- [ ] **Step 2:** `pytest tests/unit/test_openapi_loader.py`: FAIL.
- [ ] **Step 3:** Реалізувати `_pick_response_schema(self, responses: dict[str, Any]) -> dict[str, Any] | None` у завантажувачі та класи вище.
- [ ] **Step 4:** `pytest`: PASS. Коміт `Keep the response schema of every tool`.

### Task 3: `ToolsFile`, `generate tools`, описи і старт із файлу

**Files:** Create `auto_mcp/tools_file/file.py`; Modify `auto_mcp/server.py`, `auto_mcp/descriptions/overrides.py`, `auto_mcp/descriptions/enrich/service.py`, `auto_mcp/cli/server_interface.py`, `auto_mcp/cli/generate.py`, `auto_mcp/cli/project.py`, `auto_mcp/constants.py`; Test `tests/unit/test_tools_file.py`, наявні тести описів

**Interfaces:** Produces:
- `ToolsFileError(ValueError)`
- `ToolsFile(path: Path)`: `read_tools() -> list[Tool]`, `read_recipes() -> list[dict[str, Any]]`, `write_tools(tools: list[Tool]) -> None`, `write_recipes(recipes: list[dict[str, Any]]) -> None`, `carry_descriptions(old: list[Tool], new: list[Tool]) -> None` (змінює `new` на місці)
- `tool_entry(tool: Tool) -> dict[str, Any]` з ключами `name`, `description`, `inputSchema`, `method`, `path`, `paramLocations`, `bodyContentType`, `responseSchema`, а також `described`, якщо він `true`
- `Tool.described: bool = Field(default=False, exclude=True)`
- `EnrichService.run` і `enrich_all` приймають `file: ToolsFile` замість `out: Path`; `DescriptionOverrides.load` і `OverridesError` видаляються, `apply` лишається: `EnrichService` накладає ним відповідь моделі на тул, ставить `described = True` і викликає `write_tools`
- `AutoMCP(..., tools_file: str | None = None)` без параметра `descriptions`, `Server.generate_tools() -> int` (кількість тулів)
- `AutoMCP._load_api_tools()`: з файлу, якщо він заданий, інакше зі специфікації; без покращених описів

- [ ] **Step 1:** Тести:
  - `write_tools`, потім `read_tools` повертає рівні тули, зокрема з `responseSchema` і multipart-тілом;
  - `write_tools` не змінює `multi_step_tools`, `write_recipes` не змінює `tools`;
  - `read_tools` кидає `ToolsFileError`: немає файлу або ключа `tools` (текст містить `automcp generate tools`), зіпсований JSON, `tools` або `multi_step_tools` не список, запис без `name`, дві однакові назви;
  - `write_tools` на зіпсованому файлі кидає `ToolsFileError`, вміст файлу той самий;
  - `generate tools` створює файл; без `tools_file` команда має ненульовий код і текст `tools_file=`;
  - з `tools_file` і видаленим `openapi.json` команди `tools` і `call getPet '{"petId": 5}'` працюють;
  - після зміни `openapi.json` команда `tools` показує старий опис, а після `generate tools` новий;
  - `serve` без файлу має ненульовий код, `_run_stdio` не викликано;
  - `generate descriptions` описує тули з файлу, коли `openapi.json` видалено;
  - `generate tools` зберігає описи тула з `described` і його наявних полів, зокрема `body.name`; нове поле має опис зі специфікації; тул без `described` отримує опис зі специфікації;
  - `generate descriptions` пише описи в `tools` після кожного тула, пропускає тули з `described`, а з `--refresh` описує всі; без `tools_file` має ненульовий код;
  - `init` створює `main.py` з `tools_file="tools.json"` і друкує `automcp generate tools`.

  Наявні тести з `descriptions=` перевести на `tools_file`; тест про старт без файлу описів перевіряє старт із тулами без `described`.
- [ ] **Step 2:** `pytest tests/unit/test_tools_file.py`: FAIL.
- [ ] **Step 3:** Реалізувати. JSON пишеться з `ensure_ascii=False, indent=2` і новим рядком у кінці. `ToolsFileError` у командах стає `sys.exit(str(error))` без traceback.
- [ ] **Step 4:** `pytest`: PASS. Коміт `Serve the tools from a generated tools file`.

### Task 4: Розбіжності в `automcp check`

**Files:** Create `auto_mcp/tools_file/diff.py`; Modify `auto_mcp/server.py`, `auto_mcp/constants.py`; Test `tests/unit/test_tools_file.py`

**Interfaces:** Consumes `tool_entry`. Produces `ToolsDiff().compare(saved: list[Tool], current: list[Tool]) -> list[str]`.

- [ ] **Step 1:** Тести: однакові списки дають `[]`; новий, видалений і змінений (`path`) тули дають по одному рядку:

```python
assert problems == [
    "Tool getNew is in the spec but not in the tools file",
    "Tool getGone is in the tools file but not in the spec",
    "Tool getPet differs from the spec: path",
]
```

  `check` із застарілим файлом має код 1; із відсутнім файлом код 1 і підказку; описи тула з `described` (і його полів) не вважаються розбіжністю.
- [ ] **Step 2:** `pytest tests/unit/test_tools_file.py`: FAIL.
- [ ] **Step 3:** Реалізувати. Специфікація для порівняння завантажується в окремий `ToolRegistry`; для зміненого тула перелічуються ключі `tool_entry`, що відрізняються.
- [ ] **Step 4:** `pytest`: PASS. Коміт `Report tools that differ from the spec in check`.

### Task 5: Рецепт, посилання й валідатор

**Files:** Create `auto_mcp/multi_step/tool.py`, `references.py`, `validator.py`; Modify `auto_mcp/constants.py`; Test `tests/unit/test_references.py`, `tests/unit/test_recipe_validator.py`

**Interfaces:** Produces:
- `Step(BaseModel)`: `id: str`, `tool: str`, `arguments: dict[str, Any] = {}`
- `MultiStepTool(BaseTool)`: `steps: list[Step]`, `output: dict[str, Any] | None = None`, обидва `exclude=True`
- `Reference(source: str, path: tuple[str, ...])`; `MissingValueError(ValueError)`
- `References`: `find(template: Any) -> list[Reference]`, `resolve(template: Any, values: dict[str, Any]) -> Any`; `values` містить `input` і відповіді кроків за `id`
- `RecipeValidator(tools: list[Tool])`: `validate(entry: Any, taken: set[str]) -> tuple[MultiStepTool | None, list[str]]`; тул є лише за порожнього списку проблем, `taken` містить назви вже прийнятих рецептів

- [ ] **Step 1:** Тести `resolve` при `values = {"input": {"id": 7}, "pets": [{"id": 1, "tag": None}]}`:

| Шаблон | Результат |
| --- | --- |
| `"$input.id"` | `7` |
| `"$pets"` | увесь список |
| `"$pets.0.id"` | `1` |
| `"$pets.0.tag"` | `None` |
| `{"body": {"ids": ["$pets.0.id", 5]}}` | `{"body": {"ids": [1, 5]}}` |
| `"$$5"` | `"$5"` |
| `"cost $5"` | `"cost $5"` |
| `{"a": "$input.none", "b": 1}` | `{"b": 1}` |
| `"$pets.3.id"`, `"$pets.0.none"` | `MissingValueError`, текст містить посилання |

- [ ] **Step 2:** Тести валідатора. Рецепт `getOrderWithPet` із дизайну приймається. Кожен випадок нижче дає одну проблему з назвою рецепта:
  - запис не об'єкт; немає `steps`; `inputSchema` не є коректною JSON Schema;
  - назва збігається зі звичайним тулом або є в `taken`;
  - `steps` порожній; повторний `id`; `id` дорівнює `input` або містить `-`;
  - невідомий тул кроку;
  - посилання на невідомий або пізніший крок; на поле, якого немає в `inputSchema`; просто `$input`;
  - немає обов'язкового аргументу; зайвий аргумент;
  - обов'язковий аргумент отримує необов'язкове поле `$input`;
  - `$order.nope`, коли схема відповіді відома й має `properties` без `nope`;
  - `$pets.id`, коли відповідь є списком.

  Приймаються: шлях у відповіді без схеми; шлях через `{}`, `allOf`/`anyOf`/`oneOf` чи `additionalProperties`; посилання на останній крок в `output`.
- [ ] **Step 3:** `pytest tests/unit/test_references.py tests/unit/test_recipe_validator.py`: FAIL.
- [ ] **Step 4:** Реалізувати. Обов'язкові й зайві аргументи перевіряються на верхньому рівні; вкладені поля `body` перевіряє `validate_arguments` під час виконання.
- [ ] **Step 5:** `pytest`: PASS. Коміт `Add multi-step recipes and their validator`.

### Task 6: Виконання складених тулів

**Files:** Create `auto_mcp/multi_step/executor.py`; Modify `auto_mcp/protocol/steps.py`, `auto_mcp/server.py`, `auto_mcp/cli/commands.py`, `auto_mcp/constants.py`; Test `tests/unit/test_multi_step.py`

**Interfaces:** Consumes `RecipeValidator`, `References`, `ToolsFile.read_recipes`. Produces `MultiStepExecutor(tools: ToolRegistry, api_client: ApiClient)` з `async run(tool: MultiStepTool, arguments: dict[str, Any]) -> tuple[str, bool]` (текст, чи помилка).

- [ ] **Step 1:** Тести через `server._process` і підроблений HTTP:
  - два кроки: другий запит має `petId` з першої відповіді, результат `{"status": "placed", "pet": {...}}`, `isError` false;
  - без `output` повертається текст останньої відповіді; відповідь не JSON повертається як текст;
  - невалідні аргументи складеного тула: `isError`, запитів немає;
  - другий крок дає 404: третій запит не йде, текст має форму нижче;
  - мережева помилка, невалідні аргументи кроку й порожній список для `$pets.0.id`: `isError` з назвою кроку, наступного запиту немає;
  - відсутнє значення в `output`: `isError`, усі кроки є у виконаних.

```text
Step pet (getPetById) failed: HTTP 404: Pet not found
Completed steps:
order: {"petId": 5}
```

  Без виконаних кроків останній рядок `(none)`; для збою в результаті перший рядок `Building the output failed: <причина>`.
- [ ] **Step 2:** Тести сервера: `tools/list` показує складені після звичайних лише з `name`, `description`, `inputSchema`; невалідний рецепт дає попередження в лозі, решта тулів працює; `check` показує його з кодом 1; `tools` у колонці операції має `getOrderById → getPetById`; `generate tools`, після якого рецепт став невалідним, попереджає й лишає рецепт у файлі; `generate descriptions` не описує складені тули.
- [ ] **Step 3:** `pytest tests/unit/test_multi_step.py`: FAIL.
- [ ] **Step 4:** Реалізувати. `ToolsCall` передає `MultiStepTool` виконавцю після спільної перевірки аргументів; `_load_tools` реєструє рецепти після звичайних тулів.
- [ ] **Step 5:** `pytest`: PASS. Коміт `Run multi-step tools from the tools file`.

### Task 7: `generate multi-step-tools`

**Files:** Create `auto_mcp/multi_step/drafts.py`, `service.py`; Modify `auto_mcp/server.py`, `auto_mcp/cli/server_interface.py`, `auto_mcp/cli/generate.py`, `auto_mcp/constants.py`; Test `tests/unit/test_multi_step_service.py`

**Interfaces:** Produces:
- Pydantic-моделі: `InputDraft(name, tool, argument, required: bool)`, `ArgumentDraft(path, value: str)`, `StepDraft(id, tool, arguments: list[ArgumentDraft])`, `OutputDraft(name, value: str)`, `RecipeDraft(name, description, inputs, steps, output)`, `RecipeDrafts(tools: list[RecipeDraft])`
- `RecipeAssembler(tools: list[Tool])`: `assemble(draft: RecipeDraft) -> dict[str, Any]`; `ValueError`, якщо поле `inputs` вказує на невідомий тул чи аргумент
- `MultiStepService(llm: LLMService, file: ToolsFile)`: `run(tools: list[Tool], allow_methods: set[str], skip_tools: set[str], refresh: bool, max_tools: int) -> int` (кількість нових)
- `Server.generate_multi_step_tools(model: str | None, allow_methods: set[str], skip_tools: set[str], refresh: bool, max_tools: int) -> int`
- `DEFAULT_MAX_MULTI_STEP_TOOLS: int = 5`

- [ ] **Step 1:** Тести збирання:
  - `inputs` з `argument="body.quantity"` копіює схему вкладеного поля; `required` потрапляє в `inputSchema`;
  - `body.petId` і `body.quantity` дають один вкладений `body`;
  - значення `"$pets.0.id"` лишається посиланням, `"5"` стає `5`, `"true"` стає `True`, `"available"` лишається рядком;
  - порожній `output` не записується.
- [ ] **Step 2:** Тести генерації з `FakeModel`:
  - без `--allow-method` у запиті немає `placeOrder`, з `--allow-method post` є; `--skip-tool` прибирає тул; невідома назва дає помилку `UNKNOWN_SKIP_TOOL`;
  - запит має схеми відповідей, а для тула без схеми текст `Response schema: unknown`; він також має назви наявних рецептів;
  - рецепт із непоказаним тулом, з одним кроком або невалідний відкидається з попередженням, валідний записується;
  - наявні записи, зокрема невалідний ручний, лишаються без змін; збіг назви з наявним відкидається;
  - модель дала 3 рецепти, `--max-tools 2`: записано перші 2;
  - `--refresh` замінює всі рецепти; якщо валідних немає або відповідь `None`, файл не змінюється, код ненульовий;
  - без `tools_file` або ключа `tools` код ненульовий і модель не викликано; те саме, якщо підхожих тулів немає.
- [ ] **Step 3:** `pytest tests/unit/test_multi_step_service.py`: FAIL.
- [ ] **Step 4:** Реалізувати. Один виклик `LLMService.ask(RecipeDrafts, ...)`. `RecipeValidator` отримує лише показані моделі тули; назви решти звичайних тулів передаються в `taken`. Інструкція моделі: лише корисні поєднання від двох кроків, формат посилань із дизайну, не посилатися на поля невідомих відповідей, не більше `max_tools`.
- [ ] **Step 5:** `pytest`: PASS. Коміт `Generate multi-step tools with an LLM`.

### Task 8: Документація і перевірка вживу

**Files:** Create `petstore.tools.json`; Delete `petstore.overrides.json`; Modify `README.md`, `docs/enrich.md`, `PLAN.md`

- [ ] **Step 1:** Створити `petstore.tools.json`: `tools` генерує команда, описи з `petstore.overrides.json` накладаються через `DescriptionOverrides.apply` з `described = True`; старий файл видалити. README: таблиця команд, параметр `tools_file`, приклад рецепта, порада тримати файл у git, структура проєкту. `enrich.md`: нова назва команди. `PLAN.md`: пункт 24 `[X]`, новий виконаний пункт 30 «Файл тулів `tools_file`».
- [ ] **Step 2:** `grep -rn "llm-context" --include='*.py' --include='*.md' auto_mcp tests README.md docs/enrich.md`: лише тест про видалену команду.
- [ ] **Step 3:** У тимчасовій папці з копією `petstore.json` і `main.py` з `tools_file="tools.json"`: `automcp generate tools`, `automcp check`, `automcp tools`. Очікувано 19 тулів, `No problems found.` Додати вручну `getOrderWithPet` із дизайну й виконати `automcp call`. Якщо є `GOOGLE_API_KEY`, запустити `automcp generate multi-step-tools`; якщо немає, сказати, що цей крок не перевірено.
- [ ] **Step 4:** `pytest`: PASS. Коміт `Document the tools file and multi-step tools`.
