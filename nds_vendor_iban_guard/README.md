# Antifraude de IBAN en facturas de proveedor (`nds_vendor_iban_guard`)

Módulo de Nexta Digital Solutions para Odoo 18. Protege frente al fraude de la «factura con IBAN
cambiado»: alguien suplanta o compromete el correo de un proveedor y envía una factura real o
falsa con otra cuenta bancaria para que se le pague a él.

## Qué hace

1. **Lee el IBAN del PDF.** Al adjuntar el PDF a una factura de proveedor en borrador (a mano, por
   correo o al subirla), extrae el texto del PDF y busca los IBAN válidos (longitud por país y
   dígitos de control). No necesita la digitalización de facturas de Odoo.
2. **Lo compara con las cuentas de confianza del proveedor**, es decir, las cuentas bancarias de la
   ficha con «Enviar dinero» activado. Se ignoran los IBAN de nuestras propias empresas (por ejemplo,
   cuando la factura indica la cuenta donde se domicilia el cobro).
3. **Clasifica la factura** (campo «Control de IBAN»):
   - *IBAN de confianza*: todo coincide.
   - *Sin IBAN en el documento*: el PDF no trae IBAN (o es una imagen escaneada). Solo informa.
   - *IBAN sin validar*: la cuenta está en la ficha pero sin «Enviar dinero», o la cuenta
     seleccionada en la factura no está validada. **Alerta.**
   - *IBAN desconocido*: el PDF trae un IBAN que el proveedor no tiene. **Alerta.**
   - *IBAN de otro contacto*: el IBAN pertenece a otro proveedor o cliente. **Alerta.**
   - *Verificado a mano*: un responsable lo comprobó por teléfono y lo dejó registrado.
4. **Si hay alerta:** aviso en rojo en la factura, nota en el historial, actividad «Verificar IBAN con
   el proveedor» para el responsable, y bloqueo de «Confirmar» y de «Registrar pago». Las facturas con
   publicación automática y alerta no se publican y se deja nota.
5. **Verificación:** un usuario con el permiso estándar de Odoo «Validar cuentas bancarias» pulsa
   «Verificar IBAN», indica cómo lo ha comprobado (con quién habló y a qué teléfono) y, si el
   proveedor confirma que es su nueva cuenta, puede añadirla a la ficha marcada de confianza. Queda
   registrado quién, cuándo y cómo. Si después llega otra factura con un IBAN distinto, vuelve a saltar.

Complementa lo que Odoo ya trae de serie desde la 17 (cuentas de confianza y bloqueo de pagos SEPA a
cuentas no validadas), que no avisa en la propia factura ni protege cuando el pago se hace desde la
web del banco.

## Configuración

*Contabilidad › Ajustes › Antifraude de IBAN*:

- **Comprobar el IBAN de las facturas de proveedor** (activado por defecto).
- **Bloquear validación y pago con alerta** (activado por defecto).
- **Responsable de verificar IBAN**: recibe las actividades. Si está vacío, se asigna al responsable de
  la factura o al primer usuario con permiso para validar cuentas bancarias.

Permisos: solo los usuarios del grupo «Validar cuentas bancarias» (o administradores) pueden
verificar IBAN y marcar cuentas de confianza. Conviene limitarlo a una o dos personas.

## Pruebas automáticas

`tests/test_iban_guard.py` (etiqueta `nds_iban_guard`): lectura de IBAN con espacios, guiones y
dígitos de control erróneos; IBAN de confianza; IBAN cambiado (bloqueo y actividad); IBAN de otro
contacto; cuenta sin validar; PDF sin IBAN; verificación con y sin alta de la cuenta; bloqueo del
registro de pago; módulo desactivado; cuenta no validada seleccionada sin PDF.

```
odoo-bin -d <bd> -i nds_vendor_iban_guard --test-tags=/nds_vendor_iban_guard --stop-after-init
```

## Lista de comprobación en la rama de pruebas (Odoo.sh)

1. Instalar el módulo y revisar *Ajustes › Antifraude de IBAN*; asignar el responsable.
2. Revisar quién tiene «Validar cuentas bancarias» y validar las cuentas de proveedores habituales
   (llamando antes si hay dudas).
3. Subir 5-10 facturas reales en PDF de proveedores habituales: deben quedar en *IBAN de confianza* o
   *Sin IBAN en el documento*.
4. Duplicar una de esas facturas cambiando el IBAN del PDF: debe saltar la alerta, la actividad y el
   bloqueo al confirmar y al registrar el pago.
5. Probar una factura que entre por el correo de facturas (alias del diario de compras).
6. Probar una factura escaneada (imagen): debe quedar *Sin IBAN en el documento* sin bloquear.
7. Verificar a mano una alerta con y sin «Añadir el IBAN al proveedor».

## Límites conocidos

- Los PDF escaneados (solo imagen) no tienen texto: el módulo no puede leer su IBAN y no bloquea.
- Solo se comprueban facturas en borrador; se leen hasta 5 PDF por factura y 10 páginas por PDF.
- Facturas con varios IBAN del proveedor: se exige que todos sean de confianza.

## Próximos pasos

- Adaptación a Odoo 16 (Grupo Nexta): en la 16 no existe el permiso «Validar cuentas bancarias» ni el
  bloqueo de pagos, así que la versión 16 debe incluirlos.
- Opcional: comparar el dominio del remitente del correo con el del proveedor.
