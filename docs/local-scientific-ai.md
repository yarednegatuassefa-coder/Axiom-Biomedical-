# Local scientific AI assistant

Axiom includes an optional, local-only research assistant backed by an Ollama instance on the
same computer. The browser checks `http://127.0.0.1:11434/api/tags` for installed models and
sends inference requests only to `http://127.0.0.1:11434/api/chat`. The model name must match an
installed local model. Axiom does not accept a user-supplied remote model URL or external API key.

## Setup

1. Install Ollama separately using its official installer.
2. Download a model supported by your hardware, for example with `ollama pull <model-name>`.
3. Start Ollama locally.
4. Start the Axiom workbench and refresh the local model list.

Downloading model weights requires an internet connection. Once available locally, inference
requests from Axiom use the loopback Ollama service. Axiom itself does not send prompts or
retrieved literature to a hosted model provider.

## Retrieval and citation checks

Axiom retrieves matching imported literature records using deterministic lexical scoring. It
passes bibliographic metadata, abstracts, and reviewer-marked verified evidence extractions to
the local model. Draft extractions are excluded. The model must return structured JSON with
claims, reference IDs and quotations.

Axiom validates that each cited reference ID belongs to the retrieved source set and that each
quoted string occurs in that same source's title, abstract, or verified extraction excerpt.
Claims with missing citations, unknown reference IDs, short quotations or unmatched quotations
are marked as failed citation validation. This is a mechanical quote-presence check, not a
fact-check, source-authenticity check, study-quality assessment, risk-of-bias review or
scientific validation. A valid quote can still be used to support an incorrect interpretation.

The output is always labelled `draft_for_human_review`. Researchers must inspect the original
publication and judge whether each claim is appropriately represented. No diagnosis, treatment,
or clinical decision support is provided.

## Audit and data handling

The separate `ai-assistance.sqlite3` log records model name, hashes of the question/prompt/
response, retrieved reference IDs, citation-validation state and timestamp. It does not store
the full question, prompt or generated answer. The literature database remains local.

The local model endpoint is fixed to loopback; there is no remote provider configuration in
this module. Keep Ollama and Axiom updated, restrict access to the local computer, and do not
place patient-identifiable, confidential or restricted data in literature notes or prompts.

## Limitations

- Retrieval is lexical, not embedding-based semantic retrieval.
- Only imported reference metadata, abstracts and verified human extractions are retrieved;
  no automatic full-text retrieval or external literature search is performed.
- Model outputs may hallucinate or misinterpret a quotation even when quote validation passes.
- No model benchmark, domain calibration, safety validation, or scientific peer review is implied.
- Performance depends on the locally installed model and available hardware.
