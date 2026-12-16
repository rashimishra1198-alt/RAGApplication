
import pymupdf


def load_pdf(file_path):
    """
    Extract text from a PDF document page by page.

    Args:
        file_path: Path of the PDF document.

    Returns:
        A list containing extracted text and page numbers.
    """

    documents = []

    pdf_document = pymupdf.open(file_path)

    for page_number, page in enumerate(pdf_document, start=1):

        page_text = page.get_text("text")

        if page_text.strip():

            documents.append({
                "text": page_text,
                "page_number": page_number,
                "source": file_path
            })

    pdf_document.close()

    return documents


if __name__ == "__main__":

    pdf_path = "documents/course_materials/SDET_Interview_questions_playbook.pdf"

    extracted_documents = load_pdf(pdf_path)

    print(f"Total pages extracted: {len(extracted_documents)}")

    for document in extracted_documents[:2]:

        print("\nPage:", document["page_number"])
        print(document["text"][:500])
