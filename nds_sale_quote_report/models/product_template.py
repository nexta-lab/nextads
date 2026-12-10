# -*- coding: utf-8 -*-
from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    nds_proposal_situation = fields.Text(
        string="Punto de partida del cliente",
        translate=True,
        help="Qué necesita la empresa cuando contrata este servicio, dicho a ella directamente. "
             "Rellena «Punto de partida» en «Vuestra propuesta» cuando el presupuesto no trae texto propio "
             "ni plantilla. Podéis escribir {empresa}: se cambia por el nombre del cliente.",
    )
    nds_proposal_text = fields.Text(
        string="Qué hacemos en este servicio",
        translate=True,
        help="Explicación para el cliente de en qué consiste el servicio y qué hacemos nosotros. "
             "Rellena «Qué vamos a hacer» en la página «Vuestra propuesta» cuando el presupuesto no "
             "trae un texto propio. Cada salto de línea empieza un párrafo nuevo.",
    )
    nds_precio_cerrado = fields.Boolean(
        string="Al cliente, a precio cerrado (sin horas)",
        help="El presupuesto se calcula con las horas estimadas como cantidad, pero el cliente solo ve "
             "una unidad por el importe total de la línea: ni horas ni precio por hora. "
             "La estimación de horas queda como dato interno.",
    )
