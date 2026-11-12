# Claude: conector remoto OAuth

Configuración de la interfaz del cliente:

- URL: https://pachimind.rail.ar/mcp
- OAuth: Registrar automáticamente (DCR).
- No elegir identidad publicada/CIMD: el servidor no la implementa.
- No ingresar ID/secret propios ni encabezados con credenciales internas.
- Completar el formulario OAuth de PachiMind y elegir lectura o autorizar escritura.

Se reprodujo en producción el rechazo de DCR para el callback HTTPS de Claude:
HTTP 400, invalid_redirect_uri. Se agrega sólo la URI exacta
https://claude.ai/api/mcp/auth_callback. No se autorizan otros paths, query strings,
fragmentos, credenciales en URL, puertos alternativos o subdominios. Se mantiene la
política existente de ChatGPT y del callback local exacto; no habilitar desarrollo
en producción para solucionar una conexión.

Esto no amplía scopes globales, no autoriza escritura sin consentimiento y no
modifica permisos del vault ni las conexiones existentes. Mantiene PKCE S256,
validación de resource, CSRF, expiraciones, refresh y revocación. No se implementa
CIMD ni un cliente OAuth global con secretos compartidos.

Pruebas: registro y flujo completo PKCE con callback de Claude, read sin posibilidad
de guardar y read+write sólo después de consentimiento explícito. Se rechazan diez
variantes del callback y siguen las regresiones existentes (40 pruebas totales,
seis integraciones omitidas si no se inicia la API sintética).

Despliegue: sólo auth.py, sobre su SHA previo conocido, con respaldo privado,
pruebas del paquete exacto y reinicio MCP. Conservar SQLite y clientes ajenos.
Verificar DCR del callback y flujo PKCE real con un cliente temporal read; revocar
y limpiar sólo ese cliente. Ninguna nota ni tarea real es necesaria para el diagnóstico.
Rollback: restaurar auth.py anterior del respaldo y reiniciar MCP. No borrar OAuth
ni notas. Nuevos clientes de Claude podrían no reautorizar hasta volver a habilitar
el callback; no revocar indiscriminadamente conexiones existentes.

La prueba automatizada valida el servidor y callback. El usuario debe confirmar la
conexión desde Claude: completar OAuth y luego pedir leer la nota de reglas vigentes
con read_note, limit=20000. No afirmar conexión real de Claude antes de esa prueba.

## Pedir escritura explícitamente desde Claude

Claude rechaza el encabezado personalizado `X-PachiMind-Request-Write` antes de
conectar. Quitar ese encabezado; no usar encabezados aprobados con otro propósito
para transportar esta opción. La receta anterior con ese header no es compatible
con la interfaz de Claude observada el 12/11/2026.

Para solicitar escritura sin encabezados personalizados, crear una conexión nueva:

- Nombre sugerido: PachiMind escritura.
- URL: `https://pachimind.rail.ar/mcp?access=write`.
- Cliente OAuth: Registrar automáticamente (DCR).
- Sin ID/secret propios ni encabezados adicionales.
- Completar OAuth y marcar explícitamente «Permitir guardar notas y reuniones…»
  sólo si se desea escritura; dejarla sin marcar conserva lectura.

`access=write` es una preferencia pública de conexión que cambia únicamente el
scope del desafío inicial HTTP 401 a `pachimind:read pachimind:write`. El cliente
selecciona esos scopes mediante el mecanismo estándar de MCP. No es una clave ni
una concesión. La metadata mantiene el recurso canónico `https://pachimind.rail.ar/mcp`:
la preferencia no se agrega al recurso de OAuth, códigos ni tokens.

La URL habitual `/mcp` sigue anunciando sólo lectura en el desafío inicial. La
metadata sigue ofreciendo ambos scopes. Omitir scope en /authorize sigue pidiendo
lectura. Un token read no puede escribir aunque se use la URL con `access=write`;
el refresh no permite ampliar scopes. La contraseña, PKCE S256, CSRF, validación
de recurso y restricciones por nota se conservan.

Es necesaria una conexión nueva porque las registradas anteriormente por Claude
con sólo lectura no admiten solicitar write. No borrar otras conexiones ni SQLite,
ni modificar sus registros para ampliar permisos.

Verificación automatizada: cliente OAuth real del SDK MCP instalado, sin header
personalizado, recorre el desafío, descubrimiento, DCR, PKCE y canje con el callback
exacto de Claude. Comprueba recurso canónico, solicitud read+write, casilla sin
marcar, rechazo/aceptación de escritura y bloqueo de escrituras antes de llamar a
la API. También verifica la conexión habitual de lectura. Todo usa datos ficticios.

Pendiente de confirmación en Claude: que conserve la query de la URL al conectar,
que muestre la casilla OAuth y que finalice la conexión. Las pruebas del SDK no
prueban la interfaz alojada de Claude. Si continúa apareciendo sólo lectura,
contrastar los scopes de la solicitud entrante; no prometer compatibilidad del
cliente ni ampliar permisos automáticamente.

Referencia: [MCP Authorization — Scope Selection Strategy](https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization#scope-selection-strategy).
