//! pass: verify
//! expect:
//| fn main.f(_1 (c): bool) -> i32[2] {
//|     let _0: i32[2];
//|     let _2 (a): i32[2];
//|
//|     bb0: {
//|         switch(copy _1) -> [true: bb1, otherwise: bb2];
//|     }
//|     bb1: {
//|         live(_2);
//|         goto bb4;
//|     }
//|     bb2: {
//|         live(_2);
//|         dead(_2);
//|         live(_2);
//|         goto bb4;
//|     }
//|     bb3: {
//|         dead(_2);
//|         goto bb4;
//|     }
//|     bb4: {
//|         _0 = copy _2;
//|         return;
//|     }
//| }
// There is no single live at the join. Each path from entry has one.
// The dead in bb3 cannot reach the join from entry.
fn main.f(_1 (c): bool) -> i32[2] {
    let _2 (a): i32[2];

    bb0: {
        switch(copy _1) -> [true: bb1, otherwise: bb2];
    }
    bb1: {
        live(_2);
        goto bb4;
    }
    bb2: {
        live(_2);
        dead(_2);
        live(_2);
        goto bb4;
    }
    bb3: {
        dead(_2);
        goto bb4;
    }
    bb4: {
        _0 = copy _2;
        return;
    }
}
