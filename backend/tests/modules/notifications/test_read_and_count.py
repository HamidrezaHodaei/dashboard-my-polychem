from app.extensions import db
from app.modules.notifications import services
from tests.core4.factories import auth_headers, make_user


def test_opening_is_per_user_and_leaves_the_unread_list(client):
    a, b = make_user(), make_user()
    for u in (a, b):
        services.notify(u.id, "OTHER", "پیام", "متن")
    db.session.commit()
    ha, hb = auth_headers(a), auth_headers(b)
    unread = lambda h: client.get("/api/notifications?unread=1", headers=h).get_json()["data"]  # noqa: E731
    mine = unread(ha)["items"][0]["id"]
    theirs = unread(hb)["items"][0]["id"]
    # another user's id is ignored
    client.post("/api/notifications/read", json={"ids": [theirs]}, headers=ha)
    assert unread(hb)["unread_count"] == 1
    client.post("/api/notifications/read", json={"ids": [mine]}, headers=ha)
    assert unread(ha) ["items"] == [] and unread(ha)["unread_count"] == 0
    assert unread(hb)["unread_count"] == 1
