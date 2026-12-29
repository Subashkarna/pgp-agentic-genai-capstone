"""Document Analysis app.

The user uploads a document and asks questions about it.

Upload:  file -> text -> chunks -> embeddings -> vector store
Ask:     question -> find similar chunks (retrieve) -> Gemini answer (generate)
"""

import os
import tempfile
import threading
import uuid
from typing import TypedDict

from dotenv import load_dotenv
from flask import Flask, render_template, request
from langchain_community.document_loaders import Docx2txtLoader, PyPDFLoader, TextLoader
from langchain_community.vectorstores import FAISS
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langgraph.graph import END, StateGraph
from werkzeug.utils import secure_filename

# ===================== Settings =====================
load_dotenv()  # Reads the .env file

if not os.getenv("GOOGLE_API_KEY"):
    raise ValueError("GOOGLE_API_KEY is not set. Add it to the .env file.")

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "models/gemini-embedding-001")
PORT = int(os.getenv("PORT", "5000"))

ALLOWED_EXTENSIONS = {"txt", "md", "pdf", "docx", "csv"}

# ===================== LangChain =====================
text_splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=50)
embeddings = GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL)
llm = ChatGoogleGenerativeAI(model=GEMINI_MODEL)

prompt = ChatPromptTemplate.from_template(
    "Answer the question based only on the context:\n\n{context}\n\nQuestion: {question}"
)

# The prompt goes to Gemini, and the reply is converted to plain text.
chain = prompt | llm | StrOutputParser()

# Uploaded documents, kept in memory: doc_id -> {filename, vectorstore}
VECTORSTORES = {}
STORE_LOCK = threading.Lock()  # Stops two requests changing the store together


def get_extension(filename: str) -> str:
    """Return the file extension in lower case, for example 'pdf'."""
    return os.path.splitext(filename)[1].lower().lstrip(".")


def load_document(path: str, extension: str) -> list:
    """Read a file with the loader that matches its type."""
    if extension == "pdf":
        return PyPDFLoader(path).load()
    if extension == "docx":
        return Docx2txtLoader(path).load()
    return TextLoader(path, encoding="utf-8").load()  # txt, md and csv


# ===================== LangGraph =====================
class GraphState(TypedDict, total=False):
    """Data passed from one step of the workflow to the next."""

    doc_id: str
    question: str
    context: str
    answer: str


def retrieve(state: GraphState) -> dict:
    """Step 1: find the chunks that are most similar to the question."""
    with STORE_LOCK:
        entry = VECTORSTORES[state["doc_id"]]
    docs = entry["vectorstore"].as_retriever().invoke(state["question"])
    return {"context": "\n\n".join(doc.page_content for doc in docs)}


def generate(state: GraphState) -> dict:
    """Step 2: ask Gemini to answer using only the retrieved chunks."""
    answer = chain.invoke({"context": state["context"], "question": state["question"]})
    return {"answer": answer}


# Workflow: retrieve -> generate -> END
graph = StateGraph(GraphState)
graph.add_node("retrieve", retrieve)
graph.add_node("generate", generate)
graph.set_entry_point("retrieve")
graph.add_edge("retrieve", "generate")
graph.add_edge("generate", END)
workflow = graph.compile()

# ===================== Flask =====================
app = Flask(__name__)


def page(**values) -> str:
    """Render index.html with the given values, for example page(error="...")."""
    return render_template("index.html", **values)


@app.route("/")
def index():
    """Show the home page."""
    return page()


@app.route("/upload", methods=["POST"])
def upload():
    """Read the uploaded file, split it into chunks and store the embeddings."""
    file = request.files.get("file")
    if not file or not file.filename:
        return page(error="Please select a file to upload."), 400

    extension = get_extension(file.filename)
    if extension not in ALLOWED_EXTENSIONS:
        return page(error="Only PDF, DOCX, TXT, MD and CSV files are allowed."), 400

    # The loaders need a file on disk, so save a temporary copy.
    with tempfile.NamedTemporaryFile(delete=False, suffix=f".{extension}") as temp_file:
        temp_path = temp_file.name

    try:
        file.save(temp_path)
        documents = load_document(temp_path, extension)
        chunks = text_splitter.split_documents(documents)
        if not chunks:
            return page(error="No text was found in the document."), 400
        vectorstore = FAISS.from_documents(chunks, embeddings)
    except Exception as error:
        app.logger.exception("Upload failed")
        return page(error=f"Could not process the document: {error}"), 500
    finally:
        os.remove(temp_path)  # Always delete the temporary copy

    doc_id = str(uuid.uuid4())
    filename = secure_filename(file.filename)
    with STORE_LOCK:
        VECTORSTORES[doc_id] = {"filename": filename, "vectorstore": vectorstore}

    return page(doc_id=doc_id, filename=filename, chunks=len(chunks))


@app.route("/ask", methods=["POST"])
def ask():
    """Answer a question about the uploaded document."""
    doc_id = request.form.get("doc_id", "")
    question = request.form.get("question", "").strip()

    with STORE_LOCK:
        entry = VECTORSTORES.get(doc_id)
    if not entry:
        return page(error="Please upload a document first."), 400

    filename = entry["filename"]
    if not question:
        return page(doc_id=doc_id, filename=filename, error="Please enter a question."), 400

    try:
        result = workflow.invoke({"doc_id": doc_id, "question": question})
    except Exception as error:
        app.logger.exception("Question failed")
        message = f"Could not answer the question: {error}"
        return page(doc_id=doc_id, filename=filename, error=message), 500

    return page(doc_id=doc_id, filename=filename, question=question, answer=result["answer"])


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=PORT)
