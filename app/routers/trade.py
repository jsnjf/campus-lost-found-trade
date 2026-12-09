import json

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import NotFoundError, ParamError, PermissionError
from app.core.ratelimit import check_rate_limit
from app.models.item import FoundItem
from app.models.trade import Order, OwnershipReview, Product, ProductStatus, ReviewStatus, utcnow
from app.models.user import User
from app.routers.deps import get_current_user, require_admin
from app.schemas.common import Page, StandardResponse, success
from app.schemas.item import FoundItemOut
from app.schemas.trade import (
    AdminProductOut, ApproveRequest, DeadlineUpdate, DraftUpdate, OrderCreate, OrderOut,
    OwnershipReviewCreate, OwnershipReviewOut, OwnershipReviewResolve, ProductOut, ReasonRequest,
    CirculationOut, FoundCirculationOut, ScanOut,
)
from app.services.audit_service import write_audit
from app.services.circulation_guard import conflict
from app.services.circulation_service import CirculationService, scan_due_items
from app.utils.image_validator import validate_images
from app.utils.storage import save_images

router = APIRouter(tags=["circulation / trade"])


def page_result(query, schema, page, page_size):
    total = query.order_by(None).count()
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    return success(data=Page[schema](items=[schema.model_validate(row) for row in rows],
                                     total=total, page=page, page_size=page_size))


def commit_result(db, row, schema):
    db.commit()
    db.refresh(row)
    return success(data=schema.model_validate(row))


def order_page(query, page, page_size):
    """订单分页，附带 products.source_found_id。

    Order 表本身不存来源拾物，要 join products 才能拿到；而 ``page_result`` 走
    ``model_validate(row)``，只能喂 ORM 实体，所以这里单独拼一次。
    """
    total = query.order_by(None).count()
    rows = (query.join(Product, Product.id == Order.product_id)
            .with_entities(Order, Product.source_found_id)
            .order_by(Order.id.desc())
            .offset((page - 1) * page_size).limit(page_size).all())
    items = []
    for order, found_id in rows:
        out = OrderOut.model_validate(order)
        out.source_found_id = found_id
        items.append(out)
    return success(data=Page[OrderOut](items=items, total=total, page=page, page_size=page_size))


