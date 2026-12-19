"""Scripted stand-ins for the model, so tests are repeatable and free."""

from checker.intake import ModelRequest, ModelResponse


class Scripted:
    """Returns a fixed answer (or raises it) and remembers what it was asked."""

    def __init__(self, response: ModelResponse | Exception) -> None:
        self.response = response
        self.requests: list[ModelRequest] = []

    def read(self, request: ModelRequest) -> ModelResponse:
        self.requests.append(request)
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


class ScriptedOcr:
    """Returns fixed text for every image and remembers what it was given."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.images: list[bytes] = []

    def read(self, image: bytes) -> str:
        self.images.append(image)
        return self.text
