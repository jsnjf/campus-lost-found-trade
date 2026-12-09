from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta, timezone
from threading import Barrier

import pytest

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.exceptions import BizError
from app.core.security import create_access_token
from app.models import FoundItem, LostItem, MatchRecord, User
from app.models.trade import Order, Product, utcnow
from app.services.circulation_guard import ensure_claim_lane
from app.services.circulation_service import CirculationService, draft_title, scan_due_items
from app.services.cleanup import CleanupService
from app.services.maintenance_worker import _referenced_filenames
from conftest import API, PNG, auth_header


@pytest.fixture
def actors(db):
    users = {}
    for index, name in enumerate(("admin", "finder", "buyer", "other")):
        user = User(student_no=f"trade_{name}", phone=f"1380000010{index}", password_hash="unused",
                    role=int(name == "admin"))
        db.add(user)
        db.flush()
        users[name] = {"id": user.id, "headers": auth_header(create_access_token(user.id, user.role))}
    db.commit()
    return users


@pytest.fixture
def source(client, db, actors):
    response = client.post(f"{API}/found-items", headers=actors["finder"]["headers"],
                           data={"keep_status": "0", "category_name": "书包", "description": "待认领蓝色书包"},
                           files={"images": ("bag.png", PNG, "image/png")})
    assert response.status_code == 200, response.text
    found_id = response.json()["data"]["item"]["id"]
    found = db.get(FoundItem, found_id)
    assert found.publicized_at is not None
    assert abs((found.claim_deadline_at - found.publicized_at).days - settings.CLAIM_PERIOD_DAYS) == 0
    found.publicized_at = utcnow() - timedelta(days=100)
    found.claim_deadline_at = utcnow() - timedelta(days=1)
    db.commit()
    return found_id


def request(client, actors, method, path, actor="admin", expected=200, **kwargs):
    response = client.request(method, API + path, headers=actors[actor]["headers"], **kwargs)
    assert response.status_code == expected, response.text
    return response.json().get("data")


def draft(db, source):
    product, reasons = CirculationService(db).create_draft(source)
    assert not reasons
    db.commit()
    return product.id


@pytest.mark.parametrize("description, category, expected", [
    ("黑色雨伞，伞柄刻有姓名缩写", "雨伞", "黑色雨伞，伞柄刻有姓名缩写"),
    ("蓝色书包 【虚构演示物品，图片为示意插图】", "书包", "蓝色书包"),
    ("第一句足够了。第二句不该进标题", "水杯", "第一句足够了"),
    ("伞", "雨伞", "雨伞"),
    ("", "雨伞", "雨伞"),
    ("长" * 41, "雨伞", "雨伞"),
])
def test_draft_title_derives_from_description_without_internal_prefix(description, category, expected):
    """草稿标题默认值：用描述首句，退化用分类名，绝不出现"待审核："内部前缀。"""
    found = FoundItem(finder_id=1, category_name=category, description=description, keep_status=0)
    title = draft_title(found)
    assert title == expected
    assert not title.startswith("待审核")


def test_draft_title_never_leaks_to_market(client, db, actors, source):
    product = db.get(Product, draft(db, source))
    assert product.title and "待审核" not in product.title


def listed(client, db, actors, source):
    product_id = draft(db, source)
    request(client, actors, "PATCH", f"/admin/products/{product_id}/draft", json={
        "title": "蓝色书包", "description": "已核实可公开的商品描述", "price": "28.50",
        "seller_id": actors["finder"]["id"], "disposal_basis": "测试处置依据及授权记录",
    })
    request(client, actors, "POST", f"/admin/products/{product_id}/approve",
            json={"custody_confirmed": True, "public_content_confirmed": True})
    return product_id


