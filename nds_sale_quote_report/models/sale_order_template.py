# -*- coding: utf-8 -*-
from odoo import fields, models


class SaleOrderTemplate(models.Model):
    _inherit = 'sale.order.template'

    # Textos por defecto de la página «Vuestra propuesta» para los presupuestos de esta plantilla
    nds_punto_partida = fields.Text(string="Punto de partida", translate=True,
                                    help="En tercera persona: «En {empresa} se necesita…», nunca «necesitáis». "
                                         "{empresa} se cambia por el nombre del cliente.")
    nds_que_haremos = fields.Text(string="Qué vamos a hacer", translate=True)
    nds_incluye = fields.Text(string="Qué incluye", translate=True,
                              help="Un elemento por línea.")
    nds_ocultar_horas = fields.Boolean(
        string="Precio cerrado: sin horas al cliente",
        help="Los presupuestos de esta plantilla vienen con «Precio cerrado» marcado. "
             "El comercial puede desmarcarlo en cada presupuesto.")
