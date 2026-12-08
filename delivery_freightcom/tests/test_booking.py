"""Use case: book the shipment when the delivery is validated.

Acceptance criteria
1. Validating a Freightcom delivery (operation type prints labels, carrier « Obtenir
   le tarif et créer l'expédition ») books through the native send flow with the
   order's stored service and the carrier's payment method.
2. `unique_id` is fixed per delivery (database uuid + picking id): a retry after a
   rollback sends the same id, and a `previously_created` answer reuses the
   shipment (no second booking).
3. When the booked shipment is ready, its primary tracking number fills the native
   tracking reference, the tracking URL and state are stored, and the PDF label is
   attached to the delivery.
4. When it is still booking after the time budget (202), the shipment id is stored,
   the tracking reference stays empty, and a note says to use « Mettre à jour le suivi ».
5. The API key never appears in the log, including with the carrier's debug
   logging on, nor in the chatter.
6. Test host unless the carrier is in production mode; production mode uses the
   live host.
"""
