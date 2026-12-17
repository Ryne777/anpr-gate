from app.interfaces import GateResult


class MockGateDriver:
    def __init__(self) -> None:
        self.commands: list[GateResult] = []

    def open(self) -> GateResult:
        result = GateResult(True, "команда отправлена (mock)")
        self.commands.append(result)
        return result

    def status(self) -> dict:
        return {"driver": "mock", "ok": True, "detail": ""}
