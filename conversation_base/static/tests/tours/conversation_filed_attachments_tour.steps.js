// Copyright (C) 2026 Bemade Inc. (<https://www.bemade.org>).
// License LGPL-3 or later (http://www.gnu.org/licenses/lgpl).
// Pure data, no imports: shared by the web_tour and the demo video.
//
// A mail with a PDF and an image, filed from the Inbox, shows both files on
// the filed message, and its inline image in the body.
export default [
  {
    id: "open-conversation",
    title: "Ouvrir la conversation classée",
    narration: "Ouvrons la conversation dans laquelle le courriel a été classé.",
    selector:
      ".o_list_renderer tr.o_data_row:has(td[name='name'][data-tooltip='Plans du projet']) td[name='name']",
    action: "click",
  },
  {
    id: "pdf-attached",
    title: "Voir le fichier PDF joint",
    narration: "Le fichier PDF du courriel est joint au message classé.",
    selector: ".o-mail-Message .o-mail-AttachmentContainer[title='plans.pdf']",
    action: "assert",
  },
  {
    id: "image-attached",
    title: "Voir l'image jointe",
    narration: "L'image du courriel l'est aussi, et on peut la télécharger.",
    selector: ".o-mail-Message .o-mail-AttachmentContainer[title='photo.png']",
    action: "assert",
  },
  {
    id: "inline-image",
    title: "Voir l'image dans le corps du message",
    narration:
      "L'image intégrée au texte du courriel s'affiche toujours dans le message.",
    selector: ".o-mail-Message-body img[src*='/web/image/']",
    action: "assert",
  },
];
