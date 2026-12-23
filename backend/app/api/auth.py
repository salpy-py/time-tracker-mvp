from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.db import get_db
from app.core.security import (
    CurrentUser,
    create_access_token,
    get_current_user,
    get_current_user_id,
    hash_password,
    verify_password,
)
from app.schemas.auth import (
    AdminUserCreate,
    AdminUserUpdate,
    LoginRequest,
    ProjectCreate,
    ProjectOut,
    ProjectUpdate,
    RegisterRequest,
    TokenResponse,
    UserOut,
    UserPayrollUpdate,
)

router = APIRouter(prefix="/api/v1", tags=["auth-and-projects"])


def _get_live_role(db: psycopg.Connection, user_id: UUID) -> str:
    with db.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT role FROM users WHERE id = %s", (str(user_id),))
        row = cur.fetchone()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found",
        )
    return str(row["role"])


def _require_admin(
    db: psycopg.Connection,
    current_user: CurrentUser,
    detail: str = "Only the CEO/admin can perform this action",
) -> None:
    if _get_live_role(db, current_user.id) != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


def _require_manager_or_admin(db: psycopg.Connection, current_user: CurrentUser) -> str:
    role = _get_live_role(db, current_user.id)
    if role not in ("manager", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Manager or admin role required",
        )
    return role


