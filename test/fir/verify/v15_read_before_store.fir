//! pass: verify
//! panic: V15 a use of an aggregate result before a whole store: main.f bb0 statement 0 (s1)
fn main.f() -> u64[2] {
    bb0: {
        _0 = copy _0 #2:12 s1;
        return;
    }
}
