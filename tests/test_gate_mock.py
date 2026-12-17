from app.adapters.gate_mock import MockGateDriver
from app.interfaces import GateDriver, GateResult


def test_open_returns_success_result_and_records_command():
    driver = MockGateDriver()

    result = driver.open()

    assert result == GateResult(ok=True, detail="команда отправлена (mock)")
    assert driver.commands == [result]


def test_open_accumulates_commands():
    driver = MockGateDriver()

    first = driver.open()
    second = driver.open()

    assert len(driver.commands) == 2
    assert driver.commands == [first, second]
    assert all(
        command == GateResult(ok=True, detail="команда отправлена (mock)")
        for command in driver.commands
    )


def test_status_payload_and_gate_driver_protocol():
    driver = MockGateDriver()

    assert driver.status() == {"driver": "mock", "ok": True, "detail": ""}
    assert isinstance(driver, GateDriver)
