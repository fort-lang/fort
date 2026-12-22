//! pass: verify
//! panic: V15 a use of an aggregate result before a whole store: main.f bb0 statement 1 (s2)
//! prelude:
//| struct pair {
//|     i32 a;
//|     u64 b;
//| }
fn main.f() -> pair {
    bb0: {
        _0.0 = const i32 1;
        return #3:5 s2;
    }
}
