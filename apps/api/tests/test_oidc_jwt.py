"""Strict ID-token validation for the OIDC lab (F6; ADR-0052). Synthetic keys only."""

import base64
import json
from datetime import UTC, datetime

import pytest
from mediguard_api.oidc.discovery import check_issuer
from mediguard_api.oidc.jwt import TokenError, sign_hs256, verify_id_token

KEY = b"synthetic-client-secret-0123456789abcdef"
NOW = datetime(2026, 11, 5, 12, 0, tzinfo=UTC)
ISSUER = "http://127.0.0.1:9100/lab-idp"
SECONDS = NOW.timestamp()


def claims(**overrides):
    base = {
        "iss": ISSUER,
        "aud": "client-1",
        "sub": "subject-1",
        "nonce": "n-1",
        "iat": SECONDS - 5,
        "exp": SECONDS + 300,
        "email": "Person@Lab.Example",
        "email_verified": True,
        "groups": ["a", "b", 7],
    }
    return {**base, **overrides}


def verify(token, **kwargs):
    arguments = {"issuer": ISSUER, "client_id": "client-1", "nonce": "n-1", "now": NOW}
    return verify_id_token(token, KEY, **{**arguments, **kwargs})


def refuse(token, code, **kwargs):
    with pytest.raises(TokenError) as raised:
        verify(token, **kwargs)
    assert raised.value.code == code


def test_a_valid_token_yields_normalised_claims():
    result = verify(sign_hs256(claims(), KEY))
    assert result.subject == "subject-1" and result.email == "person@lab.example"
    assert result.email_verified is True and result.groups == ("a", "b")


@pytest.mark.parametrize(
    ("override", "code"),
    [
        ({"iss": "http://127.0.0.1:9100/other"}, "issuer"),
        ({"aud": "client-2"}, "audience"),
        ({"aud": ["client-1", "client-2"]}, "audience"),
        ({"nonce": "n-2"}, "nonce"),
        ({"nonce": None}, "nonce"),
        ({"exp": SECONDS - 61}, "expired"),
        ({"exp": "soon"}, "claim_type"),
        ({"nbf": SECONDS + 120}, "not_yet_valid"),
        ({"iat": SECONDS + 120}, "not_yet_valid"),
        ({"sub": ""}, "subject"),
        ({"sub": "x" * 256}, "subject"),
    ],
)
def test_claim_violations(override, code):
    refuse(sign_hs256(claims(**override), KEY), code)


def test_small_clock_skew_is_tolerated_and_azp_rescues_multiple_audiences():
    assert verify(sign_hs256(claims(exp=SECONDS - 30), KEY)).subject == "subject-1"
    both = claims(aud=["client-1", "client-2"], azp="client-1")
    assert verify(sign_hs256(both, KEY)).subject == "subject-1"


@pytest.mark.parametrize(
    "header",
    [{"alg": "none"}, {"alg": "RS256"}, {"alg": "HS384"}, {"alg": "HS256", "crit": ["x"]}, {}],
)
def test_algorithms_other_than_hs256_are_refused(header):
    refuse(sign_hs256(claims(), KEY, header=header), "algorithm")


def test_signature_and_shape_errors():
    token = sign_hs256(claims(), KEY)
    head, body, signature = token.split(".")
    refuse(head + "." + body + "." + signature[:-2] + "AA", "signature")
    refuse(sign_hs256(claims(), b"another-key-another-key-another-key-00"), "signature")
    refuse(head + "." + body, "malformed")
    refuse("a.b.c", "malformed")
    refuse(token + "x" * 9000, "malformed")
    refuse("é." + body + "." + signature, "malformed")
    encoded = base64.urlsafe_b64encode(json.dumps([1]).encode()).decode()
    refuse(f"{encoded}.{encoded}.{signature}", "malformed")


@pytest.mark.parametrize(
    "issuer",
    [
        "https://idp.example.com",
        "http://10.0.0.1/idp",
        "http://127.0.0.1:9100/idp/",
        "http://u:p@127.0.0.1/idp",
        "http://127.0.0.1/idp?x=1",
        "http://127.0.0.1/idp#f",
        "ftp://127.0.0.1/idp",
        "http://127.0.0.1:99999/idp",
        "http://localhost.evil.example/idp",
    ],
)
def test_issuers_must_be_exact_loopback_origins(issuer):
    with pytest.raises(ValueError):
        check_issuer(issuer)


def test_loopback_issuers_are_accepted():
    for issuer in ("http://127.0.0.1:9100", "http://localhost/idp", "https://127.0.0.1/a/b"):
        assert check_issuer(issuer) == issuer


def rs256_token(key, claims_, *, kid="k1", alg="RS256"):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding

    def encode(value):
        return base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")

    signing_input = encode({"alg": alg, "kid": kid}) + "." + encode(claims_)
    signature = key.sign(signing_input.encode(), padding.PKCS1v15(), hashes.SHA256())
    return signing_input + "." + base64.urlsafe_b64encode(signature).decode().rstrip("=")


def jwk_of(key, kid="k1"):
    numbers = key.public_key().public_numbers()

    def encode(value):
        raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")

    return {"kty": "RSA", "kid": kid, "n": encode(numbers.n), "e": encode(numbers.e)}


def test_rs256_verifies_against_the_jwks_and_refuses_confusion_and_bad_keys():
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(65537, 2048)
    other = rsa.generate_private_key(65537, 2048)
    token = rs256_token(key, claims())
    assert verify(token, jwks=[jwk_of(key)]).subject == "subject-1"
    refuse(token, "signature", jwks=[jwk_of(other)])
    refuse(token, "signature", jwks=[jwk_of(key, kid="other")])
    refuse(token, "signature", jwks=[])
    refuse(
        rs256_token(key, claims(), kid="k2"), "signature", jwks=[jwk_of(key), jwk_of(other, "k3")]
    )
    refuse(token[:-6] + "AAAAAA", "signature", jwks=[jwk_of(key)])
    refuse(
        rs256_token(rsa.generate_private_key(65537, 1024), claims()),
        "signature",
        jwks=[jwk_of(rsa.generate_private_key(65537, 1024))],
    )
    # Claims are still enforced after the signature.
    refuse(rs256_token(key, claims(aud="x")), "audience", jwks=[jwk_of(key)])
    # An RS256 token without a JWKS, an HS256 token with one, and other algorithms are refused.
    refuse(token, "algorithm")
    refuse(sign_hs256(claims(), KEY), "algorithm", jwks=[jwk_of(key)])
    refuse(rs256_token(key, claims(), alg="PS256"), "algorithm", jwks=[jwk_of(key)])
    # HMAC keyed with the public key material cannot pass as RS256 (the confusion attack).
    public_json = json.dumps(jwk_of(key)).encode()
    refuse(sign_hs256(claims(), public_json), "algorithm", jwks=[jwk_of(key)])
