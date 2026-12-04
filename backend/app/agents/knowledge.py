"""Document knowledge agent backed by the user's RAG collection."""
import asyncio
import logging
import re
from typing import Any
from langchain_core.messages import HumanMessage, SystemMessage
from app.agents.base_agent import BaseAgent
from app.graph.state import AgentState
from app.integrations.rag import get_rag_tool

logger = logging.getLogger("ai_assistant")
SYSTEM_PROMPT = """Answer using ONLY the retrieved document excerpts. Cite the source filename for each material claim, e.g. (Source: handbook.md).
If the excerpts do not contain the answer, reply exactly: "I couldn't find that in your uploaded documents." and do NOT guess or use outside knowledge.
Never invent document contents."""


class KnowledgeAgent(BaseAgent):
    def __init__(self):
        super().__init__("knowledge", "Answers from uploaded user documents", SYSTEM_PROMPT)
        self.rag_tool = get_rag_tool()

    async def execute(self, state: AgentState) -> dict[str, Any]:
        query = self._get_task_description(state)
        user_id = state.get("user_id", 1)
        # Summaries / overviews need broader context than a pinpoint question.
        broad = bool(re.search(r"summar|overview|key points|main points|most important|objectives", query, re.I))
        top_k = 12 if broad else 6
        try:
            docs = await asyncio.to_thread(self.rag_tool.semantic_search, query=query, user_id=user_id, top_k=top_k) if query else []
        except Exception:
            logger.exception("Document search failed")
            return self._update_state(state, "I couldn't search your documents right now (the vector database may be "
                                             "unavailable). Please check that Qdrant is running.", error="knowledge search failed")
        if not docs:
            response = ("I couldn't find anything relevant in your uploaded documents. "
                        "Make sure you have uploaded a document in the Documents tab first.")
        else:
            excerpts = "\n\n---\n\n".join(
                f"Source: {d.get('metadata', {}).get('source_file', 'unknown')}\n{d.get('text', '')}" for d in docs)
            prompt = f"Question: {query}\n\nRetrieved excerpts:\n{excerpts}\n\nAnswer only from these excerpts and name the source files."
            try:
                response = await self._invoke_llm([SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=prompt)])
            except Exception:
                logger.exception("Knowledge answer generation failed")
                response = "Relevant documents were found, but I couldn't generate an answer because the language model request failed."
        return self._update_state(state, response, retrieved_documents=docs)
