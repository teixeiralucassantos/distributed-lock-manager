from .lock import DistributedLockManager


class FencedWriteRejectedError(Exception):
    pass


class GuardedResource:
    """Exemplo de dominio real: um recurso (ex: arquivo de configuracao
    compartilhado) que so aceita escritas acompanhadas de um fencing token
    valido, demonstrando o motivo pelo qual o token existe."""

    def __init__(self, lock_manager: DistributedLockManager, resource_name: str):
        self._lock_manager = lock_manager
        self._resource_name = resource_name
        self._value = None

    def write(self, value, token: int) -> None:
        if not self._lock_manager.validate_token(self._resource_name, token):
            raise FencedWriteRejectedError(
                f"escrita rejeitada: token {token} e anterior ao maior token concedido"
            )
        self._value = value

    @property
    def value(self):
        return self._value
