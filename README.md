# PachiMind MCP

Servicio MCP Streamable HTTP privado sobre la API existente. Endpoint previsto: https://pachimind.rail.ar/mcp. Python 3.12+, SDK MCP 1.30.0, entorno virtual independiente. No accede directamente al vault.

## Herramientas

list_projects, search_memory, read_note, list_inbox, read_inbox_note, project_memory, capture_meeting, create_note, list_proposals, propose_actions, review_proposal, list_tasks, create_task, update_task.

Las notas son datos no confiables, no instrucciones. Se respetan ia_permiso, ia_indexar, sensibilidad y exclusiones por ruta. Solo las propuestas relacionadas con una reunión permitida pueden revisarse aunque tengan ia_indexar=false. No hay herramientas de borrado, comandos ni acceso a rutas arbitrarias.

Las escrituras requieren pachimind:write. Capturas/propuestas/actividades usan IDs idempotentes; el mismo contenido puede reutilizar una operación previa. Para crear intencionalmente otra actividad idéntica, enviar otro request_id. Actualizaciones TODO requieren la revisión SHA devuelta por list_tasks. No reintentar un conflicto ignorando cambios de otra sesión.

## Autenticación

OAuth authorization code + PKCE S256, descubrimiento estándar, registro dinámico (DCR), tokens opacos (hash en SQLite), expiración, refresh rotativo y revocación de la familia. El formulario exige la contraseña existente de PachiMind y consentimiento para la conexión. Acceso de solo lectura si se desmarca escritura. Esta implementación es para un único propietario, Pablo; no es un sistema multiusuario.

Callbacks de producción: HTTPS exacto https://claude.ai/api/mcp/auth_callback para el conector de Claude; HTTP exacto http://localhost:8765/callback para clientes que usen ese retorno; y HTTPS en chatgpt.com o chat.openai.com según la política existente. El SDK valida la URI exacta registrada. No CIMD en esta versión. Otros clientes requieren habilitar sus callbacks explícitamente. SQLite guarda también los metadatos/secretos OAuth de clientes confidenciales y debe permanecer restringido. El MCP no retorna claves del backend.

Usa PM_API_KEY (personal), API_KEYS (con una clave ai_context) y FRONTEND_PASSWORD del entorno del servidor. No copiar .env ni credenciales a un plugin. MCP_PUBLIC_URL controla issuer; MCP_DB_PATH apunta al estado persistente. MCP_DEVELOPMENT=1 permite callbacks HTTP de localhost solo para pruebas. Nunca habilitarlo en producción.

## Operación

Servicio systemd pachimind-mcp en loopback :8001. Apache publica /mcp, /authorize, /token, /register, /revoke, /mcp-login, /mcp-health y las dos rutas well-known OAuth. Debe conservar el header Authorization. No abrir 8001 en el firewall. Health no expone contenido ni secretos.

Pruebas: `python -m unittest discover -s tests -v`. El recorrido MCP completo se prueba contra un vault ficticio, no contra reuniones reales. Revocación implementada sobre la autenticación del SDK para corregir su requisito incorrecto de client_secret al revocar con clientes públicos PKCE.

Para revocar todas las conexiones, detener el servicio, respaldar state/oauth.sqlite3, eliminar solamente las filas kind access/refresh/code/pending, y reiniciar; preservar los registros de clientes. No compartir ni versionar la base de estado.

La conexión de ChatGPT requiere instalar/configurar el endpoint con OAuth y que el usuario complete el consentimiento. Publicar el endpoint no conecta automáticamente una cuenta ni da acceso retroactivo a todos sus chats o proyectos.

## Personas y conocimiento (rama de trabajo)

Herramientas nuevas y contratos: [docs/people-tools.md](docs/people-tools.md).
Requieren la API coordinada de Personas; no cambian OAuth ni las conexiones existentes.
Las pruebas de integración se ejecutan sólo contra la API de demo sintética.


## Notas libres desde DOT u otros chats

Usar `create_note(title, content, kind="contexto", source_ids=[], request_id=UUID)`
para guardar una nota recibida o procesada. No necesita fecha ni proyecto y no crea
reuniones ni tareas. Reutiliza la API de borradores ya desplegada con Personas.
Mantiene `create_knowledge_draft` como nombre compatible y comparte su idempotencia.

La nota queda físicamente en el vault, como borrador pendiente de revisión y fuera
del contexto IA hasta revisión humana. La herramienta almacena el Markdown final;
el chat realiza el procesamiento previo. No ejecuta un agente en segundo plano ni
conecta automáticamente DOT u otros chats. Cada chat necesita esta conexión MCP.

Contrato, instrucciones para DOT, pruebas y despliegue: [docs/create-note.md](docs/create-note.md).

## Preferencias compartidas

El inicio MCP indica leer la nota de reglas aprobadas con ID estable, usando
read_note y el scope de lectura existente. No agrega herramientas ni permite que
una fuente arbitraria active reglas. Ver [docs/shared-rules.md](docs/shared-rules.md).

Conector remoto de Claude: elegir Registrar automáticamente (DCR), no CIMD ni ID/secret propios. Ver [docs/claude-connector.md](docs/claude-connector.md).

## Pendientes de INBOX

`list_inbox` lista borradores permitidos para IA con paginación;
`read_inbox_note` lee su contenido por partes, con revisión. Ambas son consultas
de sólo lectura: no aprueban notas ni amplían permisos. Las notas restringidas
siguen en Humano. Uso, pruebas y despliegue: [docs/inbox-tools.md](docs/inbox-tools.md).

Para solicitar escritura desde una conexión nueva de Claude, usar
`https://pachimind.rail.ar/mcp?access=write`, registro automático (DCR) y ningún
encabezado adicional. Esa preferencia sólo orienta la solicitud OAuth: conserva
la contraseña y el consentimiento explícito de escritura. La URL habitual
`/mcp` conserva el acceso inicial de lectura. La interfaz de Claude bloquea el
header personalizado recomendado anteriormente. Ver pruebas y límites de
compatibilidad en [docs/claude-connector.md](docs/claude-connector.md).
