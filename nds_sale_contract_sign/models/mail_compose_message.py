# -*- coding: utf-8 -*-
import re

from markupsafe import Markup

from odoo import _, models
from odoo.exceptions import UserError

from .contract_wizard import NDS_SIGN_ANCHOR

_ANCHOR_RE = re.compile(r'href="[^"]*%s"' % re.escape(NDS_SIGN_ANCHOR))


class MailComposeMessage(models.TransientModel):
    _inherit = 'mail.compose.message'

    def action_send_mail(self):
        info = self.env.context.get('nds_send')
        if not info:
            return super().action_send_mail()
        order = self.env['sale.order'].browse(info['order_id']).exists()
        if not order:
            raise UserError(_("El pedido ya no existe."))
        for composer in self:
            composer._nds_prepare_sign(order, info)
        res = super(MailComposeMessage, self.with_context(nds_send=False)).action_send_mail()
        invoices = self.env['account.move'].browse(info.get('invoice_ids') or []).exists()
        if invoices:
            invoices.sudo().write({'is_move_sent': True})
        return res

    def _nds_prepare_sign(self, order, info):
        """Al enviar: crea la solicitud de firma y pone el enlace real en el botón del correo."""
        self.ensure_one()
        if info.get('mode') != 'sign':
            return
        if order._nds_has_active_sign():
            raise UserError(_("Este pedido ya tiene documentación enviada para firmar (%s).",
                              order.nds_sign_request_id.reference or order.nds_sign_request_id.display_name))
        parts = info.get('parts') or []
        pdf, items, titles = order._nds_build_contract_pdf(parts, order.nds_contract_attachment_ids)
        order._nds_create_sign_request(pdf, items, titles, parts)
        url = order._nds_customer_sign_url()
        body = str(self.body or '')
        if _ANCHOR_RE.search(body):
            body = _ANCHOR_RE.sub('href="%s"' % url, body)
        else:
            # Si se ha borrado el botón al editar el correo, se añade al final
            body += str(Markup("<p>%s</p>") % order._nds_sign_button(url))
        self.body = Markup(body)
