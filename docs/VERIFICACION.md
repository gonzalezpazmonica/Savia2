# Verificación de Savia2 0.1.0

## Qué cubre esta entrega

| Comprobación | Método y alcance |
|---|---|
| CLI y módulos de Savia2 | 30 pruebas en Linux con datos sintéticos, Python 3.12 y Node.js 22.16.0 y 24.24.0 |
| Cortex integrado | El motor real crea la base, observa, busca, corrige y retira. Se comprueban lecturas, transacción, límites, recibos, marca de retirada y exportación sellada. Al recuperar una copia antigua en otro destino sintético con la marca y el diario actuales, la nota retirada sigue oculta y la independiente vuelve a estar disponible |
| Fallo después de confirmar | Una excepción simulada tras aplicar la transacción deja la operación sin confirmar. La reconciliación recupera un único registro |
| Cortex separado | Prueba del servidor MCP real sobre stdio y la CLI de la revisión 745db9e, con una identidad y base temporales |
| Cliente Claude | Binario de Claude Code 2.1.358 en modo de impresión con un servidor de respuestas sintéticas local. Se observó la instrucción del proyecto, la expansión de ambos comandos y los roles indicados por separado. Se comprobó una llamada de herramienta al inicio |
| Entrega y revisión | El ejemplo de delegación usa un acta ficticia. Cambiar la entrega, retirar la fuente, cambiar la capacidad o caducar el mandato invalida el resultado |
| Coste real de la suscripción | Sin medir. No se usó ninguna cuenta real, inferencia remota ni cuota de la operadora |

El arranque con un servidor simulado prueba la carga de instrucciones y la integración del cliente. Quedan fuera la calidad de respuesta de un modelo real, el consentimiento interactivo de tu instalación, perfiles externos, versiones no ensayadas y la capacidad del modelo para respetar instrucciones en todos los casos.

## Cómo repetir

Desde la raíz, ejecuta las comprobaciones ordinarias.

```bash
./savia doctor
./savia demo
python3 -B -m unittest discover -s tests -v
```

Si no hay un Node compatible, las pruebas nativas de Cortex se indican como omitidas. En una instalación de desarrollo, para probar una copia de confianza del servidor de Cortex con sus dependencias ya instaladas, ejecuta `python3 -B tests/probar_mcp.py --repo ../savia-cortex`. Se crea una base efímera y se elimina al salir. Esta prueba ejecuta código de ese repositorio. Revisa la versión previamente.

## Cuánto se añadió al primer envío

Una prueba opcional mide la primera petición de Claude Code con la misma ruta temporal y dos configuraciones. A usa una carpeta vacía. B añade los archivos de instrucciones, dos agentes, dos comandos, una guía de muestra y el índice histórico. Se usan perfiles temporales limpios, sin MCP configurado por el usuario, con la memoria automática desactivada y una respuesta simulada en la interfaz local. Se cuentan bytes UTF-8 del JSON compacto de cada campo tras leer la petición.

| Campo | A en bytes | B en bytes |
|---|---:|---:|
| `system` | 5.295 | 5.295 |
| `messages` | 10.424 | 13.185 |
| `tools` | 31.486 | 31.486 |
| **Suma observada** | **47.205** | **49.966** |

En dos repeticiones la diferencia fue **2.761 bytes**. Se observaron doce definiciones de herramienta en ambos casos. En B apareció la instrucción del proyecto. No se detectaron los dos marcadores de control de la guía y del inventario. La cifra depende de la versión y del entorno. Esta prueba no mide cabeceras, carga total de red, tokens, comportamiento del modelo ni ahorro respecto a Savia.

Para repetir la medición usa en una terminal independiente `python3 -B tests/medir_arranque.py`. El ensayo requiere un comando `claude` disponible en PATH y permiso para abrir un puerto efímero en 127.0.0.1. No necesita cuenta. Una configuración de organización que fuerce otro servidor o autenticación puede impedir la simulación.

## Límites deliberados

- Un archivo de instrucciones orienta al cliente. Los permisos efectivos siguen correspondiendo al sistema, al cliente y al servicio. Las herramientas de agentes con Read no confinan la lectura a rutas a nivel de sistema operativo.
- El historial privado es editable por su propietario. No es un registro de auditoría inmutable. El contraste por huella y dos nombres diferentes no prueban identidad ni independencia.
- El modo gestión corresponde al ámbito seleccionado. Un servidor remoto de solo consulta o propuestas requiere una vía de escritura autorizada independiente. No se configura acceso al sistema de otra persona.
- La entrega incluye métodos y controles de ejemplo. Una evaluación ciega del modelo se realiza aparte. La restauración de una instalación real y los cambios de esquema son operaciones del proyecto Cortex.

[Instrucciones de proyecto](https://code.claude.com/docs/en/memory) · [Comandos manuales](https://code.claude.com/docs/en/skills) · [Agentes](https://code.claude.com/docs/en/sub-agents) · [CLI](https://code.claude.com/docs/en/cli-reference) · [Línea de estado](https://code.claude.com/docs/en/statusline) · [Contrato de lote de Cortex](https://github.com/gonzalezpazmonica/savia-cortex/blob/745db9eadbbe2218c49775869588b14169758c96/src/batch.ts)
