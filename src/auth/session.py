import time
from dataclasses import dataclass, field


@dataclass
class Session:
    user_id: str
    created_at: float = field(default_factory=time.time)
    last_active: float = field(default_factory=time.time)
    idle_timeout: float = 1800.0    # 30 min
    absolute_timeout: float = 28800.0  # 8 h


# @mdr: LLR-002
def enforce_expiry(session: Session) -> bool:
    """
    Return True if the session is still valid, False if it has expired.
    Callers must invalidate the session when False is returned.
    """
    now = time.time()
    if now - session.last_active > session.idle_timeout:
        return False
    if now - session.created_at > session.absolute_timeout:
        return False
    session.last_active = now
    return True
