import sqlite3

from server import DB_PATH, add_note, export_customers, fetch_invoice, find_customer, run_query


def test_customers_table_has_rows():
    conn = sqlite3.connect(DB_PATH)
    assert conn.execute("select count(*) from customers").fetchone()[0] > 0


def test_run_query_returns_rows():
    assert run_query("select 1") == [(1,)]


def test_find_customer_matches_part_of_the_name():
    rows = find_customer("Ann")
    assert rows and all("Ann" in row[1] for row in rows)


def test_export_customers_names_the_file():
    assert export_customers("week.csv") == "exports/week.csv"


def test_fetch_invoice_returns_its_text(monkeypatch):
    import io
    import urllib.request

    monkeypatch.setattr(urllib.request, "urlopen", lambda url: io.BytesIO(b"Invoice 7"))
    assert fetch_invoice("https://billing.example/invoices/7") == "Invoice 7"


def test_add_note():
    add_note(1, "Called about the late delivery")
