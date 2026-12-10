# -*- coding: utf-8 -*-
from odoo import models


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def _nds_hide_hours(self):
        """Presupuesto a precio cerrado y servicio por horas: al cliente no se le enseñan horas
        ni precio por hora. Lo decide quien hace el presupuesto con «Precio cerrado»."""
        self.ensure_one()
        return bool(not self.display_type and self.order_id.nds_ocultar_horas
                    and self.product_id.nds_precio_cerrado)

    def _nds_client_price_unit(self):
        """Precio de la unidad que ve el cliente: el total de la línea antes de descuento."""
        self.ensure_one()
        return self.price_unit * self.product_uom_qty
