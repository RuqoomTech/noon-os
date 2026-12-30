// Checks of the handle table, RObjectIx (task 3.4). The tests follow Symbian's own,
// kerneltest/e32test/system/d_dobject.cpp, and use the table's own Check, which reads every slot.
//
// It compiles kernel/objectix.cpp itself: the rest of the kernel does not build yet. The heap,
// the mutex and DObject's functions stand in for the kernel's. There is one thread. What another
// one could do while the table is copied is done between two steps of the copy.

#include "check.h"

// kern_priv.h does not build yet either. What it still lacks belongs to later tasks:
#define EXC_TRAP_CTX_SZ 1                       // a saved exception's size: task 3.29
#include <e32def.h>
#undef __ASSERT_COMPILE
#define __ASSERT_COMPILE(condition)             // TRomHeader outgrew its size: task 3.8
#pragma clang diagnostic push                   // pointers in 32 bits: tasks 3.5 and 3.11 to 3.13
#pragma clang diagnostic ignored "-Wpointer-to-int-cast"
#pragma clang diagnostic ignored "-Wvoid-pointer-to-int-cast"
#pragma clang diagnostic ignored "-Wint-to-pointer-cast"
#pragma clang diagnostic ignored "-Wint-to-void-pointer-cast"
#pragma clang diagnostic ignored "-Wshorten-64-to-32"
#pragma clang diagnostic ignored "-Wall"
#pragma clang diagnostic ignored "-Wextra"
#define DOBJECT_TEST_CODE                       // RObjectIx::Check
#include <kernel/kern_priv.h>
#pragma clang diagnostic pop

// --- What stands in for the kernel ---------------------------------------------------
static int locks;                               // of the handle mutex
static int closed;                              // calls of DObject::Close
static void (*afterCopy)();                     // runs after each copy of slots

static TAny* CopySlots(TAny* to, const TAny* from, TInt size) {
    TAny* end = wordmove(to, from, size);
    if (afterCopy != nullptr) {
        afterCopy();
    }
    return end;
}
#define wordmove CopySlots

// The debug build's checks ask Symbian's current thread, which does not exist yet.
#undef __ASSERT_MUTEX
#define __ASSERT_MUTEX(mutex) ::Check(locks == 1, "the handle mutex is held", __LINE__)
#undef __ASSERT_CRITICAL
#define __ASSERT_CRITICAL

#include "../../../../symbian/kernelhwsrv/kernel/eka/kernel/objectix.cpp"

DMutex* RObjectIx::HandleMutex;

TInt Kern::MutexWait(DMutex&) {
    ::Check(++locks == 1, "the handle mutex was free", __LINE__);
    return KErrNone;
}

void Kern::MutexSignal(DMutex&) {
    --locks;
}

TAny* Kern::Alloc(TInt size) {
    TAny* cell = heap::Alloc(size);
    if (cell != nullptr) {
        memclr(cell, size);                     // the kernel's heap promises zeroes
    }
    return cell;
}

TAny* Kern::ReAlloc(TAny* cell, TInt size, TInt mode) {
    ::Check(mode == RAllocator::ENeverMove, "the table shrinks in place", __LINE__);
    return heap::ReAlloc(cell, size);
}

void Kern::Free(TAny* cell) {
    heap::Free(cell);
}

DObject::DObject() {}
DObject::~DObject() {}
TInt DObject::Close(TAny*) {
    ++closed;
    return KErrNone;
}
TInt DObject::RequestUserHandle(DThread*, TOwnerType) { return KErrNone; }
TInt DObject::RequestUserHandle(DThread*, TOwnerType, TUint) { return KErrNone; }
TInt DObject::AddToProcess(DProcess*) { return KErrNone; }
TInt DObject::AddToProcess(DProcess*, TUint) { return KErrNone; }
void DObject::DoAppendName(TDes&) {}
void operator delete(void*, TUintPtr) {}        // DObject's destructor refers to it

