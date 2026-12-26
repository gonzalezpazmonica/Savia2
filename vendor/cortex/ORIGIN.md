# Savia Cortex · Reduced local distribution

[MIT origin](https://github.com/gonzalezpazmonica/savia-cortex/tree/745db9eadbbe2218c49775869588b14169758c96) · Revision 745db9eadbbe2218c49775869588b14169758c96.

Unmodified copy of the TypeScript files needed for the data CLI, reading the store, identity and the word lists. The original licence is kept. `package.json` keeps only the package data, the minimum version and the ESM marker. The phone interface, the MCP server, their dependencies and Cortex's own tests stay in the original repository. Do not install dependencies in this folder. It runs on Node with TypeScript support and SQLite FTS5. To develop Cortex, work in its own repository.

The code in this folder may change its schema in future versions. Use the version that matches the existing database, and check compatibility before changing it. The digest list detects changes to the distributed files.
