"""Use case: decide the pickup before booking, from the day's Freightcom shipments.

Acceptance criteria
1. Validating a Freightcom delivery that will book opens the pickup dialog first
   (native pre-validation hook); confirming it completes the validation and books.
2. The dialog lists the company's other Freightcom shipments booked today, with
   carrier, service, pickup mode and state.
3. Default: « Ramassage déjà planifié » when another shipment with the same
   underlying carrier was booked today (not cancelled) with a pickup requested
   or marked pre-scheduled; otherwise « Demander un ramassage » with the
   carrier's default window.
4. The shipper's override is what gets sent (`pre_scheduled_pickup`, or
   `pickup_details` with date and window) and is stored on the delivery.
5. Another company's shipments never count toward the default or show in the list.
6. Native « Envoyer au transporteur » books with the deduced default, no dialog.
"""
