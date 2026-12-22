//! pass: verify
//! panic: V15 a use of an aggregate result before a whole store: main.f bb0 statement 0 (s1)
fn main.f() -> i32[2] {
    let _1: i32[2]*;

    bb0: {
        _1 = addr(_0) #2:12 s1;
        _0 = const zero i32[2];
        return;
    }
}
