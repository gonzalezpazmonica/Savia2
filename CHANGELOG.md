# Changelog

## 0.2.0 · 2026-12-26

### Added

- Connection to the [Open Capability Catalog](https://github.com/gonzalezpazmonica/open-capability-catalog): `catalog connect`, `update`, `status` and `disconnect`; `cap search`, `cap map` and `cap show` over it. See [docs/CATALOG.md](docs/CATALOG.md).
- Mandates can use any method of the catalogue. They pin its digest and keep the exact text delivered. Long methods travel by reference, so the package stays under 6 KiB.
- `catalog update` lists the tasks whose method has changed.
- `cap retire` also applies to Capabilities of the catalogue.
- Continuous integration, with and without the real catalogue.

### Changed

- Everything is in English: commands, options, JSON fields, built-in Capabilities, agents and documentation. **Commands and private state of 0.1 are not compatible.** Memory is: see [Coming from 0.1](docs/CORTEX.md#coming-from-01).
- Reading several records starts the Cortex engine once instead of once per record.
- `cap search` returns an object with `results` and requires at least half of the words to match in local methods.

### Removed

- The index of 2,751 Savia resources and `origen` commands. The catalogue holds 98 % of them with identical content, and can load them.
