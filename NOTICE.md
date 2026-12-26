# Procedencia y licencias

Savia2 0.1.0, edición inicial para Linux. Se aplica la licencia [MIT](LICENSE) a las contribuciones de Savia2. Los recursos de terceros conservan sus avisos. Revisa licencias y permisos antes de publicar material de otro origen.

## Savia

La colección histórica procede de [Savia en la revisión 8cf541c](https://github.com/gonzalezpazmonica/savia/tree/8cf541cf0a3ceb37fa66ee3d27f4ca03a8571ecd), bajo su licencia MIT. Se conserva el aviso de PM Workspace Contributors. El índice incluye rutas, identificadores Git de contenido y metadatos seleccionados. Resume una revisión determinada. No garantiza que los recursos sigan disponibles ni acredita su calidad.

| Tipo de recurso | Cantidad |
|---|---:|
| Scripts | 1.261 |
| Comandos | 557 |
| Reglas | 354 |
| Skills | 157 |
| Hooks | 146 |
| Plugins | 95 |
| Agentes OpenCode | 83 |
| Agentes Claude | 75 |
| Contratos | 19 |
| Recursos del entorno de ejecución | 4 |
| **Total** | **2.751** |

Las fichas de catálogo conservan enlaces de procedencia en `capability.json`. El cálculo temporal se adapta del procedimiento SE-366 de Savia. La revisión de premisas y la consulta de vigencia continúan el piloto de transferencia de capacidades. El formato de paquete es experimental y abierto a revisión.

## Savia Cortex

El núcleo de datos procede de [Savia Cortex en la revisión 745db9e](https://github.com/gonzalezpazmonica/savia-cortex/tree/745db9eadbbe2218c49775869588b14169758c96). Se distribuye con su [licencia MIT](vendor/cortex/LICENSE), [nota de alcance](vendor/cortex/ORIGEN.md) y manifiesto de huellas. Los archivos fuente TypeScript se conservan sin cambios. El paquete ESM reducido evita pedir dependencias del servidor que no están incluidas. Savia2 desarrolla por separado su adaptador de lectura y mantenimiento.

## Referentes

[Microsoft Freehand](https://github.com/microsoft/FreeHand) inspira la minimización del contexto, la libertad de método y la visibilidad de recursos. Se ha estudiado su diseño sin incorporar su código. Claude Code, Python, Node.js y el servidor externo MCP se obtienen por separado. El ZIP no contiene binarios de proveedores.
