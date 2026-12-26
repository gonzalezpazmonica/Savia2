---
name: cambio-revisable
description: Preparar un cambio de código, prueba o parche mínimo reproducible, con límites y revisión ligada a la versión.
license: MIT
metadata:
  version: "0.1.0"
---

# Propuesta de cambio acotada, pruebas de regresión y riesgos

Parte del comportamiento solicitado y un caso que falle antes del cambio. Delimita los ficheros permitidos, los datos ajenos y las pruebas obligatorias. Formula la causa más pequeña compatible con los hechos. Si falla también en la base, separa el problema compartido.

Elabora una propuesta de parche desde el material permitido. Para aplicar cambios hace falta un ejecutor con permiso específico sobre una copia de trabajo. Este perfil solo propone. Conserva pruebas y controles existentes. Separa fallos de instalación y del producto.

Entrega un diff o plan reproducible, el caso adverso que lo pone a prueba, los resultados observados y lo que no se pudo ejecutar. Solo cuenta la evidencia de la revisión actual. Si la revisión cambia, descarta el veredicto anterior. Un fallo sin nueva evidencia detiene el reintento.

## Caso mínimo de control

Se propone un caso de lista vacía, un control no vacío y un diff. Sin ejecución observada, las pruebas se declaran pendientes.
