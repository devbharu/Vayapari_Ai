"""Trusted read queries for the shopkeeper's dashboard and sidebar."""
from __future__ import annotations

from typing import Any

from .database import Database


class DashboardRepository:
    def __init__(self, database: Database):
        self._db = database

    def overview(self) -> dict[str, Any]:
        conn = self._db.connect_trusted()
        try:
            sales_today = conn.execute(
                "SELECT COALESCE(SUM(total), 0) AS total, COUNT(*) AS count "
                "FROM sales WHERE date(sold_at) = date('now','localtime')"
            ).fetchone()
            expenses_today = conn.execute(
                "SELECT COALESCE(SUM(amount), 0) AS total, COUNT(*) AS count "
                "FROM expenses WHERE date(spent_at) = date('now','localtime')"
            ).fetchone()
            breakdown_rows = conn.execute(
                "SELECT payment_mode, COALESCE(SUM(total), 0) AS total "
                "FROM sales WHERE date(sold_at) = date('now','localtime') GROUP BY payment_mode"
            ).fetchall()
            credit_sum = conn.execute(
                "SELECT COALESCE(SUM(credit_balance), 0) AS total FROM customers WHERE credit_balance > 0"
            ).fetchone()
            counts = conn.execute(
                "SELECT (SELECT COUNT(*) FROM products) AS products, (SELECT COUNT(*) FROM customers) AS customers"
            ).fetchone()
            low_stock = conn.execute(
                "SELECT id, name, unit, stock_qty, reorder_level, sell_price "
                "FROM products WHERE stock_qty <= reorder_level ORDER BY (reorder_level - stock_qty) DESC, name"
            ).fetchall()
            recent_sales = self._fetch_recent_sales(conn, limit=8)
            recent_expenses = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, category, amount, note, spent_at FROM expenses ORDER BY id DESC LIMIT 8"
                ).fetchall()
            ]
            daily_trend = [
                dict(r)
                for r in conn.execute(
                    "SELECT date(sold_at) AS day, COALESCE(SUM(total), 0) AS total "
                    "FROM sales WHERE date(sold_at) >= date('now','localtime','-6 days') "
                    "GROUP BY date(sold_at) ORDER BY day ASC"
                ).fetchall()
            ]
        finally:
            conn.close()

        breakdown = {"cash": 0.0, "upi": 0.0, "credit": 0.0}
        for row in breakdown_rows:
            breakdown[row["payment_mode"]] = float(row["total"])

        return {
            "today_sales_total": float(sales_today["total"]),
            "today_sales_count": int(sales_today["count"]),
            "today_expenses_total": float(expenses_today["total"]),
            "today_expenses_count": int(expenses_today["count"]),
            "today_net": float(sales_today["total"]) - float(expenses_today["total"]),
            "today_payment_breakdown": breakdown,
            "total_pending_credit": float(credit_sum["total"]),
            "total_products": int(counts["products"]),
            "total_customers": int(counts["customers"]),
            "low_stock_count": len(low_stock),
            "low_stock_items": [dict(r) for r in low_stock],
            "recent_sales": recent_sales,
            "recent_expenses": recent_expenses,
            "sales_last_7_days": daily_trend,
        }

    def inventory(self) -> dict[str, Any]:
        conn = self._db.connect_trusted()
        try:
            products = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, name, aliases, unit, stock_qty, cost_price, sell_price, reorder_level, created_at "
                    "FROM products ORDER BY (stock_qty <= reorder_level) DESC, name ASC"
                ).fetchall()
            ]
            movements = [
                dict(r)
                for r in conn.execute(
                    "SELECT m.id, p.name AS product_name, p.unit, m.delta, m.reason, m.created_at "
                    "FROM stock_movements m JOIN products p ON p.id = m.product_id "
                    "ORDER BY m.id DESC LIMIT 20"
                ).fetchall()
            ]
        finally:
            conn.close()
        return {"products": products, "recent_movements": movements}

    def credits(self) -> dict[str, Any]:
        conn = self._db.connect_trusted()
        try:
            customers = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, name, phone, credit_balance, created_at "
                    "FROM customers ORDER BY credit_balance DESC, name ASC"
                ).fetchall()
            ]
            ledger = [
                dict(r)
                for r in conn.execute(
                    "SELECT l.id, c.name AS customer_name, l.amount, l.kind, l.note, l.created_at "
                    "FROM credit_ledger l JOIN customers c ON c.id = l.customer_id "
                    "ORDER BY l.id DESC LIMIT 25"
                ).fetchall()
            ]
        finally:
            conn.close()
        total_pending = sum(float(c["credit_balance"]) for c in customers if float(c["credit_balance"]) > 0)
        return {"customers": customers, "ledger": ledger, "total_pending": total_pending}

    def transactions(self) -> dict[str, Any]:
        conn = self._db.connect_trusted()
        try:
            sales = self._fetch_recent_sales(conn, limit=30)
            expenses = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, category, amount, note, spent_at FROM expenses ORDER BY id DESC LIMIT 30"
                ).fetchall()
            ]
        finally:
            conn.close()
        return {"sales": sales, "expenses": expenses}

    @staticmethod
    def _fetch_recent_sales(conn, limit: int) -> list[dict[str, Any]]:
        rows = conn.execute(
            "SELECT s.id, COALESCE(c.name, 'Walk-in') AS customer_name, s.payment_mode, s.total, s.sold_at "
            "FROM sales s LEFT JOIN customers c ON c.id = s.customer_id "
            "ORDER BY s.id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        sales = [dict(r) for r in rows]
        if not sales:
            return sales
        sale_ids = [s["id"] for s in sales]
        placeholders = ",".join("?" for _ in sale_ids)
        item_rows = conn.execute(
            f"SELECT si.sale_id, p.name AS product_name, p.unit, si.qty, si.unit_price, si.line_total "
            f"FROM sale_items si JOIN products p ON p.id = si.product_id "
            f"WHERE si.sale_id IN ({placeholders}) ORDER BY si.id ASC",
            sale_ids,
        ).fetchall()
        by_sale: dict[int, list[dict[str, Any]]] = {}
        for item in item_rows:
            by_sale.setdefault(item["sale_id"], []).append(dict(item))
        for sale in sales:
            sale["items"] = by_sale.get(sale["id"], [])
        return sales
