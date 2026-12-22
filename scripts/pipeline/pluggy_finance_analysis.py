#!/usr/bin/env python3
"""Collect Pluggy data and generate a personal finance health report.

The script intentionally avoids third-party dependencies so it can run in a
fresh local folder. It reads secrets from .env and never prints them.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any


API_BASE = "https://api.pluggy.ai"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import caminhos  # noqa: E402

ROOT = Path(caminhos.PIPELINE)
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
OUT_DIR = ROOT / "reports"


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


def extract_after_cursor(value: Any) -> str | None:
    if not value or not isinstance(value, str):
        return None
    if value.startswith("?") or "?" in value:
        parsed = urllib.parse.urlparse(value)
        query = urllib.parse.parse_qs(parsed.query or value.lstrip("?"))
        values = query.get("after")
        return values[0] if values else None
    return value


def mask_id(value: str) -> str:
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


def month_key(value: dt.date) -> str:
    return f"{value.year:04d}-{value.month:02d}"


def signed_float(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.01")))


def normalize_description(value: str) -> str:
    text = (value or "").lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    words = text.split()
    ignore = {"pag", "pgto", "compra", "debito", "credito", "pix", "ted", "doc"}
    words = [w for w in words if w not in ignore and not w.isdigit()]
    return " ".join(words[:6]) or text[:40] or "sem descricao"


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
            with urllib.request.urlopen(request, timeout=60) as response:
                if response.status == 204:
                    return {}
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            raise RuntimeError(f"Pluggy HTTP {exc.code} on {method} {path}: {detail}") from exc

    def list_accounts(self, item_id: str) -> list[dict[str, Any]]:
        data = self.request("GET", "/accounts", query={"itemId": item_id})
        return data.get("results", data if isinstance(data, list) else [])

    def list_transactions(
        self,
        account_id: str,
        *,
        date_from: str | None,
        date_to: str | None,
    ) -> list[dict[str, Any]]:
        transactions: list[dict[str, Any]] = []
        after: str | None = None
        while True:
            data = self.request(
                "GET",
                "/v2/transactions",
                query={
                    "accountId": account_id,
                    "dateFrom": date_from,
                    "dateTo": date_to,
                    "after": after,
                },
            )
            page = data.get("results", data if isinstance(data, list) else [])
            transactions.extend(page)
            after = extract_after_cursor(data.get("next")) or data.get("nextCursor")
            if not after:
                break
            time.sleep(0.1)
        return transactions


@dataclass
class Tx:
    id: str
    account_id: str
    account_name: str
    account_type: str
    date: dt.date
    description: str
    amount: Decimal
    category: str
    status: str


def get_category_name(tx: dict[str, Any]) -> str:
    category = tx.get("category")
    if isinstance(category, dict):
        return category.get("description") or category.get("name") or category.get("id") or "Sem categoria"
    return category or tx.get("categoryDescription") or tx.get("categoryId") or "Sem categoria"


def normalize_transactions(
    accounts: list[dict[str, Any]],
    tx_by_account: dict[str, list[dict[str, Any]]],
) -> list[Tx]:
    account_meta = {acc["id"]: acc for acc in accounts}
    rows: list[Tx] = []
    for account_id, raw_txs in tx_by_account.items():
        account = account_meta.get(account_id, {})
        for tx in raw_txs:
            tx_date = parse_date(tx.get("date"))
            if not tx_date:
                continue
            rows.append(
                Tx(
                    id=str(tx.get("id") or ""),
                    account_id=account_id,
                    account_name=str(account.get("name") or account.get("marketingName") or account_id),
                    account_type=str(account.get("type") or ""),
                    date=tx_date,
                    description=str(tx.get("description") or tx.get("descriptionRaw") or ""),
                    amount=money(tx.get("amount")),
                    category=get_category_name(tx),
                    status=str(tx.get("status") or ""),
                )
            )
    rows.sort(key=lambda row: row.date)
    return rows


def write_csv(accounts: list[dict[str, Any]], transactions: list[Tx]) -> None:
    DATA_DIR.mkdir(exist_ok=True)
    with (DATA_DIR / "accounts.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["id", "type", "subtype", "name", "marketing_name", "balance"])
        for acc in accounts:
            writer.writerow(
                [
                    acc.get("id"),
                    acc.get("type"),
                    acc.get("subtype"),
                    acc.get("name"),
                    acc.get("marketingName"),
                    signed_float(money(acc.get("balance"))),
                ]
            )
    with (DATA_DIR / "transactions.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(
            [
                "id",
                "date",
                "month",
                "account_id",
                "account_name",
                "account_type",
                "description",
                "category",
                "status",
                "amount",
            ]
        )
        for tx in transactions:
            writer.writerow(
                [
                    tx.id,
                    tx.date.isoformat(),
                    month_key(tx.date),
                    tx.account_id,
                    tx.account_name,
                    tx.account_type,
                    tx.description,
                    tx.category,
                    tx.status,
                    signed_float(tx.amount),
                ]
            )


def median(values: list[Decimal]) -> Decimal:
    if not values:
        return Decimal("0")
    return Decimal(str(statistics.median([float(v) for v in values])))


def pct(numerator: Decimal, denominator: Decimal) -> Decimal:
    if denominator == 0:
        return Decimal("0")
    return (numerator / denominator * Decimal("100")).quantize(Decimal("0.1"))


def brl(value: Decimal) -> str:
    sign = "-" if value < 0 else ""
    cents = abs(value).quantize(Decimal("0.01"))
    text = f"{cents:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{sign}R$ {text}"


def analyze(accounts: list[dict[str, Any]], transactions: list[Tx], months: int) -> str:
    generated_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    posted = [tx for tx in transactions if tx.status.upper() != "PENDING"]
    pending = [tx for tx in transactions if tx.status.upper() == "PENDING"]
    by_month: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    by_category: Counter[str] = Counter()
    by_merchant: Counter[str] = Counter()

    for tx in posted:
        key = month_key(tx.date)
        amount = tx.amount
        if amount > 0:
            by_month[key]["income"] += amount
        elif amount < 0:
            expense = -amount
            by_month[key]["expenses"] += expense
            by_category[tx.category] += float(expense)
            by_merchant[normalize_description(tx.description)] += float(expense)
        by_month[key]["net"] += amount

    month_keys = sorted(by_month.keys())[-months:]
    income_values = [by_month[m]["income"] for m in month_keys]
    expense_values = [by_month[m]["expenses"] for m in month_keys]
    net_values = [by_month[m]["net"] for m in month_keys]

    avg_income = sum(income_values, Decimal("0")) / Decimal(max(1, len(income_values)))
    avg_expenses = sum(expense_values, Decimal("0")) / Decimal(max(1, len(expense_values)))
    avg_net = sum(net_values, Decimal("0")) / Decimal(max(1, len(net_values)))
    savings_rate = pct(avg_net, avg_income)
    expense_coverage = Decimal("0") if avg_expenses == 0 else avg_income / avg_expenses

    balances_by_type: dict[str, Decimal] = defaultdict(Decimal)
    for acc in accounts:
        balances_by_type[str(acc.get("type") or "UNKNOWN")] += money(acc.get("balance"))
    total_balance = sum(balances_by_type.values(), Decimal("0"))

    risk_notes: list[str] = []
    if savings_rate < 0:
        risk_notes.append("Fluxo médio negativo: gastos e saídas superam entradas no período analisado.")
    elif savings_rate < Decimal("10"):
        risk_notes.append("Taxa de poupança baixa: há pouca folga para reserva e objetivos.")
    if expense_coverage and expense_coverage < Decimal("1.10"):
        risk_notes.append("Entradas quase empatadas com despesas: pequenas variações podem gerar déficit.")
    if pending:
        pending_total = sum((tx.amount for tx in pending), Decimal("0"))
        risk_notes.append(f"Há {len(pending)} transações pendentes somando {brl(pending_total)}.")
    if not risk_notes:
        risk_notes.append("Nenhum alerta crítico automático foi detectado nos indicadores básicos.")

    recurring = detect_recurring(posted)

    lines: list[str] = []
    lines.append("# Relatório de saúde financeira")
    lines.append("")
    lines.append(f"Gerado em: {generated_at}")
    lines.append(f"Período analisado: últimos {len(month_keys)} meses com movimentação")
    lines.append(f"Contas analisadas: {len(accounts)}")
    lines.append(f"Transações analisadas: {len(posted)} lançadas e {len(pending)} pendentes")
    lines.append("")
    lines.append("## Resumo executivo")
    lines.append("")
    lines.append(f"- Saldo total informado pelas contas: **{brl(total_balance)}**")
    lines.append(f"- Entradas médias mensais: **{brl(avg_income)}**")
    lines.append(f"- Despesas médias mensais: **{brl(avg_expenses)}**")
    lines.append(f"- Resultado médio mensal: **{brl(avg_net)}**")
    lines.append(f"- Taxa média de poupança: **{savings_rate}%**")
    lines.append(f"- Mediana de despesas mensais: **{brl(median(expense_values))}**")
    lines.append("")
    lines.append("## Evolução mensal")
    lines.append("")
    lines.append("| Mês | Entradas | Despesas | Resultado | Poupança |")
    lines.append("|---|---:|---:|---:|---:|")
    for m in month_keys:
        income = by_month[m]["income"]
        expenses = by_month[m]["expenses"]
        net = by_month[m]["net"]
        lines.append(f"| {m} | {brl(income)} | {brl(expenses)} | {brl(net)} | {pct(net, income)}% |")
    lines.append("")
    lines.append("## Maiores categorias de despesa")
    lines.append("")
    for category, value in by_category.most_common(12):
        lines.append(f"- {category}: **{brl(Decimal(str(value)))}**")
    if not by_category:
        lines.append("- Sem despesas categorizadas no período.")
    lines.append("")
    lines.append("## Maiores descrições/estabelecimentos")
    lines.append("")
    for merchant, value in by_merchant.most_common(12):
        lines.append(f"- {merchant}: **{brl(Decimal(str(value)))}**")
    if not by_merchant:
        lines.append("- Sem despesas no período.")
    lines.append("")
    lines.append("## Possíveis recorrências")
    lines.append("")
    if recurring:
        for item in recurring[:20]:
            lines.append(
                f"- {item['description']}: {item['count']} ocorrências, média {brl(item['average'])}, "
                f"última em {item['last_date']}"
            )
    else:
        lines.append("- Nenhuma recorrência clara encontrada pela heurística local.")
    lines.append("")
    lines.append("## Saldos por tipo de conta")
    lines.append("")
    for account_type, value in sorted(balances_by_type.items()):
        lines.append(f"- {account_type}: **{brl(value)}**")
    lines.append("")
    lines.append("## Alertas")
    lines.append("")
    for note in risk_notes:
        lines.append(f"- {note}")
    lines.append("")
    lines.append("## Próximas ações recomendadas")
    lines.append("")
    if savings_rate < Decimal("10"):
        lines.append("- Definir meta inicial de poupança automática de 5% a 10% das entradas mensais.")
    else:
        lines.append("- Manter a taxa de poupança e direcionar excedente para reserva, objetivos e investimentos.")
    lines.append("- Separar gastos fixos, variáveis e discricionários para encontrar cortes com menor impacto de qualidade de vida.")
    lines.append("- Revisar as maiores recorrências e cancelar ou renegociar as que não forem essenciais.")
    lines.append("- Dimensionar reserva de emergência usando a mediana de despesas mensais como base.")
    lines.append("")
    lines.append("> Observação: este relatório é uma análise informativa baseada nos dados disponíveis, não uma recomendação financeira individualizada ou consultoria de investimentos.")
    lines.append("")
    return "\n".join(lines)


def detect_recurring(transactions: list[Tx]) -> list[dict[str, Any]]:
    groups: dict[str, list[Tx]] = defaultdict(list)
    for tx in transactions:
        if tx.amount >= 0:
            continue
        groups[normalize_description(tx.description)].append(tx)

    recurring: list[dict[str, Any]] = []
    for description, rows in groups.items():
        if len(rows) < 3:
            continue
        rows.sort(key=lambda tx: tx.date)
        month_count = len({month_key(tx.date) for tx in rows})
        if month_count < 3:
            continue
        amounts = [-tx.amount for tx in rows]
        avg = sum(amounts, Decimal("0")) / Decimal(len(amounts))
        if avg == 0:
            continue
        variance = sum(abs(a - avg) for a in amounts) / Decimal(len(amounts)) / avg
        if variance <= Decimal("0.35"):
            recurring.append(
                {
                    "description": description,
                    "count": len(rows),
                    "average": avg,
                    "last_date": rows[-1].date.isoformat(),
                }
            )
    recurring.sort(key=lambda item: (item["average"], item["count"]), reverse=True)
    return recurring


def save_raw(item_id: str, accounts: list[dict[str, Any]], tx_by_account: dict[str, list[dict[str, Any]]]) -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    (RAW_DIR / f"accounts_{item_id}.json").write_text(
        json.dumps(accounts, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    for account_id, txs in tx_by_account.items():
        (RAW_DIR / f"transactions_{account_id}.json").write_text(
            json.dumps(txs, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


def collect(args: argparse.Namespace) -> int:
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
        print("Credenciais não encontradas. Configure client_id e client_secret/secreat_id no .env.", file=sys.stderr)
        return 2
    if not item_ids:
        print(
            "Nenhum item_id encontrado. Adicione item_ids=ID1,ID2 ou items_id=ID1,ID2 no .env, ou rode com --item-id ID.",
            file=sys.stderr,
        )
        return 2

    client = PluggyClient(client_id, client_secret)
    client.authenticate()

    today = dt.date.today()
    date_from = None
    if args.months:
        date_from = (today - dt.timedelta(days=31 * args.months)).isoformat()
    date_to = today.isoformat()

    all_accounts: list[dict[str, Any]] = []
    all_tx_by_account: dict[str, list[dict[str, Any]]] = {}
    for item_id in item_ids:
        print(f"Coletando contas do item {mask_id(item_id)}...")
        accounts = client.list_accounts(item_id)
        all_accounts.extend(accounts)
        local_tx: dict[str, list[dict[str, Any]]] = {}
        for account in accounts:
            account_id = account.get("id")
            if not account_id:
                continue
            account_name = account.get("name") or account.get("marketingName") or account_id
            print(f"  Coletando transações de {account_name}...")
            txs = client.list_transactions(account_id, date_from=date_from, date_to=date_to)
            local_tx[account_id] = txs
            all_tx_by_account[account_id] = txs
            print(f"    {len(txs)} transações")
        save_raw(item_id, accounts, local_tx)

    transactions = normalize_transactions(all_accounts, all_tx_by_account)
    write_csv(all_accounts, transactions)
    OUT_DIR.mkdir(exist_ok=True)
    report = analyze(all_accounts, transactions, args.months or 12)
    report_path = OUT_DIR / "financial_health_report.md"
    report_path.write_text(report, encoding="utf-8")

    print("")
    print(f"Contas: {len(all_accounts)}")
    print(f"Transações normalizadas: {len(transactions)}")
    print(f"CSV de contas: {DATA_DIR / 'accounts.csv'}")
    print(f"CSV de transações: {DATA_DIR / 'transactions.csv'}")
    print(f"Relatório: {report_path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect Pluggy data and generate a finance report.")
    parser.add_argument("--item-id", action="append", default=[], help="Pluggy item ID. Can be repeated.")
    parser.add_argument("--months", type=int, default=12, help="Months of transactions to fetch. Default: 12.")
    args = parser.parse_args()
    if args.months <= 0 or args.months > 120:
        parser.error("--months must be between 1 and 120")
    return collect(args)


if __name__ == "__main__":
    raise SystemExit(main())
