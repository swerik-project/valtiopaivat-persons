# valtiopaivat persons

A repository for person-related metadata of the Finnish parliament.

## API

### Data

Person data is stored in the `data/` folder in csv files.

As the corpus is in beta version, structure of the tables is subject to change. In particular:

- wikidata IDs will be removed from tables, except for one that stores external identifiers
- `person-registry.json` is a temporary stopgap while primary keys are implemented
- tables stored under `data/sources/` will be normalized under `data/`

### Data Integrity tests

Stored under `test/` with `data/' and `results/` subdirectories.

### Quality estimation

Stored under `quality/` with `data/` and `estimates/` subdirectories.


### Documentation

Automatically generated documentation stored under `docs/`.
