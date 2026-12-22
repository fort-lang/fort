//! pass: verify
//! panic: V14 a use of a named local outside its life: main.f bb0 statement 1 (s2)
// A store cannot start the life of a named local.
fn main.f() -> i32* {
    let _1 (x): i32;

    bb0: {
        _1 = const i32 1;
        _0 = addr(_1) #3:12 s2;
        return;
    }
}
