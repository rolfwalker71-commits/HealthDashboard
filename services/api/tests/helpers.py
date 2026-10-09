from health_api.db import session_maker
from health_api.models import User
from health_api.security import hash_password

PASSWORD = "correct-horse-battery"


async def make_user(email="a@example.com", role="member", password=PASSWORD, active=True) -> User:
    async with session_maker()() as db:
        u = User(email=email, password_hash=hash_password(password), display_name=email.split("@")[0],
                 role=role, is_active=active)
        db.add(u)
        await db.commit()
        return u


async def login(client, email="a@example.com", password=PASSWORD, device=None):
    body = {"email": email, "password": password}
    if device:
        body["device"] = device
    return await client.post("/api/v1/auth/login", json=body)


def bearer(tokens: dict) -> dict:
    return {"Authorization": f"Bearer {tokens['access_token']}"}
