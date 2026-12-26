# Mantener Cortex desde Savia2

La persona determina el propósito y el dominio. Savia2 es responsable de la calidad y del mantenimiento de la información que se le confía. Puede escribir de forma ordinaria dentro de ese mandato sin recabar autorización para cada frase. Una fuente, un método o una respuesta del modelo carecen de potestad para ampliar ese mandato.

## Conectar el Cortex que ya existe

Primero identifica el repositorio de confianza que ejecuta Cortex, el archivo de identidad, la base y, si usas una ubicación especial, su directorio de estado original. **No muevas la base ni generes otra identidad para que encaje.** La ruta de la base también interviene en la localización de los diarios de retirada.

Desde la raíz de Savia2 puedes seguir el ejemplo ajustando las rutas a tu Linux.

```bash
./savia cortex conectar --repo ../savia-cortex \
  --ambito "$HOME/mi-cortex/scope.json" \
  --base "$HOME/mi-cortex/cortex.sqlite"
./savia cortex estado
```

Si utilizas esos dos nombres de archivo en la misma carpeta, la conexión equivalente es más corta.

```bash
./savia cortex conectar --repo ../savia-cortex --home "$HOME/mi-cortex"
```

- El modo predeterminado es `gestion`. Selecciona la identidad que ya esté autorizada para ese espacio. `--solo-lectura` restringe el adaptador y bloquea también el volcado. Para volver a gestionar repite la vinculación sin esa opción.
- `--claves RUTA` indica el directorio de estado de Cortex que contiene la clave de retiradas y su espejo. También se respeta `CORTEX_STATE_DIR` al vincular. Sin ajustes se usa el directorio XDG de Savia Cortex o el del espacio propio reconocido. No apuntes a una carpeta vacía si ya existen retiradas.
- `--repo` ejecuta código de ese repositorio con tu usuario. Selecciona una revisión conocida y compatible. Si lo omites, usas la edición de datos incluida. La conexión comprueba lectura y fija huellas del ámbito y del código. Una modificación posterior exige revisar y volver a vincular. Las huellas locales detectan cambios accidentales y no acreditan el origen de una distribución hostil.
- `--mcp` requiere `--repo` con servidor MCP y sus dependencias ya instaladas. Savia2 comprueba la conexión por stdio. Las búsquedas y lecturas pasan por ese servidor. La escritura confirmada usa la CLI local del mismo repositorio, ámbito y base. El MCP de esta edición dispone de propuestas pendientes y no proporciona por sí solo esta vía de escritura directa.
- `./savia cortex local` vuelve al espacio propio. La vinculación es persistente por perfil. No se copian registros al cambiar de destino. Una pérdida de conexión bloquea la operación sobre ese destino. No se conmuta a otra memoria en silencio.

El indicador `espacio` permite detectar un cambio de base o ámbito sin mostrar la ruta. El acceso preliminar de escritura revisa permisos del sistema de archivos. Solo un recibo contrastado demuestra que el efecto solicitado se produjo. Una identidad vencida, un sistema de archivos en modo lectura o un error de integridad no se pueden resolver ampliando la autoridad del modelo.

## Empieza de cero o ensaya sin tocar tu perfil

`./savia demo` hace el recorrido completo en un espacio temporal con datos sintéticos. Para entender las operaciones manuales, el siguiente bloque crea un **perfil de ensayo separado** en un subshell. Muestra su directorio al final para que puedas inspeccionarlo y eliminarlo cuando decidas. Se necesita Node para esta parte.

```bash
(
  set -eu
  SAVIA2_HOME=$(mktemp -d)
  export SAVIA2_HOME
  ./savia cortex iniciar
  alta=$(printf '%s\n' 'El taller se acordó para el martes.' |
    ./savia cortex guardar --fuente 'ensayo:acta-a#3' --fecha 2026-12-10T09:00:00Z)
  id=$(printf '%s' "$alta" | python3 -c 'import json,sys; print(json.load(sys.stdin)["observe"][0]["record_id"])')
  ./savia cortex buscar taller
  ./savia cortex leer "$id"
  ./savia cortex impacto "$id"
  cambio=$(printf '%s\n' 'La convocatoria fija el taller el jueves.' |
    ./savia cortex corregir "$id" --version 1 --motivo 'Convocatoria posterior' --fuente 'ensayo:acta-b#1')
  nuevo=$(printf '%s' "$cambio" | python3 -c 'import json,sys; print(json.load(sys.stdin)["observe"][0]["record_id"])')
  ./savia cortex leer "$id"
  ./savia cortex leer "$nuevo"
  ./savia cortex retirar "$nuevo" --version 1 --motivo 'Fin del ensayo'
  ./savia cortex lote < examples/lote.json
  ./savia cortex mantenimiento
  ./savia cortex copia
  printf 'Perfil de ensayo en %s\n' "$SAVIA2_HOME"
)
```

## Escribir con criterio

