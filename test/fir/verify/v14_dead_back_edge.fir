//! pass: verify
//! panic: V14 a use of a named local outside its life: main.f bb1 statement 0 (s2)
// Only the back edge reaches the switch after dead.
fn main.f() -> void {
    let _1 (c): bool;

    bb0: {
        live(_1);
        goto bb1;
    }
    bb1: {
        switch(copy _1) -> [true: bb2, otherwise: bb3] #3:9 s2;
    }
    bb2: {
        dead(_1);
        goto bb1;
    }
    bb3: {
        return;
    }
}
