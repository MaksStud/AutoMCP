from typing import Any

from service.errors import METHOD_NOT_FOUND, build_error
from service.lifecycle_meta import Lifecycle


class Registry:
    """Єдина точка, де зібрані всі кроки: ``method`` -> клас кроку."""

    def __init__(self) -> None:
        self._steps: dict[str, type[Lifecycle]] = {}

    def register(self, step: type[Lifecycle]) -> type[Lifecycle]:
        """Декоратор: додати клас кроку до реєстру за його ``method``.

        :param step: Клас кроку з заповненим атрибутом ``method``.
        :returns: Той самий клас, без змін.
        """
        self._steps[step.method] = step
        return step

    def handle(self, request: dict[str, Any]) -> dict[str, Any]:
        """Знайти крок за ``method`` запиту і повернути його відповідь.

        :param request: Запит від клієнта.
        :returns: Відповідь JSON-RPC.
        """
        method = request["method"]
        step = self._steps.get(method)
        if step is None:
            return build_error(request["id"], METHOD_NOT_FOUND, f"Method not found: {method}")
        return step(request).to_dict()


registry = Registry()
