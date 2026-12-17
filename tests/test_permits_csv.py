def upload(client, data: bytes, name="permits.csv"):
    return client.post("/api/permits/import", files={"file": (name, data, "text/csv")})

def test_import_utf8_with_header(client):
    data = "номер,с,по,примечание\nА123ВС77,,,\nB456CD77,2026-01-01,2026-12-31,гость\n".encode("utf-8")
    r = upload(client, data)
    assert r.status_code == 200
    assert r.json() == {"added": 2, "duplicates": 0, "errors": []}

def test_import_counts_duplicates(client):
    data = "A123BC77,,\nа123вс77,,\n".encode("utf-8")
    r = upload(client, data)
    assert r.json()["added"] == 1
    assert r.json()["duplicates"] == 1

def test_import_reports_bad_date_line(client):
    data = "A123BC77,01.13.2026,,\n".encode("utf-8")
    r = upload(client, data)
    assert r.json()["added"] == 0
    assert r.json()["errors"][0]["line"] == 1

def test_import_cp1251_and_bom(client):
    data = "номер,с,по,примечание\nА123ВС77,,,гость\n".encode("cp1251")
    assert upload(client, data).json()["added"] == 1
    bom = "\ufeffA999AA99,,,\n".encode("utf-8")
    assert upload(client, bom).json()["added"] == 1


def test_import_requires_auth(client_anon):
    r = upload(client_anon, b"A123BC77,,,\n")
    assert r.status_code == 401


def test_import_line_numbers_include_header_and_blank_lines(client):
    data = (
        "номер,с,по,примечание\n"
        "\n"
        "A123BC77,bad,,\n"
        "\n"
        "B456CD77,01.13.2026,,\n"
    ).encode("utf-8")
    r = upload(client, data)
    assert r.status_code == 200
    body = r.json()
    assert body["added"] == 0
    assert body["duplicates"] == 0
    assert [e["line"] for e in body["errors"]] == [3, 5]
    assert all(e["message"] for e in body["errors"])


def test_import_row_errors_and_duplicates(client):
    client.app.state.permits.create("C333CC33")
    data = (
        ",,,\n"
        " --- ,,,\n"
        "A111AA11,2026-12-31,2026-01-01,реверс\n"
        "B222BB22,,,\n"
        "b222bb22,,,\n"
        "C333CC33,,,\n"
    ).encode("utf-8")
    r = upload(client, data)
    assert r.status_code == 200
    body = r.json()
    assert body["added"] == 1
    assert body["duplicates"] == 2
    assert [e["line"] for e in body["errors"]] == [1, 2, 3]
    assert all(e["message"] for e in body["errors"])


def test_import_parses_dates_note_and_extra_cells(client):
    data = (
        "A123BC77,2026-01-01,31.12.2026,  гость  \n"
        "B456CD77,,,   \n"
        "C789EE77\n"
        "D111DD11,,,примечание,лишнее\n"
    ).encode("utf-8")
    r = upload(client, data)
    assert r.status_code == 200
    assert r.json() == {"added": 4, "duplicates": 0, "errors": []}
    permits = {p["plate_normalized"]: p for p in client.get("/api/permits").json()}
    assert permits["A123BC77"]["valid_from"] == "2026-01-01"
    assert permits["A123BC77"]["valid_until"] == "2026-12-31"
    assert permits["A123BC77"]["note"] == "гость"
    assert permits["B456CD77"]["valid_from"] is None
    assert permits["B456CD77"]["valid_until"] is None
    assert permits["B456CD77"]["note"] is None
    assert permits["C789EE77"]["valid_from"] is None
    assert permits["C789EE77"]["valid_until"] is None
    assert permits["C789EE77"]["note"] is None
    assert permits["D111DD11"]["note"] == "примечание"


def test_import_recognizes_header_variants(client):
    first = upload(client, "plate,from,to,note\nA123BC77,,,\n".encode("utf-8"))
    assert first.json()["added"] == 1
    second = upload(client, " NUMBER ,с,по,примечание\nB456CD77,,,\n".encode("utf-8"))
    assert second.json()["added"] == 1
    third = upload(client, "C789EE77,,,\n".encode("utf-8"))
    assert third.json()["added"] == 1


def test_import_csv_service_returns_report(client):
    from app.services.permits import CsvRowError, ImportReport

    report = client.app.state.permits.import_csv(
        "A123BC77,,,\nA123BC77,,,\nA123BC77,bad,,\n".encode("utf-8")
    )
    assert isinstance(report, ImportReport)
    assert report.added == 1
    assert report.duplicates == 1
    assert len(report.errors) == 1
    assert isinstance(report.errors[0], CsvRowError)
    assert report.errors[0].line == 3
    assert report.errors[0].message
