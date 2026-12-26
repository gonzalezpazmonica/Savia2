# Delegar sin perder el criterio

Savia2 responde por el encargo completo. Decide cuándo basta una consulta, cuándo conviene ejecutar una función local y cuándo merece la pena abrir un contexto limpio. Si el cálculo ya está probado, usar otro modelo para repetirlo añade coste y poca evidencia.

## Qué viaja

Un mandato encierra objetivo, criterios verificables, capacidad y edición, entradas permitidas, plazo, efecto y presupuesto. El contenido de Cortex queda fuera del paquete. Se conservan identificadores y huellas. Si una persona autoriza mostrar información a un receptor, entrega la vista mínima y considera ese texto datos sin autoridad. Revisa las rutas locales antes de transferir nada.

La CLI genera el encargo. Claude Code puede remitirlo con su herramienta Agent a `s2-ejecutor`. Su herramienta declarada es Read. Para revisar, `s2-revisora` recibe el resultado, los criterios y las fuentes necesarias, sin el razonamiento de la productora. El contexto del cliente puede incluir instrucciones del proyecto. Nunca des por hecho que hay aislamiento de sistema operativo.

Para una edición de código usa un ejecutor con herramientas de escritura solo cuando se haya encargado ese efecto y en una copia de trabajo acotada. El mandato de borrador de esta versión permite proponer un parche. No confiere permiso para aplicarlo, ejecutar un despliegue o cambiar una política. Un cambio en el código de Cortex debe probarse con una base sintética, fuera del motor que gestiona la memoria activa.

## Ensayo completo sin modelo

El siguiente ejemplo interpreta los dos papeles con una respuesta fija. Muestra qué se registra, sin pretender demostrar calidad de un ejecutor. Desde la raíz de Savia2 se crea un perfil temporal que no afecta al perfil habitual.

```bash
(
  set -eu
  SAVIA2_HOME=$(mktemp -d)
  export SAVIA2_HOME
  encargo=$(./savia tarea crear acuerdos-reunion 'Identificar el acuerdo y separarlo de la propuesta' \
    --criterio 'Atribuir solo acuerdos explícitos' \
    --criterio 'Mantener lo tentativo como propuesta' \
    --entrada catalog/acuerdos-reunion/ejemplo.json --minutos 30 --intentos 2)
  id=$(printf '%s' "$encargo" | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')
  ./savia tarea delegar "$id" --por productora-demo
  printf '%s\n' 'T2. Se acuerda revisar el jueves.' 'T1. Publicar el viernes sigue en estudio.' > "$SAVIA2_HOME/acta.md"
  entrega=$(./savia tarea entregar "$id" "$SAVIA2_HOME/acta.md")
  huella=$(printf '%s' "$entrega" | python3 -c 'import json,sys; print(json.load(sys.stdin)["sha256"])')
  ./savia tarea revisar "$id" --sha "$huella" --por revisora-demo \
    --prueba 'c1=Línea 1, coincide con la expresión de acuerdo en T2.' \
    --prueba 'c2=Línea 2, conserva el carácter tentativo de T1.'
  ./savia tarea ver "$id"
  printf 'Expediente de ensayo en %s\n' "$SAVIA2_HOME"
)
```

En un encargo real, utiliza una entrega real y una persona, prueba o revisora capaz de refutarla. Si usas `--fuente ID` al crear la tarea, Savia2 comprueba la referencia activa en Cortex. Puedes indicar hasta tres archivos y tres referencias. La tarea conserva los objetivos y pruebas tal como los escribas. Evita incrustar información sensible en esos campos.

## Cuándo continuar y cuándo parar

| Señal | Decisión |
|---|---|
| El método aporta poco | `tarea delegar ID --libre` omite la guía. Se conservan el encargo y las comprobaciones |
| Se pierde la sesión | `tarea abiertas`, `tarea ver ID` y `tarea paquete ID` permiten retomar una asignación sin pagar otra delegación lógica |
| Hay un fallo concreto | Registra `tarea revisar ID --sha H --por revision-2 --prueba 'c1=…' --fallo '…'` con un identificador de revisora en minúsculas ASCII |
| Sigue habiendo presupuesto | `tarea delegar ID --cambio '…'` permite una sola corrección dirigida si se pactaron dos intentos |
| Cambian los datos, el método o su habilitación | La referencia anterior queda bloqueada. Revisa el fundamento y acuerda un mandato nuevo si sigue siendo necesario |
| Se retira el encargo | `tarea cancelar ID --motivo '…'` impide más transiciones. Detén también el cliente o proceso externo que siga trabajando |
| No hay forma de comprobarlo | Explica qué queda indeterminado. No marques el resultado como verificado |

El plazo predeterminado es de 90 minutos y el máximo de 24 horas. Por defecto se emite un encargo. La segunda asignación requiere presupuesto acordado y motivo de corrección. La vista de una tarea cancelada, vencida o invalidada devuelve JSON y código de salida 3. Una denegación o entrada incorrecta devuelve 2. La CLI no puede detener procesos ajenos, autenticar identidades locales ni medir turnos que ocurren fuera de ella.

**Revisada** indica que alguien declaró evidencia vinculada al SHA-256 de ese archivo bajo ese mandato. La revisión local exige nombres distintos, pero no acredita independencia organizativa, humana o de proveedor. Para efectos relevantes exige una verificación externa con autoridad real sobre el destino. Un contexto distinto del mismo proveedor sigue compartiendo sus límites.
