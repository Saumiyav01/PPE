use std::env;

fn main() {
    let n = ["B0", "B1R", "B1C", "B2C"]
        .iter()
        .filter(|f| env::var(format!("CARGO_FEATURE_{f}")).is_ok())
        .count();
    if n != 1 {
        panic!("exactly one config feature of B0|B1r|B1c|B2c required, got {n}");
    }
    // Linker script memory map: copy of third_party/hopter/memory.x (ADR-001, netduinoplus2).
    let f446 = env::var_os("CARGO_FEATURE_F446_SMOKE").is_some();
    if f446 && ["CARGO_FEATURE_QEMU", "CARGO_FEATURE_BOARD"].iter().any(|key| env::var_os(key).is_some()) {
        panic!("f446-smoke cannot be combined with another target");
    }
    let dir = env::current_dir().unwrap().join(if f446 { "memory/f446" } else { "memory" });
    println!("cargo:rustc-link-search={}", dir.display());
    println!("cargo:rerun-if-changed=build.rs");
    println!("cargo:rerun-if-changed=memory/memory.x");
    println!("cargo:rerun-if-changed=memory/f446/memory.x");
}
