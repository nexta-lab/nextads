# -*- coding: utf-8 -*-
import base64
import json

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class NdsContractWizard(models.TransientModel):
    """Preparar la documentación de un pedido aceptado: elegir, revisar y enviar."""
    _name = 'nds.contract.wizard'
    _description = "Preparar documentación para firmar"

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
            })
        return records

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

    def action_send(self):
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
