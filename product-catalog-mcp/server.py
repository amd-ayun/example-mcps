import os

import psycopg
import psycopg.errors
from dotenv import load_dotenv
from fastmcp import FastMCP
from psycopg.rows import dict_row

load_dotenv()


def _conn() -> psycopg.Connection:
    return psycopg.connect(
        host=os.environ["PG_HOST"],
        port=int(os.environ.get("PG_PORT", "5432")),
        user=os.environ["PG_USER"],
        password=os.environ["PG_PASSWORD"],
        dbname=os.environ["PG_DATABASE"],
        row_factory=dict_row,
    )


mcp = FastMCP("ProductCatalog")


@mcp.tool
def search_products(
    query: str,
    category: str = "",
    min_price: float = 0.0,
    max_price: float = 1_000_000.0,
    page: int = 0,
    page_size: int = 20,
) -> dict:
    """Full-text search across product name and description.

    Args:
        query: Search terms (e.g. "wireless headphones").
        category: Category slug to filter by (e.g. "electronics"). Empty = all categories.
        min_price: Minimum price filter (inclusive).
        max_price: Maximum price filter (inclusive).
        page: Zero-based page number.
        page_size: Results per page (max 100).
    """
    page_size = min(page_size, 100)
    try:
        with _conn() as conn, conn.cursor() as cur:
            conditions = ["price BETWEEN %s AND %s"]
            params: list = [min_price, max_price]

            if category:
                conditions.append("category = %s")
                params.append(category)

            if query:
                conditions.append("to_tsvector('english', name || ' ' || description) @@ plainto_tsquery('english', %s)")
                params.append(query)

            where = " AND ".join(conditions)
            order = "ts_rank(to_tsvector('english', name || ' ' || description), plainto_tsquery('english', %s)) DESC" if query else "created_at DESC"
            count_params = list(params)
            if query:
                params.append(query)

            params += [page_size, page * page_size]
            cur.execute(
                f"SELECT * FROM products WHERE {where} ORDER BY {order} LIMIT %s OFFSET %s",
                params,
            )
            rows = cur.fetchall()

            cur.execute(f"SELECT COUNT(*) AS total FROM products WHERE {where}", count_params)
            total = cur.fetchone()["total"]

        return {"items": rows, "total": total, "page": page, "page_size": page_size}
    except psycopg.Error as e:
        return {"error": str(e)}


@mcp.tool
def get_product(product_id: int) -> dict:
    """Return full details for a single product by ID.

    Args:
        product_id: The numeric product ID.
    """
    try:
        with _conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM products WHERE id = %s", (product_id,))
            row = cur.fetchone()
        if row is None:
            return {"error": f"Product {product_id} not found"}
        return row
    except psycopg.Error as e:
        return {"error": str(e)}


@mcp.tool
def check_stock(product_id: int) -> dict:
    """Return current stock quantity for a product.

    Args:
        product_id: The numeric product ID.
    """
    try:
        with _conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT id, name, stock_qty FROM products WHERE id = %s", (product_id,))
            row = cur.fetchone()
        if row is None:
            return {"error": f"Product {product_id} not found"}
        return row
    except psycopg.Error as e:
        return {"error": str(e)}


@mcp.tool
def list_categories() -> dict:
    """Return all product categories."""
    try:
        with _conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM categories ORDER BY name")
            rows = cur.fetchall()
        return {"categories": rows}
    except psycopg.Error as e:
        return {"error": str(e)}


@mcp.tool
def create_product(
    name: str,
    description: str,
    price: float,
    category: str,
    stock_qty: int,
) -> dict:
    """Insert a new product and return the created record.

    Args:
        name: Product name.
        description: Product description.
        price: Price (must be >= 0).
        category: Category slug (must exist in categories table).
        stock_qty: Initial stock quantity (must be >= 0).
    """
    if price < 0:
        return {"error": "price must be >= 0"}
    if stock_qty < 0:
        return {"error": "stock_qty must be >= 0"}
    try:
        with _conn() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO products (name, description, price, category, stock_qty) VALUES (%s, %s, %s, %s, %s) RETURNING *",
                (name, description, price, category, stock_qty),
            )
            row = cur.fetchone()
            conn.commit()
        return row
    except psycopg.errors.ForeignKeyViolation:
        return {"error": f"Category '{category}' does not exist"}
    except psycopg.Error as e:
        return {"error": str(e)}


@mcp.tool
def update_stock(product_id: int, quantity_delta: int) -> dict:
    """Adjust stock level by quantity_delta (positive to add, negative to reduce).

    Args:
        product_id: The numeric product ID.
        quantity_delta: Amount to add or subtract from current stock.
    """
    try:
        with _conn() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE products SET stock_qty = stock_qty + %s WHERE id = %s RETURNING id, name, stock_qty",
                (quantity_delta, product_id),
            )
            row = cur.fetchone()
            conn.commit()
        if row is None:
            return {"error": f"Product {product_id} not found"}
        return row
    except psycopg.errors.CheckViolation:
        return {"error": "Stock cannot go below zero"}
    except psycopg.Error as e:
        return {"error": str(e)}


if __name__ == "__main__":
    port = int(os.environ.get("MCP_PORT", "5001"))
    mcp.run(transport="http", host="0.0.0.0", port=port)
