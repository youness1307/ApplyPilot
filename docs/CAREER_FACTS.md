# Career Facts

Private facts belong in `/data/private/career_facts.yaml`. Do not commit the populated file.

Use `config/career_facts.schema.yaml` as the schema and `config/career_facts.example.yaml` as an anonymised example.

Allowed statuses:

- `confirmed`: may be used directly.
- `supported_rephrase`: may be lightly rephrased without changing facts.
- `unverified`: never used in generated documents.
- `prohibited`: never used in generated documents.

Metrics, employer names, approved job titles, dates, locations, and product names must remain exact.
