// QEMU's keyboard and pointer. The numbers are sections of the VIRTIO 1.2 specification.

#include "virtioinput.h"

#include <kern_priv.h>

namespace {

// The settings, section 5.8.4: the driver writes a question, and the answer appears.
constexpr TInt kQuestion = 0;
constexpr TInt kQuestionOf = 1;
constexpr TInt kAnswerSize = 2;
constexpr TInt kAnswer = 8;
constexpr TUint8 kWhichCodes = 0x11;            // of one kind of event
constexpr TUint8 kPositions = 0x12;             // of one axis: the smallest, the largest and more

constexpr TInt kEventQueue = 0;

}  // namespace

namespace virt {

TInt VirtioInput::Ask(TUint8 what, TUint8 of) {
    device_.SetConfig8(kQuestion, what);
    device_.SetConfig8(kQuestionOf, of);
    return device_.Config8(kAnswerSize);
}

TInt VirtioInput::Find(TBool positions) {
    for (TInt i = 0;; ++i) {
        const TInt r = device_.Find(kVirtioInput, i);
        if (r != KErrNone || (Ask(kWhichCodes, kEventPosition) != 0) == (positions != 0)) {
            return r;
        }
    }
}

TInt VirtioInput::Maximum(TInt axis) {
    return Ask(kPositions, static_cast<TUint8>(axis)) >= 8 ? static_cast<TInt>(device_.Config32(kAnswer + 4)) : 0;
}

TInt VirtioInput::Start(TDfcQue* queue, THandler handler, TAny* argument) {
    handler_ = handler;
    argument_ = argument;
    take_.SetDfcQ(queue);
    TInt r = device_.Begin(0);
    if (r == KErrNone) {
        r = device_.CreateQueue(kEventQueue, queue_);
    }
    if (r == KErrNone) {
        r = events_.Create(VirtioQueue::kSize * static_cast<TInt>(sizeof(InputEvent)), kDeviceMemoryAttributes);
    }
    if (r != KErrNone) {
        return r;
    }
    for (TInt i = 0; i < VirtioQueue::kSize; ++i) {
        Offer(i);
    }
    r = device_.Start(&Interrupted, this);
    device_.Notify(kEventQueue);
    return r;
}

// Gives the device room for one event.
void VirtioInput::Offer(TInt i) {
    queue_[i] = {events_.Physical(i * static_cast<TInt>(sizeof(InputEvent))), sizeof(InputEvent), kDescriptorWrite, 0};
    queue_.Offer(i);
}

void VirtioInput::Interrupted(TAny* self) {
    auto& input = *static_cast<VirtioInput*>(self);
    input.device_.InterruptDone();
    input.take_.Add();
}

void VirtioInput::Take() {
    const auto* const events = reinterpret_cast<const InputEvent*>(events_.Address());
    VirtioUsed used;
    while (queue_.Finished(used)) {
        const InputEvent event = events[used.id];
        Offer(static_cast<TInt>(used.id));
        handler_(argument_, event);
    }
    device_.Notify(kEventQueue);
}

}  // namespace virt
