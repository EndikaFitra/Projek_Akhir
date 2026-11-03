"""FastAPI application for the academic-regulation RAG chatbot."""

from fastapi import FastAPI

app = FastAPI(
    title="Chatbot Peraturan Akademik API",
    description=(
        "Backend for the Retrieval-Augmented Generation chatbot answering questions about "
        "higher-education academic regulations."
    ),
    version="0.1.0",
)
