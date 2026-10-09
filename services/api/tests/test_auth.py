import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from health_api.config import get_settings
from health_api.db import session_maker
from health_api.models import AuditEvent, Invitation
from health_api.security import create_access_token, hash_password, needs_rehash

from .helpers import PASSWORD, bearer, login, make_user


async def test_login_success_and_me(client):
    await make_user()
    r = await login(client)
    assert r.status_code == 200
    tokens = r.json()
    me = await client.get("/api/v1/me", headers=bearer(tokens))
    assert me.status_code == 200 and me.json()["email"] == "a@example.com"
    assert me.json()["locale"] == "de-CH"
    assert "password_hash" not in me.json()


async def test_password_is_argon2id(engine):
    assert hash_password("x" * 12).startswith("$argon2id$")
    assert not needs_rehash(hash_password("x" * 12))


async def test_login_wrong_password_and_unknown_user_same_error(client):
    await make_user()
    bad = await login(client, password="falsch-falsch-falsch")
    unknown = await login(client, email="nobody@example.com")
    assert bad.status_code == unknown.status_code == 401
    assert bad.json() == unknown.json()


async def test_inactive_user_cannot_login(client):
    await make_user(active=False)
    assert (await login(client)).status_code == 401


async def test_protected_endpoint_requires_token(client):
    assert (await client.get("/api/v1/me")).status_code == 401
    r = await client.get("/api/v1/me", headers={"Authorization": "Bearer abc"})
    assert r.status_code == 401


async def test_expired_access_token_rejected(client):
    import jwt
    u = await make_user()
    s = get_settings()
    old = datetime.now(UTC) - timedelta(hours=1)
    token = jwt.encode({"sub": str(u.id), "sid": str(uuid.uuid4()), "exp": old}, s.secret_key, "HS256")
    assert (await client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})).status_code == 401


async def test_access_token_without_session_rejected(client):
    u = await make_user()
    token, _ = create_access_token(u.id, uuid.uuid4())  # keine passende Session
    assert (await client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})).status_code == 401


async def test_login_rate_limit(client):
    await make_user()
    limit = get_settings().login_rate_limit
    codes = [(await login(client, password="falsch-falsch-falsch")).status_code for _ in range(limit + 2)]
    assert codes[:limit] == [401] * limit
    assert codes[-1] == 429
    assert (await login(client)).status_code == 429  # auch korrektes Passwort wird gedrosselt


async def test_refresh_rotation_and_reuse_detection(client):
    await make_user()
    t1 = (await login(client)).json()
    r2 = await client.post("/api/v1/auth/refresh", json={"refresh_token": t1["refresh_token"]})
    assert r2.status_code == 200
    t2 = r2.json()
    assert t2["refresh_token"] != t1["refresh_token"]
    assert (await client.get("/api/v1/me", headers=bearer(t2))).status_code == 200

    # Wiederverwendung des alten Tokens -> gesamte Kette wird widerrufen
    reuse = await client.post("/api/v1/auth/refresh", json={"refresh_token": t1["refresh_token"]})
    assert reuse.status_code == 401
    assert (await client.post("/api/v1/auth/refresh", json={"refresh_token": t2["refresh_token"]})).status_code == 401
    assert (await client.get("/api/v1/me", headers=bearer(t2))).status_code == 401
    async with session_maker()() as db:
        actions = set(await db.scalars(select(AuditEvent.action)))
    assert "auth.refresh_reuse_detected" in actions


async def test_logout_revokes_session(client):
    await make_user()
    t = (await login(client)).json()
    assert (await client.post("/api/v1/auth/logout", json={"refresh_token": t["refresh_token"]})).status_code == 204
    assert (await client.get("/api/v1/me", headers=bearer(t))).status_code == 401


async def test_change_password_revokes_sessions(client):
    await make_user()
    t = (await login(client)).json()
    r = await client.post("/api/v1/auth/change-password", headers=bearer(t),
                          json={"current_password": PASSWORD, "new_password": "another-long-password"})
    assert r.status_code == 204
    assert (await client.get("/api/v1/me", headers=bearer(t))).status_code == 401
    assert (await login(client, password="another-long-password")).status_code == 200
    assert (await login(client)).status_code == 401


