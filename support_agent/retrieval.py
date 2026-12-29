"""Load, split, embed, and retrieve source-tagged policy evidence.

Contents:
    Evidence: Retrieved text, policy source ID, and similarity score.
    LocalEmbeddings: Adapt Chroma's local ONNX MiniLM function to LangChain.
    PolicyIndex.__init__: Convert policies to source-tagged chunks.
    PolicyIndex.search: Use lazy FAISS semantic search or keyword overlap.

Semantic search builds its FAISS index on first use under a lock. Keyword mode
is for deterministic preview/tests and is not semantic-retrieval evidence.

BEGINNER NOTES  (the "R" in RAG)
---------------------------------
Goal: given a customer question, find the most relevant policy sentences.

Step 1 - Split ("chunking")
    Long documents are cut into smaller pieces (chunks), because search works
    better on focused passages and AI models have limited input size.

Step 2 - Embed
    An *embedding model* turns text into a list of numbers (a vector), e.g.
    "Can I send it back?" -> [0.12, -0.03, ..., 0.41]  (384 numbers here).
    Texts with similar MEANING get vectors that point in similar directions,
    even with different words ("send it back" ~ "return").

Step 3 - Store in a vector database
    FAISS (by Meta) stores all chunk vectors and can quickly find the vectors
    closest to the question's vector.

Step 4 - Search
    Embed the question, ask FAISS for the k nearest chunks, return them as
    ``Evidence`` objects with a similarity score (1.0 = same meaning).

There is also a simple keyword mode (count shared words) used for tests and
the offline demo, so they run fast without downloading a model.
"""

from dataclasses import dataclass
import re  # regular expressions: pattern matching on text
from threading import Lock  # prevents two threads building the index at once

# LangChain = a popular toolkit of building blocks for LLM applications.
from langchain_core.documents import Document  # text + metadata container
from langchain_core.embeddings import Embeddings  # base class for embedders
from langchain_community.vectorstores import FAISS  # vector database wrapper
from langchain_text_splitters import RecursiveCharacterTextSplitter  # chunker

from support_agent.policies import POLICIES


# A tiny read-only record describing one search result.
@dataclass(frozen=True)
class Evidence:
    """Carry a retrieved policy chunk and its source identifier and score."""

    source: str  # which policy it came from, e.g. "returns" (citation ID)
    text: str  # the chunk text itself
    score: float  # how relevant it is (higher = better)


# `class LocalEmbeddings(Embeddings)` means LocalEmbeddings *inherits from*
# LangChain's Embeddings class. LangChain expects every embedder to provide
# two methods: embed_documents() and embed_query(). This class is an
# "adapter": it wraps another library's model so LangChain can use it.
class LocalEmbeddings(Embeddings):
    """Adapt the local ONNX MiniLM model to LangChain's embeddings interface."""

    def __init__(self):
        """Load the Chroma-bundled ONNX MiniLM embedding function lazily."""
        # Importing inside the function = "lazy import": the (heavy) library
        # only loads when someone actually creates LocalEmbeddings.
        # all-MiniLM-L6-v2 is a small, free embedding model that runs locally
        # on your CPU (ONNX format), so no API key or internet calls are needed
        # after the first download.
        from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

        self.model = ONNXMiniLM_L6_V2()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed multiple policy chunks as Python float lists."""
        # self.model(texts) returns NumPy arrays; .tolist() makes plain lists.
        # This is a "list comprehension": [expression for item in iterable].
        return [vector.tolist() for vector in self.model(texts)]

    def embed_query(self, text: str) -> list[float]:
        """Embed one customer query in the same vector space as policy chunks."""
        # Reuse embed_documents with a one-item list and take item [0].
        return self.embed_documents([text])[0]


class PolicyIndex:
    """Split the policy corpus and lazily search it with FAISS or keyword overlap."""

    def __init__(self, semantic: bool = True, embeddings: Embeddings | None = None):
        """Prepare source-tagged policy chunks without building the vector index."""
        self.semantic = semantic  # True = AI vector search, False = keywords
        self.embeddings = embeddings  # optional custom embedder (for tests)
        self.store = None  # the FAISS index; built later, on first search
        self.lock = Lock()  # Streamlit may serve users on several threads

        # Turn each policy into a LangChain Document. `metadata` remembers
        # which policy the text came from, so search results can be cited.
        # `.items()` gives (key, value) pairs: ("returns", {...}), ...
        documents = [Document(page_content=f"{policy['title']}. {policy['text']}", metadata={"source": source}) for source, policy in POLICIES.items()]

        # Cut documents into chunks of at most 700 characters. Neighbouring
        # chunks share 100 characters (overlap) so a sentence on the border is
        # not lost. "Recursive" = it tries to split on paragraphs first, then
        # sentences, then words, to keep chunks natural. Each chunk keeps the
        # original metadata (its "source").
        self.documents = RecursiveCharacterTextSplitter(chunk_size=700, chunk_overlap=100).split_documents(documents)

    def search(self, query: str, limit: int = 3) -> list[Evidence]:
        """Return the highest-scoring policy chunks for one query."""
        # ---------------- Keyword mode (no AI) ----------------
        if not self.semantic:
            # Regex [a-z]{3,} = words of 3+ lowercase letters. set() removes
            # duplicates. Short words like "is", "my" are ignored.
            terms = set(re.findall(r"[a-z]{3,}", query.lower()))
            matches = []
            for document in self.documents:
                # `&` on sets = intersection = words found in BOTH texts.
                overlap = terms & set(re.findall(r"[a-z]{3,}", document.page_content.lower()))
                if overlap:
                    # Score = fraction of query words found in this chunk.
                    # max(..., 1) avoids dividing by zero for empty queries.
                    matches.append(Evidence(document.metadata["source"], document.page_content, len(overlap) / max(len(terms), 1)))
            # Best scores first, keep only the top `limit` results.
            # `lambda match: match.score` is a tiny inline function telling
            # sorted() what to sort by.
            return sorted(matches, key=lambda match: match.score, reverse=True)[:limit]

        # ---------------- Semantic mode (AI embeddings) ----------------
        # `with self.lock:` - only one thread at a time may run this block.
        with self.lock:
            if self.store is None:
                # Build the FAISS index once ("lazy" = only when first needed),
                # then reuse it for every later question.
                # normalize_L2=True scales every vector to length 1, which lets
                # us convert distance into cosine similarity below.
                self.store = FAISS.from_documents(self.documents, self.embeddings or LocalEmbeddings(), normalize_L2=True)
            # Embed the query and fetch the `limit` nearest chunks with their
            # distances (smaller distance = more similar).
            matches = self.store.similarity_search_with_score(query, k=limit)

        # Math note: for length-1 vectors, squared distance d = 2 - 2*cos, so
        # cosine similarity = 1 - d/2 (1.0 = identical meaning, 0 = unrelated).
        # We keep only chunks with similarity >= 0.25 so clearly irrelevant
        # text is never handed to the AI as "evidence".
        return [Evidence(document.metadata["source"], document.page_content, round(1 - float(distance) / 2, 4)) for document, distance in matches if 1 - float(distance) / 2 >= 0.25]
