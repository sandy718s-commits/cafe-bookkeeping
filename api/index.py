import calendar
import csv
import io
import os
import sys
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Form, Request
from fastapi.responses import RedirectResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.auth import is_authenticated, verify_credentials
from app.database import DBClient, IS_EPHEMERAL_DB, get_db, init_db
from app.models import (
    COGS_CATEGORIES,
    EXPENSE_CATEGORIES,
    INCOME_CATEGORIES,
    PAYMENT_METHODS,
    normalize_tx_row,
)

init_db()

app = FastAPI(title="咖啡廳記帳網站")
app.add_middleware(
    SessionMiddleware,
    secret_key=os.environ.get("SECRET_KEY", "dev-secret-key-change-in-production"),
    same_site="lax",
    https_only=bool(os.environ.get("VERCEL")),
)

templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def parse_month_range(month_str: Optional[str]) -> tuple[str, date, date]:
    """Parse YYYY-MM string into (normalized_month, start_date, end_date)."""
    today = date.today()
    if month_str:
        try:
            dt = datetime.strptime(month_str.strip(), "%Y-%m")
            year, month = dt.year, dt.month
        except ValueError:
            year, month = today.year, today.month
    else:
        year, month = today.year, today.month

    last_day = calendar.monthrange(year, month)[1]
    return f"{year:04d}-{month:02d}", date(year, month, 1), date(year, month, last_day)


def common_context(request: Request) -> dict:
    """Provide shared template context for categories, payment methods, and DB warning."""
    return {
        "request": request,
        "income_categories": INCOME_CATEGORIES,
        "expense_categories": EXPENSE_CATEGORIES,
        "payment_methods": PAYMENT_METHODS,
        "today_str": date.today().isoformat(),
        "is_ephemeral_db": IS_EPHEMERAL_DB,
    }


@app.get("/health")
def health_check():
    """Simple health check endpoint for monitoring."""
    return {"status": "ok"}


@app.get("/login")
def login_page(request: Request):
    """Render the login page, or redirect to dashboard if already signed in."""
    if is_authenticated(request):
        return RedirectResponse(url="/", status_code=303)
    return templates.TemplateResponse(
        request,
        "login.html",
        {"error": None},
    )


@app.post("/login")
def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
):
    """Authenticate user credentials and initialize session."""
    if verify_credentials(username, password):
        request.session["authenticated"] = True
        request.session["username"] = username.strip()
        return RedirectResponse(url="/", status_code=303)
    return templates.TemplateResponse(
        request,
        "login.html",
        {"error": "帳號或密碼錯誤，請再試一次。"},
        status_code=401,
    )


@app.get("/logout")
def logout(request: Request):
    """Clear user session and redirect to login page."""
    request.session.clear()
    return RedirectResponse(url="/login", status_code=303)


@app.get("/")
def dashboard(
    request: Request,
    month: Optional[str] = None,
    db: DBClient = Depends(get_db),
):
    """Render the monthly cafe financial dashboard."""
    if not is_authenticated(request):
        return RedirectResponse(url="/login", status_code=303)

    current_month, start_date, end_date = parse_month_range(month)
    rows = db.fetchall_dicts(
        """
        SELECT id, tx_date, tx_type, category, payment_method, amount, note
        FROM transactions
        WHERE tx_date >= ? AND tx_date <= ?
        ORDER BY tx_date DESC, id DESC
        """,
        (start_date.isoformat(), end_date.isoformat()),
    )
    records = [normalize_tx_row(r) for r in rows]

    total_income = sum(r["amount"] for r in records if r["tx_type"] == "income")
    total_expense = sum(r["amount"] for r in records if r["tx_type"] == "expense")
    net_profit = total_income - total_expense
    cogs_total = sum(
        r["amount"]
        for r in records
        if r["tx_type"] == "expense" and r["category"] in COGS_CATEGORIES
    )
    cogs_ratio = round((cogs_total / total_income) * 100, 1) if total_income > 0 else 0.0

    days_in_month = end_date.day
    daily_income = [0] * days_in_month
    daily_expense = [0] * days_in_month
    expense_by_category: dict[str, int] = defaultdict(int)

    for r in records:
        day_idx = r["tx_date"].day - 1
        if r["tx_type"] == "income":
            daily_income[day_idx] += r["amount"]
        else:
            daily_expense[day_idx] += r["amount"]
            expense_by_category[r["category"]] += r["amount"]

    ctx = common_context(request)
    ctx.update(
        {
            "active_page": "dashboard",
            "current_month": current_month,
            "total_income": total_income,
            "total_expense": total_expense,
            "net_profit": net_profit,
            "cogs_total": cogs_total,
            "cogs_ratio": cogs_ratio,
            "recent_records": records[:8],
            "day_labels": [f"{d}日" for d in range(1, days_in_month + 1)],
            "daily_income": daily_income,
            "daily_expense": daily_expense,
            "category_labels": list(expense_by_category.keys()),
            "category_values": list(expense_by_category.values()),
        }
    )
    return templates.TemplateResponse(request, "dashboard.html", ctx)


