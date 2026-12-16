# -*- coding: utf-8 -*-
from odoo import models


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    def _nds_hide_hours(self):
        """La línea viene de un servicio que en el presupuesto se presentó a precio cerrado:
        la factura tampoco enseña horas ni precio por hora."""
        self.ensure_one()
        return self.display_type == 'product' and any(
            line._nds_hide_hours() for line in self.sale_line_ids)

    def _nds_client_price_unit(self):
        """Precio de la unidad que ve el cliente: el total de la línea antes de descuento."""
        self.ensure_one()
        return self.price_unit * self.quantity
