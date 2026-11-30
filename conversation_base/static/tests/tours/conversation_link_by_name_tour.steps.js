// Copyright (C) 2026 Bemade Inc. (<https://www.bemade.org>).
// License LGPL-3 or later (http://www.gnu.org/licenses/lgpl).
// Pure data, no imports: shared by the web_tour and the demo video.
//
// On a conversation's Linked Records tab, a user links a record by choosing
// the type of record and then the record by its name.
export default [
  {
    id: "open-conversation",
    title: "Ouvrir la conversation",
    narration: "Ouvrons la conversation que nous voulons relier à une fiche.",
    selector:
      ".o_list_renderer tr.o_data_row:has(td[name='name'][data-tooltip='Demande de prix']) td[name='name']",
    action: "click",
  },
  {
    id: "open-linked-records",
    title: "Ouvrir l'onglet Enregistrements liés",
    narration: "Ouvrons l'onglet des enregistrements liés.",
    selector: ".o_notebook .nav-link[name='links']",
    action: "click",
  },
  {
    id: "add-line",
    title: "Ajouter une ligne",
    narration: "Ajoutons un lien.",
    selector: ".o_field_widget[name='link_ids'] .o_field_x2many_list_row_add a",
    action: "click",
  },
  {
    id: "open-type-list",
    title: "Ouvrir la liste des types d'enregistrement",
    narration: "Nous ouvrons la liste des types de fiche.",
    selector: ".o_selected_row [name='record_type'] .o_select_menu_toggler",
    action: "click",
  },
  {
    id: "pick-type",
    title: "Choisir le type d'enregistrement",
    narration: "Nous choisissons d'abord le type de fiche, ici un contact.",
    selector: ".o_select_menu_item",
    containsText: "Contact",
    action: "click",
  },
  {
    id: "type-name",
    title: "Taper le nom de l'enregistrement",
    narration: "Puis nous tapons le nom de la fiche recherchée.",
    selector: ".o_selected_row [name='res_id'] input",
    action: "fill",
    value: "Marie",
  },
  {
    id: "pick-record",
    title: "Choisir l'enregistrement dans la liste",
    narration: "Nous choisissons la bonne fiche dans la liste proposée.",
    selector: ".o-autocomplete--dropdown-item a",
    containsText: "Marie Roy",
    action: "click",
  },
  {
    id: "save",
    title: "Enregistrer la conversation",
    narration: "Nous enregistrons la conversation.",
    selector: ".o_form_button_save",
    action: "click",
  },
  {
    id: "name-shown",
    title: "Voir le nom de l'enregistrement dans la liste",
    narration: "La liste affiche le nom de la fiche, et un clic sur ce nom l'ouvre.",
    selector: ".o_field_widget[name='link_ids'] td[name='res_id'] a",
    containsText: "Marie Roy",
    action: "assert",
  },
  {
    id: "no-technical-name",
    title: "Vérifier qu'aucun nom technique n'est affiché",
    narration:
      "Aucun nom technique n'apparaît dans les colonnes : seulement le type et le nom de la fiche.",
    selector: ".o_field_widget[name='link_ids'] th[data-name='record_type']",
    containsText: "Record Type",
    action: "assert",
  },
];
