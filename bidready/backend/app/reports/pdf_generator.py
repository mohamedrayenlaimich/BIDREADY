class PDFGenerationUnavailable(RuntimeError):
    """Raised until a PDF rendering implementation is selected and configured."""


def generate_pdf(html: str) -> bytes:
    del html
    raise PDFGenerationUnavailable(
        "PDF rendering is not configured in the initial project foundation."
    )