async def test_change_password_policy(client):
    await make_user()
    t = (await login(client)).json()
    r = await client.post("/api/v1/auth/change-password", headers=bearer(t),
                          json={"current_password": PASSWORD, "new_password": "kurz"})
    assert r.status_code == 422


async def test_device_revocation_kills_its_sessions(client):
    await make_user()
    dev = {"name": "iPhone von Rolf", "platform": "ios", "model": "iPhone17,1"}
    t = (await login(client, device=dev)).json()
    other = (await login(client)).json()
    assert t["device_id"]
    r = await client.delete(f"/api/v1/me/devices/{t['device_id']}", headers=bearer(other))
    assert r.status_code == 204
    assert (await client.get("/api/v1/me", headers=bearer(t))).status_code == 401
    assert (await client.post("/api/v1/auth/refresh", json={"refresh_token": t["refresh_token"]})).status_code == 401
    assert (await client.get("/api/v1/me", headers=bearer(other))).status_code == 200


async def test_cannot_revoke_foreign_device(client):
    await make_user("a@example.com")
    await make_user("b@example.com")
    ta = (await login(client, "a@example.com", device={"name": "A", "platform": "ios"})).json()
    tb = (await login(client, "b@example.com")).json()
    r = await client.delete(f"/api/v1/me/devices/{ta['device_id']}", headers=bearer(tb))
    assert r.status_code == 404


async def test_admin_invitation_flow(client):
    await make_user("admin@example.com", role="admin")
    admin = (await login(client, "admin@example.com")).json()
    fam = await client.post("/api/v1/admin/families", headers=bearer(admin), json={"name": "Walker"})
    assert fam.status_code == 201
    inv = await client.post("/api/v1/admin/invitations", headers=bearer(admin),
                            json={"email": "Neu@Example.com", "family_id": fam.json()["id"]})
    assert inv.status_code == 201
    token = inv.json()["token"]

    # Token wird nicht im Klartext gespeichert
    async with session_maker()() as db:
        stored = await db.scalar(select(Invitation.token_hash))
    assert stored != token

    ok = await client.post("/api/v1/auth/accept-invitation",
                           json={"token": token, "display_name": "Neu", "password": "ein-langes-passwort"})
    assert ok.status_code == 201 and ok.json()["email"] == "neu@example.com"
    assert ok.json()["role"] == "member"
    again = await client.post("/api/v1/auth/accept-invitation",
                              json={"token": token, "display_name": "X", "password": "ein-langes-passwort"})
    assert again.status_code == 400

    t = (await login(client, "neu@example.com", "ein-langes-passwort")).json()
    fams = await client.get("/api/v1/me/families", headers=bearer(t))
    assert [f["name"] for f in fams.json()] == ["Walker"]


async def test_invitation_expired_and_weak_password(client):
    await make_user("admin@example.com", role="admin")
    admin = (await login(client, "admin@example.com")).json()
    token = (await client.post("/api/v1/admin/invitations", headers=bearer(admin),
                               json={"email": "x@example.com"})).json()["token"]
    weak = await client.post("/api/v1/auth/accept-invitation",
                             json={"token": token, "display_name": "X", "password": "kurz"})
    assert weak.status_code == 422
    async with session_maker()() as db:
        inv = await db.scalar(select(Invitation))
        inv.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        await db.commit()
    late = await client.post("/api/v1/auth/accept-invitation",
                             json={"token": token, "display_name": "X", "password": "ein-langes-passwort"})
    assert late.status_code == 400


async def test_no_public_registration(client):
    r = await client.post("/api/v1/auth/register", json={"email": "x@example.com", "password": "ein-langes-passwort"})
    assert r.status_code in (404, 405)


