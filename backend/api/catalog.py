"""GET /catalog/categories: routed categories with their office and core rules (Step 3.9).

The staff desk builds its category menu and CAG panel from this, so the frontend never keeps
its own copy of department_routing.json or cag_core_policies.json.
"""

from __future__ import annotations

from fastapi import APIRouter, Request

from backend.schemas.catalog_api import CategoryInfo, CategoryList
from backend.services.municipal_catalog import MunicipalCatalog

router = APIRouter(prefix="/catalog", tags=["catalog"])


@router.get("/categories", response_model=CategoryList)
def list_categories(request: Request) -> CategoryList:
    catalog: MunicipalCatalog = request.app.state.catalog
    return CategoryList(
        items=[
            CategoryInfo(
                category=key,
                department=route.department,
                default_urgency=route.default_urgency,
                notes=list(catalog.policies.categories[key].notes),
                mandatory_fields=list(catalog.policies.categories[key].mandatory_fields),
            )
            for key, route in sorted(catalog.routes.items())
        ]
    )
