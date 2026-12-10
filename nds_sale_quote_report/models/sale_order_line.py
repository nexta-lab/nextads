# -*- coding: utf-8 -*-
from odoo import models


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def _nds_hide_hours(self):
        """Servicio que se vende a precio cerrado: al cliente no se le enseñan horas ni precio por hora."""
        self.ensure_one()
        return bool(not self.display_type and self.product_id.nds_precio_cerrado)

    def _nds_client_price_unit(self):
        """Precio de la unidad que ve el cliente: el total de la línea antes de descuento."""
        self.ensure_one()
        return self.price_unit * self.product_uom_qty
