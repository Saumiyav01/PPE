//! On-board check of normal completion, panic unwind, mutex release and restart.
#![no_std]
#![no_main]

extern crate alloc;

use core::fmt::{self, Write};
use core::ptr::{read_volatile, write_volatile};
use core::sync::atomic::{AtomicU32, Ordering::SeqCst};
use hopter::{sync::Mutex, task::{self, main}, time::sleep_ms};

const INJECT: bool = cfg!(feature = "f446-panic");
#[cfg(not(feature = "B2c"))]
const RESTART: bool = cfg!(any(feature = "B1r", feature = "B1c"));
static STARTS: AtomicU32 = AtomicU32::new(0);
static INJECTIONS: AtomicU32 = AtomicU32::new(0);
static DROPS: AtomicU32 = AtomicU32::new(0);
static COMPLETIONS: AtomicU32 = AtomicU32::new(0);
#[cfg(not(feature = "B2c"))]
static SHARED: Mutex<u32> = Mutex::new(0);

struct DropWitness;

impl Drop for DropWitness {
    fn drop(&mut self) {
        DROPS.fetch_add(1, SeqCst);
    }
}

#[cfg(not(feature = "B2c"))]
fn worker() {
    let attempt = STARTS.fetch_add(1, SeqCst);
    {
        let mut state = SHARED.lock();
        let _witness = DropWitness;
        *state += 1;
        if INJECT && attempt == 0 {
            INJECTIONS.fetch_add(1, SeqCst);
            panic!("PPE F446 controlled worker panic while holding a mutex");
        }
    }
    COMPLETIONS.fetch_add(1, SeqCst);
}

#[cfg(feature = "B2c")]
mod b2c {
    use super::*;

    // The mutex serializes writers and recovery. Explicit commit clears dirty.
    // Drop releases the mutex during unwind and deliberately leaves dirty set.
    struct Transaction {
        committed: u32,
        staged: u32,
        dirty: bool,
    }

    static STATE: Mutex<Transaction> = Mutex::new(Transaction {
        committed: 0,
        staged: 0,
        dirty: false,
    });
    #[no_mangle]
    static PPE_B2C_REQUEST: AtomicU32 = AtomicU32::new(0);
    #[no_mangle]
    pub(super) static PPE_B2C_REDIRECT: AtomicU32 = AtomicU32::new(0);
    // Snapshot words: dirty, staged, committed, dirty detections.
    #[no_mangle]
    static PPE_B2C_TRACE: [AtomicU32; 4] = [const { AtomicU32::new(0) }; 4];

    fn record(state: &Transaction) {
        for (word, value) in PPE_B2C_TRACE.iter().zip([
            u32::from(state.dirty), state.staged, state.committed,
        ]) {
            word.store(value, SeqCst);
        }
    }

    #[no_mangle]
    #[inline(never)]
    extern "Rust" fn ppe_before_dirty() {
        if PPE_B2C_REQUEST.swap(0, SeqCst) == 1 {
            INJECTIONS.fetch_add(1, SeqCst);
            panic!("PPE before dirty");
        }
    }

    #[no_mangle]
    #[inline(never)]
    extern "Rust" fn ppe_before_commit() {
        if PPE_B2C_REQUEST.swap(0, SeqCst) == 2 || INJECT && STARTS.load(SeqCst) == 1 {
            INJECTIONS.fetch_add(1, SeqCst);
            panic!("PPE before commit");
        }
    }

    pub(super) fn worker() {
        STARTS.fetch_add(1, SeqCst);
        {
            let mut state = STATE.lock();
            let _witness = DropWitness;
            if state.dirty {
                // Reject the interrupted candidate. Only the committed value
                // is valid input to the next transaction.
                PPE_B2C_TRACE[3].fetch_add(1, SeqCst);
                state.staged = state.committed;
                state.dirty = false;
            }
            ppe_before_dirty();
            state.dirty = true;
            state.staged = state.committed + 1;
            record(&state);
            ppe_before_commit();
            state.committed = state.staged;
            state.dirty = false;
            record(&state);
        }
        COMPLETIONS.fetch_add(1, SeqCst);
    }

