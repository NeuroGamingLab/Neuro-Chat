Intended role in the design
---------------------------
LLM answer / output store. The main program writes each interactive Q&A reply to vectorDataThree/result_<timestamp>.txt and also indexes this folder when building FAISS, so past model answers are folded back into retrieval (memory of prior Q&A).

---
New result files appear as you chat; reload or rebuild the vector index so the latest answers are included in retrieval.
---
