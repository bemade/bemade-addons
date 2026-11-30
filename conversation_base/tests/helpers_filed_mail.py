"""A raw mail with a PDF, an image and an inline image, as a mailbox
would hand it over, for the tests and demos of filing with attachments."""

import base64
from email.message import EmailMessage

PDF = b"%PDF-1.4 fake pdf bytes"
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)


def raw_mail(subject="Plans", inline=False):
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = "client@example.net"
    message["To"] = "team@example.com"
    message["Message-Id"] = "<plans-1@example.net>"
    message.set_content("Plans attached.")
    if inline:
        message.add_alternative(
            '<p>Voici : <img src="cid:logo@example.net"/></p>', subtype="html"
        )
        message.get_payload()[1].add_related(
            PNG, "image", "png", cid="<logo@example.net>", filename="logo.png"
        )
    message.add_attachment(
        PDF, maintype="application", subtype="pdf", filename="plans.pdf"
    )
    message.add_attachment(PNG, maintype="image", subtype="png", filename="photo.png")
    return message.as_bytes()
