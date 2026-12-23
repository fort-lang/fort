//! pass: build-mode --release
//! pass: verify
//! prelude:
//| struct box {
//|     i32 mut* own p;
//| }
//| fn f(bool c) i32 {
//|     return 0;
//| }
//! expect:
//| fn main.f(_1 (c): bool) -> i32 {
//|     let _0: i32;
//|     let _2 (p): i32 mut* own #2:18;
//|     let _3: i32 mut* own #2:22;
//|     let _4: bool #7:5;
//|     let _5: bool #8:12;
//|
//|     bb0: {
//|         _2 = const zero i32 mut* own #2:18 s0;
//|         live(_2) #2:18 s1;
//|         _2 = alloc<i32>(const u64 1) #2:22 s1;
//|         switch(copy _1) -> [true: bb1, otherwise: bb2] #4:5 s3;
//|     }
//|     bb1: {
//|         _0 = const i32 1 #5:16 s4;
//|         del(move _2) #3:11 exit 5:9 s5;
//|         dead(_2) #5:9 s4;
//|         return #5:9 s4;
//|     }
//|     bb2: {
//|         _4 = eq(copy _2, const null i32 mut* own) #7:5 s6;
//|         check(copy _4, null, const false) -> bb3 #7:5 s6;
//|     }
//|     bb3: {
//|         (*_2) = const i32 7 #7:8 s6;
//|         _5 = eq(copy _2, const null i32 mut* own) #8:12 s7;
//|         check(copy _5, null, const false) -> bb4 #8:12 s7;
//|     }
//|     bb4: {
//|         _0 = copy (*_2) #8:12 s7;
//|         del(move _2) #3:11 exit 8:5 s8;
//|         dead(_2) #8:5 s7;
//|         return #8:5 s7;
//|     }
//| }
//|
//| fn main.g(_1 (b): box mut*) -> void {
//|     let _0: void;
//|     let _2: i32 mut* own #3:14;
//|     let _3: bool #2:10;
//|
//|     bb0: {
//|         _3 = eq(copy _1, const null box mut*) #2:10 s1;
//|         check(copy _3, null, const false) -> bb1 #2:10 s1;
//|     }
//|     bb1: {
//|         del(move (*_1).0) #2:5 s1;
//|         (*_1).0 = alloc<i32>(const u64 1) #3:14 s1;
//|         return #4:1 s0;
//|     }
//| }
// `f` is the worked example of spec/fir.md 13. Under --release the overwrite check goes, `_3 =
// alloc<i32>(const u64 1)` and `_2 = move _3` fold into `_2 = alloc<i32>(const u64 1)` at the
// location of the `alloc`, and bb1 merges into bb0, so bb2 and bb3 become bb1 and bb2. `g` deletes
// `(*_1).0` first, so the emptiness pass proves its check. It stores through a pointer: the place
// `(*_1).0` of the check and of the store is one place, so the two statements fold too. Each null
// check stays, because no build mode removes a check of kind `null` (spec/fir.md 8).
fn main.f(_1 (c): bool) -> i32 {
    let _0: i32;
    let _2 (p): i32 mut* own #2:18;
    let _3: i32 mut* own #2:22;
    let _4: bool #7:5;
    let _5: bool #8:12;

    bb0: {
        _2 = const zero i32 mut* own #2:18 s0;
        live(_2) #2:18 s1;
        _3 = alloc<i32>(const u64 1) #2:22 s1;
        check(overwrite: _2) -> bb1 #2:18 s1;
    }
    bb1: {
        _2 = move _3 #2:18 s1;
        switch(copy _1) -> [true: bb2, otherwise: bb3] #4:5 s3;
    }
    bb2: {
        _0 = const i32 1 #5:16 s4;
        del(move _2) #3:11 exit 5:9 s5;
        dead(_2) #5:9 s4;
        return #5:9 s4;
    }
    bb3: {
        _4 = eq(copy _2, const null i32 mut* own) #7:5 s6;
        check(copy _4, null, const false) -> bb4 #7:5 s6;
    }
    bb4: {
        (*_2) = const i32 7 #7:8 s6;
        _5 = eq(copy _2, const null i32 mut* own) #8:12 s7;
        check(copy _5, null, const false) -> bb5 #8:12 s7;
    }
    bb5: {
        _0 = copy (*_2) #8:12 s7;
        del(move _2) #3:11 exit 8:5 s8;
        dead(_2) #8:5 s7;
        return #8:5 s7;
    }
}

fn main.g(_1 (b): box mut*) -> void {
    let _2: i32 mut* own #3:14;
    let _3: bool #2:10;

    bb0: {
        _3 = eq(copy _1, const null box mut*) #2:10 s1;
        check(copy _3, null, const false) -> bb1 #2:10 s1;
    }
    bb1: {
        del(move (*_1).0) #2:5 s1;
        _2 = alloc<i32>(const u64 1) #3:14 s1;
        check(overwrite: (*_1).0) -> bb2 #3:12 s1;
    }
    bb2: {
        (*_1).0 = move _2 #3:12 s1;
        return #4:1 s0;
    }
}
