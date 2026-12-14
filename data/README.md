# Valtiopäivät person metadata

People, names, estates, meetings, representation, speakers, external identifiers and provenance for the Finnish Diet. Files and directories prefixed with an underscore are internal inputs or diagnostics and are excluded. Source conflicts and incomplete references are retained in the CSV files for the integrity tests to diagnose.

Column definitions come from [csvw-metadata.json](csvw-metadata.json). Empty cells represent missing values.

## estate.csv

**Estates**. The four estates, their names and the titles used for their speakers in English, Finnish and Swedish. The _se column suffix denotes Swedish; its language code is sv.

[View estate.csv](estate.csv)

| Column | Description | Type | Required |
| --- | --- | --- | --- |
| `estate_id` | Project identifier for an estate, referenced by memberships and speakers. | string | Yes |
| `name_en` | English name of the estate. | string | Yes |
| `name_fi` | Finnish name of the estate. | string | Yes |
| `name_se` | Swedish name of the estate. | string | Yes |
| `speaker_alias_en` | English title used for the speaker of the estate. | string | No |
| `speaker_alias_se` | Swedish title used for the speaker of the estate. | string | No |
| `speaker_alias_fi` | Finnish title used for the speaker of the estate. | string | No |

Primary key: `estate_id`.

## external-identifiers.csv

**External identifiers**. Links from project person identifiers to Wikidata entities and Wikipedia articles. A person may have identifiers from multiple authorities and articles in multiple languages.

[View external-identifiers.csv](external-identifiers.csv)

| Column | Description | Type | Required |
| --- | --- | --- | --- |
| `person_id` | Project identifier of the person associated with the external identifier. | string | Yes |
| `external_id` | Wikidata Q identifier for authority WikiData, or an absolute article URL for authority Wikipedia. | string | Yes |
| `authority` | Authority issuing the external identifier: WikiData or Wikipedia, with this capitalization. | string | Yes |

Primary key: `person_id`, `external_id`, `authority`.

## meeting.csv

**Diet meetings**. Diet meetings with inclusive start and end dates and names in English and Finnish.

[View meeting.csv](meeting.csv)

| Column | Description | Type | Required |
| --- | --- | --- | --- |
| `meeting_id` | Project identifier for a Diet meeting. | string | Yes |
| `start` | First day of the meeting, inclusive, in YYYY-MM-DD format. | date | Yes |
| `end` | Last day of the meeting, inclusive, in YYYY-MM-DD format. | date | Yes |
| `name_en` | English name of the meeting. | string | Yes |
| `name_fi` | Finnish name of the meeting. | string | Yes |

Primary key: `meeting_id`.

## name.csv

**Person names**. Names and aliases linked to project person identifiers. Exactly one row per person is marked as primary; other spellings and aliases are retained. The per-person primary-name count is checked by test/names.py and cannot be expressed as a CSVW primary key.

[View name.csv](name.csv)

| Column | Description | Type | Required |
| --- | --- | --- | --- |
| `person_id` | Project identifier of the person named by this row. | string | Yes |
| `name` | A recorded name or alias, including source spelling and OCR variants. | string | Yes |
| `is_primary` | True for the selected primary name, false for other names of the person. | boolean | Yes |

Primary key: `person_id`, `name`.

## person.csv

**People**. Compiled people and their recorded life dates and places. Dates retain their source precision as YYYY, YYYY-MM or YYYY-MM-DD strings. Unknown dates and places are empty; names and external identifiers are stored in separate tables.

[View person.csv](person.csv)

| Column | Description | Type | Required |
| --- | --- | --- | --- |
| `person_id` | Project primary identifier for a person, used by the related tables. | string | Yes |
| `born` | Birth date at recorded precision: YYYY, YYYY-MM or YYYY-MM-DD. A year-only date does not imply January 1. | string | No |
| `dead` | Death date at recorded precision: YYYY, YYYY-MM or YYYY-MM-DD. May be present without a birth date. | string | No |
| `place_of_birth` | Wikidata Q identifier for the recorded birthplace, when known. | string | No |
| `place_of_death` | Wikidata Q identifier for the recorded place of death, when known. | string | No |

