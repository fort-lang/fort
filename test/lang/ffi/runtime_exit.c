// Observe runtime globals after normal process cleanup.
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

struct argument_span {
    const void* data;
    uint64_t length;
};

static const void* argument_header;
static const uint64_t* live_bytes;

static void observe_cleanup(void) {
    struct argument_span span;
    memcpy(&span, argument_header, sizeof(span));
    if (span.data != NULL || span.length != 0 || *live_bytes != 0) {
        static const char RETAINED[] = "retained\n";
        (void)write(STDOUT_FILENO, RETAINED, sizeof(RETAINED) - 1);
        _Exit(1);
    }
    static const char CLEANUP[] = "cleanup\n";
    (void)write(STDOUT_FILENO, CLEANUP, sizeof(CLEANUP) - 1);
}

int runtime_exit_watch(const void* header, const uint64_t* live);

int runtime_exit_watch(const void* header, const uint64_t* live) {
    argument_header = header;
    live_bytes = live;
    return atexit(observe_cleanup);
}
