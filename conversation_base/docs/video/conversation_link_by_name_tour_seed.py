# Seed for the conversation_link_by_name_tour demo. Run against a throwaway
# database:
#   odoo-bin shell -d <db> --no-http < conversation_link_by_name_tour_seed.py
# It creates the conversation to link and the contact to link it to.

env["res.partner"].create({"name": "Marie Roy", "email": "marie@example.org"})
env["mail.conversation"].create({"name": "Demande de prix"})
env.cr.commit()
