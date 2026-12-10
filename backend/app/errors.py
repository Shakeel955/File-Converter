"""Safe, user-facing error codes.

Messages here are shown to end users. They must never contain server paths,
stack traces, or library internals.
"""

from __future__ import annotations

ERROR_MESSAGES: dict[str, tuple[int, str]] = {
    "file_too_large": (
        413,
        "This file is larger than the {limit} limit. Please choose a smaller file.",
    ),
    "request_too_large": (413, "The upload is larger than the allowed request size."),
    "empty_file": (422, "The file is empty. Please choose a file that contains data."),
    "unsupported_format": (
        415,
        "This file type is not supported by this tool.",
    ),
    "unsupported_pair": (
        400,
        "The selected input/output combination is not currently supported.",
    ),
    "content_mismatch": (
        422,
        "The file content does not match its extension (detected: {detected}). "
        "Rename it with the correct extension or re-export it.",
    ),
    "invalid_file": (
        422,
        "The file could not be read. Check that it is not damaged, or re-export the original.",
    ),
    "corrupt_file": (
        422,
        "The file appears to be damaged or uses an unsupported variant. Try re-exporting the original.",
    ),
    "encrypted_file": (
        422,
        "This file is password-protected or encrypted and cannot be processed.",
    ),
    "dangerous_file": (415, "Executable or script files are not accepted."),
    "dependency_unavailable": (
        503,
        "This tool is temporarily unavailable on this server. No conversion was performed.",
    ),
    "timeout": (
        422,
        "The file exceeded the processing time limit. Try a smaller or shorter file.",
    ),
    "resource_limit": (
        422,
        "The file exceeded a processing limit ({detail}). Try a smaller or shorter file.",
    ),
    "output_too_large": (
        422,
        "The converted result exceeded the maximum output size. Try a smaller file.",
    ),
    "unsafe_archive": (
        422,
        "The archive was rejected for safety reasons ({detail}).",
    ),
    "not_found": (404, "This job was not found. Please upload your file again."),
    "expired": (
        410,
        "This temporary download has expired and its files were deleted. Please upload again.",
    ),
    "not_ready": (409, "The result is not ready yet."),
    "invalid_request": (400, "The request was invalid: {detail}"),
    "invalid_option": (400, "Invalid conversion option: {detail}"),
    "unsupported_text": (
        422,
        "Some characters are not supported by the standard PDF fonts: {detail}",
    ),
    "not_editable": (422, "This text cannot be edited reliably: {detail}"),
    "rate_limited": (429, "Too many requests. Please wait a few minutes and try again."),
    "server_busy": (
        503,
        "The server is busy processing other files. Please try again shortly.",
    ),
    "cancelled": (409, "The job was cancelled."),
    "conversion_failed": (
        422,
        "The conversion failed. The file may use features this converter cannot handle.",
    ),
    "internal_error": (
        500,
        "An unexpected error occurred. Please try again. Reference: {reference}",
    ),
}


class AppError(Exception):
    """An error that is safe to show to the user."""

    def __init__(self, code: str, **params: object) -> None:
        if code not in ERROR_MESSAGES:
            code = "internal_error"
        self.code = code
        self.params = params
        status, template = ERROR_MESSAGES[code]
        self.status_code = status
        try:
            self.message = template.format(**{k: str(v) for k, v in params.items()})
        except (KeyError, IndexError):
            self.message = template.split("{")[0].strip()
        super().__init__(self.message)

    def to_dict(self) -> dict[str, object]:
        return {"code": self.code, "message": self.message}


def error_payload(code: str, **params: object) -> dict[str, object]:
    return AppError(code, **params).to_dict()
