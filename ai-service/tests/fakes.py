"""Shared test doubles."""

from pydantic import BaseModel


class ScriptedLLM:
    """Stands in for OllamaClient: returns pre-written answers in order and records what it was asked.

    Each answer is a dict (validated into the requested schema) or an exception to raise.
    """

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls: list[list[dict]] = []

    async def chat_json(self, component, messages, schema: type[BaseModel], temperature=0.2):
        self.calls.append(messages)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return schema.model_validate(answer)