Primary key: `person_id`.

## representative_in.csv

**Estate memberships by meeting**. Source claims that a person represented an estate at a Diet meeting. Conflicting estates, implausible ages, unknown meeting labels and empty meeting references are retained for integrity testing.

[View representative_in.csv](representative_in.csv)

| Column | Description | Type | Required |
| --- | --- | --- | --- |
| `person_id` | Project identifier of the representative. | string | Yes |
| `meeting_id` | Referenced meeting identifier. Unresolved source labels are preserved verbatim; empty values indicate that the source did not identify a meeting. | string | Yes |
| `estate_id` | Identifier of the estate represented at the meeting. | string | Yes |

Primary key: `person_id`, `meeting_id`, `estate_id`.

## sources.csv

**Data provenance**. Evidence for individual data points, identified by table basename, person identifier and column name. Multiple sources may support one data point. The page is optional, so this table has no declared primary key; complete rows are deduplicated by the generator.

[View sources.csv](sources.csv)

| Column | Description | Type | Required |
| --- | --- | --- | --- |
| `csv` | Basename of the table containing the supported datum, without the .csv extension; currently person. | string | Yes |
| `person_id` | Project identifier of the person whose datum is supported. | string | Yes |
| `column` | Name of the supported column in the table identified by csv. The table and column references are checked by the integrity tests. | string | Yes |
| `source` | Source identifier: a Wikidata Q identifier, Wikipedia article URL, biobook XML filename or project input-file path. Biobook filenames are relative to valtiopaivat-biobooks/data/; project paths are relative to the corpus root. | string | Yes |
| `page` | Optional biobook page image reference taken from TEI pb/@facs, with the valtiopaivat-biobooks-alto/data/ prefix removed. Empty for sources without page references. | string | No |

## speaker.csv

**Estate speakers**. Speakers or presiding officers of estates at Diet meetings. Optional start and end dates distinguish changes during a meeting. Some person identifiers are unassigned; no primary key is declared for speaker terms.

[View speaker.csv](speaker.csv)

| Column | Description | Type | Required |
| --- | --- | --- | --- |
| `estate_id` | Identifier of the estate whose speaker is listed. | string | Yes |
| `meeting_id` | Identifier of the meeting at which the person served as speaker. Unresolved or misspelled references are retained for integrity testing. | string | Yes |
| `speaker_name` | Name of the speaker as recorded in the source. | string | Yes |
| `person_id` | Project identifier of the speaker, when assigned. | string | No |
| `start` | Optional inclusive start of the speaker's term, at recorded precision YYYY, YYYY-MM or YYYY-MM-DD. Empty means the term boundary is unspecified. | string | No |
| `end` | Optional inclusive end of the speaker's term, at recorded precision YYYY, YYYY-MM or YYYY-MM-DD. Empty means the term boundary is unspecified. | string | No |

## wiki-id-map.csv

**Legacy Wikidata identifier mapping**. Earlier unambiguous mappings between project person identifiers and Wikidata entities. This legacy table may have less coverage than external-identifiers.csv.

[View wiki-id-map.csv](wiki-id-map.csv)

| Column | Description | Type | Required |
| --- | --- | --- | --- |
| `person_id` | Project identifier of the mapped person. | string | Yes |
| `wiki_id` | Wikidata Q identifier assigned to the person by the earlier mapping process. | string | Yes |

Primary key: `person_id`.

## wikipedia-url.csv

**Legacy Wikipedia article mapping**. Earlier links between project person identifiers and Wikipedia article references. A person may have more than one article. The legacy person identifier column is named swerik_person_id; the broader identifier table is external-identifiers.csv.

[View wikipedia-url.csv](wikipedia-url.csv)

| Column | Description | Type | Required |
| --- | --- | --- | --- |
| `swerik_person_id` | Project person identifier under its legacy column name; references person.csv person_id. | string | Yes |
| `wikipedia_url` | Wikipedia article URL or relative /wiki/ reference. Relative article references belong to Finnish Wikipedia, https://fi.wikipedia.org. | anyURI | Yes |

Primary key: `wikipedia_url`.
