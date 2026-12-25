import threading
import uuid
from dataclasses import dataclass
from typing import Callable, Dict, Optional


class LockHeldByOthersError(Exception):
    pass


class InvalidFencingTokenError(Exception):
    pass


class LockNotHeldError(Exception):
    pass


@dataclass
class LeaseInfo:
    resource: str
    holder: str
    token: int
    expires_at: float


class DistributedLockManager:
    """Gerenciador de locks baseado em lease, com fencing tokens monotonicos.

    Projetado para coordenar acesso exclusivo a um recurso compartilhado entre
    multiplos processos/nos, simulando o papel que um servico como o
    Redlock/Chubby/Zookeeper desempenharia, mas em processo e sem dependencias
    externas. O fencing token estritamente crescente protege contra o
    cenario classico em que um holder antigo, apos uma pausa longa (GC,
    particao de rede), volta a escrever no recurso apos o lease ja ter
    expirado e sido concedido a outro holder: o consumidor do recurso deve
    rejeitar qualquer escrita com um token menor que o maior ja visto.
    """

    def __init__(self, clock: Callable[[], float] = None):
        self._clock = clock or __import__("time").time
        self._lock = threading.Lock()
        self._leases: Dict[str, LeaseInfo] = {}
        self._token_counter = 0
        self._max_token_seen: Dict[str, int] = {}

    def acquire(self, resource: str, holder: str, ttl_seconds: float) -> LeaseInfo:
        """Tenta adquirir o lock. Levanta LockHeldByOthersError se indisponivel."""
        with self._lock:
            now = self._clock()
            existing = self._leases.get(resource)
            if existing is not None and existing.expires_at > now and existing.holder != holder:
                raise LockHeldByOthersError(
                    f"recurso '{resource}' esta travado por '{existing.holder}' ate {existing.expires_at}"
                )
            self._token_counter += 1
            token = self._token_counter
            lease = LeaseInfo(resource=resource, holder=holder, token=token, expires_at=now + ttl_seconds)
            self._leases[resource] = lease
            self._max_token_seen[resource] = token
            return lease

    def renew(self, resource: str, holder: str, token: int, ttl_seconds: float) -> LeaseInfo:
        with self._lock:
            now = self._clock()
            existing = self._leases.get(resource)
            if existing is None or existing.expires_at <= now:
                raise LockNotHeldError(f"nenhum lease ativo para '{resource}'")
            if existing.holder != holder or existing.token != token:
                raise InvalidFencingTokenError("holder ou token nao correspondem ao lease ativo")
            existing.expires_at = now + ttl_seconds
            return existing

    def release(self, resource: str, holder: str, token: int) -> None:
        with self._lock:
            existing = self._leases.get(resource)
            if existing is None:
                return
            if existing.holder != holder or existing.token != token:
                raise InvalidFencingTokenError("holder ou token nao correspondem ao lease ativo")
            del self._leases[resource]

    def validate_token(self, resource: str, token: int) -> bool:
        """Usado pelo recurso protegido para rejeitar escritas atrasadas de um holder expirado."""
        with self._lock:
            return token >= self._max_token_seen.get(resource, 0)

    def current_lease(self, resource: str) -> Optional[LeaseInfo]:
        with self._lock:
            now = self._clock()
            existing = self._leases.get(resource)
            if existing is None or existing.expires_at <= now:
                return None
            return existing

    def generate_holder_id(self) -> str:
        return str(uuid.uuid4())