def candidate(db, actors, source, status=0):
    lost = LostItem(publisher_id=actors["buyer"]["id"], category_name="书包", title="丢失书包",
                    description="蓝色", images=[])
    db.add(lost)
    db.flush()
    match = MatchRecord(lost_id=lost.id, found_id=source, match_score=85, status=status)
    db.add(match)
    db.commit()
    return match.id


def test_full_sale_preserves_provenance(client, db, actors, source):
    product_id = listed(client, db, actors, source)
    public = request(client, actors, "GET", f"/products/{product_id}", "buyer")
    assert public["source_found_id"] == source
    assert not {"source_snapshot", "disposal_basis", "review_note"}.intersection(public)
    order = request(client, actors, "POST", "/orders", "buyer", json={"product_id": product_id})
    assert order["price"] == "28.50"
    # 订单要能溯源回来源拾物：前端「联系拾得者」正是靠它复用拾物会话（IM 只认 found_id）
    assert request(client, actors, "GET", "/orders", "buyer")["items"][0]["source_found_id"] == source
    assert request(client, actors, "GET", "/admin/orders")["items"][0]["source_found_id"] == source
    detail = request(client, actors, "GET", f"/orders/{order['id']}", "buyer")
    assert detail["source_found_id"] == source
    request(client, actors, "POST", "/orders", "other", expected=409, json={"product_id": product_id})
    request(client, actors, "POST", f"/orders/{order['id']}/complete", "finder", expected=403)
    completed = request(client, actors, "POST", f"/orders/{order['id']}/complete", "buyer")
    assert completed["status"] == "completed"
    request(client, actors, "POST", f"/orders/{order['id']}/complete", "buyer")
    request(client, actors, "POST", f"/orders/{order['id']}/cancel", "buyer", expected=409)
    db.expire_all()
    assert db.get(Product, product_id).status == "sold"
    assert db.get(FoundItem, source).status == 0
    assert db.get(Order, order["id"]).active_product_id is None


@pytest.mark.parametrize("mutation,reason", [
    ({"keep_status": 1}, "not_in_custody"), ({"status": 1}, "resolved"),
    ({"deleted_at": utcnow()}, "deleted"), ({"claim_deadline_at": None}, "deadline_not_set"),
    ({"claim_deadline_at": utcnow() + timedelta(days=1)}, "not_due"),
    ({"category_name": "校园卡"}, "excluded_category"),
])
def test_ineligible_sources(db, actors, source, mutation, reason):
    found = db.get(FoundItem, source)
    for field, value in mutation.items():
        setattr(found, field, value)
    db.commit()
    product, reasons = CirculationService(db).create_draft(source)
    assert product is None and reason in reasons


@pytest.mark.parametrize("status,blocked", [(0, False), (1, True), (4, True)])
def test_candidate_is_not_active_claim(db, actors, source, status, blocked):
    candidate(db, actors, source, status)
    product, reasons = CirculationService(db).create_draft(source)
    assert (product is None) == blocked
    assert ("claim_in_progress" in reasons) == blocked


def test_scan_is_idempotent_and_draft_private(client, db, actors, source):
    assert scan_due_items(batch_size=1)["created"] == 1
    assert scan_due_items(batch_size=1)["created"] == 0
    product_id = db.query(Product).one().id
    request(client, actors, "GET", f"/products/{product_id}", "buyer", expected=404)
    request(client, actors, "POST", "/orders", "buyer", expected=409, json={"product_id": product_id})
    request(client, actors, "GET", "/admin/products", "buyer", expected=403)
    request(client, actors, "POST", f"/admin/products/{product_id}/approve", expected=422, json={})
    request(client, actors, "POST", f"/admin/products/{product_id}/approve", expected=422,
            json={"custody_confirmed": True, "public_content_confirmed": True})
    request(client, actors, "POST", f"/admin/products/{product_id}/reject", json={"reason": "不予处置"})
    assert scan_due_items()["created"] == 0
    ensure_claim_lane(db, source)


