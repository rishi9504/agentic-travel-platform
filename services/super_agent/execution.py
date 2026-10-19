"""Process-local bounded calls; noncooperative work retains its physical slot."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from dataclasses import dataclass
from threading import BoundedSemaphore, Event
from .contracts import RequestContext
from services.studio_api.errors import DomainError
from services.studio_api.evaluation_runtime import RateLimitCoordinator

@dataclass(frozen=True)
class Limits:
    request_seconds: float = 60
    call_seconds: float = 10
    candidates: int = 5
    steps: int = 4
    physical_calls: int = 8
    def __post_init__(self):
        for name,maximum in [('request_seconds',60),('call_seconds',10),('candidates',5),('steps',4),('physical_calls',8)]:
            if not 0<getattr(self,name)<=maximum:raise ValueError('Limits may only lower server defaults')

class CallPool:
    def __init__(self,maximum=16):
        if not 1<=maximum<=16:raise ValueError("Physical pool limit exceeds server maximum")
        self.slots=BoundedSemaphore(maximum)
        self.pool=ThreadPoolExecutor(max_workers=maximum,thread_name_prefix='runtime-adapter')
    def invoke(self,function,timeout,cancel):
        if not self.slots.acquire(blocking=False):raise DomainError('RUNTIME_CAPACITY')
        def work():
            try:return function()
            finally:self.slots.release()
        try:future=self.pool.submit(work)
        except Exception:
            self.slots.release();raise
        try:return future.result(timeout=max(.001,timeout))
        except TimeoutError:
            cancel.set();raise DomainError('RUNTIME_CALL_TIMEOUT') from None

POOL=CallPool()
REQUEST_SLOTS=BoundedSemaphore(8)

class Calls:
    def __init__(self,limits,clock,pool=None,admission:RateLimitCoordinator|None=None):
        self.limits,self.clock,self.pool,self.admission=limits,clock,pool or POOL,admission
    def invoke(self,context,function):
        remaining=context.deadline-self.clock()
        if remaining<=0:raise DomainError('RUNTIME_DEADLINE')
        if context.calls>=self.limits.physical_calls:raise DomainError('RUNTIME_CALL_BUDGET')
        context.calls+=1
        context.usage_tokens+=2  # Deterministic fake reservation; real usage needs a trusted adapter.
        cancel=Event()
        cap=min(context.deadline,self.clock()+self.limits.call_seconds)
        def admitted():
            if self.clock()>=cap:raise DomainError('RUNTIME_CALL_TIMEOUT')
            reservation=self.admission.reserve((('provider','fake','runtime'),('worker','runtime')),2,priority='production') if self.admission else None
            if reservation and not reservation.admitted:raise DomainError('RUNTIME_CAPACITY')
            try:return function(cancel,cap)
            finally:
                if reservation:self.admission.release(reservation.reservation_id,actual_tokens=2)
        value=self.pool.invoke(admitted,min(self.limits.call_seconds,remaining),cancel)
        if self.clock()>=context.deadline:raise DomainError('RUNTIME_DEADLINE')
        if self.clock()>=cap:raise DomainError("RUNTIME_CALL_TIMEOUT")
        return value