namespace {

constexpr int kObjects = 1000;
constexpr TInt kSlotSize = 16;
constexpr TUint32 kReserved = RObjectIx::EReserved;
alignas(DObject) char storage[kObjects][sizeof(DObject)];
TInt handles[kObjects];                         // 0: this object has none

DObject* Object(int i) {
    return reinterpret_cast<DObject*>(storage[i]);
}

int TypeOf(int i) {
    return 1 + i % 5;
}

unsigned Random() {
    static unsigned state = 304;
    state ^= state << 13;
    state ^= state >> 17;
    state ^= state << 5;
    return state;
}

// Every handle finds its object and nothing else does. True if so.
bool AllFound(RObjectIx& table, int size, TUint32 attributes) {
    bool right = true;
    int active = 0;
    NKern::LockSystem();
    for (int i = 0; i < size; ++i) {
        const TInt handle = handles[i];
        if (handle == 0) {
            continue;
        }
        ++active;
        TUint32 found = 0;
        right = right && handle > 0 && table.At(handle) == Object(i) &&
                table.At(handle, TypeOf(i)) == Object(i) &&
                table.At(handle, TypeOf(i), &found) == Object(i) && found == attributes &&
                table.At(handle, 0, attributes) == Object(i) &&
                table[HandleIndex(handle)] == Object(i);
        right = right && table.At(handle, TypeOf(i) + 1) == nullptr &&          // wrong type
                table.At(handle ^ 0x00010000) == nullptr &&                     // wrong instance
                table.At(handle, 0, ~attributes & 0xFFF) == nullptr;            // wrong rights
    }
    NKern::UnlockSystem();
    return right && table.ActiveCount() == active;
}

bool Add(RObjectIx& table, int i, TUint32 attributes) {
    handles[i] = table.Add(Object(i), attributes);
    return handles[i] > 0;
}

bool Remove(RObjectIx& table, int i, TUint32 attributes) {
    DObject* object = nullptr;
    TUint32 found = 0;
    const TInt handle = handles[i];
    handles[i] = 0;
    return table.Remove(handle, object, found) == KErrNone && object == Object(i) &&
           found == attributes && table.Remove(handle, object, found) == KErrBadHandle &&
           object == nullptr;
}

// Fill the table, look everything up, empty it from one end or the other.
void TestFillAndEmpty(int size, TUint32 attributes, bool backwards) {
    RObjectIx table;
    table.Check(0);
    if ((attributes & kReserved) != 0) {
        CHECK(table.Add(Object(0), attributes) == KErrNoMemory);    // none reserved yet
        CHECK(table.Reserve(size) == KErrNone);
        table.Check(0);
        CHECK(table.Reserve(-size) == KErrNone);
        table.Check(0);
        CHECK(table.Reserve(size) == KErrNone);
        table.Check(0);
    }
    bool right = true;
    int last = 0;                               // the object in the last used slot
    for (int i = 0; i < size; ++i) {
        right = right && Add(table, i, attributes);
        last = HandleIndex(handles[i]) > HandleIndex(handles[last]) ? i : last;
    }
    table.Check(0);
    CHECK(right);
    CHECK(AllFound(table, size, attributes));
    RObjectIx::Wait();
    CHECK(table.At(Object(size / 2)) == handles[size / 2]);
    CHECK(table.Count(Object(size / 2)) == 1);
    CHECK(table.LastHandle() == handles[last]);
    RObjectIx::Signal();

    for (int i = 0; i < size; ++i) {
        right = right && Remove(table, backwards ? size - 1 - i : i, attributes);
    }
    table.Check(0);
    CHECK(right);
    CHECK(table.ActiveCount() == 0);
    // An empty table gives its memory back, unless slots are reserved.
    CHECK(heap::cells == ((attributes & kReserved) != 0 ? 1 : 0));
    closed = 0;
    table.Close(nullptr);
    CHECK(closed == 0 && heap::cells == 0);
    CHECK(table.Add(Object(0), 0) == KErrDied);
}

// Add and remove at random. Close must close what is left.
void TestRandom(int size, TUint32 attributes) {
    RObjectIx table;
    for (int i = 0; i < size; ++i) {
        handles[i] = 0;
    }
    if ((attributes & kReserved) != 0) {
        table.Reserve(size);
    }
    bool right = true;
    int active = 0;
    for (int round = 0; round < 6; ++round) {
        for (int step = 0; step < size; ++step) {
            const int i = static_cast<int>(Random() % unsigned(size));
            const bool add = handles[i] == 0;
            if (add ? round % 2 == 0 : round % 2 == 1) {
                right = right && (add ? Add(table, i, attributes) : Remove(table, i, attributes));
                active += add ? 1 : -1;
            }
        }
        table.Check(0);
        CHECK(right && AllFound(table, size, attributes));
        NKern::LockSystem();                    // handles that nobody was given
        for (int i = 0; i < size; ++i) {
            const TInt handle = static_cast<TInt>(Random() & 0x3FFF7FFF);
            DObject* object = table.At(handle);
            for (int k = 0; object != nullptr && k < size; ++k) {
                if (handles[k] == handle && Object(k) == object) {
                    object = nullptr;
                }
            }
            right = right && object == nullptr;
        }
        NKern::UnlockSystem();
        CHECK(right);
    }
    closed = 0;
    table.Close(nullptr);
    CHECK(closed == active && heap::cells == 0);
}

// Reserved and ordinary handles in one table, which grows and shrinks.
void TestMixed(int size) {
    RObjectIx table;
    bool right = true;
    for (int i = 0; i < size; ++i) {
        right = right && table.Reserve(1) == KErrNone;
        right = right && Add(table, i, i % 2 != 0 ? kReserved : 0);
    }
    table.Check(0);
    const TInt most = heap::bytes;
    for (int i = size - 1; i >= 0; --i) {
        right = right && Remove(table, i, i % 2 != 0 ? kReserved : 0);
        right = right && table.Reserve(-1) == KErrNone;
        if (i % 64 == 0) {
            table.Check(0);
        }
    }
    CHECK(right);
    CHECK(size < 100 || heap::bytes < most / 4);
    table.Close(nullptr);
}

void TestRepeats() {
    RObjectIx table;
    for (int i = 0; i < 12; ++i) {              // object 0 four times, 1 and 2 once each...
        handles[i] = table.Add(Object(i % 3 == 0 ? 0 : i), 0);
    }
    RObjectIx::Wait();
    CHECK(table.Count(Object(0)) == 4 && table.Count(Object(1)) == 1);
    CHECK(table.Count(Object(3)) == 0);
    CHECK(table.At(Object(3)) == KErrNotFound);
    CHECK(table.LastHandle() == handles[11]);
    RObjectIx::Signal();

    // Out of memory: the table cannot grow, and keeps what it has.
    for (int i = 12; i < 16; ++i) {
        table.Add(Object(i), 0);
    }
    heap::full = true;
    CHECK(table.Add(Object(16), 0) == KErrNoMemory && table.Reserve(1) == KErrNoMemory);
    heap::full = false;
    table.Check(0);
    NKern::LockSystem();
    CHECK(table.At(handles[1]) == Object(1) && table.At(handles[11]) == Object(11));
    NKern::UnlockSystem();
    CHECK(table.ActiveCount() == 16 && heap::bytes == 16 * kSlotSize);
    table.Close(nullptr);
}

// Handles come and go while the table is copied to a larger one.
RObjectIx* growing;
int changes;                                    // handles to remove after the next copy
bool changed;

void ChangeTable() {
    int gone[kObjects];
    int count = 0;
    for (int i = 0; count < changes; i += 5) {
        if (handles[i] != 0) {
            changed = Remove(*growing, i, 0) && changed;
            gone[count++] = i;
        }
    }
    for (int k = 0; k < count; k += 2) {        // half of them again, in other slots
        changed = Add(*growing, gone[k], 0) && changed;
    }
    changes /= 4;                               // the next copy brings only these over
}

void TestChangedWhileGrowing(int size, int count) {
    RObjectIx table;
    bool right = true;
    for (int i = 0; i < size; ++i) {
        right = right && Add(table, i, 0);
    }
    CHECK(right && heap::bytes == size * kSlotSize);                // full
    growing = &table;
    changes = count;
    changed = true;
    afterCopy = ChangeTable;
    right = Add(table, size, 0);
    afterCopy = nullptr;
    CHECK(right && changed && changes < count && heap::bytes == 2 * size * kSlotSize);
    table.Check(0);
    CHECK(AllFound(table, size + 1, 0));
    table.Close(nullptr);
}

// The largest table: 32768 handles in 512 KB.
void TestLargest() {
    RObjectIx table;
    constexpr int kMost = RObjectIx::EMaxSlots;
    CHECK(table.Reserve(kMost) == KErrNone && heap::bytes == kMost * kSlotSize);
    CHECK(table.Reserve(1) == KErrNoMemory && table.Add(Object(0), 0) == KErrNoMemory);
    bool right = true;
    TUint64 indexes = 0;
    for (int i = 0; i < kMost; ++i) {
        const TInt handle = table.Add(Object(i % kObjects), kReserved);
        indexes += static_cast<TUint64>(HandleIndex(handle));
        NKern::LockSystem();
        right = right && handle > 0 && table.At(handle) == Object(i % kObjects);
        NKern::UnlockSystem();
    }
    CHECK(right && indexes == TUint64(kMost) * (kMost - 1) / 2);
    CHECK(table.Add(Object(0), kReserved) == KErrNoMemory);
    table.Check(0);
    closed = 0;
    table.Close(nullptr);
    CHECK(closed == kMost && heap::cells == 0);
}

void TestHelpers() {
    TUint32 value = 5, expected = 4;
    CHECK(!__e32_atomic_cas_rlx32(&value, &expected, 9) && value == 5 && expected == 5);
    CHECK(__e32_atomic_cas_rlx32(&value, &expected, 9) && value == 9 && expected == 5);
    CHECK(__e32_bit_count_32(0) == 0 && __e32_bit_count_32(0x80000001) == 2);
    CHECK(__e32_bit_count_32(0xFFFFFFFF) == 32 && __e32_bit_count_32(0x00FF0100) == 9);
}

}  // namespace

void TestHandles() {
    TestHelpers();
    for (int i = 0; i < kObjects; ++i) {
        new (storage[i]) DObject;
        Object(i)->iContainerID = static_cast<TUint8>(TypeOf(i));
    }
    CHECK((reinterpret_cast<TUintPtr>(storage) >> 32) != 0);        // addresses above 4 GB
    static const int kSizes[] = {1, 2, 7, 8, 9, 16, 17, 100, 129, kObjects};
    static const TUint32 kAttributes[] = {0, kReserved, 0x123, kReserved | 0xFFE};
    for (int size : kSizes) {
        for (TUint32 attributes : kAttributes) {
            TestFillAndEmpty(size, attributes, false);
            TestFillAndEmpty(size, attributes, true);
            TestRandom(size, attributes);
        }
        TestMixed(size);
    }
    TestChangedWhileGrowing(64, 3);             // each changed slot is copied again
    TestChangedWhileGrowing(256, 40);           // each group of slots, first of one slot
    TestChangedWhileGrowing(512, 90);           // and then of two
    TestRepeats();
    TestLargest();
    CHECK(heap::cells == 0 && heap::bytes == 0 && locks == 0);
}
