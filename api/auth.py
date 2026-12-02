import os
import jwt
from fastapi import HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

import src.config  # carga las variables de .env antes de leerlas

security = HTTPBearer(auto_error=False)


raw_pem = os.getenv("CLERK_PEM_PUBLIC_KEY", "")
CLERK_PEM_PUBLIC_KEY = raw_pem.replace("\\n", "\n")

# Bypass local de autenticacion: AUTH_BYPASS=true en .env salta la verificacion
# del token de Clerk y usa DEV_USER_ID (por defecto el usuario con datos en BD).
AUTH_BYPASS = os.getenv("AUTH_BYPASS", "").strip().lower() in ("1", "true", "yes", "on")
DEV_USER_ID = os.getenv("DEV_USER_ID", "user_3ICBNBEKa09hPy1SltRXqEWRhzJ")


def get_current_user_id(credentials: HTTPAuthorizationCredentials | None = Security(security)) -> str:
    if AUTH_BYPASS:
        return DEV_USER_ID
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    token = credentials.credentials
    try:
        payload = jwt.decode(
            token,
            CLERK_PEM_PUBLIC_KEY,
            algorithms=["RS256"],
            options={"verify_aud": False}
        )
        user_id: str = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="Token no contiene ID de usuario")
        return user_id
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token de Clerk inválido: {str(e)}"
        )