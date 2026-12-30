// Checks of the kernel's heap (task 3.7a): alignment and sizes (ADR 0032), a long run of random
// requests, a heap that starts fixed and then grows and shrinks, and damage that it must notice.
//
// It compiles Symbian's own heap. What the heap needs from the kernel, a chunk of memory and a
// mutex, is stood in for here and in handles.cpp.

#include "check.h"
#include "kernpriv.h"
#include <e32panic.h>

namespace {

constexpr TInt kPage = 4096;
constexpr TInt kOffset = kPage;                 // where the heap starts in its chunk
constexpr TInt kFixed = 2 * kPage;              // its size before it can grow
constexpr TInt kMost = 48 * kPage;

alignas(kPage) TUint8 room[kOffset + kMost];    // the memory of the chunk

// Stands in for the memory model's chunk. The function is virtual, as in Symbian's, so a wrong
// address in the heap does not go unnoticed.
class TestChunk {
public:
    virtual TInt Adjust(TInt size);
    TInt iSize;
    bool iRight;                                // whole pages, and no byte used outside them
};

constexpr TUint8 kOutside = 0xEE;               // what lies in the room behind the chunk

TInt TestChunk::Adjust(TInt size) {
    iRight = iRight && size >= kOffset && size % kPage == 0;
    if (size > static_cast<TInt>(sizeof(room))) {
        return KErrNoMemory;
    }
    for (TInt i = iSize; i < size; ++i) {
        iRight = iRight && room[i] == kOutside;
        room[i] = 0xDD;                         // new memory is not zeroed
    }
    if (size < iSize) {
        memset(room + size, kOutside, iSize - size);
    }
    iSize = size;
    return KErrNone;
}

TestChunk chunk;

}  // namespace

#undef CHECK                                    // dla.h has one too
#define DChunk TestChunk
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wall"
#pragma clang diagnostic ignored "-Wextra"
#include "../../../../kernelhwsrv/kernel/eka/common/heap_hybrid.cpp"
#include "../../../../kernelhwsrv/kernel/eka/common/debugfunction.cpp"
#include "../../../../kernelhwsrv/kernel/eka/klib/kheap.cpp"
#include "../../../../kernelhwsrv/kernel/eka/common/alloc.cpp"
#pragma clang diagnostic pop
#undef DChunk
#undef CHECK
#define CHECK(condition) Check((condition), #condition, __LINE__)

// --- What stands in for the kernel ---------------------------------------------------
static bool attempting;
static TInt faults;
static TInt lastFault;
static TUint heapFlags;                         // for the next heap that can grow
static TUint64 mutexSpace[2];                   // only its address is used

TBool K::Initialising = ETrue;                  // there is no Symbian thread to ask about

TInt M::PageSizeInBytes() {
    return kPage;
}

TInt K::MutexCreate(DMutex*& mutex, const TDesC&, DObject*, TBool, TUint) {
    mutex = reinterpret_cast<DMutex*>(mutexSpace);
    return KErrNone;
}

void Kern::Printf(const char*, ...) {}

// Kern::Fault ends here.
void NKern::NotifyCrash(const TAny*, TInt reason) {
    ++faults;
    lastFault = reason;
    if (attempting) {
        GiveUp();
    }
    heap::Stop("kernel heap fault", reason);
}

extern const TInt KHeapShrinkHysRatio = RHeap::EShrinkRatioDflt;    // as in common/mem.cpp

// Traces with a block of data. Only the full kernel has this one (nkern/aarch64/ncutils.cpp).
static TUint32 traced[3];                       // header, the heap, the cell

TBool BTrace::OutNX(TUint32 header, TUint32 a1, TUint32 a2, const TAny*, TInt) {
    traced[0] = header;
    traced[1] = a1;
    traced[2] = a2;
    return ETrue;
}

extern "C" void __cxa_pure_virtual() {
    heap::Stop("pure virtual function", 0);
}

