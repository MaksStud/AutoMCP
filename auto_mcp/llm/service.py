import logging
import os
from typing import TypeVar

from langchain.chat_models import init_chat_model
from langchain_core.exceptions import OutputParserException
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, ValidationError

from auto_mcp.constants import DEFAULT_LLM_MODEL, LLM_API_KEY_VARIABLE, LLM_MODEL_VARIABLE

logger = logging.getLogger("auto_mcp")

AnswerT = TypeVar("AnswerT", bound=BaseModel)


class LLMService:
    """The chat model that every LLM feature of the server talks to."""

    def __init__(self, model_name: str | None = None, model: BaseChatModel | None = None) -> None:
        """
        :param model_name: LangChain model as ``provider:model``, e.g. ``openai:gpt-5``; ``None`` to take it from
            the ``LLM_MODEL`` environment variable, or ``DEFAULT_LLM_MODEL``.
        :param model: A ready chat model to use instead of creating one from ``model_name``.
        """
        self._model_name = model_name
        self._model = model

    @property
    def model_name(self) -> str:
        """
        The model to use, looked up late so that ``.env`` is already loaded.

        :returns: The model as ``provider:model``.
        """
        return self._model_name or os.environ.get(LLM_MODEL_VARIABLE) or DEFAULT_LLM_MODEL

    @property
    def model(self) -> BaseChatModel:
        """
        The chat model, created on first use.

        :returns: The chat model.
        :raises SystemExit: if the provider's package is not installed.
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
        structured = self.model.with_structured_output(schema)
        messages = [SystemMessage(instructions), HumanMessage(prompt)]

        try:
            return await structured.ainvoke(messages)
        except (OutputParserException, ValidationError) as error:
            logger.warning("No valid %s from the model: %s", schema.__name__, error)
            return None

    def _create_model(self) -> BaseChatModel:
        """
        Create the chat model named by ``model_name``.

        :returns: The chat model.
        :raises SystemExit: if the provider's package, e.g. ``langchain-google-genai``, is not installed.
        """
        try:
            return init_chat_model(self.model_name, **self._key_options())
        except ImportError as error:
            raise SystemExit(f"{error}") from error

    def _key_options(self) -> dict[str, str]:
        """
        Take the API key from ``LLM_API_KEY``.

        The key belongs to the provider of ``LLM_MODEL``, so it is never sent to another one.

        :returns: ``api_key`` for the chat model; empty to let the provider's package find its own variable.
        """
        api_key = os.environ.get(LLM_API_KEY_VARIABLE)
        configured = os.environ.get(LLM_MODEL_VARIABLE) or self.model_name
        same_provider = configured.split(":")[0] == self.model_name.split(":")[0]

        return {"api_key": api_key} if api_key and same_provider else {}