@router.get("/found-items/{item_id}/circulation", response_model=StandardResponse[CirculationOut])
def found_circulation(item_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    found = db.get(FoundItem, item_id)
    if found is None:
        raise NotFoundError()
    if user.id != found.finder_id and user.role != 1:
        raise PermissionError()
    return success(data=CirculationService(db).eligibility(found))


@router.get("/users/me/found-items/history", response_model=StandardResponse[Page[FoundCirculationOut]])
def found_history(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                  db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    query = db.query(FoundItem).filter(FoundItem.finder_id == user.id).order_by(FoundItem.id.desc())
    total = query.count()
    service = CirculationService(db)
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    return success(data={"items": [{"item": FoundItemOut.from_model(row), "circulation": service.eligibility(row)}
                                   for row in rows], "total": total, "page": page, "page_size": page_size})


@router.get("/admin/circulation/candidates", response_model=StandardResponse[Page[FoundCirculationOut]])
def candidates(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
               db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    query = db.query(FoundItem).filter(FoundItem.claim_deadline_at <= utcnow()).order_by(FoundItem.id)
    total = query.count()
    service = CirculationService(db)
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    return success(data={"items": [{"item": FoundItemOut.from_model(row), "circulation": service.eligibility(row)}
                                   for row in rows], "total": total, "page": page, "page_size": page_size})


@router.post("/admin/circulation/scan", response_model=StandardResponse[ScanOut])
def scan(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    check_rate_limit(f"circulation_scan:{admin.id}", 5)
    result = scan_due_items()
    write_audit(db, user_id=admin.id, action="circulation_manual_scan", detail=json.dumps(result))
    db.commit()
    return success(data=result)


@router.post("/admin/found-items/{item_id}/claim-deadline", response_model=StandardResponse[FoundItemOut])
def extend_deadline(item_id: int, payload: DeadlineUpdate, db: Session = Depends(get_db),
                    admin: User = Depends(require_admin)):
    found = CirculationService(db).change_deadline(item_id, admin, payload.claim_deadline_at, payload.reason)
    db.commit()
    return success(data=FoundItemOut.from_model(found))


@router.get("/admin/products", response_model=StandardResponse[Page[AdminProductOut]])
def admin_products(status: ProductStatus | None = None, page: int = Query(1, ge=1),
                   page_size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db),
                   admin: User = Depends(require_admin)):
    query = db.query(Product).order_by(Product.id.desc())
    if status:
        query = query.filter(Product.status == status)
    return page_result(query, AdminProductOut, page, page_size)


@router.get("/admin/products/{product_id}", response_model=StandardResponse[AdminProductOut])
def admin_product(product_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    product = db.get(Product, product_id)
    if product is None:
        raise NotFoundError("商品不存在")
    return success(data=AdminProductOut.model_validate(product))


@router.patch("/admin/products/{product_id}/draft", response_model=StandardResponse[AdminProductOut])
def edit_draft(product_id: int, payload: DraftUpdate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    return commit_result(db, CirculationService(db).update_draft(product_id, payload, admin), AdminProductOut)


@router.post("/admin/products/{product_id}/images", response_model=StandardResponse)
async def upload_images(product_id: int, images: list[UploadFile] = File(...), db: Session = Depends(get_db),
                        admin: User = Depends(require_admin)):
    service = CirculationService(db)
    _, product = service.lock_product(product_id)
    if product.status != ProductStatus.DRAFT:
        raise conflict("仅草稿可以上传替换图片")
    if not 1 <= len(images) <= 9:
        raise ParamError("请上传 1 至 9 张图片")
    files = [(image.filename or "image.jpg", await image.read()) for image in images]
    validate_images(files)
    paths = save_images(files)
    product.images = paths
    service.audit(admin.id, "trade_images_updated", product)
    db.commit()
    return success(data={"image_paths": paths, "product": AdminProductOut.model_validate(product)})


@router.post("/admin/products/{product_id}/approve", response_model=StandardResponse[AdminProductOut])
def approve(product_id: int, payload: ApproveRequest, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    return commit_result(db, CirculationService(db).approve(product_id, admin), AdminProductOut)


@router.post("/admin/products/{product_id}/reject", response_model=StandardResponse[AdminProductOut])
def reject(product_id: int, payload: ReasonRequest, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    product = CirculationService(db).remove(product_id, admin, payload.reason, reject=True)
    return commit_result(db, product, AdminProductOut)


@router.post("/admin/products/{product_id}/remove", response_model=StandardResponse[AdminProductOut])
def remove(product_id: int, payload: ReasonRequest, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    return commit_result(db, CirculationService(db).remove(product_id, admin, payload.reason), AdminProductOut)


@router.get("/products", response_model=StandardResponse[Page[ProductOut]])
def products(keyword: str | None = Query(None, max_length=100), category: str | None = Query(None, max_length=100),
             page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
             db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    query = db.query(Product).filter(Product.status == ProductStatus.ON_SALE)
    if keyword:
        query = query.filter(or_(Product.title.contains(keyword, autoescape=True),
                                 Product.description.contains(keyword, autoescape=True)))
    if category:
        query = query.filter(Product.category == category)
    return page_result(query.order_by(Product.listed_at.desc(), Product.id.desc()), ProductOut, page, page_size)


@router.get("/products/{product_id}", response_model=StandardResponse[ProductOut])
def product_detail(product_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    product = db.get(Product, product_id)
    if product is None or product.listed_at is None or product.status in {ProductStatus.DRAFT, ProductStatus.REMOVED}:
        raise NotFoundError("商品不存在或不可公开访问")
    return success(data=ProductOut.model_validate(product))


@router.post("/orders", response_model=StandardResponse[OrderOut])
def create_order(payload: OrderCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return commit_result(db, CirculationService(db).create_order(payload.product_id, user), OrderOut)


@router.get("/orders", response_model=StandardResponse[Page[OrderOut]])
def orders(role: str = Query("all", pattern="^(all|buyer|seller)$"), page: int = Query(1, ge=1),
           page_size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db),
           user: User = Depends(get_current_user)):
    query = db.query(Order)
    if role == "buyer":
        query = query.filter(Order.buyer_id == user.id)
    elif role == "seller":
        query = query.filter(Order.seller_id == user.id)
    else:
        query = query.filter(or_(Order.buyer_id == user.id, Order.seller_id == user.id))
    return order_page(query, page, page_size)


@router.get("/admin/orders", response_model=StandardResponse[Page[OrderOut]])
def admin_orders(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                 db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    return order_page(db.query(Order), page, page_size)


@router.get("/orders/{order_id}", response_model=StandardResponse[OrderOut])
def order_detail(order_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    order = db.get(Order, order_id)
    if order is None or user.id not in {order.buyer_id, order.seller_id}:
        raise NotFoundError("订单不存在")
    out = OrderOut.model_validate(order)
    out.source_found_id = db.query(Product.source_found_id).filter(Product.id == order.product_id).scalar()
    return success(data=out)


@router.post("/orders/{order_id}/cancel", response_model=StandardResponse[OrderOut])
def cancel_order(order_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return commit_result(db, CirculationService(db).update_order(order_id, user), OrderOut)


@router.post("/orders/{order_id}/complete", response_model=StandardResponse[OrderOut])
def complete_order(order_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return commit_result(db, CirculationService(db).update_order(order_id, user, complete=True), OrderOut)


@router.post("/products/{product_id}/ownership-reviews", response_model=StandardResponse[OwnershipReviewOut])
def submit_review(product_id: int, payload: OwnershipReviewCreate, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    check_rate_limit(f"ownership_review:{user.id}", 5)
    return commit_result(db, CirculationService(db).submit_review(product_id, user, payload.evidence), OwnershipReviewOut)


@router.get("/users/me/ownership-reviews", response_model=StandardResponse[Page[OwnershipReviewOut]])
def my_reviews(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
               db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    query = db.query(OwnershipReview).filter(OwnershipReview.applicant_id == user.id).order_by(OwnershipReview.id.desc())
    return page_result(query, OwnershipReviewOut, page, page_size)


@router.get("/admin/ownership-reviews", response_model=StandardResponse[Page[OwnershipReviewOut]])
def admin_reviews(status: ReviewStatus | None = None, page: int = Query(1, ge=1),
                  page_size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db),
                  admin: User = Depends(require_admin)):
    query = db.query(OwnershipReview).order_by(OwnershipReview.id.desc())
    if status:
        query = query.filter(OwnershipReview.status == status)
    return page_result(query, OwnershipReviewOut, page, page_size)


@router.post("/admin/ownership-reviews/{review_id}/resolve", response_model=StandardResponse[OwnershipReviewOut])
def resolve_review(review_id: int, payload: OwnershipReviewResolve, db: Session = Depends(get_db),
                   admin: User = Depends(require_admin)):
    review = CirculationService(db).resolve_review(review_id, admin, payload.decision, payload.reason)
    return commit_result(db, review, OwnershipReviewOut)


@router.post("/admin/ownership-reviews/{review_id}/confirm-return", response_model=StandardResponse[OwnershipReviewOut])
def confirm_return(review_id: int, payload: ReasonRequest, db: Session = Depends(get_db),
                   admin: User = Depends(require_admin)):
    return commit_result(db, CirculationService(db).confirm_return(review_id, admin, payload.reason), OwnershipReviewOut)