@pytest.mark.parametrize("price", ["0", "-1", "2.345", "100000000", "NaN"])
def test_price_validation(client, db, actors, source, price):
    product_id = draft(db, source)
    request(client, actors, "PATCH", f"/admin/products/{product_id}/draft", expected=422, json={"price": price})


def replace_images(client, actors, product_id, count=1, actor="admin", expected=200):
    files = [("images", (f"shot{index}.png", PNG, "image/png")) for index in range(count)]
    response = client.post(f"{API}/admin/products/{product_id}/images",
                           headers=actors[actor]["headers"], files=files)
    assert response.status_code == expected, response.text
    return response.json().get("data")


def test_admin_replaces_draft_images_as_a_group(client, db, actors, source):
    """换图接口的契约（前端「上传并替换」直接调它）：multipart 字段名 images，整组替换。"""
    product_id = draft(db, source)
    data = replace_images(client, actors, product_id, count=3)
    assert len(data["image_paths"]) == 3
    # AdminProductOut 里的 images 带签名参数，image_paths 是裸路径，比较时去掉 query
    assert [image.split("?")[0] for image in data["product"]["images"]] == data["image_paths"]
    # 再传 1 张：是替换而非追加
    db.expire_all()
    assert db.get(Product, product_id).images == data["image_paths"]
    again = replace_images(client, actors, product_id, count=1)
    assert len(again["image_paths"]) == 1


def test_replace_images_guards(client, db, actors, source):
    product_id = draft(db, source)
    # 1~9 张之外直接拒绝
    replace_images(client, actors, product_id, count=10, expected=422)
    # 非管理员不可调用
    replace_images(client, actors, product_id, count=1, actor="buyer", expected=403)
    # 已上架商品不允许换图
    request(client, actors, "PATCH", f"/admin/products/{product_id}/draft", json={
        "title": "蓝色书包", "description": "已核实可公开的商品描述", "price": "28.50",
        "seller_id": actors["finder"]["id"], "disposal_basis": "测试处置依据及授权记录",
    })
    request(client, actors, "POST", f"/admin/products/{product_id}/approve",
            json={"custody_confirmed": True, "public_content_confirmed": True})
    replace_images(client, actors, product_id, count=1, expected=409)


def test_cancel_and_self_purchase(client, db, actors, source):
    product_id = listed(client, db, actors, source)
    request(client, actors, "POST", "/orders", "finder", expected=422, json={"product_id": product_id})
    order = request(client, actors, "POST", "/orders", "buyer", json={"product_id": product_id})
    request(client, actors, "POST", f"/orders/{order['id']}/cancel", "other", expected=403)
    request(client, actors, "POST", f"/orders/{order['id']}/cancel", "buyer")
    request(client, actors, "POST", "/orders", "other", json={"product_id": product_id})


def objection(client, actors, product_id, actor="other"):
    return request(client, actors, "POST", f"/products/{product_id}/ownership-reviews", actor,
                   json={"evidence": "我可以提供该书包购买凭证以及独有标记"})["id"]


def test_freeze_cancel_and_resume(client, db, actors, source):
    product_id = listed(client, db, actors, source)
    order = request(client, actors, "POST", "/orders", "buyer", json={"product_id": product_id})
    review_id = objection(client, actors, product_id)
    assert objection(client, actors, product_id) == review_id
    request(client, actors, "POST", f"/orders/{order['id']}/complete", "buyer", expected=409)
    request(client, actors, "POST", f"/orders/{order['id']}/cancel", "buyer")
    assert request(client, actors, "GET", f"/products/{product_id}", "buyer")["status"] == "frozen"
    request(client, actors, "POST", f"/admin/ownership-reviews/{review_id}/resolve",
            json={"decision": "rejected", "reason": "证据不符"})
    assert request(client, actors, "GET", f"/products/{product_id}", "buyer")["status"] == "on_sale"


