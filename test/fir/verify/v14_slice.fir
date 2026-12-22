//! pass: verify
//! panic: V14 a use of a named local outside its life: main.f bb0 statement 0 (s1)
fn main.f() -> i32@ {
    let _1 (a): i32[2];

    bb0: {
        _0 = slice(_1, const u64 0, const u64 2) #2:12 s1;
        return;
    }
}
