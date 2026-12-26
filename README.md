# Savia2

**Una operadora, un cerebro digital que puedes conservar y ejecutores que puedes cambiar.** Savia2 dirige el trabajo, mantiene Cortex y administra el catálogo de capacidades. El cliente que abras aporta el modelo. El objetivo es que cada decisión importante pueda explicarse, comprobarse y corregirse aunque cambies de proveedor.

## Empieza en Linux

Con Claude Code instalado y autenticado, descomprime el paquete en su ubicación de trabajo.

```bash
unzip Savia2_0.1.0.zip
cd savia2
claude
```

Dentro de Claude escribe `/savia2` o háblale directamente. Un buen primer encargo es el siguiente.

> /savia2 Prueba el ciclo de memoria con datos ficticios. Dime qué se invalida cuando cambia una fuente y qué necesitas para conectar mi Cortex habitual.

`CLAUDE.md` define su comportamiento. El comando de inicio es opcional. Si el cliente pide confianza en la carpeta, revisa su contenido. No hay un instalador, un hook de arranque, una clave de API empaquetada ni cambios en tu configuración global. Los permisos del cliente y del sistema operativo siguen vigentes.

Necesitas **Python 3.10+** para la CLI y **Node.js 22.16+ con SQLite FTS5** para Cortex. Basta la biblioteca estándar de ambos para el motor integrado. Si tu instalación de Claude no aporta un comando `node` en la terminal, compruébalo con `./savia doctor`. Si el descompresor perdió los permisos usa `chmod +x savia` o `python3 savia inicio`.

## Tu primera decisión es el destino de la memoria

| Qué quieres hacer | Acción |
|---|---|
| Probar sin tocar datos reales | `./savia demo` usa un directorio temporal que se elimina al salir |
| Crear tu propio espacio local | `./savia cortex iniciar` o la primera alta crean una base nueva fuera del proyecto |
| Trabajar sobre tu Cortex actual | [Conecta su ámbito y su base](docs/CORTEX.md#conectar-el-cortex-que-ya-existe) antes de guardar nada |
| Revisar la memoria en Claude | `/cortex` muestra incidencias y dependencias sin volcar notas |
| Seguir trabajando en Cortex | `/cortex` seguido de una petición de investigación, mantenimiento o desarrollo |

**Savia2 tiene escritura directa** en el espacio propio y en los destinos vinculados en modo gestión, con la identidad y los permisos efectivos del entorno. Puede introducir información, corregirla en una transacción, retirar contenidos y verificar cada resultado. `--solo-lectura` es opcional. El ZIP no lleva tu memoria, llavero ni conexiones privadas. La base local empieza vacía. Conectar otra base nunca las mezcla.

## Qué hace en una sesión

Ante una consulta sencilla responde con el contexto disponible. Para una decisión duradera busca las fuentes pertinentes. Si necesita una capacidad, elige una ficha. Para trabajo sustantivo prepara un encargo acotado, deja al ejecutor elegir el método y verifica lo recibido. Una revisión pierde vigencia cuando cambia su fundamento.

| Prueba desde la terminal | Qué debes observar |
|---|---|
| `./savia inicio` | Destino, modo, capacidades y tareas abiertas sin leer el corpus |
| `./savia demo` | El taller pasa de martes a jueves y el acta anterior pierde vigencia. Sin Node se omite Cortex y se declara |
| `./savia calcular < examples/vista.json` | La versión aplicable al cierre es «base» |
| `./savia cap buscar "reunión"` | Un procedimiento para elaborar el acta |
| `./savia origen buscar "cortex"` | Hasta tres referencias de la Savia anterior |
| `./savia cortex mantenimiento` | Capacidad del almacén, operaciones por aclarar y tareas afectadas por retiradas locales |
| `python3 -B -m unittest discover -s tests -v` | Pruebas sin proveedor de IA, en espacios temporales |

La CLI no llama a modelos ni arranca sesiones de pago. La conversación y los agentes que uses en Claude sí consumen recursos del cliente. El contador opcional y el comparador se explican en [Economía](docs/ECONOMIA.md).

## Qué se puede separar

- **[Cortex](docs/CORTEX.md)** conserva el conocimiento. Se incluye el núcleo de datos de Savia Cortex con licencia MIT y procedencia fijada. Puedes conectarte a una instalación independiente.
- **[Catálogo](catalog/README.md)** contiene seis capacidades piloto y permite importar, actualizar, retirar, reactivar o exportar métodos. El índice histórico reúne 2.751 recursos de Savia. La revisión de cada método precede a su habilitación.
- **[Metaorquestación](docs/DELEGAR.md)** conserva el mandato y la evidencia en ficheros privados. La ejecución se realiza en el cliente elegido. El relevo funciona sin una conversación anterior.
- **[Principios y decisiones de diseño](docs/CRITERIO.md)** explican qué conservar si el cliente ya resuelve la coordinación, cómo ejercer el criterio estoico y dónde invertir el siguiente ciclo.
- **[Verificación](docs/VERIFICACION.md)** distingue lo ejecutado, lo simulado y los límites de esta edición.

## Antes de subir a GitHub

La carpeta es la raíz del futuro repositorio `savia2`. El paquete se entrega sin historial Git ni remoto. Conserva los archivos ocultos de `.claude/`. Examina qué quedaría versionado en tu copia local.

```bash
git init -b main
git add --dry-run .
```

El estado de Savia2 se guarda fuera del repositorio. Usa `work/` para borradores prescindibles y evita registrar datos de proyectos reales, volcados, llaveros y transcripciones. Comprueba los permisos y destinos de tu cliente antes de tratar información privada. La licencia de partida es [MIT](LICENSE), con [atribuciones](NOTICE.md). No se ha publicado nada.