@app.get("/transactions")
def list_transactions(
    request: Request,
    month: Optional[str] = None,
    tx_type: Optional[str] = None,
    category: Optional[str] = None,
    db: DBClient = Depends(get_db),
):
    """Render filterable list of cafe income and expense records."""
    if not is_authenticated(request):
        return RedirectResponse(url="/login", status_code=303)

    current_month, start_date, end_date = parse_month_range(month)
    conditions = ["tx_date >= ?", "tx_date <= ?"]
    params: list = [start_date.isoformat(), end_date.isoformat()]

    if tx_type in ("income", "expense"):
        conditions.append("tx_type = ?")
        params.append(tx_type)
    if category:
        conditions.append("category = ?")
        params.append(category)

    where_clause = " AND ".join(conditions)
    rows = db.fetchall_dicts(
        f"""
        SELECT id, tx_date, tx_type, category, payment_method, amount, note
        FROM transactions
        WHERE {where_clause}
        ORDER BY tx_date DESC, id DESC
        """,
        tuple(params),
    )
    records = [normalize_tx_row(r) for r in rows]
    filtered_income = sum(r["amount"] for r in records if r["tx_type"] == "income")
    filtered_expense = sum(r["amount"] for r in records if r["tx_type"] == "expense")

    ctx = common_context(request)
    ctx.update(
        {
            "active_page": "transactions",
            "current_month": current_month,
            "selected_type": tx_type or "",
            "selected_category": category or "",
            "records": records,
            "filtered_income": filtered_income,
            "filtered_expense": filtered_expense,
        }
    )
    return templates.TemplateResponse(request, "transactions.html", ctx)


@app.post("/transactions")
def create_transaction(
    request: Request,
    tx_date: str = Form(...),
    tx_type: str = Form(...),
    category: str = Form(...),
    payment_method: str = Form(...),
    amount: int = Form(...),
    note: str = Form(""),
    redirect_to: str = Form("/"),
    db: DBClient = Depends(get_db),
):
    """Create a new income or expense record."""
    if not is_authenticated(request):
        return RedirectResponse(url="/login", status_code=303)

    parsed_date = datetime.strptime(tx_date, "%Y-%m-%d").date().isoformat()
    safe_type = "income" if tx_type == "income" else "expense"
    safe_category = category.strip() or ("每日營業額" if safe_type == "income" else "其他支出")
    safe_pm = payment_method.strip() or "現金"
    safe_amount = max(0, int(amount))
    safe_note = note.strip()[:255]

    db.execute(
        """
        INSERT INTO transactions (tx_date, tx_type, category, payment_method, amount, note)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (parsed_date, safe_type, safe_category, safe_pm, safe_amount, safe_note),
    )
    db.commit()

    target = redirect_to if redirect_to.startswith("/") else "/"
    return RedirectResponse(url=target, status_code=303)


@app.post("/transactions/{tx_id}/edit")
def edit_transaction(
    tx_id: int,
    request: Request,
    tx_date: str = Form(...),
    tx_type: str = Form(...),
    category: str = Form(...),
    payment_method: str = Form(...),
    amount: int = Form(...),
    note: str = Form(""),
    month: Optional[str] = Form(None),
    db: DBClient = Depends(get_db),
):
    """Update an existing transaction record."""
    if not is_authenticated(request):
        return RedirectResponse(url="/login", status_code=303)

    parsed_date = datetime.strptime(tx_date, "%Y-%m-%d").date().isoformat()
    safe_type = "income" if tx_type == "income" else "expense"
    safe_amount = max(0, int(amount))

    db.execute(
        """
        UPDATE transactions
        SET tx_date = ?, tx_type = ?, category = ?, payment_method = ?, amount = ?, note = ?
        WHERE id = ?
        """,
        (parsed_date, safe_type, category.strip(), payment_method.strip(), safe_amount, note.strip()[:255], tx_id),
    )
    db.commit()

    suffix = f"?month={month}" if month else ""
    return RedirectResponse(url=f"/transactions{suffix}", status_code=303)


@app.post("/transactions/{tx_id}/delete")
def delete_transaction(
    tx_id: int,
    request: Request,
    month: Optional[str] = Form(None),
    db: DBClient = Depends(get_db),
):
    """Delete a transaction record."""
    if not is_authenticated(request):
        return RedirectResponse(url="/login", status_code=303)

    db.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))
    db.commit()

    suffix = f"?month={month}" if month else ""
    return RedirectResponse(url=f"/transactions{suffix}", status_code=303)


@app.get("/export/csv")
def export_csv(
    request: Request,
    month: Optional[str] = None,
    db: DBClient = Depends(get_db),
):
    """Export monthly transactions as a UTF-8 BOM CSV file for Excel."""
    if not is_authenticated(request):
        return RedirectResponse(url="/login", status_code=303)

    current_month, start_date, end_date = parse_month_range(month)
    rows = db.fetchall_dicts(
        """
        SELECT tx_date, tx_type, category, payment_method, amount, note
        FROM transactions
        WHERE tx_date >= ? AND tx_date <= ?
        ORDER BY tx_date ASC, id ASC
        """,
        (start_date.isoformat(), end_date.isoformat()),
    )

    output = io.StringIO()
    output.write("\ufeff")  # UTF-8 BOM so Windows Excel displays Chinese properly
    writer = csv.writer(output)
    writer.writerow(["日期", "類型", "分類", "收付款方式", "金額 (TWD)", "備註"])

    for r in rows:
        tx_d = r["tx_date"].isoformat() if hasattr(r["tx_date"], "isoformat") else str(r["tx_date"])
        writer.writerow([
            tx_d,
            "收入" if r["tx_type"] == "income" else "支出",
            r["category"],
            r["payment_method"],
            r["amount"],
            r["note"] or "",
        ])

    output.seek(0)
    filename = f"cafe_bookkeeping_{current_month}.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
