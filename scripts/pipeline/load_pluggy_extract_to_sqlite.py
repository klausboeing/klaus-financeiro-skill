#!/usr/bin/env python3
"""Load a Pluggy extraction folder into a local SQLite database.

The loader keeps current normalized tables for analysis and immutable
per-run snapshots/versions for audit and reprocessing.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import sqlite3
import sys
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import caminhos  # noqa: E402

ROOT = Path(caminhos.PIPELINE)
DEFAULT_DB = ROOT / "data" / "finance.db"
DEFAULT_EXTRACT_ROOT = ROOT / "data" / "pluggy_full_extract"


def now_iso() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def amount_cents(value: Any) -> int | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        decimal = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    return int((decimal * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def bool_int(value: Any) -> int:
    if isinstance(value, bool):
        return 1 if value else 0
    return 1 if str(value).strip().lower() in {"true", "1", "yes", "sim"} else 0


def stable_hash(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def latest_extract_dir(root: Path) -> Path:
    candidates = [path for path in root.iterdir() if path.is_dir()] if root.exists() else []
    if not candidates:
        raise FileNotFoundError(f"Nenhuma extração encontrada em {root}")
    return max(candidates, key=lambda path: path.name)


SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS sync_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source_dir TEXT NOT NULL,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  status TEXT NOT NULL,
  note TEXT
);

CREATE TABLE IF NOT EXISTS items (
  item_id TEXT PRIMARY KEY,
  item_id_masked TEXT,
  connector_id TEXT,
  connector_name TEXT,
  institution_url TEXT,
  status TEXT,
  execution_status TEXT,
  products TEXT,
  last_updated_at TEXT,
  last_seen_run_id INTEGER REFERENCES sync_runs(id)
);

CREATE TABLE IF NOT EXISTS accounts (
  account_id TEXT PRIMARY KEY,
  item_id TEXT NOT NULL REFERENCES items(item_id),
  account_name TEXT,
  type TEXT,
  subtype TEXT,
  balance_cents INTEGER,
  currency TEXT,
  number TEXT,
  has_bank_data INTEGER NOT NULL DEFAULT 0,
  has_credit_data INTEGER NOT NULL DEFAULT 0,
  last_seen_run_id INTEGER REFERENCES sync_runs(id)
);

CREATE TABLE IF NOT EXISTS account_balance_snapshots (
  run_id INTEGER NOT NULL REFERENCES sync_runs(id),
  account_id TEXT NOT NULL REFERENCES accounts(account_id),
  balance_cents INTEGER,
  currency TEXT,
  source TEXT NOT NULL,
  captured_at TEXT NOT NULL,
  PRIMARY KEY (run_id, account_id, source)
);

CREATE TABLE IF NOT EXISTS real_time_balance_attempts (
  run_id INTEGER NOT NULL REFERENCES sync_runs(id),
  account_id TEXT NOT NULL REFERENCES accounts(account_id),
  account_balance_cents INTEGER,
  real_time_balance_cents INTEGER,
  currency TEXT,
  status TEXT,
  fetched_at TEXT,
  PRIMARY KEY (run_id, account_id)
);

CREATE TABLE IF NOT EXISTS transactions (
  transaction_id TEXT PRIMARY KEY,
  item_id TEXT NOT NULL REFERENCES items(item_id),
  account_id TEXT NOT NULL REFERENCES accounts(account_id),
  account_name TEXT,
  account_type TEXT,
  date TEXT,
  description TEXT,
  amount_cents INTEGER,
  currency TEXT,
  status TEXT,
  category TEXT,
  bill_id TEXT,
  installment_number INTEGER,
  total_installments INTEGER,
  last_hash TEXT,
  first_seen_run_id INTEGER REFERENCES sync_runs(id),
  last_seen_run_id INTEGER REFERENCES sync_runs(id)
);

CREATE TABLE IF NOT EXISTS transaction_versions (
  run_id INTEGER NOT NULL REFERENCES sync_runs(id),
  transaction_id TEXT NOT NULL,
  row_hash TEXT NOT NULL,
  item_id TEXT,
  account_id TEXT,
  date TEXT,
  description TEXT,
  amount_cents INTEGER,
  status TEXT,
  category TEXT,
  bill_id TEXT,
  installment_number INTEGER,
  total_installments INTEGER,
  captured_at TEXT NOT NULL,
  PRIMARY KEY (run_id, transaction_id)
);

CREATE TABLE IF NOT EXISTS credit_card_bills (
  bill_id TEXT PRIMARY KEY,
  item_id TEXT NOT NULL REFERENCES items(item_id),
  account_id TEXT NOT NULL REFERENCES accounts(account_id),
  account_name TEXT,
  due_date TEXT,
  total_amount_cents INTEGER,
  minimum_payment_cents INTEGER,
  currency TEXT,
  allows_installments TEXT,
  status TEXT,
  last_hash TEXT,
  first_seen_run_id INTEGER REFERENCES sync_runs(id),
  last_seen_run_id INTEGER REFERENCES sync_runs(id)
);

CREATE TABLE IF NOT EXISTS credit_card_bill_versions (
  run_id INTEGER NOT NULL REFERENCES sync_runs(id),
  bill_id TEXT NOT NULL,
  row_hash TEXT NOT NULL,
  item_id TEXT,
  account_id TEXT,
  due_date TEXT,
  total_amount_cents INTEGER,
  minimum_payment_cents INTEGER,
  status TEXT,
  captured_at TEXT NOT NULL,
  PRIMARY KEY (run_id, bill_id)
);

CREATE TABLE IF NOT EXISTS loans (
  loan_id TEXT PRIMARY KEY,
  item_id TEXT NOT NULL REFERENCES items(item_id),
  type TEXT,
  subtype TEXT,
  name TEXT,
  amount_cents INTEGER,
  outstanding_balance_cents INTEGER,
  currency TEXT,
  last_seen_run_id INTEGER REFERENCES sync_runs(id)
);

CREATE TABLE IF NOT EXISTS investments (
  investment_id TEXT PRIMARY KEY,
  item_id TEXT NOT NULL REFERENCES items(item_id),
  name TEXT,
  type TEXT,
  subtype TEXT,
  balance_cents INTEGER,
  amount_cents INTEGER,
  amount_original_cents INTEGER,
  status TEXT,
  currency TEXT,
  last_seen_run_id INTEGER REFERENCES sync_runs(id)
);

CREATE TABLE IF NOT EXISTS investment_snapshots (
  run_id INTEGER NOT NULL REFERENCES sync_runs(id),
  investment_id TEXT NOT NULL REFERENCES investments(investment_id),
  balance_cents INTEGER,
  amount_cents INTEGER,
  amount_original_cents INTEGER,
  status TEXT,
  currency TEXT,
  captured_at TEXT NOT NULL,
  PRIMARY KEY (run_id, investment_id)
);

CREATE TABLE IF NOT EXISTS investment_transactions (
  transaction_id TEXT PRIMARY KEY,
  item_id TEXT NOT NULL REFERENCES items(item_id),
  investment_id TEXT NOT NULL REFERENCES investments(investment_id),
  date TEXT,
  description TEXT,
  amount_cents INTEGER,
  type TEXT,
  first_seen_run_id INTEGER REFERENCES sync_runs(id),
  last_seen_run_id INTEGER REFERENCES sync_runs(id)
);

CREATE TABLE IF NOT EXISTS endpoint_status (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id INTEGER NOT NULL REFERENCES sync_runs(id),
  item_id TEXT,
  account_id TEXT,
  endpoint TEXT,
  status TEXT,
  count INTEGER
);

CREATE TABLE IF NOT EXISTS raw_documents (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id INTEGER NOT NULL REFERENCES sync_runs(id),
  relative_path TEXT NOT NULL,
  document_type TEXT,
  item_id_masked TEXT,
  sha256 TEXT NOT NULL,
  json_text TEXT NOT NULL,
  captured_at TEXT NOT NULL,
  UNIQUE(run_id, relative_path)
);

CREATE INDEX IF NOT EXISTS idx_accounts_item ON accounts(item_id);
CREATE INDEX IF NOT EXISTS idx_transactions_date ON transactions(date);
CREATE INDEX IF NOT EXISTS idx_transactions_account_date ON transactions(account_id, date);
CREATE INDEX IF NOT EXISTS idx_transactions_category ON transactions(category);
CREATE INDEX IF NOT EXISTS idx_bills_account_due ON credit_card_bills(account_id, due_date);
CREATE INDEX IF NOT EXISTS idx_real_time_balance_status ON real_time_balance_attempts(run_id, status);
CREATE INDEX IF NOT EXISTS idx_endpoint_run ON endpoint_status(run_id, endpoint, status);
CREATE INDEX IF NOT EXISTS idx_raw_documents_run ON raw_documents(run_id, document_type);
"""


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def insert_run(conn: sqlite3.Connection, source_dir: Path) -> int:
    cur = conn.execute(
        "INSERT INTO sync_runs (source_dir, started_at, status) VALUES (?, ?, ?)",
        (str(source_dir), now_iso(), "RUNNING"),
    )
    return int(cur.lastrowid)