async def test_member_cannot_use_admin_api(client):
    await make_user()
    t = (await login(client)).json()
    for method, path in [("get", "/api/v1/admin/users"), ("get", "/api/v1/admin/invitations")]:
        assert (await getattr(client, method)(path, headers=bearer(t))).status_code == 403
    r = await client.post("/api/v1/admin/invitations", headers=bearer(t), json={"email": "x@example.com"})
    assert r.status_code == 403


async def test_admin_password_reset_flow(client):
    admin_u = await make_user("admin@example.com", role="admin")
    user = await make_user("u@example.com")
    admin = (await login(client, "admin@example.com")).json()
    victim = (await login(client, "u@example.com")).json()
    r = await client.post(f"/api/v1/admin/users/{user.id}/password-reset", headers=bearer(admin))
    token = r.json()["token"]
    c = await client.post("/api/v1/auth/password-reset/confirm",
                          json={"token": token, "new_password": "neues-langes-passwort"})
    assert c.status_code == 204
    assert (await client.get("/api/v1/me", headers=bearer(victim))).status_code == 401  # Sitzungen beendet
    assert (await login(client, "u@example.com", "neues-langes-passwort")).status_code == 200
    reuse = await client.post("/api/v1/auth/password-reset/confirm",
                              json={"token": token, "new_password": "noch-ein-passwort-1"})
    assert reuse.status_code == 400
    assert admin_u.id != user.id


async def test_admin_deactivation_revokes_sessions(client):
    await make_user("admin@example.com", role="admin")
    user = await make_user("u@example.com")
    admin = (await login(client, "admin@example.com")).json()
    t = (await login(client, "u@example.com")).json()
    r = await client.patch(f"/api/v1/admin/users/{user.id}", headers=bearer(admin), json={"is_active": False})
    assert r.status_code == 200
    assert (await client.get("/api/v1/me", headers=bearer(t))).status_code == 401
    assert (await login(client, "u@example.com")).status_code == 401


async def test_admin_cannot_demote_self(client):
    a = await make_user("admin@example.com", role="admin")
    admin = (await login(client, "admin@example.com")).json()
    r = await client.patch(f"/api/v1/admin/users/{a.id}", headers=bearer(admin), json={"role": "member"})
    assert r.status_code == 400


async def test_update_profile_validates_locale(client):
    await make_user()
    t = (await login(client)).json()
    ok = await client.patch("/api/v1/me", headers=bearer(t), json={"locale": "en"})
    assert ok.json()["locale"] == "en"
    assert (await client.patch("/api/v1/me", headers=bearer(t), json={"locale": "fr"})).status_code == 422


async def test_bootstrap_admin(engine):
    from health_api.bootstrap import ensure_bootstrap_admin
    from health_api.config import Settings
    s = Settings(secret_key="x" * 32, bootstrap_admin_email="Root@Example.com",
                 bootstrap_admin_password="ein-langes-passwort")
    async with session_maker()() as db:
        assert await ensure_bootstrap_admin(db, s) is True
        assert await ensure_bootstrap_admin(db, s) is False  # nur beim ersten Mal
    async with session_maker()() as db:
        from health_api.models import User
        u = await db.scalar(select(User))
        assert u.email == "root@example.com" and u.role == "admin"


async def test_health_endpoint(client):
    r = await client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


async def test_sessions_listing_and_revocation(client):
    from health_api.security import decode_access_token

    await make_user()
    t1 = (await login(client)).json()
    t2 = (await login(client)).json()
    sessions = (await client.get("/api/v1/me/sessions", headers=bearer(t1))).json()
    assert len(sessions) == 2
    own = decode_access_token(t1["access_token"])["sid"]
    other = next(s for s in sessions if s["chain_id"] != own)
    r = await client.delete(f"/api/v1/me/sessions/{other['chain_id']}", headers=bearer(t1))
    assert r.status_code == 204
    assert len((await client.get("/api/v1/me/sessions", headers=bearer(t1))).json()) == 1
    assert (await client.get("/api/v1/me", headers=bearer(t2))).status_code == 401
