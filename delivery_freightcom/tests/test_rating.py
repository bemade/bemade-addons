"""Use case: get Freightcom quotes on a sales order and keep the chosen one.

Acceptance criteria
1. « Obtenir le tarif » in the « Ajouter une méthode d'expédition » dialog fills one
   quote line per rate returned (service, carrier, transit days, price), sorted by
   price, and preselects the cheapest; the dialog price is the selected quote's.
2. The rate request sends only the allowed services (`services[]`), the order's
   ship-from and ship-to addresses, and packages from the native package logic,
   in kg and cm.
3. The async rate is polled until `status.done`; a poll that never finishes within
   the time budget ends with a clear error, not a hang.
4. Price = base + surcharges (Freightcom's taxes excluded), cents → amount,
   converted from the quote currency to the order currency.
5. Choosing another quote line updates the dialog price; confirming writes the
   service, quoted price and transit days on the order and creates the delivery line.
6. Delivery line name: native when the transport product has a sales description;
   otherwise « <carrier name>: <carrier> <service> ».
7. Re-rating without the dialog (« Mettre à jour le prix d'expédition ») prices the
   stored service; if it is no longer offered, the cheapest allowed with a warning.
8. A destination outside Canada is refused with a clear message (domestic only).
9. An HTTP error or timeout returns an error message to the dialog, and the
   request is made with a timeout.
"""