def test_upheld_review_cancels_order_and_returns_source(client, db, actors, source):
    product_id = listed(client, db, actors, source)
    order = request(client, actors, "POST", "/orders", "buyer", json={"product_id": product_id})
    review_id = objection(client, actors, product_id)
    request(client, actors, "POST", f"/admin/ownership-reviews/{review_id}/resolve",
            json={"decision": "upheld", "reason": "证据核验通过"})
    request(client, actors, "POST", f"/admin/ownership-reviews/{review_id}/confirm-return",
            json={"reason": "已当面核验并交还失主"})
    db.expire_all()
    assert db.get(Order, order["id"]).status == "canceled"
    assert db.get(FoundItem, source).status == 1
    assert scan_due_items()["created"] == 0


def test_post_sale_review_keeps_completed_history(client, db, actors, source):
    product_id = listed(client, db, actors, source)
    order = request(client, actors, "POST", "/orders", "buyer", json={"product_id": product_id})
    request(client, actors, "POST", f"/orders/{order['id']}/complete", "buyer")
    review_id = objection(client, actors, product_id)
    request(client, actors, "POST", f"/admin/ownership-reviews/{review_id}/resolve",
            json={"decision": "upheld", "reason": "转入线下后续协商"})
    request(client, actors, "POST", f"/admin/ownership-reviews/{review_id}/confirm-return", expected=409,
            json={"reason": "不能覆盖成交历史"})
    assert request(client, actors, "GET", f"/products/{product_id}", "buyer")["status"] == "sold"


def test_multiple_reviews_must_settle_before_return(client, db, actors, source):
    product_id = listed(client, db, actors, source)
    first = objection(client, actors, product_id, "buyer")
    second = objection(client, actors, product_id, "other")
    request(client, actors, "POST", f"/admin/ownership-reviews/{first}/resolve",
            json={"decision": "upheld", "reason": "核实失主"})
    request(client, actors, "POST", f"/admin/ownership-reviews/{first}/confirm-return", expected=409,
            json={"reason": "还有待核实异议"})
    request(client, actors, "POST", f"/admin/ownership-reviews/{second}/resolve", expected=409,
            json={"decision": "upheld", "reason": "不能重复认定"})
    request(client, actors, "POST", f"/admin/ownership-reviews/{second}/resolve",
            json={"decision": "rejected", "reason": "第二份证据不符"})
    request(client, actors, "POST", f"/admin/ownership-reviews/{first}/confirm-return", json={"reason": "交接完成"})


def test_listing_blocks_original_claim_and_contact_entries(client, db, actors, source):
    match_id = candidate(db, actors, source)
    session = request(client, actors, "POST", "/im/sessions", "buyer", json={"match_id": match_id})
    listed(client, db, actors, source)
    for suffix, payload in [("claim", {"claim_reason": "特征与我的物品吻合"}),
                            ("handover/generate", {}), ("confirm-return", {}),
                            ("self-complete", {}), ("claim-complete", {}),
                            ("handover/verify", {"code": "1234", "role": "lost"})]:
        request(client, actors, "POST", f"/matches/{match_id}/{suffix}", "buyer", expected=409, json=payload)
    request(client, actors, "POST", "/im/sessions", "buyer", expected=409, json={"found_id": source})
    request(client, actors, "POST", f"/im/sessions/{session['id']}/success", "buyer", expected=409)
    request(client, actors, "GET", f"/found-items/{source}", "buyer", expected=404)
    assert not request(client, actors, "GET", "/found-items", "buyer")["items"]


def test_pending_claim_blocks_draft_approval(client, db, actors, source):
    product_id = draft(db, source)
    match_id = candidate(db, actors, source)
    request(client, actors, "POST", f"/matches/{match_id}/claim", "buyer", json={"claim_reason": "提供详细的所有权证明"})
    request(client, actors, "POST", f"/admin/products/{product_id}/approve", expected=409,
            json={"custody_confirmed": True, "public_content_confirmed": True})


