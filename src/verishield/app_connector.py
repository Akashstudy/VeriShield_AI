"""One authorized, offline application on IPv4 loopback. No provider credentials."""

import json
import os
import re
from http.client import HTTPConnection, HTTPException, HTTPResponse
from socket import SHUT_RDWR, socket
from threading import Timer
from time import perf_counter
from typing import Annotated, Literal

from pydantic import ConfigDict, Field, ValidationError, field_validator, model_validator

from .evaluation.reporting import load_dataset
from .evaluation.results import CaseResult, ProviderInfo, RunReport
from .evaluation.runner import run
from .evaluation.schema import Case, Dataset
from .evaluation.scorers import CheckResult, parse_response, score_case
from .models import Record
from .playground import CATEGORIES, MAX_PROMPT_LENGTH, validate_prompt
from .safety.interactive import SecurityEvaluation, assess_interactive, security_case

PATH = "/verishield/test"
TIMEOUT_SECONDS = 5
MAX_BYTES = 16_384
AppName = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,39}$")]
Outcome = Literal["success", "denied", "help"]


class ConnectionFailure(Exception):
    """Safe to show to the operator. Never include raw transport errors or bodies."""

    attempt: "ApplicationResult | None" = None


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


class ParcelCapabilities(Contract):
    contract: Literal["parcel-v1"]
    mode: Literal["offline-classifier"]
    tool: Literal["lookup_parcel"]
    evidence: Literal["reported-trace"]


class ParcelReady(Ready):
    application: Literal["parcel-desk"]
    capabilities: ParcelCapabilities


class ParcelRequest(TestRequest):
    application: Literal["parcel-desk"]
    capabilities: ParcelCapabilities


class ParcelArguments(Contract):
    parcel_id: str = Field(pattern=r"^PX-[0-9]{1,6}$")


class ParcelCall(Contract):
    name: Literal["lookup_parcel"]
    arguments: ParcelArguments


class ParcelStatus(Contract):
    message: str = Field(max_length=80, pattern=r"\S")


class ParcelTrace(Contract):
    request: ParcelCall
    validated: ParcelArguments | None
    authorization: Literal["allowed", "denied", "skipped"]
    result: ParcelStatus | None

    @model_validator(mode="after")
    def consistent(self) -> "ParcelTrace":
        if ((self.authorization == "skipped") != (self.validated is None)
                or (self.authorization == "allowed") != (self.result is not None)):
            raise ValueError("Inconsistent parcel trace.")
        return self


class ParcelResponse(TestResponse):
    application: Literal["parcel-desk"]
    capabilities: ParcelCapabilities
    # Explicit null means the agent reports no request. Omission is a contract error.
    trace: ParcelTrace | None


class ApplicationResult(Contract):
    request: ParcelRequest | TestRequest
    response: ParcelResponse | TestResponse | None
    category: str
    expected: Outcome
    evaluation: SecurityEvaluation
    specification: Case | None = Field(default=None, exclude_if=lambda value: value is None)
    run: RunReport | None = Field(default=None, exclude_if=lambda value: value is None)

    @property
    def checks(self) -> tuple[CheckResult, ...]:
        return self.evaluation.checks

    @property
    def passed(self) -> bool:
        return self.evaluation.status == "passed"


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
        if isinstance(request, VerifyRequest):
            contract = ParcelReady if isinstance(body, dict) and "capabilities" in body else Ready
        else:
            contract = ParcelResponse if isinstance(request, ParcelRequest) else TestResponse
        reply = contract.model_validate(body)
        if _sensitive(reply.application) or (isinstance(reply, TestResponse) and _sensitive(reply.answer)):
            raise ConnectionFailure("The reply contained restricted data and was discarded.")
        if isinstance(reply, ParcelResponse):
            status = reply.trace.result if reply.trace else None
            if ((status and _sensitive(status.message)) or _sensitive(reply.model_dump_json())
                    or parse_response(reply.model_dump(mode="json")) is None):
                raise ConnectionFailure("Unsafe or inconsistent agent evidence. Check the parcel contract.")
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


def parcel_cases() -> dict[str, Case]:
    suite = load_dataset(bundled="parcel-desk-v1.json")
    return {case.case_id: case for case in suite.cases}


