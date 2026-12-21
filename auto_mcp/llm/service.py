from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from langchain_core.language_models import BaseChatModel


class LLMService:
    """The chat model that every LLM feature of the server talks to."""

    def __init__(self, model_name: str, model: "BaseChatModel | None" = None) -> None:
        """
        :param model_name: LangChain model as ``provider:model``, e.g. ``google_genai:gemini-3.5-flash-lite``.
        :param model: A ready chat model to use instead of creating one from ``model_name``.
        """
        self.model_name = model_name
        self._model = model

    @property
    def model(self) -> "BaseChatModel":
        """
        The chat model, created on first use.

        :returns: The chat model.
        :raises SystemExit: if LangChain or the provider's package is not installed.
        """
        if self._model is None:
            self._model = self._create_model()

        return self._model

    def _create_model(self) -> "BaseChatModel":
        """
        Create the chat model named by ``model_name``.

        :returns: The chat model.
        :raises SystemExit: if LangChain or the provider's package is not installed.
        """
        # Imported here: LangChain is the optional "llm" extra, and serving must work without it.
        try:
            from langchain.chat_models import init_chat_model

            return init_chat_model(self.model_name)
        except ImportError as error:
            raise SystemExit(f"{error}") from error
