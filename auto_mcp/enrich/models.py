from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel


def make_model(name: str) -> BaseChatModel:
    """
    Create a LangChain chat model.

    :param name: ``provider:model``, e.g. ``google_genai:gemini-3.5-flash-lite``.
    :returns: The chat model.
    :raises SystemExit: if a package needed for the provider is not installed.
    """
    try:
        return init_chat_model(name)
    except ImportError as error:
        raise SystemExit(f"{error}") from error
