use std::cell::{Cell, UnsafeCell};
use std::collections::VecDeque;
use std::marker::PhantomData;
use std::mem::MaybeUninit;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct WeakMemoryHazard {
    pub id: &'static str,
    pub antipattern: &'static str,
    pub arm64_failure_mode: &'static str,
    pub safe_remediation: &'static str,
}

pub const DOCUMENTED_UNSOUND_PATTERNS: &[WeakMemoryHazard] = &[
    WeakMemoryHazard {
        id: "relaxed-publication",
        antipattern: "Publishing head/tail with Ordering::Relaxed instead of Release/Acquire",
        arm64_failure_mode: "ARM64 store-store and load-load reordering lets consumer observe updated head before slot payload reaches coherence",
        safe_remediation: "Store head/tail with Ordering::Release after slot access and load peer index with Ordering::Acquire before slot access",
    },
    WeakMemoryHazard {
        id: "shared-ref-mutation-without-unsafecell",
        antipattern: "Casting &self.buf pointer to *mut without UnsafeCell",
        arm64_failure_mode: "LLVM noalias assumption allows hoisting/eliminating loads across shared references (immediate UB)",
        safe_remediation: "Store elements inside UnsafeCell<MaybeUninit<T>> behind disjoint producer/consumer ownership",
    },
    WeakMemoryHazard {
        id: "slot-read-take-double-free",
        antipattern: "Using ptr::read().take() on Option<T> slot without writing None back",
        arm64_failure_mode: "Leaves moved-out T bitwise intact in slot, causing double-free on subsequent overwrite or ring Drop",
        safe_remediation: "Read initialized slots with MaybeUninit::assume_init_read() and advance tail exclusively so Drop only visits [tail, head)",
    },
    WeakMemoryHazard {
        id: "unsound-sync-spsc",
        antipattern: "Exposing &self push/pop on a single Sync ring without exclusive role handles",
        arm64_failure_mode: "Two producer threads race on head/slot writes, corrupting slots and violating SPSC exclusivity",
        safe_remediation: "Split into distinct !Sync Producer and Consumer handles requiring &mut self for push and pop",
    },
];

#[repr(align(128))]
struct CachePaddedAtomic {
    value: AtomicUsize,
}

impl CachePaddedAtomic {
    const fn new(val: usize) -> Self {
        Self {
            value: AtomicUsize::new(val),
        }
    }
}

struct RingInner<T, const CAP: usize> {
    head: CachePaddedAtomic,
    tail: CachePaddedAtomic,
    slots: Box<[UnsafeCell<MaybeUninit<T>>]>,
}

unsafe impl<T: Send, const CAP: usize> Send for RingInner<T, CAP> {}
unsafe impl<T: Send, const CAP: usize> Sync for RingInner<T, CAP> {}

impl<T, const CAP: usize> Drop for RingInner<T, CAP> {
    fn drop(&mut self) {
        let mut tail = *self.tail.value.get_mut();
        let head = *self.head.value.get_mut();
        let mask = CAP - 1;
        while tail != head {
            unsafe {
                (*self.slots[tail & mask].get()).assume_init_drop();
            }
            tail = tail.wrapping_add(1);
        }
    }
}

pub struct Producer<T, const CAP: usize> {
    inner: Arc<RingInner<T, CAP>>,
    cached_tail: usize,
    _not_sync: PhantomData<Cell<()>>,
}

pub struct Consumer<T, const CAP: usize> {
    inner: Arc<RingInner<T, CAP>>,
    cached_head: usize,
    _not_sync: PhantomData<Cell<()>>,
}

pub fn bounded_spsc<T, const CAP: usize>() -> (Producer<T, CAP>, Consumer<T, CAP>) {
    assert!(
        CAP >= 2 && CAP.is_power_of_two(),
        "SPSC capacity must be a power of two >= 2"
    );
    let mut vec = Vec::with_capacity(CAP);
    for _ in 0..CAP {
        vec.push(UnsafeCell::new(MaybeUninit::uninit()));
    }
    let inner = Arc::new(RingInner {
        head: CachePaddedAtomic::new(0),
        tail: CachePaddedAtomic::new(0),
        slots: vec.into_boxed_slice(),
    });
    (
        Producer {
            inner: Arc::clone(&inner),
            cached_tail: 0,
            _not_sync: PhantomData,
        },
        Consumer {
            inner,
            cached_head: 0,
            _not_sync: PhantomData,
        },
    )
}

impl<T, const CAP: usize> Producer<T, CAP> {
    #[inline]
    pub fn capacity(&self) -> usize {
        CAP
    }

    #[inline]
    pub fn try_push(&mut self, value: T) -> Result<(), T> {
        let head = self.inner.head.value.load(Ordering::Relaxed);
        if head.wrapping_sub(self.cached_tail) == CAP {
            self.cached_tail = self.inner.tail.value.load(Ordering::Acquire);
            if head.wrapping_sub(self.cached_tail) == CAP {
                return Err(value);
            }
        }
        let idx = head & (CAP - 1);
        unsafe {
            (*self.inner.slots[idx].get()).write(value);
        }
        self.inner
            .head
            .value
            .store(head.wrapping_add(1), Ordering::Release);
        Ok(())
    }
}

impl<T, const CAP: usize> Consumer<T, CAP> {
    #[inline]
    pub fn capacity(&self) -> usize {
        CAP
    }

    #[inline]
    pub fn try_pop(&mut self) -> Option<T> {
        let tail = self.inner.tail.value.load(Ordering::Relaxed);
        if self.cached_head == tail {
            self.cached_head = self.inner.head.value.load(Ordering::Acquire);
            if self.cached_head == tail {
                return None;
            }
        }
        let idx = tail & (CAP - 1);
        let value = unsafe { (*self.inner.slots[idx].get()).assume_init_read() };
        self.inner
            .tail
            .value
            .store(tail.wrapping_add(1), Ordering::Release);
        Some(value)
    }
}

pub struct MutexRing<T> {
    inner: Arc<Mutex<VecDeque<T>>>,
    capacity: usize,
}

impl<T> Clone for MutexRing<T> {
    fn clone(&self) -> Self {
        Self {
            inner: Arc::clone(&self.inner),
            capacity: self.capacity,
        }
    }
}

impl<T> MutexRing<T> {
    pub fn new(capacity: usize) -> Self {
        assert!(capacity >= 1, "capacity must be >= 1");
        Self {
            inner: Arc::new(Mutex::new(VecDeque::with_capacity(capacity))),
            capacity,
        }
    }

    pub fn try_push(&self, value: T) -> Result<(), T> {
        let mut guard = self.inner.lock().expect("mutex poisoned");
        if guard.len() >= self.capacity {
            return Err(value);
        }
        guard.push_back(value);
        Ok(())
    }

    pub fn try_pop(&self) -> Option<T> {
        let mut guard = self.inner.lock().expect("mutex poisoned");
        guard.pop_front()
    }
}
