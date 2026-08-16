import pytest


@pytest.mark.asyncio
async def test_cancel_page_success(
    client
):
    """Verify that the payment cancel page is rendered correctly."""
    response = await client.get(
        "/api/v1/cinema/payments/cancel/",
    )

    assert response.status_code == 200
    assert "Payment Canceled" in response.text
    assert "Your payment was canceled and no charge was made" in response.text
    assert "You can complete your payment later using the same checkout session" in response.text