def finish_run(conn: sqlite3.Connection, run_id: int, status: str, note: str | None = None) -> None:
    conn.execute(
        "UPDATE sync_runs SET finished_at = ?, status = ?, note = ? WHERE id = ?",
        (now_iso(), status, note, run_id),
    )


def upsert_items(conn: sqlite3.Connection, run_id: int, rows: list[dict[str, str]]) -> None:
    for row in rows:
        conn.execute(
            """
            INSERT INTO items (
              item_id, item_id_masked, connector_id, connector_name, institution_url,
              status, execution_status, products, last_updated_at, last_seen_run_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(item_id) DO UPDATE SET
              item_id_masked = excluded.item_id_masked,
              connector_id = excluded.connector_id,
              connector_name = excluded.connector_name,
              institution_url = excluded.institution_url,
              status = excluded.status,
              execution_status = excluded.execution_status,
              products = excluded.products,
              last_updated_at = excluded.last_updated_at,
              last_seen_run_id = excluded.last_seen_run_id
            """,
            (
                row.get("item_id"),
                row.get("item_id_masked"),
                row.get("connector_id"),
                row.get("connector_name"),
                row.get("institution_url"),
                row.get("status"),
                row.get("execution_status"),
                row.get("products"),
                row.get("last_updated_at"),
                run_id,
            ),
        )