// The same as the memory model's (memmodel/epoc/flexible/minit.cpp), with the test's chunk.
void RHeapK::Mutate(TInt offset, TInt maxLength) {
    iMinLength += offset;
    iMaxLength = maxLength + offset;
    iOffset = offset;
    iChunkHandle = static_cast<TInt>(reinterpret_cast<TIntPtr>(&chunk));
    iPageSize = kPage;
    iGrowBy = iPageSize;
    iFlags = heapFlags;
}

namespace {

// --- Sizes, which the kernel's debugger and other parts of the kernel rely on --------
#ifdef _DEBUG
constexpr TInt kHeader = 4 + 16;                // in front of each cell: its size and SDebugCell
#else
constexpr TInt kHeader = 4;
#endif

static_assert(RHeap::ECellAlignment == 16);
static_assert(sizeof(RHeap::SDebugCell) == 16 && _FOFF(RHeap::SDebugCell, allocCount) == 12);
static_assert(RHeap::EAllocCellSize == kHeader);
static_assert(MALLOC_ALIGNMENT == 16 && CHUNK_OVERHEAD == 4 && MIN_CHUNK_SIZE == 32);

RHeapK* NewHeap(bool grows, TUint flags = 0, TInt most = kMost) {
    memset(room, 0xCC, kOffset + kFixed);
    memset(room + kOffset + kFixed, kOutside, kMost - kFixed);
    chunk.iSize = kOffset + kFixed;
    chunk.iRight = true;
    RHeapK* const heap = RHeapK::FixedHeap(room + kOffset, kFixed);
    if (grows) {
        heapFlags = flags;
        heap->Mutate(kOffset, most);
    }
    return heap;
}

// The kernel has no Count, only what lies under it.
TInt Count(RHeapK* heap, TInt& free) {
    return heap->DebugFunction(RAllocator::ECount, &free);
}

TInt Count(RHeapK* heap) {
    TInt free;
    return Count(heap, free);
}

bool IsAligned(const TAny* cell) {
    return (reinterpret_cast<TUintPtr>(cell) & 15) == 0;
}

// How much room a cell has if the heap wastes nothing. A free block needs 32 bytes.
TInt Expected(TInt size) {
    const TInt block = (size + kHeader + 15) & ~15;
    return (block < 32 ? 32 : block) - kHeader;
}

void TestSizes() {
    for (TInt size = 0; size <= 600; ++size) {
        RHeapK* const heap = NewHeap(false);
        auto* const first = static_cast<TUint8*>(heap->Alloc(size));
        auto* const second = static_cast<TUint8*>(heap->Alloc(size));
        CHECK(IsAligned(first) && IsAligned(second));
        CHECK(heap->AllocLen(first) == Expected(size) && heap->AllocLen(second) == Expected(size));
        CHECK(second - first == Expected(size) + kHeader);
    }

    // Three neighbours. The middle one leaves 48 bytes, and 32 of them are wanted: the other 16
    // are too few for a free block, so the new cell must keep them.
    RHeapK* const heap = NewHeap(false);
    TAny* const before = heap->Alloc(48 - kHeader);
    TAny* const middle = heap->Alloc(48 - kHeader);
    TAny* const after = heap->Alloc(48 - kHeader);
    heap->Free(middle);
    TAny* const small = heap->Alloc(32 - kHeader);
    CHECK(small == middle && heap->AllocLen(small) == 48 - kHeader);
    heap->Check();
    heap->Free(before);
    heap->Free(small);
    heap->Free(after);
    heap->Check();
    CHECK(Count(heap) == 0);
}

// --- Random requests -----------------------------------------------------------------
unsigned Random() {
    static unsigned state = 37;
    state ^= state << 13;
    state ^= state >> 17;
    state ^= state << 5;
    return state;
}

struct Cell {
    TUint8* iAt;
    TInt iSize;
    TUint8 iValue;                              // in every byte
};
constexpr int kCells = 300;
Cell cells[kCells];

struct Result {
    int live, refused, moved, stayed;
    bool intact, cleared, aligned, counted;
};
Result result;

TInt RandomSize() {
    const unsigned kind = Random() % 16;
    return static_cast<TInt>(Random() % (kind < 11 ? 200 : kind < 15 ? 2000 : 20000));
}

bool Holds(const Cell& cell, TInt size) {
    for (TInt i = 0; i < size; ++i) {
        if (cell.iAt[i] != cell.iValue) {
            return false;
        }
    }
    return true;
}

bool IsZero(const TUint8* from, const TUint8* end) {
    while (from < end) {
        if (*from++ != 0) {
            return false;
        }
    }
    return true;
}

void New(RHeapK* heap, Cell& cell) {
    const TInt size = RandomSize();
    auto* const at = static_cast<TUint8*>(heap->Alloc(size));
    if (at == nullptr) {
        ++result.refused;
        return;
    }
    ++result.live;
    const TInt length = heap->AllocLen(at);
    result.aligned = result.aligned && IsAligned(at) && length >= size;
    result.cleared = result.cleared && IsZero(at, at + length);
    cell = {at, size, static_cast<TUint8>(Random())};
    memset(at, cell.iValue, size);
}

void Resize(RHeapK* heap, Cell& cell) {
    static constexpr TInt kModes[] = {0, RAllocator::ENeverMove, RAllocator::EAllowMoveOnShrink};
    const TInt mode = kModes[Random() % 3];
    const TInt size = RandomSize();
    const TInt oldLength = heap->AllocLen(cell.iAt);
    auto* const at = static_cast<TUint8*>(heap->ReAlloc(cell.iAt, size, mode));
    if (at == nullptr) {                        // the old cell is still there
        ++result.refused;
        result.intact = result.intact && Holds(cell, cell.iSize);
        return;
    }
    if (at == cell.iAt) {
        ++result.stayed;
    } else {
        ++result.moved;
        result.intact = result.intact && mode != RAllocator::ENeverMove;
    }
    cell.iAt = at;
    result.aligned = result.aligned && IsAligned(at) && heap->AllocLen(at) >= size;
    result.intact = result.intact && Holds(cell, Min(size, cell.iSize));
    result.cleared = result.cleared && IsZero(at + oldLength, at + size);
    cell.iSize = size;
    memset(at, cell.iValue, size);
}

void Release(RHeapK* heap, Cell& cell) {
    result.intact = result.intact && Holds(cell, cell.iSize);
    heap->Free(cell.iAt);
    cell.iAt = nullptr;
    --result.live;
}

void TestRandom() {
    RHeapK* const heap = NewHeap(true);
    TInt largest = 0;
    result = {0, 0, 0, 0, true, true, true, true};
    for (int step = 0; step < 20000; ++step) {
        Cell& cell = cells[Random() % kCells];
        if (cell.iAt == nullptr) {
            New(heap, cell);
        } else if (Random() % 3 == 0) {
            Resize(heap, cell);
        } else {
            Release(heap, cell);
        }
        largest = Max(largest, chunk.iSize);
        if (step % 500 == 0) {
            heap->Check();                      // stops the test if the heap is damaged
            result.counted = result.counted && Count(heap) == result.live;
        }
    }
    CHECK(result.intact);
    CHECK(result.cleared);
    CHECK(result.aligned);
    CHECK(result.counted);
    CHECK(result.refused > 0 && result.moved > 0 && result.stayed > 0);
    CHECK(largest == static_cast<TInt>(sizeof(room)));      // it grew to its limit
    CHECK(heap->Size() + static_cast<TInt>(sizeof(RHybridHeap)) + kOffset == chunk.iSize);

    for (Cell& cell : cells) {
        if (cell.iAt != nullptr) {
            Release(heap, cell);
        }
    }
    heap->Check();
    TInt free;
    CHECK(result.intact && result.live == 0 && Count(heap, free) == 0 && free == 1);
    // It gave back all but its shortest length. RHeapK::Mutate adds the offset to that.
    CHECK(chunk.iRight && chunk.iSize == kOffset + kFixed + kOffset);
}

// --- Limits --------------------------------------------------------------------------
void TestLimits() {
    constexpr TInt kLimit = kMost / 2;          // less than the chunk could give
    RHeapK* const heap = NewHeap(true, 0, kLimit);
    CHECK(heap->MaxLength() == kLimit + kOffset);
    CHECK(heap->Alloc(kLimit + kOffset) == nullptr);
    CHECK(heap->Alloc(KMaxTInt / 2 - 1) == nullptr);        // the largest that it may be asked
    TAny* const cell = heap->Alloc(kLimit / 2);             // more than the fixed heap has
    CHECK(cell != nullptr && heap->ReAlloc(cell, kLimit + kOffset) == nullptr);
    heap->Free(cell);
    heap->Free(nullptr);
    CHECK(heap->ReAlloc(nullptr, 100, RAllocator::ENeverMove) == nullptr);
    TAny* const fresh = heap->ReAlloc(nullptr, 100);
    CHECK(fresh != nullptr && heap->AllocLen(fresh) == Expected(100));
    heap->Check();
}

// With a mutex, the heap takes it once for every operation and gives it back. handles.cpp checks
// that it is free each time. The heap keeps its address where a program's keeps a handle.
void TestMutex() {
    RHeapK* const heap = NewHeap(true);
    CHECK(heap->Mutex() == nullptr);
    CHECK(heap->CreateMutex() == KErrNone);
    CHECK(heap->Mutex() == reinterpret_cast<DMutex*>(mutexSpace));
    lastMutex = nullptr;
    TAny* cell = heap->Alloc(100);
    CHECK(lastMutex == mutexSpace);
    cell = heap->ReAlloc(cell, 5000);
    CHECK(Count(heap) == 1);
    heap->Check();
    heap->Free(cell);
    CHECK(Count(heap) == 0 && heap->Mutex() == reinterpret_cast<DMutex*>(mutexSpace));
}

// Traces name the heap and the cell by the low halves of their addresses.
void TestTraces() {
    RHeapK* const heap = NewHeap(true, RHeap::ETraceAllocs);
    const auto low = [](const TAny* at) { return static_cast<TUint32>(reinterpret_cast<TUintPtr>(at)); };
    const auto isLast = [&](TUint32 what, const TAny* cell) {
        return (traced[0] >> BTrace::ESubCategoryIndex * 8 & 0xFF) == what && traced[1] == low(heap)
               && traced[2] == low(cell);
    };
    TAny* const cell = heap->Alloc(100);
    CHECK(isLast(BTrace::EHeapAlloc, cell));
    heap->Alloc(100);                           // in the way, so the cell has to move
    TAny* const moved = heap->ReAlloc(cell, 5000);
    CHECK(moved != cell);
    CHECK(isLast(BTrace::EHeapReAlloc, moved));
    heap->Free(moved);
    CHECK(isLast(BTrace::EHeapFree, moved));
}

// --- Damage --------------------------------------------------------------------------
struct Request {
    RHeapK* iHeap;
    TAny* iCell;
    TInt iSize;
};

void AllocCell(TAny* argument) {
    const auto* const request = static_cast<Request*>(argument);
    request->iHeap->Alloc(request->iSize);
}

void FreeCell(TAny* argument) {
    const auto* const request = static_cast<Request*>(argument);
    request->iHeap->Free(request->iCell);
}

void CheckHeap(TAny* argument) {
    static_cast<Request*>(argument)->iHeap->Check();
}

// Does it stop the kernel, with this reason?
bool Faults(void (*function)(TAny*), Request request, TInt reason) {
    faults = 0;
    attempting = true;
    const bool finished = Attempt(function, &request);
    attempting = false;
    return !finished && faults == 1 && lastFault == reason;
}

void TestDamage() {
    RHeapK* heap = NewHeap(true, RHeap::EMonitorMemory);
    CHECK(Faults(AllocCell, {heap, nullptr, KMaxTInt / 2}, ETHeapBadAllocatedCellSize));
    CHECK(Faults(AllocCell, {heap, nullptr, -1}, ETHeapBadAllocatedCellSize));

    // Not a cell, and a cell twice. The heap looks only if it was asked to watch.
    auto* cell = static_cast<TUint8*>(heap->Alloc(100));
    TAny* const next = heap->Alloc(100);
    CHECK(Faults(FreeCell, {heap, cell + 8, 0}, ETHeapBadCellAddress));
    CHECK(Faults(FreeCell, {heap, room, 0}, ETHeapBadCellAddress));
    CHECK(Faults(FreeCell, {heap, room + sizeof(room), 0}, ETHeapBadCellAddress));
    heap->Free(cell);
    CHECK(Faults(FreeCell, {heap, cell, 0}, ETHeapBadCellAddress));
    heap->Check();
    CHECK(Count(heap) == 1);
    heap->Free(next);

    // One byte past the end of a cell, over the size of the free block behind it. The size that
    // the block repeats at its end no longer agrees.
    heap = NewHeap(true);
    cell = static_cast<TUint8*>(heap->Alloc(100));
    TAny* const freed = heap->Alloc(300);
    heap->Alloc(100);
    heap->Free(freed);
    heap->Check();
    cell[heap->AllocLen(cell)] ^= 0x40;
    CHECK(Faults(CheckHeap, {heap, nullptr, 0}, ETHeapBadCellAddress));
    cell[heap->AllocLen(cell)] ^= 0x40;
    heap->Check();

    // A pointer of a free block that points 16 bytes too far. In a debug build the header of the cell
    // is free too, so the block's own data starts there.
    auto* const link = reinterpret_cast<TUint64*>(static_cast<TUint8*>(freed) - (kHeader - 4));
    const TUint64 whole = *link;
    CHECK(whole >> 32 == 0xFFFFFFFF);           // the kernel's addresses
    *link = whole ^ 0x10;
    CHECK(Faults(CheckHeap, {heap, nullptr, 0}, ETHeapBadCellAddress));
    *link = whole;
    heap->Check();
}

// --- The debug build's help in finding lost cells and in testing without memory ------
void TestDebugHelp() {
#ifdef _DEBUG
    RHeapK* const heap = NewHeap(true);
    TAny* const old = heap->Alloc(10);
    heap->__DbgMarkStart();
    CHECK(heap->__DbgMarkEnd(0) == 0);
    heap->__DbgMarkStart();
    TAny* const lost = heap->Alloc(50);
    CHECK(static_cast<RHeap::SDebugCell*>(lost)[-1].nestingLevel == 1);
    CHECK(static_cast<RHeap::SDebugCell*>(lost)[-1].allocCount == 1);
    CHECK(static_cast<RHeap::SDebugCell*>(old)[-1].nestingLevel == 0);
    CHECK(static_cast<RHeap::SDebugCell*>(heap->ReAlloc(lost, 5000))[-1].nestingLevel == 1);
    heap->__DbgMarkStart();
    TAny* const deeper = heap->Alloc(20);
    // It names the lost cell by the low half of its address.
    CHECK(heap->__DbgMarkEnd(0) == static_cast<TUint32>(reinterpret_cast<TUintPtr>(deeper)));
    CHECK(heap->__DbgMarkEnd(1) == 0);

    heap->__DbgSetAllocFail(RAllocator::EDeterministic, 3);
    for (int i = 1; i <= 9; ++i) {
        CHECK((heap->Alloc(8) == nullptr) == (i % 3 == 0));
    }
    CHECK(heap->__DbgCheckFailure() == 3);
    heap->__DbgSetBurstAllocFail(RAllocator::EBurstFailNext, 2, 2);
    CHECK(heap->Alloc(8) != nullptr && heap->Alloc(8) == nullptr && heap->Alloc(8) == nullptr);
    CHECK(heap->Alloc(8) != nullptr);
    heap->__DbgSetAllocFail(RAllocator::ENone, 1);

    // Freed memory is overwritten.
    auto* const cell = static_cast<TUint8*>(heap->Alloc(200));
    TAny* const guard = heap->Alloc(8);
    memset(cell, 1, 200);
    heap->Free(cell);
    CHECK(cell[100] == 0xDE);
    heap->Free(guard);
    heap->Check();
#endif
}

}  // namespace

void TestKernelHeap() {
    TestSizes();
    TestRandom();
    TestLimits();
    TestMutex();
    TestTraces();
    TestDamage();
    TestDebugHelp();
}
