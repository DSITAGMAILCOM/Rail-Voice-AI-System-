import os
from pathlib import Path
from dotenv import load_dotenv
from sarvamai import SarvamAI

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

client = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"])

response = client.chat.completions(
    model="sarvam-105b-conversations",
    messages=[
        {
            "role": "system",
            "content": (
                "You are a helpful AI assistant with chat, TTS, STT, and simulated UPI payment support. "
                "Never execute real transactions. When the user requests a payment, always ask for "
                "missing UPI ID and 4-digit PIN before simulating confirmation."
            ),
        },
        {"role": "user", "content": "I want to pay 200 rupees to my friend."},
    ],
    temperature=0.2,
    max_tokens=150,
)

print(response.choices[0].message.content)
