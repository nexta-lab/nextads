# -*- coding: utf-8 -*-
# (c) 2026 Nexta Digital Solutions
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html)
{
    'name': "Antifraude de IBAN en facturas de proveedor",
    'summary': "Lee el IBAN del PDF de cada factura de proveedor, lo compara con las cuentas "
               "de confianza del proveedor y, si no coincide, avisa, bloquea la validación y "
               "el pago y crea una tarea para verificarlo por teléfono.",
    'description': """
Protección frente al fraude de la «factura con IBAN cambiado» (correo del proveedor
suplantado o comprometido que envía facturas con otra cuenta bancaria).

* Al adjuntar el PDF de una factura de proveedor (a mano o por correo), se lee el texto del
  PDF y se buscan los IBAN válidos que aparecen. No necesita la digitalización de facturas.
* Cada IBAN encontrado se compara con las cuentas bancarias de confianza del proveedor
  (casilla «Enviar dinero» de la cuenta bancaria). Se ignoran los IBAN de nuestra propia empresa.
* Si aparece un IBAN que el proveedor no tiene, que pertenece a otro contacto, o que no está
  validado, la factura muestra un aviso en rojo, se registra en el historial y se crea una
  actividad para el responsable.
* Mientras dure la alerta no se puede validar la factura ni registrar su pago.
* Un usuario con el permiso «Validar cuentas bancarias» comprueba el IBAN con el proveedor
  por teléfono y lo confirma en la factura, indicando cómo lo ha verificado. Puede además
  añadir la cuenta al proveedor y marcarla de confianza. Todo queda registrado.

Configuración en Contabilidad › Ajustes › «Antifraude de IBAN».
""",
    'author': "Nexta Digital Solutions",
    'website': "https://www.nextads.es",
    'license': "LGPL-3",
    'category': 'Accounting/Accounting',
    'version': '18.0.1.0.1',
    'depends': [
        'account',
    ],
    'data': [
        'security/ir.model.access.csv',
        'wizard/iban_verify_wizard_views.xml',
        'views/account_move_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
    'application': False,
}
