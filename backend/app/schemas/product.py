from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints


class CategorySettings(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class CategoryResponse(CategorySettings):
    model_config = ConfigDict(from_attributes=True)

    id: UUID


class ProductSettings(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    category_id: UUID
    price_cents: Annotated[int, Field(strict=True, ge=0, le=99999999)]
    is_available: StrictBool = True


class ProductResponse(ProductSettings):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    category: str
