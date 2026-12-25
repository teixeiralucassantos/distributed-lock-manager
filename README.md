# Distributed Lock Manager

Gerenciador de locks distribuidos baseado em lease (aluguel com tempo de
expiracao), com fencing tokens monotonicamente crescentes para proteger
recursos compartilhados contra escritas atrasadas de holders expirados.

## Funcionalidades

- `acquire(recurso, holder, ttl)`: adquire um lock exclusivo sobre um
  recurso por um tempo determinado. Falha se outro holder ja detem o lock.
- `renew(recurso, holder, token, ttl)`: estende a validade de um lease
  ativo, validando holder e fencing token.
- `release(recurso, holder, token)`: libera o lock explicitamente.
- `validate_token(recurso, token)`: permite que o proprio recurso protegido
  rejeite escritas cujo fencing token seja anterior ao maior ja concedido.
- `current_lease(recurso)`: consulta o lease ativo (ou `None` se expirado).
- Relogio injetavel para testes deterministicos de expiracao.

## Problema resolvido

Em sistemas distribuidos, um lock simples (sem expiracao) corre o risco de
travar um recurso para sempre caso o holder trave ou perca a conexao sem
liberar o lock. Um lock com TTL resolve isso, mas introduz um novo
problema classico: um holder que sofreu uma pausa longa (garbage collection,
particao de rede) pode acreditar que ainda detem o lock, ter seu lease
expirado e concedido a outro processo, e entao "acordar" e tentar escrever
no recurso mesmo assim. Sem protecao adicional, essa escrita atrasada
corromperia dados escritos pelo novo holder legitimo.

A solucao e o **fencing token**: cada aquisicao de lock recebe um numero
estritamente crescente. O recurso protegido guarda o maior token ja visto
e rejeita qualquer operacao que chegue com um token menor. Dessa forma,
mesmo que o holder antigo nao saiba que perdeu o lock, sua escrita atrasada
e recusada pelo proprio recurso.

## Arquitetura

- `src/lock_manager/lock.py` — `DistributedLockManager`: nucleo do
  gerenciamento de leases, protegido por um `threading.Lock` para uso
  seguro entre threads dentro do mesmo processo.
- `src/lock_manager/guarded_resource.py` — `GuardedResource`: exemplo de
  dominio real mostrando como um recurso protegido usa `validate_token`
  para recusar escritas atrasadas.

## Instalacao

```powershell
pip install -r requirements.txt
```

## Uso

```python
from lock_manager.lock import DistributedLockManager

mgr = DistributedLockManager()
lease = mgr.acquire("arquivo-config", holder="processo-1", ttl_seconds=30)

# ... faz o trabalho protegido pelo lock ...

mgr.renew("arquivo-config", "processo-1", lease.token, ttl_seconds=30)
mgr.release("arquivo-config", "processo-1", lease.token)
```

## Testes

```powershell
pytest -v
```

12 testes cobrindo aquisicao, conflito entre holders, expiracao, renovacao,
liberacao e o cenario completo de protecao por fencing token contra
escritas atrasadas.

## Limitacoes conhecidas

- Implementacao em processo unico (thread-safe, mas nao multi-processo ou
  multi-maquina); em producao real usaria um backend compartilhado como
  Redis (Redlock) ou um servico de coordenacao como ZooKeeper/etcd.
- Nao ha renovacao automatica em background (heartbeat) — cabe ao holder
  chamar `renew` periodicamente.

## Licenca

MIT
