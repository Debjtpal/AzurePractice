import base64
import hashlib
import hmac
import json
import time

from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel


app = FastAPI()
bearer = HTTPBearer()

USERNAME = "admin"
PASSWORD = "admin123"
JWT_SECRET = b"day-2-demo-secret"


class Login(BaseModel):
    username: str
    password: str


def encode_part(value):
    if isinstance(value, dict):
        value = json.dumps(value).encode()

    encoded_value = base64.urlsafe_b64encode(value).rstrip(b"=")
    return encoded_value.decode()


def create_signature(message):
    signature = hmac.new(JWT_SECRET, message.encode(), hashlib.sha256).digest()
    return encode_part(signature)


def decode_payload(payload):
    padding = "=" * (-len(payload) % 4)
    decoded_bytes = base64.urlsafe_b64decode(payload + padding)
    return json.loads(decoded_bytes)


def create_jwt(username):
    header = encode_part({"alg": "HS256", "typ": "JWT"})
    payload = encode_part({"sub": username, "exp": int(time.time()) + 3600})
    message = f"{header}.{payload}"
    signature = create_signature(message)
    return f"{message}.{signature}"


def read_jwt(token):
    try:
        header, payload, signature = token.split(".")
        message = f"{header}.{payload}"
        correct_signature = create_signature(message)

        if not hmac.compare_digest(signature, correct_signature):
            return None

        user_data = decode_payload(payload)
        if user_data["exp"] < time.time():
            return None
        return user_data
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None


@app.post("/token")
def create_token(login: Login):
    if login.username != USERNAME or login.password != PASSWORD:
        raise HTTPException(status_code=401, detail="Invalid username or password")

    return {"access_token": create_jwt(login.username), "token_type": "bearer"}


@app.get("/protected")
def protected(credentials: HTTPAuthorizationCredentials = Depends(bearer)):
    user = read_jwt(credentials.credentials)

    if user is None:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    return {"message": f"Hello, {user['sub']}"}