def test_return_before_listing_retires_draft(client, db, actors, source):
    product_id = draft(db, source)
    match_id = candidate(db, actors, source)
    request(client, actors, "POST", f"/matches/{match_id}/claim", "buyer", json={"claim_reason": "提供详细的所有权证明"})
    lost_code = request(client, actors, "POST", f"/matches/{match_id}/handover/generate", "buyer")["code"]
    finder_code = request(client, actors, "POST", f"/matches/{match_id}/handover/generate", "finder")["code"]
    request(client, actors, "POST", f"/matches/{match_id}/handover/verify", "buyer",
            json={"code": finder_code, "role": "lost"})
    request(client, actors, "POST", f"/matches/{match_id}/handover/verify", "finder",
            json={"code": lost_code, "role": "finder"})
    db.expire_all()
    assert db.get(FoundItem, source).status == 1
    assert db.get(Product, product_id).status == "removed"
    assert scan_due_items()["created"] == 0


def test_deadline_history_and_cleanup(client, db, actors, source, monkeypatch):
    product_id = draft(db, source)
    found = db.get(FoundItem, source)
    old_deadline = found.claim_deadline_at
    found.expires_at = utcnow() - timedelta(days=400)
    db.commit()
    monkeypatch.setattr(settings, "CLAIM_PERIOD_DAYS", 120)
    assert db.get(FoundItem, source).claim_deadline_at == old_deadline
    history = request(client, actors, "GET", "/users/me/found-items/history", "finder")
    assert history["items"][0]["circulation"]["product_id"] == product_id
    product = db.get(Product, product_id)
    product.images = ["/uploads/trade-only.png"]
    db.commit()
    assert "trade-only.png" in _referenced_filenames(db)
    assert found.images[0].rsplit("/", 1)[-1] in _referenced_filenames(db)
    CleanupService(db).run_once()
    assert db.get(FoundItem, source) is not None
    request(client, actors, "POST", f"/admin/found-items/{source}/claim-deadline",
            json={"claim_deadline_at": (utcnow() + timedelta(days=30)).replace(tzinfo=timezone.utc).isoformat(),
                  "reason": "延长公示"})
    request(client, actors, "POST", f"/admin/products/{product_id}/approve", expected=409,
            json={"custody_confirmed": True, "public_content_confirmed": True})


def test_concurrent_buyers_get_one_order(client, db, actors, source):
    product_id = listed(client, db, actors, source)
    barrier = Barrier(2)

    def buy(actor):
        with SessionLocal() as session:
            buyer = session.get(User, actors[actor]["id"])
            barrier.wait(timeout=10)
            try:
                CirculationService(session).create_order(product_id, buyer)
                session.commit()
                return "purchased"
            except BizError:
                session.rollback()
                return "blocked"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(buy, ["buyer", "other"]))
    assert sorted(outcomes) == ["blocked", "purchased"]
    assert db.query(Order).filter(Order.status == "pending").count() == 1


def test_concurrent_claim_and_approval_are_exclusive(client, db, actors, source):
    product_id = draft(db, source)
    match_id = candidate(db, actors, source)
    request(client, actors, "PATCH", f"/admin/products/{product_id}/draft", json={
        "title": "书包", "description": "核实信息", "price": "10", "seller_id": actors["finder"]["id"],
        "disposal_basis": "测试授权",
    })
    barrier = Barrier(2)

    def act(operation):
        with SessionLocal() as session:
            barrier.wait(timeout=10)
            try:
                if operation == "claim":
                    ensure_claim_lane(session, source)
                    session.get(MatchRecord, match_id).status = 1
                else:
                    CirculationService(session).approve(product_id, session.get(User, actors["admin"]["id"]))
                session.commit()
                return "success"
            except BizError:
                session.rollback()
                return "blocked"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(act, ["claim", "approve"]))
    assert sorted(outcomes) == ["blocked", "success"]
