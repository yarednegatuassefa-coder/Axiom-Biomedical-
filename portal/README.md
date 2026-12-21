# Axiom Biomedical public portal

A static, public-facing information site for the Axiom Biomedical Systems project.

## Deployment

This directory is the root of a separate Vercel project. It is intentionally independent of the Python research workbench at the repository root.

- Framework preset: Other
- Build command: none
- Output directory: `.` (project root; Vercel may leave this unset)
- Install command: none
- No server-side API, database, authentication or research-data ingestion.

## Security and scope

The portal publishes only descriptive project information and explicitly qualified synthetic benchmark summaries. It does not connect to the local research workbench, accept uploads, expose Ollama, or publish private research records. Do not add patient-identifiable, restricted or otherwise unauthorized data.

The portal is not a clinical service, medical device, or clinical decision-support system.

The Vercel security-header configuration permits the two Google Fonts hosts referenced by the page and keeps JavaScript same-origin only. Automated repository tests verify the declared configuration; they do not prove that a production deployment is live or that the hosting edge is serving these headers.