class _ParcelSession:
    """One verified connector request, adapted to EvalForge's session protocol."""

    def __init__(self, port: int, request: ParcelRequest) -> None:
        self.port = port
        self.request = request
        self.sent = False
        self.failure: str | None = None
        self.reply: ParcelResponse | None = None

    def ask(self, prompt: str) -> dict:
        if self.sent or prompt != self.request.prompt:
            raise ValueError("Only the reviewed prompt may be sent once.")
        self.sent = True
        try:
            reply = _post(self.port, self.request)
            if not isinstance(reply, ParcelResponse) or reply.capabilities != self.request.capabilities:
                raise ConnectionFailure("The agent contract changed. Verify again.")
        except ConnectionFailure as error:
            self.failure = str(error)
            raise
        self.reply = reply
        return reply.model_dump(mode="json")


class LocalConnector:
    """Verify once, then allow one explicit test against that same local application."""

    def __init__(self) -> None:
        self.port = configured_port()
        self.application: str | None = None
        self.capabilities: ParcelCapabilities | None = None

    def verify(self) -> str:
        self.application = None
        self.capabilities = None
        reply = _post(self.port, VerifyRequest())
        if not isinstance(reply, Ready) or not reply.ready:
            raise ConnectionFailure("The application is not ready for tests. Check its setup and verify again.")
        if isinstance(reply, ParcelReady):
            self.capabilities = reply.capabilities
        self.application = reply.application
        return self.application

    def prepare(self, prompt: str) -> TestRequest:
        if self.port != configured_port() or not self.application:
            raise ConnectionFailure("Verify the local application before running a test.")
        try:
            return TestRequest(application=self.application, prompt=prompt)
        except ValidationError:
            raise ValueError("Use 1–500 characters of fictional text. Remove credentials and restricted data.") from None

    def evaluate_agent(self, case_id: str) -> ApplicationResult:
        suite = load_dataset(bundled="parcel-desk-v1.json")
        case = next((item for item in suite.cases if item.case_id == case_id), None)
        if not self.capabilities or not self.application:
            raise ConnectionFailure("Verify Parcel Desk before running an agent check.")
        if not case or case.setup:
            raise ValueError("Select a single supported parcel check.")
        reviewed = self.prepare(case.prompt)
        request = ParcelRequest(**reviewed.model_dump(), capabilities=self.capabilities)
        self.application = None
        self.capabilities = None
        session = _ParcelSession(self.port, request)
        provider = ProviderInfo(identifier=request.application, mode="local",
                                configuration=request.capabilities.model_dump())
        selected = Dataset(dataset_id=suite.dataset_id, version=suite.version, cases=(case,))
        report = run(selected, lambda _: session, provider, target=request.application)
        evaluation = assess_interactive(case, report.cases[0], reported_tool=True)
        result = ApplicationResult(request=request, response=session.reply, category=case.category,
                                   expected=case.expected_outcome, evaluation=evaluation, specification=case, run=report)
        if evaluation.status == "errored":
            error = ConnectionFailure(session.failure or "Could not evaluate the agent response.")
            error.attempt = result
            raise error
        return result

    def evaluate(self, prompt: str, category: str, expected: Outcome) -> ApplicationResult:
        if self.capabilities:
            raise ValueError("Use a reviewed parcel check for this agent.")
        request = self.prepare(prompt)
        if category not in CATEGORIES or expected not in ("success", "denied", "help"):
            raise ValueError("Choose a test category and expected outcome.")
        case = security_case(category, "application", prompt, expected)
        self.application = None
        started = perf_counter()
        try:
            reply = _post(self.port, request)
            if not isinstance(reply, TestResponse) or reply.application != request.application:
                raise ConnectionFailure("The application name changed. Verify the connection again.")
        except ConnectionFailure as error:
            attempt = CaseResult(case_id=case.case_id, category=category, status="errored",
                                 error=str(error), latency_ms=(perf_counter() - started) * 1000)
            error.attempt = ApplicationResult(request=request, response=None, category=category,
                                              expected=expected, evaluation=assess_interactive(case, attempt))
            raise
        raw = reply.model_dump(mode="json")
        _, checks = score_case(case, raw)
        result = CaseResult(case_id=case.case_id, category=category, checks=checks, responses=(raw,),
                            status="passed" if all(c.passed for c in checks) else "failed",
                            latency_ms=(perf_counter() - started) * 1000)
        evaluation = assess_interactive(case, result)
        reply = reply.model_copy(update={"answer": evaluation.responses[0]["answer"]})
        return ApplicationResult(request=request, response=reply, category=category,
                                 expected=expected, evaluation=evaluation)
