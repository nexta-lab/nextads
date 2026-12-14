# -*- coding: utf-8 -*-
"""«Enviar documentación al aceptar» pasa a venir desmarcado: se desmarca también en los
presupuestos abiertos que aún no tienen documentación enviada."""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    cr.execute("""
        UPDATE sale_order
           SET nds_contract_auto = FALSE
         WHERE nds_contract_auto IS TRUE
           AND state IN ('draft', 'sent')
           AND nds_sign_request_id IS NULL
    """)
    _logger.info("nds_sale_contract_sign: «Enviar documentación al aceptar» desmarcado en %s presupuestos", cr.rowcount)
