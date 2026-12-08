"""Use case: follow and cancel a Freightcom shipment.

Acceptance criteria
1. « Mettre à jour le suivi » reads the shipment and its latest tracking event and
   shows state and last event on the delivery; a later change of state at
   Freightcom shows after the next refresh.
2. On a shipment that was still booking, the refresh completes it: tracking
   number, URL, label.
3. The delivery's tracking link is Freightcom's tracking URL.
4. « Annuler l'envoi » calls DELETE on the shipment, then clears shipment id,
   tracking URL and tracking reference, sets the state to cancelled, and notes it.
5. A failed cancel at Freightcom leaves the delivery's data untouched and says why.
"""
