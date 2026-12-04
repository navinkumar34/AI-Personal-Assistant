"""Document processing for RAG pipeline using Docling."""

from typing import List, Dict, Any, Optional
from pathlib import Path
import logging

from docling.datamodel.base_models import InputFormat
from docling.document_converter import DocumentConverter

from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.documents import Document

from .config import settings

logger = logging.getLogger("ai_assistant")


class DocumentProcessor:
    """Process PDF, TXT, and Markdown documents for RAG ingestion."""

    def __init__(self):
        """Initialize Docling converter and text splitter."""

        # Initialize once and reuse for PDF and Markdown. Plain text is read
        # directly so .txt uploads do not depend on Docling format detection.
        self.converter = DocumentConverter(
            allowed_formats=[InputFormat.PDF, InputFormat.MD]
        )

        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
            length_function=len,
            separators=["\n\n", "\n", " ", ""],
        )

    def load_document(self, file_path: str) -> List[Document]:
        """Load and extract document content using Docling.

        Supported formats:
            PDF
            TXT
            MD
            MARKDOWN

        Args:
            file_path: Path to the document.

        Returns:
            List of LangChain Document objects.
        """

        path = Path(file_path)
        suffix = path.suffix.lower()

        supported_formats = {
            ".pdf",
            ".txt",
            ".md",
            ".markdown",
        }

        if suffix not in supported_formats:
            raise ValueError(
                f"Unsupported file format: {suffix}. "
                "Supported formats: PDF, TXT, MD, MARKDOWN."
            )

        if not path.exists() or not path.is_file():
            raise FileNotFoundError(
                f"Document not found: {file_path}"
            )

        try:
            logger.info(f"Loading document: {path.name}")

            if suffix == ".txt":
                extracted_text = path.read_text(encoding="utf-8", errors="replace")
            else:
                conversion_result = self.converter.convert(str(path))
                extracted_text = conversion_result.document.export_to_markdown()

            if not extracted_text or not extracted_text.strip():
                raise ValueError(
                    f"No readable content found in {path.name}"
                )

            document = Document(
                page_content=extracted_text,
                metadata={
                    "source_file": path.name,
                    "file_type": suffix.lstrip("."),
                    "source_path": str(path.resolve()),
                },
            )

            logger.info(
                f"Successfully loaded {path.name}: "
                f"{len(extracted_text)} characters"
            )

            return [document]

        except Exception:
            logger.exception(
                f"Failed to load document: {path.name}"
            )
            raise

    def chunk_documents(
        self,
        documents: List[Document],
    ) -> List[Document]:
        """Split documents into smaller chunks."""

        if not documents:
            return []

        chunks = self.text_splitter.split_documents(documents)

        logger.info(
            f"Split {len(documents)} documents into "
            f"{len(chunks)} chunks"
        )

        return chunks

    def process_document(
        self,
        file_path: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> List[Document]:
        """Execute the complete document processing pipeline.

        Steps:
            1. Load document using Docling.
            2. Add custom metadata.
            3. Add source file information.
            4. Split document into chunks.
            5. Return processed chunks.
        """

        path = Path(file_path)

        # Step 1: Load document
        documents = self.load_document(file_path)

        # Step 2: Add custom metadata
        if metadata:
            for doc in documents:
                doc.metadata.update(metadata)

        # Step 3: Add source information
        for doc in documents:
            doc.metadata["source_file"] = path.name
            doc.metadata["file_type"] = path.suffix.lower().lstrip(".")

        # Step 4: Split into chunks
        chunks = self.chunk_documents(documents)

        logger.info(
            f"Processed {path.name}: "
            f"{len(chunks)} chunks ready for ingestion"
        )

        return chunks