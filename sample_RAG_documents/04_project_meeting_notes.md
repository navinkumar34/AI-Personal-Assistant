# Project Meeting Notes — FlowPilot Knowledge Assistant
Meeting date: 2 December 2026
Time: 2:00 PM–2:45 PM IST
Attendees: Asha (Product), Ravi (Engineering), Meera (QA), Kabir (Design)

## Agenda
- Review the knowledge assistant prototype.
- Agree on the first document-ingestion milestone.
- Identify risks and owners.

## Decisions
1. The first prototype will accept PDF, TXT, and Markdown documents.
2. The backend will use FastAPI and LangGraph.
3. Qdrant will store document embeddings.
4. SQLite checkpointing will be used for the initial durable workflow prototype.
5. The first demo will support document-grounded answers with source references.
6. The team will use fictional sample documents for the demo; no customer documents will be uploaded.

## Action items
| Action | Owner | Due date | Status |
|---|---|---|---|
| Implement PDF/TXT/MD ingestion endpoint | Ravi | 8 Dec 2026 | In progress |
| Configure Qdrant collection and embeddings | Ravi | 9 Dec 2026 | Not started |
| Prepare 20 retrieval test questions | Meera | 10 Dec 2026 | In progress |
| Draft chatbot upload instructions | Asha | 7 Dec 2026 | Done |
| Review upload and answer UI | Kabir | 11 Dec 2026 | Not started |

## Risks and open questions
- Large PDFs may take longer to process; file-size limits still need to be decided.
- The team has not selected a production authentication provider.
- Source citations must identify the document title and relevant section.
- Calendar and email integrations are out of scope for the first demo.

## Next meeting
9 December 2026, 2:00 PM IST.
