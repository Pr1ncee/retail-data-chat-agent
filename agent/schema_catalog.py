"""Curated schema for the LLM. PII columns (email, phone, street_address,
latitude, longitude) are intentionally omitted."""

SCHEMA_TEXT = """
Dataset: `bigquery-public-data.thelook_ecommerce` (BigQuery Standard SQL, use
fully-qualified backticked table names).

TABLE users - one row per customer
  id (INT, PK), first_name, last_name, age (INT), gender ('M'/'F'),
  state, city, country, traffic_source ('Search','Organic','Email','Facebook','Display'),
  created_at (TIMESTAMP, signup time)

TABLE orders - one row per order
  order_id (INT, PK), user_id (INT -> users.id),
  status ('Complete','Shipped','Processing','Cancelled','Returned'),
  created_at / shipped_at / delivered_at / returned_at (TIMESTAMP),
  num_of_item (INT)

TABLE order_items - one row per item in an order (REVENUE LIVES HERE)
  id (INT, PK), order_id (INT -> orders.order_id), user_id (INT -> users.id),
  product_id (INT -> products.id), inventory_item_id (INT),
  status (same values as orders.status), sale_price (FLOAT, what the customer paid),
  created_at / shipped_at / delivered_at / returned_at (TIMESTAMP)

TABLE products - one row per catalog product
  id (INT, PK), name, brand, category, department ('Men'/'Women'),
  cost (FLOAT, our cost), retail_price (FLOAT, list price), sku,
  distribution_center_id (INT)

Conventions:
- Revenue = SUM(order_items.sale_price) WHERE order_items.status = 'Complete'.
- Profit = SUM(order_items.sale_price - products.cost) on completed items.
- Join users to spend via order_items.user_id; join products via order_items.product_id.
"""
