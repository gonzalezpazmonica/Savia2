# Provenance and licences

The [MIT](LICENSE) licence applies to the contributions of Savia2. Third-party resources keep their notices. Review licences and permissions before publishing material from another origin.

## Savia

The built-in Capabilities adapt methods from [Savia at revision 8cf541c](https://github.com/gonzalezpazmonica/savia/tree/8cf541cf0a3ceb37fa66ee3d27f4ca03a8571ecd), under its MIT licence. The notice of PM Workspace Contributors is kept. Each `capability.json` links to its origin. The dated calculation is adapted from Savia's SE-366. The format of the built-in packages is experimental.

Version 0.1.0 also carried an index of 2,751 Savia resources. It was removed in 0.2.0: 2,695 of them are in the Open Capability Catalog with identical content, taken from the same revision. The index remains in the Git history.

## Open Capability Catalog

[Open Capability Catalog](https://github.com/gonzalezpazmonica/open-capability-catalog) is not included. Savia2 downloads it, or uses a clone of yours, when you ask for it. Each Capability keeps its own licence, shown in the catalogue. Texts from external repositories are downloaded by the catalogue's client when they are loaded.

## Savia Cortex

The data core comes from [Savia Cortex at revision 745db9e](https://github.com/gonzalezpazmonica/savia-cortex/tree/745db9eadbbe2218c49775869588b14169758c96). It is distributed with its [MIT licence](vendor/cortex/LICENSE), a [scope note](vendor/cortex/ORIGIN.md) and a digest list. The TypeScript sources are unchanged. It serves as the engine for working offline; newer editions are downloaded from its repository when you ask for it. Savia2 develops its read and maintenance adapter separately.

## References

[Microsoft Freehand](https://github.com/microsoft/FreeHand) inspired the small context, the freedom of method and the visibility of resources. Its design was studied; none of its code is included. Claude Code, Python, Node.js and the external MCP server are obtained separately.