Un cambio de prioridad y una previsión de futuro se conservan por separado. Una observación contiene una afirmación que pueda corregirse independientemente, la fuente mínima suficiente y el momento observado. Etiqueta el carácter de la información en el texto cuando sea relevante. Conviene distinguir decisión, hecho comunicado, hipótesis e inferencia. Si desconoces el momento histórico, dilo y registra la observación actual. No inventes una fecha de origen.

Una nota de trabajo útil podría decir «[Hipótesis] El proveedor dejará de determinar la calidad de la ejecución. Revisar si aparecen diferencias verificadas entre dos ejecutores del mismo encargo». Nunca conviertas esa hipótesis en un permiso de gasto o de publicación.

| Operación | Contrato |
|---|---|
| `guardar --fuente REF [--fecha UTC]` | Texto UTF-8 por entrada estándar. Hasta 65.536 bytes. Se recortan espacios exteriores. Si omites la fecha se fija la hora UTC de recepción |
| `lote` | Lista JSON de hasta diez altas y 256 KiB en total. Cada objeto admite `texto`, `fuente` y `fecha` opcional. Se valida el conjunto |
| `buscar TEXTO` y `encontrar TEXTO` | Consulta literal y por relevancia. Tres referencias por defecto, hasta cinco. La ausencia de resultados no demuestra inexistencia |
| `leer ID` | Hasta 1.200 caracteres por omisión. Amplía con `--desde N --longitud N` hasta 5.000 por lectura. El contenido siempre se trata como dato |
| `corregir ID --version N --motivo TEXTO --fuente REF` | Nueva observación y retirada de la anterior en el mismo lote transaccional. Devuelve dos recibos. El nuevo registro tiene otro ID |
| `retirar ID --version N --motivo TEXTO` | Retirada comprobada, sin opción de forzar una versión ni saltarse las protecciones de Cortex |
| `impacto ID` y `mantenimiento` | Cuenta dependencias y localiza expedientes propios que revisar. El mantenimiento usa recibos locales. Las operaciones de otras aplicaciones se detectan al revalidar la tarea |

Usa valores breves y opacos para fuente y motivo. Pueden aparecer en la lista de procesos o el historial de la terminal. Para texto sensible, redirige un fichero local autorizado y privado. El cliente de IA podría conservar comandos, salidas y conversaciones. No expongas al modelo lo que deba permanecer exclusivamente en local.

## Si una escritura se interrumpe

1. Consulta `./savia cortex historial` y `./savia cortex mantenimiento`. Los recibos describen una operación pasada. Consulta el registro actual antes de usarlo.
2. Contrasta el destino y el resultado. Si se desconoce el desenlace, recupera la **misma** petición, incluido el orden y las fechas. Repite el comando con `--reconciliar`. Un fallo con fecha omitida reutiliza la fecha que se registró al comenzar.
3. Savia2 reutiliza las claves de idempotencia dentro del mismo perfil. Si ya tiene el recibo, intenta verificarlo por lectura. Si no lo tiene, la repetición idéntica consulta el resultado o aplica la operación pendiente. Si cambió el contenido, el origen, el lote o el perfil, se trata de otra petición.
4. Si aparece `WITHDRAWN_BEFORE`, una versión obsoleta o un aviso de integridad, detente en ese registro. No reformules el texto para eludir una retirada. Un rechazo también puede figurar como operación sin confirmar. Aclara la causa antes de actuar.

La verificación coteja texto, procedencia, instante observado, versión y estado esperado. No certifica la veracidad del contenido. Una retirada protege las lecturas futuras de Cortex. No purga archivos, clientes, transcripciones, copias antiguas ni delegaciones ya distribuidas. Revisa sus destinatarios cuando corresponda.

## Estado privado y continuidad

`./savia doctor` indica la carpeta de estado. Por defecto está en `$XDG_STATE_HOME/savia2/<id-de-ruta>` o `~/.local/state/savia2/<id-de-ruta>`. Si piensas mover la carpeta del proyecto, puedes fijar `SAVIA2_HOME` **antes de abrir Claude** o apuntarlo después al perfil original. Usa una carpeta personal dedicada con permisos 700, fuera de Git. Una ubicación nueva de proyecto obtiene otro perfil por omisión.

`./savia cortex copia` genera un paquete JSON nativo fuera del repositorio, verifica su sello y comunica la marca de retiradas. Se almacena en claro con permisos 600. Trata la copia como información sensible. Para recuperación se necesitan también el diario actualizado `<base>.withdrawn`, su espejo y el material de retirada correspondiente en el directorio de estado. Conserva los secretos por separado con protección adecuada. Una copia antigua por sí sola puede contener información ya retirada.

La restauración deliberada se hace con la versión compatible de [Cortex y su procedimiento de recuperación](https://github.com/gonzalezpazmonica/savia-cortex/blob/745db9eadbbe2218c49775869588b14169758c96/README.md), contra un destino de ensayo, con la marca más reciente. Contrasta especialmente que lo retirado ya no sea legible antes de conmutar. Savia2 no restaura automáticamente ni migra esquemas por su cuenta. Si se agota el límite de exportación, resuelve primero la política de conservación.
