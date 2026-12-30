# Provenance and licences

Savia2 is under the [MIT](LICENSE) licence, © 2026 Mónica González Paz. It includes two components, also MIT, that keep their own notices.

| Part | Origin | Copyright |
|---|---|---|
| `catalog/` | Methods adapted from Savia | PM Workspace Contributors, in [LICENSE](LICENSE) |
| `vendor/cortex/` | Savia Cortex, unchanged sources | Savia Cortex contributors, in [its licence](vendor/cortex/LICENSE) |
| Everything else | Written for Savia2 | Mónica González Paz |

The licence covers the code and the texts. The name Savia follows its [trademark policy](https://github.com/gonzalezpazmonica/open-capability-catalog/blob/c32f408bec06f9faaca75901976651c1a03a90dc/shared/savia/TRADEMARK.md): you can say that your work is based on it, and a fork published as another product needs another name.

## Savia

The built-in Capabilities adapt methods from Savia at revision `8cf541c`, under its MIT licence. Savia is no longer public. The notice of PM Workspace Contributors is kept. Each `capability.json` links to the text it comes from, in the Open Capability Catalog, or names it when it is not there. The dated calculation is adapted from Savia's SE-366. The format of the built-in packages is experimental.

Version 0.1.0 also carried an index of 2,751 Savia resources. It was removed in 0.2.0, when 2,695 of them were in the Open Capability Catalog with identical content, taken from the same revision. The catalogue now keeps and edits its own copy. The index remains in the Git history.

## Open Capability Catalog

[Open Capability Catalog](https://github.com/gonzalezpazmonica/open-capability-catalog) is not included. Savia2 downloads it, or uses a clone of yours, when you ask for it. Each Capability keeps its own licence, shown in the catalogue. Texts from external repositories are downloaded by the catalogue's client when they are loaded.

## Savia Cortex

The data core comes from [Savia Cortex at revision 745db9e](https://github.com/gonzalezpazmonica/savia-cortex/tree/745db9eadbbe2218c49775869588b14169758c96). It is distributed with its [MIT licence](vendor/cortex/LICENSE), a [scope note](vendor/cortex/ORIGIN.md) and a digest list. The TypeScript sources are unchanged. Only `package.json` was reduced. It serves as the engine for working offline; newer editions are downloaded from its repository when you ask for it. Savia2 develops its read and maintenance adapter separately.

## References

[Microsoft Freehand](https://github.com/microsoft/FreeHand) inspired the small context, the freedom of method and the visibility of resources. Its design was studied; none of its code is included. Claude Code, Python, Node.js and the external MCP server are obtained separately.
