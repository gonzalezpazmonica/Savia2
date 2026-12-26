# Qué debe sobrevivir a esta versión

Una decisión útil sobrevive al cambio de modelo cuando se conocen su origen, su alcance, la evidencia contraria y qué tendría que ocurrir para revisarla. Si un cliente futuro cubre toda la coordinación, deberíamos poder retirar Savia2 conservando el conocimiento, las capacidades útiles y las pruebas.

La ejecución intercambiable es una **hipótesis para 2027–2028**. Hay que contrastarla por dominio. Dos receptores pueden producir texto parecido y diferir en su tratamiento de una retirada, del coste de un error o de una fuente confidencial. La metaorquestación se justifica mientras reduzca esa diferencia, el trabajo humano o el coste por resultado válido.

## El criterio estoico como práctica

Epicteto distingue lo que depende de nosotros en el [Manual, 1](https://classics.mit.edu/Epictetus/epicench.html). En [Discursos, III.2](https://en.wikisource.org/wiki/Epictetus,_the_Discourses_as_reported_by_Arrian,_the_Manual,_and_Fragments/Book_3/Chapter_2) separa el entrenamiento del deseo, la acción y el asentimiento. Su aplicación al software es una interpretación de diseño. Un modelo no adquiere por ello carácter moral ni responsabilidad humana.

| Práctica | Decisión operativa | Prueba de que importa |
|---|---|---|
| Elegir bien el fin | Definir el cambio útil y el punto de parada. La cuota y disponibilidad del proveedor son condiciones externas | Si el proveedor cae, el expediente permite retomar o proceder manualmente |
| Examinar la impresión | Registrar como hipótesis una predicción. Exigir procedencia para convertirla en premisa | Una orden histórica recuperada no revoca la decisión actual |
| Actuar con justicia | Identificar quién soporta el error y quién puede corregirlo. Minimizar la exposición de terceros | Una transcripción permite preparar un acta y deja fuera el envío y el perfilado |
| Practicar templanza | Evitar una llamada, una integración o una regla que no demuestre valor | El comprobador temporal funciona sin modelo. Cada corrección consume presupuesto |
| Practicar coraje y prudencia | Señalar una contradicción aunque desmienta a la operadora o a Savia2. Dejar constancia del límite propio | Un ensayo fallido debe poder retirar el método favorito |

La [síntesis académica sobre estoicismo](https://plato.stanford.edu/entries/stoicism/) aporta el marco para hablar de virtud y juicio. La serenidad ante lo incierto es compatible con actuar ante un daño evitable.

## Un ejemplo que cambia el diseño

Una persona comunica que ha cambiado su plan de uso, que está valorando concentrarse en su cerebro digital y que los ejecutores quizá acaben siendo intercambiables. Si se guarda una única frase como «la estrategia está decidida», se corre el riesgo de retirar proyectos y asumir cuotas que nadie ha aprobado.

Cortex debe poder preservar tres elementos con vida propia. El cambio comunicado es una observación atribuida. La concentración de inversión es una opción en estudio. La equivalencia de ejecutores es una hipótesis que se puede refutar. Una estimación dependiente de la cuota antigua queda pendiente de revisar. Una regla independiente sobre gasto sigue vigente. La operadora puede corregir una de las premisas sin reescribir su historia completa.

## Cómo aterrizan las tesis

| Idea de partida | Decisión comprobable en esta edición | Límite que queda abierto |
|---|---|---|
| Arquitectura del trabajo y AWM | La persona determina propósito, beneficiarios, riesgo y autoridad. Savia2 coordina trabajo y verificación | La responsabilidad institucional no se delega a un programa |
| Intent Driven Execution y CDE | Un mandato enlaza intención, resultado observable, alcance, edición, plazo y evidencia | Solo se registra un flujo de borradores. La administración de Cortex tiene una vía propia |
| AEK y AEOS | Distinguir principal, capacidad, autoridad, intención, efecto, política, contexto y evidencia. Reutilizar permisos reales del entorno | El código local carece de aislamiento fuerte entre procesos del mismo usuario. No se recrea un kernel empresarial |
| Brain, Cortex y SOCA | El cerebro digital es la función de conservar y revisar. Cortex es una implementación concreta. El ámbito activo limita lo que se recupera | Un espacio por perfil activo. Una federación de dominios necesita autoridad, identidad y caducidad verificables en el destino |
| Entrenamiento exógeno, OCTP y pensamiento híbrido | El método se puede revisar y transferir fuera del modelo. Persona y máquina conservan responsabilidades diferentes | Una huella identifica una edición. La competencia del receptor requiere evaluación propia. No se afirma conformidad OCTP |
| Soberanía humana y continuidad | Datos privados fuera de Git, cliente reemplazable, recibos nativos, cancelación, sesión retomable y alternativa manual | Falta una segunda autoridad independiente para operaciones de alto impacto |
| Yema, Labs y redes privadas | Dejar la ejecución larga y los ensayos especializados fuera del arranque. Transferir el mínimo material autorizado | No se instala una factoría, un planificador remoto ni una red de agentes |

## Decisión inicial de producto

Invertir el siguiente ciclo en **si Cortex cambia decisiones a tiempo**. El primer caso de prueba consiste en retirar una premisa, detectar las conclusiones afectadas, conservar las independientes y evitar que el contenido retirado vuelva a la respuesta. Compara con una carpeta de Markdown bien llevada usando las mismas preguntas. Mide errores de atribución, tiempo hasta descubrir el cambio, minutos humanos y coste por conclusión comprobada.

El siguiente avance útil en Cortex sería mantener dependencias a nivel de afirmación entre aplicaciones. En esta versión Savia2 rastrea únicamente los expedientes que gestiona. Si otra herramienta hace una corrección, la tarea debe revalidarse para conocerla. La [investigación de confianza de Cortex](https://github.com/gonzalezpazmonica/savia-cortex/tree/745db9eadbbe2218c49775869588b14169758c96/research/prototypes/confianza) ofrece un punto de partida para contrastar la inversión.

Antes de añadir una regla, conserva el caso real en el que falló el cliente limpio. Cuando un cliente nuevo lo supere, repite el ensayo y borra coordinación redundante. Si en algún momento bastan Cortex, el catálogo y el cliente elegido, esa será una salida satisfactoria para el proyecto.
