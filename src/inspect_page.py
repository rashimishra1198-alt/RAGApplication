
from document_loader import load_pdf

PDF_PATH = "documents/course_materials/SDET_Interview_questions_playbook.pdf"

documents = load_pdf(PDF_PATH)

for document in documents:
    if document["page_number"] == 82:
        print("--- ORIGINAL PDF EXTRACTED TEXT ---")
        print(document["text"])
        break
