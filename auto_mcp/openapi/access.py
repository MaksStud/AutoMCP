from enum import Enum


class Access(str, Enum):
    """What a tool does to the data, from the least to the most dangerous."""

    READ = "read"
    WRITE = "write"
    DESTRUCTIVE = "destructive"

    @classmethod
    def of_method(cls, method: str) -> "Access":
        """
        Judge a tool by its HTTP method alone.

        :param method: The lower-case method.
        :returns: The level; every method but ``get`` and ``post`` may overwrite or delete data.
        """
        return {"get": cls.READ, "post": cls.WRITE}.get(method, cls.DESTRUCTIVE)

    @classmethod
    def strictest(cls, levels: list["Access"]) -> "Access":
        """
        Pick the most dangerous level.

        :param levels: At least one level.
        :returns: The most dangerous of them.
        """
        return max(levels, key=list(cls).index)
