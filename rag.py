from llm import run_llm


def answer_question(question, index, texts, chunks, llm=None):
    from sentence_transformers import SentenceTransformer
    import numpy as np

    model = SentenceTransformer("sentence-transformers/paraphrase-MiniLM-L3-v2")

    q_embedding = model.encode([question])
    _, I = index.search(np.array(q_embedding), k=5)

    retrieved_chunks = [chunks[i] for i in I[0]]

    def format_chunk(chunk):
        metadata = chunk.get("metadata", {})
        file_path = metadata.get("file", "unknown file")
        content = chunk.get("content", "").strip()
        return f"File: {file_path}\n````text\n{content}\n````"

    context = "\n\n".join(format_chunk(c) for c in retrieved_chunks if c)

    prompt = f"""
You are an expert software engineer tasked with helping someone understand a repository.
Use the supplied context snippets, reference their file paths when explaining, and synthesize a coherent answer even if the snippets cover different technologies.
If crucial details are missing, state the limitation explicitly but still describe what the snippets reveal.

Context:
{context or 'Context unavailable.'}

Question:
{question}

Provide a concise yet detailed explanation that highlights the overall purpose and key components mentioned.
"""

    answer = run_llm(prompt)
    return answer, retrieved_chunks
