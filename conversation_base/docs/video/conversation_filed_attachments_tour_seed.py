# Seed for the conversation_filed_attachments_tour demo. Run against a
# throwaway database:
#   odoo-bin shell -d <db> --no-http < conversation_filed_attachments_tour_seed.py
# It files a mail with a PDF, an image and an inline image the way the Inbox
# does, reading the raw mail from a stand-in mailbox.

import struct
import zlib
from email.message import EmailMessage
from unittest.mock import patch



def png(width, height, rgb):
    """A plain-colour PNG, so the demo shows a visible picture."""
    row = b"\x00" + bytes(rgb) * width
    raw = row * height

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


LOGO = png(160, 60, (0x71, 0x4B, 0x67))
PHOTO = png(240, 160, (0x1F, 0x8A, 0x70))
message = EmailMessage()
message["Subject"] = "Plans du projet"
message["From"] = "client@example.net"
message["To"] = "equipe@example.com"
message["Message-Id"] = "<demo-plans@example.net>"
message.set_content("Les plans sont joints.")
message.add_alternative('<p>Voici le logo : <img src="cid:logo@example.net"/></p>', subtype="html")
message.get_payload()[1].add_related(LOGO, "image", "png", cid="<logo@example.net>", filename="logo.png")
message.add_attachment(b"%PDF-1.4 plans", maintype="application", subtype="pdf", filename="plans.pdf")
message.add_attachment(PHOTO, maintype="image", subtype="png", filename="photo.png")

transport = env["conversation.transport"].create({"name": "Boîte de démonstration"})
stub = {
    "subject": "Plans du projet",
    "body": '<p>Voici le logo : <img src="cid:logo@example.net"></p>',
    "email_from": "client@example.net",
    "to": ["equipe@example.com"],
    "external_id": "demo-1",
    "message_id": "<demo-plans@example.net>",
}
with patch.object(type(transport), "_fetch", return_value={"rfc822": message.as_bytes()}):
    env["mail.conversation"]._capture_stub(transport, stub)
env.cr.commit()
