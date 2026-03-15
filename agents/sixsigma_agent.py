import os
from google import genai
from sentence_transformers import SentenceTransformer
from db import get_db_connection
from prompts.sixsigma_prompts import SIXSIGMA_SYSTEM_PROMPT, SIXSIGMA_MANUAL_SUMMARY

embed_model = SentenceTransformer("all-MiniLM-L6-v2")


def sixsigma_search_similar(query: str, top_k: int = 3):
    conn = get_db_connection()
    cur = conn.cursor()

    query_embedding = embed_model.encode(query).tolist()

    cur.execute(
        """
        SELECT document_id, filename, chunk_text
        FROM six_sigma_pdf_embeddings
        ORDER BY embedding <-> %s::vector
        LIMIT %s;
        """,
        (str(query_embedding), top_k),
    )

    rows = cur.fetchall()
    cur.close()
    conn.close()
    return rows


def sixsigma_generate_answer(query: str, top_k: int = 3):
    retrieved = sixsigma_search_similar(query, top_k)

    if not retrieved:
        return {
            "answer": "I don’t have enough information in my Six Sigma database.",
            "sources": [],
        }

    chunks = [r[2] for r in retrieved]
    context = "\n".join(chunks)

    prompt = f"""
{SIXSIGMA_SYSTEM_PROMPT}

Knowledge Summary:
{SIXSIGMA_MANUAL_SUMMARY}

Relevant Extracts:
{context}

User Question:
{query}

Answer:
"""

    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        return {
            "answer": "Gemini API key not found in environment variables.",
            "sources": [{"id": r[0], "filename": r[1]} for r in retrieved],
        }

    client = genai.Client(api_key=api_key)

    resp = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config={
            "temperature": 0,
            "max_output_tokens": 800,
        },
    )

    answer_text = getattr(resp, "text", "") or ""

    return {
        "answer": answer_text.strip(),
        "sources": [{"id": r[0], "filename": r[1]} for r in retrieved],
    }