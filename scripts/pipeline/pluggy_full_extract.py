#!/usr/bin/env python3
"""Extract available Pluggy data for configured items.

Reads credentials and item IDs from .env. Secrets are never printed.
The raw output folder contains sensitive financial data.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any


API_BASE = "https://api.pluggy.ai"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import caminhos  # noqa: E402

ROOT = Path(caminhos.PIPELINE)
DATA_DIR = ROOT / "data"
REPORTS_DIR = ROOT / "reports"


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if not path.exists():
        return env
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip('"').strip("'")
    return env


def get_credential(env: dict[str, str], *names: str) -> str | None:
    for name in names:
        value = env.get(name) or os.environ.get(name)
        if value:
            return value
    return None


def parse_item_ids(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [part.strip() for part in re.split(r"[,;\s]+", raw) if part.strip()]


def mask_id(value: str | None) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}...{value[-4:]}"


def money(value: Any) -> Decimal:
    if value is None:
        return Decimal("0")
    if isinstance(value, dict):
        value = value.get("amount")
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return Decimal("0")


def brl(value: Decimal) -> str:
    sign = "-" if value < 0 else ""
    cents = abs(value).quantize(Decimal("0.01"))
    text = f"{cents:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{sign}R$ {text}"


def parse_date(value: str | None) -> dt.date | None:
    if not value:
        return None
    text = value.replace("Z", "+00:00")
    try:
        return dt.datetime.fromisoformat(text).date()
    except ValueError:
        try:
            return dt.date.fromisoformat(value[:10])
        except ValueError:
            return None


def extract_after_cursor(value: Any) -> str | None:
    if not value or not isinstance(value, str):
        return None
    if value.startswith("?") or "?" in value:
        parsed = urllib.parse.urlparse(value)
        query = urllib.parse.parse_qs(parsed.query or value.lstrip("?"))
        values = query.get("after")
        return values[0] if values else None
    return value


def result_list(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, dict):
        results = data.get("results")
        if isinstance(results, list):
            return [row for row in results if isinstance(row, dict)]
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    return []


class PluggyError(RuntimeError):
    def __init__(self, status: int, method: str, path: str, detail: str) -> None:
        super().__init__(f"Pluggy HTTP {status} on {method} {path}: {detail}")
        self.status = status
        self.method = method
        self.path = path
        self.detail = detail


class PluggyClient:
    def __init__(self, client_id: str, client_secret: str) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.api_key: str | None = None

    def authenticate(self) -> None:
        data = self.request(
            "POST",
            "/auth",
            body={"clientId": self.client_id, "clientSecret": self.client_secret},
            auth=False,
        )
        api_key = data.get("apiKey")
        if not api_key:
            raise RuntimeError("Pluggy did not return apiKey.")
        self.api_key = api_key

    def request(
        self,
        method: str,
        path: str,
        *,
        query: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
        auth: bool = True,
    ) -> dict[str, Any]:
        url = API_BASE + path
        if query:
            filtered = {k: v for k, v in query.items() if v is not None and v != ""}
            if filtered:
                url += "?" + urllib.parse.urlencode(filtered, doseq=True)
        headers = {"Accept": "application/json"}
        payload = None
        if body is not None:
            payload = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if auth:
            if not self.api_key:
                raise RuntimeError("Client is not authenticated.")
            headers["X-API-KEY"] = self.api_key
        request = urllib.request.Request(url, data=payload, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                if response.status == 204:
                    return {}
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            raise PluggyError(exc.code, method, path, detail) from exc

    def optional(
        self,
        method: str,
        path: str,
        *,
        query: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        try:
            return self.request(method, path, query=query), "OK"
        except PluggyError as exc:
            if exc.status in {400, 403, 404, 409}:
                return None, f"HTTP_{exc.status}"
            raise

    def paged_get(
        self,
        path: str,
        *,
        query: dict[str, Any] | None = None,
        cursor: bool = False,
        page_size: int = 500,
    ) -> tuple[list[dict[str, Any]], str]:
        rows: list[dict[str, Any]] = []
        status = "OK"
        if cursor:
            after: str | None = None
            while True:
                page_query = dict(query or {})
                page_query["after"] = after
                data, page_status = self.optional("GET", path, query=page_query)
                if page_status != "OK" or data is None:
                    return rows, page_status
                rows.extend(result_list(data))
                after = extract_after_cursor(data.get("next")) or data.get("nextCursor")
                if not after:
                    break
                time.sleep(0.1)
            return rows, status

        page = 1
        while True:
            page_query = dict(query or {})
            page_query["page"] = page
            page_query["pageSize"] = page_size
            data, page_status = self.optional("GET", path, query=page_query)
            if page_status != "OK" or data is None:
                return rows, page_status
            page_rows = result_list(data)
            rows.extend(page_rows)
            total_pages = data.get("totalPages") if isinstance(data, dict) else None
            if total_pages and page < int(total_pages):
                page += 1
                time.sleep(0.1)
                continue
            if len(page_rows) >= page_size:
                page += 1
                time.sleep(0.1)
                continue
            break
        return rows, status


def safe_name(value: str) -> str:
    text = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    return text.strip("_")[:80] or "sem_nome"


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def get_name(account: dict[str, Any]) -> str:
    return str(account.get("marketingName") or account.get("name") or account.get("id") or "")


def summarize_item(item: dict[str, Any] | None, connector: dict[str, Any] | None, item_id: str) -> dict[str, str]:
    connector_data = connector or {}
    item_data = item or {}
    return {
        "item_id": item_id,
        "item_id_masked": mask_id(item_id),
        "connector_id": str(item_data.get("connector", {}).get("id") or item_data.get("connectorId") or connector_data.get("id") or ""),
        "connector_name": str(
            item_data.get("connector", {}).get("name")
            or connector_data.get("name")
            or item_data.get("connectorName")
            or "Conector sem nome"
        ),
        "institution_url": str(connector_data.get("institutionUrl") or connector_data.get("imageUrl") or ""),
        "status": str(item_data.get("status") or ""),
        "execution_status": str(item_data.get("executionStatus") or ""),
        "products": ", ".join(item_data.get("products") or connector_data.get("products") or []),
        "last_updated_at": str(item_data.get("updatedAt") or item_data.get("lastUpdatedAt") or ""),
    }


def extract(args: argparse.Namespace) -> int:
    env = load_env(ROOT / ".env")
    client_id = get_credential(env, "PLUGGY_CLIENT_ID", "CLIENT_ID", "client_id")
    client_secret = get_credential(
        env,
        "PLUGGY_CLIENT_SECRET",
        "CLIENT_SECRET",
        "client_secret",
        "secret_id",
        "secreat_id",
    )
    item_ids = args.item_id or parse_item_ids(
        get_credential(
            env,
            "PLUGGY_ITEM_IDS",
            "PLUGGY_ITEMS_ID",
            "ITEM_IDS",
            "ITEMS_ID",
            "item_ids",
            "items_id",
            "item_id",
        )
    )
    if not client_id or not client_secret:
        print("Credenciais não encontradas no .env.", file=sys.stderr)
        return 2
    if not item_ids:
        print("Nenhum item_id encontrado no .env.", file=sys.stderr)
        return 2

    today = dt.date.today()
    date_from = (today - dt.timedelta(days=365)).isoformat()
    date_to = today.isoformat()
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    raw_root = DATA_DIR / "pluggy_full_extract" / stamp
    raw_root.mkdir(parents=True, exist_ok=True)

    client = PluggyClient(client_id, client_secret)
    client.authenticate()

    item_rows: list[dict[str, Any]] = []
    account_rows: list[dict[str, Any]] = []
    endpoint_rows: list[dict[str, Any]] = []
    transaction_rows: list[dict[str, Any]] = []
    bill_rows: list[dict[str, Any]] = []
    loan_rows: list[dict[str, Any]] = []
    investment_rows: list[dict[str, Any]] = []
    investment_tx_rows: list[dict[str, Any]] = []

    for item_id in item_ids:
        print(f"Consultando item {mask_id(item_id)}...")
        item_dir = raw_root / mask_id(item_id)
        item_data, item_status = client.optional("GET", f"/items/{item_id}")
        if item_data is not None:
            write_json(item_dir / "item.json", item_data)
        endpoint_rows.append({"item_id": item_id, "endpoint": "items.retrieve", "status": item_status, "count": 1 if item_data else 0})

        connector_id = None
        if item_data:
            connector_id = (
                item_data.get("connector", {}).get("id")
                or item_data.get("connectorId")
            )
        connector_data = None
        connector_status = "SKIPPED"
        if connector_id:
            connector_data, connector_status = client.optional("GET", f"/connectors/{connector_id}")
            if connector_data is not None:
                write_json(item_dir / "connector.json", connector_data)
        endpoint_rows.append({"item_id": item_id, "endpoint": "connectors.retrieve", "status": connector_status, "count": 1 if connector_data else 0})
        item_rows.append(summarize_item(item_data, connector_data, item_id))

        consents, consent_status = client.optional("GET", "/consents", query={"itemId": item_id})
        if consents is not None:
            write_json(item_dir / "consents.json", consents)
        endpoint_rows.append({"item_id": item_id, "endpoint": "consents.list", "status": consent_status, "count": len(result_list(consents)) if consents else 0})

        identity, identity_status = client.optional("GET", "/identity", query={"itemId": item_id})
        if identity is not None:
            write_json(item_dir / "identity.json", identity)
        endpoint_rows.append({"item_id": item_id, "endpoint": "identity.find_by_item", "status": identity_status, "count": 1 if identity else 0})

        accounts_data, accounts_status = client.optional("GET", "/accounts", query={"itemId": item_id})
        accounts = result_list(accounts_data)
        write_json(item_dir / "accounts.json", accounts_data or {"results": []})
        endpoint_rows.append({"item_id": item_id, "endpoint": "accounts.list", "status": accounts_status, "count": len(accounts)})

        for account in accounts:
            account_id = str(account.get("id") or "")
            if not account_id:
                continue
            account_name = get_name(account)
            account_rows.append(
                {
                    "item_id": item_id,
                    "account_id": account_id,
                    "account_name": account_name,
                    "type": account.get("type") or "",
                    "subtype": account.get("subtype") or "",
                    "balance": str(money(account.get("balance"))),
                    "currency": account.get("currencyCode") or "",
                    "number": account.get("number") or "",
                    "has_bank_data": bool(account.get("bankData")),
                    "has_credit_data": bool(account.get("creditData")),
                }
            )

            account_detail, account_detail_status = client.optional("GET", f"/accounts/{account_id}")
            if account_detail is not None:
                write_json(item_dir / "accounts" / f"{safe_name(account_name)}_{account_id}.json", account_detail)
            endpoint_rows.append({"item_id": item_id, "endpoint": "accounts.retrieve", "status": account_detail_status, "count": 1 if account_detail else 0})

            txs, tx_status = client.paged_get(
                "/v2/transactions",
                query={"accountId": account_id, "dateFrom": date_from, "dateTo": date_to},
                cursor=True,
            )
            write_json(item_dir / "transactions" / f"{safe_name(account_name)}_{account_id}.json", txs)
            endpoint_rows.append({"item_id": item_id, "endpoint": "transactions.v2.list", "status": tx_status, "count": len(txs), "account_id": account_id})
            for tx in txs:
                tx_date = parse_date(tx.get("date"))
                transaction_rows.append(
                    {
                        "item_id": item_id,
                        "account_id": account_id,
                        "account_name": account_name,
                        "account_type": account.get("type") or "",
                        "transaction_id": tx.get("id") or "",
                        "date": tx_date.isoformat() if tx_date else str(tx.get("date") or ""),
                        "description": tx.get("description") or tx.get("descriptionRaw") or "",
                        "amount": str(money(tx.get("amount"))),
                        "currency": tx.get("currencyCode") or "",
                        "status": tx.get("status") or "",
                        "category": tx.get("category", {}).get("description") if isinstance(tx.get("category"), dict) else tx.get("category") or "",
                        "bill_id": tx.get("billId") or "",
                        "installment_number": tx.get("installmentNumber") or "",
                        "total_installments": tx.get("totalInstallments") or "",
                    }
                )

            if account.get("type") == "CREDIT":
                bills_data, bills_status = client.optional("GET", "/bills", query={"accountId": account_id})
                bills = result_list(bills_data)
                write_json(item_dir / "bills" / f"{safe_name(account_name)}_{account_id}.json", bills_data or {"results": []})
                endpoint_rows.append({"item_id": item_id, "endpoint": "bills.list", "status": bills_status, "count": len(bills), "account_id": account_id})
                for bill in bills:
                    bill_id = str(bill.get("id") or "")
                    bill_rows.append(
                        {
                            "item_id": item_id,
                            "account_id": account_id,
                            "account_name": account_name,
                            "bill_id": bill_id,
                            "due_date": bill.get("dueDate") or "",
                            "total_amount": str(money(bill.get("totalAmount"))),
                            "minimum_payment": str(money(bill.get("minimumPaymentAmount"))),
                            "currency": bill.get("totalAmountCurrencyCode") or "",
                            "allows_installments": bill.get("allowsInstallments") or "",
                            "status": bill.get("status") or "",
                        }
                    )
                    if bill_id:
                        bill_detail, bill_detail_status = client.optional("GET", f"/bills/{bill_id}")
                        if bill_detail is not None:
                            write_json(item_dir / "bills" / f"{bill_id}.json", bill_detail)
                        endpoint_rows.append({"item_id": item_id, "endpoint": "bills.retrieve", "status": bill_detail_status, "count": 1 if bill_detail else 0, "account_id": account_id})

        loans_data, loans_status = client.optional("GET", "/loans", query={"itemId": item_id})
        loans = result_list(loans_data)
        write_json(item_dir / "loans.json", loans_data or {"results": []})
        endpoint_rows.append({"item_id": item_id, "endpoint": "loans.list", "status": loans_status, "count": len(loans)})
        for loan in loans:
            loan_id = str(loan.get("id") or "")
            loan_rows.append(
                {
                    "item_id": item_id,
                    "loan_id": loan_id,
                    "type": loan.get("type") or "",
                    "subtype": loan.get("subtype") or "",
                    "name": loan.get("name") or loan.get("contractNumber") or "",
                    "amount": str(money(loan.get("amount") or loan.get("contractedAmount"))),
                    "outstanding_balance": str(money(loan.get("outstandingBalance") or loan.get("balanceDue"))),
                    "currency": loan.get("currencyCode") or "",
                }
            )
            if loan_id:
                loan_detail, loan_detail_status = client.optional("GET", f"/loans/{loan_id}")
                if loan_detail is not None:
                    write_json(item_dir / "loans" / f"{loan_id}.json", loan_detail)
                endpoint_rows.append({"item_id": item_id, "endpoint": "loans.retrieve", "status": loan_detail_status, "count": 1 if loan_detail else 0})

        investments_data, investments_status = client.optional("GET", "/investments", query={"itemId": item_id})
        investments = result_list(investments_data)
        write_json(item_dir / "investments.json", investments_data or {"results": []})
        endpoint_rows.append({"item_id": item_id, "endpoint": "investments.list", "status": investments_status, "count": len(investments)})
        for investment in investments:
            investment_id = str(investment.get("id") or "")
            investment_rows.append(
                {
                    "item_id": item_id,
                    "investment_id": investment_id,
                    "name": investment.get("name") or "",
                    "type": investment.get("type") or "",
                    "subtype": investment.get("subtype") or "",
                    "balance": str(money(investment.get("balance"))),
                    "amount": str(money(investment.get("amount"))),
                    "amount_original": str(money(investment.get("amountOriginal"))),
                    "status": investment.get("status") or "",
                    "currency": investment.get("currencyCode") or "",
                }
            )
            if not investment_id:
                continue
            investment_detail, investment_detail_status = client.optional("GET", f"/investments/{investment_id}")
            if investment_detail is not None:
                write_json(item_dir / "investments" / f"{investment_id}.json", investment_detail)
            endpoint_rows.append({"item_id": item_id, "endpoint": "investments.retrieve", "status": investment_detail_status, "count": 1 if investment_detail else 0})

            investment_txs, investment_txs_status = client.paged_get(f"/investments/{investment_id}/transactions", page_size=500)
            write_json(item_dir / "investment_transactions" / f"{investment_id}.json", investment_txs)
            endpoint_rows.append({"item_id": item_id, "endpoint": "investment_transactions.list", "status": investment_txs_status, "count": len(investment_txs)})
            for tx in investment_txs:
                tx_date = parse_date(tx.get("date"))
                if tx_date and not (today - dt.timedelta(days=365) <= tx_date <= today):
                    continue
                investment_tx_rows.append(
                    {
                        "item_id": item_id,
                        "investment_id": investment_id,
                        "transaction_id": tx.get("id") or "",
                        "date": tx_date.isoformat() if tx_date else str(tx.get("date") or ""),
                        "description": tx.get("description") or tx.get("type") or "",
                        "amount": str(money(tx.get("amount"))),
                        "type": tx.get("type") or "",
                    }
                )

    def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)

    write_csv(raw_root / "items_inventory.csv", item_rows, list(item_rows[0].keys()) if item_rows else ["item_id"])
    write_csv(raw_root / "accounts.csv", account_rows, list(account_rows[0].keys()) if account_rows else ["item_id"])
    write_csv(raw_root / "endpoint_availability.csv", endpoint_rows, sorted({k for row in endpoint_rows for k in row.keys()}))
    write_csv(raw_root / "transactions_12m.csv", transaction_rows, list(transaction_rows[0].keys()) if transaction_rows else ["item_id"])
    write_csv(raw_root / "credit_card_bills.csv", bill_rows, list(bill_rows[0].keys()) if bill_rows else ["item_id"])
    write_csv(raw_root / "loans.csv", loan_rows, list(loan_rows[0].keys()) if loan_rows else ["item_id"])
    write_csv(raw_root / "investments.csv", investment_rows, list(investment_rows[0].keys()) if investment_rows else ["item_id"])
    write_csv(raw_root / "investment_transactions_12m.csv", investment_tx_rows, list(investment_tx_rows[0].keys()) if investment_tx_rows else ["item_id"])

    report_path = REPORTS_DIR / "pluggy_available_data_inventory.md"
    REPORTS_DIR.mkdir(exist_ok=True)
    write_report(report_path, raw_root, item_rows, account_rows, endpoint_rows, transaction_rows, bill_rows, loan_rows, investment_rows, investment_tx_rows)

    print(f"Pasta de extração: {raw_root}")
    print(f"Relatório: {report_path}")
    return 0


def count_by(rows: list[dict[str, Any]], key: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        value = str(row.get(key) or "")
        counts[value] = counts.get(value, 0) + 1
    return counts


def sum_money(rows: list[dict[str, Any]], key: str) -> Decimal:
    total = Decimal("0")
    for row in rows:
        total += money(row.get(key))
    return total


def md_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines)


def write_report(
    path: Path,
    raw_root: Path,
    item_rows: list[dict[str, Any]],
    account_rows: list[dict[str, Any]],
    endpoint_rows: list[dict[str, Any]],
    transaction_rows: list[dict[str, Any]],
    bill_rows: list[dict[str, Any]],
    loan_rows: list[dict[str, Any]],
    investment_rows: list[dict[str, Any]],
    investment_tx_rows: list[dict[str, Any]],
) -> None:
    item_name = {row["item_id"]: row.get("connector_name") or row.get("item_id_masked") or row["item_id"] for row in item_rows}
    rows_by_item: list[list[str]] = []
    for item in item_rows:
        item_id = item["item_id"]
        accounts = [row for row in account_rows if row.get("item_id") == item_id]
        txs = [row for row in transaction_rows if row.get("item_id") == item_id]
        bills = [row for row in bill_rows if row.get("item_id") == item_id]
        loans = [row for row in loan_rows if row.get("item_id") == item_id]
        investments = [row for row in investment_rows if row.get("item_id") == item_id]
        endpoint_statuses = sorted(
            {
                f"{row.get('endpoint')}={row.get('status')}"
                for row in endpoint_rows
                if row.get("item_id") == item_id and row.get("status") != "OK"
            }
        )
        rows_by_item.append(
            [
                item.get("connector_name") or "Conector sem nome",
                item.get("status") or "",
                str(len(accounts)),
                str(len(txs)),
                str(len(bills)),
                str(len(loans)),
                str(len(investments)),
                "; ".join(endpoint_statuses) or "OK",
            ]
        )

    account_summary_rows: list[list[str]] = []
    for row in account_rows:
        account_summary_rows.append(
            [
                item_name.get(row["item_id"], row["item_id"]),
                row.get("account_name") or "",
                row.get("type") or "",
                row.get("subtype") or "",
                brl(money(row.get("balance"))),
                str(count_by(transaction_rows, "account_id").get(row.get("account_id") or "", 0)),
            ]
        )

    endpoint_summary: dict[tuple[str, str], int] = {}
    for row in endpoint_rows:
        key = (str(row.get("endpoint") or ""), str(row.get("status") or ""))
        endpoint_summary[key] = endpoint_summary.get(key, 0) + int(row.get("count") or 0)
    endpoint_summary_rows = [[endpoint, status, str(count)] for (endpoint, status), count in sorted(endpoint_summary.items())]

    lines: list[str] = []
    lines.append("# Inventário de dados disponíveis na Pluggy")
    lines.append("")
    lines.append(f"Gerado em: {dt.datetime.now().strftime('%Y-%m-%d %H:%M')}")
    lines.append(f"Pasta com dados brutos e CSVs: `{raw_root}`")
    lines.append("")
    lines.append("## Resumo")
    lines.append("")
    lines.append(f"- Itens/bancos configurados: **{len(item_rows)}**")
    lines.append(f"- Contas/cartões encontrados: **{len(account_rows)}**")
    lines.append(f"- Transações dos últimos 12 meses: **{len(transaction_rows)}**")
    lines.append(f"- Faturas de cartão encontradas: **{len(bill_rows)}**")
    lines.append(f"- Empréstimos/financiamentos encontrados: **{len(loan_rows)}**")
    lines.append(f"- Investimentos encontrados: **{len(investment_rows)}**")
    lines.append(f"- Transações de investimento dos últimos 12 meses: **{len(investment_tx_rows)}**")
    lines.append(f"- Saldo total de contas/cartões retornado: **{brl(sum_money(account_rows, 'balance'))}**")
    lines.append("")
    lines.append("## Dados disponíveis por banco/conector")
    lines.append("")
    lines.append(md_table(["Banco/conector", "Status", "Contas", "Transações 12m", "Faturas", "Crédito", "Investimentos", "Endpoints indisponíveis"], rows_by_item))
    lines.append("")
    lines.append("## Contas e cartões")
    lines.append("")
    lines.append(md_table(["Banco/conector", "Conta", "Tipo", "Subtipo", "Saldo", "Transações 12m"], account_summary_rows))
    lines.append("")
    lines.append("## Disponibilidade por endpoint")
    lines.append("")
    lines.append(md_table(["Endpoint", "Status", "Registros"], endpoint_summary_rows))
    lines.append("")
    lines.append("## Arquivos principais")
    lines.append("")
    for filename in [
        "items_inventory.csv",
        "accounts.csv",
        "endpoint_availability.csv",
        "transactions_12m.csv",
        "credit_card_bills.csv",
        "loans.csv",
        "investments.csv",
        "investment_transactions_12m.csv",
    ]:
        lines.append(f"- `{raw_root / filename}`")
    lines.append("")
    lines.append("> Atenção: a pasta de extração contém dados financeiros e possivelmente cadastrais sensíveis. Não envie esses arquivos para terceiros sem revisar ou anonimizar.")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract available Pluggy data for configured items.")
    parser.add_argument("--item-id", action="append", default=[], help="Pluggy item ID. Can be repeated.")
    args = parser.parse_args()
    return extract(args)


if __name__ == "__main__":
    raise SystemExit(main())
