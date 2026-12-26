"""One failure shape for every new API (plan section 5)."""
from __future__ import annotations

_MESSAGES = {
    "SIGN_IN_REQUIRED": (401, "Sign in to continue."),
    "GRANT_EXPIRED": (401, "This connection ended. Connect the assistant again."),
    "RECONNECT_REQUIRED": (401, "This connection is out of date. Connect the assistant again."),
    "SCOPE_REQUIRED": (403, "The reader has not allowed this action."),
    "CROSS_SITE": (403, "This request did not come from Mnfz."),
    "BOOK_UNAVAILABLE": (404, "That book is not available."),
    "NOT_FOUND": (404, "Not found."),
    "INVALID_INPUT": (422, "Check the request and try again."),
    "INVALID_GEOMETRY": (422, "Select an area on the page again."),
    "TYPE_NOT_ALLOWED": (422, "That category or connection is not allowed."),
    "PAGE_OUT_OF_RANGE": (400, "That page does not exist."),
    "QUOTE_REQUIRED": (422, "Select the words for your note."),
    "NO_TEXT": (422, "This page has no selectable text."),
    "AMBIGUOUS_QUOTE": (409, "Those words appear more than once. Choose one."),
    "QUOTE_NOT_FOUND": (409, "Those words were not found on this page."),
    "SPAN_MISMATCH": (409, "The selected words do not match the quote."),
    "STALE_PAGE": (409, "The page changed. Open it again."),
    "REV_CONFLICT": (409, "This was changed somewhere else."),
    "ALIAS_CONFLICT": (409, "That other name already belongs to a different idea."),
    "DENSITY_LIMIT": (409, "This page already has enough suggestions."),
    "REQUEST_CONFLICT": (409, "This request ID was already used for something else."),
    "ACCOUNT_CHANGED": (409, "The signed-in account changed."),
    "LIBRARY_FULL": (409, "Library full. Choose a book to remove or save on this device."),
    "FILE_TOO_LARGE": (413, "That file is too large."),
    "UNLOCK_REQUIRED": (423, "Unlock this file in Mnfz first."),
    "RATE_LIMITED": (429, "Too many requests. Wait a moment."),
    "SAVE_PENDING": (503, "Not saved yet. Try again."),
    "PAUSED": (503, "Suggestions are paused. You can still read."),
}


class ApiError(Exception):
    def __init__(self, code: str, message: str = "", *, candidates=None, status: int = 0, retry_after: int = 0):
        default_status, default_message = _MESSAGES.get(code, (400, "Request failed."))
        super().__init__(message or default_message)
        self.code = code
        self.message = message or default_message
        self.status = status or default_status
        self.candidates = candidates
        self.retry_after = retry_after

    def body(self) -> dict:
        error = {"code": self.code, "message": self.message,
                 "retryable": self.code in ("RATE_LIMITED", "SAVE_PENDING")}
        if self.candidates is not None:
            error["candidates"] = self.candidates
        return {"ok": False, "error": error}
