//! pass: verify
//! panic: V14 a use of a named local outside its life: main.f bb0 statement 0 (s1)
fn main.f() -> i32 {
    let _1 (x): i32;

    bb0: {
        _0 = copy _1 #2:12 s1;
        return #2:5 s1;
    }
}
