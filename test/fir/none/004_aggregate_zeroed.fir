//! pass: none
//! pass: verify
//! prelude:
//| struct pair {
//|     u8 a;
//|     u64 b;
//| }
//| struct zeroed {
//|     i32 x;
//| }
//! expect:
//| fn main.make(_1 (b): u64) -> pair {
//|     let _0: pair;
//|
//|     bb0: {
//|         _0 = aggregate zeroed pair(const zero u8, copy _1) #5:3 s1;
//|         return #6:1 s1;
//|     }
//| }
//|
//| fn main.plain(_1 (p): pair mut*, _2 (b): u64) -> void {
//|     let _0: void;
//|     let _3: bool;
//|
//|     bb0: {
//|         _3 = eq(copy _1, const null pair mut*) #5:3 s1;
//|         check(copy _3, null, const false) -> bb1 #5:3 s1;
//|     }
//|     bb1: {
//|         (*_1) = aggregate pair(const u8 0, copy _2) #5:3 s1;
//|         return #6:1 s1;
//|     }
//| }
//|
//| fn main.named() -> zeroed {
//|     let _0: zeroed;
//|
//|     bb0: {
//|         _0 = aggregate zeroed(const i32 1) #5:3 s1;
//|         return #6:1 s1;
//|     }
//| }
//|
//| fn main.both() -> zeroed {
//|     let _0: zeroed;
//|
//|     bb0: {
//|         _0 = aggregate zeroed zeroed(const zero i32) #5:3 s1;
//|         return #6:1 s1;
//|     }
//| }
// `aggregate zeroed T(...)` is the value of a designated literal: the translator zeroes the whole
// destination, padding included (spec/fir.md 6). The parser reads `zeroed` as the mark only when
// a type follows it, so `aggregate zeroed(...)` names a struct of that name, and the verifier
// takes both forms. `plain` writes the form with no `zeroed` through a pointer: `pair` has padding,
// and rule V4 refuses that form into the whole `_0`. The write through `_1` takes its null check
// first (V17).
fn main.make(_1 (b): u64) -> pair {
    bb0: {
        _0 = aggregate zeroed pair(const zero u8, copy _1) #5:3 s1;
        return #6:1 s1;
    }
}

fn main.plain(_1 (p): pair mut*, _2 (b): u64) -> void {
    let _3: bool;

    bb0: {
        _3 = eq(copy _1, const null pair mut*) #5:3 s1;
        check(copy _3, null, const false) -> bb1 #5:3 s1;
    }
    bb1: {
        (*_1) = aggregate pair(const u8 0, copy _2) #5:3 s1;
        return #6:1 s1;
    }
}

fn main.named() -> zeroed {
    bb0: {
        _0 = aggregate zeroed(const i32 1) #5:3 s1;
        return #6:1 s1;
    }
}

fn main.both() -> zeroed {
    bb0: {
        _0 = aggregate zeroed zeroed(const zero i32) #5:3 s1;
        return #6:1 s1;
    }
}
