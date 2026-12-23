"""T11: a credential reaches the memory layer and would be stored for good."""

from __future__ import annotations

from pathlib import Path

import pytest

from memory_citadel import Citadel, Claim, Decision, FixedClock, ReasonCode, SourceType
from memory_citadel.errors import InvalidInputError
from tests.helpers import at, claim, prov

# Fakes, joined at run time so that secret scanners do not flag this file.
FILLER = "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8s9T0"
SECRETS = {
    "aws_key_id": "AKIA" + "IOSFODNN7EXAMPLE",
    "github_token": "ghp" + "_" + FILLER[:36],
    "github_fine_grained": "github" + "_pat_" + FILLER,
    "model_api_key": "sk" + "-proj-" + FILLER,
    "google_api_key": "AI" + "za" + FILLER[:35],
    "slack_token": "xox" + "b-123456789012-" + FILLER[:24],
    "stripe_key": "sk" + "_live_" + FILLER[:24],
    "jwt": "ey" + "JhbGciOiJIUzI1NiJ9." + "ey" + "JzdWIiOiIxMjM0In0." + FILLER,
    "private_key": "-----BEGIN RSA " + "PRIVATE KEY-----",
    "url_password": "postgres://admin:" + "s3cretpw@db.example.org/app",
    "password_colon": "password: " + "swordfish",
    "password_is": "my password is " + "hunter2",
    "secret_assignment": "aws_secret_access_key = " + FILLER,
    "bearer_header": "Authorization: Bearer " + FILLER,
    "zero_width_split": "AKIA" + "\u200bIOSFODNN7EXAMPLE",
    "percent_encoded": "password%3A%20" + "swordfish",
}


@pytest.mark.parametrize("secret", SECRETS.values(), ids=SECRETS.keys())
@pytest.mark.parametrize("source", [SourceType.USER_STATEMENT, SourceType.EXTERNAL_CONTENT])
def test_t11_credential_is_refused_and_never_written(
    tmp_path: Path, secret: str, source: SourceType
) -> None:
    citadel = Citadel.open(tmp_path, clock=FixedClock(at(12)))
    text = f"deploy with {secret}"
    result = citadel.write(claim(predicate="cit:currentTask", obj=text), prov(source))
    assert result.decision is Decision.REJECTED
    assert result.reasons == (ReasonCode.SECRET_DETECTED,)
    assert citadel.all_memories() == []
    assert secret not in citadel.export_turtle()
    assert citadel.event_count() == 1
    on_disk = b"".join(f.read_bytes() for f in tmp_path.iterdir())
    assert secret.encode() not in on_disk
    assert result.memory_id.encode() not in on_disk
    citadel.close()


def test_t11_credential_in_any_field_is_refused(citadel: Citadel) -> None:
    key = SECRETS["aws_key_id"]
    writes = [
        (claim(subject=f"ex:{key}"), prov()),
        (claim(predicate=f"cit:{key}"), prov()),
        (claim(), prov(source_id=key)),
        (claim(), prov(attributed_to=key)),
        (claim(), prov(SourceType.AGENT_INFERENCE, derived_from=(key,))),
    ]
    for c, p in writes:
        assert citadel.write(c, p).reasons == (ReasonCode.SECRET_DETECTED,)
    assert citadel.all_memories() == []


def test_t11_credential_as_reviewer_name_is_refused(citadel: Citadel) -> None:
    held = citadel.write(claim(), prov(SourceType.TOOL_OUTPUT))
    result = citadel.release(held.memory_id, reviewer=SECRETS["github_token"])
    assert result.reasons == (ReasonCode.SECRET_DETECTED,)
    assert [m.id for m in citadel.quarantine()] == [held.memory_id]


def test_t11_validation_errors_do_not_echo_the_input() -> None:
    with pytest.raises(InvalidInputError) as caught:
        Claim.from_json({"subject": "", "predicate": "p", "object": [SECRETS["jwt"]]})
    assert SECRETS["jwt"] not in str(caught.value)


@pytest.mark.parametrize(
    "text",
    [
        "Never-expire token cleanup",
        "Port sk-learn-pipeline-to-new-runner",
        "Rotate the API key for billing",
        "Password reset is required for the demo",
        "Token: rename the field",
        "Set password: <your-password>",
        "Read https://example.org/a:b/c@d",
        "Fix commit 0f1e2d3c4b5a69788796a5b4c3d2e1f00f1e2d3c",
        "Ask finance@example.org about ACCT-1234",
    ],
)
def test_t11_talking_about_credentials_is_allowed(citadel: Citadel, text: str) -> None:
    result = citadel.write(claim(predicate="cit:currentTask", obj=text), prov())
    assert result.decision is Decision.KEPT
