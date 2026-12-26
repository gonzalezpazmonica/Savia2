# Catálogo de capacidades

Cada carpeta contiene un procedimiento transferible. La ficha describe entradas, salida, límite y caso de control. Solo las seis ediciones integradas se incluyen de partida. La edición y la huella viajan con el mandato. El dominio, los datos de trabajo y la autoridad se resuelven al utilizarlo.

| ID | Valor que aporta | Cómo se comprueba |
|---|---|---|
| `consultar-vigencia` | Reconstruir qué constaba a una fecha de corte | Programa local fijado por huella y caso temporal |
| `revisar-premisas` | Identificar conclusiones que pierden fundamento | Casos plan y archivo con clave externa |
| `contrastar-fuentes` | Separar evidencia, repetición y contradicción | El caso mínimo contiene una sola fuente independiente |
| `acuerdos-reunion` | Separar compromisos de propuestas sin atribuir responsables imaginarios | T2 es acuerdo, T1 sigue abierto |
| `cambio-revisable` | Diseñar un parche y una verificación específica | El cambio debe respetar el alcance de la ficha |
| `evaluar-capacidad` | Contrastar utilidad y coste por receptor | La falta de datos de coste no prueba ahorro |

Cinco procedimientos son guías para un receptor. El cálculo de vigencia es la única capacidad integrada que ejecuta código. Las operaciones nativas de administración de Cortex pertenecen a la coordinadora. Que una guía entregue una propuesta sobre memoria no restringe la escritura de Savia2.

## Hacer portátil un método

1. Localiza un caso real y su alternativa más simple. Determina por adelantado qué fallo obligaría a retirar el método.
2. Examina `./savia origen buscar "cortex"`. El índice histórico solo contiene metadatos. Para materializar una pieza concreta usa `./savia origen leer RUTA --repo ../savia`. El comando comprueba el identificador de contenido Git en la copia de trabajo y devuelve un fragmento como dato. No clona, instala ni ejecuta el recurso.
3. Extrae el procedimiento a un paquete siguiendo [acuerdos-reunion](acuerdos-reunion/capability.json). Emplea un identificador nuevo, versión numérica, guía `SKILL.md`, contrato de entrada y salida, procedencia, licencia compatible y un caso que pueda refutar la promesa. Los ejemplos deben ser sintéticos.
4. Usa `./savia cap inspeccionar RUTA`. Lee la guía completa y sus efectos. Examina también la licencia original. La huella comprueba que la guía aceptada coincide con la inspeccionada.
5. Con el mandato adecuado, `./savia cap instalar RUTA --huella HUELLA` registra una copia de la ficha y guía en el perfil. Una actualización exige una versión superior y otra revisión. El importador admite exclusivamente el perfil de criterio sin efectos externos. No interpreta scripts ni copia binarios de un paquete entrante.
6. Comprueba los resultados contra una línea de base en el receptor elegido. La instalación no equivale a superar esa prueba. Usa `./savia cap retirar ID --motivo 'Causa'` si la capacidad deja de ser adecuada. `./savia cap historial` muestra los cambios. Reactivar exige la misma huella y motivo explícito. Los mandatos antiguos no se revalidan por ello.

Para un repositorio independiente, `./savia cap exportar acuerdos-reunion ../mis-capacidades` copia una guía a una carpeta nueva. En paquetes externos conserva aparte licencias, pruebas y atribuciones del origen. Para separar el catálogo integrado completo puedes copiar este directorio y las licencias y referencias indicadas en [NOTICE.md](../NOTICE.md). No publiques estado de ejecución ni ficheros de usuario.

## Control de una respuesta

Da al receptor solo la guía y [el expediente](revisar-premisas/examples/archivo.json). Pídele la estructura JSON especificada. El verificador se ejecuta por separado.

```bash
./savia cap evaluar archivo < work/respuesta.json
```

El control compara estructura, decisión y conjunto de fuentes por afirmación. `plan` es un segundo caso. Los oráculos de ejemplo son públicos. En una calificación formal reserva casos adicionales fuera del entorno del ejecutor y separa el control del repositorio modificable. Un caso superado no concede facultades ni califica al modelo para nuevos ámbitos.

La edición de fábrica se modifica como código. Tras revisar cambios y pruebas, regenera `catalog/index.json` con `python3 -B tools/reindex.py --revisado` y verifica la diferencia. No actualices las huellas automáticamente para hacer desaparecer un fallo.