    pub(super) fn outcome() -> (u32, u32, bool) {
        let state = STATE.lock();
        (state.committed, PPE_B2C_TRACE[3].load(SeqCst), state.dirty)
    }
}

#[cfg(feature = "B2c")]
use b2c::worker;

// RM0390. Reset clock is HSI at 16 MHz. USART2 TX is PA2 AF7 and is
// routed to the ST-LINK VCP on the stock Nucleo board.
const USART2: usize = 0x4000_4400;

fn update(address: usize, mask: u32, value: u32) {
    unsafe {
        let reg = address as *mut u32;
        write_volatile(reg, (read_volatile(reg) & !mask) | value);
    }
}

fn uart_init() {
    update(0x4002_3830, 1, 1); // RCC AHB1ENR GPIOAEN
    update(0x4002_3840, 1 << 17, 1 << 17); // RCC APB1ENR USART2EN
    update(0x4002_0000, 3 << 4, 2 << 4); // PA2 alternate function
    update(0x4002_0020, 15 << 8, 7 << 8); // PA2 AF7
    unsafe {
        write_volatile((USART2 + 8) as *mut u32, 139); // 16 MHz / 115200
        write_volatile((USART2 + 12) as *mut u32, (1 << 13) | (1 << 3)); // UE, TE
    }
}

struct Uart;

impl Write for Uart {
    fn write_str(&mut self, text: &str) -> fmt::Result {
        for byte in text.bytes() {
            unsafe {
                while read_volatile(USART2 as *const u32) & (1 << 7) == 0 {}
                write_volatile((USART2 + 4) as *mut u32, u32::from(byte));
            }
        }
        Ok(())
    }
}

#[main]
fn main(mut cp: cortex_m::Peripherals) {
    // Hopter's default reload assumes a 168 MHz clock.
    cp.SYST.set_reload(16_000 - 1);
    cp.SYST.clear_current();
    uart_init();
    #[cfg(feature = "B0")]
    let mode = "B0";
    #[cfg(feature = "B1r")]
    let mode = "B1r";
    #[cfg(feature = "B1c")]
    let mode = "B1c";
    #[cfg(feature = "B2c")]
    let mode = "B2c";
    let _ = write!(Uart, "PPE F446 BOOT {mode} inject={INJECT}\r\n");
    let builder = task::build().set_entry(worker).set_priority(4);
    #[cfg(feature = "B0")]
    builder.spawn().unwrap();
    #[cfg(feature = "B1r")]
    builder.spawn_restartable_no_concur().unwrap();
    #[cfg(any(feature = "B1c", feature = "B2c"))]
    builder.spawn_restartable().unwrap();

    // Give the worker and any restart time to finish. Acquiring the same
    // mutex afterwards is the independent liveness observation.
    let _ = sleep_ms(100);
    #[cfg(not(feature = "B2c"))]
    let shared = *SHARED.lock();
    #[cfg(feature = "B2c")]
    let (shared, detections, dirty) = b2c::outcome();
    let starts = STARTS.load(SeqCst);
    let injections = INJECTIONS.load(SeqCst);
    let drops = DROPS.load(SeqCst);
    let completions = COMPLETIONS.load(SeqCst);
    #[cfg(not(feature = "B2c"))]
    let pass = {
        let expected_starts = 1 + u32::from(INJECT && RESTART);
        starts == expected_starts
            && injections == u32::from(INJECT)
            && drops == expected_starts
            && shared == expected_starts
            && completions == u32::from(!INJECT || RESTART)
    };
    #[cfg(feature = "B2c")]
    let pass = {
        let faults = injections + b2c::PPE_B2C_REDIRECT.load(SeqCst);
        faults <= 1 && starts == 1 + faults && drops == starts
            && shared == 1 && completions == 1 && !dirty
    };
    let _ = write!(Uart, "PPE F446 RESULT pass={pass} starts={starts} injections={injections} drops={drops} shared={shared} completions={completions}\r\n");
    #[cfg(feature = "B2c")]
    let _ = write!(Uart, "PPE F446 DIRTY detections={detections} pending={dirty}\r\n");
}
