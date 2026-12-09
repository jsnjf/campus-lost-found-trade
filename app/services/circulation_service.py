import re
from collections import Counter
from datetime import timedelta, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.exceptions import NotFoundError, ParamError, PermissionError
from app.models.category import Category
from app.models.item import FoundItem
from app.models.match import MatchRecord
from app.models.trade import Order, OrderStatus, OwnershipReview, Product, ProductStatus, ReviewStatus, utcnow
from app.models.user import User
from app.schemas.common import FoundItemStatus, KeepStatus, MatchStatus
from app.services.audit_service import write_audit
from app.services.circulation_guard import conflict, lock_found, source_product


def draft_title(found: FoundItem) -> str:
    """草稿标题的默认值。

    旧实现固定写 `f"待审核：{分类}"`：管理员审核时若不改标题，这个内部命名会原样
    出现在二手市场（"待审核：书包"）。改为取拾物描述的首句——它是拾得者自己写的、
    对外信息量最大的一句；首句过短、过长或为空时退回分类名（标题太长读起来像正文，
    上限取 24 字）。最终仍由管理员在审核环节确认。
    """
    desc = re.sub(r"【[^】]*】", "", (found.description or "").strip()).strip()
    head = re.split(r"[。；;！!？?\n]", desc)[0].strip().rstrip("，,、")
    if 4 <= len(head) <= 24:
        return head[:100]
    return (found.category_name or "拾获物品")[:100]


