import json
import anthropic
import chromadb
import openpyxl

MODEL = "claude-haiku-4-5-20251001"
client = anthropic.Anthropic()
store = chromadb.PersistentClient(path="policy_store").get_collection("policies")

SYSTEM = """You draft answers to security questionnaire questions for Corvane Systems.
Use ONLY the policy passages given. Never use outside knowledge and never invent details.
If the passages do not clearly answer the question, the answer is "Insufficient evidence".
Reply with JSON only, with these keys:
answer: "Yes", "No", "N/A" or "Insufficient evidence"
explanation: one or two sentences using only facts from the passages
policy_ids: list of the passage IDs you used (empty if none)
confidence: "High", "Medium" or "Low"

Example 1
Passages: XYZ-1 Staff screens lock automatically after 5 minutes of inactivity.
Question: Are screens locked automatically?
Reply: {"answer": "Yes", "explanation": "Screens lock after 5 minutes of inactivity.", "policy_ids": ["XYZ-1"], "confidence": "High"}

Example 2
Passages: XYZ-1 Staff screens lock automatically after 5 minutes of inactivity.
Question: Is the building guarded by armed guards?
Reply: {"answer": "Insufficient evidence", "explanation": "The passages do not mention this.", "policy_ids": [], "confidence": "Low"}
"""


def answer_question(question):
    found = store.query(query_texts=[question], n_results=3)
    ids = found["ids"][0]
    passages = "\n".join(found["documents"][0])
    reply = client.messages.create(
        model=MODEL,
        max_tokens=400,
        system=SYSTEM,
        messages=[{"role": "user", "content": "Policy passages:\n" + passages + "\n\nQuestion: " + question}],
    )
    text = reply.content[0].text
    try:
        data = json.loads(text[text.index("{"): text.rindex("}") + 1])
    except ValueError:
        data = {"answer": "Insufficient evidence", "explanation": "Could not read the reply.",
                "policy_ids": [], "confidence": "Low"}
    cited = data.get("policy_ids", [])
    needs_review = (
        not cited
        or any(c not in ids for c in cited)
        or data.get("confidence") == "Low"
        or data.get("answer") == "Insufficient evidence"
    )
    status = "Needs human review" if needs_review else "Draft answer"
    return data, ids, status


if __name__ == "__main__":
    PICK = ["IAM-02.1", "DSP-16.1", "SEF-03.1", "IAM-13.2", "SEF-05.1"]
    ws = openpyxl.load_workbook("PoliVeyra_question_selection.xlsx").active
    out = openpyxl.Workbook()
    sheet = out.active
    sheet.append(["ID", "Type", "Question", "Answer", "Explanation", "Policy cited", "Confidence", "Status", "Retrieved"])
    for row in ws.iter_rows(values_only=True):
        qid, question, pick, qtype = row[0], row[1], row[2], row[3]
        if qid in PICK:
            data, ids, status = answer_question(question)
            print(qid, qtype, "|", data.get("answer"), "|", data.get("policy_ids"), "|",
                  data.get("confidence"), "|", status)
            sheet.append([qid, qtype, question, data.get("answer"), data.get("explanation"),
                          ", ".join(data.get("policy_ids", [])), data.get("confidence"), status, ", ".join(ids)])
    out.save("answer_results.xlsx")
    print("Saved answer_results.xlsx")