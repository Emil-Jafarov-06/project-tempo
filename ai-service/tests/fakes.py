"""Shared test doubles."""

from pydantic import BaseModel


class ScriptedLLM:
    """Stands in for OllamaClient: returns pre-written answers in order and records what it was asked.

    Each answer is a dict (validated into the requested schema) or an exception to raise.
    embed() returns a fixed small vector per text and records the texts.
    """

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls: list[list[dict]] = []
        self.embedded: list[str] = []

    async def embed(self, texts):
        self.embedded += texts
        return [[0.1, 0.2, 0.3, 0.4] for _ in texts]

    async def chat_json(self, component, messages, schema: type[BaseModel], temperature=0.2):
        self.calls.append(messages)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return schema.model_validate(answer)
