import httpx
import asyncio
import json
import hmac
import hashlib
import time

async def test_webhook():
    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "1234567890",
                "changes": [
                    {
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {
                                "display_phone_number": "1234567890",
                                "phone_number_id": "1234567890"
                            },
                            "contacts": [
                                {
                                    "profile": {"name": "Test User"},
                                    "wa_id": "1234567890"
                                }
                            ],
                            "messages": [
                                {
                                    "from": "1234567890",
                                    "id": "wamid.mock" + str(int(time.time() * 1000)),
                                    "timestamp": str(int(time.time())),
                                    "type": "text",
                                    "text": {"body": "Who are you?"}
                                }
                            ]
                        },
                        "field": "messages"
                    }
                ]
            }
        ]
    }

    body_bytes = json.dumps(payload).encode("utf-8")
    
    # We need to sign the request with the app secret to bypass signature validation
    # Or just let it fail if signature validation is disabled
    app_secret = "a37ad5ebcb199e0ec748afee0f3a06dd"
    signature = hmac.new(app_secret.encode(), body_bytes, hashlib.sha256).hexdigest()
    headers = {
        "Content-Type": "application/json",
        "X-Hub-Signature-256": f"sha256={signature}"
    }

    print("Sending mock webhook...")
    async with httpx.AsyncClient() as client:
        response = await client.post("http://localhost:80/webhook", content=body_bytes, headers=headers)
        print(f"Status Code: {response.status_code}")
        print(f"Response: {response.text}")

if __name__ == "__main__":
    asyncio.run(test_webhook())
