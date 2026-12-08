"""Use case: keep credentials and other companies' shipments safe.

Acceptance criteria
1. A user outside Inventory administrators cannot read or write the API key or
   the payment method.
2. A user of company B cannot rate, book, refresh or cancel for a delivery or
   order of company A (refused before any HTTP call).
3. `neutralize.sql` blanks the API key and turns production mode off.
"""
