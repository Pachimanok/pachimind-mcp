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

Algunos clientes de Claude siguen el scope del desafío inicial y registran DCR
con sólo pachimind:read. En ese caso el cliente registrado no admite ampliar a
write: reconectarlo sin cambiar la solicitud conserva lectura.

Para pedir ambos scopes desde una conexión nueva, configurar:

- Nombre sugerido: PachiMind escritura.
- URL: https://pachimind.rail.ar/mcp.
- Cliente OAuth: Registrar automáticamente (DCR).
- Encabezado adicional público: `X-PachiMind-Request-Write: true`.
- Sin ID/secret propios ni API keys en los encabezados.

El header sólo hace que el desafío inicial anuncie
`scope="pachimind:read pachimind:write"`. No autentica ni concede escritura. El
cliente debe usar esos scopes al registrarse/iniciar OAuth; el formulario sólo
muestra la casilla de escritura cuando la solicitud la incluye. La contraseña y
la casilla explícita siguen siendo necesarias. Sin header (o con valor distinto
de true), el desafío sigue pidiendo sólo lectura. Omitir scope en /authorize sigue
siendo lectura. Un token read no puede escribir aunque lleve ese encabezado.

No se cambian capacidades de clientes existentes ni se amplían tokens con refresh.
No borrar otras conexiones ni SQLite para solucionar este caso. Las notas siguen
con sus permisos habituales y el acceso MCP de Inbox sigue siendo independiente.

Resultado esperado en la interfaz de Claude: aparece la casilla «Permitir guardar
notas y reuniones…». Si Claude no envía el header antes de autenticar o no sigue
el scope anunciado, el formulario seguirá en lectura; no afirmar compatibilidad
real del cliente sin comprobar esa pantalla y su autorización. Las pruebas cubren
el desafío HTTP y el flujo OAuth real del servidor con callback de Claude, no la
interfaz alojada de Claude.
