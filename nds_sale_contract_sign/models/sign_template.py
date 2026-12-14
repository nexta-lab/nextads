# -*- coding: utf-8 -*-
from markupsafe import Markup

from odoo import api, fields, models


class SignTemplate(models.Model):
    _inherit = 'sign.template'

    nds_sale_order_id = fields.Many2one('sale.order', string="Pedido", index='btree_not_null', copy=False)
    nds_contract_parts = fields.Char(copy=False)


class SignRequestOrderLink(models.Model):
    _inherit = 'sign.request'

    @api.model_create_multi
    def create(self, vals_list):
        requests = super().create(vals_list)
        if self.env.context.get('nds_from_order'):
            return requests
        # Enviada desde la app Firma con una plantilla preparada desde el pedido: se liga al pedido
        for request in requests:
            template = request.template_id
            order = template.nds_sale_order_id
            if order and order.nds_sign_request_id != request:
                order.sudo().write({
                    'nds_sign_request_id': request.id,
                    'nds_contract_parts': template.nds_contract_parts,
                })
                order.sudo().message_post(
                    body=Markup("<p>Documentación enviada para firmar desde la app Firma: <b>%s</b>.</p>")
                    % (request.reference or request.display_name),
                    subtype_xmlid='mail.mt_note',
                )
        return requests