@router.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: psycopg.Connection = Depends(get_db)) -> TokenResponse:
    pw_hash = hash_password(payload.password)
    with db.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT id FROM users WHERE email = %s", (payload.email.strip().lower(),))
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="Email already registered")

        cur.execute(
            """
            INSERT INTO users (email, password_hash, full_name, timezone)
            VALUES (%s, %s, %s, %s)
            RETURNING id, email, full_name, role, timezone, hourly_rate
            """,
            (payload.email.strip().lower(), pw_hash, payload.full_name.strip(), payload.timezone),
        )
        user_row = cur.fetchone()
    db.commit()

    user = UserOut(**user_row)
    token = create_access_token(user.id, user.email, user.role)
    return TokenResponse(access_token=token, user=user)


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: psycopg.Connection = Depends(get_db)) -> TokenResponse:
    with db.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id, email, password_hash, full_name, role, timezone, hourly_rate
            FROM users
            WHERE email = %s
            """,
            (payload.email.strip().lower(),),
        )
        row = cur.fetchone()

    if not row or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    user = UserOut(
        id=row["id"],
        email=row["email"],
        full_name=row["full_name"],
        role=row["role"],
        timezone=row["timezone"],
        hourly_rate=row["hourly_rate"],
    )
    token = create_access_token(user.id, user.email, user.role)
    return TokenResponse(access_token=token, user=user)


@router.get("/auth/me", response_model=UserOut)
def get_me(
    user_id: UUID = Depends(get_current_user_id),
    db: psycopg.Connection = Depends(get_db),
) -> UserOut:
    with db.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT id, email, full_name, role, timezone, hourly_rate FROM users WHERE id = %s",
            (str(user_id),),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="User not found")
    return UserOut(**row)


@router.get("/users", response_model=list[UserOut])
def list_users(
    current_user: CurrentUser = Depends(get_current_user),
    db: psycopg.Connection = Depends(get_db),
) -> list[UserOut]:
    caller_role = _get_live_role(db, current_user.id)
    with db.cursor(row_factory=dict_row) as cur:
        if caller_role in ("manager", "admin"):
            cur.execute(
                """
                SELECT id, email, full_name, role, timezone, hourly_rate
                FROM users
                ORDER BY full_name ASC
                """
            )
        else:
            cur.execute(
                """
                SELECT id, email, full_name, role, timezone, hourly_rate
                FROM users
                WHERE id = %s
                """,
                (str(current_user.id),),
            )
        rows = cur.fetchall()
    return [UserOut(**row) for row in rows]


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: AdminUserCreate,
    current_user: CurrentUser = Depends(get_current_user),
    db: psycopg.Connection = Depends(get_db),
) -> UserOut:
    caller_role = _require_manager_or_admin(db, current_user)
    if payload.role == "admin" and caller_role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the CEO/admin can create another admin account",
        )
    if payload.hourly_rate is not None and caller_role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the CEO/admin can assign or change payroll rates",
        )

    pw_hash = hash_password(payload.password)
    clean_email = payload.email.strip().lower()
    with db.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT id FROM users WHERE email = %s", (clean_email,))
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="Email already registered")

        cur.execute(
            """
            INSERT INTO users (email, password_hash, full_name, role, timezone, hourly_rate)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id, email, full_name, role, timezone, hourly_rate
            """,
            (
                clean_email,
                pw_hash,
                payload.full_name.strip(),
                payload.role,
                payload.timezone,
                payload.hourly_rate,
            ),
        )
        row = cur.fetchone()
    db.commit()
    return UserOut(**row)


@router.patch("/users/{target_user_id}", response_model=UserOut)
def update_user(
    target_user_id: UUID,
    payload: AdminUserUpdate,
    current_user: CurrentUser = Depends(get_current_user),
    db: psycopg.Connection = Depends(get_db),
) -> UserOut:
    _require_admin(db, current_user, "Only the CEO/admin can modify team member profiles")

    with db.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT id, email, role FROM users WHERE id = %s",
            (str(target_user_id),),
        )
        existing = cur.fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="User not found")

        updates: list[str] = []
        params: list[object] = []

        if "full_name" in payload.model_fields_set and payload.full_name is not None:
            clean_name = payload.full_name.strip()
            if not clean_name:
                raise HTTPException(status_code=400, detail="Full name cannot be empty")
            updates.append("full_name = %s")
            params.append(clean_name)

        if "email" in payload.model_fields_set and payload.email is not None:
            clean_email = payload.email.strip().lower()
            if "@" not in clean_email:
                raise HTTPException(status_code=400, detail="Invalid email address")
            if clean_email != existing["email"]:
                cur.execute(
                    "SELECT id FROM users WHERE email = %s AND id <> %s",
                    (clean_email, str(target_user_id)),
                )
                if cur.fetchone():
                    raise HTTPException(status_code=409, detail="Email already in use")
                updates.append("email = %s")
                params.append(clean_email)

        if "role" in payload.model_fields_set and payload.role is not None:
            if existing["role"] == "admin" and payload.role != "admin":
                cur.execute("SELECT COUNT(*) AS cnt FROM users WHERE role = 'admin'")
                if cur.fetchone()["cnt"] <= 1:
                    raise HTTPException(
                        status_code=400,
                        detail="Cannot demote the last remaining admin account",
                    )
            updates.append("role = %s")
            params.append(payload.role)

        if "timezone" in payload.model_fields_set and payload.timezone is not None:
            updates.append("timezone = %s")
            params.append(payload.timezone.strip() or "UTC")

        if "hourly_rate" in payload.model_fields_set:
            updates.append("hourly_rate = %s")
            params.append(payload.hourly_rate)

        if "password" in payload.model_fields_set and payload.password is not None:
            updates.append("password_hash = %s")
            params.append(hash_password(payload.password))

        if not updates:
            raise HTTPException(status_code=400, detail="No fields provided to update")

        params.append(str(target_user_id))
        cur.execute(
            f"""
            UPDATE users
            SET {", ".join(updates)}
            WHERE id = %s
            RETURNING id, email, full_name, role, timezone, hourly_rate
            """,
            params,
        )
        row = cur.fetchone()

    db.commit()
    return UserOut(**row)


@router.delete("/users/{target_user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    target_user_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: psycopg.Connection = Depends(get_db),
) -> None:
    _require_admin(db, current_user, "Only the CEO/admin can delete team member profiles")

    if target_user_id == current_user.id:
        raise HTTPException(
            status_code=400,
            detail="You cannot delete your own currently signed-in account",
        )

    with db.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT role FROM users WHERE id = %s", (str(target_user_id),))
        target = cur.fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="User not found")

        if target["role"] == "admin":
            cur.execute("SELECT COUNT(*) AS cnt FROM users WHERE role = 'admin'")
            if cur.fetchone()["cnt"] <= 1:
                raise HTTPException(
                    status_code=400,
                    detail="Cannot delete the last remaining admin account",
                )

        cur.execute("DELETE FROM users WHERE id = %s", (str(target_user_id),))

    db.commit()


@router.patch("/users/{target_user_id}/payroll", response_model=UserOut)
def update_user_payroll(
    target_user_id: UUID,
    payload: UserPayrollUpdate,
    current_user: CurrentUser = Depends(get_current_user),
    db: psycopg.Connection = Depends(get_db),
) -> UserOut:
    _require_admin(db, current_user, "Only the CEO/admin can assign or change payroll rates")
    with db.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE users
            SET hourly_rate = %s
            WHERE id = %s
            RETURNING id, email, full_name, role, timezone, hourly_rate
            """,
            (payload.hourly_rate, str(target_user_id)),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="User not found")
    db.commit()
    return UserOut(**row)


