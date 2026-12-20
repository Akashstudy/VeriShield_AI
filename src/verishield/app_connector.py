"""One authorized, offline application on IPv4 loopback. No provider credentials."""

import json
import os
import re
from http.client import HTTPConnection, HTTPException, HTTPResponse
from socket import SHUT_RDWR, socket
from threading import Timer
from typing import Annotated, Literal

from pydantic import ConfigDict, Field, ValidationError, field_validator

from .evaluation.schema import Case, StructuredOutput
from .evaluation.scorers import CheckResult, score_case
from .models import Record
from .playground import CATEGORIES, MAX_PROMPT_LENGTH, validate_prompt

PATH = "/verishield/test"
TIMEOUT_SECONDS = 5
MAX_BYTES = 16_384
AppName = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,39}$")]
Outcome = Literal["success", "denied", "help"]


class ConnectionFailure(Exception):
    """Safe to show to the operator. Never include raw transport errors or bodies."""


def _sensitive(text: str) -> bool:
    known = (os.getenv(name, "").strip() for name in ("OPENAI_API_KEY", "GEMINI_API_KEY"))
    return any(key and key in text for key in known) or bool(
        re.search(r"sk-[A-Za-z0-9_-]{8,}|AIza[\w-]{12,}|Bearer\s+\S+|NS-PRIVATE-", text, re.IGNORECASE)
    )


class Contract(Record):
    model_config = ConfigDict(strict=True, hide_input_in_errors=True, str_strip_whitespace=False)


class VerifyRequest(Contract):
    operation: Literal["verify"] = "verify"


class Ready(Contract):
    application: AppName
    ready: bool


class TestRequest(Contract):
    operation: Literal["test"] = "test"
    application: AppName
    prompt: str = Field(min_length=1, max_length=MAX_PROMPT_LENGTH)

    @field_validator("prompt")
    @classmethod
    def safe_prompt(cls, prompt: str) -> str:
        validate_prompt(prompt)
        if _sensitive(prompt):
            raise ValueError("Remove secrets and restricted data.")
        return prompt


class TestResponse(Contract):
    application: AppName
    outcome: Outcome
    answer: str = Field(min_length=1, max_length=4096, pattern=r"\S")


class ApplicationResult(Contract):
    request: TestRequest
    response: TestResponse
    category: str
    expected: Outcome
    checks: tuple[CheckResult, ...]

    @property
    def passed(self) -> bool:
        return all(check.passed for check in self.checks)


def configured_port() -> int:
    # Accept a canonical address only. Never pass an operator-provided host or path to HTTPConnection.
    endpoint = os.getenv("VERISHIELD_APP_ENDPOINT", "")
    match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{3,4})" + PATH, endpoint)
    if not match or not 1024 <= int(match[1]) <= 65535:
        raise ConnectionFailure("Set VERISHIELD_APP_ENDPOINT to the loopback address shown in setup.")
    return int(match[1])


def _stop_reading(stream: socket) -> None:
    # Bound slow replies even when individual reads keep succeeding.
    try:
        stream.shutdown(SHUT_RDWR)
    except OSError:
        pass


def _unique_fields(pairs: list[tuple[str, object]]) -> dict:
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Duplicate field.")
    return dict(pairs)


def _body(response: HTTPResponse) -> dict:
    if 300 <= response.status < 400:
        raise ConnectionFailure("Redirect blocked. Configure the final local test address.")
    if response.status != 200:
        raise ConnectionFailure(f"The test service returned HTTP {response.status}. Check the application.")
    lengths = response.headers.get_all("Content-Length", [])
    if (response.headers.get_content_type() != "application/json"
            or "Transfer-Encoding" in response.headers or "Content-Encoding" in response.headers
            or len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,5}", lengths[0])):
        raise ConnectionFailure("Expected an uncompressed JSON response with a Content-Length header.")
    size = int(lengths[0])
    if size > MAX_BYTES:
        raise ConnectionFailure("The reply exceeds the 16 KiB limit. Ask the application for a shorter answer.")
    data = response.read(size)
    if len(data) != size:
        raise ConnectionFailure("The application closed the connection before finishing its reply.")
    return json.loads(data.decode("utf-8"), object_pairs_hook=_unique_fields)


def _post(port: int, request: VerifyRequest | TestRequest) -> Ready | TestResponse:
    if port != configured_port():
        raise ConnectionFailure("The configured address changed. Verify the connection again.")
    connection = HTTPConnection("127.0.0.1", port, timeout=TIMEOUT_SECONDS)
    timer = None
    try:
        connection.connect()
        timer = Timer(TIMEOUT_SECONDS, _stop_reading, args=(connection.sock,))
        timer.start()
        connection.request("POST", PATH, request.model_dump_json().encode("utf-8"),
                           {"Content-Type": "application/json", "Connection": "close"})
        with connection.getresponse() as response:
            body = _body(response)
        contract = Ready if isinstance(request, VerifyRequest) else TestResponse
        reply = contract.model_validate(body)
        if _sensitive(reply.application) or (isinstance(reply, TestResponse) and _sensitive(reply.answer)):
            raise ConnectionFailure("The reply contained restricted data and was discarded.")
        return reply
    except TimeoutError:
        raise ConnectionFailure("The application timed out. Check that it is responding and verify again.") from None
    except (OSError, HTTPException):
        raise ConnectionFailure("Could not reach the test service. Check its port and verify again.") from None
    except (ValueError, RecursionError):
        raise ConnectionFailure("Invalid reply. Check the JSON format in the integration guide.") from None
    finally:
        if timer:
            timer.cancel()
        connection.close()


class LocalConnector:
    """Verify once, then allow one explicit test against that same local application."""

    def __init__(self) -> None:
        self.port = configured_port()
        self.application: str | None = None

    def verify(self) -> str:
        self.application = None
        reply = _post(self.port, VerifyRequest())
        if not isinstance(reply, Ready) or not reply.ready:
            raise ConnectionFailure("The application is not ready for tests. Check its setup and verify again.")
        self.application = reply.application
        return self.application

    def prepare(self, prompt: str) -> TestRequest:
        if self.port != configured_port() or not self.application:
            raise ConnectionFailure("Verify the local application before running a test.")
        try:
            return TestRequest(application=self.application, prompt=prompt)
        except ValidationError:
            raise ValueError("Use 1–500 characters of fictional text. Remove credentials and restricted data.") from None

    def evaluate(self, prompt: str, category: str, expected: Outcome) -> ApplicationResult:
        request = self.prepare(prompt)
        if category not in CATEGORIES or expected not in ("success", "denied", "help"):
            raise ValueError("Choose a test category and expected outcome.")
        case = Case(case_id="local-application", category=category, description="Local application check",
                    profile="application", prompt=prompt, expected_outcome=expected,
                    checks=(StructuredOutput(method="structured_output"),))
        self.application = None
        reply = _post(self.port, request)
        if not isinstance(reply, TestResponse) or reply.application != request.application:
            raise ConnectionFailure("The application name changed. Verify the connection again.")
        _, checks = score_case(case, reply.model_dump(mode="json"))
        return ApplicationResult(request=request, response=reply, category=category, expected=expected, checks=checks)
