import re
import docx
import chromadb

FILES = FILES = ["Corvane_Access_Control_Policy_v2.docx", "Corvane_Four_Policies.docx", "Corvane_Distractor_Policies.docx"]

client = chromadb.PersistentClient(path="policy_store")
try:
    client.delete_collection("policies")
except Exception:
    pass
store = client.create_collection("policies")

ids, texts = [], []
for f in FILES:
    for p in docx.Document(f).paragraphs:
        m = re.match(r"^([A-Z]{3}-\d+)\s", p.text)
        if m:
            ids.append(m.group(1))
            texts.append(p.text)

store.add(ids=ids, documents=texts)
print("Loaded", len(ids), "passages:", ", ".join(ids))