from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.signed_url import sign_image_url
from app.models.trade import OrderStatus, ProductStatus, ReviewStatus
from app.schemas.item import FoundItemOut

Money = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)]


class CirculationOut(BaseModel):
    eligible: bool
    reasons: list[str]
    product_id: int | None
    stage: str
    publicized_at: datetime | None
    claim_deadline_at: datetime | None


class FoundCirculationOut(BaseModel):
    item: FoundItemOut
    circulation: CirculationOut


class ScanOut(BaseModel):
    scanned: int
    created: int
    failed: int
    skipped: dict[str, int]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class DraftUpdate(InputModel):
    title: str | None = Field(None, min_length=1, max_length=100)
    description: str | None = Field(None, min_length=1, max_length=5000)
    category: str | None = Field(None, min_length=1, max_length=100)
    images: list[str] | None = Field(None, min_length=1, max_length=9)
    price: Money | None = None
    seller_id: int | None = Field(None, gt=0)
    disposal_basis: str | None = Field(None, min_length=1, max_length=2000)
    review_note: str | None = Field(None, max_length=2000)


class ApproveRequest(InputModel):
    custody_confirmed: Literal[True]
    public_content_confirmed: Literal[True]


class ReasonRequest(InputModel):
    reason: str = Field(min_length=1, max_length=2000)


class DeadlineUpdate(ReasonRequest):
    claim_deadline_at: datetime

    @field_validator("claim_deadline_at")
    @classmethod
    def require_timezone(cls, value):
        if value.tzinfo is None:
            raise ValueError("截止时间必须包含时区")
        return value


class OrderCreate(InputModel):
    product_id: int = Field(gt=0)


class OwnershipReviewCreate(InputModel):
    evidence: str = Field(min_length=10, max_length=3000)


class OwnershipReviewResolve(ReasonRequest):
    decision: Literal["upheld", "rejected"]


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    source_found_id: int
    title: str
    description: str
    category: str
    images: list[str]
    price: Decimal | None
    seller_id: int | None
    status: ProductStatus
    listed_at: datetime | None
    sold_at: datetime | None

    @field_validator("images")
    @classmethod
    def sign_images(cls, values):
        return [sign_image_url(value) for value in values]


class AdminProductOut(ProductOut):
    source_snapshot: dict
    disposal_basis: str
    review_note: str
    reviewed_by: int | None
    reviewed_at: datetime | None
    custody_confirmed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    product_id: int
    buyer_id: int
    seller_id: int
    price: Decimal
    status: OrderStatus
    created_at: datetime
    completed_at: datetime | None
    canceled_at: datetime | None
    # 来源拾物：IM 会话只能按 found_id / match_id 建，订单页要「联系拾得者」就必须
    # 拿到它。该字段由订单列表与详情接口填充（需 join products 表），写入类接口
    # （下单 / 取消 / 完成）返回 null，前端不会用到。
    source_found_id: int | None = None


class OwnershipReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    product_id: int
    applicant_id: int
    evidence: str
    status: ReviewStatus
    resolution: str
    reviewed_by: int | None
    created_at: datetime
    reviewed_at: datetime | None
    returned_at: datetime | None
