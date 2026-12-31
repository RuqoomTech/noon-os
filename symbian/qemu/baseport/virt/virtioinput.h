// QEMU's keyboard and pointer: virtio devices that report what happens as in Linux.

#ifndef NOON_VIRT_VIRTIOINPUT_H
#define NOON_VIRT_VIRTIOINPUT_H

#include "virtio.h"

namespace virt {

// Kinds of events, from Linux's include/uapi/linux/input-event-codes.h (EV_*).
constexpr TUint16 kEventEnd = 0;                // all that happened at one moment has been said
constexpr TUint16 kEventKey = 1;                // value: 0 up, 1 down, 2 held
constexpr TUint16 kEventPosition = 3;

struct InputEvent {
    TUint16 type;
    TUint16 code;
    TUint32 value;
};

class VirtioInput {
public:
    typedef void (*THandler)(TAny* argument, const InputEvent& event);

    // The first device that reports positions, or the first that does not. KErrNotFound: none.
    TInt Find(TBool positions);
    // Calls the handler for each event, in the thread of the queue.
    TInt Start(TDfcQue* queue, THandler handler, TAny* argument);
    TInt Maximum(TInt axis);                    // the largest position; the smallest is 0

private:
    TInt Ask(TUint8 what, TUint8 of);           // the size of the answer, which is then in the settings
    void Offer(TInt i);
    void Take();
    static void Interrupted(TAny* self);

    VirtioDevice device_;
    VirtioQueue queue_;
    DeviceMemory events_;
    TDfc take_{[](TAny* self) { static_cast<VirtioInput*>(self)->Take(); }, this, 1};
    THandler handler_ = nullptr;
    TAny* argument_ = nullptr;
};

}  // namespace virt

#endif
