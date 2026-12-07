from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, EmailStr, Field

Email = Annotated[EmailStr, AfterValidator(str.lower)]


class RegisterRequest(BaseModel):
    email: Email
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_]+$")
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Access token lifetime in seconds")


class OAuthProviderInfo(BaseModel):
    name: str = Field(description="Use in the login URL: google, github or 42")
    label: str
    login_url: str = Field(description="Send the browser here (full page navigation, not fetch)")


class OAuthExchangeRequest(BaseModel):
    ticket: str = Field(min_length=1, max_length=128, description="The `ticket` query parameter of the frontend callback")
