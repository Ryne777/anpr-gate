import time


def wait_for_events(client, count=1, timeout=5.0):
    deadline = time.monotonic() + timeout
    last_count = 0
    while True:
        data = client.get("/api/events?limit=50").json()
        last_count = len(data)
        if last_count >= count:
            return data
        if time.monotonic() >= deadline:
            raise AssertionError(
                f"Ожидалось событий: {count}, получено: {last_count} "
                f"за {timeout} с"
            )
        time.sleep(0.05)