class CirculationService:
    def __init__(self, db: Session):
        self.db = db

    def eligibility(self, found: FoundItem, *, ignore_product: bool = False, lock: bool = False) -> dict:
        reasons = []
        now = utcnow()
        if found.publicized_at is None or found.claim_deadline_at is None:
            reasons.append("deadline_not_set")
        elif found.claim_deadline_at > now:
            reasons.append("not_due")
        if found.deleted_at is not None:
            reasons.append("deleted")
        if int(found.status) != int(FoundItemStatus.PENDING):
            reasons.append("resolved")
        if int(found.keep_status) != int(KeepStatus.KEEPING):
            reasons.append("not_in_custody")
        category = self.db.get(Category, found.category_id) if found.category_id else None
        names = [found.category_name, category.name if category else ""]
        excluded = [value.strip() for value in settings.CIRCULATION_EXCLUDED_CATEGORIES.split(",") if value.strip()]
        if any(term in name for term in excluded for name in names):
            reasons.append("excluded_category")
        claims = select(MatchRecord.id).where(
            MatchRecord.found_id == found.id,
            MatchRecord.status.in_([int(MatchStatus.CLAIMING), int(MatchStatus.MANUAL_PENDING)]),
        ).limit(1)
        if lock:
            claims = claims.with_for_update()
        if self.db.scalar(claims) is not None:
            reasons.append("claim_in_progress")
        product = source_product(self.db, found.id, lock=lock)
        if product is not None:
            if not ignore_product:
                reasons.append("already_converted")
            reviews = select(OwnershipReview.id).where(
                OwnershipReview.product_id == product.id,
                OwnershipReview.status.in_([ReviewStatus.PENDING, ReviewStatus.UPHELD]),
            ).limit(1)
            if lock:
                reviews = reviews.with_for_update()
            if self.db.scalar(reviews) is not None:
                reasons.append("ownership_review_pending")
        return {
            "eligible": not reasons,
            "reasons": reasons,
            "product_id": product.id if product else None,
            "stage": product.status if product else ("returned" if found.status == 1 else "claiming"),
            "publicized_at": found.publicized_at,
            "claim_deadline_at": found.claim_deadline_at,
        }

    def create_draft(self, found_id: int) -> tuple[Product | None, list[str]]:
        found = lock_found(self.db, found_id)
        check = self.eligibility(found, lock=True)
        if not check["eligible"]:
            return None, check["reasons"]
        product = Product(
            source_found_id=found.id,
            title=draft_title(found),
            description=found.description or "",
            category=found.category_name,
            images=list(found.images or []),
            status=ProductStatus.DRAFT,
            source_snapshot={
                "found_id": found.id,
                "finder_id": found.finder_id,
                "category_name": found.category_name,
                "description": found.description,
                "images": list(found.images or []),
                "tags": list(found.tags or []),
                "appearance": found.appearance,
                "features": found.features,
                "publicized_at": found.publicized_at.isoformat(),
                "claim_deadline_at": found.claim_deadline_at.isoformat(),
            },
        )
        self.db.add(product)
        self.db.flush()
        self.audit(None, "trade_draft_created", product, f"source_found_id={found.id}")
        return product, []

    def lock_product(self, product_id: int) -> tuple[FoundItem, Product]:
        found_id = self.db.scalar(select(Product.source_found_id).where(Product.id == product_id))
        if found_id is None:
            raise NotFoundError("商品不存在")
        found = lock_found(self.db, found_id)
        return found, source_product(self.db, found_id, lock=True)

    def audit(self, actor_id, action, product, detail=""):
        write_audit(self.db, user_id=actor_id, action=action, target_type="product", target_id=product.id, detail=detail)

    def validate_images(self, paths: list[str]):
        root = Path(settings.UPLOAD_DIR).resolve()
        for path in paths:
            if not path.startswith("/uploads/") or "?" in path or "\\" in path:
                raise ParamError("商品图片必须使用内部上传路径，不得使用签名链接或外部地址")
            full = (root / path.removeprefix("/uploads/")).resolve()
            if root not in full.parents or not full.is_file():
                raise ParamError("商品图片不存在或路径无效")

    def update_draft(self, product_id, payload, actor):
        _, product = self.lock_product(product_id)
        if product.status != ProductStatus.DRAFT:
            raise conflict("仅待审草稿可以编辑")
        values = payload.model_dump(exclude_unset=True)
        for key, value in values.items():
            if value is None and key not in {"price", "seller_id"}:
                raise ParamError(f"{key} 不可为空")
        if "images" in values:
            self.validate_images(values["images"])
        if values.get("seller_id") is not None:
            self.active_user(values["seller_id"])
        for key, value in values.items():
            setattr(product, key, value)
        self.audit(actor.id, "trade_draft_updated", product, ",".join(sorted(values)))
        return product

    def active_user(self, user_id):
        user = self.db.get(User, user_id)
        if user is None or user.status != 0:
            raise ParamError("指定用户不存在或已被封禁")
        return user

    def approve(self, product_id, actor):
        found, product = self.lock_product(product_id)
        if product.status != ProductStatus.DRAFT:
            raise conflict("商品不是待审草稿")
        check = self.eligibility(found, ignore_product=True, lock=True)
        if not check["eligible"]:
            raise conflict("不能上架：" + ",".join(check["reasons"]))
        if not all([product.title.strip(), product.description.strip(), product.images, product.price,
                    product.seller_id, product.disposal_basis.strip()]):
            raise ParamError("请补全标题、描述、图片、价格、卖家和处置依据")
        if product.price <= 0:
            raise ParamError("价格必须大于零")
        self.active_user(product.seller_id)
        self.validate_images(product.images)
        product.status = ProductStatus.ON_SALE
        product.reviewed_by = actor.id
        product.reviewed_at = product.custody_confirmed_at = product.listed_at = utcnow()
        self.audit(actor.id, "trade_approved", product, product.disposal_basis)
        return product

    def remove(self, product_id, actor, reason, *, reject=False):
        _, product = self.lock_product(product_id)
        allowed = {ProductStatus.DRAFT} if reject else {ProductStatus.ON_SALE, ProductStatus.RESERVED}
        if product.status not in allowed:
            raise conflict("当前商品状态不允许此操作，请先处理归属异议或未完成流程")
        self.cancel_pending(product)
        product.status = ProductStatus.REMOVED
        product.review_note = reason
        product.reviewed_by = actor.id
        product.reviewed_at = utcnow()
        self.audit(actor.id, "trade_rejected" if reject else "trade_removed", product, reason)
        return product

    def change_deadline(self, found_id, actor, deadline, reason):
        found = lock_found(self.db, found_id)
        product = source_product(self.db, found_id, lock=True)
        if found.deleted_at or found.status != int(FoundItemStatus.PENDING):
            raise conflict("已归还或删除的记录不能设置公示期限")
        if product is not None and product.status != ProductStatus.DRAFT:
            raise conflict("进入交易处置后不能直接修改认领期限")
        deadline = deadline.astimezone(timezone.utc).replace(tzinfo=None)
        if deadline <= utcnow():
            raise ParamError("新的截止时间必须在未来")
        if found.publicized_at is None:
            minimum = utcnow() + timedelta(days=settings.CLAIM_PERIOD_DAYS)
            if deadline < minimum:
                raise ParamError("历史记录启用转售需重新完成配置的完整公示期")
            found.publicized_at = utcnow()
        elif found.claim_deadline_at is not None and deadline <= found.claim_deadline_at:
            raise ParamError("认领期限只能延长")
        found.claim_deadline_at = deadline
        if found.expires_at is None or found.expires_at < deadline:
            found.expires_at = deadline
        write_audit(self.db, user_id=actor.id, action="claim_deadline_extended", target_type="found",
                    target_id=found.id, detail=f"{deadline.isoformat()};{reason}")
        return found

    def create_order(self, product_id, buyer):
        found, product = self.lock_product(product_id)
        if product.status != ProductStatus.ON_SALE:
            raise conflict("商品当前不可购买")
        if found.deleted_at or found.status != int(FoundItemStatus.PENDING):
            raise conflict("商品来源已失效")
        if product.seller_id == buyer.id:
            raise ParamError("不能购买自己的商品")
        self.active_user(product.seller_id)
        product.status = ProductStatus.RESERVED
        order = Order(product_id=product.id, active_product_id=product.id, buyer_id=buyer.id,
                      seller_id=product.seller_id, price=product.price)
        self.db.add(order)
        self.db.flush()
        self.audit(buyer.id, "trade_order_created", product, f"order_id={order.id}")
        return order

    def lock_order(self, order_id):
        product_id = self.db.scalar(select(Order.product_id).where(Order.id == order_id))
        if product_id is None:
            raise NotFoundError("订单不存在")
        found, product = self.lock_product(product_id)
        order = self.db.scalar(select(Order).where(Order.id == order_id).with_for_update()
                               .execution_options(populate_existing=True))
        return found, product, order

    def update_order(self, order_id, actor, *, complete=False):
        found, product, order = self.lock_order(order_id)
        if actor.id not in {order.buyer_id, order.seller_id}:
            raise PermissionError("仅订单参与者可操作")
        if complete and actor.id != order.buyer_id:
            raise PermissionError("仅买家可以确认完成")
        target = OrderStatus.COMPLETED if complete else OrderStatus.CANCELED
        if order.status == target:
            return order
        if order.status != OrderStatus.PENDING:
            raise conflict("订单已结束，不能改变终态")
        if complete:
            if product.status != ProductStatus.RESERVED or found.deleted_at or found.status != 0:
                raise conflict("商品已冻结或来源失效，不能完成订单")
            product.status = ProductStatus.SOLD
            product.sold_at = order.completed_at = utcnow()
        else:
            order.canceled_at = utcnow()
            if product.status == ProductStatus.RESERVED:
                product.status = ProductStatus.ON_SALE
        order.status = target
        order.active_product_id = None
        self.audit(actor.id, "trade_order_completed" if complete else "trade_order_canceled",
                   product, f"order_id={order.id}")
        return order

    def cancel_pending(self, product):
        orders = self.db.scalars(select(Order).where(Order.product_id == product.id, Order.status == OrderStatus.PENDING)
                                  .with_for_update().execution_options(populate_existing=True)).all()
        for order in orders:
            order.status = OrderStatus.CANCELED
            order.active_product_id = None
            order.canceled_at = utcnow()

    def submit_review(self, product_id, actor, evidence):
        _, product = self.lock_product(product_id)
        if product.status not in {ProductStatus.ON_SALE, ProductStatus.RESERVED, ProductStatus.FROZEN, ProductStatus.SOLD}:
            raise conflict("当前商品不接受交易归属异议")
        existing = self.db.scalar(select(OwnershipReview).where(
            OwnershipReview.product_id == product_id, OwnershipReview.applicant_id == actor.id,
            OwnershipReview.status == ReviewStatus.PENDING,
        ).with_for_update())
        if existing:
            return existing
        review = OwnershipReview(product_id=product_id, applicant_id=actor.id, evidence=evidence)
        self.db.add(review)
        if product.status != ProductStatus.SOLD:
            product.status = ProductStatus.FROZEN
        self.db.flush()
        self.audit(actor.id, "trade_ownership_submitted", product, f"review_id={review.id}")
        return review

    def lock_review(self, review_id):
        product_id = self.db.scalar(select(OwnershipReview.product_id).where(OwnershipReview.id == review_id))
        if product_id is None:
            raise NotFoundError("归属异议不存在")
        found, product = self.lock_product(product_id)
        review = self.db.scalar(select(OwnershipReview).where(OwnershipReview.id == review_id).with_for_update()
                                .execution_options(populate_existing=True))
        return found, product, review

    def resolve_review(self, review_id, actor, decision, reason):
        _, product, review = self.lock_review(review_id)
        if review.status != ReviewStatus.PENDING:
            raise conflict("该异议已处理")
        if decision == ReviewStatus.UPHELD:
            existing_owner = self.db.scalar(select(OwnershipReview.id).where(
                OwnershipReview.product_id == product.id, OwnershipReview.id != review.id,
                OwnershipReview.status.in_([ReviewStatus.UPHELD, ReviewStatus.RETURNED]),
            ).with_for_update().limit(1))
            if existing_owner is not None:
                raise conflict("该物品已有核验成立的归属，不能同时认定另一申请人为失主")
        review.status = decision
        review.resolution = reason
        review.reviewed_by = actor.id
        review.reviewed_at = utcnow()
        self.db.flush()
        if product.status != ProductStatus.SOLD:
            if decision == ReviewStatus.UPHELD:
                self.cancel_pending(product)
                product.status = ProductStatus.REMOVED
                product.review_note = "归属异议成立，等待管理员确认归还"
            elif product.status == ProductStatus.FROZEN:
                unsettled = self.db.scalar(select(OwnershipReview.id).where(
                    OwnershipReview.product_id == product.id,
                    OwnershipReview.status.in_([ReviewStatus.PENDING, ReviewStatus.UPHELD]),
                ).with_for_update().limit(1))
                if unsettled is None:
                    pending = self.db.scalar(select(Order.id).where(
                        Order.product_id == product.id, Order.status == OrderStatus.PENDING,
                    ).with_for_update().limit(1))
                    product.status = ProductStatus.RESERVED if pending else ProductStatus.ON_SALE
        self.audit(actor.id, "trade_ownership_resolved", product, f"review_id={review.id};{decision};{reason}")
        return review

    def confirm_return(self, review_id, actor, reason):
        found, product, review = self.lock_review(review_id)
        if review.status != ReviewStatus.UPHELD or product.status != ProductStatus.REMOVED or product.sold_at is not None:
            raise conflict("仅未成交且异议成立的物品可确认归还")
        if found.status == int(FoundItemStatus.RESOLVED):
            raise conflict("物品已归还")
        competing = self.db.scalar(select(OwnershipReview.id).where(
            OwnershipReview.product_id == product.id, OwnershipReview.id != review.id,
            OwnershipReview.status.in_([ReviewStatus.PENDING, ReviewStatus.UPHELD]),
        ).with_for_update().limit(1))
        if competing is not None:
            raise conflict("请先处理其余未结归属异议")
        found.status = int(FoundItemStatus.RESOLVED)
        review.status = ReviewStatus.RETURNED
        review.returned_at = utcnow()
        self.audit(actor.id, "trade_ownership_returned", product, f"review_id={review.id};{reason}")
        return review


