import pytest

from lock_manager.lock import (
    DistributedLockManager,
    LockHeldByOthersError,
    InvalidFencingTokenError,
    LockNotHeldError,
)
from lock_manager.guarded_resource import GuardedResource, FencedWriteRejectedError


def make_clock(start=1000.0):
    state = {"now": start}

    def clock():
        return state["now"]

    def advance(seconds):
        state["now"] += seconds

    return clock, advance


def test_acquire_returns_lease_with_incrementing_token():
    clock, _ = make_clock()
    mgr = DistributedLockManager(clock=clock)
    lease1 = mgr.acquire("res-1", "holder-a", ttl_seconds=10)
    lease2 = mgr.acquire("res-2", "holder-b", ttl_seconds=10)
    assert lease2.token > lease1.token


def test_second_holder_cannot_acquire_active_lease():
    clock, _ = make_clock()
    mgr = DistributedLockManager(clock=clock)
    mgr.acquire("res-1", "holder-a", ttl_seconds=10)
    with pytest.raises(LockHeldByOthersError):
        mgr.acquire("res-1", "holder-b", ttl_seconds=10)


def test_same_holder_can_reacquire_its_own_lease():
    clock, _ = make_clock()
    mgr = DistributedLockManager(clock=clock)
    first = mgr.acquire("res-1", "holder-a", ttl_seconds=10)
    second = mgr.acquire("res-1", "holder-a", ttl_seconds=10)
    assert second.token > first.token


def test_lease_expires_and_can_be_reacquired_by_another_holder():
    clock, advance = make_clock()
    mgr = DistributedLockManager(clock=clock)
    mgr.acquire("res-1", "holder-a", ttl_seconds=5)
    advance(6)
    lease = mgr.acquire("res-1", "holder-b", ttl_seconds=5)
    assert lease.holder == "holder-b"


def test_renew_extends_expiration():
    clock, advance = make_clock()
    mgr = DistributedLockManager(clock=clock)
    lease = mgr.acquire("res-1", "holder-a", ttl_seconds=5)
    advance(3)
    renewed = mgr.renew("res-1", "holder-a", lease.token, ttl_seconds=5)
    assert renewed.expires_at == clock() + 5


def test_renew_with_wrong_token_raises():
    clock, _ = make_clock()
    mgr = DistributedLockManager(clock=clock)
    lease = mgr.acquire("res-1", "holder-a", ttl_seconds=5)
    with pytest.raises(InvalidFencingTokenError):
        mgr.renew("res-1", "holder-a", lease.token + 999, ttl_seconds=5)


def test_renew_after_expiration_raises_lock_not_held():
    clock, advance = make_clock()
    mgr = DistributedLockManager(clock=clock)
    lease = mgr.acquire("res-1", "holder-a", ttl_seconds=5)
    advance(10)
    with pytest.raises(LockNotHeldError):
        mgr.renew("res-1", "holder-a", lease.token, ttl_seconds=5)


def test_release_frees_lock_for_other_holders():
    clock, _ = make_clock()
    mgr = DistributedLockManager(clock=clock)
    lease = mgr.acquire("res-1", "holder-a", ttl_seconds=10)
    mgr.release("res-1", "holder-a", lease.token)
    other_lease = mgr.acquire("res-1", "holder-b", ttl_seconds=10)
    assert other_lease.holder == "holder-b"


def test_release_with_wrong_holder_raises():
    clock, _ = make_clock()
    mgr = DistributedLockManager(clock=clock)
    lease = mgr.acquire("res-1", "holder-a", ttl_seconds=10)
    with pytest.raises(InvalidFencingTokenError):
        mgr.release("res-1", "holder-b", lease.token)


def test_current_lease_returns_none_when_expired():
    clock, advance = make_clock()
    mgr = DistributedLockManager(clock=clock)
    mgr.acquire("res-1", "holder-a", ttl_seconds=5)
    advance(10)
    assert mgr.current_lease("res-1") is None


def test_fencing_token_rejects_stale_write_from_expired_holder():
    clock, advance = make_clock()
    mgr = DistributedLockManager(clock=clock)
    resource = GuardedResource(mgr, "config")

    lease_a = mgr.acquire("config", "holder-a", ttl_seconds=5)
    resource.write("valor-de-a", lease_a.token)
    assert resource.value == "valor-de-a"

    advance(10)
    lease_b = mgr.acquire("config", "holder-b", ttl_seconds=5)
    resource.write("valor-de-b", lease_b.token)
    assert resource.value == "valor-de-b"

    with pytest.raises(FencedWriteRejectedError):
        resource.write("escrita-atrasada-de-a", lease_a.token)
    assert resource.value == "valor-de-b"


def test_generate_holder_id_returns_unique_strings():
    mgr = DistributedLockManager()
    ids = {mgr.generate_holder_id() for _ in range(50)}
    assert len(ids) == 50
