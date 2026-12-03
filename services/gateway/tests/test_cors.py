import pytest


@pytest.mark.parametrize(
    "origin",
    [
        "https://app.lithoapp.online",
        "https://lithoapp.online",
        "https://www.lithoapp.online",
    ],
)
def test_preflight_accepts_trusted_origin(api_client, origin):
    response = api_client.options(
        "/auth/login",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-csrf-token",
        },
    )

    assert response.status_code == 200
    assert (
        response.headers["access-control-allow-origin"]
        == origin
    )
    assert response.headers["access-control-allow-credentials"] == "true"
    assert "POST" in response.headers["access-control-allow-methods"]
    allowed_headers = response.headers["access-control-allow-headers"].lower()
    assert "content-type" in allowed_headers
    assert "x-csrf-token" in allowed_headers


def test_preflight_rejects_untrusted_origin(api_client):
    response = api_client.options(
        "/auth/login",
        headers={
            "Origin": "https://attacker.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-csrf-token",
        },
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers
