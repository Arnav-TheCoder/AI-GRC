import os, json, base64, hmac, hashlib, secrets, time
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from .database import get_db
from .models import User
from .config import settings

bearer = HTTPBearer(auto_error=False)
SECRET = settings.secret_key

def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode()
def _unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + '=' * (-len(value) % 4))
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 310000)
    return f"pbkdf2_sha256$310000${_b64(salt)}${_b64(digest)}"
def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, rounds, salt, expected = stored.split('$')
        if scheme != 'pbkdf2_sha256': return False
        actual = hashlib.pbkdf2_hmac('sha256', password.encode(), _unb64(salt), int(rounds))
        return hmac.compare_digest(actual, _unb64(expected))
    except Exception: return False
def create_access_token(user_id: int) -> str:
    header = _b64(json.dumps({'alg':'HS256','typ':'JWT'},separators=(',',':')).encode())
    payload = _b64(json.dumps({'sub':str(user_id),'iat':int(time.time()),'exp':int(time.time())+43200},separators=(',',':')).encode())
    signing = f'{header}.{payload}'
    signature = _b64(hmac.new(SECRET.encode(), signing.encode(), hashlib.sha256).digest())
    return f'{signing}.{signature}'
def decode_token(token: str) -> int:
    parts = token.split('.')
    if len(parts) != 3: raise ValueError('Malformed token')
    signing = f'{parts[0]}.{parts[1]}'
    expected = _b64(hmac.new(SECRET.encode(), signing.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(expected, parts[2]): raise ValueError('Invalid signature')
    payload = json.loads(_unb64(parts[1]))
    if int(payload['exp']) < int(time.time()): raise ValueError('Expired token')
    return int(payload['sub'])
def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if not credentials: raise HTTPException(401, 'Please log in to continue.', headers={'WWW-Authenticate':'Bearer'})
    try: user_id = decode_token(credentials.credentials)
    except Exception: raise HTTPException(401, 'Your session is invalid or has expired. Please log in again.')
    user = db.get(User, user_id)
    if not user or not user.is_active: raise HTTPException(401, 'Account is unavailable. Please log in again.')
    return user
