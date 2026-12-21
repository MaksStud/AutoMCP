import logging
from typing import TYPE_CHECKING, TypeVar

from pydantic import BaseModel, ValidationError

if TYPE_CHECKING:
    from langchain_core.language_models import BaseChatModel

logger = logging.getLogger("auto_mcp")

AnswerT = TypeVar("AnswerT", bound=BaseModel)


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

    async def ask(self, schema: type[AnswerT], instructions: str, prompt: str) -> AnswerT | None:
        """
        Ask the model for one structured answer.

        :param schema: The Pydantic model the answer must fit.
        :param instructions: The system message: what the model is asked to do.
        :param prompt: The request itself.
        :returns: The answer, or ``None`` if the model gave none that fits ``schema``.
        """
        # Imported here: LangChain is the optional "llm" extra, and serving must work without it.
        from langchain_core.exceptions import OutputParserException
        from langchain_core.messages import HumanMessage, SystemMessage

        structured = self.model.with_structured_output(schema)
        messages = [SystemMessage(instructions), HumanMessage(prompt)]

        try:
            return await structured.ainvoke(messages)
        except (OutputParserException, ValidationError) as error:
            logger.warning("No valid %s from the model: %s", schema.__name__, error)
            return None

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
