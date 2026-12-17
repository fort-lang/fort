#define _DARWIN_C_SOURCE
#define _DEFAULT_SOURCE
#include <stddef.h>
#include <stdint.h>

#include <sys/mman.h>

struct mapping_result {
    uint64_t words[2];
};

static int32_t calls;

// Use an explicit failure so the test does not need to exhaust address space.
struct mapping_result* mapping_result_reserve(uint64_t bytes, int32_t fail) {
    ++calls;
    if (fail != 0 || bytes != sizeof(struct mapping_result)) {
        return MAP_FAILED;
    }
    return mmap(NULL, sizeof(struct mapping_result), PROT_NONE, MAP_PRIVATE | MAP_ANON, -1, 0);
}

int32_t mapping_result_calls(void) {
    return calls;
}

int32_t mapping_result_release(void* address) {
    return munmap(address, sizeof(struct mapping_result));
}
