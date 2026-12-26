# Qué cuesta obtener una respuesta que siga siendo válida

La unidad de comparación es **un resultado comprobado y útil**. Un turno corto que obliga a rehacer la tarea puede salir más caro que una investigación bien acotada. Un coste desconocido debe seguir figurando como desconocido.

## Qué tomamos de Freehand

[Freehand](https://github.com/microsoft/FreeHand) explora la autonomía del modelo con una descripción breve, una herramienta general y control del contexto. Su [instrucción de referencia](https://github.com/microsoft/FreeHand/blob/141b2a78c5ffd999bca51bbfd2f67be78e660856/src/freehand/prompt.md) sugiere un experimento útil. Antes de prescribir un procedimiento, mide qué aporta al receptor que tienes delante. Un resultado favorable en un banco de programación no anticipa cómo se comportará una memoria a lo largo de meses.

| Decisión en Savia2 | Cómo comprobarla |
|---|---|
| Instrucción de proyecto breve | `wc -wc CLAUDE.md` mide palabras y bytes del archivo, una parte de lo que recibe Claude |
| Descubrimiento a demanda | El directorio de capacidades queda fuera del registro automático del cliente. `cap buscar` devuelve metadatos de tres fichas por defecto |
| Elegir libremente el método | Compara `tarea delegar ID --libre` con un encargo equivalente que incluya la guía |
| Contexto recuperable | `tarea paquete ID` recupera el encargo en curso sin copiar una conversación. Las fuentes se vuelven a comprobar |
| Un presupuesto | Una asignación por defecto, hasta dos en total con corrección fundada. Los turnos internos del proveedor requieren medición adicional |
| Ninguna espera en bucle del modelo | Sin demonio, sondeo agéntico, llamadas de fondo ni sesiones anidadas desde la CLI |

Una ficha, por sí sola, no demuestra que haga falta una llamada adicional. Para la vista temporal usa el cálculo local. En tareas sencillas evita duplicar el trabajo de comprensión. Pide una segunda lectura cuando tenga una función concreta de contraste.

## Ver el consumo

Para una sesión interactiva con contador, sal de Claude y ejecuta desde la terminal del proyecto `./tools/con-pulso`. Esta alternativa a `claude` pasa el ajuste solo a esa sesión. No modifica ficheros globales. La opción normal sigue siendo abrir `claude` dentro de la carpeta.

La [línea de estado de Claude Code](https://code.claude.com/docs/en/statusline) aporta porcentaje de contexto, entrada y salida de la ventana y una estimación en USD, si el cliente la expone. La estimación no equivale al cargo del plan ni informa sobre la cuota restante. Los tokens de ventana no son la suma de todos los turnos. El contador es para la persona y no se inyecta en cada mensaje. El script no escribe registros.

```bash
printf '%s\n' '{"context_window":{"used_percentage":28,"total_input_tokens":5100}}' | python3 -B tools/pulso.py
```

Antes de trabajar comprueba en el cliente qué cuenta está activa. El lanzador no cambia credenciales. Si el entorno ya contiene `ANTHROPIC_API_KEY`, el inicio avisa de su presencia sin imprimirla.

## Experimento recomendado

**Pregunta.** ¿Compensa coordinar una revisión de premisas mediante Savia2 al cambiar una fuente? La alternativa A es el cliente limpio con los mismos materiales y medios de verificación. B añade el método candidato. Si investigas el coste de la guía sola, mantén la coordinadora fija y cambia únicamente la inclusión de esa guía.

1. Prepara casos reservados con una orden incrustada en una fuente, una decisión retirada y otra válida por razones independientes. Fija el criterio de corrección y qué fallo suspende el ensayo.
2. Empareja modelo, esfuerzo, fecha, herramientas, permisos, materiales, plazo, caché inicial y entorno de revisión. Alterna el orden. Ejecuta en espacios separados con datos sintéticos.
3. En cada observación agrega todos los intentos, verificaciones y recuperaciones. Separa turnos de modelo, acciones, tiempo humano, consumo observado y coste. Usa identificadores de caso diferentes para cada réplica.
4. Si el método más barato acepta un dato retirado o atribuye autoridad a una fuente, descártalo para ese uso. Si la calidad se mantiene, compara minutos humanos y recursos por resultado válido. Conserva el método solo donde el beneficio se sostenga.

```bash
python3 -B tools/comparar.py < examples/pares.json
```

Los datos son inventados para probar el comparador. A consume 1.300 tokens de entrada entre dos resultados válidos. B utiliza 910 entre un único resultado válido y un fallo. El segundo parece más barato por volumen bruto y cuesta 260 tokens más por acierto. Falta el dato monetario y se conserva como `null`. El comparador comprueba el emparejamiento declarado, no la equivalencia real de las condiciones. No hay un porcentaje de ahorro medido para tu plan.
