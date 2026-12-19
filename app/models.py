from datetime import date

INCOME_CATEGORIES = [
    "每日營業額",
    "咖啡豆/周邊商品",
    "外送平台結算",
    "其他收入",
]

EXPENSE_CATEGORIES = [
    "咖啡豆/鮮奶原物料",
    "杯材消耗品",
    "房租水電",
    "人事薪資",
    "行銷/設備雜支",
    "其他支出",
]

COGS_CATEGORIES = {"咖啡豆/鮮奶原物料", "杯材消耗品"}

PAYMENT_METHODS = [
    "現金",
    "LINE Pay / 刷卡",
    "外送平台",
    "銀行轉帳",
]


def normalize_tx_row(row: dict) -> dict:
    """Normalize a database row so tx_date is always a datetime.date object."""
    tx_date = row["tx_date"]
    if isinstance(tx_date, str):
        row["tx_date"] = date.fromisoformat(tx_date)
    return row
