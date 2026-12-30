// What Symbian's nanokernel tests need from the board. KernelMain and the tests themselves are
// in kerneltest/e32test/nkernsa.

#include <aarch64.h>
#include <nktest/nkutils.h>

#include "serial.h"
#include "tick.h"
#include "timer.h"

namespace {

// There is no ROM to say how large the heap is. A test thread takes about 5 KB.
constexpr TInt kHeapSize = 1024 * 1024;
alignas(64) char heap[kHeapSize];

}  // namespace

extern "C" {

extern char __stack_base[], __stack_top[];      // from virt.ld

TLinAddr __heap_base() {
    return reinterpret_cast<TLinAddr>(heap);
}

TInt __heap_size() {
    return kHeapSize;
}

// The first thread goes on using the stack that the machine started on.
TLinAddr __initial_stack_base() {
    return reinterpret_cast<TLinAddr>(__stack_base);
}

TInt __initial_stack_size() {
    return static_cast<TInt>(__stack_top - __stack_base);
}

TInt __timer_period() {
    return virt::kTickMicroseconds;
}

// Timeslices are counted in ticks. Rounded up, because 0 would mean "for ever".
TInt __microseconds_to_timeslice_ticks(TInt us) {
    return (us + __timer_period() - 1) / __timer_period();
}

TInt __fast_counter_to_timeslice_ticks(TUint64 count) {
    const TUint64 tick = virt::TimerFrequency() / (1000000 / __timer_period());
    return static_cast<TInt>((count + tick - 1) / tick);
}

// KernelMain calls Hw_Init1 first, and Hw_Init3 when there are threads for the tick to serve.
void Hw_Init1() {
    NKern::Init0(nullptr);
}

void Hw_Init3() {
    virt::TickStart();
}

// The text does not end with a zero.
void DebugPrint(const char* text, int length) {
    for (int i = 0; i < length; ++i) {
        virt::PrintChar(text[i]);
    }
}

void __finish() {
    virt::PowerOff();
}

}  // extern "C"