def scan_due_items(session_factory=SessionLocal, *, batch_size=None) -> dict:
    batch_size = batch_size or settings.CIRCULATION_BATCH_SIZE
    counts = {"scanned": 0, "created": 0, "failed": 0, "skipped": {}}
    skipped = Counter()
    last_id = 0
    with session_factory() as db:
        upper_id = db.scalar(select(FoundItem.id).order_by(FoundItem.id.desc()).limit(1)) or 0
    while last_id < upper_id:
        with session_factory() as db:
            found_ids = list(db.scalars(select(FoundItem.id).where(
                FoundItem.id > last_id, FoundItem.id <= upper_id,
                FoundItem.claim_deadline_at <= utcnow(),
                ~FoundItem.id.in_(select(Product.source_found_id)),
            ).order_by(FoundItem.id).limit(batch_size)))
        if not found_ids:
            break
        for found_id in found_ids:
            counts["scanned"] += 1
            with session_factory() as db:
                try:
                    product, reasons = CirculationService(db).create_draft(found_id)
                    db.commit()
                    counts["created"] += int(product is not None)
                    skipped.update(reasons)
                except IntegrityError:
                    db.rollback()
                    if source_product(db, found_id) is not None:
                        skipped["already_converted"] += 1
                    else:
                        counts["failed"] += 1
                except Exception:
                    import logging

                    db.rollback()
                    counts["failed"] += 1
                    logging.getLogger("circulation").exception("草稿生成失败 found_id=%s", found_id)
            last_id = found_id
    counts["skipped"] = dict(skipped)
    return counts
