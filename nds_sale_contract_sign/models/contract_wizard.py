# -*- coding: utf-8 -*-
import base64
import json

from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError

# Marca del botón de firma en el cuerpo del correo: se sustituye por el enlace real al enviar
NDS_SIGN_ANCHOR = '#nds-firma'


class NdsContractWizard(models.TransientModel):
    """Preparar lo que se envía al cliente tras aceptar: documentación (para firmar o en PDF),
    facturas y otros adjuntos, todo en un mismo correo que se revisa antes de enviarlo."""
    _name = 'nds.contract.wizard'
    _description = "Preparar documentación y envío al cliente"

    order_id = fields.Many2one('sale.order', required=True, ondelete='cascade')
    partner_id = fields.Many2one(related='order_id.partner_id')
    include_nda = fields.Boolean(string="Acuerdo de confidencialidad y encargo del tratamiento")
    include_hosting = fields.Boolean(string="Contrato de servidor y copias de seguridad")
    include_support = fields.Boolean(string="Contrato de soporte, mantenimiento y mejoras")
    include_implementation = fields.Boolean(string="Contrato de implantación de Odoo")
    include_development = fields.Boolean(string="Contrato de desarrollo a medida")
    include_timepack = fields.Boolean(string="Contrato de bolsa de horas")
    include_sepa = fields.Boolean(string="Orden de domiciliación SEPA")
    nda_signed_on = fields.Date(related='order_id.partner_id.commercial_partner_id.nds_nda_signed_on')
    particular = fields.Html(string="Condiciones particulares", sanitize=True)
    attachment_ids = fields.Many2many(
        'ir.attachment', 'nds_contract_wizard_attachment_rel', 'wizard_id', 'attachment_id',
        string="Otros documentos (PDF)")
    doc_mode = fields.Selection([
        ('sign', "Para firmar en línea"),
        ('pdf', "Adjunta en PDF, sin firma"),
        ('none', "No enviar documentación"),
    ], string="Documentación", default='sign', required=True)
    has_active_sign = fields.Boolean(compute='_compute_has_active_sign')
    available_invoice_ids = fields.Many2many('account.move', compute='_compute_available_invoice_ids')
    invoice_ids = fields.Many2many(
        'account.move', 'nds_contract_wizard_invoice_rel', 'wizard_id', 'move_id',
        string="Facturas")
    invoice_hint = fields.Char(compute='_compute_available_invoice_ids')
    extra_attachment_ids = fields.Many2many(
        'ir.attachment', 'nds_contract_wizard_extra_rel', 'wizard_id', 'attachment_id',
        string="Otros adjuntos (sin firma)")
    preview_pdf = fields.Binary(string="Vista previa", readonly=True, attachment=False)
    preview_name = fields.Char()
    hint = fields.Char(compute='_compute_hint')

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for wizard in records:
            order = wizard.order_id
            suggested = order._nds_contract_parts()
            wizard.write({
                'include_nda': 'nda' in suggested,
                'include_hosting': 'hosting' in suggested,
                'include_support': 'support' in suggested,
                'include_implementation': 'implementation' in suggested,
                'include_development': 'development' in suggested,
                'include_timepack': 'timepack' in suggested,
                'include_sepa': 'sepa' in suggested,
                'particular': order.nds_contract_particular,
                'attachment_ids': [fields.Command.set(order.nds_contract_attachment_ids.ids)],
                # Si ya hay documentación enviada o firmada, por defecto solo se manda lo demás
                'doc_mode': 'none' if order._nds_has_active_sign() else 'sign',
                # Facturas validadas que aún no se han enviado
                'invoice_ids': [fields.Command.set(
                    order._nds_posted_invoices().filtered(lambda m: not m.is_move_sent).ids)],
            })
        return records

    @api.depends('order_id')
    def _compute_has_active_sign(self):
        for wizard in self:
            wizard.has_active_sign = wizard.order_id._nds_has_active_sign()

    @api.depends('order_id')
    def _compute_available_invoice_ids(self):
        for wizard in self:
            invoices = wizard.order_id._nds_posted_invoices()
            wizard.available_invoice_ids = invoices
            drafts = wizard.order_id.invoice_ids.filtered(lambda m: m.state == 'draft')
            if invoices:
                wizard.invoice_hint = False
            elif drafts:
                wizard.invoice_hint = ("Hay %s factura(s) en borrador: validadla desde el pedido "
                                       "(Facturas) para poder adjuntarla." % len(drafts))
            else:
                wizard.invoice_hint = ("Este pedido aún no tiene facturas. Si queréis enviarla junto con "
                                       "la documentación, creadla y validadla desde el pedido "
                                       "(Crear factura) y volved a abrir este asistente.")

    @api.depends('order_id')
    def _compute_hint(self):
        for wizard in self:
            suggested = wizard.order_id._nds_contract_parts()
            names = {'nda': "confidencialidad", 'hosting': "servidor", 'support': "soporte", 'sepa': "SEPA",
                     'implementation': "implantación", 'development': "desarrollo a medida",
                     'timepack': "bolsa de horas"}
            wizard.hint = ("Vienen marcados los que corresponden por los servicios del presupuesto: %s."
                           % ', '.join(names[p] for p in suggested)) if suggested else \
                "Por los servicios del presupuesto no hace falta ningún contrato estándar."

    # ------------------------------------------------------------------ utilidades
    def _nds_parts(self):
        self.ensure_one()
        return [p for p, on in (('nda', self.include_nda),
                                ('implementation', self.include_implementation),
                                ('development', self.include_development),
                                ('timepack', self.include_timepack),
                                ('hosting', self.include_hosting),
                                ('support', self.include_support),
                                ('sepa', self.include_sepa)) if on]

    def _nds_save_on_order(self):
        """Las condiciones particulares y los documentos quedan guardados en el pedido."""
        self.ensure_one()
        attachments = self.attachment_ids
        for attachment in attachments.filtered(lambda a: a.res_model != 'sale.order' or not a.res_id):
            attachment.sudo().write({'res_model': 'sale.order', 'res_id': self.order_id.id})
        self.order_id.write({
            'nds_contract_particular': self.particular,
            'nds_contract_attachment_ids': [fields.Command.set(attachments.ids)],
        })

    def _nds_build(self):
        self.ensure_one()
        self._nds_save_on_order()
        parts = self._nds_parts()
        order = self.order_id
        if not parts and not self.attachment_ids and not order._nds_has_particular():
            raise UserError(_("Elegid al menos un documento."))
        return parts, order._nds_build_contract_pdf(parts, self.attachment_ids)

    def _nds_reopen(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Documentación de %s", self.order_id.name),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
            'context': dict(self.env.context, dialog_size='extra-large'),
        }

    # ------------------------------------------------------------------ botones
    def action_preview(self):
        self.ensure_one()
        _parts, (pdf, _items, _titles) = self._nds_build()
        self.write({
            'preview_pdf': base64.b64encode(pdf),
            'preview_name': "%s - Documentación (borrador).pdf" % self.order_id.name,
        })
        return self._nds_reopen()

    def action_compose(self):
        """Abre el correo al cliente con todo lo elegido, para revisarlo y enviarlo.

        La solicitud de firma no se crea hasta que se pulsa «Enviar» en el correo: si se descarta,
        no queda nada pendiente en Firma."""
        self.ensure_one()
        order = self.order_id
        if self.doc_mode == 'sign' and order._nds_has_active_sign():
            raise UserError(_("Este pedido ya tiene documentación enviada para firmar (%s). Elegid «No enviar "
                              "documentación» o «Adjunta en PDF», o cancelad antes esa solicitud en Firma.",
                              order.nds_sign_request_id.reference or order.nds_sign_request_id.display_name))
        if self.doc_mode == 'none' and not self.invoice_ids and not self.extra_attachment_ids:
            raise UserError(_("No hay nada que enviar: elegid la documentación, una factura o algún adjunto."))

        titles, parts, attachments = [], [], self.env['ir.attachment']
        if self.doc_mode != 'none':
            parts, (pdf, _items, titles) = self._nds_build()
            if self.doc_mode == 'pdf':
                attachments |= self.env['ir.attachment'].create({
                    'name': "%s - Documentación.pdf" % order.name,
                    'raw': pdf,
                    'mimetype': 'application/pdf',
                    'res_model': 'sale.order',
                    'res_id': order.id,
                })

        invoices = self.invoice_ids
        for invoice in invoices:
            attachments |= order._nds_invoice_pdf(invoice)

        extras = self.extra_attachment_ids
        for attachment in extras.filtered(lambda a: a.res_model != 'sale.order' or a.res_id != order.id):
            attachment.sudo().write({'res_model': 'sale.order', 'res_id': order.id})
        attachments |= extras

        recipients = order.partner_id
        if order.partner_invoice_id and order.partner_invoice_id != order.partner_id \
                and order.partner_invoice_id.email and invoices:
            recipients |= order.partner_invoice_id

        ctx = {
            'default_model': 'sale.order',
            'default_res_ids': order.ids,
            'default_composition_mode': 'comment',
            'default_subject': self._nds_mail_subject(invoices),
            'default_body': self._nds_mail_body(titles, invoices, extras),
            'default_partner_ids': recipients.ids,
            'default_attachment_ids': attachments.ids,
            'default_email_layout_xmlid': 'mail.mail_notification_layout_with_responsible_signature',
            'force_email': True,
            'nds_send': {
                'order_id': order.id,
                'mode': self.doc_mode,
                'parts': parts,
                'invoice_ids': invoices.ids,
            },
        }
        return {
            'type': 'ir.actions.act_window',
            'name': _("Enviar al cliente · %s", order.name),
            'res_model': 'mail.compose.message',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'context': ctx,
        }

    # ------------------------------------------------------------------ correo
    def _nds_mail_subject(self, invoices):
        self.ensure_one()
        what = []
        if self.doc_mode == 'sign':
            what.append("documentación para firmar")
        elif self.doc_mode == 'pdf':
            what.append("documentación")
        if invoices:
            what.append("factura" if len(invoices) == 1 else "facturas")
        if not what:
            what.append("documentos")
        text = " y ".join(what)
        return "%s · %s" % (self.order_id.name, text[:1].upper() + text[1:])

    def _nds_mail_body(self, titles, invoices, extras):
        self.ensure_one()
        order = self.order_id
        contact = order.partner_id
        greeting = Markup("<p>Hola, %s:</p>") % contact.name.split()[0] \
            if contact.name and not contact.is_company else Markup("<p>Hola:</p>")
        items = []
        for title in titles:
            items.append(Markup("<li>%s</li>") % title)
        for invoice in invoices:
            items.append(Markup("<li>Factura %s</li>") % invoice.name)
        for attachment in extras:
            items.append(Markup("<li>%s</li>") % attachment.name)
        intro = "Gracias por confiar en nosotros. Os enviamos lo necesario para poner en marcha el pedido" \
            if self.doc_mode != 'none' else "Os enviamos lo siguiente del pedido"
        body = greeting + Markup("<p>%s <b>%s</b>:</p><ul>%s</ul>") % (
            intro, order.name, Markup('').join(items))
        if self.doc_mode == 'sign':
            body += Markup(
                "<p>La documentación se firma en línea, sin imprimir nada:</p>"
                "<p><a href=\"%s\" style=\"display:inline-block;padding:10px 18px;border-radius:6px;"
                "background-color:#AF5894;color:#ffffff;text-decoration:none;font-weight:600\"><span style=\"color:#ffffff\">Revisar y firmar</span></a></p>"
            ) % NDS_SIGN_ANCHOR
        attached = []
        if self.doc_mode == 'pdf':
            attached.append("la documentación")
        if invoices:
            attached.append("la factura" if len(invoices) == 1 else "las facturas")
        if attached:
            body += Markup("<p>Os adjuntamos %s en PDF.</p>") % " y ".join(attached)
        body += Markup("<p>Si tenéis cualquier duda, respondednos a este mismo correo.</p>")
        return body

    def action_send(self):
        """Envío directo para firmar (sin factura). Se mantiene por compatibilidad."""
        self.ensure_one()
        parts, (pdf, items, titles) = self._nds_build()
        order = self.order_id
        order._nds_create_sign_request(pdf, items, titles, parts)
        order._nds_post_sign_message(titles)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'message': _("Documentación enviada para firmar. El enlace está en el historial del pedido."),
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    def action_open_in_sign(self):
        """Abre la documentación en la app Firma para revisar o mover campos y enviarla desde allí."""
        self.ensure_one()
        parts, (pdf, items, _titles) = self._nds_build()
        template = self.order_id._nds_create_sign_template(pdf, items, parts)
        if hasattr(template, 'go_to_custom_template'):
            action = template.go_to_custom_template()
            action['name'] = _("Documentación de %s", self.order_id.name)
            return action
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'sign.template',
            'res_id': template.id,
            'view_mode': 'form',
            'target': 'current',
        }
