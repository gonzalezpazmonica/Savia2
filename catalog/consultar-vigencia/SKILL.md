---
name: consultar-vigencia
description: Reconstruye qué constaba como vigente al cierre de un día en una selección autorizada de decisiones con correcciones fechadas. Úsala para comparar lo conocido en fechas distintas.
license: MIT
compatibility: Python 3.10+ para el cálculo local. Solo usa la biblioteca estándar.
metadata:
  version: "0.1.0"
---

# Consultar vigencia

Recibe por entrada estándar un objeto con `as_of` (día UTC) y `facts`. Cada fila representa una versión. El [ejemplo](examples/plan.json) muestra los campos. La persona que prepara la vista comprueba los permisos y las retiradas antes de entregar los datos. Si una fuente ha dejado de estar autorizada, excluye su contenido también de las consultas históricas.

Ejecuta desde esta carpeta con una copia revisada.

```sh
python3 -I -B scripts/as_of.py < examples/plan.json
```

Por cadena, elige la última versión conocida hasta ese día. Conserva solo las que estaban vigentes ese mismo día, con ambos extremos incluidos. Una corrección futura no cambia la respuesta histórica. Si la última versión conocida no aplica, la anterior tampoco vuelve a estar vigente por defecto.

Devuelve las versiones seleccionadas y su procedencia. Una lista vacía significa que la vista no aporta un valor aplicable. La salida representa lo registrado en la vista, que puede contener errores. Si hay fuentes independientes en conflicto, presenta ambas. Deja el juicio sobre su validez a quien tenga la responsabilidad.

La proyección usa fechas diarias. Para consultar dos fechas independientes, una para el mundo y otra para el conocimiento, hace falta otra operación. No envíes el expediente al modelo por defecto. El programa solo lee la entrada, calcula e imprime.

[Procedencia · Savia SE-366, operación as-of](https://github.com/gonzalezpazmonica/savia/blob/8cf541cf0a3ceb37fa66ee3d27f4ca03a8571ecd/scripts/ledger-bitemporal.py). Adaptación para el piloto. Se han excluido la escritura y la corrección del registro.