@router.get("/projects", response_model=list[ProjectOut])
def list_projects(
    include_inactive: bool = Query(default=False),
    _user_id: UUID = Depends(get_current_user_id),
    db: psycopg.Connection = Depends(get_db),
) -> list[ProjectOut]:
    query = """
        SELECT id, name, client_name, hourly_rate, is_active
        FROM projects
    """
    if not include_inactive:
        query += " WHERE is_active = TRUE"
    query += " ORDER BY name ASC"

    with db.cursor(row_factory=dict_row) as cur:
        cur.execute(query)
        return [ProjectOut(**row) for row in cur.fetchall()]


@router.post("/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    current_user: CurrentUser = Depends(get_current_user),
    db: psycopg.Connection = Depends(get_db),
) -> ProjectOut:
    _require_admin(db, current_user, "Only the CEO/admin can assign or change payroll rates")
    with db.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO projects (name, client_name, hourly_rate)
            VALUES (%s, %s, %s)
            RETURNING id, name, client_name, hourly_rate, is_active
            """,
            (payload.name, payload.client_name, payload.hourly_rate),
        )
        row = cur.fetchone()
    db.commit()
    return ProjectOut(**row)


@router.patch("/projects/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: UUID,
    payload: ProjectUpdate,
    current_user: CurrentUser = Depends(get_current_user),
    db: psycopg.Connection = Depends(get_db),
) -> ProjectOut:
    caller_role = _require_manager_or_admin(db, current_user)

    if "hourly_rate" in payload.model_fields_set:
        if caller_role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the CEO/admin can assign or change payroll rates",
            )
        if payload.hourly_rate is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Project hourly_rate cannot be null",
            )

    updates: list[str] = []
    params: list[object] = []

    if payload.name is not None:
        updates.append("name = %s")
        params.append(payload.name)
    if payload.client_name is not None:
        updates.append("client_name = %s")
        params.append(payload.client_name)
    if payload.hourly_rate is not None:
        updates.append("hourly_rate = %s")
        params.append(payload.hourly_rate)
    if payload.is_active is not None:
        updates.append("is_active = %s")
        params.append(payload.is_active)

    if not updates:
        raise HTTPException(status_code=400, detail="No fields provided to update")

    params.append(str(project_id))
    with db.cursor(row_factory=dict_row) as cur:
        cur.execute(
            f"""
            UPDATE projects
            SET {", ".join(updates)}
            WHERE id = %s
            RETURNING id, name, client_name, hourly_rate, is_active
            """,
            params,
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Project not found")
    db.commit()
    return ProjectOut(**row)