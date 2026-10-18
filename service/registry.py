from typing import Any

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
        step = self._steps[request["method"]]
        return step(request).to_dict()


registry = Registry()
