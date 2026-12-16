"""Admin user-management schemas (docs/API_SPEC.md § 5)."""

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.models.enums import UserRole


class AdminUserCreate(BaseModel):
    """`POST /admin/users` body."""

    email: EmailStr
    full_name: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.USER

    @field_validator("email", mode="after")
    @classmethod
    def _lower_email(cls, value: str) -> str:
        return value.strip().lower()


class AdminUserUpdate(BaseModel):
    """`PATCH /admin/users/{id}` body (at least one field required)."""

    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    role: UserRole | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def _at_least_one_field(self) -> "AdminUserUpdate":
        if self.full_name is None and self.role is None and self.is_active is None:
            raise ValueError("kirim minimal satu field")
        return self


class AdminPasswordReset(BaseModel):
    """`POST /admin/users/{id}/reset-password` body."""

    new_password: str = Field(min_length=8, max_length=128)
