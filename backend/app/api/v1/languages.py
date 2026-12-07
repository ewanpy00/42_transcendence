from fastapi import APIRouter

from app.core.languages import LANGUAGES
from app.schemas.user import Language

router = APIRouter(tags=["users"])


@router.get("/languages", response_model=list[Language])
async def list_languages():
    """Language codes accepted in the profile `language` field."""
    return [Language(code=code, name=name) for code, name in sorted(LANGUAGES.items(), key=lambda item: item[1])]
