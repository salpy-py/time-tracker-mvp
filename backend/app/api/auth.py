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
    LoginRequest,
    ProjectCreate,
    ProjectOut,
    ProjectUpdate,
    RegisterRequest,
    TokenResponse,
    UserOut,
)

router = APIRouter(prefix="/api/v1", tags=["auth-and-projects"])


def _require_manager_or_admin(current_user: CurrentUser) -> None:
    if current_user.role not in ("manager", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Manager or admin role required",
        )


@router.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: psycopg.Connection = Depends(get_db)) -> TokenResponse:
    pw_hash = hash_password(payload.password)
    with db.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT id FROM users WHERE email = %s", (payload.email.lower(),))
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="Email already registered")

        cur.execute(
            """
            INSERT INTO users (email, password_hash, full_name, timezone)
            VALUES (%s, %s, %s, %s)
            RETURNING id, email, full_name, role, timezone
            """,
            (payload.email.lower(), pw_hash, payload.full_name, payload.timezone),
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
            SELECT id, email, password_hash, full_name, role, timezone
            FROM users
            WHERE email = %s
            """,
            (payload.email.lower(),),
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
            "SELECT id, email, full_name, role, timezone FROM users WHERE id = %s",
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
    with db.cursor(row_factory=dict_row) as cur:
        if current_user.role in ("manager", "admin"):
            cur.execute(
                "SELECT id, email, full_name, role, timezone FROM users ORDER BY full_name ASC"
            )
        else:
            cur.execute(
                "SELECT id, email, full_name, role, timezone FROM users WHERE id = %s",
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
    _require_manager_or_admin(current_user)
    if payload.role == "admin" and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only an admin can create another admin account",
        )

    pw_hash = hash_password(payload.password)
    with db.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT id FROM users WHERE email = %s", (payload.email.lower(),))
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="Email already registered")

        cur.execute(
            """
            INSERT INTO users (email, password_hash, full_name, role, timezone)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id, email, full_name, role, timezone
            """,
            (
                payload.email.lower(),
                pw_hash,
                payload.full_name,
                payload.role,
                payload.timezone,
            ),
        )
        row = cur.fetchone()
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
    _require_manager_or_admin(current_user)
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
    _require_manager_or_admin(current_user)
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