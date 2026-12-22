//! pass: verify
//! panic: V14 a use of a named local outside its life: main.f bb3 statement 0 (s4)
fn main.f(_1 (c): bool) -> i32 {
    let _2 (x): i32;

    bb0: {
        switch(copy _1) -> [true: bb1, otherwise: bb2];
    }
    bb1: {
        live(_2);
        goto bb3;
    }
    bb2: {
        goto bb3;
    }
    bb3: {
        _0 = copy _2 #4:12 s4;
        return #4:5 s4;
    }
}