def upsert_accounts(conn: sqlite3.Connection, run_id: int, rows: list[dict[str, str]]) -> None:
    captured_at = now_iso()
    for row in rows:
        balance = amount_cents(row.get("balance"))
        conn.execute(
            """
            INSERT INTO accounts (
              account_id, item_id, account_name, type, subtype, balance_cents, currency,
              number, has_bank_data, has_credit_data, last_seen_run_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(account_id) DO UPDATE SET
              item_id = excluded.item_id,
              account_name = excluded.account_name,
              type = excluded.type,
              subtype = excluded.subtype,
              balance_cents = excluded.balance_cents,
              currency = excluded.currency,
              number = excluded.number,
              has_bank_data = excluded.has_bank_data,
              has_credit_data = excluded.has_credit_data,
              last_seen_run_id = excluded.last_seen_run_id
            """,
            (
                row.get("account_id"),
                row.get("item_id"),
                row.get("account_name"),
                row.get("type"),
                row.get("subtype"),
                balance,
                row.get("currency"),
                row.get("number"),
                bool_int(row.get("has_bank_data")),
                bool_int(row.get("has_credit_data")),
                run_id,
            ),
        )
        conn.execute(
            """
            INSERT OR REPLACE INTO account_balance_snapshots (
              run_id, account_id, balance_cents, currency, source, captured_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (run_id, row.get("account_id"), balance, row.get("currency"), "accounts_export", captured_at),
        )


def nullable_int(value: str | None) -> int | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        return int(str(value))
    except ValueError:
        return None


def upsert_transactions(conn: sqlite3.Connection, run_id: int, rows: list[dict[str, str]]) -> None:
    captured_at = now_iso()
    for row in rows:
        tx_id = row.get("transaction_id")
        if not tx_id:
            continue
        normalized = {
            "item_id": row.get("item_id"),
            "account_id": row.get("account_id"),
            "account_name": row.get("account_name"),
            "account_type": row.get("account_type"),
            "date": row.get("date"),
            "description": row.get("description"),
            "amount_cents": amount_cents(row.get("amount")),
            "currency": row.get("currency"),
            "status": row.get("status"),
            "category": row.get("category"),
            "bill_id": row.get("bill_id"),
            "installment_number": nullable_int(row.get("installment_number")),
            "total_installments": nullable_int(row.get("total_installments")),
        }
        row_hash = stable_hash(normalized)
        existing = conn.execute("SELECT first_seen_run_id FROM transactions WHERE transaction_id = ?", (tx_id,)).fetchone()
        first_seen = existing["first_seen_run_id"] if existing else run_id
        conn.execute(
            """
            INSERT INTO transactions (
              transaction_id, item_id, account_id, account_name, account_type, date,
              description, amount_cents, currency, status, category, bill_id,
              installment_number, total_installments, last_hash, first_seen_run_id, last_seen_run_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(transaction_id) DO UPDATE SET
              item_id = excluded.item_id,
              account_id = excluded.account_id,
              account_name = excluded.account_name,
              account_type = excluded.account_type,
              date = excluded.date,
              description = excluded.description,
              amount_cents = excluded.amount_cents,
              currency = excluded.currency,
              status = excluded.status,
              category = excluded.category,
              bill_id = excluded.bill_id,
              installment_number = excluded.installment_number,
              total_installments = excluded.total_installments,
              last_hash = excluded.last_hash,
              last_seen_run_id = excluded.last_seen_run_id
            """,
            (
                tx_id,
                normalized["item_id"],
                normalized["account_id"],
                normalized["account_name"],
                normalized["account_type"],
                normalized["date"],
                normalized["description"],
                normalized["amount_cents"],
                normalized["currency"],
                normalized["status"],
                normalized["category"],
                normalized["bill_id"],
                normalized["installment_number"],
                normalized["total_installments"],
                row_hash,
                first_seen,
                run_id,
            ),
        )
        conn.execute(
            """
            INSERT OR REPLACE INTO transaction_versions (
              run_id, transaction_id, row_hash, item_id, account_id, date, description,
              amount_cents, status, category, bill_id, installment_number,
              total_installments, captured_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                tx_id,
                row_hash,
                normalized["item_id"],
                normalized["account_id"],
                normalized["date"],
                normalized["description"],
                normalized["amount_cents"],
                normalized["status"],
                normalized["category"],
                normalized["bill_id"],
                normalized["installment_number"],
                normalized["total_installments"],
                captured_at,
            ),
        )


def upsert_bills(conn: sqlite3.Connection, run_id: int, rows: list[dict[str, str]]) -> None:
    captured_at = now_iso()
    for row in rows:
        bill_id = row.get("bill_id")
        if not bill_id:
            continue
        normalized = {
            "item_id": row.get("item_id"),
            "account_id": row.get("account_id"),
            "account_name": row.get("account_name"),
            "due_date": row.get("due_date"),
            "total_amount_cents": amount_cents(row.get("total_amount")),
            "minimum_payment_cents": amount_cents(row.get("minimum_payment")),
            "currency": row.get("currency"),
            "allows_installments": row.get("allows_installments"),
            "status": row.get("status"),
        }
        row_hash = stable_hash(normalized)
        existing = conn.execute("SELECT first_seen_run_id FROM credit_card_bills WHERE bill_id = ?", (bill_id,)).fetchone()
        first_seen = existing["first_seen_run_id"] if existing else run_id
        conn.execute(
            """
            INSERT INTO credit_card_bills (
              bill_id, item_id, account_id, account_name, due_date, total_amount_cents,
              minimum_payment_cents, currency, allows_installments, status, last_hash,
              first_seen_run_id, last_seen_run_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(bill_id) DO UPDATE SET
              item_id = excluded.item_id,
              account_id = excluded.account_id,
              account_name = excluded.account_name,
              due_date = excluded.due_date,
              total_amount_cents = excluded.total_amount_cents,
              minimum_payment_cents = excluded.minimum_payment_cents,
              currency = excluded.currency,
              allows_installments = excluded.allows_installments,
              status = excluded.status,
              last_hash = excluded.last_hash,
              last_seen_run_id = excluded.last_seen_run_id
            """,
            (
                bill_id,
                normalized["item_id"],
                normalized["account_id"],
                normalized["account_name"],
                normalized["due_date"],
                normalized["total_amount_cents"],
                normalized["minimum_payment_cents"],
                normalized["currency"],
                normalized["allows_installments"],
                normalized["status"],
                row_hash,
                first_seen,
                run_id,
            ),
        )
        conn.execute(
            """
            INSERT OR REPLACE INTO credit_card_bill_versions (
              run_id, bill_id, row_hash, item_id, account_id, due_date, total_amount_cents,
              minimum_payment_cents, status, captured_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                bill_id,
                row_hash,
                normalized["item_id"],
                normalized["account_id"],
                normalized["due_date"],
                normalized["total_amount_cents"],
                normalized["minimum_payment_cents"],
                normalized["status"],
                captured_at,
            ),
        )


def upsert_loans(conn: sqlite3.Connection, run_id: int, rows: list[dict[str, str]]) -> None:
    for row in rows:
        loan_id = row.get("loan_id")
        if not loan_id:
            continue
        conn.execute(
            """
            INSERT INTO loans (
              loan_id, item_id, type, subtype, name, amount_cents,
              outstanding_balance_cents, currency, last_seen_run_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(loan_id) DO UPDATE SET
              item_id = excluded.item_id,
              type = excluded.type,
              subtype = excluded.subtype,
              name = excluded.name,
              amount_cents = excluded.amount_cents,
              outstanding_balance_cents = excluded.outstanding_balance_cents,
              currency = excluded.currency,
              last_seen_run_id = excluded.last_seen_run_id
            """,
            (
                loan_id,
                row.get("item_id"),
                row.get("type"),
                row.get("subtype"),
                row.get("name"),
                amount_cents(row.get("amount")),
                amount_cents(row.get("outstanding_balance")),
                row.get("currency"),
                run_id,
            ),
        )


def upsert_investments(conn: sqlite3.Connection, run_id: int, rows: list[dict[str, str]]) -> None:
    captured_at = now_iso()
    for row in rows:
        investment_id = row.get("investment_id")
        if not investment_id:
            continue
        balance = amount_cents(row.get("balance"))
        amount = amount_cents(row.get("amount"))
        amount_original = amount_cents(row.get("amount_original"))
        conn.execute(
            """
            INSERT INTO investments (
              investment_id, item_id, name, type, subtype, balance_cents, amount_cents,
              amount_original_cents, status, currency, last_seen_run_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(investment_id) DO UPDATE SET
              item_id = excluded.item_id,
              name = excluded.name,
              type = excluded.type,
              subtype = excluded.subtype,
              balance_cents = excluded.balance_cents,
              amount_cents = excluded.amount_cents,
              amount_original_cents = excluded.amount_original_cents,
              status = excluded.status,
              currency = excluded.currency,
              last_seen_run_id = excluded.last_seen_run_id
            """,
            (
                investment_id,
                row.get("item_id"),
                row.get("name"),
                row.get("type"),
                row.get("subtype"),
                balance,
                amount,
                amount_original,
                row.get("status"),
                row.get("currency"),
                run_id,
            ),
        )
        conn.execute(
            """
            INSERT OR REPLACE INTO investment_snapshots (
              run_id, investment_id, balance_cents, amount_cents, amount_original_cents,
              status, currency, captured_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (run_id, investment_id, balance, amount, amount_original, row.get("status"), row.get("currency"), captured_at),
        )


def upsert_investment_transactions(conn: sqlite3.Connection, run_id: int, rows: list[dict[str, str]]) -> None:
    for row in rows:
        tx_id = row.get("transaction_id")
        if not tx_id:
            continue
        existing = conn.execute(
            "SELECT first_seen_run_id FROM investment_transactions WHERE transaction_id = ?",
            (tx_id,),
        ).fetchone()
        first_seen = existing["first_seen_run_id"] if existing else run_id
        conn.execute(
            """
            INSERT INTO investment_transactions (
              transaction_id, item_id, investment_id, date, description, amount_cents,
              type, first_seen_run_id, last_seen_run_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(transaction_id) DO UPDATE SET
              item_id = excluded.item_id,
              investment_id = excluded.investment_id,
              date = excluded.date,
              description = excluded.description,
              amount_cents = excluded.amount_cents,
              type = excluded.type,
              last_seen_run_id = excluded.last_seen_run_id
            """,
            (
                tx_id,
                row.get("item_id"),
                row.get("investment_id"),
                row.get("date"),
                row.get("description"),
                amount_cents(row.get("amount")),
                row.get("type"),
                first_seen,
                run_id,
            ),
        )


def insert_endpoint_status(conn: sqlite3.Connection, run_id: int, rows: list[dict[str, str]]) -> None:
    for row in rows:
        conn.execute(
            """
            INSERT INTO endpoint_status (run_id, item_id, account_id, endpoint, status, count)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                row.get("item_id"),
                row.get("account_id"),
                row.get("endpoint"),
                row.get("status"),
                nullable_int(row.get("count")) or 0,
            ),
        )


def insert_real_time_balance_attempts(conn: sqlite3.Connection, run_id: int, rows: list[dict[str, str]]) -> None:
    for row in rows:
        account_id = row.get("account_id")
        if not account_id:
            continue
        conn.execute(
            """
            INSERT OR REPLACE INTO real_time_balance_attempts (
              run_id, account_id, account_balance_cents, real_time_balance_cents,
              currency, status, fetched_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                account_id,
                amount_cents(row.get("account_balance_exported")),
                amount_cents(row.get("real_time_balance")),
                row.get("currency"),
                row.get("status"),
                row.get("fetched_at"),
            ),
        )


def insert_raw_documents(conn: sqlite3.Connection, run_id: int, extract_dir: Path) -> int:
    captured_at = now_iso()
    count = 0
    for path in sorted(extract_dir.rglob("*.json")):
        text = path.read_text(encoding="utf-8")
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        relative = path.relative_to(extract_dir).as_posix()
        parts = path.relative_to(extract_dir).parts
        item_id_masked = parts[0] if parts else ""
        document_type = parts[1] if len(parts) > 2 else path.stem
        conn.execute(
            """
            INSERT OR REPLACE INTO raw_documents (
              run_id, relative_path, document_type, item_id_masked, sha256, json_text, captured_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (run_id, relative, document_type, item_id_masked, digest, text, captured_at),
        )
        count += 1
    return count


def load_extract(conn: sqlite3.Connection, extract_dir: Path) -> dict[str, int]:
    run_id = insert_run(conn, extract_dir)
    stats: dict[str, int] = {"run_id": run_id}
    try:
        items = read_csv(extract_dir / "items_inventory.csv")
        accounts = read_csv(extract_dir / "accounts.csv")
        transactions = read_csv(extract_dir / "transactions_12m.csv")
        bills = read_csv(extract_dir / "credit_card_bills.csv")
        loans = read_csv(extract_dir / "loans.csv")
        investments = read_csv(extract_dir / "investments.csv")
        investment_transactions = read_csv(extract_dir / "investment_transactions_12m.csv")
        endpoints = read_csv(extract_dir / "endpoint_availability.csv")
        real_time_balances = read_csv(extract_dir / "real_time_balances.csv")

        with conn:
            upsert_items(conn, run_id, items)
            upsert_accounts(conn, run_id, accounts)
            upsert_transactions(conn, run_id, transactions)
            upsert_bills(conn, run_id, bills)
            upsert_loans(conn, run_id, loans)
            upsert_investments(conn, run_id, investments)
            upsert_investment_transactions(conn, run_id, investment_transactions)
            insert_endpoint_status(conn, run_id, endpoints)
            insert_real_time_balance_attempts(conn, run_id, real_time_balances)
            raw_count = insert_raw_documents(conn, run_id, extract_dir)
            finish_run(conn, run_id, "SUCCESS")

        stats.update(
            {
                "items": len(items),
                "accounts": len(accounts),
                "transactions": len(transactions),
                "bills": len(bills),
                "loans": len(loans),
                "investments": len(investments),
                "investment_transactions": len(investment_transactions),
                "endpoint_status": len(endpoints),
                "real_time_balance_attempts": len(real_time_balances),
                "raw_documents": raw_count,
            }
        )
        return stats
    except Exception as exc:
        with conn:
            finish_run(conn, run_id, "FAILED", str(exc))
        raise


def table_counts(conn: sqlite3.Connection) -> list[tuple[str, int]]:
    tables = [
        "sync_runs",
        "items",
        "accounts",
        "account_balance_snapshots",
        "real_time_balance_attempts",
        "transactions",
        "transaction_versions",
        "credit_card_bills",
        "credit_card_bill_versions",
        "loans",
        "investments",
        "investment_snapshots",
        "investment_transactions",
        "endpoint_status",
        "raw_documents",
    ]
    rows: list[tuple[str, int]] = []
    for table in tables:
        count = conn.execute(f"SELECT COUNT(*) AS count FROM {table}").fetchone()["count"]
        rows.append((table, int(count)))
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Load Pluggy extraction into SQLite.")
    parser.add_argument("--extract-dir", type=Path, help="Extraction folder. Defaults to latest data/pluggy_full_extract/*.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help=f"SQLite database path. Default: {DEFAULT_DB}")
    args = parser.parse_args()

    extract_dir = args.extract_dir or latest_extract_dir(DEFAULT_EXTRACT_ROOT)
    if not extract_dir.exists():
        parser.error(f"Extraction folder not found: {extract_dir}")

    conn = connect(args.db)
    stats = load_extract(conn, extract_dir)
    print(f"Banco SQLite: {args.db}")
    print(f"Extração carregada: {extract_dir}")
    print(f"Run ID: {stats['run_id']}")
    for key, value in stats.items():
        if key != "run_id":
            print(f"{key}: {value}")
    print("Contagens atuais:")
    for table, count in table_counts(conn):
        print(f"  {table}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
