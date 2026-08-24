import pytest


@pytest.mark.asyncio
async def test_success_page_success(
    client
):
    """Verify that the payment success page is rendered correctly."""

    response = await client.get(
        "/api/v1/cinema/payments/success/?session_id=cs_test_123",
    )

    assert response.status_code == 200
    assert "Payment Processing" in response.text
    assert "We’re currently processing your payment." in response.text
    assert "Your order will be updated automatically once the payment is confirmed." in response.text
