# Savia Cortex · Distribución local reducida

[Origen MIT](https://github.com/gonzalezpazmonica/savia-cortex/tree/745db9eadbbe2218c49775869588b14169758c96) · Revisión 745db9eadbbe2218c49775869588b14169758c96.

Copia sin modificaciones de los archivos TypeScript necesarios para la CLI de datos, la lectura del almacén, la identidad y las listas de palabras. Se conserva la licencia original. En package.json se mantienen únicamente los datos del paquete, la versión mínima y el marcador ESM. La interfaz telefónica, el servidor MCP, sus dependencias y las pruebas propias quedan en el repositorio de origen. No instales dependencias en este directorio. La aplicación usa Node con soporte para TypeScript y SQLite FTS5. Para desarrollo de Cortex trabaja en su repositorio independiente.

El código de este directorio puede cambiar de esquema en futuras versiones. Usa la versión que corresponda a la base existente y verifica la compatibilidad antes de cambiarla. El índice de huellas permite detectar cambios de los archivos distribuidos.
