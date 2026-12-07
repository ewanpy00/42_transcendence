from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.deps import CurrentUser, get_profile_service, get_user_repository
from app.schemas.user import MyProfile, ProfileUpdate, PublicProfile
from app.services.auth import UserAlreadyExistsError, UserRepository
from app.services.profile import ProfileService

router = APIRouter(prefix="/users", tags=["users"])

_401 = {401: {"description": "Not authenticated"}}


@router.get("/me", response_model=MyProfile, responses=_401)
async def read_my_profile(user: CurrentUser):
    """Own profile, with `profile_complete` / `missing_fields` for the setup wizard."""
    return MyProfile.from_user(user)


@router.patch(
    "/me",
    response_model=MyProfile,
    responses={
        **_401,
        409: {"description": "Username already taken"},
        422: {"description": "Invalid field; `error.details` says which and why"},
    },
)
async def update_my_profile(
    body: ProfileUpdate,
    user: CurrentUser,
    service: Annotated[ProfileService, Depends(get_profile_service)],
):
    """Change some profile fields. Fields not sent stay as they are."""
    try:
        updated = await service.update(user, body.model_dump(exclude_unset=True))
    except UserAlreadyExistsError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Username is already taken") from None
    return MyProfile.from_user(updated)


@router.get(
    "/{user_id}",
    response_model=PublicProfile,
    responses={**_401, 404: {"description": "No such user"}},
)
async def read_public_profile(
    user_id: int,
    _: CurrentUser,
    users: Annotated[UserRepository, Depends(get_user_repository)],
):
    """Another user's public profile (no email, age instead of birth date)."""
    user = await users.get_by_id(user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return PublicProfile.from_user(user)
